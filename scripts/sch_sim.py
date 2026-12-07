"""Attach SPICE models to the parts of a sheet (KiCad Sim.* fields), so the sheet itself can be
simulated: in KiCad's simulator, or exported with
  kicad-cli sch export netlist --format spice
and run in LTspice by sim/run.py.

Models: sim/models/aesa_parts.lib (channel), the vendors' IC models in sim/models/vendor/ (TI; the
copies there have their syntax adapted for LTspice, the originals are in vendor/orig/), package wrappers
(sim/models/lmr33630b_wrap.lib), stand-ins in power_parts.lib.
Passives get their numeric value (the Value field carries ratings, e.g. "1n 50V C0G 1%"). Parts marked
DNP, test points and connectors without a model are left out (Sim.Enable 0).

  python scripts/sch_sim.py kicad/channel.kicad_sch kicad/power.kicad_sch kicad/power_analog.kicad_sch
"""

import re
import sys
from pathlib import Path
from common import block_end

LIB = "${KIPRJMOD}/../sim/models/aesa_parts.lib"
VENDOR = "${KIPRJMOD}/../sim/models/vendor/"
PLIB = "${KIPRJMOD}/../sim/models/power_parts.lib"
SUBCKT = {  # lib_id -> (library, model name, symbol pin -> model pin)
    "Amplifier_Operational:OPA1678": (LIB, "OPA1678_DUAL", "1=1 2=2 3=3 4=4 5=5 6=6 7=7 8=8"),
    "Diode:BAV99": (LIB, "BAV99", "1=1 2=2 3=3"),
    "Device:Speaker_Ultrasound": (LIB, "CUSP_TR80", "1=1 2=2"),
    # power ICs: vendor models; the symbol pin numbers are the datasheets' (stacked pins share a net)
    "Regulator_Switching:TPS54302": (VENDOR + "TPS54302_TRANS.LIB", "TPS54302_TRANS",
                                     "1=GND 2=PH 3=VIN 4=VSENSE 5=EN 6=BOOT"),
    "Regulator_Switching:LM2731XMF": (VENDOR + "LM2731X_TRANS.LIB", "LM2731X_TRANS",
                                      "1=SW 2=GND 3=FB 4=SHDN_N 5=VIN"),
    "Regulator_Switching:TPS61085DGK": (VENDOR + "TPS61085_TRANS.LIB", "TPS61085",
                                        "1=COMP 2=FB 3=EN 4=PGND 5=SW 6=IN 7=FREQ 8=SS"),
    # LMR33630BDDAR drawn with its base symbol LMR33640ADDA (same pinout); HSOIC wrapper of TI's model
    "Regulator_Switching:LMR33640ADDA": ("${KIPRJMOD}/../sim/models/lmr33630b_wrap.lib", "LMR33630B_DDA",
                                         "1=PGND 2=VIN 3=EN 4=PG 5=FB 6=VCC 7=BOOT 8=SW 9=PAD"),
    "Regulator_Linear:TLV75733PDBV": (VENDOR + "TLV75733P_TRANS.lib", "TLV75733P_TRANS",
                                      "1=VIN 2=GND 3=EN 4=NC 5=VOUT"),
    "Regulator_Linear:TPS7A3301RGW": (VENDOR + "TPS7A3301.lib", "TPS7A3301",
                                      "1=OUT 3=FB 7=GND 13=EN 14=NR_SS 15=IN"),
    "aesa:LP38798": (VENDOR + "LP38798.LIB", "LP38798-ADJ",
                     "1=VIN 3=IN_CP 4=CP 5=EN 6=GND_CP 7=GND 8=FB 9=SET 10=OUT_FB 11=OUT"),
    "aesa:TPS7A8400A": (VENDOR + "TPS7A84_TRANS.LIB", "TPS7A84_TRANS",
                        "1=OUT_1 2=SNS 3=FB 4=PG 5=50mV 6=100mV 7=200mV 8=GND_1 9=400mV 10=800mV 11=1P6V "
                        "12=BIAS 13=NR_SS 14=EN 15=IN_1 16=IN_2 17=IN_3 18=GND_2 19=OUT_2 20=OUT_3 21=PAD"),
    # stand-in (its TI model is encrypted, simulated in TI's PSpice framework instead)
    "Power_Management:TPS26600PWP": (PLIB, "EFUSE_STANDIN", "1=IN 15=OUT"),
}
DIODE = {  # lib_id -> (library, model name); pin 1 = cathode, 2 = anode
    "Device:D_Schottky": (PLIB, "SS14"),
    "Device:LED": (PLIB, "LED_GREEN"),
    "Device:D_Zener": (PLIB, "DZ16"),
}
DIODE_BY_VALUE = {  # value -> (library, model name), ahead of DIODE: parts that share a symbol but not a model
    "SS54": (PLIB, "SS54"),
    "green": (PLIB, "LED_GREEN"),
    "red": (PLIB, "LED_RED"),
    "BZT52C16": (PLIB, "DZ16"),
}
FIXED_R = {  # parts simulated as a resistor: lib_id -> ohms (from their datasheets / fitted state)
    "Jumper:SolderJumper_2_Open": "1m",         # solder jumper, open as built: simulated soldered closed (in use)
    "Connector_Generic:Conn_01x02": "1m",       # J9502 VDRV shunt header, shunt fitted
    "Device:Polyfuse": "0.1",                    # SMD1812P200TF16: 0.1 ohm (LCSC listing)
    "Device:L_Ferrite": "0.45",                  # GZ1608D601TF: DC resistance 0.45 ohm max (Sunlord table)
}


