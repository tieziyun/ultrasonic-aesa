"""Check that no note (free text) on a schematic sheet overlaps the drawing: wires, labels, part bodies, part texts
or another note. Cosmetic, read-only.

  python scripts/sch_note_check.py kicad/power.kicad_sch [more sheets]

Text extents are estimated from the character count (KiCad's stroke font, bold: about 0.92 x the size per
character, the same figure build_cells.py wraps at). Part bodies come from the symbol drawings embedded in the
sheet (rectangles, lines, circles, arcs and pins). Prints each overlap and exits 1 if there is any.
"""
import math
import re
import sys

TOK = re.compile(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()"]+')
CHAR_W = 0.92  # advance per character, in units of the font size
PAD = 0.25     # mm of clearance a note must keep


def sexp(s):
    st = [[]]
    for t in TOK.findall(s):
        if t == "(":
            st.append([])
        elif t == ")":
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(t[1:-1] if t.startswith('"') else t)
    return st[0][0]


def kids(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def kid(node, key):
    k = kids(node, key)
    return k[0] if k else None


def font_size(node):
    eff = kid(node, "effects")
    f = kid(eff, "font") if eff else None
    sz = kid(f, "size") if f else None
    return float(sz[1]) if sz else 1.27


def hidden(node):
    eff = kid(node, "effects")
    return bool(eff and (["hide", "yes"] in eff or "hide" in eff)) or ["hide", "yes"] in node


def justify(node):
    eff = kid(node, "effects")
    j = kid(eff, "justify") if eff else None
    return set(j[1:]) if j else set()


def text_box(x, y, ang, txt, size, just):
    """Axis-aligned box of a text item (KiCad: y down; angles 0/90/180/270)."""
    w, h = len(txt) * size * CHAR_W, size * 1.25
    # along-text extent
    if "left" in just:
        a0, a1 = 0, w
    elif "right" in just:
        a0, a1 = -w, 0
    else:
        a0, a1 = -w / 2, w / 2
    # across-text extent (up = negative y for horizontal text)
    if "bottom" in just:
        c0, c1 = -h, 0.3 * size
    elif "top" in just:
        c0, c1 = 0, h
    else:
        c0, c1 = -h / 2, h / 2
    ang = int(float(ang)) % 360
    if ang in (0, 180):
        if ang == 180:
            a0, a1 = -a1, -a0
        return (x + a0, y + c0, x + a1, y + c1)
    # vertical text reads upwards (90) : along-text goes to -y
    if ang == 90:
        return (x + c0, y - a1, x + c1, y - a0)
    return (x - c1, y + a0, x - c0, y + a1)


def shown(ang, just, rot):
    """How KiCad draws a field of a rotated symbol: the file stores the field's angle as if the symbol were not
    turned. On a symbol turned 90 or 270 degrees a 90-degree field reads horizontally and a 0-degree one vertically;
    turned 90 or 180, left and right justification swap (a left-justified field is anchored at its right end)."""
    rot = int(float(rot)) % 360
    ang = int(float(ang)) % 360
    if rot in (90, 270):
        ang = 0 if ang in (90, 270) else 90
    if rot in (90, 180):
        swap = {"left": "right", "right": "left"}
        just = {swap.get(w, w) for w in just}
    return ang, just


def lib_shapes(lib):
    """Points of a library symbol's body and pins, in library coordinates (y up)."""
    pts = []

    def walk(n):
        for c in n:
            if not isinstance(c, list) or not c:
                continue
            if c[0] == "rectangle":
                for k in ("start", "end"):
                    p = kid(c, k)
                    pts.append((float(p[1]), float(p[2])))
            elif c[0] in ("polyline", "bezier"):
                for p in kids(kid(c, "pts"), "xy"):
                    pts.append((float(p[1]), float(p[2])))
            elif c[0] == "circle":
                ctr, r = kid(c, "center"), float(kid(c, "radius")[1])
                cx, cy = float(ctr[1]), float(ctr[2])
                pts.extend([(cx - r, cy - r), (cx + r, cy + r)])
            elif c[0] == "arc":
                for k in ("start", "mid", "end"):
                    p = kid(c, k)
                    pts.append((float(p[1]), float(p[2])))
            elif c[0] == "pin":
                at, ln = kid(c, "at"), float(kid(c, "length")[1])
                x, y, a = float(at[1]), float(at[2]), math.radians(float(at[3]) if len(at) > 3 else 0)
                pts.extend([(x, y), (x + ln * math.cos(a), y + ln * math.sin(a))])
            elif c[0] == "symbol":
                walk(c)
    walk(lib)
    return pts


def place(pts, X, Y, rot, mirror):
    a = math.radians(rot)
    out = []
    for x, y in pts:
        if mirror == "y":
            x = -x
        elif mirror == "x":
            y = -y
        xr, yr = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        out.append((round(X + xr, 2), round(Y - yr, 2)))
    return out


def check(path):
    tree = sexp(open(path, encoding="utf-8").read())
    libs = {s[1]: s for s in kids(kid(tree, "lib_symbols"), "symbol")}
    notes, obst = [], []  # (box, label)

    for t in kids(tree, "text"):
        at = kid(t, "at")
        notes.append((text_box(float(at[1]), float(at[2]), at[3] if len(at) > 3 else 0, t[1], font_size(t),
                               justify(t)), t[1]))
    for w in kids(tree, "wire"):
        (_, x1, y1), (_, x2, y2) = [p[:3] for p in kids(kid(w, "pts"), "xy")]
        x1, y1, x2, y2 = map(float, (x1, y1, x2, y2))
        obst.append(((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)), "wire"))
    for kind in ("label", "global_label", "hierarchical_label"):
        for lb in kids(tree, kind):
            at = kid(lb, "at")
            x, y, a = float(at[1]), float(at[2]), at[3] if len(at) > 3 else 0
            obst.append((text_box(x, y, a, lb[1], font_size(lb), justify(lb)), f"label {lb[1]}"))
    for j in kids(tree, "junction") + kids(tree, "no_connect"):
        at = kid(j, "at")
        x, y = float(at[1]), float(at[2])
        obst.append(((x - 0.6, y - 0.6, x + 0.6, y + 0.6), j[0]))

    for s in kids(tree, "symbol"):
        lib_id = kid(s, "lib_id")[1]
        at = kid(s, "at")
        X, Y, rot = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0
        m = kid(s, "mirror")
        mirror = m[1] if m else None
        ref = next((p[2] for p in kids(s, "property") if p[1] == "Reference"), lib_id)
        lib = libs.get(lib_id)
        if lib is not None:
            pts = place(lib_shapes(lib), X, Y, rot, mirror)
            if pts:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                obst.append(((min(xs), min(ys), max(xs), max(ys)), f"part {ref}"))
        for p in kids(s, "property"):
            if hidden(p) or not p[2]:
                continue
            pa = kid(p, "at")
            ang, just = shown(pa[3] if len(pa) > 3 else 0, justify(p), rot)
            obst.append((text_box(float(pa[1]), float(pa[2]), ang, p[2], font_size(p), just),
                         f"{ref} {p[1].lower()} text"))

    frames = []
    for r in kids(tree, "rectangle"):
        (_, x1, y1), (_, x2, y2) = kid(r, "start")[:3], kid(r, "end")[:3]
        frames.append((min(float(x1), float(x2)), min(float(y1), float(y2)), max(float(x1), float(x2)),
                       max(float(y1), float(y2))))

    def hit(a, b):
        return a[0] < b[2] + PAD and b[0] < a[2] + PAD and a[1] < b[3] + PAD and b[1] < a[3] + PAD

    bad = []
    for nb, nt in notes:  # a note that starts inside a frame must end inside it
        home = [f for f in frames if f[0] <= nb[0] <= f[2] and f[1] <= nb[1] <= f[3]]
        if frames and not home:  # on a sheet drawn in boxes, every note belongs inside one
            bad.append((nt, "no frame (it lies outside every box)"))
        if home:
            f = min(home, key=lambda f: (f[2] - f[0]) * (f[3] - f[1]))
            if nb[2] > f[2] - PAD:
                bad.append((nt, f"its frame's right edge (by {nb[2] - f[2] + PAD:.1f} mm)"))
            if nb[3] > f[3] - PAD:
                bad.append((nt, f"its frame's bottom edge (by {nb[3] - f[3] + PAD:.1f} mm)"))
    for i, (nb, nt) in enumerate(notes):
        for ob, what in obst:
            if hit(nb, ob):
                bad.append((nt, what))
        for jb, jt in notes[i + 1:]:
            if hit(nb, jb):
                bad.append((nt, f"note '{jt[:40]}'"))
    print(f"{path}: {len(notes)} notes, "
          f"{len(bad)} overlaps")
    for nt, what in bad:
        print(f"  '{nt[:70]}' overlaps {what}")
    return not bad


if __name__ == "__main__":
    ok = all([check(p) for p in sys.argv[1:]])
    sys.exit(0 if ok else 1)
