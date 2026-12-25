"""Optimized, costed BOM for JLCPCB assembly.

Reads the schematic BOM (kicad-cli, grouped by value + footprint), picks an LCSC part for every
line and prices the build:

  * resistors and ceramic capacitors: chosen from the jlcsearch parametric index. A part must meet
    the value, package, voltage (>=), dielectric (same or better: C0G > X7R > X5R) and tolerance
    (<=). Preference: JLCPCB Basic part (no $3 loading fee) > an extended part already used on
    another line (no new fee) > cheapest extended part. Stock is checked on JLCPCB.
  * everything else: the hand-checked choices in PICKS below (reasons in the comments).

Outputs
  fab/bom_jlcpcb.csv     JLCPCB upload format (Comment, Designator, Footprint, LCSC Part #)
  docs/bom.md            costed BOM, totals, parts bought elsewhere, optimization notes
  scripts/parts.json     value|footprint -> LCSC, read by scripts/sch_lcsc.py --force
  scripts/mpn.json       LCSC (or, for a part bought elsewhere, its value) -> MPN and maker: sch_lcsc.py's MPN fields

  python scripts/bom.py [--boards N] [--no-datasheets]   (N = 2 by default, the JLCPCB assembly minimum)
Then it runs scripts/datasheets.py, which keeps docs/datasheets/ in step with the BOM.
"""

import csv
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import KICAD_CLI  # noqa: E402
from jlc import jlc_search, jlcsearch, price_at  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEE = 3.0  # JLCPCB loading fee per extended part type, per order

