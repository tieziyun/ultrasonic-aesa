"""Independent cross-check of the PSpice-for-TI netlists (sim/psp/<bench>.cir) against the schematic.

  python sim/psp_xcheck.py            every bench in psp_benches.ORDER, plus a list of stale .cir files
  python sim/psp_xcheck.py b5_start   only these benches
  python sim/psp_xcheck.py -v ...     also each bench's boundary nets and model notes

A second check, written apart from sim/pspnet.py and sharing none of its code, so a bug there cannot hide:
- the schematic side is KiCad's netlist of the whole hierarchical design (kicad-cli, XML), filtered to the two
  power sheets: not the standalone sheet export that pspnet.py reads;
- the simulation side is the .cir file as written, i.e. exactly what PSpice runs;
- comparison by connectivity: every KiCad net touched by a simulated part must be exactly one simulation node and
  every node exactly one net (GND = node 0, and nothing else on node 0); values compared numerically by an own
  parser; diode polarity by the symbol's pin names (A/K), not pin numbers;
- each TI model's pins mapped to package pins by a table typed from the datasheets' pin tables (DS_PINS), not
  from pspnet.MODEL; package pins the model lacks (second IN pin, exposed pad) must share a modelled pin's net;
- the ordered part (Value) must be simulated with its own model (PART_MODEL); no DNP part may be simulated.

psp_queue.py runs check() on every netlist it writes and refuses to run one with errors.
"""

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
from common import KICAD_CLI  # noqa: E402

TI = Path(r"C:\cds_spb_home\cdssetup\pspTILibDir")
PSP = HERE / "psp"
SHEETFILES = {"power.kicad_sch": "power", "power_analog.kicad_sch": "power_analog"}

# TI model pin -> package pin, typed from the pin tables in docs/datasheets (2026-12-02). None: no package pin.
DS_PINS = {
    "TPS26600_TRANS": {"IN_0": "1", "IN_1": "2", "UVLO": "3", "NC_0": "4", "OVP": "5", "MODE": "6", "SHDN_N": "7",
                       "RTN": "8", "GND": "9", "IMON": "10", "ILIM": "11", "dVdT": "12", "NC_1": "13", "FLT_N": "14",
                       "OUT_0": "15", "OUT_1": "16", "PAD": "17"},          # HTSSOP-16; PowerPad to RTN
    "TPS54302_TRANS": {"GND": "1", "PH": "2", "VIN": "3", "VSENSE": "4", "EN": "5", "BOOT": "6"},  # SOT-23-6
    "LM2731X_TRANS": {"SW": "1", "GND": "2", "FB": "3", "SHDN_N": "4", "VIN": "5"},               # SOT-23-5
    "TLV75733P_TRANS": {"VIN": "1", "GND": "2", "EN": "3", "NC": "4", "VOUT": "5"},              # SOT-23-5 (DBV)
    "TPS61085": {"COMP": "1", "FB": "2", "EN": "3", "PGND": "4", "SW": "5", "IN": "6", "FREQ": "7", "SS": "8"},
    "LMR33630B_TRANS": {"PGND_0": "1", "PGND_1": "1", "VIN_0": "2", "VIN_1": "2", "EN": "3", "PG": "4", "FB": "5",
                        "VCC": "6", "BOOT": "7", "SW": "8", "AGND": "9", "NC": None},          # HSOIC-8; pad = AGND
    "LP38798-ADJ": {"VIN": "1", "IN_CP": "3", "CP": "4", "EN": "5", "GND_CP": "6", "GND": "7", "FB": "8",
                    "SET": "9", "OUT_FB": "10", "OUT": "11"},                                   # WSON-12
    "TPS7A3301": {"OUT": "1", "FB": "3", "GND": "7", "EN": "13", "NR_SS": "14", "IN": "15"},   # VQFN-20 (RGW)
    "TPS7A84_TRANS": {"OUT_1": "1", "SNS": "2", "FB": "3", "PG": "4", "50mV": "5", "100mV": "6", "200mV": "7",
                      "GND_1": "8", "400mV": "9", "800mV": "10", "1P6V": "11", "BIAS": "12", "NR_SS": "13",
                      "EN": "14", "IN_1": "15", "IN_2": "16", "IN_3": "17", "GND_2": "18", "OUT_2": "19",
                      "OUT_3": "20", "PAD": "21"},                                              # VQFN-20 (RGR)
}
# ordered part (KiCad Value) -> the TI model it must be simulated with. The TPS7A8400A runs on TI's TPS7A84 model
# (2016, the version before the A; no TPS7A84A model in the library): same pinout and function.
PART_MODEL = {"TPS26600PWPR": "TPS26600_TRANS", "TPS54302DDCR": "TPS54302_TRANS", "LM2731XMF": "LM2731X_TRANS",
              "TLV75733PDBVR": "TLV75733P_TRANS", "TPS61085DGKR": "TPS61085", "LMR33630BDDAR": "LMR33630B_TRANS",
              "LP38798SD-ADJ/NOPB": "LP38798-ADJ", "TPS7A3301RGWR": "TPS7A3301", "TPS7A8400ARGRR": "TPS7A84_TRANS"}
