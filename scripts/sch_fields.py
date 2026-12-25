"""Place Reference/Value fields of a KiCad schematic so they don't overlap (cosmetic only).

KiCad's and the MCP server's auto-placement stack both fields on top of each other for
rotated two-pin parts. This applies simple rules per part type instead. Connectivity is
never touched: only the (at ...) of the Reference and Value properties and their
justification change.

  python scripts/sch_fields.py kicad/channel.kicad_sch [--vertical] [REF=dx,dy,dx2,dy2 ...]

--only changes just the parts given as overrides (for hand-placed sheets).

--vertical writes the fields of upright two-pin parts as vertical text beside the body
(reference left, value right), for dense sheets where parts sit about 10 mm apart. The text starts
just below the top pin and runs down, so it never crosses the wire at the top of the part (where net
labels sit) however long the value is.

Optional overrides give the Reference offset (dx,dy) and Value offset (dx2,dy2) from the
symbol origin, left-justified, for parts the rules don't suit.
REF#UNIT=... applies to one unit of a multi-unit part, before a plain REF=... override.
"""

import re
import sys
from common import block_end

VERTICAL = False
ONLY = False  # --only: move just the parts named in the overrides
TWO_PIN = ("R", "C", "C_Polarized", "L", "L_Ferrite", "Polyfuse")
DIODES = ("D_Schottky", "D")  # drawn horizontal at rotation 0


def blocks(lines):
    """Yield (start, end) line indexes of top-level placed symbols."""
    i = 0
    while i < len(lines):
        if lines[i] == "\t(symbol":
            j = block_end(lines, i)
            yield i, j
            i = j
        i += 1


def body_boxes(text):
    """{lib_id: (xmin, ymin, xmax, ymax)} of each embedded symbol's rectangle (library
    coordinates, y up). Symbols drawn without a rectangle are left out."""
    boxes = {}
    i = text.index("(lib_symbols")
    lib = text[i: text.index("\n\t)", i)]  # the embedded symbols only, not the drawing after them
    for m in re.finditer(r'\n\t\t\(symbol "([^"]+)"', lib):
        nxt = lib.find('\n\t\t(symbol "', m.end())
        part = lib[m.end(): nxt if nxt > 0 else len(lib)]
        r = re.search(r"\(rectangle\s+\(start ([\d.\-]+) ([\d.\-]+)\)\s+\(end ([\d.\-]+) ([\d.\-]+)\)", part)
        if r:
            a, b, c, d = (float(v) for v in r.groups())
            boxes[m.group(1)] = (min(a, c), min(b, d), max(a, c), max(b, d))
    return boxes


def unit_extents(text):
    """{(lib_id, unit): (gxmax, ytop)} for each embedded symbol's unit, in library coordinates (y up): the
    right edge of its drawing (pins left out) and the top of drawing and pins together. Graphics common to
    every unit (sub-symbol unit 0) count for each unit."""
    i = text.index("(lib_symbols")
    lib = text[i: text.index("\n\t)", i)]  # the embedded symbols only, not the drawing after them
    out = {}
    for m in re.finditer(r'\n\t\t\(symbol "([^"]+)"', lib):
        nxt = lib.find('\n\t\t(symbol "', m.end())
        part = lib[m.end(): nxt if nxt > 0 else len(lib)]
        name = m.group(1).split(":")[-1]
        per = {}   # unit -> ([graphic x], [graphic and pin y])
        for sm in re.finditer(r'\(symbol "' + re.escape(name) + r'_(\d+)_\d+"', part):
            end = part.find('(symbol "' + name + "_", sm.end())
            sub = part[sm.end(): end if end > 0 else len(part)]
            gx, ys = per.setdefault(int(sm.group(1)), ([], []))
            pins = [(float(a), float(b)) for a, b in
                    re.findall(r"\(pin \w+ \w+\s+\(at ([\d.\-]+) ([\d.\-]+) [\d.\-]+\)", sub)]
            ys += [y for _, y in pins]
            nopin = re.sub(r"\(pin \w+ \w+.*", "", sub, flags=re.S)  # graphics come before the pins
            for a, b in re.findall(r"\((?:xy|start|end|center|mid) ([\d.\-]+) ([\d.\-]+)\)", nopin):
                gx.append(float(a))
                ys.append(float(b))
        common = per.pop(0, ([], []))
        for u, (gx, ys) in per.items():
            gx, ys = gx + common[0], ys + common[1]
            if gx and ys:
                out[(m.group(1), u)] = (max(gx), max(ys))
        if not per and common[0] and common[1]:
            out[(m.group(1), 1)] = (max(common[0]), max(common[1]))
    return out


BOXES = {}
UNITS = {}


