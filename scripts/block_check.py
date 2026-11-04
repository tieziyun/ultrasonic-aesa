"""Check block instances on the board (the gate after each hand-routed block, before it is copied, and before
the blocks are connected to each other):
  - KiCad DRC violations inside the instance's area (zones refilled first);
  - nets that live entirely inside one instance but are not fully connected;
  - GND pads not joined to the inner planes (a GND via is missing);
  - switch nodes (SW_*) through a via or on the front copper (docs/routing_and_emi.md section 2);
  - parts closer than 3 mm to the board edge (the 12 V jack is flush on purpose);
  - track corners of 90 degrees or sharper.
Prints one line per block kind and every failing instance; exit code 1 if any fails.

  python3 scripts/block_check.py [board.kicad_pcb] [--only=NAME,NAME] [--kind=KIND]

KIND is channel, adc, tx_group, clk_buf, en_buf, mic, power or headers; NAME a group (ADC01, PWR2 ...).
Dangling tracks and unrouted connections to other blocks are not counted: a block's ports stay open until the
blocks are connected.
"""

import json
import math
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KICAD_CLI  # noqa: E402
from open_nets import islands  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
KINDS = [(r"^CH\d+$", "channel"), (r"^ADC\d+$", "adc"), (r"^TXG\d+$", "tx_group"), (r"^CLKB\d+$", "clk_buf"),
         (r"^TXEN\d+$", "en_buf"), (r"^MIC\d+$", "mic"), (r"^PWR(\d+|_GND)$", "power"), (r"^Headers$", "headers")]
IGNORE = {"track_dangling", "via_dangling", "lib_footprint_issues", "lib_footprint_mismatch", "silk_overlap",
          "silk_over_copper", "silk_edge_clearance", "text_height", "text_thickness",
          "unconnected_items"}     # ports stay open until the blocks are connected; internal nets and GND: below
EDGE = 3.0                         # no part within this of the board edge (CLAUDE.md)
EDGE_EXEMPT = {"J9501"}            # the 12 V jack, flush with the edge on purpose
SW_NET = re.compile(r"^/Power[^/]*/SW_")


def drc(board_path):
    """Run kicad-cli DRC (zones refilled) next to the project's rules; returns the report dict."""
    board_path = Path(board_path)
    for ext in (".kicad_pro", ".kicad_dru"):          # the project's current rules beside a copy of the board
        side = board_path.with_suffix(ext)
        src = REPO / "kicad" / f"aesa{ext}"
        if side.resolve() != src.resolve():
            shutil.copy(src, side)
    out = REPO / "build" / f"drc_{board_path.stem}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json", "--refill-zones", "--output", str(out),
                    str(board_path)], capture_output=True, text=True)
    return json.loads(out.read_text(encoding="utf-8"))


ONE_OFF = {"power", "headers"}     # spread over the board: judged by the area of each of their parts


def areas(board):
    """Block instance name -> (kind, [boxes]): the courtyard bounding box of a repeated block's parts, or for a
    one-off block (spread over the board) each part's courtyard grown by 1 mm."""
    out = {}
    for g in board.Groups():
        name = g.GetName()
        kind = next((k for p, k in KINDS if re.match(p, name)), None)
        if kind is None:
            continue
        xs0, ys0, xs1, ys1 = [], [], [], []
        for it in g.GetItems():
            if it.GetClass() != "FOOTPRINT":
                continue
            f = it.Cast()
            c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
            bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
            xs0.append(pcbnew.ToMM(bb.GetX()))
            ys0.append(pcbnew.ToMM(bb.GetY()))
            xs1.append(pcbnew.ToMM(bb.GetRight()))
            ys1.append(pcbnew.ToMM(bb.GetBottom()))
        if xs0:
            out[name] = (kind, [(a - 1, b - 1, c + 1, d + 1) for a, b, c, d in zip(xs0, ys0, xs1, ys1)]
                         if kind in ONE_OFF else [(min(xs0), min(ys0), max(xs1), max(ys1))])
    return out


def owner(board):
    """Footprint reference -> block instance name."""
    out = {}
    for g in board.Groups():
        for it in g.GetItems():
            if it.GetClass() == "FOOTPRINT":
                out[it.Cast().GetReference()] = g.GetName()
    return out


def where(inst, x, y):
    """Instance names whose area holds (x, y)."""
    return {n for n, (_, boxes) in inst.items() for x0, y0, x1, y1 in boxes if x0 <= x <= x1 and y0 <= y <= y1}


def edge_lines():
    """The board outline (place.outline(): rectangle with 45-degree bevels) as inward-facing lines."""
    import place
    W, H, b = place.W, place.H, place.BEVEL
    pts = [(b, 0), (W - b, 0), (W, b), (W, H - b), (W - b, H), (b, H), (0, H - b), (0, b)]
    return list(zip(pts, pts[1:] + pts[:1]))