def number(value):
    m = re.match(r"\s*([\d.]+)\s*([pnumkKM]?)", value)
    if not m:
        return None
    return m.group(1) + {"": "", "p": "p", "n": "n", "u": "u", "m": "m", "k": "k", "K": "k", "M": "Meg"}[m.group(2)]


def prop(name, val, x, y):
    return [f'\t\t(property "{name}" "{val}"', f"\t\t\t(at {x} {y} 0)", "\t\t\t(effects",
            "\t\t\t\t(font", "\t\t\t\t\t(size 1.27 1.27)", "\t\t\t\t)", "\t\t\t\t(hide yes)", "\t\t\t)", "\t\t)"]


def main(path):
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    out, i, n = [], 0, 0
    while i < len(lines):
        if lines[i] == "\t(symbol" and lines[i + 1].startswith("\t\t(lib_id "):
            j = block_end(lines, i)
            blk = lines[i:j + 1]
            text = "\n".join(blk)
            lib = re.search(r'\(lib_id "([^"]+)"\)', text).group(1)
            val = re.search(r'\(property "Value" "([^"]*)"', text).group(1)
            x, y = re.search(r"\n\t\t\(at ([\d.\-]+) ([\d.\-]+)", text).groups()
            # drop earlier Sim.* fields
            keep, k = [], 0
            while k < len(blk):
                if blk[k].startswith('\t\t(property "Sim.'):
                    k = block_end(blk, k) + 1
                    continue
                keep.append(blk[k])
                k += 1
            blk = keep
            new = []
            # unfitted parts ("DNP" in the value, e.g. the snubbers); the transducer is DNP for assembly
            # only (hand-fitted), so the DNP flag alone does not remove a part from the simulation
            dnp = " DNP" in val
            if dnp and not lib.startswith("power:"):
                new = prop("Sim.Enable", "0", x, y)  # not fitted: not simulated
            elif lib in ("Device:R", "Device:C", "Device:L", "Device:C_Polarized") and number(val):
                kind = {"Device:C_Polarized": "C"}.get(lib, lib.split(":")[1])
                new = prop("Sim.Device", kind, x, y) + prop("Sim.Params", f"{kind.lower()}={number(val)}", x, y)
            elif lib in FIXED_R:
                new = prop("Sim.Device", "R", x, y) + prop("Sim.Params", f"r={FIXED_R[lib]}", x, y)
            elif lib in DIODE:
                lpath, name = DIODE_BY_VALUE.get(val.split(" ")[0]) or DIODE[lib]
                new = (prop("Sim.Library", lpath, x, y) + prop("Sim.Name", name, x, y)
                       + prop("Sim.Device", "D", x, y) + prop("Sim.Pins", "1=K 2=A", x, y))
            elif lib in SUBCKT:
                lpath, name, pins = SUBCKT[lib]
                new = (prop("Sim.Library", lpath, x, y) + prop("Sim.Name", name, x, y)
                       + prop("Sim.Device", "SUBCKT", x, y) + prop("Sim.Pins", pins, x, y))
            elif not lib.startswith("power:"):
                new = prop("Sim.Enable", "0", x, y)  # no model: leave it out of the simulation
            if new:
                at = next(m for m, l in enumerate(blk) if l.startswith("\t\t(pin ") or l.startswith("\t\t(instances"))
                blk = blk[:at] + new + blk[at:]
                n += 1
            out += blk
            i = j + 1
            continue
        out.append(lines[i])
        i += 1
    Path(path).write_text("\n".join(out), encoding="utf-8")
    print(f"{path}: simulation fields on {n} parts")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