PASSIVE = ("Device:R", "Device:C", "Device:C_Polarized", "Device:L")
SFX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1, "k": 1e3, "K": 1e3, "M": 1e6,
       "meg": 1e6, "g": 1e9}


def kval(v):
    """KiCad Value -> number: '47.5k 1%', '4k7', '100u 50V', '2.2', '0R1'."""
    m = re.match(r"\s*(\d+)([pnuµmkKMR])(\d+)\b", v)          # RKM notation: 4k7, 0R1
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * (1 if m.group(2) == "R" else SFX[m.group(2)])
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([pnuµmkKM]?)", v)
    return float(m.group(1)) * SFX[m.group(2)] if m else None


def sval(s):
    """SPICE number -> float: '10u', '2.2k', '100Meg', '{22u*CSCALE}' (the corner factor is not applied)."""
    m = re.match(r"(\d+(?:\.\d+)?(?:e[-+]?\d+)?)(meg|[fpnumkg])?", s.strip("{}").split("*")[0], re.I)
    return float(m.group(1)) * SFX[(m.group(2) or "").lower()]


_KICAD = {}


def kicad():
    """(comps, pins, pin names) of the two power sheets, from KiCad's netlist of the whole design; re-exported
    whenever a sheet file changes."""
    stamp = tuple(sorted((p.name, p.stat().st_mtime_ns) for p in (REPO / "kicad").glob("*.kicad_sch")))
    if _KICAD.get("stamp") != stamp:
        xml = REPO / "sim" / "gen" / "aesa_xcheck.xml"
        xml.parent.mkdir(exist_ok=True)
        subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", str(xml),
                        str(REPO / "kicad" / "aesa.kicad_sch")], check=True, capture_output=True)
        root = ET.parse(xml).getroot()
        comps, pins, names = {}, {}, {}
        for c in root.iter("comp"):
            props = {p.get("name"): p.get("value") for p in c.findall("property")}
            sheet = SHEETFILES.get(props.get("Sheetfile"))
            if not sheet:
                continue
            ls = c.find("libsource")
            comps[c.get("ref")] = dict(sheet=sheet, value=c.findtext("value"), lib=f"{ls.get('lib')}:{ls.get('part')}",
                                       dnp="dnp" in props or " DNP" in c.findtext("value"))
        for n in root.iter("net"):
            for nd in n.findall("node"):
                if nd.get("ref") in comps:
                    pins[(nd.get("ref"), nd.get("pin"))] = n.get("name")
                    names[(nd.get("ref"), nd.get("pin"))] = nd.get("pinfunction") or ""
        _KICAD.update(stamp=stamp, data=(comps, pins, names))
    return _KICAD["data"]


_SUBCKT = {}


def subckt_order(model):
    """Pin names of .SUBCKT <model> in PSpice for TI's library, in order."""
    if model not in _SUBCKT:
        _SUBCKT[model] = None
        for f in sorted(TI.iterdir()):
            if f.suffix.lower() != ".lib":
                continue
            m = re.search(r"^\.SUBCKT\s+" + re.escape(model) + r"\s(.*?)(?=^[^+])", f.read_text(encoding="latin-1"),
                          re.M | re.S | re.I)
            if m:
                body = " ".join(ln.lstrip("+") for ln in m.group(1).splitlines())
                _SUBCKT[model] = re.split(r"\bPARAMS:|\bOPTIONAL:", body, flags=re.I)[0].split()
                break
    return _SUBCKT[model]


def parse_cir(text):
    """[(section, tokens)] of the element lines; section 'sch' (from the sheets), 'whatif' or 'bench'."""
    out, sect = [], None
    for ln in text.splitlines():
        if ln.startswith("* ----"):
            if "kicad/" in ln or "end of what-if" in ln:
                sect = "sch"
            else:
                sect = "whatif" if "what-if" in ln else "bench"
            continue
        if ln and ln[0] not in "*.+":
            out.append((sect, ln.split()))
    return out


