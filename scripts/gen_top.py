"""Generate the hierarchy above the cell sheets, and the per-instance references.

Three levels:
  aesa.kicad_sch (page 1)  a block diagram of the signal flow. Its blocks are the sheet symbols
                           of the group sheets below, plus Power and the FPGA headers.
  group sheets             tx.kicad_sch (16 x tx_group + 4 x en_buf), array.kicad_sch
                           (64 x channel), adcs.kicad_sch (16 x adc), mics.kicad_sch (8 x mic), temps.kicad_sch (4 x temp),
                           clocks.kicad_sch (9 x clk_buf). Each places its cells and joins their
                           ports to global labels (DRVn, RXn, TX_*, ADC_*, MIC_*).
  cell sheets              channel, adc, tx_group, en_buf, clk_buf, mic (one file, reused),
                           power, power_analog and headers (one-off, directly under the top sheet).

It then rewrites every cell symbol's (instances ...) block so each instance has its own
reference: <letters><sheet id><number:02d>. Sheet ids: CH n -> n (R101..R6409), ADC k -> 70+k (k = 1..16),
TXG k -> 100+k, TXEN j -> 120+j, CLKB j -> 130+j (j = 1..10), MIC m -> 140+m, power and power_analog 95 (their
local references are unique across the two), headers 99.
Run it after editing any sheet (it then exports docs/schematics/aesa_schematic.pdf; --no-pdf skips that):

  C:\\Users\\Tiezi\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe scripts\\gen_top.py
"""

import re
import sys
import textwrap
import uuid
from pathlib import Path
from common import DATE, REV, block_end, tx_element

KICAD = Path(__file__).resolve().parent.parent / "kicad"
PROJECT = "aesa"
ROOT_UUID = "35d88121-1d5f-4a62-9009-788ea6bf93dd"  # keep stable across runs
NS = uuid.UUID("6f1e3a52-0000-4000-8000-0000000000a5")


def uid(name):
    return str(uuid.uuid5(NS, name))


# ---- s-expression snippets ------------------------------------------------------------------
def label(name, x, y, angle):
    just = "right" if angle == 180 else "left"
    return (f'\t(global_label "{name}"\n\t\t(shape passive)\n\t\t(at {x:.2f} {y:.2f} {angle})\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n'
            f'\t\t(uuid "{uid("lbl" + name + str(x) + str(y))}")\n\t)\n')


def wire(x1, y1, x2, y2, key):
    return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f})\n\t\t)\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{uid(key)}")\n\t)\n')


def no_connect(x, y, key):
    return f'\t(no_connect\n\t\t(at {x:.2f} {y:.2f})\n\t\t(uuid "{uid("nc" + key)}")\n\t)\n'


def text(s, x, y, size, key, bold=False, color=None):
    b = "\n\t\t\t\t(bold yes)" if bold else ""
    c = f"\n\t\t\t\t(color {color})" if color else ""
    return (f'\t(text "{s}"\n\t\t(exclude_from_sim no)\n\t\t(at {x:.2f} {y:.2f} 0)\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size}){b}{c}\n\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n'
            f'\t\t(uuid "{uid("txt" + key)}")\n\t)\n')


def line(pts, key, width=0.35, dash=False, color=None):
    xy = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in pts)
    c = f"\n\t\t\t(color {color})" if color else ""
    return (f'\t(polyline\n\t\t(pts\n\t\t\t{xy}\n\t\t)\n\t\t(stroke\n\t\t\t(width {width})\n'
            f'\t\t\t(type {"dash" if dash else "default"}){c}\n\t\t)\n\t\t(uuid "{uid("pl" + key)}")\n\t)\n')


POWER = "170 0 0 1"   # power arrows and power text: dark red, so blue means signal


def arrow(pts, key, label_text=None, label_at=None, color=None):
    """Polyline with an open arrowhead at the last point, and an optional caption."""
    out = [line(pts, key, color=color)]
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
    a, w = 2.5, 1.2
    if dx:
        out.append(line([(x1 - dx * a, y1 - w), (x1, y1), (x1 - dx * a, y1 + w)], key + "h", color=color))
    else:
        out.append(line([(x1 - w, y1 - dy * a), (x1, y1), (x1 + w, y1 - dy * a)], key + "h", color=color))
    if label_text:
        out.append(text(label_text, label_at[0], label_at[1], 1.6, key, color=color))
    return "".join(out)


def rect(x1, y1, x2, y2, key, dash=False):
    return (f'\t(rectangle\n\t\t(start {x1:.2f} {y1:.2f})\n\t\t(end {x2:.2f} {y2:.2f})\n\t\t(stroke\n'
            f'\t\t\t(width 0.35)\n\t\t\t(type {"dash" if dash else "default"})\n\t\t)\n\t\t(fill\n'
            f'\t\t\t(type none)\n\t\t)\n\t\t(uuid "{uid("rc" + key)}")\n\t)\n')


def schematic(file_uuid, paper, title, body):
    return (f'(kicad_sch\n\t(version 20260101)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
            f'\t(uuid "{file_uuid}")\n\t(paper "{paper}")\n\t(title_block\n\t\t(title "{title}")\n'
            f'\t\t(date "{DATE}")\n\t\t(rev "{REV}")\n\t\t(company "Hybrid 8x8 ultrasonic AESA")\n\t)\n'
            f'\t(lib_symbols)\n{body}'
            f'\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n')


