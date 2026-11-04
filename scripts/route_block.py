"""Draw a block's scripted routing into chosen instances, and nothing else (CLAUDE.md workflow: Claude or the user
routes one instance, block_check.py --only=NAME checks it, copy_block.py copies it to the others).

The routing is the hand-made template of the block: CHANNEL_ROUTE (route.py) for a channel, BLOCK_ROUTES
(block_routes.py) for ADC, TX group, clock buffer, enable buffer and mic blocks, drawn from each instance's own pads.
An instance that already has copper on its own nets inside its area is left alone unless --replace (which deletes
that copper first), so hand work is never overwritten. Nothing outside the named instances is touched. The tracks
are left unlocked, so they can be edited in KiCad straight away (copy_block.py locks its copies).

  python3 scripts/route_block.py NAME [NAME ...] [--kind=KIND] [--replace] [--board=PATH]

NAME is a group (CH01, ADC03, TXG12, CLKB5, TXEN2, MIC7); --kind=KIND (channel, adc, tx_group, clk_buf, en_buf,
mic) takes every instance of a kind. Power sections and the headers have no template: route them in KiCad.
Close the board in KiCad first.
"""

import re
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from block_check import KINDS  # noqa: E402
from block_routes import BLOCK_ROUTES  # noqa: E402
from common import board_open  # noqa: E402
from copy_block import MARGIN, boxes_of, copper_in, kind_of, parts  # noqa: E402
from route import CHANNEL_ROUTE, GND_VIA, cells, draw_cell, fp_box  # noqa: E402
from route_lib import REPO, add_track, add_via  # noqa: E402

PCB = REPO / "kicad" / "aesa.kicad_pcb"


def draw(board, name, fps):
    """Draw the template into one instance; returns the items made."""
    if kind_of(name) == "channel":
        n = int(name[2:])
        cx, cy = cells(board)[n]
        row = (n - 1) % 8
        return draw_cell(board, fps, cx, cy, CHANNEL_ROUTE, row, row, stub=False, jog=False)
    tracks, vias = BLOCK_ROUTES[re.match(r"[A-Z]+", name).group()](fps)
    made = []
    for net, layer, w, pts in tracks:
        made += add_track(board, net, pts, w, pcbnew.F_Cu if layer == "F" else pcbnew.B_Cu)
    for net, x, y in vias:
        made.append(add_via(board, net, x, y, *GND_VIA))
    return made


def main(args):
    opts = {a.split("=", 1)[0]: (a.split("=", 1) + [True])[1] for a in args if a.startswith("--")}
    names = [a for a in args if not a.startswith("--")]
    path = Path(opts.get("--board", PCB))
    if board_open(path):
        raise SystemExit(f"{path.name} is open in KiCad: close it first (this script rewrites the file)")
    board = pcbnew.LoadBoard(str(path))
    if "--kind" in opts:
        names += sorted(g.GetName() for g in board.Groups() if kind_of(g.GetName()) == opts["--kind"])
    if not names:
        raise SystemExit(__doc__)
    routable = {k for _, k in KINDS} - {"power", "headers"}
    done = 0
    for name in names:
        if kind_of(name) not in routable:
            print(f"  {name}: no scripted template (power sections and headers are routed in KiCad), skipped")
            continue
        fps = parts(board, name)
        nets = {p.GetNetname() for f in fps for p in f.Pads() if p.GetNetname()}
        old = copper_in(board, fp_box(fps, MARGIN), nets, boxes_of(board, kind_of(name), name))
        if old and "--replace" not in opts:
            print(f"  {name}: already has {len(old)} tracks/vias, kept (--replace to overwrite)")
            continue
        for t in old:
            board.Delete(t)
        made = draw(board, name, fps)
        for t in made:
            t.SetLocked(False)
        done += 1
        print(f"  {name}: {len(made)} tracks and vias" + (f", {len(old)} old ones deleted" if old else ""))
    board.Save(str(path))
    print(f"{done} of {len(names)} instances routed; check them: python3 scripts/block_check.py --only=NAME")


if __name__ == "__main__":
    main(sys.argv[1:])
