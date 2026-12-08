"""PSpice-for-TI netlists of the power sheets, built from KiCad's own netlist of the sheet.

build(sheet, sections=None, corner=None) -> Net
    Every part of kicad/<sheet>.kicad_sch (or only those inside the given section boxes of
    scripts/power_sections.py) as a PSpice element, with the net KiCad gives each pin:
    - power ICs: TI's signed transient models from PSpice for TI's library (pspTILibDir), unedited, wired by
      pin name (MODEL below); model pins the symbol does not have get their own node with 100 MΩ to the IC's
      ground pin (a DC path, no current);
    - R, C, L: the number in the Value field ("47.5k 1%" -> 47.5k). A corner can scale the ceramic capacitors
      (CSCALE), the inductors (LSCALE); electrolytics get their datasheet ESR (ESR below);
    - Schottky and LED: inline .MODEL lines (PSpice for TI accepts them: "isAllowed" in its run report);
    - bidirectional TVS: two such diodes in anti-series (DT_ and DT2_, cathodes on pins 1 and 2);
    - an IC pin whose net reaches nothing but test points is simulated as open, like an unconnected pin;
    - jumpers, the fitted J9502 shunt, the polyfuse and the ferrite: their resistance (scripts/sch_sim.FIXED_R);
    - left out: test points, the barrel jack (the testbench drives its net) and unfitted (DNP) parts.
    Nets keep KiCad's names, made PSpice-safe (node() below); GND is node 0.

verify(net) -> list of errors
    Reads the written element lines back and compares every part with KiCad's netlist: value, and the net on
    every pin (ICs through the model's .SUBCKT pin order). A second, independent pass over the same data, so a
    bug in build() cannot hide.
"""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
import power_sections  # noqa: E402
import sch_sim  # noqa: E402
import powernet  # noqa: E402  (KiCad netlist reader, .SUBCKT pin reader)

TI_LIB = Path(r"C:\cds_spb_home\cdssetup\pspTILibDir")

# symbol (KiCad lib_id) -> (TI library file, subckt, {model pin: symbol pin number}, params)
MODEL = {
    "Power_Management:TPS26600PWP": ("TPS26600_TRANS.LIB", "TPS26600_TRANS", {
        "FLT_N": "14", "RTN": "8", "SHDN_N": "7", "MODE": "6", "ILIM": "11", "NC_0": "4", "NC_1": "13",
        "dVdT": "12", "IMON": "10", "UVLO": "3", "OVP": "5", "PAD": "17", "OUT_0": "15", "OUT_1": "16",
        "IN_0": "1", "IN_1": "2", "GND": "9"}, ""),
    "Regulator_Switching:TPS54302": ("TPS54302_TRANS.LIB", "TPS54302_TRANS", {
        "BOOT": "6", "EN": "5", "GND": "1", "PH": "2", "VIN": "3", "VSENSE": "4"}, ""),
    "Regulator_Switching:LM2731XMF": ("LM2731X_TRANS.LIB", "LM2731X_TRANS", {
        "SW": "1", "GND": "2", "FB": "3", "SHDN_N": "4", "VIN": "5"}, ""),
    "Regulator_Linear:TLV75733PDBV": ("TLV75733P_TRANS.lib", "TLV75733P_TRANS", {
        "EN": "3", "GND": "2", "VIN": "1", "VOUT": "5", "NC": "4"}, ""),
    "Regulator_Switching:TPS61085DGK": ("tps61085.lib", "TPS61085", {
        "EN": "3", "FB": "2", "IN": "6", "SS": "8", "PGND": "4", "SW": "5", "COMP": "1", "FREQ": "7"}, ""),
    # LMR33630BDDAR, drawn with KiCad's LMR33640ADDA symbol (same HSOIC-8 pinout; pin 9 = exposed pad)
    "Regulator_Switching:LMR33640ADDA": ("LMR33630B_TRANS.LIB", "LMR33630B_TRANS", {
        "AGND": "9", "BOOT": "7", "EN": "3", "FB": "5", "NC": None, "PG": "4", "PGND_0": "1", "PGND_1": "9",
        "SW": "8", "VCC": "6", "VIN_0": "2", "VIN_1": "2"}, ""),
    "aesa:LP38798": ("LP38798.LIB", "LP38798-ADJ", {
        "VIN": "1", "EN": "5", "CP": "4", "GND": "7", "FB": "8", "SET": "9", "OUT": "11", "IN_CP": "3",
        "GND_CP": "6", "OUT_FB": "10"}, ""),
    "Regulator_Linear:TPS7A3301RGW": ("TPS7A3301.lib", "TPS7A3301", {
        "IN": "15", "EN": "13", "NR_SS": "14", "GND": "7", "FB": "3", "OUT": "1"}, ""),
    "aesa:TPS7A8400A": ("TPS7A84_TRANS.LIB", "TPS7A84_TRANS", {
        "BIAS": "12", "EN": "14", "FB": "3", "PG": "4", "SNS": "2", "200mV": "7", "400mV": "9", "800mV": "10",
        "NR_SS": "13", "100mV": "6", "50mV": "5", "1P6V": "11", "PAD": "21", "OUT_1": "1", "OUT_2": "19",
        "OUT_3": "20", "IN_1": "15", "IN_2": "16", "IN_3": "17", "GND_1": "8", "GND_2": "18"}, ""),
}
GROUND_PIN = {"TPS26600_TRANS": "RTN", "TPS54302_TRANS": "GND", "LM2731X_TRANS": "GND", "TLV75733P_TRANS": "GND",
              "TPS61085": "PGND", "LMR33630B_TRANS": "AGND", "LP38798-ADJ": "GND", "TPS7A3301": "GND",
              "TPS7A84_TRANS": "GND_1"}

