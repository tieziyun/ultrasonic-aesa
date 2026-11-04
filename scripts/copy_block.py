"""Copy one hand-routed block instance to the other instances of its block (CLAUDE.md workflow: route one
instance by hand, check it with block_check.py --only NAME, copy it with this script, check them all).

Placement: every part gets the source's offset, rotation and side relative to the block's anchor part, which
stays where it is in each target (by default the part with the most pads; the transducer LS for a channel).
Routing: the source's tracks, arcs and vias that lie inside its area (its parts' courtyards plus 0.5 mm) and are
on one of its nets, moved with the anchor and renamed pad by pad (a channel's RX1 becomes RX2 ...). Where a net
differs in more than its name (an ADC's address pin on GND here and on +3V3 there), each piece of copper takes the
net of the pads it reaches; a piece that would join two target nets is not copied but listed, to route by hand.
Copies are locked, so a stray drag in KiCad does not move them.

  python3 scripts/copy_block.py SOURCE [TARGET ...] [--replace] [--anchor=REF] [--board=PATH]

SOURCE and TARGETs are group names (ADC01, TXG03, CH01 ...); without TARGETs, every other instance of the block.
A target that already has copper on its own nets inside its area is left alone unless --replace (which deletes
that copper first), so hand work on a target is never overwritten by accident. A target whose nets differ from
the source in its parts is skipped. Close the board in KiCad first.
"""

import re
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from block_check import KINDS  # noqa: E402
from common import board_open  # noqa: E402
from route import fp_box  # noqa: E402
from route_lib import REPO, add_track, add_via, local_ref, mm, xy  # noqa: E402

PCB = REPO / "kicad" / "aesa.kicad_pcb"
ANCHOR = {"channel": "LS1"}      # the transducer sits on the fixed 20 mm grid
MARGIN = 0.5


def kind_of(name):
    return next((k for p, k in KINDS if re.match(p, name)), None)


def parts(board, name):
    g = next((g for g in board.Groups() if g.GetName() == name), None)
    if g is None:
        raise SystemExit(f"no group {name} on the board (python3 scripts/regroup.py makes them)")
    return [i.Cast() for i in g.GetItems() if i.GetClass() == "FOOTPRINT"]


def anchor_of(fps, ref):
    if ref:
        f = next((f for f in fps if local_ref(f.GetReference()) == ref), None)
        if f is None:
            raise SystemExit(f"anchor {ref} is not in the block")
        return f
    return sorted(fps, key=lambda f: (-len(list(f.Pads())), local_ref(f.GetReference())))[0]


def inside(p, box):
    x, y = xy(p)
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def copper_in(board, box, nets, others=()):
    """Tracks, arcs and vias on `nets` that lie wholly inside box. Neighbouring instances' areas overlap a little
    (a channel's edge GND via sits in both cells), so an item also inside one of the `others` boxes belongs to
    the box whose centre is nearest."""
    def d2(p, b):
        x, y = xy(p)
        return (x - (b[0] + b[2]) / 2) ** 2 + (y - (b[1] + b[3]) / 2) ** 2
    out = []
    for t in board.GetTracks():
        if t.GetNetname() not in nets:
            continue
        pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        if all(inside(p, box) for p in pts) and \
                not any(all(inside(p, o) for p in pts) and d2(pts[0], o) < d2(pts[0], box) for o in others):
            out.append(t)
    return out


def boxes_of(board, kind, skip):
    """Areas of the other instances of a block kind (for copper_in's `others`)."""
    return [fp_box(parts(board, g.GetName()), MARGIN) for g in board.Groups()
            if kind_of(g.GetName()) == kind and g.GetName() != skip]


def shift(p, dx, dy):
    return pcbnew.VECTOR2I(p.x + mm(dx), p.y + mm(dy))


