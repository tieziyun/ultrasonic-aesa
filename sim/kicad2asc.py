"""LTspice schematic (.asc) of a KiCad power sheet, laid out like the sheet.

Every simulated part sits where it sits on the KiCad sheet (1 mm = 16 LTspice units), with the KiCad
reference as its name and the value the simulation uses. Connections are made by net labels: each pin
gets a short stub and a label with its KiCad net (renamed for LTspice by sim/powernet.node), so the
connectivity is exactly the schematic's without copying KiCad's wire geometry onto LTspice's differently
shaped symbols. The KiCad section frames and headings are drawn too. The testbench (supply, loads) is
drawn in its own box to the right of the sheet, and the directives below it.

ICs: the TI parts, the LMR33630B's package wrapper and the eFuse stand-in get symbols written here
(sim/lt/<model>.asy) whose pin order is the model's .subckt pin order.

  write_asc(sheet, asc_name, bench)   -> sim/lt/<asc_name>.asc (+ .asy files)
"""

import re
from pathlib import Path

import powernet
import sch_sim

HERE = Path(__file__).resolve().parent
LT = HERE / "lt"
K = 16  # LTspice units per mm

# KiCad lib_id -> (LTspice symbol, symbol is vertical when the KiCad part is unrotated)
TWO = {"Device:R": ("res", True), "Jumper:SolderJumper_2_Bridged": ("res", False), "Device:Polyfuse": ("res", True),
       "Device:L_Ferrite": ("res", True), "Connector_Generic:Conn_01x02": ("res", True),
       "Device:C": ("cap", True), "Device:C_Polarized": ("polcap", True), "Device:L": ("ind", True),
       "Device:D_Schottky": ("schottky", False), "Device:LED": ("LED", False)}
PINS2 = {"res": ((16, 16), (16, 96)), "cap": ((16, 0), (16, 64)), "polcap": ((16, 0), (16, 64)),
         "ind": ((16, 16), (16, 96)), "schottky": ((16, 0), (16, 64)), "LED": ((16, 0), (16, 64)),
         "voltage": ((0, 16), (0, 96))}
DIODES = ("Device:D_Schottky", "Device:LED")  # LTspice pin 1 = anode = KiCad pin 2


def rot(p, r):
    x, y = p
    return {"R0": (x, y), "R90": (-y, x), "R180": (-x, -y), "R270": (y, -x)}[r]


def sheet_items(sheet):
    """Symbols (ref, lib, x, y, rot), frames and headings of a .kicad_sch."""
    root = powernet._parse((powernet.REPO / "kicad" / f"{sheet}.kicad_sch").read_text(encoding="utf-8"))
    syms, frames, texts = {}, [], []
    for it in root:
        if not isinstance(it, list) or not it:
            continue
        if it[0] == "symbol":
            lib = powernet._find(it, "lib_id")[0][1]
            at = powernet._find(it, "at")[0]
            refs = []

            def walk(n):
                for c in n:
                    if isinstance(c, list):
                        if c and c[0] == "reference":
                            refs.append(c[1])
                        walk(c)
            walk(powernet._find(it, "instances"))
            if not refs:
                refs = [p[2] for p in powernet._find(it, "property") if p[1] == "Reference"]
            syms[refs[0]] = (lib, float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0)
        elif it[0] == "rectangle":
            s, e = powernet._find(it, "start")[0], powernet._find(it, "end")[0]
            frames.append((float(s[1]), float(s[2]), float(e[1]), float(e[2])))
        elif it[0] == "text":
            at = powernet._find(it, "at")[0]
            if re.match(r"^\d\. |^POWER TREE", it[1]):
                texts.append((it[1], float(at[1]), float(at[2])))
    return syms, frames, texts


def write_asy(model, pins, title):
    """Box symbol with the model's pins in .subckt order, half on each side."""
    n = len(pins)
    left = (n + 1) // 2
    h = max(left, n - left) * 32 + 32
    w = 96
    out = ["Version 4", "SymbolType BLOCK", f"RECTANGLE Normal {-w} {-h // 2} {w} {h // 2}",
           f"WINDOW 0 0 {-h // 2 - 8} Bottom 2", f"WINDOW 3 0 {h // 2 + 8} Top 2",
           "SYMATTR Prefix X", f"SYMATTR SpiceModel {model}",
           f"SYMATTR Description {title}"]
    coords = []
    for i, name in enumerate(pins):
        if i < left:
            x, y, side = -w, -h // 2 + 32 + 32 * i, "LEFT"
        else:
            x, y, side = w, -h // 2 + 32 + 32 * (i - left), "RIGHT"
        coords.append((x, y))
        out += [f"PIN {x} {y} {side} 8", f"PINATTR PinName {name}", f"PINATTR SpiceOrder {i + 1}"]
    (LT / f"{model}.asy").write_text("\n".join(out) + "\n", encoding="latin-1")
    return coords


def label(out, x, y, dx, dy, net):
    """Stub from a pin (x, y) outward by (dx, dy), then the net label."""
    out.append(f"WIRE {x} {y} {x + dx} {y + dy}")
    out.append(f"FLAG {x + dx} {y + dy} {net}")