# inline diode models
DIODE = {
    "Device:D_Schottky": ("DSS14", ".MODEL DSS14 D(IS=2.2E-6 RS=0.048 N=1.05 CJO=110P M=0.5 VJ=0.35 BV=40 "
                                   "IBV=1E-3 TT=0)  ; SS14 1 A / 40 V Schottky (onsemi MBRS140 parameters)"),
    "Device:D_Zener": ("DZ", ".MODEL DZ D(IS=1E-14 N=1 RS=1 BV=16 IBV=5M)  ; any other Zener (none on the board)"),
    "Device:LED": ("DLED", ".MODEL DLED D(IS=1E-20 N=1.8 RS=10 BV=5 IBV=10U CJO=10P)  ; any other LED, 2.0 V at 1 mA"),
}
# by value, ahead of DIODE: parts that share a symbol but not a model (same parameters as sim/models/power_parts.lib)
DIODE_BY_VALUE = {
    "SS54": ("DSS54", ".MODEL DSS54 D(IS=1.41E-3 RS=0.0466 N=1.5 CJO=500P M=0.5 VJ=0.35 BV=40 IBV=1E-3 TT=0)  ; SS54 "
                      "5 A / 40 V Schottky (MDD), fitted to its datasheet: 0.17 V at 0.1 A and 0.30 V at 1 A typical, "
                      "0.55 V at 5 A maximum; reverse leakage overstated (1.4 mA)"),
    "BZT52C16": ("DZ16", ".MODEL DZ16 D(IS=1E-14 N=1 RS=1 CJO=150P M=0.4 VJ=0.75 BV=16.0 IBV=5M NBV=1.2 IBVL=10U "
                         "NBVL=8)  ; BZT52C16: 16 V nominal at 5 mA (15.3-17.1 V), soft knee below 1 mA"),
    "green": ("DLEDG", ".MODEL DLEDG D(IS=5.8E-16 N=3.5 RS=10 BV=5 IBV=10U CJO=10P)  ; KT-0603G InGaN green: "
                       "2.45 V at 0.3 mA, 2.55 V at 1 mA, 2.75 V at 5 mA (datasheet 2.6-3.1 V at 5 mA)"),
    "red": ("DLEDR", ".MODEL DLEDR D(IS=4.4E-17 N=2.2 RS=10 BV=5 IBV=10U CJO=10P)  ; KT-0603R AlGaInP red: "
                     "1.75 V at 1 mA, 1.9 V at 5 mA"),
}
# bidirectional TVS by value: two diodes in anti-series (each takes the breakdown one way, conducts the other)
TVS = {
    "SMBJ24CA": ("DTVS24", ".MODEL DTVS24 D(IS=1E-12 N=1 RS=0.37 BV=26.7 IBV=1M CJO=800P M=0.33 VJ=0.75)  ; "
                           "SMBJ24CA (D9533): 26.7 V minimum breakdown at 1 mA, 38.9 V at 15.5 A through the pair; "
                           "about 400 pF for the pair (two 800 pF junctions in series)"),
}
# electrolytic ESR (ohms), from the LCSC listing / datasheet of the part ordered
ESR = {"100u 50V": ("0.34", "C294509 VZH101M1HTR-0810 (100 uF 50 V, 8x10): impedance 0.34 ohm at "
                            "100 kHz, 20 C (datasheet table)"),
       "47u 50V": ("1.0", "C970679 RVT1H470M0607 (47 uF 50 V, 6.3x7.7, general-purpose RVT series): the datasheet "
                          "gives no 100 kHz ESR, only tan d <= 0.14 at 120 Hz (3.9 ohm there); 1 ohm is a worst-case "
                          "value for this size at the switching frequency (2026-12-02; was a 0.1 ohm default)")}