def expected(bench):
    """Fitted parts the bench must simulate: those in its block's section boxes (scripts/power_sections.py, read
    through pspnet.section_refs: which parts form a block is a drawing choice, not a fact of the netlist)."""
    import psp_benches as PB
    import pspnet
    comps = kicad()[0]
    want = set()
    for sheet, secs, refs in PB.BLOCKS[bench["block"]]:
        got = pspnet.section_refs(sheet, KICAD_CLI, secs)
        if refs == "NOT_BOOST":
            got -= PB.BOOST
        elif refs is not None:
            got &= set(refs)
        want |= got
    return {r for r in want if r in comps and not comps[r]["dnp"]
            and not comps[r]["lib"].endswith(("TestPoint", "Barrel_Jack"))}


def check(text, expect=None):
    """Errors and an information dict for one netlist's text; expect: the parts it must hold (expected())."""
    comps, kpins, pname = kicad()
    els = parse_cir(text)
    errs, notes = [], []
    simpin, included = {}, set()
    by_name = {t[0]: t for _, t in els}
    whatif = {t[0] for s, t in els if s == "whatif"}
    for sect, tok in els:
        if sect != "sch":
            continue
        m = re.match(r"(RESR|RNC2|RNC|DT2|DT|[RCLDX])_(.+)$", tok[0])
        if not m:
            errs.append(f"{tok[0]}: element in a schematic section that is not a schematic part")
            continue
        kind, ref = m.groups()
        if kind in ("RESR", "RNC", "RNC2"):
            continue
        if ref not in comps:
            errs.append(f"{tok[0]}: no part {ref} on the power sheets")
            continue
        c = comps[ref]
        included.add(ref)
        if c["dnp"]:
            errs.append(f"{ref}: not fitted (DNP) but simulated")
        if kind in "RCL":
            a, b = tok[1], tok[2]
            if kind == "C" and f"RESR_{ref}" in by_name:          # electrolytic: C in series with its ESR
                b = by_name[f"RESR_{ref}"][2]
                notes.append(f"{ref} '{c['value']}': ESR {by_name[f'RESR_{ref}'][3]} ohm")
            simpin[(ref, "1")], simpin[(ref, "2")] = a, b
            if c["lib"] in PASSIVE:
                want, got = kval(c["value"]), sval(tok[3])
                if want is None or abs(got - want) > 1e-9 * abs(want):
                    errs.append(f"{ref}: {tok[3]} in the netlist, '{c['value']}' on the schematic")
                if "*" in tok[3]:
                    notes.append(f"{ref}: scaled by the corner ({tok[3]})")
            else:
                notes.append(f"{ref} {c['lib'].split(':')[1]} '{c['value']}': {tok[3]} ohm")
        elif kind == "D":
            pn = {p: pname[(r, p)] for (r, p) in kpins if r == ref}
            an = [p for p, nm in pn.items() if nm.upper().startswith("A")]
            ka = [p for p, nm in pn.items() if nm.upper().startswith("K")]
            if len(an) != 1 or len(ka) != 1:
                errs.append(f"{ref}: anode and cathode not found among the pin names {pn}")
                continue
            simpin[(ref, an[0])], simpin[(ref, ka[0])] = tok[1], tok[2]
            notes.append(f"{ref} '{c['value']}': model {tok[3]}")
        elif kind in ("DT", "DT2"):    # bidirectional TVS: two diodes in anti-series, cathodes on pins 1 and 2
            if c["lib"] != "Device:D_TVS":
                errs.append(f"{ref}: TVS element on a {c['lib']}")
                continue
            other = by_name.get(f"{'DT2' if kind == 'DT' else 'DT'}_{ref}")
            if other is None or other[1] != tok[1]:
                errs.append(f"{ref}: TVS half {tok[0]} without its partner on the same anode node")
            simpin[(ref, "1" if kind == "DT" else "2")] = tok[2]
            notes.append(f"{ref} '{c['value']}': model {tok[3]} (anti-series pair)")
        elif kind == "X":
            model = tok[tok.index("PARAMS:") - 1] if "PARAMS:" in tok else tok[-1]
            order = subckt_order(model)
            if order is None:
                errs.append(f"{ref}: model {model} is not in PSpice for TI's library")
                continue
            if PART_MODEL.get(c["value"]) != model:
                errs.append(f"{ref}: {c['value']} simulated with {model}, expected {PART_MODEL.get(c['value'])}")
                continue
            dmap = DS_PINS[model]
            for mp, nd in zip(order, tok[1:1 + len(order)]):
                if mp not in dmap:
                    errs.append(f"{ref}: model pin {mp} missing from DS_PINS")
                    continue
                pk = dmap[mp]
                kn = kpins.get((ref, pk)) if pk else None
                if kn is None or kn.startswith("unconnected"):
                    if not nd.startswith(f"{ref}_"):  # unconnected pins get their own node <ref>_<pin>
                        errs.append(f"{ref}: model pin {mp} (package pin {pk}, unconnected) on node {nd}")
                    continue
                if simpin.get((ref, pk), nd) != nd:
                    errs.append(f"{ref}: package pin {pk} on two nodes, {simpin[(ref, pk)]} and {nd}")
                simpin[(ref, pk)] = nd
            modelled = {kpins[(ref, p)] for p in dmap.values() if p and (ref, p) in kpins}
            for (r, p), kn in kpins.items():
                if r == ref and p not in dmap.values() and not kn.startswith("unconnected") and kn not in modelled:
                    errs.append(f"{ref}: pin {p} ({pname[(r, p)]}) on {kn}, a net no model pin reaches")
    net2nodes, node2nets = defaultdict(set), defaultdict(set)
    for (r, p), nd in simpin.items():
        kn = kpins.get((r, p))
        if kn is None:
            errs.append(f"{r} pin {p}: on node {nd} in the netlist, no such pin in KiCad")
            continue
        net2nodes[kn].add(nd)
        node2nets[nd].add(kn)
    for kn, nds in sorted(net2nodes.items()):
        if len(nds) > 1:
            errs.append(f"KiCad net {kn} split over nodes {sorted(nds)}")
        if (kn == "GND") != ("0" in nds):
            errs.append(f"KiCad net {kn} on node {sorted(nds)}: GND must be node 0, and only GND")
    for nd, kns in sorted(node2nets.items()):
        if len(kns) > 1:
            errs.append(f"node {nd} joins KiCad nets {sorted(kns)}")
    for (r, p), kn in kpins.items():   # every connected pin of a simulated two-pin part is in the netlist
        if r in included and (r, p) not in simpin and not kn.startswith("unconnected") \
                and comps[r]["lib"].startswith(("Device:", "Jumper:", "Connector_Generic:")):
            errs.append(f"{r} pin {p} on {kn}: missing from the netlist")
    if expect is not None:
        for r in sorted(expect - included):
            if not any(r == m.group(1) for w in whatif for m in [re.match(r"[A-Z]+_(.+)$", w)] if m):
                errs.append(f"{r} ({comps[r]['value']}): in the block but missing from the netlist")
        for r in sorted(included - expect):
            errs.append(f"{r} ({comps[r]['value']}): in the netlist but not in the block")
    # boundary: nets that reach fitted parts the bench leaves out, and what the bench connects there
    sheets = {comps[r]["sheet"] for r in included}
    fitted = {r for r, c in comps.items() if c["sheet"] in sheets and not c["dnp"]
              and not c["lib"].endswith(("TestPoint", "Barrel_Jack")) and not c["lib"].startswith("power:")}
    outside = defaultdict(set)
    for (r, p), kn in kpins.items():
        if r in fitted - included and kn in net2nodes and kn != "GND":
            outside[kn].add(r)
    bench_at = defaultdict(list)
    for s, t in els:
        if s == "bench":
            for nd in t[1:3]:
                bench_at[nd].append(t[0])
    boundary = [f"{kn} (also on {', '.join(sorted(rs))}): bench {', '.join(bench_at[next(iter(net2nodes[kn]))]) or '-'}"
                for kn, rs in sorted(outside.items())]
    return errs, dict(included=included, fitted=fitted, boundary=boundary, notes=sorted(set(notes)),
                      whatif=sorted(whatif))


