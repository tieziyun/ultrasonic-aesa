"""Build kicad/aesa.kicad_pcb from the schematic and place every part, block by block.

Floorplan (front view; all SMT parts on the back, B.Cu; transducers on the front, F.Cu):

    /---------------------------------------------------------\\  y = 0   (3 mm bevels on every corner)
    | 12 V in  |   J1 ribbon   |   J2 ribbon   | +3V3A, +3V3   |  all cables leave the top edge
    | (eFuse)  | clock buffers, header pulls   | (quiet LDOs)  |
    |  16 ADC blocks (2 rows of 8)                             |  fast digital stays up here
    |---------------------------------------------------------|
    | mic |  8 x 8 transducers, 20 mm pitch (front);    | mic |  each channel's front end on the
    | mic |  channel block behind each element (back)   | mic |  back, behind its element
    |---------------------------------------------------------|
    |  16 TX group blocks (2 rows of 8), enable buffers        |  15 V drive edge
    |  power: +-5VA, 3V3_MIC, GND TPs, +-6V5, VDRV, +5V buck   |  switchers far from the ADCs
    \\---------------------------------------------------------/

Stack-up (JLCPCB JLC04161H-7628, 1.6 mm): F.Cu front (transducer pads, RX_OUT runs to the ADCs) /
In1 GND / In2 GND / B.Cu back (all SMT parts, DRV runs from the drivers).

Every schematic block gets one layout, copied to all its instances and grouped (CH01, ADC03, ...).
The channel block is a hand-made template (CHANNEL); the other blocks are placed by connectivity
(place_near): ICs first, then each decoupling capacitor next to the IC pin it serves, then every other
part as close as possible to the parts it connects to. No part comes within EDGE of the board edge
(except the jack, flush with it) or within SOLDER_KEEPOUT of a hand-soldered transducer pad.

  python3 scripts/place.py [--keep | --fresh] [--out=PATH]
      a board with hand work (moved parts, tracks, vias, zones) is only overwritten with --keep (keep it; new
      parts get the script's placement) or --fresh (discard it)
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATE, KICAD_CLI, KICAD_FOOTPRINTS, REV  # noqa: E402
from netlist_to_pcb import build_board  # noqa: E402
from power_sections import D_SPLIT_Y, GROUPS as POWER_GROUPS, SECTIONS, SHEET_FILES, section_of  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
NET = REPO / "build" / "aesa.net"
PCB = REPO / "kicad" / "aesa.kicad_pcb"
PRO = REPO / "kicad" / "aesa.kicad_pro"

P = 20.0                    # element pitch (mm): room for a soldering keep-out and less channel coupling
SOLDER_KEEPOUT = 2.5        # no SMT part within this distance of a hand-soldered transducer pad (mm)
EDGE = 3.0                  # no component within this distance of the board edge (mm)
COPPER_EDGE = 0.5           # copper to board edge (mm)
BEVEL = 3.0                 # 45-degree chamfer on every corner (mm)
MARGIN = 16.0               # left/right margin (mics, mounting holes)
W = 8 * P + 2 * MARGIN      # board width
HDR_W, HDR_GAP = 60.0, 6.0  # ribbon header body length, gap between the two headers
HDR_X = (W - 2 * HDR_W - HDR_GAP) / 2
# Board-to-board buffer strip (user, 2026-12-05): one row of the 6 SN74LVC8T245 and 3 TCA9517A blocks right under the
# ribbon headers' pull resistors; everything below it (and the input and LDO sections at the top corners) sits
# ISO_BAND_H lower than before. The FPGA-side lines stay a few mm long; only the 5 FPGA clocks cross the strip.
ISO_BAND_H = 20.0
ISO_BAND_Y = 20.5            # top of the strip (the header row ends at y 19.5)
ADC_Y = 27.5 + ISO_BAND_H     # top of the ADC rows (1.5 mm below the clock buffers: room for vias and bus stubs)
ADC_H = 18.0                # ADC block pitch
ADC_CH = 4.0                # bus channel between the two ADC rows (back copper): the lower row's shared buses
TOP = ADC_Y + 2 * ADC_H + ADC_CH + 2.0   # top of the array (the lower ADC row's lane fan-out above it)
X0, Y0 = MARGIN + P / 2, TOP + P / 2          # centre of element 1 (row 0, col 0)
ARRAY_END = TOP + 8 * P
TX_TOP = 3.0                # under the array: the two +-5VA trunks (back copper)
TXG_H, TX_CH = 19.8, 4.5    # TX group block height, bus channel under each TX row (back copper)
TX_H = TX_TOP + 2 * (TXG_H + TX_CH)
PWR_H = 30.0
CLK_W, CLK_H = 13.5, 7.7    # clock-buffer block (74LVC2G17, 2 x 47 R, pull-down, 100 nF)
ISO_SIZE = (15.0, 17.0)     # board-to-board buffer block (SN74LVC8T245, 16 resistors, 2 x 100 nF)
I2CB_SIZE = (11.0, 9.0)     # I2C buffer block (TCA9517A, 2 x 100 nF, pull-ups)
# left to right under the headers: ISO1-3 (TX lines, J9901), ISO6 (mic data, alert), I2CB1-3, ISO4-5 (ADC data, J9902)
ISO_ROW = [("ISO1", 161), ("ISO2", 162), ("ISO3", 163), ("ISO6", 166), ("I2CB1", 171), ("I2CB2", 172), ("I2CB3", 173),
           ("ISO4", 164), ("ISO5", 165)]
ISO_X0, ISO_GAP = 20.0, 1.5


def iso_origins():
    """{block name: (x, y) top-left corner} of the buffer blocks in their strip."""
    out, x = {}, ISO_X0
    for name, _ in ISO_ROW:
        out[name] = (x, ISO_BAND_Y)
        x += (I2CB_SIZE if name.startswith("I2CB") else ISO_SIZE)[0] + ISO_GAP
    return out
CLK_BAND_Y = ARRAY_END + TX_H + 0.5   # TX clock buffers, between the TX rows and the power row
H = ARRAY_END + TX_H + 1 + PWR_H + EDGE
GAP = 0.35                  # extra space around each courtyard when placing
HOLES = [(6, 6), (W - 6, 6), (6, H - 6), (W - 6, H - 6),        # M3 mounting holes: corners (clear of the
         (6, TOP + 4 * P), (W - 6, TOP + 4 * P)]                # bevels) and mid-sides for waveguide/frame
HOLE_KEEP = 3.6                                                 # pad radius 3.2 mm + margin
OBSTACLES = [(x - HOLE_KEEP, y - HOLE_KEEP, 2 * HOLE_KEEP, 2 * HOLE_KEEP) for x, y in HOLES]

mm = pcbnew.FromMM


def v(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def sid_of(ref):
    m = re.match(r"^#?[A-Z]+(\d+)$", ref)
    return int(m.group(1)[:-2]) if m and len(m.group(1)) > 2 else None


def bbox_mm(fp):
    """Courtyard box of a placed footprint, in mm (falls back to the body box)."""
    for layer in (pcbnew.B_CrtYd, pcbnew.F_CrtYd):
        c = fp.GetCourtyard(layer)
        if c.OutlineCount():
            b = c.BBox()
            break
    else:
        b = fp.GetBoundingBox(False)
    return pcbnew.ToMM(b.GetX()), pcbnew.ToMM(b.GetY()), pcbnew.ToMM(b.GetWidth()), pcbnew.ToMM(b.GetHeight())


def to_back(fp):
    if not fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


def move_box_to(fp, x, y):
    """Move so the courtyard's top-left corner lands at (x, y)."""
    bx, by, _, _ = bbox_mm(fp)
    pos = fp.GetPosition()
    fp.SetPosition(pcbnew.VECTOR2I(pos.x + mm(x - bx), pos.y + mm(y - by)))