def node(net):
    """KiCad net -> PSpice node: GND -> 0, +5V -> P5V, -6V5 -> N6V5, other characters -> _."""
    if net == "GND":
        return "0"
    n = net.lstrip("/").replace("{slash}", "_")
    if n.startswith("+"):
        n = "P" + n[1:]
    elif n.startswith("-"):
        n = "N" + n[1:]
    return re.sub(r"[^A-Za-z0-9_]", "_", n)


def positions(sheet):
    """{symbol uuid: (x, y)} of a sheet file, to find the section box each part sits in."""
    text = (REPO / "kicad" / f"{sheet}.kicad_sch").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r'\n\t\(symbol\n\t\t\(lib_id "[^"]+"\)\n\t\t\(at ([\d.\-]+) ([\d.\-]+)', text):
        blk = text[m.end():m.end() + 40000]
        u = re.search(r'\n\t\t\(uuid "([0-9a-f\-]+)"\)', blk)
        if u:
            out[u.group(1)] = (float(m.group(1)), float(m.group(2)))
    return out


def kicad_comps(sheet, kicad_cli):
    """{ref: {value, lib, pins {num: net}, pinname {num: name}, uuid}} from KiCad's netlist export."""
    comps = powernet.kicad_netlist(sheet, kicad_cli)  # writes sim/gen/<sheet>_kicad.net
    root = powernet._parse((powernet.GEN / f"{sheet}_kicad.net").read_text(encoding="utf-8"))
    for c in powernet._find(powernet._find(root, "components")[0], "comp"):
        ref = powernet._find(c, "ref")[0][1]
        ts = powernet._find(c, "tstamps")
        comps[ref]["uuid"] = ts[-1][1] if ts else None
    return comps


@dataclass
class Net:
    sheet: str
    sections: tuple
    lines: list = field(default_factory=list)       # element lines
    models: list = field(default_factory=list)      # .LIB / .MODEL lines
    parts: dict = field(default_factory=dict)       # ref -> (element name, kind, nodes, value)
    left_out: list = field(default_factory=list)    # (ref, value, why)
    nets: set = field(default_factory=set)          # every node used
    comps: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


def number(v):
    return sch_sim.number(v)


_COMPS = {}


def section_refs(sheet, kicad_cli, sections):
    """References of the parts inside the given section boxes of a sheet."""
    comps = _comps(sheet, kicad_cli)
    pos = positions(sheet)
    out = set()
    for ref, c in comps.items():
        xy = pos.get(c.get("uuid"))
        if xy and power_sections.section_of(sheet, *xy) in sections:
            out.add(ref)
    return out


def _comps(sheet, kicad_cli):
    """KiCad's parts of a sheet, cached until any sheet file changes: build_cells.py gives every part a new
    uuid on each run, so a long-running queue must not match old uuids against a regenerated sheet
    (2026-11-30: a cache older than the sheets put no part in any section box)."""
    stamp = tuple(sorted((p.name, p.stat().st_mtime_ns) for p in (REPO / "kicad").glob("*.kicad_sch")))
    if _COMPS.get(sheet, (None,))[0] != stamp:
        _COMPS[sheet] = (stamp, kicad_comps(sheet, kicad_cli))
    return _COMPS[sheet][1]


