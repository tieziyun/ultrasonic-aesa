"""Power-sheet netlists for LTspice, and the proof that they are the schematic.

export_sheet(name)   kicad/<name>.kicad_sch -> sim/gen/<name>.cir (KiCad's own SPICE export, parts carrying the
                     Sim.* fields of scripts/sch_sim.py), node names made LTspice-safe (+5V -> P5V, -6V5 -> N6V5,
                     /SW_P -> SW_P, GND -> 0). Nothing else is changed.
verify_sheet(name, testbench)
                     Compares that netlist with KiCad's netlist of the same sheet, part by part:
                     - every simulated part exists in the schematic, with the value its Value field gives
                       (R/C/L: the number in "47.5k 1%"; fixed parts: the resistance sch_sim.py assigns);
                     - every node of every part is the net on the matching pin (ICs through the model's
                       .subckt pin order and the Sim.Pins map; diodes anode/cathode);
                     - every schematic part not simulated is a test point, the barrel jack or an unfitted
                       (DNP) part;
                     - the testbench adds only sources and loads, on the rails it names, and uses no
                       reference of the schematic.
                     Returns (rows for the report, list of errors, SHA-256 of the netlist).
"""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
GEN = HERE / "gen"
sys.path.insert(0, str(REPO / "scripts"))
import sch_sim  # noqa: E402  (the model map: SUBCKT, DIODE, FIXED_R, number)

TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def _cli(kicad_cli, *args):
    """kicad-cli from the repository root with KIPRJMOD set, so the ${KIPRJMOD} model paths resolve whatever
    the caller's working directory is."""
    import os
    env = dict(os.environ, KIPRJMOD=str(REPO / "kicad"))
    subprocess.run([str(kicad_cli), *args], check=True, capture_output=True, cwd=REPO, env=env)


def node(name):
    """KiCad net name -> LTspice node."""
    if name == "GND":
        return "0"
    n = name.lstrip("/")
    if n.startswith("+"):
        n = "P" + n[1:]
    elif n.startswith("-"):
        n = "N" + n[1:]
    return n.replace("/", "_").replace("{slash}", "_")


def spice_name(net):
    """KiCad net name as KiCad writes it in a SPICE netlist ({slash} -> /, overbar ~{X} -> _X, ( ) -> _)."""
    n = net.replace("{slash}", "/").replace("~{", "_").replace("}", "")
    return n.replace("(", "_").replace(")", "_").replace(" ", "_")


def export_sheet(name, kicad_cli):
    GEN.mkdir(exist_ok=True)
    raw = GEN / f"{name}_kicad.cir"
    _cli(kicad_cli, "sch", "export", "netlist", "--format", "spice", "-o", str(raw),
         str(REPO / "kicad" / f"{name}.kicad_sch"))
    out = [f"* {name} exported from kicad/{name}.kicad_sch by sim/run.py (KiCad SPICE export, nodes renamed): "
           "do not edit"]
    for line in raw.read_text(encoding="utf-8").splitlines():
        if line.startswith((".title", ".end")) or not line.strip():
            continue
        if line.startswith(".include"):
            out.append(line)
            continue
        tok = line.split()
        n = {"R": 2, "C": 2, "L": 2, "D": 2}.get(tok[0][0].upper(), len(tok) - 2)
        out.append(" ".join([tok[0]] + [node(x) for x in tok[1:1 + n]] + tok[1 + n:]))
    path = GEN / f"{name}.cir"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def _parse(s):
    stack = [[]]
    for t in TOK.findall(s):
        if t == "(":
            stack.append([])
        elif t == ")":
            d = stack.pop()
            stack[-1].append(d)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def _find(n, k):
    return [c for c in n if isinstance(c, list) and c and c[0] == k]