# Hand-checked picks for non-passives: value -> (LCSC, note). Prices come from JLCPCB at run time.
PICKS = {
    "OPA1678IDR": ("C192421", "TI dual audio op-amp, RX front end; no cheaper part with the same noise/GBW"),
    "UCC27524DR": ("C465729", "TI dual 5 A gate driver; kept over the MX27524S clone ($0.12) for the datasheet and second sources"),
    "74HCT595D": ("C282339", "Nexperia. The $0.14 C52140404 'HCT' clone lists 2.7-5.5 V supply, i.e. HC-type inputs that "
                             "may not accept 3.3 V logic at 5 V; not worth $2 per board"),
    "BAV99": ("C2500", "Nexperia BAV99,215, JLCPCB Basic (was C68983, extended)"),
    "TLV320ADC5140": ("C2876368", "TI 4-channel 768 kHz audio ADC, 16 per board"),
    "SPH0641LU4H-1": ("C2879853", "Knowles PDM mic, stocked by JLCPCB, so it is assembled, not consigned"),
    "TPS54302DDCR": ("C311983", "TI 3 A buck, +5V: pin-compatible with the TPS54202, 3 A for the ADC rail"),
    "TPS61085DGKR": ("C113659", "TI 2 A-switch boost, +6V5 from +5V at 650 kHz; unencrypted TI model SLIM133"),
    "LMR33630BDDAR": ("C544370", "TI 3 A synchronous buck at 1.4 MHz, wired as the -6V5 inverting buck-boost "
                                 "(TI SNVA856); unencrypted TI inverting/buck model SNVMBH1"),
    "LP38798SD-ADJ/NOPB": ("C477935", "TI 800 mA low-noise LDO (5 uVrms, 3-20 V in), +5VA from +6V5; "
                                      "unencrypted TI model SNOM559"),
    "TPS7A8400ARGRR": ("C524802", "TI 3 A low-noise LDO (4.4 uVrms, ANY-OUT), +3V3A from +5V; "
                                  "unencrypted TI model SBVM574"),
    "TPS7A3301RGWR": ("C90082", "TI low-noise negative LDO, -5VA"),
    "LM2731XMF": ("C485804", "TI boost for VDRV; the LM2731XMFX/NOPB reel (2,830 in stock) of the same part"),
    "TLV75733PDBVR": ("C485517", "TI 1 A LDO, +3V3"),
    "74AHCT1G125": ("C7484", "TI SN74AHCT1G125DBVR"),
    "74LVC2G17": ("C50714", "TI SN74LVC2G17DCKR, SC-70-6, from the original maker: Schmitt-trigger inputs for the clocks "
                           "that arrive over the ribbon (schematic review 2026-12-24), Ioff, 5.5 V tolerant inputs"),
    "SN74LVC8T245PWR": ("C27643", "TI 8-bit dual-supply translator, board-to-board buffer: VCC isolation and Ioff, so "
                                  "each port is high-impedance when either board is unpowered (any power-up order)"),
    "TCA9517ADGKR": ("C201698", "TI I2C repeater, board-to-board buffer for the 6 I2C lines: I2C pins high-impedance "
                                "when unpowered; the A version tolerates targets with weaker pull-downs"),
    "TMP1075DGKR": ("C2864807", "TI I2C temperature sensor, +-1 C, open-drain alert, VSSOP-8 (0.65 mm pitch: easier to "
                               "hand-solder and probe than the TMP102's SOT-563): 4 per board"),
    "TPS26600PWPR": ("C544399", "TI 60 V eFuse: reverse polarity, over-voltage cut-off, 1.74 A circuit breaker, retries every 0.54 s after an overload"),
    "SS14": ("C2480", "40 V 1 A Schottky, JLCPCB Basic"),
    "SS54": ("C22452", "MDD SS54, 40 V 5 A Schottky in the same SMA package, JLCPCB Basic: the rail clamps D9506, "
                       "D9512, D9513, where its lower forward voltage (about 0.15 V at 0.1 A) keeps a dead rail "
                       "within the LDOs' 0.3 V reverse rating"),
    "SMD1812P200TF16": ("C20812", "2 A hold / 16 V 1812 polyfuse, half the price of the Littelfuse 1812L200/16DR"),
    "green": ("C12624", "KT-0603G InGaN, 210-430 mcd at 5 mA: rail indicator (green = rail up), bright at 0.3-1 mA. "
                        "No green 0603 LED is a Basic part"),
    "BZT52C16": ("C173426", "16 V Zener (15.3-17.1 V at 5 mA), SOD-123: VDRV over-voltage clamp D9530 into the LM2731's "
                            "FB; no 16 V Zener is a Basic part"),
    "red": ("C2286", "KT-0603R, Basic: across each green rail LED the other way round; lights if the rail is "
                     "reversed and holds the green LED's reverse voltage to about 2 V (25 mA, 5 V reverse rating)"),
    "100u 50V": ("C294509", "Lelon VZH101M1HTR-0810, 100 uF 50 V 8x10 electrolytic: the damped VIN/+5V bulk "
                            "(C9501 after the eFuse, C9550 at the power row, C9551 at the top LDOs, C9560 at the jack: damps the "
                            "cable ring at plug-in); pinned 2026-10-26 "
                            "after the parametric search stopped matching the can size"),
    "47u 50V": ("C970679", "Lelon RVT1H470M0607, 47 uF 50 V 6.3x7.7 electrolytic, VDRV bulk (pinned 2026-10-26)"),
    "600R@100MHz 0603": ("C1002", "Sunlord GZ1608D601TF, JLCPCB Basic; filters the 3V3_MIC rail (mics draw ~10 mA)"),
    "10u Isat>=8A": ("C408487", "Sunlord MWSA1004S-100MT, 10 uH (TI reference value), Irms 7.8 A, Isat 8.5 A: "
                                "above the TPS54302's 6 A maximum high-side current limit (+5V buck)"),
    "10u Isat>=5A": ("C2044906", "Bourns SRN8040TA-100M, 10 uH, Isat 5 A: +6V5 boost (2.0 A switch limit)"),
    "4.7u Isat>=5A": ("C78804", "Sunlord SWPA6045S4R7MT, 4.7 uH, 3.3 A rated, Isat 5.5 A: -6V5 inverter (above the "
                               "LMR33630's 5.05 A maximum peak limit) and its post filter"),
    "10u Isat>=2A": ("C79272", "Sunlord SWPA6045S100MT, 10 uH, Isat 3.5 A"),
    "1u Isat>=4A": ("C42193", "Sunlord SWPA4030S1R0NT, 1 uH, Isat 4.15 A: 12 V input filter (EMI, 2026-10-24)"),
    "12 V in (5.5x2.1)": ("C22434582", "CUI PJ-063AH (8 A); kept for the documented footprint"),
    "0.47 3W 2512 alloy": ("C2904267", "HoJLR2512-3W-470mR-1%, metal-alloy 3 W 2512: R9535 damps a VDRV short "
                                       "(one 16 mJ pulse, 320 W for microseconds; an alloy element takes it, a "
                                       "thick film may not)"),
    "TX power (shunt)": ("C492401", "1x2 2.54 mm pin header (add a 2.54 mm jumper shunt)"),
    "EX_IO1 (AXU3EGB J46)": ("C19193815", "2x20 2.54 mm shrouded box header"),
    "EX_IO2 (AXU3EGB J45)": ("C19193815", "2x20 2.54 mm shrouded box header"),
    "mic bus left (DNP)": ("C53200688", "2x4 2.54 mm through-hole pin header, not fitted (mic bus test / expansion)"),
    "mic bus right (DNP)": ("C53200688", "2x4 2.54 mm through-hole pin header, not fitted (mic bus test / expansion)"),
    "air sensor I2C (DNP)": ("C32713270", "1x4 2.54 mm through-hole pin header, not fitted (off-board air sensor)"),
    "SMBJ24CA": ("C113995", "MDD SMBJ24CA, 600 W bidirectional TVS (24 V stand-off, 26.7 V breakdown, 38.9 V clamp): "
                            "D9533 on the jack. Bidirectional, so a reversed adapter does not forward-bias it; "
                            "off for 12-24 V adapters; clamps under the TPS26600's 62 V rating"),
    "TPD2E2U06DRLR": ("C1972959", "TI two-line ESD clamp, 1.5 pF, 5.5 V working voltage, IEC 61000-4-2 level 4: "
                                  "U9901 on the off-board air-sensor I2C lines (J9905)"),
}
# Bought elsewhere and soldered by hand: value -> (source, unit USD, note)
OFFBOARD = {
    "CUSP-TR80-15-2500-TH": ("Future Electronics (391 in stock, $1.65 at 1, $1.54 at 1,250) or DigiKey "
                             "102-CUSP-TR80-15-2500-TH-ND (236 in stock, $2.88 at 1, $1.77 at 5,000)", 1.65,
                             "Same Sky 40 kHz transceiver, Ø9.8 mm, DNP for JLCPCB (hand-soldered); LCSC C4360724 "
                             "lists it from $0.95 but has none in stock (2026-10-23)"),
}
OFFBOARD_MAKER = {"CUSP-TR80-15-2500-TH": "Same Sky"}  # the value is the MPN
# Loose items that are not on the schematic but must be bought with the boards: (qty per board, part, source,
# unit USD, note)
LOOSE = [(1, "2.54 mm jumper shunt, long handle", "LCSC C2938578 (X2541-A1NIB)", 0.04,
          "fits J9502: without it VDRV never reaches the TX drivers; the handle makes it easy to pull "
          "(fit or pull only with the power off)")]