def main(argv):
    sys.path.insert(0, str(HERE))
    import psp_benches as PB
    verbose = "-v" in argv
    names = [a for a in argv if not a.startswith("-")] or PB.ORDER
    total, seen = 0, set()
    for nm in names:
        cir = PSP / f"{nm}.cir"
        if not cir.exists():
            print(f"{nm}: no netlist yet")
            continue
        errs, info = check(cir.read_text(encoding="ascii", errors="replace"), expected(PB.BY_NAME[nm]))
        seen |= info["included"]
        total += len(errs)
        print(f"{nm}: {len(info['included'])} schematic parts, " + (f"{len(errs)} ERRORS" if errs else "matches")
              + (f", what-if parts {info['whatif']}" if info["whatif"] else ""))
        for e in errs:
            print("    ERROR", e)
        if verbose:
            for b in info["boundary"]:
                print("    boundary", b)
            for n in info["notes"]:
                print("    note", n)
    if names == PB.ORDER:
        comps = kicad()[0]
        fitted = {r for r, c in comps.items() if not c["dnp"] and not c["lib"].endswith(("TestPoint", "Barrel_Jack"))
                  and not c["lib"].startswith("power:")}
        print(f"fitted power parts in no bench: {sorted(fitted - seen) or 'none'}")
        stale = sorted(p.stem for p in PSP.glob("*.cir") if p.stem not in PB.ORDER)
        print(f".cir files of no current bench: {stale or 'none'}")
        total += len(stale)
    print(f"{total} errors")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