# ---- sheet symbols --------------------------------------------------------------------------
class Sheet:
    def __init__(self, name, file, sid, x, y, w, h, fill=None):
        self.name, self.file, self.sid = name, file, sid
        self.x, self.y, self.w, self.h = x, y, w, h
        self.uuid = uid("sheet" + name)
        self.pins = []  # (pin name, type, side, net or None)
        self.parent = f"/{ROOT_UUID}"  # instance path of the sheet that holds this symbol
        self.page = None
        self.fill = fill

    @property
    def path(self):
        return f"{self.parent}/{self.uuid}"

    def text(self):
        fill = f"(color {self.fill})" if self.fill else "(color 0 0 0 0.0000)"
        out = [f'\t(sheet\n\t\t(at {self.x:.2f} {self.y:.2f})\n\t\t(size {self.w:.2f} {self.h:.2f})\n'
               f'\t\t(fields_autoplaced yes)\n\t\t(stroke\n\t\t\t(width 0.1524)\n\t\t\t(type solid)\n\t\t)\n'
               f'\t\t(fill\n\t\t\t{fill}\n\t\t)\n\t\t(uuid "{self.uuid}")\n'
               f'\t\t(property "Sheetname" "{self.name}"\n\t\t\t(at {self.x:.2f} {self.y - 0.71:.2f} 0)\n'
               f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size {1.8 if self.fill else 1.27} {1.8 if self.fill else 1.27})\n'
               f'\t\t\t\t\t(bold {"yes" if self.fill else "no"})\n\t\t\t\t)\n\t\t\t\t(justify left bottom)\n\t\t\t)\n\t\t)\n'
               f'\t\t(property "Sheetfile" "{self.file}"\n\t\t\t(at {self.x:.2f} {self.y + self.h + 0.59:.2f} 0)\n'
               f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left top)\n\t\t\t\t(hide yes)\n\t\t\t)\n\t\t)\n']
        extra = []
        left = [p for p in self.pins if p[2] == "left"]
        right = [p for p in self.pins if p[2] == "right"]
        for side, pins in (("left", left), ("right", right)):
            for i, (pname, ptype, _, net) in enumerate(pins):
                px = self.x if side == "left" else self.x + self.w
                py = self.y + 2.54 * (i + 1)
                ang = 180 if side == "left" else 0
                just = "left" if side == "left" else "right"
                out.append(f'\t\t(pin "{pname}" {ptype}\n\t\t\t(at {px:.2f} {py:.2f} {ang})\n'
                           f'\t\t\t(uuid "{uid(self.name + pname)}")\n\t\t\t(effects\n\t\t\t\t(font\n'
                           f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify {just})\n\t\t\t)\n\t\t)\n')
                if net:  # 2.54 mm stub so the label doesn't sit on the pin name
                    x2 = px - 2.54 if ang == 180 else px + 2.54
                    extra.append(wire(px, py, x2, py, "w" + self.name + pname) + label(net, x2, py, ang))
                else:
                    extra.append(no_connect(px, py, self.name + pname))
        out.append(f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "{self.parent}"\n'
                   f'\t\t\t\t\t(page "{self.page}")\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')
        return "".join(out), "".join(extra)


