"""Give every GND pad of the named groups a via to the inner GND planes (route.gnd_fanout: the nearest spot clear
of other copper and, where possible, of other parts' courtyards, with a short track from the pad; a QFN ground pin
goes straight into its exposed pad instead). Pads already joined to the planes are left alone, so it can be run
again after parts move. The vias and tracks are left unlocked, so they move with hand edits in KiCad.

  python3 scripts/gnd_vias.py [GROUP ...] [--board=PATH]      (default: every power section and the headers)

Close the board in KiCad first. Then check: python3 scripts/block_check.py --only=GROUP
"""

import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import board_open  # noqa: E402
from open_nets import islands  # noqa: E402
from route import gnd_fanout, group_fps  # noqa: E402
from route_lib import REPO  # noqa: E402

PCB = REPO / "kicad" / "aesa.kicad_pcb"


def unjoined_gnd(board):
    """Footprint references with a GND pad outside the biggest GND island (the planes)."""
    pieces = sorted(islands(board).get("GND", []), key=len)[:-1]
    return {p.GetParentFootprint().GetReference() for g in pieces for p in g}


def big_pads(board, fps, reach=2.0):
    """A via just outside each large GND pad of a two-pad part (bulk capacitors, scope-ground pads), which
    gnd_fanout leaves alone as if it were an exposed pad; not in the pad, so solder does not wick into it."""
    from route import courtyards, fp_box, frange, place_via_near
    from route_lib import Copper, xy
    box = fp_box(fps, reach + 3)
    cu = Copper(board, box)
    courts = [c for c in courtyards(board) if c[1] < box[2] and c[3] > box[0] and c[2] < box[3] and c[4] > box[1]]
    miss = []
    for f in fps:
        for pd in f.Pads():
            bb = pd.GetBoundingBox()
            w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
            if pd.GetNetname() != "GND" or pd.GetDrillSize().x > 0 or min(w, h) <= 1.4:
                continue
            px, py = xy(pd.GetPosition())
            xs = [px + d for d in frange(-(w / 2 + reach), w / 2 + reach, 0.15)]
            ys = [py + d for d in frange(-(h / 2 + reach), h / 2 + reach, 0.15)]
            outside = [(x, y) for x in xs for y in ys if abs(x - px) > w / 2 + 0.5 or abs(y - py) > h / 2 + 0.5]
            ok = False
            for avoid in (True, False):
                for x, y in sorted(outside, key=lambda q: abs(q[0] - px) - w / 2 + abs(q[1] - py) - h / 2):
                    if place_via_near(board, cu, courts, "GND", px, py, [x], [y], 0.5, avoid_court=avoid):
                        ok = True
                        break
                if ok:
                    break
            if not ok:
                miss.append(f"{f.GetReference()}.{pd.GetNumber()}")
    return miss


def main(args):
    opts = {a.split("=", 1)[0]: (a.split("=", 1) + [True])[1] for a in args if a.startswith("--")}
    names = [a for a in args if not a.startswith("--")]
    path = Path(opts.get("--board", PCB))
    if board_open(path):
        raise SystemExit(f"{path.name} is open in KiCad: close it first (this script rewrites the file)")
    board = pcbnew.LoadBoard(str(path))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not names:
        names = sorted(g.GetName() for g in board.Groups() if g.GetName().startswith("PWR") or g.GetName() == "Headers")
    todo = unjoined_gnd(board)
    total = 0
    for name in names:
        fps = [f for f in group_fps(board, name) if f.GetReference() in todo]
        if not fps:
            print(f"  {name}: every GND pad already joined")
            continue
        made = []
        before = {t.m_Uuid.AsString() for t in board.GetTracks()}
        miss = gnd_fanout(board, fps, made)
        miss += big_pads(board, [f for f in fps if len(list(f.Pads())) <= 2])
        new =[t for t in board.GetTracks() if t.m_Uuid.AsString() not in before]
        for t in new:
            t.SetLocked(False)
        vias = sum(1 for t in new if t.GetClass() == "PCB_VIA")
        total += vias
        print(f"  {name}: {vias} GND vias, {len(new) - vias} tracks" + (f"; no room for {miss}" if miss else ""))
    board.Save(str(path))
    print(f"{total} GND vias added to {path.name}")


if __name__ == "__main__":
    main(sys.argv[1:])