def kicad_netlist(name, kicad_cli):
    """{ref: {"value", "lib", "pins": {pin: net}}} of one sheet, from KiCad's own netlist export."""
    path = GEN / f"{name}_kicad.net"
    _cli(kicad_cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(path),
         str(REPO / "kicad" / f"{name}.kicad_sch"))
    root = _parse(path.read_text(encoding="utf-8"))
    comps = {}
    for c in _find(_find(root, "components")[0], "comp"):
        ref = _find(c, "ref")[0][1]
        lib = _find(c, "libsource")[0]
        comps[ref] = {"value": _find(c, "value")[0][1], "pins": {},
                      "lib": f"{_find(lib, 'lib')[0][1]}:{_find(lib, 'part')[0][1]}"}
    for n in _find(_find(root, "nets")[0], "net"):
        net = _find(n, "name")[0][1]
        for nd in _find(n, "node"):
            ref, pin = nd[1][1], nd[2][1]
            if ref in comps:
                comps[ref]["pins"][pin] = net
    return comps


def subckt_pins(lib_path, model):
    """Pin names of .SUBCKT <model> in a library file (continuation lines joined, PARAMS: dropped)."""
    text = Path(lib_path).read_text(encoding="latin-1")
    lines = []
    for ln in text.splitlines():
        if ln.startswith("+") and lines:
            lines[-1] += " " + ln[1:]
        else:
            lines.append(ln)
    for ln in lines:
        tok = ln.split()
        if len(tok) > 1 and tok[0].lower() == ".subckt" and tok[1].lower() == model.lower():
            pins = []
            for t in tok[2:]:
                if t.lower().startswith("params:"):
                    break
                pins.append(t)
            return pins
    raise KeyError(f"{model} not in {lib_path}")


def expected_value(comp):
    lib, val = comp["lib"], comp["value"]
    if lib in sch_sim.FIXED_R:
        return sch_sim.FIXED_R[lib]
    return sch_sim.number(val)


def spice_number(s):
    s = s.replace("µ", "u").replace("µ", "u")  # LTspice writes micro as the µ sign
    m = re.match(r"^([\d.]+)(meg|[pnumk]?)$", s.lower())
    if not m:
        return None
    return float(m.group(1)) * {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6}[m.group(2)]