# ---- the cells, by group ---------------------------------------------------------------------
def cells():
    """{group file: [cell sheets]} with positions inside each group sheet."""
    g = {}
    arr = []
    for n in range(1, 65):  # 8 x 8, column-major = element order on the board (CH n: column (n-1)//8)
        c, r = divmod(n - 1, 8)
        s = Sheet(f"CH{n:02d}", "channel.kicad_sch", n, 27.94 + 48.26 * c, 45.72 + 25.4 * r, 22.86, 5.08)
        s.pins = [("DRV_OUT", "input", "left", f"DRV{n}"), ("RX_OUT", "output", "right", f"RX{n}")]
        arr.append(s)
    g["array.kicad_sch"] = arr

    adcs = []
    for k in range(1, 17):  # 16 x 4 channels; group g = 4 ADCs on one SDA line and one BCLK/FSYNC output
        r, c = divmod(k - 1, 4)
        grp, idx = divmod(k - 1, 4)
        s = Sheet(f"ADC{k:02d}", "adc.kicad_sch", 70 + k, 50.8 + 88.9 * c, 50.8 + 45.72 * r, 25.4, 22.86)
        # IN1 is the rightmost input column on the board: each column's RX lanes leave their bundle innermost
        # first, so the lowest row of the four goes to the farthest input (IN4) and nothing crosses
        s.pins = [(f"IN{j}", "input", "left", f"RX{4 * (k - 1) + j}") for j in range(1, 5)]   # elements in order
        s.pins += [("BCLK", "input", "left", f"ADC_BCLK_{'ABCD'[grp]}"),
                   ("FSYNC", "input", "left", f"ADC_FSYNC_{'ABCD'[grp]}"),
                   ("A0", "input", "left", "+3V3" if idx & 1 else "GND"),
                   ("A1", "input", "left", "+3V3" if idx & 2 else "GND"),
                   ("SDOUT", "output", "right", f"ADC_SDOUT{k}"),
                   ("SDA", "bidirectional", "right", f"ADC_SDA{grp + 1}")]
        adcs.append(s)
    g["adcs.kicad_sch"] = adcs

    abcd, tx = "ABCD", []
    for k in range(1, 17):  # 16 groups of 4 elements (one 595 + two UCC27524 each)
        r, c = divmod(k - 1, 4)
        s = Sheet(f"TXG{k:02d}", "tx_group.kicad_sch", 100 + k, 50.8 + 91.44 * c, 50.8 + 33.02 * r, 25.4, 12.7)
        s.pins = [("SDI", "input", "left", f"TX_SDI{k - 1}"),
                  ("SCK", "input", "left", f"TX_SCK_{abcd[(k - 1) // 4]}"),
                  ("LATCH", "input", "left", f"TX_LATCH_{abcd[(k - 1) // 4]}"),
                  ("EN", "input", "left", f"TX_EN{(k - 1) // 4 + 1}")]
        # TX group k drives elements 4(k-1)+1 .. 4k on DRV1..DRV4 (common.tx_element); on the board the even group
        # of a column (rows 4-7) sits next to the array
        s.pins += [(f"DRV{i}", "output", "right", f"DRV{tx_element(k, i)}") for i in range(1, 5)]
        tx.append(s)
    for j in range(1, 5):  # one TX-enable buffer per 4 groups (8 drivers, 16 EN pins)
        s = Sheet(f"TXEN{j}", "en_buf.kicad_sch", 120 + j, 50.8 + 91.44 * (j - 1), 195.58, 25.4, 5.08)
        s.pins = [("IN", "input", "left", "TX_EN_FPGA"), ("OUT", "output", "right", f"TX_EN{j}")]
        tx.append(s)
    g["tx.kicad_sch"] = tx

    clocks = [("TX_SCK", "TX_SCK_A", "TX_SCK_B"), ("TX_SCK", "TX_SCK_C", "TX_SCK_D"),
              ("TX_LATCH", "TX_LATCH_A", "TX_LATCH_B"), ("TX_LATCH", "TX_LATCH_C", "TX_LATCH_D"),
              ("ADC_BCLK", "ADC_BCLK_A", "ADC_BCLK_B"), ("ADC_BCLK", "ADC_BCLK_C", "ADC_BCLK_D"),
              ("ADC_FSYNC", "ADC_FSYNC_A", "ADC_FSYNC_B"), ("ADC_FSYNC", "ADC_FSYNC_C", "ADC_FSYNC_D"),
              ("MIC_CLK_IN", "MIC_CLK_A", "MIC_CLK_B"), ("MIC_CLK_IN", "MIC_CLK_C", "MIC_CLK_D")]
    clk = []
    for j, (src, o1, o2) in enumerate(clocks, start=1):  # each output drives <= 4 loads
        r, c = divmod(j - 1, 4)
        s = Sheet(f"CLKB{j}", "clk_buf.kicad_sch", 130 + j, 50.8 + 91.44 * c, 50.8 + 33.02 * r, 25.4, 7.62)
        s.pins = [("IN", "input", "left", src), ("OUT1", "output", "right", o1), ("OUT2", "output", "right", o2)]
        clk.append(s)
    g["clocks.kicad_sch"] = clk

    mics = []
    for m in range(1, 9):  # pairs share DATA (SEL high / low) and a clock: MIC_CLK_A mics 1-2, B 3-4, C 5-6, D 7-8
        r, c = divmod(m - 1, 4)
        s = Sheet(f"MIC{m}", "mic.kicad_sch", 140 + m, 50.8 + 91.44 * c, 50.8 + 33.02 * r, 25.4, 7.62)
        s.pins = [("CLK", "input", "left", f"MIC_CLK_{'ABCD'[(m - 1) // 2]}"),
                  ("SEL", "input", "left", "3V3_MIC" if m % 2 else "GND"),
                  ("DATA", "output", "right", f"MIC_DATA{(m - 1) // 2}")]
        mics.append(s)
    g["mics.kicad_sch"] = mics

    temps = []
    for k in range(1, 5):  # TEMP1 +5V buck, TEMP2 VDRV boost, TEMP3 +3V3A LDO, TEMP4 array area
        s = Sheet(f"TEMP{k}", "temp.kicad_sch", 150 + k, 50.8 + 91.44 * (k - 1), 50.8, 25.4, 12.7)
        a = k - 1  # I2C address 0x48 + a (A2 low in the cell)
        s.pins = [("SCL", "input", "left", "ADC_SCL"),
                  ("A0", "input", "left", "+3V3" if a & 1 else "GND"),
                  ("A1", "input", "left", "+3V3" if a & 2 else "GND"),
                  ("SDA", "bidirectional", "right", "TEMP_SDA"),
                  ("ALERT", "output", "right", "TEMP_ALERT")]
        temps.append(s)
    g["temps.kicad_sch"] = temps

    # board-to-board buffers (2026-12-04): A = FPGA side (F_ nets at the headers), B = panel side (plain names)
    iso = []
    # unused channels: an A-to-B spare's input follows a static FPGA signal (F_ADC_SHDNZ: four more CMOS inputs on
    # that FPGA pin, a few uA and pF), its output is open; tied to GND instead, the buffer's bidirectional A pins
    # would sit on a power net and fail ERC. A B-to-A spare is open on both sides (100 k pull-down on its B input).
    spare_a2b, spare_b2a = [("F_ADC_SHDNZ", None)], [(None, None)]
    groups8 = [("A2B", [(f"F_TX_SDI{i}", f"TX_SDI{i}") for i in range(0, 8)]),
               ("A2B", [(f"F_TX_SDI{i}", f"TX_SDI{i}") for i in range(8, 16)]),
               ("A2B", [(f"F_{n}", n) for n in ("TX_EN_FPGA", "TX_CLR_N", "TX_OE_N", "ADC_SHDNZ")] + spare_a2b * 4),
               ("B2A", [(f"F_ADC_SDOUT{i}", f"ADC_SDOUT{i}") for i in range(1, 9)]),
               ("B2A", [(f"F_ADC_SDOUT{i}", f"ADC_SDOUT{i}") for i in range(9, 17)]),
               ("B2A", [(f"F_MIC_DATA{i}", f"MIC_DATA{i}") for i in range(4)] + [("F_TEMP_ALERT", "TEMP_ALERT")]
                + spare_b2a * 3)]
    for j, (d, chans) in enumerate(groups8, start=1):
        r, c = divmod(j - 1, 3)
        tx = d == "A2B"   # iso8_tx: FPGA to panel; iso8_rx: panel to FPGA
        s = Sheet(f"ISO{j}", "iso8_tx.kicad_sch" if tx else "iso8_rx.kicad_sch", 160 + j, 50.8 + 101.6 * c,
                  50.8 + 45.72 * r, 25.4, 25.4)
        s.pins = [(f"A{k}", "input" if tx else "output", "left", a) for k, (a, _) in enumerate(chans, start=1)]
        s.pins += [("OE_N", "input", "left", "ISO_OE_N")]
        s.pins += [(f"B{k}", "output" if tx else "input", "right", b) for k, (_, b) in enumerate(chans, start=1)]
        iso.append(s)
    for j, (l1, l2) in enumerate((("ADC_SCL", "ADC_SDA1"), ("ADC_SDA2", "ADC_SDA3"), ("ADC_SDA4", "TEMP_SDA")),
                                 start=1):
        s = Sheet(f"I2CB{j}", "i2c_iso.kicad_sch", 170 + j, 50.8 + 101.6 * (j - 1), 152.4, 25.4, 7.62)
        s.pins = [("CH1_A", "bidirectional", "left", f"F_{l1}"), ("CH2_A", "bidirectional", "left", f"F_{l2}"),
                  ("CH1_B", "bidirectional", "right", l1), ("CH2_B", "bidirectional", "right", l2)]
        iso.append(s)
    g["isolation_tx.kicad_sch"] = iso[:3]   # ISO1-3: FPGA to panel
    g["isolation_rx.kicad_sch"] = iso[3:]   # ISO4-6: panel to FPGA; I2CB1-3: I2C both ways
    return g