def build(sheet, kicad_cli, sections=None, corner=None, refs=None, params=None):
    """refs: include only these references (after the section filter). params: {ref: "NAME=value"} model
    parameters (TI's own model options, e.g. the TPS54302's STEADY_STATE)."""
    corner = corner or {}
    params = params or {}
    comps = _comps(sheet, kicad_cli)
    keep = section_refs(sheet, kicad_cli, sections) if sections else None
    net = Net(sheet, tuple(sections or ()), comps=comps)
    libs, models = set(), set()
    on_net = {}  # KiCad net -> the parts on it (power symbols and flags excluded)
    for r, cc in comps.items():
        if not r.startswith("#"):
            for x in cc["pins"].values():
                on_net.setdefault(x, set()).add(r)
    tp_refs = {r for r, cc in comps.items() if cc["lib"].endswith("TestPoint")}
    for ref in sorted(comps, key=lambda r: (re.sub(r"\d", "", r), r)):
        c = comps[ref]
        if ref.startswith("#"):
            continue
        if keep is not None and ref not in keep:
            continue
        if refs is not None and ref not in refs:
            continue
        lib, val, pins = c["lib"], c["value"], c["pins"]
        n = {p: node(x) for p, x in pins.items()}
        # a pin whose net reaches only test points (e.g. the eFuse's SHDN pad) is open in the simulation
        pins = {p: ("unconnected-tp" if x != "GND" and on_net.get(x, set()) <= tp_refs | {ref} else x)
                for p, x in pins.items()}
        if lib.endswith("TestPoint"):
            net.left_out.append((ref, val, "test point"))
            continue
        if lib.endswith("Barrel_Jack"):
            net.left_out.append((ref, val, "12 V jack: the testbench drives its net"))
            continue
        if " DNP" in val:
            net.left_out.append((ref, val, "not fitted (DNP)"))
            continue
        if lib in ("Device:R", "Device:C", "Device:C_Polarized", "Device:L"):
            k = {"Device:C_Polarized": "C"}.get(lib, lib.split(":")[1])
            v = number(val)
            a, b = n["1"], n["2"]
            if k == "C" and lib == "Device:C":
                # the corner scales the bulk ceramics (>= 1 uF, X5R/X7R: tolerance and DC-bias loss), not the
                # small C0G/X7R timing, feed-forward and boot capacitors
                big = (powernet.spice_number(v) or 0) >= 1e-6
                expr = f"{{{v}*CSCALE}}" if "CSCALE" in corner and big else v
                net.lines.append(f"C_{ref} {a} {b} {expr}")
            elif k == "C":
                if val not in ESR:  # no silent default: every electrolytic gets its own datasheet value
                    raise KeyError(f"{ref} '{val}': electrolytic without an ESR in sim/pspnet.py ESR")
                esr, _ = ESR[val]
                mid = f"{ref}_esr"
                net.lines += [f"C_{ref} {a} {mid} {v}", f"RESR_{ref} {mid} {b} {esr}"]
            elif k == "L":
                expr = f"{{{v}*LSCALE}}" if "LSCALE" in corner else v
                net.lines.append(f"L_{ref} {a} {b} {expr}")
            else:
                net.lines.append(f"R_{ref} {a} {b} {v}")
            net.parts[ref] = (f"{k}_{ref}", k, (a, b), v)
        elif lib in sch_sim.FIXED_R:
            r = sch_sim.FIXED_R[lib]
            net.lines.append(f"R_{ref} {n['1']} {n['2']} {r}")
            net.parts[ref] = (f"R_{ref}", "R", (n["1"], n["2"]), r)
        elif lib == "Device:D_TVS":
            mname, mline = TVS[val.split(" ")[0]]
            models.add(mline)
            mid = f"{ref}_MID"
            net.lines += [f"DT_{ref} {mid} {n['1']} {mname}", f"DT2_{ref} {mid} {n['2']} {mname}"]
            net.parts[ref] = (f"DT_{ref}", "DT", (n["1"], n["2"]), mname)
        elif lib in DIODE:
            mname, mline = DIODE_BY_VALUE.get(val.split(" ")[0]) or DIODE[lib]
            models.add(mline)
            net.lines.append(f"D_{ref} {n['2']} {n['1']} {mname}")  # anode = pin 2, cathode = pin 1
            net.parts[ref] = (f"D_{ref}", "D", (n["2"], n["1"]), mname)
        elif lib in MODEL:
            fname, sub, pmap, _ = MODEL[lib]
            libs.add(fname)
            mpins = powernet.subckt_pins(TI_LIB / fname, sub)
            gnd = n.get(pmap[GROUND_PIN[sub]], "0")
            nodes, extra = [], []
            for mp in mpins:
                sp = pmap.get(mp)
                nd = n.get(sp) if sp else None
                if nd is None or pins.get(sp, "").startswith("unconnected"):
                    nd = f"{ref}_{re.sub(r'[^A-Za-z0-9_]', '_', mp)}"
                    extra.append(f"RNC_{ref}_{re.sub(r'[^A-Za-z0-9_]', '_', mp)} {nd} {gnd} 100MEG")
                    if sp is None:  # a model pin with no package pin: PSpice wants 2 connections on its node
                        extra.append(f"RNC2_{ref}_{re.sub(r'[^A-Za-z0-9_]', '_', mp)} {nd} {gnd} 100MEG")
                nodes.append(nd)
            p = params.get(ref, "")
            net.lines.append(f"X_{ref} {' '.join(nodes)} {sub}" + (f" PARAMS: {p}" if p else ""))
            net.lines += extra
            net.parts[ref] = (f"X_{ref}", "X", tuple(nodes), sub)
        elif lib.startswith("power:"):
            continue
        else:
            net.left_out.append((ref, val, "MISSING: no simulation model"))
    net.models = [f'.LIB "{(TI_LIB / f).as_posix()}"' for f in sorted(libs)] + sorted(models)
    for ln in net.lines:
        tok = ln.split()
        if tok[0][0].upper() in "RCLD":
            net.nets.update(tok[1:3])
        else:
            end = tok.index("PARAMS:") - 1 if "PARAMS:" in tok else len(tok) - 1
            net.nets.update(tok[1:end])
    return net