def rule(lib_id, rot, unit):
    """Return ((dx, dy, justify[, angle]), ...) for Reference and Value.

    angle, when given, is the field angle relative to the symbol; otherwise text is
    kept horizontal."""
    name = lib_id.split(":")[1]
    if lib_id.startswith("power:"):
        if rot in (90, 270):  # sideways (GND only): the name past the tip, read across. Field angle 90
            # undoes the symbol's turn; at 90 KiCad then mirrors the justification, so "right" reads
            # left-anchored past a tip pointing right (rot 90) and right-anchored past one pointing left.
            return (None, (4.5 if rot == 90 else -4.5, 0, "right", 90))
        down = name.startswith("GND")  # every rail symbol, negative ones too, points up from its pin
        if rot == 180:
            down = not down
        dy = 5.08 if down else -3.81
        return (None, (0, dy, "center"))
    if name in TWO_PIN:
        if rot in (90, 270):  # horizontal body: ref above, value below
            return ((0, -2.54, "center"), (0, 2.54, "center"))
        if VERTICAL:  # 90-degree text: "right" anchors its top end, so it runs down from there
            dx = {"C_Polarized": 3.81, "C": 3.05}.get(name, 2.54)  # clear of the body (C: plates 4 mm wide)
            return ((-dx, -2.54, "right", 90), (dx, -2.54, "right", 90))
        return ((2.54, -1.27, "left"), (2.54, 1.27, "left"))
    if name in DIODES and rot in (0, 180):  # horizontal diode: ref above, value below
        return ((0, -2.54, "center"), (0, 2.54, "center"))
    if name.startswith("BAV99"):
        if rot == 180:
            return ((0, 5.08, "center"), (0, 7.62, "center"))
        return ((3.81, 3.81, "left"), (3.81, 6.35, "left"))
    if name.startswith("Speaker"):
        return ((5.08, -5.08, "left"), (-5.08, 12.7, "left"))
    if lib_id.startswith("Amplifier_Operational"):
        if unit == 3:  # power unit: text to the left of the pins
            return ((-3.81, -1.27, "right"), (-3.81, 1.27, "right"))
        return ((5.08, -6.35, "left"), (5.08, 7.62, "left"))
    if lib_id in BOXES and rot == 0:  # IC: right of the body's corner, above the top pins (clear of them)
        xmax, ytop = UNITS.get((lib_id, unit), BOXES[lib_id][2:])
        return ((xmax + 1.27, -ytop - 4.45, "left"), (xmax + 1.27, -ytop - 1.91, "left"))
    return ((2.54, -1.27, "left"), (2.54, 1.27, "left"))


def set_field(block, prop, x, y, justify, angle=0):
    """Rewrite the (at ...) and justification of one property inside a symbol block."""
    start = next(k for k, l in enumerate(block) if l.strip().startswith(f'(property "{prop}"'))
    end = block_end(block, start)
    for k in range(start, end + 1):
        if block[k].strip().startswith("(at "):
            block[k] = re.sub(r"\(at [^)]*\)", f"(at {x:.2f} {y:.2f} {angle})", block[k])
        if block[k].strip().startswith("(justify"):
            block[k] = ""
    if justify != "center":
        for k in range(start, end + 1):
            if block[k].strip() == "(effects":
                indent = block[k][: len(block[k]) - len(block[k].lstrip())]
                block.insert(k + 1, f"{indent}\t(justify {justify})")
                break


def main(path, overrides):
    text = open(path, encoding="utf-8").read()
    BOXES.update(body_boxes(text))
    UNITS.update(unit_extents(text))
    lines = text.split("\n")
    out, last = [], 0
    for s, e in blocks(lines):
        block = lines[s:e + 1]
        text = "\n".join(block)
        lib_id = re.search(r'\(lib_id "([^"]+)"\)', text).group(1)
        x, y, rot = (float(v) for v in re.search(r"\n\t\t\(at ([\d.\-]+) ([\d.\-]+) ([\d.\-]+)\)", text).groups())
        unit = int(re.search(r"\(unit (\d+)\)", text).group(1))
        ref = re.search(r'\(property "Reference" "([^"]+)"', text).group(1)
        key = f"{ref}#{unit}" if f"{ref}#{unit}" in overrides else ref   # REF#UNIT: one unit of the part only
        if ONLY and key not in overrides:
            continue  # leave hand-placed fields alone
        ref_rule, val_rule = rule(lib_id, int(rot), unit)
        # Field angles are stored relative to the symbol: undo its rotation so text reads horizontally.
        angle = int(rot) % 180
        if key in overrides:
            a, b, c, d = overrides[key]
            ref_rule, val_rule = (a, b, "left"), (c, d, "left")
        if ref_rule:
            a = ref_rule[3] if len(ref_rule) > 3 else angle
            set_field(block, "Reference", x + ref_rule[0], y + ref_rule[1], ref_rule[2], a)
        if val_rule:
            a = val_rule[3] if len(val_rule) > 3 else angle
            set_field(block, "Value", x + val_rule[0], y + val_rule[1], val_rule[2], a)
        out += lines[last:s] + [l for l in block if l != ""]
        last = e + 1
    out += lines[last:]
    open(path, "w", encoding="utf-8").write("\n".join(out))


if __name__ == "__main__":
    ov = {}
    if "--vertical" in sys.argv:
        sys.argv.remove("--vertical")
        VERTICAL = True
    if "--only" in sys.argv:
        sys.argv.remove("--only")
        ONLY = True
    for arg in sys.argv[2:]:
        r, v = arg.split("=")
        ov[r] = tuple(float(t) for t in v.split(","))
    main(sys.argv[1], ov)