GROUP_INFO = {  # file: (sheet name, paper, title, note)
    "tx.kicad_sch": ("TX drive", "A3", "TX drive: 16 shift-register/driver groups, 4 enable buffers",
                     "TX drive. The FPGA streams 16 serial lines (TX_SDI0-15) into 16 tx_group cells (TX_SDIn feeds "
                     "TXG n+1); each drives 4 elements (DRV). TX_EN_FPGA reaches the drivers through 4 en_buf cells."),
    "array.kicad_sch": ("Transceivers", "A3", "Transceivers: 64 channels (8 x 8 grid)",
                        "Transceiver array. Channel n = element n of the 8 x 8 grid, numbered down the columns (as on the board). Each channel "
                        "takes DRVn from the TX drive and returns its amplified echo RXn to the ADCs."),
    "adcs.kicad_sch": ("ADCs", "A3", "ADCs: 16 x TLV320ADC5140 (4 channels each)",
                       "ADCs. ADC k digitises RX 4(k-1)+1 ... 4k and returns one TDM line (SDOUTk). Group g "
                       "(ADC 4g-3 ... 4g) shares SDAg and BCLK/FSYNC output g; A1/A0 give each ADC of a group its "
                       "own I2C address."),
    "mics.kicad_sch": ("MEMS mics", "A3", "MEMS microphones: 8 x SPH0641LU4H-1",
                       "MEMS mics. Mics 2k-1 and 2k share MIC_DATAk-1 (SEL high on the odd one). "
                       "One clock per mic pair: MIC_CLK_A mics 1-2, B 3-4, C 5-6, D 7-8."),
    "temps.kicad_sch": ("Temperature sensors", "A3", "Temperature sensors: 4 x TMP1075",
                        "Temperature sensors. TEMP1 beside the +5V buck, TEMP2 beside the VDRV boost, TEMP3 beside "
                        "the +3V3A LDO, TEMP4 in the array area. All on TEMP_SDA (J2 pin 28) with ADC_SCL; "
                        "A1/A0 give addresses 0x48-0x4B; ALERT (open drain) shared on TEMP_ALERT (J2 pin 29)."),
    "isolation_tx.kicad_sch": ("Isolation to panel", "A3",
                               "Isolation to the panel: 3 x SN74LVC8T245",
                               "Board-to-board isolation, FPGA to panel: TX data and control lines, high-impedance when "
                               "either board is off. A = FPGA side (F_ nets, FPGA_3V3), B = panel (+3V3). ISO3's spare A "
                               "inputs follow F_ADC_SHDNZ (a CMOS input must not float); spare outputs open. The other "
                               "half: Isolation to FPGA and I2C."),
    "isolation_rx.kicad_sch": ("Isolation to FPGA and I2C", "A3",
                               "Isolation to the FPGA, I2C: 3 x SN74LVC8T245, 3 x TCA9517A",
                               "Board-to-board isolation, panel to FPGA: ADC data, mic data, TEMP_ALERT (ISO4-6), and the "
                               "six I2C lines both ways (I2CB1-3). High-impedance when either board is off. ISO6's spare "
                               "B inputs sit on their 100 k pull-downs; spare outputs open. The clocks bypass these "
                               "buffers: their 74LVC2G34 tolerate inputs while unpowered."),
    "clocks.kicad_sch": ("Clock buffers", "A3", "Clock buffers: 10 x 74LVC2G34",
                         "Clock buffers. Each FPGA clock enters one or two clk_buf cells; every output "
                         "drives at most 4 loads through 47 R."),
}