def verify(net):
    """Independent read-back of the written element lines against KiCad's netlist."""
    errs = []
    by_el = {}
    for ln in net.lines:
        tok = ln.split()
        by_el[tok[0]] = tok
    on_net = {}
    for r, cc in net.comps.items():
        if not r.startswith("#"):
            for x in cc["pins"].values():
                on_net.setdefault(x, set()).add(r)
    tps = {r for r, cc in net.comps.items() if cc["lib"].endswith("TestPoint")}
    for ref, (el, kind, _, _) in net.parts.items():
        c = net.comps[ref]
        tok = by_el.get(el)
        if tok is None:
            errs.append(f"{ref}: element {el} missing")
            continue
        pn = {p: node(x) for p, x in c["pins"].items()}
        if kind in "RCL":
            want = sch_sim.FIXED_R.get(c["lib"]) or number(c["value"])
            got = tok[3].strip("{}").split("*")[0]
            nodes = {tok[1], tok[2]}
            if c["lib"] == "Device:C_Polarized":  # through its ESR resistor
                nodes = {tok[1], by_el[f"RESR_{ref}"][2]}
            if powernet.spice_number(got) != powernet.spice_number(want) or nodes != {pn["1"], pn["2"]}:
                errs.append(f"{ref}: {got} on {sorted(nodes)}; schematic {c['value']} on {pn['1']}/{pn['2']}")
        elif kind == "DT":
            t2 = by_el.get(f"DT2_{ref}")
            if t2 is None or t2[1] != tok[1] or (tok[2], t2[2]) != (pn["1"], pn["2"]):
                errs.append(f"{ref}: TVS pair on {tok[2]} / {t2[2] if t2 else '?'}; schematic {pn['1']} / {pn['2']}")
        elif kind == "D":
            if (tok[1], tok[2]) != (pn["2"], pn["1"]):
                errs.append(f"{ref}: anode {tok[1]} cathode {tok[2]}; schematic A {pn['2']} K {pn['1']}")
        else:
            fname, sub, pmap, _ = MODEL[c["lib"]]
            mpins = powernet.subckt_pins(TI_LIB / fname, sub)
            if tok[1 + len(mpins)] != sub:
                errs.append(f"{ref}: model {tok[1 + len(mpins)]}, expected {sub}")
            for mp, nd in zip(mpins, tok[1:1 + len(mpins)]):
                sp = pmap.get(mp)
                kn = c["pins"].get(sp, "unconnected")
                if kn != "GND" and on_net.get(kn, set()) <= tps | {ref}:
                    kn = "unconnected-tp"   # reaches only test points: open in the simulation
                if sp and not kn.startswith("unconnected"):
                    if pn[sp] != nd:
                        errs.append(f"{ref}: model pin {mp} on {nd}, symbol pin {sp} is {pn[sp]}")
            # every connected symbol pin reaches the model: directly, or as a duplicate (second IN/OUT pin,
            # exposed pad) of a pin on the same net that the model has
            used = {sp for sp in pmap.values() if sp}
            model_nodes = set(tok[1:1 + len(mpins)])
            for sp, nt in c["pins"].items():
                if sp not in used and not nt.startswith("unconnected") and pn[sp] not in model_nodes:
                    errs.append(f"{ref}: symbol pin {sp} ({nt}) not connected to the model")
    return errs