def verify_sheet(name, testbench, kicad_cli, allowed_tb_nodes):
    comps = kicad_netlist(name, kicad_cli)
    cir = GEN / f"{name}_kicad.cir"  # KiCad's export before renaming: nets compare by KiCad's names
    errs, rows, seen = [], [], set()
    lib_root = {"${KIPRJMOD}": str(REPO / "kicad")}
    for line in cir.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith((".", "*")):
            continue
        tok = line.split()
        el = tok[0]
        ref = el[1:] if el[1:] in comps else el if el in comps else None
        if ref is None:
            errs.append(f"{el}: not a part of the schematic")
            continue
        seen.add(ref)
        c = comps[ref]
        kind = el[0].upper()
        if kind in "RCL":
            n1, n2, val = tok[1], tok[2], tok[3]
            want = expected_value(c)
            got_v, want_v = spice_number(val), spice_number(want or "")
            nets = {spice_name(x) for x in c["pins"].values()}
            ok_v = got_v is not None and want_v is not None and abs(got_v - want_v) <= 1e-9 * max(abs(want_v), 1e-15)
            ok_n = {n1, n2} == nets or (len(nets) == 1 and n1 == n2)
            if not (ok_v and ok_n):
                errs.append(f"{ref}: netlist {val} on {n1}/{n2}; schematic {c['value']} on {sorted(nets)}")
            rows.append((ref, c["value"], val, f"{n1}, {n2}", "ok" if ok_v and ok_n else "MISMATCH"))
        elif kind == "D":
            a, k = tok[1], tok[2]
            ok = (a, k) == (spice_name(c["pins"].get("2", "")), spice_name(c["pins"].get("1", "")))
            if not ok:
                errs.append(f"{ref}: anode {a}, cathode {k} in the netlist; schematic pins {c['pins']}")
            rows.append((ref, c["value"], tok[3], f"A {a}, K {k}", "ok" if ok else "MISMATCH"))
        elif kind == "X":
            lib_path, model, pinmap = sch_sim.SUBCKT[c["lib"]]
            lib_file = lib_path.replace("${KIPRJMOD}", lib_root["${KIPRJMOD}"])
            mpins = subckt_pins(lib_file, model)
            sym_of = {m: s for s, m in (kv.split("=") for kv in pinmap.split())}
            nodes = tok[1:1 + len(mpins)]
            bad = [f"{mp}={nd} (pin {sym_of.get(mp)} is {spice_name(c['pins'].get(sym_of.get(mp, ''), '?'))})"
                   for mp, nd in zip(mpins, nodes)
                   if spice_name(c["pins"].get(sym_of.get(mp, ""), "?")) != nd]
            if tok[1 + len(mpins)].lower() != model.lower() or bad:
                errs.append(f"{ref}: {tok[1 + len(mpins)]} " + "; ".join(bad))
            rows.append((ref, c["value"], model, f"{len(mpins)} pins by the model's pin order",
                         "ok" if not bad else "MISMATCH"))
        else:
            errs.append(f"{el}: element type not checked")
    left_out = []
    for ref, c in sorted(comps.items()):
        if ref in seen or ref.startswith("#"):
            continue
        reason = ("test point" if c["lib"].endswith("TestPoint") else "12 V jack (the testbench drives its net)"
                  if c["lib"].endswith("Barrel_Jack") else "not fitted (DNP)" if " DNP" in c["value"] else None)
        if reason is None:
            errs.append(f"{ref} {c['value']}: in the schematic but not simulated")
        left_out.append((ref, c["value"], reason or "MISSING"))
    # the testbench: only sources and loads, on named rails, no schematic reference
    tb_rows = []
    refs = {r.upper() for r in comps}
    for line in Path(testbench).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith((".", "*", "+")):
            continue
        tok = line.split()
        el = tok[0]
        if el[0].upper() not in "VIRB":
            errs.append(f"testbench {el}: only sources and loads are allowed")
            continue
        if el.upper() in refs or el[1:].upper() in refs:
            errs.append(f"testbench {el}: uses a schematic reference")
        nodes = tok[1:3]
        if any(n not in allowed_tb_nodes and n != "0" for n in nodes):
            errs.append(f"testbench {el}: connects to {nodes}, not only the named rails {sorted(allowed_tb_nodes)}")
        tb_rows.append((el, " ".join(nodes), " ".join(tok[3:])[:60]))
    sha = hashlib.sha256((GEN / f"{name}.cir").read_bytes()).hexdigest()
    sch_sha = hashlib.sha256((REPO / "kicad" / f"{name}.kicad_sch").read_bytes()).hexdigest()
    return {"rows": rows, "left_out": left_out, "tb": tb_rows, "errors": errs, "sha": sha, "sch_sha": sch_sha,
            "n_parts": len([r for r in comps if not r.startswith("#")])}