# ---- top sheet: block diagram -----------------------------------------------------------------
def top_blocks():
    """Sheet symbols on the top page, as the boxes of the block diagram (x, y, w, h)."""
    blue, green, orange, grey = "225 236 255 1.0000", "226 245 226 1.0000", "255 238 214 1.0000", "238 238 238 1.0000"
    yellow = "255 250 210 1.0000"
    return {
        "headers.kicad_sch": Sheet("FPGA headers J1/J2", "headers.kicad_sch", 99, 86.36, 60.96, 40.64, 121.92, grey),
        "isolation_tx.kicad_sch": Sheet("Isolation to panel", "isolation_tx.kicad_sch", 0, 134.62, 60.96, 20.32,
                                        45.72, yellow),
        "isolation_rx.kicad_sch": Sheet("Isolation to FPGA and I2C", "isolation_rx.kicad_sch", 0, 134.62, 121.92,
                                        20.32, 60.96, yellow),
        "clocks.kicad_sch": Sheet("Clock buffers", "clocks.kicad_sch", 0, 172.72, 104.14, 48.26, 20.32, grey),
        "tx.kicad_sch": Sheet("TX drive", "tx.kicad_sch", 0, 236.22, 60.96, 55.88, 25.4, orange),
        "array.kicad_sch": Sheet("Transceivers", "array.kicad_sch", 0, 320.04, 60.96, 35.56, 121.92, blue),
        "adcs.kicad_sch": Sheet("ADCs", "adcs.kicad_sch", 0, 236.22, 157.48, 55.88, 25.4, green),
        "mics.kicad_sch": Sheet("MEMS mics", "mics.kicad_sch", 0, 172.72, 205.74, 48.26, 20.32, grey),
        "temps.kicad_sch": Sheet("Temperature sensors", "temps.kicad_sch", 0, 172.72, 134.62, 38.1, 15.24, grey),
        "power.kicad_sch": Sheet("Power 1", "power.kicad_sch", 95, 86.36, 223.52, 40.64, 15.24, grey),
        "power_analog.kicad_sch": Sheet("Power 2 (analog)", "power_analog.kicad_sch", 95, 86.36, 246.38, 40.64,
                                        15.24, grey),
    }