def write_asc(sheet, asc_name, bench, kicad_cli):
    """bench: dict(sources=[(name, n+, n-, value)], loads=[(name, n1, n2, value)], directives=[lines])."""
    LT.mkdir(exist_ok=True)
    comps = powernet.kicad_netlist(sheet, kicad_cli)
    syms, frames, texts = sheet_items(sheet)
    net = lambda ref, pin: powernet.node(powernet.spice_name(comps[ref]["pins"][pin]))  # noqa: E731
    out = ["Version 4", f"SHEET 1 {int(430 * K)} {int(300 * K)}"]
    placed, skipped = [], []
    for ref, c in sorted(comps.items()):
        if ref.startswith("#") or ref not in syms:
            continue
        lib, x, y, r = syms[ref]
        X, Y = round(x * K), round(y * K)
        val = c["value"]
        if " DNP" in val or lib.endswith("TestPoint") or lib.endswith("Barrel_Jack"):
            skipped.append(ref)
            continue
        if lib in TWO:
            sym, vert = TWO[lib]
            vertical = vert != (r in (90, 270))
            lr = "R0" if vertical else "R90"
            p1, p2 = PINS2[sym]
            cx, cy = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
            ox, oy = X - rot((cx, cy), lr)[0], Y - rot((cx, cy), lr)[1]
            ox, oy = round(ox), round(oy)
            if lib in DIODES:
                model = sch_sim.DIODE[lib][1]
                nets = (net(ref, "2"), net(ref, "1"))
                name = ref
            else:
                model = sch_sim.FIXED_R.get(lib) or sch_sim.number(val)
                nets = (net(ref, "1"), net(ref, "2"))
                prefix = {"res": "R", "cap": "C", "polcap": "C", "ind": "L"}[sym]
                name = ref if ref[0] == prefix else prefix + ref
            out += [f"SYMBOL {sym} {ox} {oy} {lr}", f"SYMATTR InstName {name}", f"SYMATTR Value {model}"]
            for (px, py), nn in zip((p1, p2), nets):
                qx, qy = rot((px, py), lr)
                ax, ay = ox + qx, oy + qy
                dx, dy = (0, -16 if py < cy else 16) if vertical else (-16 if qx < rot((cx, cy), lr)[0] else 16, 0)
                label(out, round(ax), round(ay), dx, dy, nn)
            placed.append(ref)
        elif lib in sch_sim.SUBCKT:
            lpath, model, pinmap = sch_sim.SUBCKT[lib]
            sym_of = {m: s for s, m in (kv.split("=") for kv in pinmap.split())}
            mpins = powernet.subckt_pins(lpath.replace("${KIPRJMOD}", str(powernet.REPO / "kicad")), model)
            coords = write_asy(model, mpins, f"{val} (vendor model {model})")
            symname = model
            out += [f"SYMBOL {symname} {X} {Y} R0", f"SYMATTR InstName {ref}"]
            if ref in bench.get("params", {}):  # a model option set by the testbench (e.g. STEADY_STATE=1)
                out.append(f"SYMATTR SpiceLine {bench['params'][ref]}")
            for (px, py), mp in zip(coords, mpins):
                ax, ay = X + px, Y + py
                d = (-32, 0) if px < -50 else (32, 0) if px > 50 else (0, -32) if py < 0 else (0, 32)
                label(out, ax, ay, d[0], d[1], net(ref, sym_of[mp]))
            placed.append(ref)
        else:
            skipped.append(ref)
    for x1, y1, x2, y2 in frames:
        out.append(f"RECTANGLE Normal {round(x1 * K)} {round(y1 * K)} {round(x2 * K)} {round(y2 * K)} 2")
    for t, x, y in texts:
        out.append(f"TEXT {round(x * K)} {round(y * K)} Left 3 ;{t}")
    # testbench box to the right of the sheet
    bx = round(max([f[2] for f in frames] + [300]) * K) + 320
    by = round(min([f[1] for f in frames] + [20]) * K)
    rows = len(bench["sources"]) + len(bench["loads"])
    out.append(f"RECTANGLE Normal {bx - 64} {by} {bx + 1500} {by + 220 * rows + 160} 2")
    out.append(f"TEXT {bx - 48} {by + 32} Left 3 ;TESTBENCH (not on the board): supply and loads")
    y0 = by + 128
    for name, a, b, value in bench["sources"]:
        out += [f"SYMBOL voltage {bx} {y0} R0", f"SYMATTR InstName {name}", f"SYMATTR Value {value}"]
        label(out, bx, y0 + 16, 0, -16, a)
        label(out, bx, y0 + 96, 0, 16, b)
        y0 += 220
    for name, a, b, value in bench["loads"]:
        out += [f"SYMBOL res {bx - 16} {y0 - 16} R0", f"SYMATTR InstName {name}", f"SYMATTR Value {value}"]
        label(out, bx, y0, 0, -16, a)
        label(out, bx, y0 + 80, 0, 16, b)
        y0 += 220
    dy = y0 + 64
    for line in bench["directives"]:
        out.append(f"TEXT {bx - 48} {dy} Left 2 !{line}")
        dy += 48
    (LT / f"{asc_name}.asc").write_text("\n".join(out) + "\n", encoding="latin-1")
    return placed, skipped