NO_PART = ("TestPoint:", "Jumper:SolderJumper")  # copper only

# Choices made for cost or availability (current state only: replaced parts are not recorded, user 2026-11-28)
CHANGES = [
    "Transducer: Same Sky CUSP-TR80-15-2500-TH (Ø9.8 mm, $1.65, 105 dB SPL at 10 V / 30 cm, 0.2-15 m, 1.6 ms "
    "ring-down), bought separately and hand-soldered; it is the largest single cost.",
    "ADCs: 16 x TI TLV320ADC5140 4-channel audio ADCs (about $3.30 each) sample all 64 channels at once at 192 kSPS.",
    "SPH0641LU4H-1 is stocked by JLCPCB (C2879853), so it is assembled, not consigned.",
    "Basic parts wherever one fits (no $3 fee): BAV99 (Nexperia C2500), the SS54 clamps, the red indicator LEDs, "
    "the indicator resistors (1206: 2k, 4.7k, 10k) and divider values where one sets the voltage (e.g. +5V 75k / 10k, "
    "VDRV 150k / 13k).",
    "Polyfuse SMD1812P200TF16 (2 A hold / 16 V, $0.12) as the back-up behind the TPS26600 eFuse.",
    "Mic bypass 100 nF C0G in 1206: JLCPCB stocks no 100 nF C0G in 0805.",
    "Ceramic capacitors that only need X5R/X7R share one part where the voltage allows "
    "(e.g. every 100 nF is CC0603KRX7R9BB104, 50 V).",
]