def top_drawing():
    o = []
    o.append(text("Hybrid 8x8 ultrasonic AESA: how the signal flows", 25.4, 27.94, 3.0, "t0", bold=True))
    steps = ["1. The FPGA streams one TX bit per element (16 serial lines, 10 MHz) and the clocks.",
             "2. TX drive: shift registers latch the bits; gate drivers switch each element between 0 and 15 V.",
             "3. Transceivers: the 64 CUSP-TR80 elements emit 40 kHz through the front waveguide (20 mm pitch -> 4.1 mm at its "
             "face); echoes return the same way.",
             "4. The diode T/R switch and limiter protect the receiver; amplifier + 40 kHz band-pass give x22.",
             "5. ADCs: 16 x TLV320ADC5140 sample all 64 channels at once, 192 kSPS (raw waveform, amplitude and phase).",
             "6. The samples go back to the FPGA over the ribbon, which forms the beams. 8 MEMS mics add wideband audio."]
    for i, s in enumerate(steps):
        o.append(text(s, 25.4, 35.56 + 4.32 * i, 1.8, f"s{i}"))
    # FPGA board (off-board) and ultrasound/air (off-board): dashed boxes
    o.append(rect(25.4, 60.96, 66.04, 182.88, "fpga", dash=True))
    o.append(text("ALINX AXU3EGB", 28.0, 70.0, 2.0, "f1", bold=True))
    for i, s in enumerate(["Zynq UltraScale+", "(off-board)", "", "beamforming,", "TX timing,", "ADC readout"]):
        o.append(text(s, 28.0, 76.0 + 4.0 * i, 1.6, f"f2{i}"))
    o.append(rect(391.16, 60.96, 403.86, 182.88, "air", dash=True))  # inside the A3 frame (x < 410)
    o.append(text("Air /", 392.4, 70.0, 2.0, "a1", bold=True))
    o.append(text("target", 392.4, 75.0, 2.0, "a2", bold=True))
    # Front waveguide (mechanical, 3D-printed, not on the board): between the elements and the air
    o.append(rect(365.76, 60.96, 384.81, 182.88, "wg", dash=True))
    o.append(text("Waveguide", 367.0, 68.58, 1.8, "wg0", bold=True))
    for i, s in enumerate(["3D-printed,", "off-board", "", "64 ducts:", "20 mm pitch", "-> 4.1 mm", "at the face",
                           "", "8 mic ducts", "", "docs/", "waveguide.md"]):
        o.append(text(s, 367.0, 73.66 + 3.3 * i, 1.4, f"wg{i + 1}"))
    # Ribbon between the FPGA board and the headers (both directions)
    o.append(arrow([(66.04, 73.66), (86.36, 73.66)], "r1"))
    o.append(arrow([(86.36, 172.72), (66.04, 172.72)], "r2"))
    o.append(text("2 ribbons", 67.5, 70.0, 1.5, "r3"))
    # Board-to-board isolation: a wall between the headers and the panel. Every line passes it (short arrows
    # headers <-> wall) except the five clocks, which pass through the gap between its two halves.
    o.append(arrow([(127.0, 73.66), (134.62, 73.66)], "w1"))
    o.append(arrow([(134.62, 142.24), (127.0, 142.24)], "w2"))
    o.append(arrow([(134.62, 170.18), (127.0, 170.18)], "w3"))
    o.append(arrow([(134.62, 177.8), (127.0, 177.8)], "w4"))
    # TX path
    o.append(arrow([(154.94, 73.66), (236.22, 73.66)], "tx1", "TX_SDI0-15, TX_EN_FPGA, TX_OE_N, TX_CLR_N", (157.48, 71.12)))
    o.append(arrow([(127.0, 114.3), (172.72, 114.3)], "ck1", "clocks", (157.48, 111.76)))
    o.append(arrow([(220.98, 109.22), (264.16, 109.22), (264.16, 86.36)], "ck2", "SCK, LATCH", (231.14, 106.68)))
    o.append(arrow([(220.98, 119.38), (264.16, 119.38), (264.16, 157.48)], "ck3", "BCLK, FSYNC", (231.14, 124.46)))
    o.append(arrow([(215.9, 124.46), (215.9, 205.74)], "ck4", "PDM clock", (202.0, 160.0)))   # left of its arrow, clear of the power riser
    o.append(arrow([(292.1, 73.66), (320.04, 73.66)], "dr", "DRV1-64", (294.0, 71.12)))
    o.append(text("0 / 15 V", 294.0, 78.74, 1.5, "dr2"))
    # Acoustic path
    o.append(arrow([(355.6, 99.06), (365.76, 99.06)], "us1", "40 kHz", (356.2, 96.52)))
    o.append(arrow([(384.81, 99.06), (391.16, 99.06)], "us3"))
    o.append(arrow([(391.16, 139.7), (384.81, 139.7)], "us4"))
    o.append(arrow([(365.76, 139.7), (355.6, 139.7)], "us2", "echo", (356.2, 137.16)))
    # the mics listen through ducts of their own in the waveguide
    o.append(arrow([(375.29, 182.88), (375.29, 218.44), (220.98, 218.44)], "us5",
                   "sound: one waveguide duct per mic", (286.0, 215.9)))   # between the +3V3A and ±5VA drops
    # RX path
    o.append(arrow([(320.04, 170.18), (292.1, 170.18)], "rx", "RX1-64", (294.0, 167.64)))
    o.append(text("echo x22", 294.0, 175.26, 1.5, "rx2"))
    o.append(arrow([(236.22, 170.18), (154.94, 170.18)], "ad", "ADC_SDOUT1-16 (TDM), I2C", (157.48, 167.64)))
    o.append(arrow([(172.72, 215.9), (149.86, 215.9), (149.86, 182.88)], "mc", "MIC_DATA0-3 (PDM)", (151.13, 199.39)))
    o.append(arrow([(172.72, 142.24), (154.94, 142.24)], "tp", "TEMP_SDA,", (156.21, 139.7)))
    o.append(text("ALERT", 156.21, 147.32, 1.6, "tp2"))
    # (captions sit inside the blocks, which are otherwise empty)
    # Captions under the boxes
    caps = [("16 x 74HCT595 + 32 x UCC27524", 238.76, 71.12), ("4 x enable buffer", 238.76, 74.93),
            ("64 x: T/R diodes,", 322.58, 73.66), ("CUSP-TR80, limiter,", 322.58, 77.47),
            ("x6 amp, 40 kHz band-pass", 322.58, 81.28),
            ("16 x TLV320ADC5140, 192 kSPS", 238.76, 167.64), ("10 x 74LVC2G34, 47 R", 175.26, 112.4),
            ("inputs safe unpowered (Ioff)", 175.26, 117.48),
            ("8 x SPH0641 PDM", 175.26, 215.9), ("4 x TMP1075, I2C", 175.26, 143.51), ("J1 = AXU3EGB J46", 88.9, 96.52), ("(TX, mics)", 88.9, 100.33),
            ("J2 = AXU3EGB J45", 88.9, 106.68), ("(ADCs)", 88.9, 110.49),
            # inside the wall: which supply each side runs on, so either board can be off
            ("3 x LVC8T245", 135.89, 67.31),
            ("left side:", 135.89, 81.28), ("FPGA_3V3", 135.89, 84.46),
            ("right side:", 135.89, 90.17), ("panel +3V3", 135.89, 93.35),
            ("either board", 135.89, 100.33), ("may be off", 135.89, 103.51),
            ("3 x LVC8T245", 135.89, 128.27), ("3 x TCA9517A", 135.89, 132.08),
            ("left side:", 135.89, 152.4), ("FPGA_3V3", 135.89, 155.58),
            ("right side:", 135.89, 161.29), ("panel +3V3", 135.89, 164.47),
            # inside the two power boxes, which are otherwise empty
            ("12 V -> VIN, +5V, VDRV,", 88.9, 231.14), ("+3V3, 3V3_MIC", 88.9, 234.95),
            ("+5V -> ±6V5, ±5VA, +3V3A", 88.9, 254.0), ("(receivers, ADCs)", 88.9, 257.81)]
    for i, (s, x, y) in enumerate(caps):
        o.append(text(s, x, y, 1.5, f"c{i}"))
    # Where the power goes (dark red; blue is for signals). Power 1 feeds a bus along y 231 (right of its box),
    # Power 2 a bus along y 250 that runs under it; each block gets a drop labelled with its rails. The Power 2
    # drops sit right of the Power 1 bus's end, so the two buses never cross.
    P = POWER
    b1, b2 = 231.14, 250.19
    o.append(arrow([(121.92, 238.76), (121.92, 246.38)], "pw1", "+5V", (123.19, 243.84), color=P))
    o.append(line([(127.0, b1), (254.0, b1)], "pb1", color=P))                         # Power 1 bus
    o.append(line([(127.0, b2), (342.9, b2)], "pb2", color=P))                         # Power 2 bus
    o.append(arrow([(106.68, 223.52), (106.68, 182.88)], "pd1", "+3V3, +5V", (108.0, 203.2), color=P))    # headers
    o.append(arrow([(142.24, b1), (142.24, 182.88)], "pd2", "+3V3", (143.5, 203.2), color=P))          # isolation
    # (the upper isolation half's +3V3 is named in its box, "right side: panel +3V3"; an arrow there crossed the
    # lower half's heading)
    o.append(arrow([(196.85, b1), (196.85, 226.06)], "pd4", "3V3_MIC", (198.1, 230.0), color=P))         # mics
    # TX drive, clock buffers, temperature sensors: one riser at x 228.6 between the mics and the ADCs
    o.append(arrow([(228.6, b1), (228.6, 81.28), (236.22, 81.28)], "pd5", color=P))
    o.append(text("VDRV, +5V, +3V3", 229.9, 200.66, 1.5, "pd5t", color=P))
    o.append(arrow([(228.6, 129.54), (218.44, 129.54), (218.44, 124.46)], "pd6", "+3V3", (220.5, 133.35), color=P))
    o.append(arrow([(228.6, 144.78), (210.82, 144.78)], "pd7", "+3V3", (220.5, 148.6), color=P))
    o.append(arrow([(254.0, b1), (254.0, 182.88)], "pd8", "+3V3", (255.3, 203.2), color=P))             # ADC I/O
    o.append(arrow([(279.4, b2), (279.4, 182.88)], "pd9", "+3V3A", (280.7, 203.2), color=P))           # ADC analog
    o.append(arrow([(342.9, b2), (342.9, 182.88)], "pd10", "±5VA", (344.2, 203.2), color=P))           # receivers
    o.append(text("Power 1: 12 V jack -> eFuse -> VIN; +5V buck, VDRV 15 V boost (TX), +3V3, 3V3_MIC (filtered +3V3).",
                  132.08, 237.49, 1.6, "pw0", color=P))
    o.append(text("Every rail: test point, isolation jumper, indicator (green LED = up, red = reversed). "
                  "Dark red = power, blue = signals.", 132.08, 241.3, 1.6, "pw1t", color=P))
    o.append(text("Power 2 (analog): +5V -> ±6V5 -> ±5VA (receivers), +3V3A (ADC analog supply).", 132.08, 257.81,
                  1.6, "p3", color=P))
    red = P
    for k, (s, x, y) in enumerate([("FPGA_3V3, +3V3, +5V", 88.9, 180.98), ("+3V3", 175.26, 122.56),
                                   ("VDRV (drivers), +5V (logic)", 238.76, 84.46), ("±5VA (receivers)", 322.58, 180.98),
                                   ("+3V3A (analog), +3V3 (I/O)", 238.76, 180.98), ("3V3_MIC", 175.26, 224.15),
                                   ("+3V3", 175.26, 148.0)]):
        o.append(text(s, x, y, 1.5, f"rail{k}", color=red))
    o.append(text("Click a block to open it. Repeated parts are one sheet each: channel x64, adc x16, "
                  "tx_group x16, en_buf x4, clk_buf x10, mic x8, temp x4, iso8_tx x3, iso8_rx x3, i2c_iso x3.", 25.4, 266.7, 1.6, "h1"))
    o.append(text("Numbering: serial lines and mic data count from 0 (TX_SDI0-15 feed TX groups TXG01-16, MIC_DATA0-3 "
                  "carry mic pairs 1-2 ... 7-8); elements, channels, ADCs and groups count from 1.", 25.4, 270.5, 1.6, "h2"))
    gloss = ("Words used: AESA = active electronically steered array. T/R = transmit/receive. TDM = several channels "
             "on one data line in turn. PDM = 1-bit pulse-density audio stream. MEMS mic = silicon microphone. kSPS = "
             "thousand samples per second. SDI = serial data in. BCLK / FSYNC = bit clock / frame sync of the TDM "
             "lines. I2C = 2-wire control bus. eFuse = electronic fuse (current limit, over-voltage and reverse "
             "protection). Buck / boost = step-down / step-up switching converter. LDO = quiet linear regulator. "
             "DNP = not fitted. JP = solder jumper. TP = test point. F_ = FPGA side of a buffer. _N = active low.")
    for k, gl in enumerate(textwrap.wrap(gloss, 165)):
        o.append(text(gl, 25.4, 274.3 + 3.2 * k, 1.5, f"g{k}"))
    return "".join(o)