def overlaps(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def is_power(net):
    n = net.split("/")[-1]
    return n == "GND" or n in ("+5V", "+5VA", "-5VA", "+6V5", "-6V5", "+3V3", "+3V3A", "3V3_MIC", "VDRV", "VIN")


def label_room(fp):
    """Room kept above a part for its silkscreen label: test points (not the channels' RX pads), jumpers, LEDs."""
    r = fp.GetReference()
    labelled = r.startswith(("TP", "JP")) and not 1 <= (sid_of(r) or 0) <= 64
    return 1.6 if labelled or fp.GetValue() == "green" else 0.0


def place_near(fps, rects, label, obstacles=(), step=0.25, fixed=(), pulls=None, ic_angle=None, weights=None):
    """Connectivity-driven placement into free rectangles [(x, y, w, h), ...] (a single tuple is allowed).

    Order: ICs first (biggest first), then breadth-first outwards from what is already placed: decoupling
    capacitors (one pad on GND, the other on a net that reaches an IC pin) before other parts, parts with
    more connections first. Each part tries every free grid spot and all four rotations and takes the one
    with the smallest summed pad-to-pad distance to the placed pads it shares nets with (GND pads count for
    capacitors, so their GND pad lands at the IC's ground pin and the loop stays small). `fixed` parts take
    part in the nets but do not move (e.g. the transducer). `pulls` = {net regex: (x, y)} pulls pads of nets
    that leave the block towards the side they leave from. `ic_angle(fp)` returns a fixed rotation for an
    IC (or None for automatic). `weights` = {net regex: factor} makes critical nets (op-amp inputs and
    feedback nodes) count more, so their parts are placed first and land right at the pins. Returns the
    parts that did not fit."""
    if isinstance(rects, tuple):
        rects = [rects]
    pulls = pulls or {}
    placed_boxes = list(obstacles) + [o for o in OBSTACLES for r in rects if overlaps(o, r)]
    netpts, icpts = {}, {}   # placed pads per net; the subset on ICs (supply/ground pins)

    def add_pads(fp):
        for p in fp.Pads():
            n = p.GetNetname()
            if n:
                pt = (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
                netpts.setdefault(n, []).append(pt)
                if fp.GetReference()[0] == "U":
                    icpts.setdefault(n, []).append(pt)
    for f in fixed:
        add_pads(f)
    ics_all = [f for f in fps if f.GetReference()[0] == "U"]
    ics_known = ics_all + [f for f in fixed if f.GetReference()[0] == "U"]   # fixed ICs count too
    # nets that only feed IC supply/reference pins (AREG, DREG, VREF, NR, regulator inputs ...): treat
    # them like rails: their capacitors belong at the IC pin
    rail_nets = {p.GetNetname() for f in ics_known for p in f.Pads()
                 if p.GetNetname() and re.search(r"(AREG|DREG|VREF|NR_|BOOT|REG|VIN)", p.GetNetname())}
    ic_nets = {p.GetNetname() for f in ics_known for p in f.Pads()} - {"", "GND"}

    def is_decoupling(f):
        nets = [p.GetNetname() for p in f.Pads()]
        return f.GetReference()[0] == "C" and len(nets) == 2 and "GND" in nets and any(n in ic_nets for n in nets)

    def shape(fp, ang):
        """Box (with GAP, plus room for a readable label on test points, jumpers and LEDs) and pad offsets."""
        fp.SetOrientationDegrees(ang)
        bx, by, w, h = bbox_mm(fp)
        lab = label_room(fp)
        bx, by, w, h = bx - lab / 2, by - lab, w + lab, h + lab
        pos = fp.GetPosition()
        ox, oy = pcbnew.ToMM(pos.x) - bx, pcbnew.ToMM(pos.y) - by
        pads = [(p.GetNetname(), pcbnew.ToMM(p.GetPosition().x) - bx, pcbnew.ToMM(p.GetPosition().y) - by)
                for p in fp.Pads() if p.GetNetname()]
        return w + GAP, h + GAP, ox, oy, pads

    def cost(pads, x, y, use_gnd):
        c, hit = 0.0, False
        for n, dx, dy in pads:
            px, py = x + GAP / 2 + dx, y + GAP / 2 + dy
            if n == "GND" and not use_gnd:
                continue
            # rails and ground: measure to the IC pins only, so a decoupling capacitor goes to its pin and
            # not next to another capacitor on the same rail; signal nets may chain part to part
            pts = icpts.get(n) if (is_power(n) or n in rail_nets) and icpts.get(n) else netpts.get(n)
            if pts:
                wgt = 0.5 if n == "GND" else net_weight(n)
                c += wgt * min((px - qx) ** 2 + (py - qy) ** 2 for qx, qy in pts) ** 0.5
                hit = True
            for rx_, pt in pulls.items():
                if re.search(rx_, n):
                    c += 0.15 * ((px - pt[0]) ** 2 + (py - pt[1]) ** 2) ** 0.5
                    hit = True
        return c, hit

    def net_weight(n):
        return max([w for rx_, w in (weights or {}).items() if re.search(rx_, n)] or [1.0])

    cx0 = sum(r[0] + r[2] / 2 for r in rects) / len(rects)
    cy0 = sum(r[1] + r[3] / 2 for r in rects) / len(rects)
    todo = sorted(ics_all, key=lambda f: -bbox_mm(f)[2] * bbox_mm(f)[3])
    others = [f for f in fps if f.GetReference()[0] != "U"]
    left, done = [], []
    while todo or others:
        if todo:
            fp = todo.pop(0)
        else:
            def links(f):
                return sum(net_weight(p.GetNetname()) for p in f.Pads() if p.GetNetname()
                           and p.GetNetname() != "GND" and p.GetNetname() in netpts)
            def on_switch_node(f):   # inductor / diode of a switcher: the switch loop comes first
                return f.GetReference()[0] in "LD" and any(re.search(r"(^|/)SW", p.GetNetname())
                                                           for p in f.Pads()) and links(f)
            others.sort(key=lambda f: (not on_switch_node(f), not (is_decoupling(f) and links(f)), -links(f),
                                       -bbox_mm(f)[2] * bbox_mm(f)[3]))
            fp = others.pop(0)
        is_ic = fp.GetReference()[0] == "U"
        fixed_ang = ic_angle(fp) if (is_ic and ic_angle) else None
        angles = (fixed_ang,) if fixed_ang is not None else (0, 90, 180, 270)
        use_gnd = fp.GetReference()[0] == "C"
        best = None
        for ang in angles:
            w, h, ox, oy, pads = shape(fp, ang)
            for rx, ry, rw, rh in rects:
                nx, ny = int((rw - w) / step), int((rh - h) / step)
                for j in range(ny + 1):
                    y = ry + j * step
                    for i in range(nx + 1):
                        x = rx + i * step
                        c, hit = cost(pads, x, y, use_gnd)
                        if not hit:
                            c = ((x + w / 2 - cx0) ** 2 + (y + h / 2 - cy0) ** 2) ** 0.5 * 0.05
                        if best is not None and c >= best[0]:
                            continue
                        box = (x, y, w, h)
                        if any(overlaps(box, q) for q in placed_boxes):
                            continue
                        best = (c, ang, x, y, w, h)
        if best is None:
            left.append(fp)
            continue
        _, ang, x, y, w, h = best
        fp.SetOrientationDegrees(ang)
        lab = label_room(fp)
        move_box_to(fp, x + GAP / 2 + lab / 2, y + GAP / 2 + lab)
        placed_boxes.append((x, y, w, h))
        add_pads(fp)
        done.append(fp)
    if left:
        print(f"  {label}: {len(left)} parts did not fit: {[f.GetReference() for f in left][:8]}")
    return left


def angle_facing(fp, pins, direction):
    """Rotation (0/90/180/270) that puts the given pins on the side facing `direction` (dx, dy)."""
    best = None
    for ang in (0, 90, 180, 270):
        fp.SetOrientationDegrees(ang)
        c = fp.GetPosition()
        pts = [p.GetPosition() for p in fp.Pads() if p.GetNumber() in pins]
        mx = sum(pcbnew.ToMM(p.x - c.x) for p in pts) / len(pts)
        my = sum(pcbnew.ToMM(p.y - c.y) for p in pts) / len(pts)
        s = mx * direction[0] + my * direction[1]
        if best is None or s > best[0]:
            best = (s, ang)
    return best[1]


# ---- blocks: one layout per schematic block, copied to every instance -------------------------------
# Channel block (channel.kicad_sch), hand-made, every part fixed. Offsets from the element centre in mm
# (front view, x right, y down), rotation as KiCad stores it for the flipped part; all parts on the back.
# The element's pads are at (-2.5, 0) XD and (+2.5, 0) GND; no courtyard within SOLDER_KEEPOUT of them.
# The column's front copper (route.py): drive lanes on the left (x < -6.4), receive lanes on the right
# (x > 6.4), the +-5VA rails at -+0.6, so the cell's own vias sit in |x| < 6.3.
#   top: U1 OPA1678, stage 1 on half B (left pins: 8 +5VA, 7 S1, 6 FB1, 5 LIM), stage 2 on half A (right
#   pins: 1 OUT2, 2 INV2, 3 GND, 4 -5VA). Each supply capacitor at its pin (C1 top-left, C2 bottom-right);
#   stage-1 feedback R4 || C7 across pins 7/6, gain leg R5 + C3 below it; input filter C6 at pin 5, the
#   clamp D2 and series R3 in the pocket beside the element; stage-2 feedback R8 across pins 1/2, C4/C5 and
#   R6/R7 around N2 to the right; R9 and the RX test pad in the right pocket.
#   bottom: the TX parts (R1 47R, D1 crossed diodes, R2 bleed) between the DRV lane via and the XD pad.
CHANNEL = {
    "U1": (0.05, -6.9, 180),
    "C1": (-5.22, -9.02, 180), "C3": (-8.27, -9.02, 0),
    "R4": (-4.47, -6.72, 90), "C7": (-6.02, -6.72, 90), "R5": (-7.57, -6.72, 90),
    "C6": (-5.22, -4.42, 0), "D2": (-8.05, -1.6, 270), "R3": (-7.6, 1.4, 180),
    "R8": (4.57, -8.17, 90), "C5": (6.87, -9.02, 180), "C4": (6.87, -7.42, 180),
    "R6": (6.87, -5.85, 0), "R7": (7.67, -3.5, 270), "C2": (5.32, -4.3, 180),
    "R9": (7.0, 0.6, 270), "TP1": (7.0, 3.3, 0),
    "D1": (-2.5, 5.6, 90), "R1": (-3.5, 8.9, 0), "R2": (-5.2, 4.9, 270),
}


# Hand-made block templates, built from the real (mirrored, back-side) pad positions. Offsets in mm from
# the block's top-left corner; rotation in degrees as KiCad stores it for the flipped part. Passives at 0
# are horizontal, at 90 vertical.
#
# TX group (tx_group.kicad_sch), 19.6 x 21.7 mm. The two UCC27524 (U2, U3) at the top, rotated so their
# outputs and VDD pin face the array; each 100 nF VDRV capacitor (C3, C5) stands right above its VDD pin
# (pin 6) between the two outputs, the 1 uF ones (C2, C4) between the drivers. The 74HCT595 (U1) below,
# QB-QD (pins 1-3) facing the drivers' inputs, its 100 nF (C1) beside VCC (pin 16), +5V pad towards the pin.
TXG = {"U2": (4.6, 7.0, 90), "U3": (14.6, 7.0, 90),
       "C3": (3.96, 1.6, 90), "C5": (13.96, 1.6, 90), "C2": (8.4, 1.75, 90), "C4": (10.6, 1.75, 90),
       "U1": (9.8, 16.0, 270), "C1": (2.6, 18.5, 180)}
# ADC (adc.kicad_sch), 19.6 x 17.6 mm. TLV320ADC5140 rotated 180: AVDD/AREG/VREF (pins 1-3) on the right
# with their capacitors (C10, C12, C17; bulk C9, C11 further right, supply pad up towards the 100 nF), IOVDD
# (pin 19) top-left with C16/C15 (supply pad towards C16), DREG (pin 24) top-right with C14/C13; R9 (SDOUT
# 33R) above the chip, leaving a 1.5 mm gap for BCLK and FSYNC. The 8 inputs (pins 6-13) face the array; 2 mm
# below them (room for the fan-out) one column per channel, INxM left and INxP right as on the chip's pins:
# the INxM capacitor (C5-C8) over the 1k (R5-R8), the coupling capacitor (C1-C4) over the 2k (R1-R4). The
# INxM capacitor's GND (bottom) and the 1k's GND (top) meet at one via between them, the channel's input
# reference; the divider node runs from the 2k's top to the 1k's bottom; RX enters at the bottom of the 2k.
# TX enable buffer (en_buf.kicad_sch): 74AHCT1G125 with GND and /OE (pins 1, 3) to the left, its 100 nF
# right under it, +5V pad under VCC (pin 5).
TXEN = {"U1": (5.5, 3.0, 0), "C1": (5.68, 6.03, 180)}
ADC = {"U1": (9.8, 6.0, 180),
       "C10": (14.3, 3.6, 0), "C12": (14.3, 5.4, 0), "C17": (14.6, 7.4, 0), "C9": (17.6, 3.6, 270),
       "C11": (17.6, 7.4, 270), "C14": (11.8, 1.6, 90), "C13": (14.6, 1.2, 0), "C16": (6.2, 3.0, 90),
       "C15": (3.0, 1.3, 180), "R9": (8.7, 1.6, 90)}
for _i, _xc in enumerate((14.7, 10.9, 7.1, 3.3)):        # channel 1 .. 4 columns
    ADC[f"C{_i + 1}"] = (_xc + 0.85, 11.6, 90)           # pin 2 INxP up, pin 1 divider down
    ADC[f"C{_i + 5}"] = (_xc - 0.85, 11.6, 270)          # pin 1 INxM up, pin 2 GND down
    ADC[f"R{_i + 1}"] = (_xc + 0.85, 15.4, 90)           # pin 2 divider up, pin 1 RX down
    ADC[f"R{_i + 5}"] = (_xc - 0.85, 15.4, 90)           # pin 2 GND up (shares the INxM capacitor's via), pin 1 divider down

def local_ref(ref):
    """Reference inside its sheet: R1203 (channel 12) -> R3."""
    m = re.match(r"^(#?[A-Z]+)(\d+)$", ref)
    return f"{m.group(1)}{int(m.group(2)[-2:])}"


def group(board, name, fps):
    g = pcbnew.PCB_GROUP(board)
    g.SetName(name)
    for f in fps:
        g.AddItem(f)
    board.Add(g)


# group of each repeated block instance, by sheet id (sid_of): the names main() gives them
BLOCK_NAMES = {**{n: f"CH{n:02d}" for n in range(1, 65)}, **{70 + k: f"ADC{k:02d}" for k in range(1, 17)},
               **{100 + k: f"TXG{k:02d}" for k in range(1, 17)}, **{120 + j: f"TXEN{j}" for j in range(1, 5)},
               **{130 + j: f"CLKB{j}" for j in range(1, 11)}, **{140 + m: f"MIC{m}" for m in range(1, 9)},
               **{150 + k: f"TEMP{k}" for k in range(1, 5)}, **{160 + k: f"ISO{k}" for k in range(1, 7)},
               **{170 + k: f"I2CB{k}" for k in range(1, 4)}, 99: "Headers"}


def regroup(board):
    """Replace every group on the board by the block groups (BLOCK_NAMES) and one per power section
    (PWR1..PWR8, PWR_GND). Moves, adds and deletes nothing else, so hand placement and routing stay."""
    for g in list(board.Groups()):
        g.RemoveAll()
        board.Remove(g)
    by = {}
    for fp in board.GetFootprints():
        by.setdefault(sid_of(fp.GetReference()), []).append(fp)
    for sid, fps in by.items():
        if sid in BLOCK_NAMES:
            group(board, BLOCK_NAMES[sid], fps)
    for k, fps in power_sections_of(by.get(95, [])).items():
        if fps:
            group(board, POWER_GROUPS[k], fps)
    return len(list(board.Groups()))


# ---- keeping hand work over a rebuild (main(--keep)) ----------------------------------------------------
def part_key(f):
    """A part's identity across rebuilds: its schematic path (survives re-annotation), or for the parts this script
    adds itself (holes, fiducials) its reference."""
    return f.GetPath().AsString() or "ref:" + f.GetReference()


def placement_of(board):
    """{part_key: (reference, x, y, rotation, back, locked, {field: (x, y, angle, visible)})}: where every part of
    a board sits, as plain data."""
    out = {}
    for f in board.GetFootprints():
        fields = {}
        for fd in (f.Reference(), f.Value()):
            fields[fd.GetName()] = (*xy_mm(fd.GetPosition()), fd.GetTextAngleDegrees(), fd.IsVisible())
        out[part_key(f)] = (f.GetReference(), *xy_mm(f.GetPosition()), f.GetOrientationDegrees() % 360,
                                       f.IsFlipped(), f.IsLocked(), fields)
    return out


def xy_mm(p):
    return round(pcbnew.ToMM(p.x), 4), round(pcbnew.ToMM(p.y), 4)


def moved_parts(old, board):
    """References of the parts whose place in `old` (placement_of) differs from the new placement."""
    new = placement_of(board)
    return sorted(o[0] for k, o in old.items() if k in new and
                  (abs(o[1] - new[k][1]) > 1e-3 or abs(o[2] - new[k][2]) > 1e-3 or abs(o[3] - new[k][3]) > 0.01
                   or o[4] != new[k][4]))


def restore_placement(old, board):
    """Put every part that is in `old` (placement_of) back where it was, fields included; parts new to the
    schematic keep the place main() gave them. Returns (kept, new) counts.
    A part whose schematic path is not on the old board is matched by its reference instead, if that reference's
    old part has no match of its own: build_cells.py gives the generated sheets (power, adc, ...) new symbol
    UUIDs on every rebuild, while their references stay fixed."""
    kept = 0
    new_keys = {part_key(f) for f in board.GetFootprints()}
    by_ref = {o[0]: o for k, o in old.items() if k not in new_keys}
    for f in board.GetFootprints():
        o = old.get(part_key(f)) or by_ref.get(f.GetReference())
        if o is None:
            continue
        _, x, y, rot, back, locked, fields = o
        if f.IsFlipped() != back:
            f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        f.SetOrientationDegrees(rot)
        f.SetPosition(v(x, y))
        f.SetLocked(locked)
        for fd in (f.Reference(), f.Value()):
            if fd.GetName() in fields:
                fx, fy, ang, vis = fields[fd.GetName()]
                fd.SetPosition(v(fx, fy))
                fd.SetTextAngleDegrees(ang)
                fd.SetVisible(vis)
        kept += 1
    return kept, len(list(board.GetFootprints())) - kept


COPPER_ITEMS = ("\t(segment", "\t(arc", "\t(via", "\t(zone")
OWN_ZONES = ('(name "GND In1.Cu")', '(name "GND In2.Cu")')   # gnd_planes() makes these on every run


def copper_blocks(text):
    """Top-level tracks, arcs, vias and zones of a board file as text blocks (KiCad 10 names their nets), except
    the inner planes main() always makes."""
    from common import block_end
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        if lines[i].startswith(COPPER_ITEMS) and lines[i].rstrip() in COPPER_ITEMS:
            j = block_end(lines, i)
            blk = "\n".join(lines[i:j + 1])
            if not (lines[i].startswith("\t(zone") and any(z in blk for z in OWN_ZONES)):
                out.append(blk)
            i = j + 1
        else:
            i += 1
    return out


def keep_copper(blocks, path, nets):
    """Append the copper blocks (copper_blocks) to the saved board at `path`; a block on a net the new board no
    longer has is dropped. Returns (kept, [dropped nets])."""
    keep, dropped = [], set()
    for blk in blocks:
        m = re.search(r'^\t\t\(net "((?:[^"\\]|\\.)*)"\)', blk, re.M)
        if m and m.group(1) not in nets:
            dropped.add(m.group(1))
            continue
        keep.append(blk)
    t = path.read_text(encoding="utf-8").rstrip()
    assert t.endswith(")")
    path.write_text(t[:-1] + "\n".join(keep) + "\n)\n", encoding="utf-8")
    return len(keep), sorted(dropped)


def place_template(fps, cx, cy, template):
    left = []
    for f in fps:
        t = template.get(local_ref(f.GetReference()))
        if t is None:
            left.append(f)
            continue
        to_back(f)
        f.SetOrientationDegrees(t[2])
        f.SetPosition(v(cx + t[0], cy + t[1]))
    return left


def block_copy(instances):
    """instances: [(name, parts, (x, y) region origin)]. The first instance's layout (already placed)
    is copied to the others at their own origins, part by part via the sheet-local reference."""
    _, parts0, (x0, y0) = instances[0]
    rel = {}
    for f in parts0:
        pos = f.GetPosition()
        rel[local_ref(f.GetReference())] = (pcbnew.ToMM(pos.x) - x0, pcbnew.ToMM(pos.y) - y0,
                                            f.GetOrientationDegrees(), f.IsFlipped())
    for _, parts, (x, y) in instances[1:]:
        for f in parts:
            dx, dy, ang, flipped = rel[local_ref(f.GetReference())]
            if flipped:
                to_back(f)
            f.SetOrientationDegrees(ang)
            f.SetPosition(v(x + dx, y + dy))


def place_block(board, instances, size, label, pulls=None, ic_angle=None):
    """Place the first instance by connectivity in its region of `size` (w, h), copy that layout to the
    rest, group every instance. `pulls` = {net regex: (dx, dy)} relative to the block's top-left corner."""
    _, parts0, (x0, y0) = instances[0]
    for f in parts0:
        to_back(f)
    left = place_near(parts0, (x0, y0, size[0], size[1]), label, ic_angle=ic_angle,
                      pulls={k: (x0 + d[0], y0 + d[1]) for k, d in (pulls or {}).items()})
    if left:
        print(f"  {label}: did not fit its {size[0]} x {size[1]} mm block: {[f.GetReference() for f in left]}")
    block_copy(instances)
    for name, parts, _ in instances:
        group(board, name, parts)


# Board-to-board buffer blocks (offsets from the block's top-left corner in its strip, all on the back): the
# layouts made 2026-12-05 for ISO1 (iso8_tx: SN74LVC8T245, 16 resistors, 2 caps), ISO4 (iso8_rx) and I2CB1 (TCA9517A)
ISO_TX = {"C1": (2.45, 9.70, 90), "C2": (12.70, 9.70, 90), "R1": (10.45, 14.70, 270), "R2": (12.70, 13.20, 270),
          "R3": (8.45, 14.70, 270), "R4": (8.45, 2.45, 90), "R5": (13.20, 2.20, 0), "R6": (10.45, 2.45, 90),
          "R7": (5.70, 3.20, 180), "R8": (12.70, 4.95, 90), "R9": (5.70, 15.45, 180), "R10": (13.20, 15.95, 0),
          "R11": (2.20, 15.95, 180), "R12": (1.70, 3.70, 180), "R13": (1.70, 5.70, 180), "R14": (2.20, 1.70, 180),
          "R15": (2.45, 13.20, 270), "R16": (5.70, 1.20, 180), "U1": (7.57, 8.62, 0)}
ISO_RX = {"C1": (5.20, 13.95, 0), "C2": (8.95, 13.95, 180), "R1": (5.45, 15.95, 180), "R2": (8.95, 15.95, 180),
          "R3": (1.70, 10.95, 0), "R4": (2.45, 13.70, 90), "R5": (2.95, 2.20, 270), "R6": (1.70, 8.95, 0),
          "R7": (1.70, 6.95, 0), "R8": (1.70, 4.95, 0), "R9": (12.70, 9.45, 90), "R10": (12.45, 15.70, 0),
          "R11": (12.45, 1.95, 90), "R12": (12.70, 12.95, 270), "R13": (10.45, 2.45, 90), "R14": (5.70, 3.20, 180),
          "R15": (12.70, 5.45, 90), "R16": (8.45, 2.45, 90), "U1": (7.57, 8.62, 0)}
I2CB = {"C1": (0.95, 4.45, 90), "C2": (5.95, 1.45, 180), "R1": (2.20, 7.45, 180), "R2": (2.20, 1.45, 180),
        "U1": (5.40, 4.47, 0)}


def place_iso_blocks(board, groups):
    """The 9 board-to-board buffer blocks in their strip (ISO_ROW, iso_origins), each from its template."""
    org = iso_origins()
    sid = dict(ISO_ROW)
    template_blocks(board, [(n, groups.get(sid[n], []), org[n]) for n in ("ISO1", "ISO2", "ISO3")], ISO_TX)
    template_blocks(board, [(n, groups.get(sid[n], []), org[n]) for n in ("ISO4", "ISO5", "ISO6")], ISO_RX)
    template_blocks(board, [(n, groups.get(sid[n], []), org[n]) for n in ("I2CB1", "I2CB2", "I2CB3")], I2CB)


# Switcher cores (offsets from the section's top-left corner). E = LM2731 VDRV boost: inductor L4 left of
# the IC with its SW pad 3.6 mm from SW (pin 1), the SS14 (D8) anode 2.5 mm below SW, the output caps
# C33/C34 beside the cathode with their GND pads towards the IC's GND pin, input cap C31 at VIN (pin 5).
POWER_CORES = {"E": {"U5": (12.0, 8.0, 0), "L4": (5.0, 8.95, 0), "D8": (11.0, 13.4, 90), "C31": (16.5, 8.0, 90),
                     "C33": (14.6, 13.6, 90), "C34": (18.6, 13.6, 90)},
               # B = TPS54302 +5V buck (datasheet 7.4.1: input and output caps close, SW short, VFB node small and
               # away from SW): L1's SW pad 3 mm from SW (pin 2), the output caps C6/C7 at L1's output end with
               # the isolation jumper JP1 above them, C3 at VIN (pin 3); the FB divider, boot cap and enable
               # divider are placed first at their pins (POWER_WEIGHTS), on the far side of the IC from L1
               "B": {"U1": (14.51, 10.9, 0), "L1": (7.51, 11.0, 180), "C6": (1.41, 7.9, 90), "C7": (1.41, 13.1, 270),
                     # input caps stacked over VIN (pin 3): 100 nF nearest, 10 uF above it
                     "C4": (14.55, 8.3, 0), "C3": (14.55, 5.7, 0),
                     # boot cap under the IC (BOOT pin 6 to the switch node), snubber (DNP) under L1's switch pad
                     "C5": (14.85, 13.6, 180), "R28": (10.55, 16.3, 0), "C46": (13.85, 16.3, 0),
                     # FB divider (with its feed-forward cap) and EN divider in a column right of the IC
                     "R4": (17.85, 7.3, 270), "C8": (19.65, 7.3, 270), "R5": (17.85, 10.4, 270),
                     "R2": (17.85, 13.7, 270), "R3": (19.65, 13.7, 270),
                     # jumper, test point, LED resistor and LED on one +5V line along the top
                     "JP1": (4.6, 2.6, 0), "TP2": (7.55, 2.6, 0), "R6": (10.55, 2.6, 0), "D3": (13.55, 2.6, 180)}}
# A = TPS26600 eFuse (datasheet 12.1: the ILIM, dVdT, IMON, MODE, UVLO and OVP parts close to their pins, the
# 100 nF IN bypass tight to IN and GND)
# A = 12 V input (TPS26600 eFuse, datasheet 12.1 / Figure 71), in the left margin under the jack, absolute board
# positions (x, y, rotation). The eFuse at 180 degrees puts IN (pins 1-2) right under the jack's 12 V pin and OUT
# (15-16) on the far side; the UVLO/OVP divider stacks beside the IN side in pin order (IN, UVLO, OVP, RTN); the
# RTN parts (dVdT, ILIM, IMON) sit in a row under their pins on the RTN island; C44 bypasses IN at the pins. The
# output runs down the board edge to the polyfuse and the C45 - L5 - C1 filter. Every via of the section stays
# left of x 10.9: the TX trunk lanes run down the margin on the front from x 11.5 (route.py stage_trunks).
POWER_A = {"U8": (10.0, 30.6, 180), "C44": (11.0, 25.2, 180), "R27": (10.6, 26.9, 180), "TP15": (7.9, 24.2, 0),
           "TP13": (14.4, 24.0, 0), "R22": (14.9, 27.6, 270), "R23": (14.9, 30.7, 270), "R24": (14.9, 33.8, 270),
           "C43": (4.2, 36.2, 270), "R25": (5.9, 36.2, 270), "R26": (7.6, 36.2, 270), "TP14": (9.9, 36.3, 0),
           "F1": (5.0, 41.2, 270), "C45": (5.0, 46.8, 270), "L5": (9.4, 45.0, 270), "C1": (8.0, 54.6, 270),
           "C2": (4.3, 63.0, 270), "R1": (6.8, 63.0, 270), "D2": (6.8, 66.2, 90), "TP1": (10.0, 63.5, 0)}
POWER_WEIGHTS = {"A": {r"U9508-(ILIM|IMON|dVdT|OVP|UVLO|~\{FLT\})": 4, r"VIN_JACK": 2},
                 "B": {r"FB_5V": 6, r"BOOT_5V": 3, r"EN_5V": 1}}
BOTTOM_ORDER = ["D1", "C", "H", "D2", "E", "G", "B"]  # left to right: hot parts alternate with cool ones


def power_positions():
    """{local reference: (sheet, x, y)} of every part on the two power sheets."""
    pos = {}
    for sheet in SHEET_FILES:
        sch = (REPO / "kicad" / f"{sheet}.kicad_sch").read_text(encoding="utf-8")
        for m in re.finditer(r'\(lib_id "[^"]+"\)\s*\(at ([\d.]+) ([\d.]+)[^)]*\).*?\(property "Reference" "([^"]+)"',
                             sch, re.S):
            pos[m.group(3)] = (sheet, float(m.group(1)), float(m.group(2)))
    return pos


def power_by_section(fps):
    """Power parts, all moved to the back, by the section box they sit in on the power sheets."""
    for fp in fps:
        to_back(fp)
    return power_sections_of(fps)


def power_sections_of(fps):
    """Power parts by the section box they sit in on the power sheets (scripts/power_sections.py); moves nothing."""
    pos = power_positions()
    by = {k: [] for k in SECTIONS}
    for fp in fps:
        k = section_of(*pos.get(local_ref(fp.GetReference()), ("", 0, 0)))
        if k is None:
            raise SystemExit(f"{fp.GetReference()} is outside every power-sheet section")
        by[k].append(fp)
    return by


def template_blocks(board, instances, template):
    """Place every instance of a block from a hand-made template (offsets from the block origin) and
    group it; report parts missing from the template."""
    for name, parts, (x, y) in instances:
        rest = place_template(parts, x, y, template)
        if rest:
            print(f"  {name}: not in the template: {[f.GetReference() for f in rest]}")
        group(board, name, parts)


def adc_origin(k):
    col, odd = (k - 1) // 2, (k - 1) % 2 == 0
    return MARGIN + col * P + 0.2, ADC_Y + (ADC_H + ADC_CH if odd else 0)


def txg_origin(k):
    """TX group k: column (k-1)//2; the even group (rows 4-7) in the upper TX row next to the array, the odd one
    (rows 0-3) below it (common.tx_port)."""
    col, upper = (k - 1) // 2, k % 2 == 0
    return MARGIN + col * P + 0.2, ARRAY_END + TX_TOP + (0 if upper else TXG_H + TX_CH)


def split_analog_ldos(sec):
    """Section D holds both +5VA and -5VA LDOs; split it (by schematic position: -5VA is drawn below)
    into D1 and D2 so the two hot LDOs sit in separate regions."""
    pos = power_positions()
    d = sec.pop("D")
    sec["D1"] = [f for f in d if pos[local_ref(f.GetReference())][2] < D_SPLIT_Y]
    sec["D2"] = [f for f in d if f not in sec["D1"]]


def place_jack(jack, x_edge, y):
    """12 V jack flush with the left board edge, opening facing out (the opening is the end of the body
    away from pad 1), so the cable leaves the edge and the plug cannot lever other parts."""
    best = None
    for ang in (0, 90, 180, 270):
        jack.SetOrientationDegrees(ang)
        bx, _, bw, _ = bbox_mm(jack)
        p1 = next(pd for pd in jack.Pads() if pd.GetNumber() == "1").GetPosition()
        dx = pcbnew.ToMM(p1.x) - (bx + bw / 2)        # pad 1 to the right of the body centre
        if best is None or dx > best[0]:
            best = (dx, ang)
    jack.SetOrientationDegrees(best[1])
    _, _, jw, jh = bbox_mm(jack)
    move_box_to(jack, x_edge, y)
    return jw, jh


def outline(board):
    b = BEVEL
    pts = [(b, 0), (W - b, 0), (W, b), (W, H - b), (W - b, H), (b, H), (0, H - b), (0, b)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(v(x0, y0))
        seg.SetEnd(v(x1, y1))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        board.Add(seg)


def add_fp(board, lib, name, ref, value, x, y, back=False):
    fp = pcbnew.FootprintLoad(str(KICAD_FOOTPRINTS / f"{lib}.pretty"), name)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(v(x, y))
    board.Add(fp)          # add first: flipping a footprint that is not on a board crashes KiCad
    if back:
        to_back(fp)
    return fp


def mounting_holes(board):
    for k, (x, y) in enumerate(HOLES, 1):
        fp = add_fp(board, "MountingHole", "MountingHole_3.2mm_M3_Pad_Via", f"H{k}", "M3", x, y)
        for pad in fp.Pads():
            pad.SetNet(board.FindNet("GND"))


def occupied_back(board):
    return [bbox_mm(f) for f in board.GetFootprints() if f.IsFlipped() or f.GetReference().startswith(("J", "H"))]


def free_spot(board, w, h, near, rect):
    """Free back-side spot (top-left corner) for a w x h box nearest `near`, inside rect."""
    occ = occupied_back(board)
    best = None
    rx, ry, rw, rh = rect
    for j in range(int((rh - h) / 0.5) + 1):
        for i in range(int((rw - w) / 0.5) + 1):
            box = (rx + i * 0.5, ry + j * 0.5, w, h)
            if any(overlaps(box, q) for q in occ):
                continue
            d = (box[0] + w / 2 - near[0]) ** 2 + (box[1] + h / 2 - near[1]) ** 2
            if best is None or d < best[0]:
                best = (d, box)
    return best[1] if best else None


def fiducials(board):
    """Three global fiducials on the back (assembly side) for the pick-and-place camera."""
    for k, near in enumerate(((EDGE + 3, TOP + 1.5 * P), (W - EDGE - 3, TOP + 6.5 * P), (W / 2, H - EDGE - 3)), 1):
        spot = free_spot(board, 3.2, 3.2, near, (EDGE, EDGE, W - 2 * EDGE, H - 2 * EDGE))
        add_fp(board, "Fiducial", "Fiducial_1mm_Mask2mm", f"FID{k}", "Fiducial",
               spot[0] + 1.6, spot[1] + 1.6, back=True)


def gnd_planes(board):
    gnd = board.FindNet("GND")
    e, b = COPPER_EDGE, BEVEL
    for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(gnd)
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)  # PTH: 4 spokes, easy hand soldering
        z.SetThermalReliefGap(mm(0.5))
        z.SetThermalReliefSpokeWidth(mm(0.5))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((b + e, e), (W - b - e, e), (W - e, b + e), (W - e, H - b - e), (W - b - e, H - e),
                     (b + e, H - e), (e, H - b - e), (e, b + e)):
            ol.Append(mm(x), mm(y))
        z.SetZoneName(f"GND {board.GetLayerName(layer)}")
        board.Add(z)


def text(board, s, x, y, size=1.0, layer=pcbnew.B_SilkS, bold=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(v(x, y))
    t.SetLayer(layer)
    t.SetTextSize(v(size, size))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetBold(bold)
    if layer in (pcbnew.B_SilkS, pcbnew.B_Fab):
        t.SetMirrored(True)
    board.Add(t)


def silkscreen(board):
    """Readable silkscreen: references only where a person needs them (connectors, test points, jumpers,
    LEDs, holes); test points show their rail name; every block gets a label; the rest moves to Fab. Values are
    hidden on every layer (user, 2026-10-27: they live in the schematic and the BOM), except the test points'."""
    keep = ("J", "TP", "JP", "H", "FID")     # transducers are named by the CH labels on the front
    for fp in board.GetFootprints():
        ref = fp.Reference()
        r = fp.GetReference()
        is_led = fp.GetValue() == "green"
        if not r.startswith("TP"):
            fp.Value().SetVisible(False)
        if r.startswith("TP"):
            ref.SetVisible(False)
            val = fp.Value()
            val.SetLayer(pcbnew.B_SilkS if fp.IsFlipped() else pcbnew.F_SilkS)
            val.SetVisible(True)
            val.SetTextSize(v(0.9, 0.9))
            val.SetTextThickness(mm(0.15))
        elif r.startswith(keep) or is_led:
            ref.SetTextSize(v(1.0, 1.0))
            ref.SetTextThickness(mm(0.15))
        else:
            ref.SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)


def place_labels(board):
    """Move each visible silkscreen label (references of connectors, jumpers, LEDs; rail names of test
    points) to the first spot around its part (above, below, left, right, then further out) that is clear
    of every other part's courtyard and of the labels already placed; hide it if there is none."""
    fps = list(board.GetFootprints())
    court = {f.GetReference(): bbox_mm(f) for f in fps}
    taken = []
    for fp in fps:
        for fld in (fp.Reference(), fp.Value()):
            if not fld.IsVisible() or fld.GetLayer() not in (pcbnew.B_SilkS, pcbnew.F_SilkS):
                continue
            tb = fld.GetBoundingBox()
            tw, th = pcbnew.ToMM(tb.GetWidth()) + 0.3, pcbnew.ToMM(tb.GetHeight()) + 0.3
            bx, by, bw, bh = court[fp.GetReference()]
            others = [b for r, b in court.items() if r != fp.GetReference()] + taken
            spot = None
            for d in (0.4, 1.4, 2.6, 4.0, 5.5):
                for cx, cy in ((bx + bw / 2, by - d - th / 2), (bx + bw / 2, by + bh + d + th / 2),
                               (bx - d - tw / 2, by + bh / 2), (bx + bw + d + tw / 2, by + bh / 2),
                               (bx - d - tw / 2, by - d - th / 2), (bx + bw + d + tw / 2, by - d - th / 2),
                               (bx - d - tw / 2, by + bh + d + th / 2), (bx + bw + d + tw / 2, by + bh + d + th / 2)):
                    box = (cx - tw / 2, cy - th / 2, tw, th)
                    inside = EDGE / 2 < box[0] and box[0] + tw < W - EDGE / 2 and EDGE / 2 < box[1] and \
                        box[1] + th < H - EDGE / 2
                    if inside and not any(overlaps(box, o) for o in others):
                        spot = (cx, cy, box)
                        break
                if spot:
                    break
            if spot:
                fld.SetPosition(v(spot[0], spot[1]))
                taken.append(spot[2])
            else:
                fld.SetVisible(False)
                print(f"  label of {fp.GetReference()} hidden: no free spot")


def labels(board, groups):
    for n in range(1, 65):
        c, r = divmod(n - 1, 8)
        text(board, f"CH{n:02d}", X0 + c * P, Y0 + r * P + P / 2 - 0.6, 0.8, pcbnew.F_SilkS)  # front, under the can
    for k in range(1, 17):
        x, y = adc_origin(k)
        text(board, f"ADC{k:02d}", x + P / 2, y + ADC_H - 0.9, 0.8, pcbnew.F_SilkS)
        x, y = txg_origin(k)
        text(board, f"TXG{k:02d}", x + P / 2, y + TXG_H - 0.9, 0.8, pcbnew.F_SilkS)
    # front silkscreen is free apart from the transducers: board name and the safety notes go there
    text(board, f"Hybrid 8x8 ultrasonic AESA  rev {REV}  {DATE}", W / 2 - 22, H - EDGE - 2, 1.5, pcbnew.F_SilkS, True)
    text(board, "JLCJLCJLCJLC", W - 38, H - EDGE - 6, 1.0, pcbnew.F_SilkS)  # JLCPCB prints the order number here
    text(board, "12 V DC regulated, centre +, 2 A.  Input protected: 8.6-13.2 V, trips at 1.7 A", W / 2 - 22,
         H - EDGE - 5, 1.0, pcbnew.F_SilkS)
    # Which AXU3EGB header each ribbon goes to (2026-12-07): swapped ribbons would put FPGA outputs on the pins this
    # board ties to GND. Back silkscreen, beside each header's outer end (between it and the corner hole).
    for ref, lines, side in (("J9901", ("to AXU3EGB J46", "TX, mics"), -1), ("J9902", ("to AXU3EGB J45", "ADCs, I2C"), 1)):
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            continue
        bb = fp.GetBoundingBox(False)
        x = pcbnew.ToMM(bb.GetLeft()) - 11.5 if side < 0 else pcbnew.ToMM(bb.GetRight()) + 12.0
        y = pcbnew.ToMM(bb.GetTop()) + 4.0
        for k, s in enumerate(lines):
            text(board, s, x, y + 2.2 * k, 1.0, pcbnew.B_SilkS)
    text(board, "TX drive 15 V: remove shunt J9502 to switch all transmitters off", W / 2 - 22, H - EDGE - 7.5,
         1.0, pcbnew.F_SilkS)
    text(board, "<- 12 V in", 16, ADC_Y - 6, 1.0, pcbnew.F_SilkS)


# Front waveguide (docs/waveguide.md): its base sockets reach 6.65 mm beyond the outer element centres (can
# radius 4.9 + 0.25 clearance + 1.5 wall). Its outline and a seal ring around each mic hole (the mic ducts'
# gaskets) go on the front silkscreen, so the waveguide is fitted the right way round (CH01 top left).
WG_EXTENT = 6.65
MIC_RING_R = 3.5


def waveguide_silk(board):
    def seg(x0, y0, x1, y1):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(v(x0, y0))
        s.SetEnd(v(x1, y1))
        s.SetLayer(pcbnew.F_SilkS)
        s.SetWidth(mm(0.15))
        board.Add(s)
    x0, y0 = X0 - WG_EXTENT, Y0 - WG_EXTENT
    x1, y1 = X0 + 7 * P + WG_EXTENT, Y0 + 7 * P + WG_EXTENT
    for a, b_ in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        seg(*a, *b_)
    seg(x0, y0 + 4.0, x0 + 4.0, y0)                       # corner mark at CH01
    text(board, "waveguide base, CH01 at this corner", x0 + 24.0, y0 - 1.3, 0.8, pcbnew.F_SilkS)
    for f in board.GetFootprints():
        port = [p for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]
        if f.GetReference().startswith("MK") and port:      # centred on the sound port hole, not the origin
            c = pcbnew.PCB_SHAPE(board)
            c.SetShape(pcbnew.SHAPE_T_CIRCLE)
            c.SetCenter(port[0].GetPosition())
            c.SetEnd(port[0].GetPosition() + v(MIC_RING_R, 0))
            c.SetLayer(pcbnew.F_SilkS)
            c.SetWidth(mm(0.15))
            board.Add(c)


# JLCPCB JLC04161H-7628 (1.6 mm): 1 oz outer, 0.5 oz inner copper, one 7628 prepreg each side of a 1.065 mm
# core; ENIG (user, 2026-10-24: flat pads for the 0.5 mm-pitch QFNs and the hand-soldered transducers).
STACKUP = [("F.SilkS", "Top Silk Screen", None, None), ("F.Paste", "Top Solder Paste", None, None),
           ("F.Mask", "Top Solder Mask", 0.01, None), ("F.Cu", "copper", 0.035, None),
           ("dielectric 1", "prepreg", 0.2104, ("7628", 4.4)), ("In1.Cu", "copper", 0.0152, None),
           ("dielectric 2", "core", 1.065, ("FR4", 4.6)), ("In2.Cu", "copper", 0.0152, None),
           ("dielectric 3", "prepreg", 0.2104, ("7628", 4.4)), ("B.Cu", "copper", 0.035, None),
           ("B.Mask", "Bottom Solder Mask", 0.01, None), ("B.Paste", "Bottom Solder Paste", None, None),
           ("B.SilkS", "Bottom Silk Screen", None, None)]


def write_stackup(path):
    """The board's physical stackup (impedance calculator, 3D thickness, fabrication notes)."""
    s = ["\t\t(stackup"]
    for name, typ, th, diel in STACKUP:
        s.append(f'\t\t\t(layer "{name}"\n\t\t\t\t(type "{typ}")')
        if diel:
            s.append('\t\t\t\t(color "FR4 natural")')
        if th:
            s.append(f"\t\t\t\t(thickness {th})")
        if diel:
            s.append(f'\t\t\t\t(material "{diel[0]}")\n\t\t\t\t(epsilon_r {diel[1]})\n\t\t\t\t(loss_tangent 0.02)')
        s.append("\t\t\t)")
    s += ['\t\t\t(copper_finish "ENIG")', "\t\t\t(dielectric_constraints no)", "\t\t)"]
    t = path.read_text(encoding="utf-8")
    assert "(stackup" not in t
    t = t.replace("\t(setup\n", "\t(setup\n" + "\n".join(s) + "\n", 1)
    path.write_text(t, encoding="utf-8")


def netclasses():
    """Net classes and the rules JLCPCB can build, written into the project file."""
    pro = json.loads(PRO.read_text(encoding="utf-8"))
    base = pro["net_settings"]["classes"][0]

    order = ["HighCurrent", "Power", "Drive", "Analog", "Clock"]

    def cls(name, track, clear, via_d=0.6, via_drill=0.3):
        c = dict(base)
        c.update(name=name, track_width=track, clearance=clear, via_diameter=via_d, via_drill=via_drill,
                 priority=order.index(name) + 1)        # fixed, so the project file is the same on every run
        return c
    base.update(track_width=0.2, clearance=0.2)   # 0.2 keeps 0.6 mm vias 0.5 mm apart hole to hole (JLC)
    pro["net_settings"]["classes"] = [
        base,
        cls("HighCurrent", 1.0, 0.25, 0.8, 0.4),  # up to 1.4 A, eFuse breaker at 1.74 A (3 A peak on SW_5V): 1 mm keeps the rise and loss low
        cls("Power", 0.5, 0.2, 0.8, 0.4),       # rails and regulator nodes
        cls("Drive", 0.3, 0.2),                 # 15 V gate-driver outputs (lanes 0.2 mm; IPC-2221: 0.13 mm at 15 V)
        cls("Analog", 0.25, 0.2),               # receiver outputs to the ADCs (lanes 0.2 mm)
        cls("Clock", 0.25, 0.2),                # buffered clocks: about 61 ohm, matched to 74LVC2G17 (~25 ohm) + 33 R
    ]
    pro["net_settings"]["netclass_patterns"] = [
        {"netclass": "HighCurrent", "pattern": p} for p in
        ("VIN", "+5V", "/Power*/VIN_JACK", "/Power*/VIN_PROT", "/Power*/VIN_F", "/Power*/5V_REG", "/Power*/SW_5V")] + [
        # the other rails, regulator outputs and switch nodes; feedback, enable and NR nodes stay thin (Default)
        {"netclass": "Power", "pattern": p} for p in
        ("+5VA", "-5VA", "+6V5", "-6V5", "+3V3", "+3V3A", "3V3_MIC", "VDRV", "/Power*/*_REG", "/Power*/SW_*",
         "/Power*/-6V5_F")] + [
        {"netclass": "Drive", "pattern": "DRV*"},
        {"netclass": "Drive", "pattern": "/Transceivers/CH*/XD"},
        {"netclass": "Analog", "pattern": "RX*"},
        {"netclass": "Clock", "pattern": "*_BCLK*"}, {"netclass": "Clock", "pattern": "*_FSYNC*"},
        {"netclass": "Clock", "pattern": "*_SCK*"}, {"netclass": "Clock", "pattern": "*_LATCH*"},
        {"netclass": "Clock", "pattern": "MIC_CLK*"}]
    rules = pro["board"]["design_settings"]["rules"]
    rules.update(min_track_width=0.127, min_clearance=0.127, min_via_diameter=0.45, min_through_hole_diameter=0.2,
                 min_hole_clearance=0.25, min_copper_edge_clearance=COPPER_EDGE, min_text_height=0.8,
                 min_text_thickness=0.15)
    PRO.write_text(json.dumps(pro, indent=2), encoding="utf-8")


# Library footprints whose 3D model is missing from KiCad 10's library get the stock model of a part with the
# same body (sizes from the datasheets). Pad-only footprints (test pads, solder jumpers, fiducials, mounting
# holes) have no body. The project's own footprints carry their models (kicad/aesa.3dshapes, make_3d.py).
MODEL_SUBST = {
    "Fuse_1812_4532Metric": "Resistor_SMD.3dshapes/R_1812_4532Metric.step",  # 4.5 x 3.2 mm chip
    "L_Bourns_SRN8040TA": "Inductor_SMD.3dshapes/L_Sunlord_SWPA8040S.step",  # 8 x 8 x 4 mm
    "VQFN-24-1EP_4x4mm_P0.5mm_EP2.45x2.45mm_ThermalVias":
        "Package_DFN_QFN.3dshapes/Texas_RGE0024C_VQFN-24-1EP_4x4mm_P0.5mm_EP2.1x2.1mm.step",
    "Knowles_LGA-5_3.5x2.65mm": "Sensor_Audio.3dshapes/Knowles_SPH0645LM4H-6_3.5x2.65mm.step",  # 3.5 x 2.65 x 1
    # same body, pitch and pad count (KiCad has no model under the thermal-via footprints' own names)
    "QFN-20-1EP_3.5x3.5mm_P0.5mm_EP2x2mm_ThermalVias":
        "Package_DFN_QFN.3dshapes/Texas_VQFN-RGR-20-1EP_3.5x3.5mm_Pitch0.5mm.step",
    "Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias": "Package_SO.3dshapes/HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm.step",
    "WSON-12-1EP_4x4mm_P0.5mm_EP2.6x3mm_ThermalVias": "Package_DFN_QFN.3dshapes/DFN-12-1EP_4x4mm_P0.5mm_EP2.66x3.38mm.step",
}


def fix_models(board):
    for fp in board.GetFootprints():
        sub = MODEL_SUBST.get(str(fp.GetFPID().GetLibItemName()))
        if not sub:
            continue
        if not len(fp.Models()):
            fp.Models().push_back(pcbnew.FP_3DMODEL())
        fp.Models()[0].m_Filename = "${KICAD10_3DMODEL_DIR}/" + sub


def main(args=()):
    """Build and place the board. If kicad/aesa.kicad_pcb already has hand work (parts placed differently from
    this script, or any tracks, vias or zones), nothing is written unless --keep (keep that work; only parts new
    to the schematic are placed) or --fresh (discard it). --out=PATH writes somewhere else."""
    from common import board_open
    keep, fresh = "--keep" in args, "--fresh" in args
    out = Path(next((a.split("=", 1)[1] for a in args if a.startswith("--out=")), PCB)).resolve()
    if keep and fresh:
        raise SystemExit("--keep or --fresh, not both")
    if board_open(out):
        raise SystemExit(f"{out.name} is open in KiCad: close it first (this script rewrites the file)")
    old = old_text = None
    if PCB.exists() and not fresh:
        old_text = PCB.read_text(encoding="utf-8")
        ob = pcbnew.LoadBoard(str(PCB))
        old = placement_of(ob)
        del ob
    NET.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "-o", str(NET), str(REPO / "kicad" / "aesa.kicad_sch")],
                   check=True, capture_output=True)
    board, info, missing = build_board(NET)
    if missing:
        raise SystemExit(f"missing footprints: {missing}")
    board.SetCopperLayerCount(4)
    for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):  # GND planes: "power" layers, so no autorouter cuts them
        board.SetLayerType(layer, pcbnew.LT_POWER)
    board.GetDesignSettings().SetBoardThickness(mm(1.6))
    outline(board)
    groups = {}
    for fp in board.GetFootprints():
        groups.setdefault(sid_of(fp.GetReference()), []).append(fp)

    # ---- channel blocks. Channels are numbered down the columns (CH n: column (n-1)//8, row (n-1)%8), so
    # each column of 8 elements is driven by the two TX groups below it and read by the two ADCs above it:
    # every DRV and RX run is a straight lane on the front copper of its own column (route.py). The cell is
    # the hand-made CHANNEL template on the back (scripts/cell_design.py checks it with its routing).
    def cell(n):
        c, r = divmod(n - 1, 8)
        return X0 + c * P, Y0 + r * P

    cx, cy = cell(1)
    parts1 = groups.get(1, [])
    ls1 = next(f for f in parts1 if f.GetReference().startswith("LS"))
    ls1.SetPosition(v(cx, cy))
    left = place_template([f for f in parts1 if f is not ls1], cx, cy, CHANNEL)
    if left:
        raise SystemExit(f"channel parts missing from the template: {[f.GetReference() for f in left]}")
    insts = []
    for n in range(1, 65):
        x, y = cell(n)
        for f in groups.get(n, []):
            if f.GetReference().startswith("LS"):
                f.SetPosition(v(x, y))
        insts.append((f"CH{n:02d}", [f for f in groups.get(n, []) if not f.GetReference().startswith("LS")], (x, y)))
    block_copy(insts)
    for n in range(1, 65):
        group(board, f"CH{n:02d}", groups.get(n, []))

    # ---- top edge: ribbon headers side by side in the middle (cables leave straight), their pull
    # resistors and the clock buffers right below them
    hdr = groups.get(99, [])
    for fp in hdr:
        to_back(fp)
    jh = {}
    for ref, x in (("J9901", HDR_X), ("J9902", HDR_X + HDR_W + HDR_GAP)):
        fp = next(f for f in hdr if f.GetReference() == ref)
        fp.SetOrientationDegrees(90)
        move_box_to(fp, x, EDGE)
        jh[ref] = bbox_mm(fp)
    hdr_bottom = max(b[1] + b[3] for b in jh.values())
    obstacles = [bbox_mm(f) for f in hdr if f.GetReference().startswith("J")]
    place_near([f for f in hdr if not f.GetReference().startswith("J")],
               (HDR_X, hdr_bottom + 0.3, 2 * HDR_W + HDR_GAP, 5.5), "header pulls", obstacles)
    group(board, "Headers", hdr)
    # Clock buffers (docs/routing_and_emi.md, decisions 1 and 2, user 2026-10-24): the ADC and mic buffers stay
    # under the headers, each ADC buffer above the half of the ADC rows it feeds (BCLK/FSYNC A/B left, C/D
    # right), the two mic buffers at the ends (CLKB9: mics 1-4 on the left side, CLKB10: mics 5-8 on the
    # right, one output per mic pair); the four TX buffers (SCK and LATCH, A/B and C/D) sit in a band under the TX rows,
    # centred under the 8 TX groups each one drives. So only the two FPGA lines TX_SCK/TX_LATCH (DRIVE 4,
    # slow edges) make the 300 mm run; the buffered 1 ns edges stay within about 60 mm of their loads.
    cw = (2 * HDR_W + HDR_GAP) / 6
    clk_pos = {j: (HDR_X + k * cw + (cw - CLK_W) / 2, hdr_bottom + 6.0 + ISO_BAND_H) for k, j in
               enumerate((9, 5, 7, 6, 8, 10))}
    for j, xc in ((1, MARGIN + 2 * P), (3, MARGIN + 2 * P), (2, MARGIN + 6 * P), (4, MARGIN + 6 * P)):
        clk_pos[j] = (xc - CLK_W - 0.5 if j in (1, 2) else xc + 0.5, CLK_BAND_Y)
    place_block(board, [(f"CLKB{j}", groups.get(130 + j, []), clk_pos[j]) for j in range(1, 11)],
                (CLK_W, CLK_H), "clk_buf")
    # ADC k reads CH 4k-3 .. 4k = column (k-1)//2; the odd one (rows 0-3) sits in the row next to the array
    template_blocks(board, [(f"ADC{k:02d}", groups.get(70 + k, []), adc_origin(k)) for k in range(1, 17)], ADC)

    # ---- power: 12 V input in the top-left corner (all cables on the top edge), the quiet +3V3A and
    # +3V3 LDOs in the top-right corner next to the ADCs they feed, everything else at the bottom
    pwr = groups.get(95, [])
    sec = power_by_section(pwr)
    jack = next(f for f in sec["A"] if f.GetReference() == "J9501")
    sec["A"].remove(jack)
    jw, jhh = place_jack(jack, 0.0, 6 + HOLE_KEEP + 0.5 + ISO_BAND_H)     # beside the buffer strip
    jb = bbox_mm(jack)
    rest = place_template(sec["A"], 0.0, ISO_BAND_H, POWER_A)           # the input section's fixed layout
    if rest:
        place_near(rest, [(EDGE, ADC_Y - 0.5, MARGIN - EDGE - 0.5, TOP + 0.4 * P - ADC_Y - 0.5)], "power A",
                   [(jb[0] - GAP, jb[1] - GAP, jb[2] + 2 * GAP, jb[3] + 2 * GAP)] + [bbox_mm(f) for f in sec["A"]
                                                                                     if f not in rest])
    xr = HDR_X + 2 * HDR_W + HDR_GAP + 0.5
    wr = (W - EDGE - xr - 4.0) / 2           # +3V3A and +3V3 LDOs in separate halves, 4 mm apart (heat)
    yi = EDGE + ISO_BAND_H
    place_near(sec["I"], (xr, yi, wr, ADC_Y - yi - 0.5), "power I (+3V3A)")
    left = place_near(sec["F"], (xr + wr + 4.0, yi, wr, ADC_Y - yi - 0.5), "power F (+3V3)")
    if left:                                 # the corner hole and C51 fill F's box: the rest goes in the gap
        place_near(left, (xr + wr + 0.5, yi, 3.5, ADC_Y - yi - 0.5), "power F (+3V3), gap",
                   [bbox_mm(f) for f in sec["I"] + sec["F"] if f not in left])
    yt = ARRAY_END + TX_TOP
    yp = CLK_BAND_Y + CLK_H + 1.0          # power row below the TX clock-buffer band
    split_analog_ldos(sec)
    # scope-ground test points spread over the board: between the ribbon headers, both array sides (in the
    # gap between mics 1 and 2; the mid-side holes sit between mics 2 and 3), right margin of the TX rows
    for ref, (x, y) in {"TP9516": (W / 2, EDGE + 4.0), "TP9517": (MARGIN / 2, TOP + 2.0 * P),
                        "TP9518": (W - MARGIN / 2, TOP + 2.0 * P), "TP9519": (W - MARGIN / 2, yt + TX_H / 2)}.items():
        fp = next(f for f in sec["G"] if f.GetReference() == ref)
        sec["G"].remove(fp)
        fp.SetPosition(v(x, y))
    area ={k: sum(bbox_mm(f)[2] * bbox_mm(f)[3] for f in sec[k]) for k in BOTTOM_ORDER}
    gap = 3.0
    avail = W - 2 * EDGE - gap * (len(BOTTOM_ORDER) - 1)
    widths = {k: max(10.0, avail * area[k] / sum(area.values())) for k in BOTTOM_ORDER}
    scale = avail / sum(widths.values())
    x = EDGE
    for k in BOTTOM_ORDER:
        w = widths[k] * scale
        if k in POWER_CORES:   # switcher with a hand-made core (switch loop per the datasheet layout)
            core = [f for f in sec[k] if local_ref(f.GetReference()) in POWER_CORES[k]]
            place_template(core, x, yp, POWER_CORES[k])
            place_near([f for f in sec[k] if f not in core], (x, yp, w, H - EDGE - yp), f"power {k}",
                       obstacles=[bbox_mm(f) for f in core], fixed=core, weights=POWER_WEIGHTS.get(k))
        else:
            place_near(sec[k], (x, yp, w, H - EDGE - yp), f"power {k}")
        x += w + gap
    for k, fps in power_sections_of(pwr).items():
        group(board, POWER_GROUPS[k], fps)

    # ---- mic blocks: 4 down each side of the array (bottom-port: the port hole goes through the board)
    place_block(board, [(f"MIC{m}", groups.get(140 + m, []),
                         (EDGE if m <= 4 else W - MARGIN + 0.5, TOP + (2 * ((m - 1) % 4) + 0.4) * P))
                        for m in range(1, 9)], (MARGIN - EDGE - 0.5, P * 1.2), "mic")

    # ---- board-to-board buffers (sheets isolation_tx / isolation_rx): one row in the strip under the ribbon
    # headers; each block laid out once, copied to its other instances and grouped
    place_iso_blocks(board, groups)

    # ---- TX group blocks (2 rows of 8) and the enable buffers in the left margin
    # TX group k drives CH 4k-3 .. 4k = column (k-1)//2; the odd one (rows 0-3) next to the array.
    # Drivers' DRV outputs pulled towards the array (top), the 595's serial inputs towards the bottom.
    template_blocks(board, [(f"TXG{k:02d}", groups.get(100 + k, []), txg_origin(k)) for k in range(1, 17)], TXG)
    # enable buffers beside the TX rows (two per row), clear of the bus channels under them
    template_blocks(board, [(f"TXEN{j}", groups.get(120 + j, []),
                             (EDGE, yt + ((j - 1) // 2) * (TXG_H + TX_CH) + ((j - 1) % 2) * TXG_H / 2))
                            for j in range(1, 5)], TXEN)

    leftovers = [f.GetReference() for k, fs in groups.items() if k is None for f in fs]
    if leftovers:
        print("  not placed (no sheet id):", leftovers[:10])
    mounting_holes(board)
    fiducials(board)
    silkscreen(board)
    place_labels(board)
    # the TX power shunt is named in the front safety note: label it on the front, above its pins
    j2 = next(f for f in board.GetFootprints() if f.GetReference() == "J9502")
    ref = j2.Reference()
    ref.SetLayer(pcbnew.F_SilkS)
    ref.SetMirrored(False)
    ref.SetVisible(True)
    ref.SetTextAngleDegrees(0)
    ref.SetPosition(v(pcbnew.ToMM(j2.GetPosition().x), bbox_mm(j2)[1] - 1.0))
    labels(board, groups)
    waveguide_silk(board)
    gnd_planes(board)
    fix_models(board)
    blocks = []
    if old is not None and not fresh:
        moved, blocks = moved_parts(old, board), copper_blocks(old_text)
        if (moved or blocks) and not keep:
            raise SystemExit(f"{PCB.relative_to(REPO)} has hand work: {len(moved)} parts placed differently from "
                             f"this script ({', '.join(moved[:8])}{' ...' if len(moved) > 8 else ''}) and "
                             f"{len(blocks)} tracks, vias and zones. Nothing written. Run again with --keep to "
                             "keep them (only new parts get the script's placement) or --fresh to discard them.")
        if keep:
            kept, new = restore_placement(old, board)
            print(f"  kept the placement of {kept} parts; {new} new parts placed by the script")
    board.Save(str(out))
    write_stackup(out)
    if blocks and keep:
        n, dropped = keep_copper(blocks, out, {str(k) for k in board.GetNetsByName().keys()})
        print(f"  kept {n} tracks, vias and zones" + (f"; dropped those on nets that are gone: {dropped}"
                                                      if dropped else ""))
    netclasses()
    print(f"{out.relative_to(REPO) if out.is_relative_to(REPO) else out}: {len(board.GetFootprints())} footprints, "
          f"board {W:.0f} x {H:.0f} mm, pitch {P} mm")


if __name__ == "__main__":
    main(sys.argv[1:])
