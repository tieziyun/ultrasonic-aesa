"""Stress on every part of a power sheet, from the LTspice netlist of its schematic.

meas_lines(net, t1, t2)  one .meas per stress quantity of every part in the netlist (testbench elements excluded):
                         R power and RMS current, C voltage, L peak and RMS current, D average / peak current and
                         reverse voltage. Evaluated over t1..t2 (steady state), once per load case (.step).
evaluate(comps, meas)    compares them with sim/ratings.py: at the design load a part may use DERATE (80 %) of its
                         rating, at HEADROOM (120 %) load at most 100 %.
"""

from pathlib import Path

import ratings


def _vd(a, b):
    return f"V({a})" if b == "0" else f"-V({b})" if a == "0" else f"V({a},{b})"


def elements(net_path, skip=("VSUP_", "RLOAD_")):
    out = []
    for line in Path(net_path).read_text(encoding="latin-1").splitlines():
        if not line.strip() or line.startswith((".", "*", "+")):
            continue
        tok = line.split()
        if tok[0].startswith(skip) or tok[0][0].upper() not in "RCLD":
            continue
        out.append((tok[0], tok[1], tok[2]))
    return out


def meas_lines(net_path, t1, t2):
    w = f"FROM {t1} TO {t2}"
    lines = []
    for el, a, b in elements(net_path):
        e, k = el.lower(), el[0].upper()
        if k == "R":
            lines += [f".meas tran p_{e} AVG ({_vd(a, b)})*I({el}) {w}", f".meas tran ir_{e} RMS I({el}) {w}"]
        elif k == "C":
            lines += [f".meas tran v_{e} MAX abs({_vd(a, b)}) {w}"]
        elif k == "L":
            lines += [f".meas tran ip_{e} MAX abs(I({el})) {w}", f".meas tran ir_{e} RMS I({el}) {w}"]
        elif k == "D":
            lines += [f".meas tran ia_{e} AVG abs(I({el})) {w}", f".meas tran ip_{e} MAX I({el}) {w}",
                      f".meas tran vr_{e} MAX {_vd(b, a)} {w}"]
    return lines


def save_lines(net_path):
    """.save every node voltage and every element current of the netlist, nothing inside the models (the default
    would also save every internal node of the vendor models: a 1 GB waveform file)."""
    nodes, currents = set(), []
    for line in Path(net_path).read_text(encoding="latin-1").splitlines():
        if not line.strip() or line.startswith((".", "*", "+")):
            continue
        tok = line.split()
        n = 2 if tok[0][0].upper() in "RCLDV" else len(tok) - 2
        nodes.update(x for x in tok[1:1 + n] if x != "0")
        if tok[0][0].upper() in "RCLDV":
            currents.append(f"I({tok[0]})")
    items = [f"V({x})" for x in sorted(nodes)] + currents
    return [".save " + " ".join(items[i:i + 20]) for i in range(0, len(items), 20)]


def evaluate(comps, meas, net_path):
    """Rows (ref, value, quantity, rating, unit, at design load, at +20 %, use %, use % +20 %, status, source)."""
    rows = []
    for el, a, b in elements(net_path):
        ref = el if el in comps else el[1:]
        c = comps.get(ref)
        if not c:
            continue
        for qty, kind, limit, unit, src in ratings.rating(c["lib"], c["value"]):
            key = f"{kind.lower()}_{el.lower()}"
            if key not in meas:
                continue
            vals = [abs(x) if not isinstance(x, tuple) else abs(x[0]) for x in meas[key]]
            v1, v2 = vals[0], vals[-1]
            u1, u2 = v1 / limit, v2 / limit
            ok = u1 <= ratings.DERATE and u2 <= 1.0
            rows.append((ref, c["value"], qty, limit, unit, v1, v2, u1, u2,
                         "ok" if ok else ("OVER RATING" if u2 > 1.0 else "LOW HEADROOM"), src))
    return rows