def net_plan(board, src, dst, items):
    """Target net of each source item ({uuid: net}) and the items that cannot be copied ([text]), or None if the
    target lacks one of the source's parts. A source net whose pads all map to one target net is renamed to it;
    otherwise each item takes the net of the source pads its own copper reaches (tracks, vias and pads only, not
    the planes)."""
    dst_by = {local_ref(g.GetReference()): g for g in dst}
    pad_net, votes = {}, {}
    for f in src:
        g = dst_by.get(local_ref(f.GetReference()))
        if g is None:
            return None
        gp = {q.GetNumber(): q for q in g.Pads()}
        for p in f.Pads():
            q = gp.get(p.GetNumber())
            if q is not None and p.GetNetname():
                pad_net[p.m_Uuid.AsString()] = q.GetNetname()
                votes.setdefault(p.GetNetname(), set()).add(q.GetNetname())
    board.BuildConnectivity()
    conn = board.GetConnectivity()
    ours = {t.m_Uuid.AsString() for t in items} | set(pad_net)
    plan, skipped = {}, []
    for t in items:
        v = votes.get(t.GetNetname(), {t.GetNetname()})
        if len(v) == 1:
            plan[t.m_Uuid.AsString()] = next(iter(v))
            continue
        seen, todo, reach = set(), [t], set()
        while todo:                                   # flood through this piece of copper
            it = todo.pop()
            u = it.m_Uuid.AsString()
            if u in seen or u not in ours:
                continue
            seen.add(u)
            if u in pad_net:
                reach.add(pad_net[u])
            todo += [i for i in conn.GetConnectedItems(it) if i.GetClass() in ("PCB_TRACK", "PCB_VIA", "PCB_ARC", "PAD")]
        if len(reach) == 1:
            plan[t.m_Uuid.AsString()] = net = reach.pop()
            if net.split("/")[-1] != t.GetNetname().split("/")[-1]:
                x, y = xy(t.GetPosition() if t.GetClass() == "PCB_VIA" else t.GetStart())
                skipped.append(f"copied as {net.split('/')[-1]} (it is {t.GetNetname().split('/')[-1]} in the source):"
                               f" {t.GetClass()[4:].lower()} at ({x:.2f},{y:.2f}), finish its connection by hand")
        else:
            x, y = xy(t.GetPosition() if t.GetClass() == "PCB_VIA" else t.GetStart())
            skipped.append(f"not copied: {t.GetNetname().split('/')[-1]} at ({x:.2f},{y:.2f}) would reach "
                           f"{sorted(n.split('/')[-1] for n in reach) or 'no pad'}; route it by hand")
    return plan, skipped


def copy_copper(board, items, dx, dy, plan):
    made = 0
    for t in items:
        net = plan.get(t.m_Uuid.AsString())
        if net is None:
            continue
        if t.GetClass() == "PCB_VIA":
            t = t.Cast()
            x, y = xy(t.GetPosition())
            add_via(board, net, x + dx, y + dy, pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)), pcbnew.ToMM(t.GetDrillValue()))
        elif t.GetClass() == "PCB_ARC":
            t = t.Cast()
            a = pcbnew.PCB_ARC(board)
            a.SetStart(shift(t.GetStart(), dx, dy))
            a.SetMid(shift(t.GetMid(), dx, dy))
            a.SetEnd(shift(t.GetEnd(), dx, dy))
            a.SetWidth(t.GetWidth())
            a.SetLayer(t.GetLayer())
            a.SetNet(board.FindNet(net))
            a.SetLocked(True)
            board.Add(a)
        else:
            (x0, y0), (x1, y1) = xy(t.GetStart()), xy(t.GetEnd())
            add_track(board, net, [(x0 + dx, y0 + dy), (x1 + dx, y1 + dy)], pcbnew.ToMM(t.GetWidth()), t.GetLayer())
        made += 1
    return made


