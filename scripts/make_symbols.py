"""Write the project symbol library kicad/aesa.kicad_sym (symbols KiCad does not ship).

  TLV320ADC5140   TI 4-channel 768 kHz audio ADC, WQFN-24 (RTW) + thermal pad 25.
                  Pin numbers and names from datasheet SBAS892A, Pin Functions table. Pin types
                  are for I2C control (ADDR1_MISO is only an address input there).
  TPS7A8400A      TI 3 A low-noise LDO with ANY-OUT, VQFN-20 3.5x3.5 mm (RGR0020A) + thermal pad 21.
                  Pin numbers from datasheet SBVS291C, Table 5-1 / Figure 5-1.
  LP38798         TI 800 mA low-noise LDO, 3-20 V in, WSON-12 4x4 mm (DNT) + exposed pad 13.
                  Pin numbers from datasheet SNOSCT6F, Pin Functions table.
  Repeated pins (IN, OUT, GND) are stacked; the hidden copies are passive so KiCad does not make them
  global power nets.

  python scripts/make_symbols.py
"""

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "kicad" / "aesa.kicad_sym"
FONT = "(effects\n\t\t\t\t\t(font\n\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t)\n\t\t\t\t)"


def prop(name, value, x, y, hide=False):
    h = "\n\t\t\t(hide yes)" if hide else ""
    return (f'\t\t(property "{name}" "{value}"\n\t\t\t(at {x} {y} 0){h}\n\t\t\t(effects\n\t\t\t\t(font\n'
            f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n')


def pin(kind, x, y, ang, name, num, hidden=False):
    h = "\n\t\t\t\t(hide yes)" if hidden else ""
    return (f'\t\t\t(pin {kind} line\n\t\t\t\t(at {x} {y} {ang})\n\t\t\t\t(length 5.08){h}\n'
            f'\t\t\t\t(name "{name}"\n\t\t\t\t\t{FONT}\n\t\t\t\t)\n'
            f'\t\t\t\t(number "{num}"\n\t\t\t\t\t{FONT}\n\t\t\t\t)\n\t\t\t)\n')


def tlv320adc5140():
    name = "TLV320ADC5140"
    w, h = 15.24, 25.4  # half width, half height of the body
    left = [("6", "IN1P_GPI1", "input"), ("7", "IN1M_GPO1", "input"), ("8", "IN2P_GPI2", "input"),
            ("9", "IN2M_GPO2", "input"), ("10", "IN3P_GPI3", "input"), ("11", "IN3M_GPO3", "input"),
            ("12", "IN4P_GPI4", "input"), ("13", "IN4M_GPO4", "input"), None,
            ("14", "SHDNZ", "input"), ("16", "ADDR0_SCLK", "input"), ("15", "ADDR1_MISO", "input"),
            ("17", "SCL_MOSI", "input"), ("18", "SDA_SSZ", "bidirectional")]
    right = [("23", "FSYNC", "bidirectional"), ("22", "BCLK", "bidirectional"), ("21", "SDOUT", "tri_state"),
             ("20", "GPIO1", "bidirectional"), None, ("5", "MICBIAS", "power_out"), ("3", "VREF", "passive"),
             ("2", "AREG", "passive"), ("24", "DREG", "passive")]
    top = [("1", "AVDD", "power_in", -5.08), ("19", "IOVDD", "power_in", 5.08)]
    bottom = [("4", "AVSS", "power_in", -2.54), ("25", "VSS", "power_in", 2.54)]
    out = [f'\t(symbol "{name}"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n',
           prop("Reference", "U", -w, h + 6.35), prop("Value", name, -w, -h - 7.62),
           prop("Footprint", "Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias",
                0, -h - 6.35, True),
           prop("Datasheet", "https://www.ti.com/lit/ds/symlink/tlv320adc5140.pdf", 0, -h - 8.89, True),
           prop("Description", "4-channel 768-kHz audio ADC, TDM/I2S, I2C/SPI, WQFN-24", 0, -h - 11.43, True),
           f'\t\t(symbol "{name}_0_1"\n\t\t\t(rectangle\n\t\t\t\t(start {-w} {h})\n\t\t\t\t(end {w} {-h})\n'
           f'\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n'
           f'\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n',
           f'\t\t(symbol "{name}_1_1"\n']
    for i, p in enumerate(left):
        if p:
            out.append(pin(p[2], -w - 5.08, h - 8.89 - 2.54 * i, 0, p[1], p[0]))  # below the vertical AVDD/IOVDD names
    for i, p in enumerate(right):
        if p:
            out.append(pin(p[2], w + 5.08, h - 8.89 - 2.54 * i, 180, p[1], p[0]))
    for num, nm, kind, x in top:
        out.append(pin(kind, x, h + 5.08, 270, nm, num))
    for num, nm, kind, x in bottom:
        out.append(pin(kind, x, -h - 5.08, 90, nm, num))
    out.append("\t\t)\n\t)\n")
    return "".join(out)


def ldo_symbol(name, w, h, left, right, bottom, fp, ds, desc):
    """Rectangular regulator symbol. left/right: [(y, stack)], bottom: [(x, stack)]; a stack is a list of
    (number, name, type, hidden) at one pin position, the first entry the visible pin."""
    out = [f'\t(symbol "{name}"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n',
           prop("Reference", "U", -w, h + 2.54), prop("Value", name, -w, -h - 10.16),
           prop("Footprint", fp, 0, -h - 12.7, True), prop("Datasheet", ds, 0, -h - 15.24, True),
           prop("Description", desc, 0, -h - 17.78, True),
           f'\t\t(symbol "{name}_0_1"\n\t\t\t(rectangle\n\t\t\t\t(start {-w} {h})\n\t\t\t\t(end {w} {-h})\n'
           f'\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n'
           f'\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n',
           f'\t\t(symbol "{name}_1_1"\n']
    for y, stack in left:
        for num, nm, kind, hid in stack:
            out.append(pin(kind, -w - 5.08, y, 0, nm, num, hid))
    for y, stack in right:
        for num, nm, kind, hid in stack:
            out.append(pin(kind, w + 5.08, y, 180, nm, num, hid))
    for x, stack in bottom:
        for num, nm, kind, hid in stack:
            out.append(pin(kind, x, -h - 5.08, 90, nm, num, hid))
    out.append("\t\t)\n\t)\n")
    return "".join(out)


def tps7a8400a():
    # ANY-OUT pins along the bottom (names vertical); body tall enough that they clear the side pins
    return ldo_symbol(
        "TPS7A8400A", 10.16, 10.16,
        left=[(7.62, [("15", "IN", "power_in", False), ("16", "IN", "passive", True), ("17", "IN", "passive", True)]),
              (5.08, [("14", "EN", "input", False)]),
              (2.54, [("12", "BIAS", "passive", False)]),
              (0.0, [("13", "NR/SS", "passive", False)])],   # a row clear of the vertical 800mV name
        right=[(7.62, [("1", "OUT", "power_out", False), ("19", "OUT", "passive", True), ("20", "OUT", "passive", True)]),
               (5.08, [("2", "SNS", "passive", False)]),
               (2.54, [("3", "FB", "input", False)]),
               (0.0, [("4", "PG", "open_collector", False)])],
        bottom=[(-7.62, [("11", "1.6V", "passive", False)]), (-5.08, [("10", "800mV", "passive", False)]),
                (-2.54, [("9", "400mV", "passive", False)]), (0.0, [("7", "200mV", "passive", False)]),
                (2.54, [("6", "100mV", "passive", False)]), (5.08, [("5", "50mV", "passive", False)]),
                (7.62, [("8", "GND", "power_in", False), ("18", "GND", "passive", True), ("21", "PAD", "passive", True)])],
        fp="Package_DFN_QFN:QFN-20-1EP_3.5x3.5mm_P0.5mm_EP2x2mm_ThermalVias",
        ds="https://www.ti.com/lit/ds/symlink/tps7a84a.pdf",
        desc="3 A low-noise LDO, ANY-OUT 0.8 V + grounded pins, VQFN-20 3.5x3.5 mm")


def lp38798():
    return ldo_symbol(
        "LP38798", 10.16, 7.62,
        left=[(5.08, [("1", "IN", "power_in", False), ("2", "IN", "passive", True), ("3", "IN(CP)", "passive", True)]),
              (0.0, [("5", "EN", "input", False)])],
        right=[(5.08, [("11", "OUT", "power_out", False), ("12", "OUT", "passive", True), ("10", "OUT(FB)", "passive", True)]),
               (0.0, [("9", "SET", "passive", False)]),
               (-2.54, [("8", "FB", "input", False)])],
        bottom=[(-5.08, [("4", "CP", "passive", False)]),
                (2.54, [("7", "GND", "power_in", False), ("6", "GND(CP)", "passive", True), ("13", "DAP", "passive", True)])],
        fp="Package_SON:WSON-12-1EP_4x4mm_P0.5mm_EP2.6x3mm_ThermalVias",
        ds="https://www.ti.com/lit/ds/symlink/lp38798.pdf",
        desc="800 mA low-noise LDO, 3-20 V in, VOUT = 1.2 V x (1 + R1/R2), WSON-12 4x4 mm")


def main():
    text = ('(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "make_symbols.py")\n'
            + tlv320adc5140() + tps7a8400a() + lp38798() + ")\n")
    OUT.write_text(text, encoding="utf-8")
    table = OUT.parent / "sym-lib-table"
    table.write_text('(sym_lib_table\n  (version 7)\n  (lib (name "aesa")(type "KiCad")'
                     '(uri "${KIPRJMOD}/aesa.kicad_sym")(options "")(descr "Project symbols"))\n)\n',
                     encoding="utf-8")
    print(f"wrote {OUT.name} and {table.name}")


if __name__ == "__main__":
    main()