def verify_ltnet(net_path, sheet, kicad_cli, bench):
    """The proof for an LTspice schematic: its netlist (LTspice -netlist of the .asc, the file LTspice runs)
    against KiCad's netlist of the sheet. Same checks as verify_sheet: every part's value and the net on every
    pin, what is left out and why, and that the testbench elements (bench sources and loads) touch only their
    named rails. Returns the same dict as verify_sheet."""
    comps = kicad_netlist(sheet, kicad_cli)
    tb = {n: (a, b) for n, a, b, _ in bench["sources"] + bench["loads"]}
    errs, rows, seen, tb_rows = [], [], set(), []
    lib_root = str(REPO / "kicad")
    for line in Path(net_path).read_text(encoding="latin-1").splitlines():
        if not line.strip() or line.startswith((".", "*", "+")):
            continue
        tok = line.split()
        el = tok[0].replace("§", "")
        if el in tb:
            if tuple(tok[1:3]) != tb[el]:
                errs.append(f"testbench {el}: on {tok[1:3]}, declared {tb[el]}")
            tb_rows.append((el, " ".join(tok[1:3]), " ".join(tok[3:])[:60]))
            continue
        ref = el if el in comps else el[1:] if el[1:] in comps else None
        if ref is None:
            errs.append(f"{el}: not a part of the schematic")
            continue
        seen.add(ref)
        c = comps[ref]
        n = lambda pin: node(spice_name(c["pins"].get(pin, "?")))  # noqa: E731
        kind = el[0].upper()
        if kind in "RCL":
            want, got = spice_number(expected_value(c) or ""), spice_number(tok[3])
            ok_v = got is not None and want is not None and abs(got - want) <= 1e-9 * max(abs(want), 1e-15)
            ok_n = {tok[1], tok[2]} == {n("1"), n("2")}
            if not (ok_v and ok_n):
                errs.append(f"{ref}: {tok[3]} on {tok[1]}/{tok[2]}; schematic {c['value']} on {n('1')}/{n('2')}")
            rows.append((ref, c["value"], tok[3], f"{tok[1]}, {tok[2]}", "ok" if ok_v and ok_n else "MISMATCH"))
        elif kind == "D":
            ok = (tok[1], tok[2]) == (n("2"), n("1")) and tok[3] == sch_sim.DIODE[c["lib"]][1]
            if not ok:
                errs.append(f"{ref}: {tok[3]} anode {tok[1]}, cathode {tok[2]}; schematic A {n('2')}, K {n('1')}")
            rows.append((ref, c["value"], tok[3], f"A {tok[1]}, K {tok[2]}", "ok" if ok else "MISMATCH"))
        elif kind == "X":
            lib_path, model, pinmap = sch_sim.SUBCKT[c["lib"]]
            mpins = subckt_pins(lib_path.replace("${KIPRJMOD}", lib_root), model)
            sym_of = {m: s for s, m in (kv.split("=") for kv in pinmap.split())}
            want_model = model
            nodes, got_model = tok[1:1 + len(mpins)], tok[1 + len(mpins)]
            bad = [f"{mp}={nd} (pin {sym_of[mp]} is {n(sym_of[mp])})" for mp, nd in zip(mpins, nodes)
                   if n(sym_of[mp]) != nd]
            if got_model.lower() != want_model.lower() or bad:
                errs.append(f"{ref}: {got_model} " + "; ".join(bad))
            extra = " ".join(tok[2 + len(mpins):])
            rows.append((ref, c["value"], want_model + (f" ({extra})" if extra else ""),
                         f"{len(mpins)} pins by the model's pin order", "ok" if not bad else "MISMATCH"))
        else:
            errs.append(f"{el}: element type not checked")
    left_out = []
    for ref, c in sorted(comps.items()):
        if ref in seen or ref.startswith("#"):
            continue
        reason = ("test point" if c["lib"].endswith("TestPoint") else "12 V jack (the testbench drives its net)"
                  if c["lib"].endswith("Barrel_Jack") else "not fitted (DNP)" if " DNP" in c["value"] else None)
        if reason is None:
            errs.append(f"{ref} {c['value']}: in the schematic but not in the LTspice schematic")
        left_out.append((ref, c["value"], reason or "MISSING"))
    for name in tb:
        if name not in {r[0] for r in tb_rows}:
            errs.append(f"testbench {name}: missing from the netlist")
    sha = hashlib.sha256(Path(net_path).read_bytes()).hexdigest()
    sch_sha = hashlib.sha256((REPO / "kicad" / f"{sheet}.kicad_sch").read_bytes()).hexdigest()
    return {"rows": rows, "left_out": left_out, "tb": tb_rows, "errors": errs, "sha": sha, "sch_sha": sch_sha,
            "n_parts": len([r for r in comps if not r.startswith("#")])}