def place_like(src, dst, dx, dy):
    """Give each target part its source part's rotation, side and position (moved by dx, dy), fields too.
    Returns the target parts that have no source part."""
    by = {local_ref(f.GetReference()): f for f in src}
    left = []
    for g in dst:
        f = by.get(local_ref(g.GetReference()))
        if f is None:
            left.append(g.GetReference())
            continue
        if g.IsFlipped() != f.IsFlipped():
            g.Flip(g.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        g.SetOrientationDegrees(f.GetOrientationDegrees())
        g.SetPosition(shift(f.GetPosition(), dx, dy))
        for fs, fd in ((f.Reference(), g.Reference()), (f.Value(), g.Value())):
            fd.SetPosition(shift(fs.GetPosition(), dx, dy))
            fd.SetTextAngleDegrees(fs.GetTextAngleDegrees())
            fd.SetVisible(fs.IsVisible())
    return left


def main(args):
    opts = {a.split("=", 1)[0]: (a.split("=", 1) + [True])[1] for a in args if a.startswith("--")}
    names = [a for a in args if not a.startswith("--")]
    if not names:
        raise SystemExit(__doc__)
    path = Path(opts.get("--board", PCB))
    if board_open(path):
        raise SystemExit(f"{path.name} is open in KiCad: close it first (this script rewrites the file)")
    board = pcbnew.LoadBoard(str(path))
    source, targets = names[0], names[1:]
    kind = kind_of(source)
    if kind is None or kind in ("power", "headers"):
        raise SystemExit(f"{source} is not a repeated block")
    if not targets:
        targets = sorted(g.GetName() for g in board.Groups() if g.GetName() != source and kind_of(g.GetName()) == kind)
    src = parts(board, source)
    a0 = anchor_of(src, opts.get("--anchor") or ANCHOR.get(kind))
    sbox = fp_box(src, MARGIN)
    snets = {p.GetNetname() for f in src for p in f.Pads() if p.GetNetname()}
    items = copper_in(board, sbox, snets, boxes_of(board, kind, source))
    print(f"{source}: {len(src)} parts, {len(items)} tracks/arcs/vias, anchor {a0.GetReference()}")
    done = 0
    for name in targets:
        if kind_of(name) != kind:
            print(f"  {name}: not a {kind} block, skipped")
            continue
        dst = parts(board, name)
        res = net_plan(board, src, dst, items)
        if res is None:
            print(f"  {name}: does not have all of {source}'s parts, skipped")
            continue
        plan, skipped = res
        a1 = next((g for g in dst if local_ref(g.GetReference()) == local_ref(a0.GetReference())), None)
        if a1 is None or a1.IsFlipped() != a0.IsFlipped() or \
                abs((a1.GetOrientationDegrees() - a0.GetOrientationDegrees()) % 360) > 0.01:
            print(f"  {name}: its anchor is missing or turned differently from {source}'s, skipped")
            continue
        (ax, ay), (bx, by) = xy(a0.GetPosition()), xy(a1.GetPosition())
        dx, dy = bx - ax, by - ay
        tbox = (sbox[0] + dx, sbox[1] + dy, sbox[2] + dx, sbox[3] + dy)
        old = copper_in(board, tbox, set(plan.values()), boxes_of(board, kind, name))
        if old and "--replace" not in opts:
            print(f"  {name}: already has {len(old)} tracks/vias of its own, kept (--replace to overwrite)")
            continue
        for t in old:
            board.Delete(t)
        left = place_like(src, dst, dx, dy)
        n = copy_copper(board, items, dx, dy, plan)
        done += 1
        print(f"  {name}: placed, {n} items copied" + (f", {len(old)} old ones deleted" if old else "")
              + (f"; parts not in {source}: {left}" if left else ""))
        for s in skipped:
            print(f"      {s}")
    board.Save(str(path))
    print(f"{done} of {len(targets)} instances copied; now check them: python3 scripts/block_check.py --kind={kind}")


if __name__ == "__main__":
    main(sys.argv[1:])