DIELECTRIC_RANK = {"C0G": 3, "NP0": 3, "X7R": 2, "X5R": 1}
MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "k": 1e3, "M": 1e6, "": 1.0}


def schematic_bom():
    out = os.path.join(ROOT, "build", "bom_raw.csv")
    subprocess.run([KICAD_CLI, "sch", "export", "bom", os.path.join(ROOT, "kicad", "aesa.kicad_sch"), "-o", out,
                    "--fields", "Reference,Value,Footprint,QUANTITY,DNP", "--group-by", "Value,Footprint",
                    "--ref-range-delimiter", ""], check=True, capture_output=True)
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    return [dict(refs=r["Reference"].split(","), value=r["Value"], fp=r["Footprint"],
                 qty=int(r["QUANTITY"]), dnp=bool(r["DNP"].strip()) or " DNP" in r["Value"]) for r in rows]


def package_of(fp):
    m = re.search(r"_(\d{4})_\d{4}Metric", fp)
    return m.group(1) if m else None


def parse_res(value):
    m = re.match(r"^([\d.]+)([kM]?)\s+([\d.]+)%", value)
    return (float(m.group(1)) * MULT[m.group(2)], float(m.group(3)) / 100) if m else None


def parse_cap(value):
    m = re.match(r"^([\d.]+)([pnu])\s+(\d+)V(?:\s+(C0G|NP0|X7R|X5R))?(?:\s+([\d.]+)%)?", value)
    if not m:
        return None
    return dict(c=float(m.group(1)) * MULT[m.group(2)], v=int(m.group(3)), diel=m.group(4),
                tol=float(m.group(5)) / 100 if m.group(5) else None)


class Picker:
    def __init__(self, boards):
        self.boards = boards
        self.used_ext = set()

    def verify(self, code, need):
        """JLCPCB record for an LCSC code if it is in stock for this build, else None."""
        for p in jlc_search(code, 5):
            if p["code"] == code:
                return p if p["stock"] >= need else None
        return None

    def choose(self, rows, need, ok):
        rows = [r for r in rows if ok(r)]
        rows.sort(key=lambda r: (not r["is_basic"], f"C{r['lcsc']}" not in self.used_ext,
                                 not r.get("is_preferred"), r.get("price1") or 9))
        for floor in (max(need, 500), need):  # prefer parts with a stock margin
            for r in rows[:15]:
                p = self.verify(f"C{r['lcsc']}", floor)
                if p:
                    return p
        return None

    def resistor(self, value, pkg, need):
        r_ohm, tol = parse_res(value)
        rows = jlcsearch("/resistors/list.json", package=pkg, resistance=f"{r_ohm:g}").get("resistors", [])
        return self.choose(rows, need, lambda r: abs(r["resistance"] - r_ohm) < 1e-6 * r_ohm
                           and (r["tolerance_fraction"] or 1) <= tol + 1e-9)

    def capacitor(self, spec, pkg, need, fp):
        rows = jlcsearch("/capacitors/list.json", capacitance=f"{spec['c']:g}",
                         **({"package": pkg} if pkg else {})).get("capacitors", [])

        def ok(r):
            if abs((r["capacitance_farads"] or 0) - spec["c"]) > 1e-3 * spec["c"] or (r["voltage_rating"] or 0) < spec["v"]:
                return False
            if spec["tol"] and (r["tolerance_fraction"] or 1) > spec["tol"] + 1e-9:
                return False
            if "CP_Elec" in fp:  # aluminium electrolytic: match the can size of the footprint
                d, l = re.search(r"CP_Elec_([\d.]+)x([\d.]+)", fp).groups()
                return r["capacitor_type"] != "ceramic" and r["package"].startswith(f"SMD,D{d}xL{l}")
            if r["capacitor_type"] != "ceramic":
                return False
            return DIELECTRIC_RANK.get(r["temperature_coefficient"], 0) >= DIELECTRIC_RANK.get(spec["diel"], 1)
        return self.choose(rows, need, ok)