def edge_gap(box, lines):
    """Distance from a box inside the (convex) outline to the outline: the smallest distance of a corner to an
    edge's line."""
    corners = [(box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])]
    gap = math.inf
    for (x0, y0), (x1, y1) in lines:
        L = math.hypot(x1 - x0, y1 - y0)
        for x, y in corners:
            gap = min(gap, abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / L)
    return gap


def practice(board, inst, own, fails):
    """The layout rules DRC does not know (see the module notes), reported against the instances they hit."""
    from route_lib import right_angles
    for t in board.GetTracks():
        net = t.GetNetname()
        x, y = (pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)) if t.GetClass() == "PCB_VIA" \
            else (pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y))
        if SW_NET.match(net) and (t.GetClass() == "PCB_VIA" or t.GetLayer() == pcbnew.F_Cu):
            what = "through a via" if t.GetClass() == "PCB_VIA" else "on F.Cu"
            for n in where(inst, x, y):
                fails[n].append(f"switch node {net.split('/')[-1]} {what} at ({x:.2f},{y:.2f})")
    lines = edge_lines()
    for f in board.GetFootprints():
        if f.GetReference() in EDGE_EXEMPT or f.GetReference() not in own:
            continue
        c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
        bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
        gap = edge_gap((pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetRight()),
                        pcbnew.ToMM(bb.GetBottom())), lines)
        if gap < EDGE - 1e-3:
            fails[own[f.GetReference()]].append(f"{f.GetReference()} {gap:.2f} mm from the board edge (min {EDGE})")
    for net, layer, x, y in right_angles(board):
        for n in where(inst, x, y):
            fails[n].append(f"corner of 90 degrees or sharper on {net} {layer} at ({x:.2f},{y:.2f})")


def main(args):
    import place
    opts = {a.split("=", 1)[0]: a.split("=", 1)[1] if "=" in a else True for a in args if a.startswith("--")}
    path = Path(next((a for a in args if not a.startswith("--")), REPO / "kicad" / "aesa.kicad_pcb"))
    only = set(opts["--only"].split(",")) if "--only" in opts else None
    kind = opts.get("--kind")
    place.netclasses()              # the project's rules from place.py (a KiCad window can save stale ones)
    board = pcbnew.LoadBoard(str(path))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())     # the planes as they will be made: GND vias join them
    inst = areas(board)
    if only:
        unknown = only - set(inst)
        if unknown:
            raise SystemExit(f"no such block instance: {sorted(unknown)}")
    fails = defaultdict(list)
    report = drc(path)
    for v in report.get("violations", []):
        if v["type"] in IGNORE:
            continue
        pts = [(i["pos"]["x"], i["pos"]["y"]) for i in v["items"] if "pos" in i]
        for n in {n for x, y in pts for n in where(inst, x, y)}:
            fails[n].append(f"{v['type']} at " + " ".join(f"({x:.2f},{y:.2f})" for x, y in pts))
    own = owner(board)
    from route import internal_nets
    inside = set(internal_nets(board, {g.GetName() for g in board.Groups()}))
    isl = islands(board)
    for net, groups in isl.items():
        if net not in inside:
            continue
        refs = {p.GetParentFootprint().GetReference() for g in groups for p in g}
        homes = {own.get(r) for r in refs}
        if len(homes) == 1 and None not in homes:
            fails[homes.pop()].append(f"internal net {net} in {len(groups)} pieces")
    if "GND" in isl:                # the biggest GND island is the planes; any other GND pad lacks its via
        for g in sorted(isl["GND"], key=len)[:-1]:
            for p in g:
                r = p.GetParentFootprint().GetReference()
                if r in own:
                    fails[own[r]].append(f"GND pad {r}.{p.GetNumber()} not joined to the planes (no GND via)")
    practice(board, inst, own, fails)
    by_kind = defaultdict(list)
    for n, (k, _) in inst.items():
        if (only is None or n in only) and (kind is None or k == kind):
            by_kind[k].append(n)
    bad = 0
    for _, k in KINDS:
        names = sorted(by_kind.get(k, []))
        if not names:
            continue
        f = [n for n in names if fails.get(n)]
        bad += len(f)
        print(f"{k:9s} {len(names):3d} instances: " + ("all pass" if not f else f"{len(f)} FAIL"))
        for n in f:
            shown = fails[n] if only else fails[n][:6]
            print(f"    {n}: " + ("\n        " if only else "; ").join(shown)
                  + (f" (+{len(fails[n]) - 6} more)" if len(fails[n]) > len(shown) else ""))
    print(f"{bad} failing instance(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