# ---- writing ----------------------------------------------------------------------------------
def write_all():
    groups = cells()
    top = top_blocks()
    page = 1
    order = ["headers.kicad_sch", "isolation_tx.kicad_sch", "isolation_rx.kicad_sch", "clocks.kicad_sch", "tx.kicad_sch", "array.kicad_sch", "adcs.kicad_sch",
             "mics.kicad_sch", "temps.kicad_sch", "power.kicad_sch", "power_analog.kicad_sch"]
    for f in order:
        page += 1
        top[f].page = page
        for c in groups.get(f, []):
            page += 1
            c.parent = top[f].path
            c.page = page
    # top sheet
    body = [top_drawing()]
    for f in order:
        a, b = top[f].text()
        body += [b, a]
    (KICAD / "aesa.kicad_sch").write_text(
        schematic(ROOT_UUID, "A3", "Hybrid 8x8 ultrasonic AESA: block diagram", "".join(body)), encoding="utf-8")
    # group sheets
    for f, cs in groups.items():
        name, paper, title, note = GROUP_INFO[f]
        body = [text(line, 38.1, 27.94 + 3.3 * k, 1.8, f"gn{k}" + f, bold=True)
                for k, line in enumerate(textwrap.wrap(note, 150))]
        for c in cs:
            a, b = c.text()
            body += [b, a]
        (KICAD / f).write_text(schematic(uid("file" + f), paper, title, "".join(body)), encoding="utf-8")
    # references in the cell sheets
    insts = {}
    for f, cs in groups.items():
        for c in cs:
            insts.setdefault(c.file, []).append(c)
    for f in ("power.kicad_sch", "power_analog.kicad_sch", "headers.kicad_sch"):
        insts[f] = [top[f]]
    write_instances(insts)
    print(f"top + {len(groups)} group sheets, {page} pages")