def main():
    boards = int(sys.argv[sys.argv.index("--boards") + 1]) if "--boards" in sys.argv else 2
    sys.stdout.reconfigure(encoding="utf-8")
    pk = Picker(boards)
    lines, offboard, nopart, dnp, missing = [], [], [], [], []
    bom = schematic_bom()
    # specials first so their extended parts count as "already used" for the passives
    bom.sort(key=lambda b: (parse_res(b["value"]) is not None or parse_cap(b["value"]) is not None, b["value"]))
    for b in bom:
        if b["fp"].startswith(NO_PART):
            nopart.append(b)
            continue
        if b["value"] in OFFBOARD:
            offboard.append((b, *OFFBOARD[b["value"]]))
            continue
        if b["dnp"]:  # not assembled, but give it a part so it can be fitted later
            v = b["value"].replace(" DNP", "")
            b["part"] = (pk.resistor(v, package_of(b["fp"]), 0) if parse_res(v)
                         else pk.capacitor(parse_cap(v), package_of(b["fp"]), 0, b["fp"]) if parse_cap(v)
                         else pk.verify(PICKS[v][0], 0) if v in PICKS else None)
            dnp.append(b)
            continue
        need = b["qty"] * boards
        note = ""
        if b["value"] in PICKS:
            code, note = PICKS[b["value"]]
            part = pk.verify(code, 0)
            if part and part["stock"] < need:
                note += f" **LOW STOCK ({part['stock']})**"
        elif parse_res(b["value"]):
            part = pk.resistor(b["value"], package_of(b["fp"]), need)
        elif parse_cap(b["value"]):
            part = pk.capacitor(parse_cap(b["value"]), package_of(b["fp"]), need, b["fp"])
        else:
            part = None
        if not part:
            missing.append(b)
            continue
        if not part["basic"]:
            pk.used_ext.add(part["code"])
        lines.append(dict(b, part=part, note=note, unit=price_at(part, need)))
        print(f"{b['qty']:4d} {b['value'][:28]:28s} -> {part['code']:10s} {part['mpn'][:26]:26s} "
              f"{'BASIC' if part['basic'] else 'ext  '} ${price_at(part, need)}")

    # merge lines that ended up on the same LCSC part and footprint
    merged = {}
    for ln in lines:
        k = (ln["part"]["code"], ln["fp"])
        if k in merged:
            merged[k]["refs"] += ln["refs"]
            merged[k]["qty"] += ln["qty"]
            merged[k]["values"].append(ln["value"])
        else:
            merged[k] = dict(ln, values=[ln["value"]])
    lines = sorted(merged.values(), key=lambda m: (-m["qty"] * (m["unit"] or 0)))
    for m in lines:
        m["unit"] = price_at(m["part"], m["qty"] * boards)

    # ---- outputs
    os.makedirs(os.path.join(ROOT, "fab"), exist_ok=True)
    with open(os.path.join(ROOT, "fab", "bom_jlcpcb.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for m in sorted(lines, key=lambda m: m["refs"][0]):
            w.writerow([m["part"]["mpn"], ",".join(sorted(m["refs"])), m["fp"].split(":")[1], m["part"]["code"]])

    pmap = {f"{v}|{m['fp']}": m["part"]["code"] for m in lines for v in m["values"]}
    pmap.update({f"{b['value']}|{b['fp']}": "hand-solder" for b, *_ in offboard})
    pmap.update({f"{b['value']}|{b['fp']}": "none (copper)" for b in nopart})
    pmap.update({f"{b['value']}|{b['fp']}": f"{b['part']['code']} (DNP)" for b in dnp if b.get("part")})
    json.dump(pmap, open(os.path.join(ROOT, "scripts", "parts.json"), "w"), indent=1, sort_keys=True)
    mpns = {p["code"]: {"mpn": p["mpn"], "maker": p["maker"]}
            for p in [m["part"] for m in lines] + [b["part"] for b in dnp if b.get("part")]}
    mpns.update({b["value"]: {"mpn": b["value"], "maker": OFFBOARD_MAKER.get(b["value"], "")} for b, *_ in offboard})
    json.dump(mpns, open(os.path.join(ROOT, "scripts", "mpn.json"), "w", encoding="utf-8"), indent=1, sort_keys=True,
              ensure_ascii=False)

    parts_cost = sum(m["qty"] * (m["unit"] or 0) for m in lines)
    n_ext = len({m["part"]["code"] for m in lines if not m["part"]["basic"]})
    n_basic = len({m["part"]["code"] for m in lines if m["part"]["basic"]})
    off_cost = sum(b["qty"] * u for b, _, u, _ in offboard)
    n_parts = sum(m["qty"] for m in lines)
    big = sorted(lines, key=lambda m: -m["qty"] * (m["unit"] or 0))

    md = ["# Bill of materials", "",
          f"Generated by `scripts/bom.py` from the KiCad schematic; prices are JLCPCB's at the quantity for "
          f"**{boards} boards** (the assembly minimum). JLCPCB upload file: `fab/bom_jlcpcb.csv`.", "",
          "## Cost per board", "",
          "| Item | USD |", "|---|---:|",
          f"| Parts assembled by JLCPCB ({n_parts} parts, {len(lines)} lines) | {parts_cost:,.2f} |",
          f"| Extended-part loading fees ({n_ext} types × ${FEE:.0f}, per order, shared by {boards} boards) | "
          f"{n_ext * FEE / boards:,.2f} |",
          f"| Bought elsewhere, hand-soldered ({', '.join(b['value'] for b, *_ in offboard)}) | {off_cost:,.2f} |",
          f"| **Total parts per board** | **{parts_cost + n_ext * FEE / boards + off_cost:,.2f}** |", "",
          f"{n_basic} Basic part types (no fee), {n_ext} extended. PCB fabrication, assembly labour and "
          "shipping are not included.", "",
          "### Where the money goes", "", "| Part | Qty | Line USD | Share |", "|---|---:|---:|---:|"]
    total = parts_cost + off_cost
    rows_big = [(m["part"]["mpn"], m["qty"], m["qty"] * m["unit"]) for m in big[:6]]
    rows_big += [(b["value"], b["qty"], b["qty"] * u) for b, _, u, _ in offboard]
    for name, q, c in sorted(rows_big, key=lambda t: -t[2]):
        md.append(f"| {name} | {q} | {c:,.2f} | {100 * c / total:.0f} % |")
    md += ["", "## Cost and sourcing choices", ""] + [f"- {c}" for c in CHANGES]
    md += ["", "## Assembled parts", "",
           "| Qty | Value | LCSC | MPN | Maker | Type | Unit USD | Line USD | Stock | Note |",
           "|---:|---|---|---|---|---|---:|---:|---:|---|"]
    for m in big:
        p = m["part"]
        md.append(f"| {m['qty']} | {' / '.join(m['values'])} | {p['code']} | {p['mpn']} | {p['maker']} | "
                  f"{'Basic' if p['basic'] else 'ext'} | {m['unit']:.4f} | {m['qty'] * m['unit']:.2f} | "
                  f"{p['stock']:,} | {m['note']} |")
    md += ["", "## Bought elsewhere (hand-soldered)", "", "| Qty | Part | Source | Unit USD | Note |",
           "|---:|---|---|---:|---|"]
    for b, src, u, note in offboard:
        md.append(f"| {b['qty']} | {b['value']} | {src} | {u:.2f} | {note} |")
    md += ["", "## Loose items (not on the schematic; add them to the LCSC order)", "",
           "| Qty per board | Part | Source | Unit USD | Note |", "|---:|---|---|---:|---|"]
    for q, part, src, u, note in LOOSE:
        md.append(f"| {q} | {part} | {src} | {u:.2f} | {note} |")
    md += ["", "## Not ordered", "", "| Qty | Value | Why |", "|---:|---|---|"]
    for b in nopart:
        md.append(f"| {b['qty']} | {b['value']} | copper only ({b['fp'].split(':')[0]}) |")
    for b in dnp:
        md.append(f"| {b['qty']} | {b['value']} | do not populate (tuning option); fit "
                  f"{b['part']['code'] if b.get('part') else '?'} if needed |")
    if missing:
        md += ["", "## No part found", ""] + [f"- {b['value']} ({b['fp']}) × {b['qty']}" for b in missing]
    open(os.path.join(ROOT, "docs", "bom.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"\nparts {parts_cost:.2f} + fees {n_ext}x{FEE} / {boards} + offboard {off_cost:.2f} per board; "
          f"missing {len(missing)}")


if __name__ == "__main__":
    main()
    if "--no-datasheets" not in sys.argv:  # keep docs/datasheets/ in step with the BOM
        import datasheets
        datasheets.main()