def renumber(ref, sid):
    m = re.match(r"^(#?[A-Za-z]+)(\d+)$", ref)
    if not m:
        raise ValueError(f"unexpected reference {ref}")
    return f"{m.group(1)}{sid}{int(m.group(2)):02d}"


def write_instances(by_file):
    for file, insts in by_file.items():
        path = KICAD / file
        lines = path.read_text(encoding="utf-8").split("\n")
        out, i, count = [], 0, 0
        while i < len(lines):
            line_ = lines[i]
            out.append(line_)
            if line_ == "\t(symbol":
                # Find this symbol's reference and unit, then replace its instances block.
                j = block_end(lines, i)
                blk = "\n".join(lines[i:j + 1])
                ref = re.search(r'\(property "Reference" "([^"]+)"', blk).group(1)
                # A KiCad re-save (kicad-cli sch upgrade) stores the first instance's reference
                # (e.g. U101 for CH01's U1) as the symbol's own: strip it back to the base (U1).
                m0 = re.match(r"^(#?[A-Za-z]+)(\d+)$", ref)
                s0 = str(insts[0].sid)
                if m0 and m0.group(2).startswith(s0) and len(m0.group(2)) == len(s0) + 2:
                    ref = f"{m0.group(1)}{int(m0.group(2)[len(s0):])}"
                unit = re.search(r"\n\t\t\(unit (\d+)\)", blk).group(1)
                # Remove every (instances ...) block: the MCP server can add a second one
                # with its own numbering, and KiCad then uses the stray references.
                at = None  # where the (first) instances block was
                while "(instances" in blk:
                    start = blk.index("(instances")
                    k = start  # strip only whitespace before it: the MCP writes ")(instances"
                    while k > 0 and blk[k - 1] in " \t\n":
                        k -= 1
                    depth, e = 0, start
                    while True:
                        ch = blk[e]
                        depth += (ch == "(") - (ch == ")")
                        e += 1
                        if depth == 0:
                            break
                    blk = blk[:k] + blk[e:]
                    at = k if at is None else min(at, k)
                if at is None:  # no instances block yet: add one before the symbol's closing ")"
                    at = blk.rindex("\n\t)")
                paths = "".join(
                    f'\n\t\t\t\t(path "{s.path}"\n\t\t\t\t\t(reference "{renumber(ref, s.sid)}")'
                    f'\n\t\t\t\t\t(unit {unit})\n\t\t\t\t)' for s in insts)
                new_inst = f'\n\t\t(instances\n\t\t\t(project "{PROJECT}"{paths}\n\t\t\t)\n\t\t)'
                blk = blk[:at] + new_inst + blk[at:]
                out[-1:] = blk.split("\n")
                count += 1
                i = j + 1
                continue
            i += 1
        path.write_text("\n".join(out), encoding="utf-8")
        print(f"{file}: {count} symbols x {len(insts)} instances")


if __name__ == "__main__":
    write_all()
    if "--no-pdf" not in sys.argv:  # keep docs/schematics/aesa_schematic.pdf in step with every change
        import export_pdf
        export_pdf.main()
