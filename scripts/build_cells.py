"""Build the reusable cell sheets and the ADC / header sheets from script.

Every block that repeats on the board is one sheet, instantiated N times from the top
sheet by scripts/gen_top.py, so there is exactly one sheet to change per block:

  channel.kicad_sch   x64  (drawn with the MCP server, not rebuilt here)
  adc.kicad_sch       x16  TLV320ADC5140, 4 channels, TDM slave, I2C, 33 R on SDOUT
  tx_group.kicad_sch  x16  one 74HCT595 + two UCC27524: drives 4 elements
  en_buf.kicad_sch    x4   one 74AHCT1G125: TX_EN_FPGA -> TX_ENn (one per 8 drivers)
  clk_buf.kicad_sch   x10  one 74LVC2G17 (Schmitt), 100 k pull-down on IN, 47 R per output (<= 4 loads)
  mic.kicad_sch       x8   one SPH0641LU4H-1 + bypass cap + 33 R on DATA
  temp.kicad_sch      x4   one TMP1075 temperature sensor (I2C, open-drain ALERT) + bypass cap
  iso8_tx.kicad_sch   x3   one SN74LVC8T245, FPGA to panel, 47 R series outputs, high-Z when either board is off
  iso8_rx.kicad_sch   x3   one SN74LVC8T245, panel to FPGA, 100 R series outputs, high-Z when either board is off
  i2c_iso.kicad_sch   x3   one TCA9517A: 2 I2C lines between the boards, high-Z when either board is off
  headers.kicad_sch   x1   AXU3EGB J46/J45 headers, idle pulls, FPGA_3V3 (one-off)

Parts are placed with the KiCad MCP server's handlers in-process (no 30 s timeout). Each
pin then gets a 2.54 mm wire stub ending in a power symbol, a label (local, global or
hierarchical) or a no-connect; `tie` joins a run of pins on one side with a short bus.

  %LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe scripts\\build_cells.py [sheet ...]

Afterwards run scripts/gen_top.py, scripts/sch_lcsc.py kicad/*.kicad_sch and kicad-cli ERC.
"""

import logging
import os
import re
import shutil
from collections import Counter
import subprocess
import sys
import textwrap
import time
import uuid
from pathlib import Path

from common import DATE, KICAD_CLI, REV, TOOLS, block_end
from power_sections import BOXES, CIRCUIT_SHIFT, origin

REPO = Path(__file__).resolve().parent.parent
KDIR = REPO / "kicad"
MCP_PY = str(TOOLS / "KiCAD-MCP-Server" / "python")

sys.path.insert(0, MCP_PY)
_cwd = os.getcwd()
os.chdir(MCP_PY)
logging.disable(logging.WARNING)
from kicad_interface import KiCADInterface  # noqa: E402
from commands.pin_locator import PinLocator  # noqa: E402
os.chdir(_cwd)

K = KiCADInterface()
NS = uuid.UUID("6f1e3a52-0000-4000-8000-0000000000c3")

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"

POWER_SYM = {"GND": "power:GND", "+3V3": "power:+3V3", "+5V": "power:+5V", "+5VA": "power:+5VA",
             "-5VA": "power:-5VA", "+6V5": "power:+6V", "-6V5": "power:-6V", "VIN": "power:+12V",
             "VDRV": "power:+15V", "3V3_MIC": "power:+3V3", "+3V3A": "power:+3.3VA"}
# Rotation that points a power symbol away from the pin, by outward pin angle.
GND_ROT = {270: 0, 90: 180, 0: 90, 180: 270}
RAIL_ROT = {90: 0, 270: 180, 180: 90, 0: 270}
STEP = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}


def mcp(cmd, **params):
    r = K.handle_command(cmd, params)
    if isinstance(r, dict) and r.get("success") is False:
        raise RuntimeError(f"{cmd}: {r}")
    return r


def add_components(path, comps, auto):
    """batch_add_components, retrying parts whose write failed: the MCP server rewrites the whole sheet per
    part, and on Windows a file watcher or virus scan sometimes holds the file for a moment (Errno 22)."""
    todo = list(comps)
    for attempt in range(4):
        r = K.handle_command("batch_add_components", {"schematicPath": str(path), "components": todo,
                                                      "auto_position_fields": auto})
        failed = {e["reference"] for e in r.get("errors", [])}
        if not failed:
            return
        todo = [c for c in todo if c["reference"] in failed]
        time.sleep(1 + attempt)
    raise RuntimeError(f"batch_add_components failed for {sorted(failed)}: {r.get('errors')}")


def title_block(paper, title):
    """(paper ...) line followed by a filled title block."""
    lines = [f'(paper "{paper}")', "\t(title_block", f'\t\t(title "{title}")', f'\t\t(date "{DATE}")',
             f'\t\t(rev "{REV}")', '\t\t(company "Hybrid 8x8 ultrasonic AESA")', "\t)"]
    return "\n".join(lines)


def upgrade(path):
    subprocess.run([KICAD_CLI, "sch", "upgrade", "--force", str(path)], check=True, capture_output=True)


def f(v):
    return f"{round(v, 2):g}"


class Sheet:
    def __init__(self, name, paper="A3", title=""):
        self.name, self.paper, self.title = name, paper, title
        self.path = KDIR / f"{name}.kicad_sch"
        self.parts, self.conns, self.ties, self.wires, self.notes = [], [], [], [], []
        self.dnp = []  # references marked Do Not Populate
        self.routes = []  # three-segment wires
        self.polys = []  # wired polylines through pins and points
        self.at_syms = []  # power symbols placed exactly on a pin or point
        self.at_labels = []  # net-name labels placed on a wire point or pin
        self.at_ports = []  # hierarchical or global labels placed on a wire point or pin
        self._segs, self._conn_pts = [], []
        self.field_ov = []  # sch_fields overrides "REF=dx,dy,dx2,dy2"
        self.props = {}  # {ref: {field: text}}: fields that differ from the library symbol's
        self.frames = []  # dashed section frames (x, y, w, h)
        self.pwr_base = 0  # first number of the #PWR references (sheets that share a sheet id need different ones)
        self.hide_gnd_text = False  # dense sheets: GND symbols without the "GND" text
        self._u = 0

    # ---- description ----------------------------------------------------------------
    def part(self, sym, ref, x, y, value, fp="", rot=0, unit=1):
        self.parts.append({"symbol": sym, "reference": ref, "value": value, "footprint": fp,
                           "position": {"x": x, "y": y}, "rotation": rot, "unit": unit})

    def pwr(self, net, *pins, sym_dir=None, hide=False):
        """Power symbol on each pin; sym_dir points it another way than along the stub."""
        for p in pins:
            self.conns.append(("pwr", net, p, (sym_dir, hide)))

    def lbl(self, net, *pins):
        for p in pins:
            self.conns.append(("label", net, p, None))

    def glb(self, net, *pins, shape="passive"):
        for p in pins:
            self.conns.append(("global_label", net, p, shape))

    def hier(self, net, *pins, shape="input"):
        for p in pins:
            self.conns.append(("hierarchical_label", net, p, shape))

    def nc(self, *pins):
        for p in pins:
            self.conns.append(("nc", None, p, None))

    def tie(self, net, *pins, end="first"):
        """Pins in one column (or row): stubs, a bus along their ends, one power symbol."""
        self.ties.append((net, pins, end))

    def wire(self, a, b):
        """Direct wire from pin a to pin b (straight, or horizontal then vertical)."""
        self.wires.append((a, b))

    def route(self, a, b, xmid):
        """Wire from pin a to pin b: horizontal to xmid, vertical, horizontal into b."""
        self.routes.append((a, b, xmid))

    def poly(self, *pts):
        """Wire through pins ("U1.3") and points ((x, y); None takes the previous point's value)."""
        self.polys.append(pts)

    def netname(self, net, pt, ang=0):
        """Name a wired net: a small local label on one of its wire points or pins."""
        self.at_labels.append((net, pt, ang))

    def port(self, kind, net, pt, ang=0, shape="passive"):
        """A hierarchical or global label on a wire point or pin (ang: the way its text runs, 0 = right)."""
        self.at_ports.append((kind, net, pt, ang, shape))

    def sym(self, net, *pts):
        """Power symbol right on a pin or point: GND pointing down, rails pointing up."""
        for p in pts:
            self.at_syms.append((net, p))

    def note(self, text, x, y, size=1.8):
        self.notes.append((text, x, y, size))

    def frame(self, x, y, w, h):
        """Dashed rectangle around a section."""
        self.frames.append((x, y, w, h))

    # ---- emission ---------------------------------------------------------------------
    def uid(self):
        self._u += 1
        return str(uuid.uuid5(NS, f"{self.name}/{self._u}"))

    def s_wire(self, a, b):
        self._segs.append((tuple(a), tuple(b)))
        return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {f(a[0])} {f(a[1])}) (xy {f(b[0])} {f(b[1])})\n\t\t)\n'
                f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{self.uid()}")\n\t)\n')

    def s_label(self, kind, net, p, ang, shape):
        if kind == "label":
            just = "right bottom" if ang in (180, 270) else "left bottom"
            head = f'\t(label "{net}"\n'
        else:
            just = "right" if ang in (180, 270) else "left"
            head = f'\t({kind} "{net}"\n\t\t(shape {shape})\n'
        return (f'{head}\t\t(at {f(p[0])} {f(p[1])} {ang})\n'
                f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n'
                f'\t\t(uuid "{self.uid()}")\n\t)\n')

    def junctions(self):
        """Junction dots where three or more connections meet (wire ends, wire interiors, pins)."""
        def on(p, a, b):
            if a[0] == b[0] == p[0]:
                return min(a[1], b[1]) < p[1] < max(a[1], b[1])
            if a[1] == b[1] == p[1]:
                return min(a[0], b[0]) < p[0] < max(a[0], b[0])
            return False
        ends = Counter(e for s in self._segs for e in s)
        pins = Counter(self._conn_pts)
        out = []
        for p in sorted(set(ends)):
            n = ends[p] + pins[p] + 2 * sum(on(p, a, b) for a, b in self._segs)
            if n >= 3:
                out.append(f'\t(junction\n\t\t(at {f(p[0])} {f(p[1])})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n'
                           f'\t\t(uuid "{self.uid()}")\n\t)\n')
        return out

    def s_nc(self, p):
        return f'\t(no_connect\n\t\t(at {f(p[0])} {f(p[1])})\n\t\t(uuid "{self.uid()}")\n\t)\n'

    def s_text(self, text, x, y, size):
        return (f'\t(text "{text}"\n\t\t(exclude_from_sim no)\n\t\t(at {f(x)} {f(y)} 0)\n'
                f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size})\n\t\t\t\t(bold yes)\n\t\t\t)\n'
                f'\t\t\t(justify left bottom)\n\t\t)\n\t\t(uuid "{self.uid()}")\n\t)\n')

    def build(self):
        if self.path.exists():
            shutil.copy(self.path, self.path.with_suffix(".kicad_sch.bak"))
            self.path.unlink()
        mcp("create_schematic", name=self.name, path=str(KDIR))
        tb = title_block(self.paper, self.title or self.name)
        t = self.path.read_text(encoding="utf-8").replace('(paper "A4")', tb)
        self.path.write_text(t, encoding="utf-8")
        add_components(self.path, self.parts, True)

        loc = PinLocator()

        def pin(p):
            ref, num = p.split(".")
            xy = loc.get_pin_location(self.path, ref, num)
            ang = loc.get_pin_angle(self.path, ref, num)
            if xy is None or ang is None:
                raise RuntimeError(f"{self.name}: pin {p} not found")
            return (round(xy[0], 2), round(xy[1], 2)), int(round(ang / 90.0) * 90) % 360

        out, syms, seen = [], [], {}
        npwr = [0]

        hidden = set()

        def power(net, at, ang, hide=False):
            # A rail symbol only reads well pointing up: elsewhere use a labelled flag with the
            # rail name (a global label joins the power net). A sideways or upturned GND keeps its
            # shape and its "GND" text, written past its tip (fix_power_fields); the dense power
            # sheets hide every GND text (their reading guide says so).
            if net != "GND" and ang != 90:
                out.append(self.s_label("global_label", net, at, ang, "passive"))
                return
            if net == "GND" and self.hide_gnd_text:
                hide = True
            npwr[0] += 1
            rot = (GND_ROT if net == "GND" else RAIL_ROT)[ang]
            if hide:  # by position: the MCP renumbers power symbols too
                hidden.add((round(at[0], 2), round(at[1], 2)))
            syms.append({"symbol": POWER_SYM[net], "reference": f"#PWR{self.pwr_base + npwr[0]:03d}", "value": net,
                         "position": {"x": at[0], "y": at[1]}, "rotation": rot})

        for kind, net, p, shape in self.conns:
            xy, ang = pin(p)
            if xy in seen:  # stacked pins (e.g. the TPS26600's two IN pins): one connection is enough
                if seen[xy] != (kind, net):
                    raise RuntimeError(f"{self.name}: {p} stacked with a different net")
                continue
            seen[xy] = (kind, net)
            if kind == "nc":
                out.append(self.s_nc(xy))
                continue
            d = STEP[ang]
            end = (round(xy[0] + 2.54 * d[0], 2), round(xy[1] + 2.54 * d[1], 2))
            out.append(self.s_wire(xy, end))
            if kind == "pwr":
                sym_dir, hide = shape
                power(net, end, ang if sym_dir is None else sym_dir, hide)
            else:
                out.append(self.s_label(kind, net, end, ang, shape))

        for net, pins, end in self.ties:
            ends, angs = [], set()
            for p in pins:
                xy, ang = pin(p)
                if xy in seen:
                    continue
                seen[xy] = ("pwr", net)
                d = STEP[ang]
                e = (round(xy[0] + 2.54 * d[0], 2), round(xy[1] + 2.54 * d[1], 2))
                out.append(self.s_wire(xy, e))
                ends.append(e)
                angs.add(ang)
            assert len(angs) == 1, f"{self.name}: tie {net} spans several sides"
            ang = angs.pop()
            ends.sort(key=lambda e: (e[1], e[0]))
            for a, b in zip(ends, ends[1:]):
                out.append(self.s_wire(a, b))
            # One power symbol at the bus end (top/left end for a rail, bottom/right for GND).
            power(net, ends[0] if net != "GND" else ends[-1], ang)

        for a, b in self.wires:
            pa, _ = pin(a)
            pb, _ = pin(b)
            if pa[0] == pb[0] or pa[1] == pb[1]:
                out.append(self.s_wire(pa, pb))
            else:
                mid = (pb[0], pa[1])
                out.append(self.s_wire(pa, mid))
                out.append(self.s_wire(mid, pb))

        for a, b, xm in self.routes:
            pa, _ = pin(a)
            pb, _ = pin(b)
            pts = [pa, (xm, pa[1]), (xm, pb[1]), pb]
            for u, v in zip(pts, pts[1:]):
                if u != v:
                    out.append(self.s_wire(u, v))

        def resolve(p, prev):
            if isinstance(p, str):
                xy = pin(p)[0]
                self._conn_pts.append(xy)
                return xy
            x, y = p
            return (round(prev[0] if x is None else x, 2), round(prev[1] if y is None else y, 2))

        for pts in self.polys:
            prev = None
            for p in pts:
                q = resolve(p, prev)
                if prev is not None and q != prev:
                    out.append(self.s_wire(prev, q))
                prev = q

        for net, p, ang in self.at_labels:
            out.append(self.s_label("label", net, resolve(p, None), ang, None))

        for kind, net, p, ang, shape in self.at_ports:
            out.append(self.s_label(kind, net, resolve(p, None), ang, shape))

        for net, p in self.at_syms:
            q = resolve(p, None)
            self._conn_pts.append(q)
            power(net, q, 270 if net == "GND" else 90)

        out.extend(self.junctions())

        for text, x, y, size in self.notes:
            out.append(self.s_text(text, x, y, size))
        for x, y, w, h in self.frames:
            out.append(f'\t(rectangle\n\t\t(start {f(x)} {f(y)})\n\t\t(end {f(x + w)} {f(y + h)})\n'
                       f'\t\t(stroke (width 0.254) (type dash))\n\t\t(fill (type none))\n'
                       f'\t\t(uuid "{self.uid()}")\n\t)\n')

        if syms:
            add_components(self.path, syms, False)
        upgrade(self.path)  # KiCad re-save: tab indentation, which the other scripts expect
        t = self.path.read_text(encoding="utf-8")
        k = t.rindex("\t(sheet_instances")
        t = t[:k] + "".join(out) + t[k:]
        self.path.write_text(t, encoding="utf-8")
        fix_refs(self.path, self.parts, self.dnp)
        set_props(self.path, self.props)
        upgrade(self.path)
        fix_power_fields(self.path, hidden)
        hide_unit_values(self.path)
        copper_only(self.path)
        subprocess.run([sys.executable, str(REPO / "scripts" / "sch_fields.py"), str(self.path), *self.field_ov],
                       check=True, capture_output=True)
        upgrade(self.path)
        print(f"{self.name}: {len(self.parts)} parts, {len(self.conns)} pin connections, "
              f"{len(syms)} power symbols, {self.path.stat().st_size} bytes")
        if self.notes:  # warn about a note that overlaps the drawing or leaves its box
            subprocess.run([sys.executable, str(REPO / "scripts" / "sch_note_check.py"), str(self.path)])


def fix_refs(path, parts, dnp=()):
    """Restore the intended references (the MCP renumbers parts of sheets in the hierarchy)
    and set the DNP attribute on the parts listed in dnp."""
    want = {(p["symbol"], round(p["position"]["x"], 2), round(p["position"]["y"], 2)): p["reference"]
            for p in parts}
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, l in enumerate(lines):
        if l == "\t(symbol" and lines[i + 1].startswith("\t\t(lib_id "):
            lib = lines[i + 1].split('"')[1]
            x, y = (round(float(v), 2) for v in lines[i + 2].strip()[4:-1].split()[:2])
            ref = want.get((lib, x, y))
            if ref:
                j = i
                while not lines[j].startswith('\t\t(property "Reference"'):
                    j += 1
                lines[j] = f'\t\t(property "Reference" "{ref}"'
                if ref in dnp:
                    for n in range(i, j):
                        if lines[n] == "\t\t(dnp no)":
                            lines[n] = "\t\t(dnp yes)"
                k = j
                while lines[k] != "\t)":
                    if "(reference " in lines[k]:
                        lines[k] = lines[k][:lines[k].index("(")] + f'(reference "{ref}")'
                    k += 1
    path.write_text("\n".join(lines), encoding="utf-8")


def set_props(path, props):
    """Overwrite existing fields of placed symbols, by reference: {ref: {field: text}}."""
    if not props:
        return
    lines = path.read_text(encoding="utf-8").split("\n")
    done = set()
    for i, l in enumerate(lines):
        if l == "\t(symbol" and lines[i + 1].startswith("\t\t(lib_id "):
            j = block_end(lines, i)
            ref = next((ln.split('"')[3] for ln in lines[i:j] if ln.startswith('\t\t(property "Reference"')), None)
            for name, text in props.get(ref, {}).items():
                k = next(n for n in range(i, j) if lines[n].startswith(f'\t\t(property "{name}"'))
                lines[k] = f'\t\t(property "{name}" "{text}"'
                done.add((ref, name))
    missing = {(r, n) for r, d in props.items() for n in d} - done
    assert not missing, f"set_props: no such field {sorted(missing)}"
    path.write_text("\n".join(lines), encoding="utf-8")


def copper_only(path):
    """Test pads and solder jumpers are copper on the board: out of the BOM, like their footprints."""
    lines = path.read_text(encoding="utf-8").split("\n")
    i = 0
    while i < len(lines):
        if lines[i] == "\t(symbol" and re.match(r'\t\t\(lib_id "(Connector:TestPoint|Jumper:SolderJumper)', lines[i + 1]):
            j = block_end(lines, i)
            lines[i:j + 1] = [ln.replace("(in_bom yes)", "(in_bom no)") for ln in lines[i:j + 1]]
            i = j
        i += 1
    path.write_text("\n".join(lines), encoding="utf-8")


def hide_unit_values(path):
    """Print a multi-unit part's value once, on unit 1: the other units' copies only repeat it."""
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, l in enumerate(lines):
        if l == "\t(symbol" and lines[i + 1].startswith("\t\t(lib_id ") and "power:" not in lines[i + 1]:
            j = i + 1
            while not lines[j].startswith("\t\t(unit "):
                j += 1
            if int(lines[j].strip()[6:-1]) < 2:
                continue
            while not lines[j].startswith('\t\t(property "Value"'):
                j += 1
            if lines[j + 2].strip() != "(hide yes)":
                lines.insert(j + 2, "\t\t\t(hide yes)")
    path.write_text("\n".join(lines), encoding="utf-8")


def fix_power_fields(path, hidden=()):
    """Put each power symbol's net name just past its tip (the MCP leaves it on the body)."""
    lines = path.read_text(encoding="utf-8").split("\n")
    i = 0
    while i < len(lines):
        if lines[i] == "\t(symbol" and lines[i + 1] == '\t\t(lib_id "power:PWR_FLAG")':
            j = i + 1  # flags: hide the #FLG reference, as KiCad does
            while not lines[j].startswith('\t\t(property "Reference"'):
                j += 1
            if lines[j + 2].strip() != "(hide yes)":
                lines.insert(j + 2, "\t\t\t(hide yes)")
            i = j
        elif lines[i] == "\t(symbol" and lines[i + 1].startswith('\t\t(lib_id "power:') and "PWR_FLAG" not in lines[i + 1]:
            x, y, rot = (float(v) for v in lines[i + 2].strip()[4:-1].split())
            gnd = "power:GND" in lines[i + 1]
            # outward direction of the symbol body
            d = {0: (0, 1), 180: (0, -1), 90: (1, 0), 270: (-1, 0)}[int(rot)] if gnd else \
                {0: (0, -1), 180: (0, 1), 90: (-1, 0), 270: (1, 0)}[int(rot)]
            fx, fy = x + 4.5 * d[0], y + 4.5 * d[1] + (0.5 if d[1] > 0 else 0)
            just = "left" if d[0] > 0 else "right" if d[0] < 0 else None
            j = i + 1
            while not lines[j].startswith('\t\t(property "Value"'):
                j += 1
            lines[j + 1] = f"\t\t\t(at {f(fx)} {f(fy)} 0)"
            if (round(x, 2), round(y, 2)) in hidden and lines[j + 2].strip() != "(hide yes)":
                lines.insert(j + 2, "\t\t\t(hide yes)")
            k = j + 1
            while lines[k] != "\t\t)":
                if lines[k].strip().startswith("(justify"):
                    lines[k] = lines[k][:lines[k].index("(")] + f"(justify {just})" if just else ""
                k += 1
            if just and not any(l.strip().startswith("(justify") for l in lines[j:k]):
                e = next(n for n in range(j, k) if lines[n].strip() == "(effects")
                lines.insert(e + 1, f"\t\t\t\t(justify {just})")
            i = j
        i += 1
    path.write_text("\n".join(l for l in lines if l != ""), encoding="utf-8")


def set_pin_types(path, lib_id, types):
    """Change pin electrical types in a sheet's embedded symbol (local deviation, see brief)."""
    lines = path.read_text(encoding="utf-8").split("\n")
    start = next(i for i, l in enumerate(lines) if l.strip() == f'(symbol "{lib_id}"')
    j = block_end(lines, start)
    n = 0
    for i in range(start, j):
        s = lines[i].strip()
        if s.startswith("(pin "):
            k = i
            while '(number "' not in lines[k]:
                k += 1
            num = lines[k].split('(number "')[1].split('"')[0]
            if num in types:
                lead = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
                tok = lines[i].strip().split(" ")
                tok[1] = types[num]
                lines[i] = lead + " ".join(tok)
                n += 1
    path.write_text("\n".join(lines), encoding="utf-8")
    return n


# =====================================================================================
# ADC: TLV320ADC5140, 4 channels, TDM slave on BCLK/FSYNC, I2C control, AC-coupled single-ended
# =====================================================================================
def adc():
    s = Sheet("adc", "A3", "ADC (x16): TLV320ADC5140, 4 channels, 192 kSPS TDM")
    s.note("ADC: TLV320ADC5140 (TI, 4 channels, up to 768 kSPS). Run at 192 kSPS: flat to about 86 kHz.",
           30.48, 25.4, 2.5)
    s.note("TDM slave: BCLK 18.432 MHz, FSYNC 192 kHz from the FPGA (shared by all 16 ADCs, so all 64 channels "
           "sample at the same instant). 4 slots x 24 bits on SDOUT.", 30.48, 33.02)
    s.note("I2C: SCL shared, SDA per group of 4 ADCs; A1/A0 set the address 0x4C-0x4F inside the group. "
           "Config writes can use I2C broadcast (P0_R2 I2C_BRDCAST_EN).", 30.48, 38.1)
    s.note("Per channel, set at boot: CHx_INSRC = single-ended (01), CHx_IMP = 10 k (01), AC-coupled, fixed 0 dB "
           "gain, DRE and AGC OFF (they change gain on the fly and break channel matching).", 30.48, 43.18)
    s.note("Also: ADC_FSCALE 2.75 V (1 Vrms single-ended full scale), AREG_SELECT = 1, TX_EDGE = 1 (the FPGA "
           "latches SDOUT one BCLK after launch).", 30.48, 48.26)
    s.note("Input: 2k/1k divider (x0.31 with the 10 k input) keeps the receiver's +-4.2 V worst case inside the "
           "1.41 V peak full scale; 100 nF couples to the ADC's own bias (150 Hz high-pass).", 30.48, 53.34)
    s.note("Power-up: SHDNZ (ADC_SHDNZ, pulled low on the header sheet) stays low until the rails settle, "
           "then wait 2 ms before I2C.", 30.48, 58.42)
    # Drawn with wires (schematic review 2026-12-24): every input network and every decoupling capacitor is wired to
    # its pin. The nets keep their names (INP1, AREG, ...) through a small label on the wire, so the netlist and the
    # board's net names stay as they were.
    ux, uy = 215.9, 196.85                        # U1; its pins: AVDD/IOVDD on top, inputs left, reference right
    s.part("aesa:TLV320ADC5140", "U1", ux, uy, "TLV320ADC5140",
           "Package_DFN_QFN:Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm_ThermalVias")
    # Input network per channel: IN -> 2k -> (1k to GND) -> 100 nF -> INxP; INxM -> 100 nF -> GND. The four channel
    # rows sit above the input pins and step down to them; the upper the row, the nearer the chip its wire turns,
    # so no two wires cross.
    for i in range(4):
        y = 101.6 + 20.32 * i                     # the INP line; the INM line 5.08 below it
        ym = y + 5.08
        rt, rb, cc, cm = f"R{i + 1}", f"R{i + 5}", f"C{i + 1}", f"C{i + 5}"
        s.part("Device:R", rt, 71.12, y, "2k 1%", R0603, rot=90)
        s.part("Device:R", rb, 86.36, y + 3.81, "1k 1%", R0603)
        s.part("Device:C", cc, 104.14, y, "100n 50V X7R", C0603, rot=90)
        s.field_ov.append(f"{cc}=2.79,-3.3,6.6,3.3")  # clear of the plates (right-anchored: part turned 90)
        s.part("Device:C", cm, 152.4, ym + 3.81, "100n 50V X7R", C0603)
        s.hier(f"IN{4 - i}", f"{rt}.1", shape="input")      # ports in element order: IN1 -> channel 4 (below)
        s.poly(f"{rt}.2", f"{rb}.1", f"{cc}.1")
        s.pwr("GND", f"{rb}.2")
        s.sym("GND", f"{cm}.2")
        yp, yn = uy - 16.51 + 5.08 * i, uy - 13.97 + 5.08 * i      # INxP / INxM pins
        xp, xn = ux - 25.4 - 5.08 * i, ux - 27.94 - 5.08 * i       # where each wire turns down
        s.poly(f"{cc}.2", (xp, None), (None, yp), f"U1.{6 + 2 * i}")
        s.poly(f"{cm}.1", (xn, None), (None, yn), f"U1.{7 + 2 * i}")
        s.netname(f"INP{i + 1}", (111.76, y))
        s.netname(f"INM{i + 1}", (154.94, ym))
    s.note("Channel inputs: 2k + 1k divider, 100 nF AC coupling (single-ended, INxM AC-grounded)", 50.8, 68.58)
    s.note("Ports IN1-IN4 are the block's four elements in order; IN1 feeds ADC channel 4 ... IN4 channel 1 (the "
           "order the receive lanes reach the inputs on the board). TDM: channel c carries element 4k-4 + (5 - c).",
           50.8, 73.66)
    # Control and audio interface
    s.glb("ADC_SHDNZ", "U1.14", shape="input")
    s.hier("A0", "U1.16", shape="input")
    s.hier("A1", "U1.15", shape="input")
    s.glb("ADC_SCL", "U1.17", shape="input")
    s.hier("SDA", "U1.18", shape="bidirectional")
    s.hier("FSYNC", "U1.23", shape="input")
    s.hier("BCLK", "U1.22", shape="input")
    s.part("Device:R", "R9", ux + 43.18, uy - 11.43, "33 1%", R0603, rot=90)   # clear of the BCLK label
    s.wire("U1.21", "R9.1")
    s.hier("SDOUT", "R9.2", shape="output")
    s.nc("U1.20", "U1.5")  # GPIO1 and MICBIAS unused
    # Supplies: each decoupling capacitor hangs from the wire of the pin it serves (datasheet Figure 172)
    s.pwr("GND", "U1.4", "U1.25")
    ax, ix, ty = ux - 5.08, ux + 5.08, uy - 30.48          # AVDD, IOVDD pins (top)
    s.poly("U1.1", (None, 138.43))
    s.sym("+3V3A", (ax, 138.43))
    s.part("Device:C", "C9", 236.22, 147.32, "1u 50V X7R", C0805)      # AVDD
    s.part("Device:C", "C10", 256.54, 147.32, "100n 50V X7R", C0603)
    s.poly((ax, 143.51), "C9.1", "C10.1")
    s.poly("U1.19", (None, 156.21))
    s.sym("+3V3", (ix, 156.21))
    s.part("Device:C", "C15", 246.38, 165.1, "10u 16V X5R", C0805)     # IOVDD
    s.part("Device:C", "C16", 266.7, 165.1, "100n 50V X7R", C0603)
    s.poly((ix, 161.29), "C15.1", "C16.1")
    # VREF, AREG and DREG leave the right side 2.54 mm apart: the lowest (DREG) has the nearest capacitors and the
    # highest (VREF) the farthest, so each line passes above the others' capacitors
    s.part("Device:C", "C13", 246.38, uy + 7.62, "10u 16V X5R", C0805)     # DREG (pin 24)
    s.part("Device:C", "C14", 266.7, uy + 7.62, "100n 50V X7R", C0603)
    s.part("Device:C", "C11", 287.02, uy + 5.08, "10u 16V X5R", C0805)     # AREG (pin 2)
    s.part("Device:C", "C12", 307.34, uy + 5.08, "100n 50V X7R", C0603)
    s.part("Device:C", "C17", 327.66, uy + 2.54, "1u 50V X7R", C0805)      # VREF (pin 3)
    s.poly("U1.24", "C13.1", "C14.1")
    s.poly("U1.2", "C11.1", "C12.1")
    s.poly("U1.3", "C17.1")
    s.netname("DREG", (238.76, uy + 3.81))
    s.netname("AREG", (274.32, uy + 1.27))
    s.netname("VREF", (238.76, uy - 1.27))
    for ref in ("C9", "C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17"):
        s.sym("GND", f"{ref}.2")
    for k, line in enumerate(("Decoupling at the pins (datasheet Figure 172):",
                              "AVDD 1 uF + 100 nF, IOVDD 10 uF + 100 nF,",
                              "AREG and DREG 10 uF + 100 nF, VREF 1 uF")):
        s.note(line, 236.22, 121.92 + 3.81 * k)
    s.field_ov.append("U1=10.16,34.29,10.16,36.83")              # name and value below the chip, clear of C15
    s.build()

# =====================================================================================
# TX group: one 74HCT595 (4 of its 8 bits) feeding two UCC27524 -> 4 elements
# =====================================================================================
def tx_group():
    s = Sheet("tx_group", "A3", "TX group (x16): 74HCT595 + 2 x UCC27524, 4 elements")
    s.note("TX group: 4 elements. 74HCT595 QA-QD -> UCC27524 inputs; QE-QH unused (16 data lines, 10 MHz SRCLK)",
           25.4, 25.4)
    s.note("EN from one 74AHCT1G125 per 8 drivers (en_buf). SCK/LATCH from a clk_buf output (<= 4 loads).",
           25.4, 30.48)
    s.part("74xx:74HC595", "U1", 88.9, 101.6, "74HCT595D", "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm")
    s.hier("SDI", "U1.14", shape="input")
    s.hier("SCK", "U1.11", shape="input")
    s.hier("LATCH", "U1.12", shape="input")
    s.glb("TX_CLR_N", "U1.10", shape="input")
    s.glb("TX_OE_N", "U1.13", shape="input")
    s.pwr("+5V", "U1.16")
    s.pwr("GND", "U1.8")
    # QA..QD to the driver inputs in board order: on the board the 595's QB-QD face the drivers left to right and
    # QA comes round the left end, so QA->U2 INB, QB->U2 INA, QC->U3 INB, QD->U3 INA run side by side without
    # crossing. The outputs are labelled in element order, so DRV1..DRV4 = QA..QD = the group's elements 1..4
    # (common.TXG_Q_FOR_PORT)
    for q, dst, xm in (("15", "U2.4", 142.24), ("1", "U2.2", 139.7), ("2", "U3.4", 142.24), ("3", "U3.2", 139.7)):
        s.route(f"U1.{q}", dst, xm)
    s.nc("U1.4", "U1.5", "U1.6", "U1.7", "U1.9")
    for ref, y, a, b in (("U2", 76.2, 1, 2), ("U3", 129.54, 3, 4)):
        s.part("Driver_FET:UCC27524D", ref, 172.72, y, "UCC27524DR", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
        s.hier("EN", f"{ref}.1", f"{ref}.8", shape="input")
        s.hier(f"DRV{a}", f"{ref}.5", shape="output")      # OUTB: QA (U2) / QC (U3)
        s.hier(f"DRV{b}", f"{ref}.7", shape="output")      # OUTA: QB (U2) / QD (U3)
        s.pwr("VDRV", f"{ref}.6")
        s.pwr("GND", f"{ref}.3")
    caps = [("C1", "100n 50V X7R", C0603, "+5V", 55.88, 101.6),
            ("C2", "1u 50V X7R", C0805, "VDRV", 210.82, 76.2), ("C3", "100n 50V X7R", C0603, "VDRV", 231.14, 76.2),
            ("C4", "1u 50V X7R", C0805, "VDRV", 210.82, 129.54), ("C5", "100n 50V X7R", C0603, "VDRV", 231.14, 129.54)]  # apart: C2/C4 values
    s.field_ov.append("C1=-17.78,-1.27,-17.78,1.27")              # C1's text left of it, clear of LATCH
    for ref, val, fp, net, x, y in caps:
        s.part("Device:C", ref, x, y, val, fp)
        s.pwr(net, f"{ref}.1")
        s.pwr("GND", f"{ref}.2")
    s.build()


# =====================================================================================
# Enable buffer: TX_EN_FPGA (3.3 V) -> TX_ENn (5 V) for 8 drivers (16 EN pins)
# =====================================================================================
def en_buf():
    s = Sheet("en_buf", "A3", "TX enable buffer (x4): 74AHCT1G125")
    s.field_ov.append("U1=13.97,-6.35,13.97,-3.81")   # right of the output pin, above the OUT wire: clear of every pin
    s.note("TX enable buffer: 74AHCT1G125, 3.3 V in (TTL threshold), 5 V out to 8 UCC27524 (16 EN pins)",
           25.4, 25.4)
    s.note("/OE (pin 1) on GND: always driving. TX_EN_FPGA's 10 k pull-down (header sheet) holds the drivers off "
           "until the FPGA drives it.", 25.4, 30.48)
    s.part("74xGxx:74LVC1G125", "U1", 127.0, 101.6, "74AHCT1G125", "Package_TO_SOT_SMD:SOT-23-5")
    s.hier("IN", "U1.2", shape="input")
    s.hier("OUT", "U1.4", shape="output")
    s.pwr("GND", "U1.1", "U1.3")
    s.pwr("+5V", "U1.5")
    s.part("Device:C", "C1", 157.48, 101.6, "100n 50V X7R", C0603)
    s.pwr("+5V", "C1.1")
    s.pwr("GND", "C1.2")
    s.build()


# =====================================================================================
# Clock buffer: one input -> two 47 R series-terminated outputs, <= 4 loads each, clustered at the far end
# =====================================================================================
def clk_buf():
    s = Sheet("clk_buf", "A3", "Clock buffer (x10): 74LVC2G17, 47 R outputs")
    s.note("Clock fan-out: 74LVC2G17 (Schmitt-trigger inputs: the clocks arrive over 15 cm of ribbon), both gates on IN, 47 R series termination per output (with the ~20 R driver: matches the 61 ohm 0.25 mm clock traces)",
           25.4, 25.4)
    s.note("Each output drives at most 4 loads, clustered at the far end of its trace (series termination needs that: sim/reports/mic_clock_si.md).",
           25.4, 30.48)
    s.note("100 k pull-down keeps the clock low while the FPGA is unconfigured.", 25.4, 35.56)
    fp = "Package_TO_SOT_SMD:SOT-363_SC-70-6"
    s.part("74xGxx:74LVC2G17", "U1", 127.0, 76.2, "74LVC2G17", fp, unit=1)
    s.part("74xGxx:74LVC2G17", "U1", 127.0, 101.6, "74LVC2G17", fp, unit=2)
    s.part("74xGxx:74LVC2G17", "U1", 127.0, 139.7, "74LVC2G17", fp, unit=3)
    s.field_ov += ["U1#1=13.97,-6.35,13.97,-3.81", "U1#2=13.97,-6.35,13.97,-3.81"]  # gates: right of the output
    # pin, above its wire; the supply unit keeps the usual place, right of its body above the VCC pin
    s.hier("IN", "U1.1", "U1.3", shape="input")
    s.pwr("+3V3", "U1.5")
    s.pwr("GND", "U1.2")
    for ref, y, upin, port in (("R1", 76.2, "6", "OUT1"), ("R2", 101.6, "4", "OUT2")):
        s.part("Device:R", ref, 157.48, y, "47 1%", R0603, rot=90)
        s.wire(f"U1.{upin}", f"{ref}.1")
        s.hier(port, f"{ref}.2", shape="output")
    s.part("Device:R", "R3", 96.52, 116.84, "100k 1%", R0603)
    s.hier("IN", "R3.1", shape="input")
    s.pwr("GND", "R3.2")
    s.part("Device:C", "C1", 152.4, 139.7, "100n 50V X7R", C0603)
    s.pwr("+3V3", "C1.1")
    s.pwr("GND", "C1.2")
    s.build()


# =====================================================================================
# MEMS mic: SPH0641LU4H-1, PDM. SEL from the parent (3V3_MIC or GND) picks the clock edge.
# =====================================================================================
def mic():
    s = Sheet("mic", "A3", "MEMS mic (x8): SPH0641LU4H-1")
    s.note("MEMS mic SPH0641LU4H-1 (PDM). Two mics share DATA: SEL high on one, low on the other.",
           25.4, 25.4)
    s.note("Mounted on the back, sound port through a board hole. 3V3_MIC is the ferrite-filtered rail (power sheet).",
           25.4, 30.48)
    s.note("33 R in series with DATA: source termination of the data line the two mics share.", 25.4, 35.56)
    s.part("Sensor_Audio:SPH0641LU4H-1", "MK1", 127.0, 101.6, "SPH0641LU4H-1",
           "Sensor_Audio:Knowles_LGA-5_3.5x2.65mm")
    s.hier("CLK", "MK1.4", shape="input")
    s.hier("SEL", "MK1.2", shape="input")
    s.pwr("3V3_MIC", "MK1.5")
    s.pwr("GND", "MK1.3")
    s.part("Device:R", "R1", 157.48, 104.14, "33 1%", R0603, rot=90)
    s.wire("MK1.1", "R1.1")
    s.hier("DATA", "R1.2", shape="output")
    s.part("Device:C", "C1", 93.98, 101.6, "100n 50V C0G 1206", C1206)
    s.pwr("3V3_MIC", "C1.1")
    s.pwr("GND", "C1.2")
    s.build()


# =====================================================================================
# Temperature sensor: TMP1075 on I2C (TEMP_SDA + ADC_SCL), A1/A0 from the parent, ALERT shared (open drain)
# =====================================================================================
def temp():
    s = Sheet("temp", "A3", "Temperature sensor (x4): TMP1075")
    s.note("Board temperature sensor TMP1075 (I2C, +-1 C max, alert output). TEMP1 beside the +5V buck (TPS54302),",
           25.4, 25.4)
    s.note("TEMP2 beside the VDRV boost (LM2731), TEMP3 beside the +3V3A LDO (TPS7A8400A), TEMP4 in the array area.",
           25.4, 30.48)
    s.note("A1/A0 from the parent set the address (0x48-0x4B; A2 on GND). ALERT is open drain: the four share "
           "TEMP_ALERT (10 k pull-up).", 25.4, 35.56)
    s.note("It reads the board beside the chip; the chip's junction runs P x psiJB hotter (LM2731 37.5, "
           "TPS54302 34.8 C/W).", 25.4, 40.64)
    s.part("Sensor_Temperature:TMP1075DGK", "U1", 127.0, 101.6, "TMP1075DGKR", "Package_SO:VSSOP-8_3x3mm_P0.65mm")
    s.hier("SDA", "U1.1", shape="bidirectional")
    s.hier("SCL", "U1.2", shape="input")
    s.hier("ALERT", "U1.3", shape="output")
    s.hier("A0", "U1.7", shape="input")
    s.hier("A1", "U1.6", shape="input")
    s.pwr("GND", "U1.4", "U1.5")
    s.pwr("+3V3", "U1.8")
    s.part("Device:C", "C1", 157.48, 101.6, "100n 50V X7R", C0603)
    s.pwr("+3V3", "C1.1")
    s.pwr("GND", "C1.2")
    s.build()


# =====================================================================================
# Board-to-board isolation (user decision 2026-12-04): every line between the panel and the AXU3EGB except the
# clocks (74LVC2G17: Ioff, pulled down) goes through a buffer that is high-impedance when either board is
# unpowered, so the two boards can be powered in any order. FPGA side = A, powered from the AXU3EGB's own
# +3.3 V (header pins 39/40, FPGA_3V3); panel side = B, +3V3.
# =====================================================================================
def _iso8(name, to_panel):
    """Board-to-board buffer cell: SN74LVC8T245 with its direction fixed, a series resistor on every output
    (sim/reports/iso_sdi.md, iso_sdout.md: without one the 8-ohm, sub-ns outputs ring to 6 V and -3 V) and a 100 k
    pull-down on every panel-side line."""
    title = ("Buffer to the panel (x3): SN74LVC8T245" if to_panel else "Buffer to the FPGA (x3): SN74LVC8T245")
    s = Sheet(name, "A3", title)
    rs, side = ("47 1%", "B") if to_panel else ("100 1%", "A")
    for k, line in enumerate((
            "SN74LVC8T245: A = FPGA side (VCCA = FPGA_3V3, the AXU3EGB's own 3.3 V), B = panel side (+3V3).",
            "VCC isolation and Ioff: if either supply is off, both ports are high-impedance, so neither board",
            "can feed the other. " + ("DIR high: A to B, FPGA to panel." if to_panel else "DIR low: B to A, panel to FPGA."),
            "OE = ISO_OE_N (J1 pin 4), 10 k pull-up to FPGA_3V3 on the header sheet: off until the FPGA design",
            "drives it low, so nothing passes while the FPGA configures (datasheet: OE pulled to VCCA at power-up).",
            (f"{rs.split()[0]} ohm series on every output, damping our traces to the 595s (sim/reports/iso_sdi.md)."
             if to_panel else
             f"{rs.split()[0]} ohm series on every output, damping the ribbon to the FPGA (sim/reports/iso_sdout.md)."),
            *(("100 k pull-downs hold every panel-side line low while the buffer is off (stronger panel pulls win,",
               "e.g. TX_OE_N's 10 k pull-up to +5V). Unused channels: see the isolation sheet.") if to_panel else
              ("100 k pull-downs on the panel-side inputs (B): a CMOS input must not float, so an unused or",
               "undriven line reads low. Unused channels: see the isolation sheet.")))):
        s.note(line, 25.4, 25.4 + 5.08 * k)
    # Drawn with wires (schematic review 2026-12-24). The eight lines leave the chip 5.08 mm apart and fan out to
    # rows 15.24 mm apart, room for a pull-down hanging from each; every row steps down from its pin, the lower the
    # pin the nearer the chip its wire turns, so no two wires cross. The series-resistor nets keep their names
    # (BO1 ... / AO1 ...) through a small label on the wire.
    ux, uy = (101.6 if to_panel else 139.7), 124.46
    s.part("Logic_LevelTranslator:SN74LVC8T245", "U1", ux, uy, "SN74LVC8T245PWR",
           "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm")
    ax, bx = ux - 10.16, ux + 10.16               # A pins (left), B pins (right)
    for k in range(1, 9):
        a_pin, b_pin = f"U1.{2 + k}", f"U1.{22 - k}"
        ser, pd = f"R{k}", f"R{8 + k}"
        y = uy - 17.78 + 15.24 * (k - 1)          # the row; line 1 leaves its pin straight
        xb = bx + 5.08 + 2.54 * (8 - k)           # where a B-side line turns down
        jog_b = [(xb, None), (None, y)] if k > 1 else []
        if to_panel:   # A in from the port; B out -> series R -> port (pull-down on the port side)
            s.hier(f"A{k}", a_pin, shape="input")
            s.part("Device:R", ser, bx + 33.02, y, rs, R0603, rot=90)
            s.part("Device:R", pd, bx + 48.26, y + 3.81, "100k 1%", R0603)
            s.poly(b_pin, *jog_b, f"{ser}.1")
            s.netname(f"BO{k}", (bx + 22.86, y))
            s.poly(f"{ser}.2", f"{pd}.1", (bx + 60.96, None))
            s.port("hierarchical_label", f"B{k}", (bx + 60.96, y), 0, "output")
        else:          # B in from the port (pull-down there); A out -> series R -> port
            s.part("Device:R", pd, bx + 35.56, y + 3.81, "100k 1%", R0603)
            s.poly(b_pin, *jog_b, f"{pd}.1", (bx + 45.72, None))
            s.port("hierarchical_label", f"B{k}", (bx + 45.72, y), 0, "input")
            # A-side lines turn left of the OE / DIR labels, which sit below the A pins
            xa = ax - 15.24 - 2.54 * (8 - k)
            s.part("Device:R", ser, ax - 45.72, y, rs, R0603, rot=90)
            s.poly(a_pin, *([(xa, None), (None, y)] if k > 1 else []), f"{ser}.2")
            s.netname(f"AO{k}", (ax - 39.37, y))
            s.hier(f"A{k}", f"{ser}.1", shape="output")
        s.sym("GND", f"{pd}.2")
    if to_panel:
        s.glb("FPGA_3V3", "U1.2", shape="passive")    # DIR high (referenced to VCCA): A to B
    else:
        s.pwr("GND", "U1.2")                          # DIR low: B to A
    s.hier("OE_N", "U1.22", shape="input")
    s.pwr("GND", "U1.11", "U1.12", "U1.13")
    # Supplies: VCCA (FPGA_3V3) and VCCB (+3V3, pins 23 and 24 on one point) each with its 100 nF on the pin's wire
    va, vb, vy = ux - 2.54, ux + 2.54, uy - 27.94
    s.poly("U1.1", (None, vy - 12.7))
    s.port("global_label", "FPGA_3V3", (va, vy - 12.7), 90, "passive")
    s.part("Device:C", "C1", ux - 15.24, vy - 3.81, "100n 50V X7R", C0603)  # VCCA
    s.field_ov += ["C1=-17.78,-1.27,-17.78,1.27",               # text left of C1, clear of the VCCA wire
                   "U1=20.32,-26.67,20.32,-24.13"]              # name and value right of C2, clear of its GND
    s.poly((va, vy - 7.62), "C1.1")
    s.poly("U1.23", (None, vy - 12.7))
    s.sym("+3V3", (vb, vy - 12.7))
    s.part("Device:C", "C2", ux + 15.24, vy - 3.81, "100n 50V X7R", C0603)  # VCCB
    s.poly((vb, vy - 7.62), "C2.1")
    s.sym("GND", "C1.2", "C2.2")
    s.build()


def iso8_tx():
    _iso8("iso8_tx", True)


def iso8_rx():
    _iso8("iso8_rx", False)


def i2c_iso():
    s = Sheet("i2c_iso", "A3", "Board-to-board I2C buffer (x3): TCA9517A, 2 lines")
    s.note("TCA9517A I2C repeater: A = FPGA side (VCCA = FPGA_3V3), B = panel side (+3V3). Its I2C pins are "
           "high-impedance when either supply is off.", 25.4, 25.4)
    s.note("B side drives a 0.5 V 'buffered low': only on the panel side, whose devices (TLV320ADC5140, TMP1075) "
           "read below 0.99 V as low. Never put another static-offset buffer on the B side.", 25.4, 30.48)
    s.note("Pull-ups: 2.2 k to FPGA_3V3 here (A side); the panel side keeps its 2.2 k pull-ups to +3V3 on the "
           "header sheet. The two channels are identical; the parent assigns any two lines.", 25.4, 35.56)
    # Drawn with wires (schematic review 2026-12-24): the pull-ups sit on the A-side lines, R1 wired up to the
    # FPGA_3V3 rail of VCCA, R2 down to an FPGA_3V3 label (wired up, it would cross the SCLA line); each 100 nF on
    # its supply pin's wire.
    s.part("Logic_LevelTranslator:TCA9517ADGK", "U1", 101.6, 114.3, "TCA9517ADGKR", "Package_SO:VSSOP-8_3x3mm_P0.65mm")
    s.part("Device:R", "R1", 78.74, 107.95, "2.2k 1%", R0603, rot=180)  # pull-up on SCLA (CH1_A), pin 1 on the line
    s.part("Device:R", "R2", 78.74, 120.65, "2.2k 1%", R0603)     # pull-up on SDAA (CH2_A), hanging down
    s.field_ov += ["R1=-11.43,-1.27,-11.43,1.27", "R2=-11.43,-1.27,-11.43,1.27"]  # text left, clear of the pins
    s.poly("U1.2", "R1.1", (55.88, None))
    s.port("hierarchical_label", "CH1_A", (55.88, 111.76), 180, "bidirectional")
    s.poly("U1.3", "R2.1", (55.88, None))
    s.port("hierarchical_label", "CH2_A", (55.88, 116.84), 180, "bidirectional")
    s.glb("FPGA_3V3", "R2.2", shape="passive")
    s.hier("CH1_B", "U1.7", shape="bidirectional")
    s.hier("CH2_B", "U1.6", shape="bidirectional")
    s.pwr("+3V3", "U1.5")                                          # EN high: always enabled
    s.pwr("GND", "U1.4")
    # VCCA (FPGA_3V3): its wire carries R1's pull-up and C1; VCCB (+3V3) carries C2
    s.poly("U1.1", (None, 86.36))
    s.port("global_label", "FPGA_3V3", (99.06, 86.36), 90, "passive")
    s.poly((99.06, 91.44), (78.74, None), "R1.2")
    s.part("Device:C", "C1", 63.5, 95.25, "100n 50V X7R", C0603)  # VCCA
    s.field_ov += ["C1=-17.78,-1.27,-17.78,1.27",               # text left, clear of R1's wire
                   "U1=22.86,-13.97,22.86,-11.43"]              # name and value right of C2, clear of its GND
    s.poly((78.74, 91.44), "C1.1")
    s.poly("U1.8", (None, 86.36))
    s.sym("+3V3", (104.14, 86.36))
    s.part("Device:C", "C2", 119.38, 95.25, "100n 50V X7R", C0603)  # VCCB
    s.poly((104.14, 91.44), "C2.1")
    s.sym("GND", "C1.2", "C2.2")
    s.build()


# =====================================================================================
# AXU3EGB headers (one-off). J1 = EX_IO1 (board J46, banks 43/44), J2 = EX_IO2 (J45, 45/46): AXU3EGB manual Rev 1.0.
# Board pins: GND 1, 37, 38; +5V 2 (open); +3.3V 39, 40 (FPGA_3V3: the FPGA side of the board-to-board buffers).
# Every clock has GND on both neighbouring ribbon conductors (FPGA I/O pins, never driven high: see
# docs/fpga_developer_notes.md). Every other signal reaches the panel through the isolation sheet (F_ nets here).
# =====================================================================================
from pinmap import J1_MAP, J2_MAP, header_net  # noqa: E402  (shared with check_design.py)


def headers():
    s = Sheet("headers", "A3", "AXU3EGB headers J46/J45, idle pulls, FPGA_3V3")
    s.note("AXU3EGB expansion headers (40-pin IDC, 2.54 mm). J1 = board J46 (TX, mics), "
           "J2 = board J45 (ADCs: 16 TDM lines, BCLK, FSYNC, I2C). Names: AXU3EGB user manual Rev 1.0.",
           30.48, 25.4, 2.5)
    s.note("Pin 2 (+5V) open. Pins 39/40 (+3.3V) = FPGA_3V3: powers only the FPGA side of the board-to-board "
           "buffers, so they switch with the FPGA board. Clocks sit between GND conductors (pins 31-37).",
           30.48, 33.02)
    s.note("F_ nets = FPGA side of a buffer (isolation sheet); the panel side keeps the plain name. GND pins here are "
           "FPGA I/O used as ribbon ground: the FPGA must never drive them high (docs/fpga_developer_notes.md, rule 1: "
           "constrain them as inputs).", 30.48, 38.1)
    for ref, x, val, mp in (("J1", 101.6, "EX_IO1 (AXU3EGB J46)", J1_MAP),
                            ("J2", 254.0, "EX_IO2 (AXU3EGB J45)", J2_MAP)):
        s.part("Connector_Generic:Conn_02x20_Odd_Even", ref, x, 139.7, val,
               "Connector_IDC:IDC-Header_2x20_P2.54mm_Vertical")
        for pn, net in mp.items():
            p = f"{ref}.{pn}"
            if net is None:
                s.nc(p)
            elif net == "GND":
                s.pwr("GND", p)
            elif net == "FPGA_3V3_HDR":
                s.glb(net, p, shape="passive")
            else:
                s.glb(header_net(net), p,
                      shape="bidirectional" if net.startswith(("ADC_SDOUT", "ADC_SDA", "ADC_SCL", "MIC_D", "TEMP_"))
                      else "input")
    # FPGA_3V3 from the AXU3EGB: solder jumper (open as built, soldered closed at bring-up), test point, LED, PWR_FLAG
    s.part("Jumper:SolderJumper_2_Open", "JP1", 337.82, 101.6, "open",
           "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm")
    s.field_ov.append("JP1=-5.08,-7.62,-5.08,-5.08")
    s.glb("FPGA_3V3_HDR", "JP1.1", shape="passive")
    s.glb("FPGA_3V3", "JP1.2", shape="passive")
    s.part("Connector:TestPoint", "TP1", 368.3, 101.6, "FPGA_3V3", "TestPoint:TestPoint_Pad_D1.5mm")
    s.glb("FPGA_3V3", "TP1.1", shape="passive")
    s.part("power:PWR_FLAG", "#FLG01", 388.62, 101.6, "PWR_FLAG")
    s.glb("FPGA_3V3", "#FLG01.1", shape="passive")
    # bulk capacitor at the end of the 15 cm ribbon (the buffers' own 100 nF are all FPGA_3V3 has otherwise)
    s.part("Device:C", "C1", 353.06, 121.92, "10u 25V X7R 1206", "Capacitor_SMD:C_1206_3216Metric")
    s.glb("FPGA_3V3", "C1.1", shape="passive")
    s.pwr("GND", "C1.2")
    # indicator as on the power sheets: 1206 resistor, green LED, red LED across it the other way round
    s.part("Device:R", "R13", 368.3, 142.24, "2k 1%", "Resistor_SMD:R_1206_3216Metric")  # bottom pin = D1's anode
    s.glb("FPGA_3V3", "R13.1", shape="passive")
    s.part("Device:LED", "D1", 368.3, 149.86, "green", "LED_SMD:LED_0603_1608Metric", rot=90)
    s.part("Device:LED", "D2", 375.92, 149.86, "red", "LED_SMD:LED_0603_1608Metric", rot=270)
    s.field_ov += ["D1=-2.54,-1.27,-2.54,1.27", "D2=2.54,-1.27,2.54,1.27"]  # each LED's name beside it
    s.wire("R13.2", "D2.1")
    s.pwr("GND", "D1.1", "D2.2")
    for k, line in enumerate(("FPGA_3V3 = AXU3EGB +3.3V (pins 39/40 of both headers):",
                              "the FPGA side of the board-to-board buffers.",
                              "JP9901 open (as built): FPGA side unpowered. TP9901 to measure.",
                              "C9901: bulk capacitor at the end of the 15 cm ribbon.",
                              "D9901 (green) on: FPGA board on. D9902 (red): FPGA_3V3 reversed.")):
        s.note(line, 312.42, 66.04 + 5.08 * k)
    # Mic bus test / expansion headers (user, 2026-12-05), not fitted: one beside each mic column, placed on the
    # board between that column's two pairs so they sit at the far end of both clock traces (series-terminated
    # lines want their loads there, sim/reports/mic_clock_si.md). Every signal has a GND pin beside it.
    for ref, x, side, (ca, da, cb, db) in (("J3", 330.2, "left", ("MIC_CLK_A", "MIC_DATA0", "MIC_CLK_B", "MIC_DATA1")),
                                         ("J4", 375.92, "right", ("MIC_CLK_C", "MIC_DATA2", "MIC_CLK_D", "MIC_DATA3"))):
        s.part("Connector_Generic:Conn_02x04_Odd_Even", ref, x, 193.04, f"mic bus {side} (DNP)",
               "Connector_PinHeader_2.54mm:PinHeader_2x04_P2.54mm_Vertical")
        s.dnp.append(ref)
        s.field_ov.append(f"{ref}=-2.54,-10.16,-2.54,-7.62")  # above the body, clear of the pin numbers
        for pn, net in ((1, ca), (3, da), (5, cb), (7, db)):
            s.glb(net, f"{ref}.{pn}", shape="bidirectional" if "DATA" in net else "input")
        s.pwr("GND", f"{ref}.2", f"{ref}.4", f"{ref}.6")
        s.pwr("3V3_MIC", f"{ref}.8")
    # Air temperature (literature review 2026-12-07): the four TMP1075 sit on hot parts by design, so none measures
    # the air that sets the speed of sound, the beam steering and each waveguide duct's level. J5 (not fitted) takes
    # an off-board sensor module in free air on the temperature-sensor bus; Qwiic / STEMMA QT pin order.
    s.part("Connector_Generic:Conn_01x04", "J5", 165.1, 60.96, "air sensor I2C (DNP)",
           "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
    s.dnp.append("J5")
    s.field_ov.append("J5=2.54,-7.62,2.54,-5.08")
    s.pwr("GND", "J5.1")
    s.pwr("+3V3", "J5.2")
    # the cable to it brings ESD onto the bus shared with all 16 ADCs (2026-12-08): 33 R in series and a 1.5 pF
    # two-line ESD clamp at the connector (TPD2E2U06: 5.5 V working voltage, IEC 61000-4-2 level 4). 33 R, not
    # 100 R (schematic review 2026-12-24): TEMP_SDA is the B side of a TCA9517A, which must see a low below 0.45 V
    # (V_ILC); the 2.2 k pull-up's 1.5 mA (more with a sensor board's own pull-ups) drops 0.05 V in 33 R, 0.15 V in 100 R
    s.part("Device:R", "R14", 139.7, 63.5, "33 1%", R0603, rot=90)
    s.part("Device:R", "R15", 139.7, 71.12, "33 1%", R0603, rot=90)
    s.field_ov += ["R14=0,-2.54,0,2.54", "R15=0,-2.54,0,2.54"]
    s.glb("TEMP_SDA", "R14.1", shape="bidirectional")
    s.glb("ADC_SCL", "R15.1", shape="input")
    s.poly("R14.2", "J5.3")
    s.poly("R15.2", (152.4, None), (None, 66.04), "J5.4")
    s.netname("AIR_SDA", (149.86, 63.5))
    s.netname("AIR_SCL", (149.86, 71.12))
    s.part("Power_Protection:TPD2E2U06DRL", "U1", 139.7, 88.9, "TPD2E2U06DRLR", "Package_TO_SOT_SMD:SOT-553")
    s.poly("U1.3", (127.0, None))
    s.netname("AIR_SDA", (127.0, 86.36), 180)
    s.poly("U1.5", (127.0, None))
    s.netname("AIR_SCL", (127.0, 91.44), 180)
    s.pwr("GND", "U1.4")
    s.nc("U1.1", "U1.2")
    for k, line in enumerate(("J9905 (not fitted): an off-board air temperature / humidity",
                              "sensor (e.g. SHT4x, I2C 0x44) on the temperature-sensor bus,",
                              "kept in free air away from the board's heat. Pins GND, 3V3,",
                              "SDA, SCL (Qwiic order). R9914 / R9915 (33 R) and U9901",
                              "(ESD clamp) keep a cable's ESD off the ADCs' I2C bus.")):
        s.note(line, 198.12, 55.88 + 5.08 * k)
    # Test pads on the panel side of every clock, I2C and control line (2026-12-08; CLAUDE.md: test points on each
    # block's key signals). The FPGA side is probed on the header pins; these are behind the buffers. On the board
    # each sits at the far end of its net (series-terminated clocks are only clean there), back side, 1.0 mm.
    tps = ([f"ADC_BCLK_{g}" for g in "ABCD"] + [f"ADC_FSYNC_{g}" for g in "ABCD"] + [f"TX_SCK_{g}" for g in "ABCD"]
           + [f"TX_LATCH_{g}" for g in "ABCD"] + ["ADC_SCL", "ADC_SDA1", "ADC_SDA2", "ADC_SDA3", "ADC_SDA4", "TEMP_SDA"]
           + ["TEMP_ALERT", "TX_EN1", "TX_EN2", "TX_EN3", "TX_EN4", "TX_OE_N", "TX_CLR_N", "ADC_SHDNZ"])
    s.note("Test pads TP9902 - TP9931: the panel side of every clock, I2C and control line, each at the far end of",
           30.48, 241.3)
    s.note("its net on the back (series-terminated clocks are clean only there). Scope ground: the nearest GND via.",
           30.48, 245.11)
    for k, net in enumerate(tps):
        x, y = 66.04 + 53.34 * (k // 6), 251.46 + 5.08 * (k % 6)
        ref = f"TP{k + 2}"
        s.part("Connector:TestPoint", ref, x, y, net, "TestPoint:TestPoint_Pad_D1.0mm", rot=270)
        s.field_ov.append(f"{ref}=3.81,-0.64,3.81,1.91")                 # name and net right of the pad
        s.glb(net, f"{ref}.1", shape="passive")
    for k, line in enumerate(("J9903 / J9904 (not fitted): the mic bus, one per mic column:",
                              "logic-analyser access to the PDM clocks and data, or a",
                              "cable to front-mounted mics. Those share the bus: fit one set",
                              "only (two mics with the same SEL would drive one data line).")):
        s.note(line, 312.42, 165.1 + 5.08 * k)
    pulls = [("R1", "TX_EN_FPGA", "GND", "TX drivers off while the FPGA configures"),
             ("R2", "TX_OE_N", "+5V", "595 outputs off: pulled to +5V, the 595s' own supply, so they are off from their first volt"),
             ("R3", "TX_CLR_N", "GND", "595 cleared"),
             ("R4", "ADC_SHDNZ", "GND", "ADCs in hardware shutdown until the FPGA releases them"),
             ("R5", "ADC_SCL", "+3V3", "I2C pull-up"),
             ("R6", "ADC_SDA1", "+3V3", "I2C pull-up, ADC group 1"),
             ("R7", "ADC_SDA2", "+3V3", "I2C pull-up, ADC group 2"),
             ("R8", "ADC_SDA3", "+3V3", "I2C pull-up, ADC group 3"),
             ("R9", "ADC_SDA4", "+3V3", "I2C pull-up, ADC group 4"),
             ("R10", "TEMP_SDA", "+3V3", "I2C pull-up, temperature sensors"),
             ("R11", "TEMP_ALERT", "+3V3", "open-drain ALERT of the four TMP1075"),
             ("R12", "ISO_OE_N", "FPGA_3V3", "board-to-board buffers off until the FPGA drives ISO_OE_N low")]
    i2c = {"ADC_SCL", "ADC_SDA1", "ADC_SDA2", "ADC_SDA3", "ADC_SDA4", "TEMP_SDA"}
    s.note("Idle pulls on the panel side of the buffers (FPGA off or unconfigured), 10 k; I2C pull-ups 2.2 k (run the "
           "bus at 100 kHz).", 30.48, 190.5)
    s.note("ISO_OE_N 10 k to FPGA_3V3. TX_SCK, TX_LATCH, ADC_BCLK, ADC_FSYNC and MIC_CLK_IN are pulled down in their "
           "clk_buf.", 30.48, 195.58)
    # Ribbon end (sim/clock_si_drive.cir): with the FPGA at DRIVE 4 (~80 ohm, near source match)
    # every clock arrives at 3.3 V / 0 V with no parts; the RC end terminations once drawn here as a DNP fallback
    # for DRIVE 8 were removed (user, 2026-10-26).
    s.note("FPGA ribbon outputs: DRIVE 4, SLEW SLOW (near source-matched to the 100-ohm ribbon, "
           "sim/reports/clock_si_drive.md): no termination parts needed.", 30.48, 176.53)
    for k, (ref, net, rail, _why) in enumerate(pulls):
        x, y = 45.72 + 27.94 * k, 220.98                           # one row, under the headers
        s.part("Device:R", ref, x, y, "2.2k 1%" if net in i2c else "10k 1%", R0603)
        if rail == "GND":
            s.glb(net, f"{ref}.1", shape="input")
            s.pwr("GND", f"{ref}.2")
        elif rail == "FPGA_3V3":
            s.glb(rail, f"{ref}.1", shape="passive")
            s.glb(net, f"{ref}.2", shape="input")
        else:
            s.pwr(rail, f"{ref}.1")
            s.glb(net, f"{ref}.2", shape="input")
    s.build()


# =====================================================================================
# Power (one-off). 12 V jack -> +5V buck -> +-6.5 V -> low-noise +-5VA; VDRV boost; +3V3;
# 3V3_MIC. Every rail: regulator node *_REG -> bridged solder jumper (or J2 shunt for VDRV)
# -> rail with test point, indicator (green LED, red LED across it) and PWR_FLAG.
# =====================================================================================
R1206 = "Resistor_SMD:R_1206_3216Metric"
R2512 = "Resistor_SMD:R_2512_6332Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
LEDFP = "LED_SMD:LED_0603_1608Metric"
TPFP = "TestPoint:TestPoint_Pad_D1.5mm"
JPFP = "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm"  # open as built: soldered closed at bring-up
L6045 = "Inductor_SMD:L_Sunlord_SWPA6045S"
L8040 = "Inductor_SMD:L_Bourns_SRN8040TA"
L1040 = "Inductor_SMD:L_Sunlord_MWSA1004S"
SMA = "Diode_SMD:D_SMA"
PITCH = 20.32


def power():
    """The two power sheets (A3, like every page), drawn conventionally: each regulator with its parts
    wired around it, one dashed box per section (scripts/power_sections.py, which also says which
    sheet each section is on), power flowing left to right and top to bottom.

    Rails run as wires through the parts that hang off them (input caps, dividers, output caps,
    jumper, LED, test point, flag) and end in a power symbol at the right of the section. Pins that
    only tie to a rail (enables, mode pins, ANY-OUT pins, exposed pads) use power symbols/flags.
    """
    sheets = {"power": Sheet("power", "A3", "Power 1: 12 V input, +5V, VDRV (TX), +3V3, 3V3_MIC"),
              "power_analog": Sheet("power_analog", "A3", "Power 2 (analog): +-6V5, +-5VA, +3V3A")}
    sheets["power_analog"].pwr_base = 500  # both sheets use sheet id 95: keep the power symbols apart
    for sh in sheets.values():
        sh.field_ov.append("--vertical")  # value text beside each upright part
        sh.hide_gnd_text = True
    s = sheets["power"]
    nflag = [0]
    SYM2 = {"C": "Device:C", "CP": "Device:C_Polarized", "R": "Device:R", "L": "Device:L",
            "FB": "Device:L_Ferrite", "F": "Device:Polyfuse", "D": "Device:D_Schottky", "LED": "Device:LED",
            "DZ": "Device:D_Zener", "TVS": "Device:D_TVS"}

    def box(key, title, *notes):
        """Frame a section on its sheet, write its heading and wrapped notes; returns the drawing origin.
        The helpers below draw on the sheet of the last box."""
        nonlocal s
        sheet, x, y, w, h = BOXES[key]
        s = sheets[sheet]
        s.frame(x, y, w, h)
        ox, oy = origin(key)
        s.note(title, ox, oy, 2.2)
        yy = oy + 5.08
        for n in notes:
            for line in textwrap.wrap(n, int((w - 5.08) / 1.65)):
                s.note(line, ox, yy)
                yy += 4.32
        return ox, oy + CIRCUIT_SHIFT.get(key, 0)   # the circuit starts below the notes

    def v(kind, ref, x, ytop, val, fp, k_top=False):
        """Upright part with its top pin at (x, ytop). Returns (top pin, bottom pin).
        Diodes/LEDs: anode on top, or cathode on top with k_top."""
        if kind in ("D", "LED", "DZ", "TVS"):
            s.part(SYM2[kind], ref, x, ytop + 3.81, val, fp, rot=270 if k_top else 90)
            s.field_ov.append(f"{ref}=12.7,-0.64,12.7,1.91")
            return (f"{ref}.1", f"{ref}.2") if k_top else (f"{ref}.2", f"{ref}.1")
        s.part(SYM2[kind], ref, x, ytop + 3.81, val, fp)
        return f"{ref}.1", f"{ref}.2"

    def h(kind, ref, xleft, y, val, fp, k_left=False):
        """Horizontal part with its left pin at (xleft, y). Returns (left pin, right pin).
        Diodes: anode on the left, or cathode on the left with k_left."""
        if kind in ("D", "DZ"):
            s.part(SYM2[kind], ref, xleft + 3.81, y, val, fp, rot=0 if k_left else 180)
            return (f"{ref}.1", f"{ref}.2") if k_left else (f"{ref}.2", f"{ref}.1")
        s.part(SYM2[kind], ref, xleft + 3.81, y, val, fp, rot=90)
        return f"{ref}.1", f"{ref}.2"

    def tp(ref, x, y, net):
        s.part("Connector:TestPoint", ref, x, y, net, TPFP)  # value = the silkscreen label on the board
        return f"{ref}.1"

    def flag(x, y):
        nflag[0] += 1
        ref = f"#FLG{nflag[0]:02d}"
        s.part("power:PWR_FLAG", ref, x, y, "PWR_FLAG")
        return f"{ref}.1"

    def jp(ref, xa, y, rail):
        s.part("Jumper:SolderJumper_2_Open", ref, xa + 5.08, y, "open", JPFP)
        s.field_ov.append(f"{ref}=-1.27,-5.08,-1.27,-2.54")  # name and value above the wire, clear of the LED resistor
        return f"{ref}.1", f"{ref}.2"

    def led(rref, dref, red, x, y, rval, rail, negative=False, side=1):
        """Rail indicator hanging from a rail point (x, y): resistor, then a green LED to GND with a red LED
        across it the other way round (side=1: red to the right, -1: to the left). Green = rail up, red = rail
        reversed. Robust by construction (indicator_rule() and check_design.py): the 1206 resistor and the LEDs
        survive the rail being shorted to any other rail on the board, and the red LED holds the green one's
        reverse voltage to about 2 V (its rating is 5 V), and the green holds the red's to at most about 3 V."""
        rt, rb = v("R", rref, x, y, rval, R1206)
        # LEDs a grid step below the resistor: its value text ends above the wire to the red LED. An LED's
        # emission arrows reach 0.76 mm past its cathode end, so the LED with its cathode on top hangs a grid step
        # below that wire, and the other one ends a grid step above its GND: no arrow touches a wire or a symbol
        yl, yg = y + 10.16, y + 20.32            # the wire to the LEDs; the GND symbols
        xr = x + 7.62 * side                     # clear of the resistor's value text
        gt, gb = v("LED", dref, x, yl + 2.54 * negative, "green", LEDFP, k_top=negative)
        et, eb = v("LED", red, xr, yl + 2.54 * (not negative), "red", LEDFP, k_top=not negative)
        if negative:
            s.poly(rb, (x, yl), gt)
            s.poly((x, yl), et)
            s.poly(eb, (xr, yg))
            s.sym("GND", gb, (xr, yg))
        else:
            s.poly(rb, gt, (xr, yl), et)
            s.poly(gb, (x, yg))
            s.sym("GND", (x, yg), eb)
        # text: each LED's name and colour beside that LED, on the outside of the pair (green on the side away
        # from the red), so neither can be read as the other's. KiCad anchors a field at its right end on a part
        # turned 90 degrees, at its left end at 270; 6.35 mm = the width of "D9516".
        for ref, px, rot90, out in ((dref, x, not negative, -side), (red, xr, negative, side)):
            if out < 0:   # text to the left: its right end 2.54 mm from the LED
                dx = -2.54 if rot90 else -2.54 - 6.35
            else:         # text to the right: its left end 2.54 mm from the LED
                dx = 2.54 + 6.35 if rot90 else 2.54
            s.field_ov.append(f"{ref}={dx},-1.27,{dx},1.27")
        return rt

    def snubber(rref, cref, node, x, ysn, rfp=R0603):
        """Unfitted RC snubber on a switch node: wire from `node` (a point on its wire) to (x, ysn), then
        R and C in a row to GND. Fitted only if a measurement shows ringing. Fitted as drawn, the resistor burns
        C x V^2 x f: rfp R1206 (250 mW) where that is a large part of an 0603's 100 mW."""
        ra, rb = h("R", rref, x, ysn, "4.7 1% DNP", rfp)
        ca, cb = h("C", cref, x + 20.32, ysn, "470p 50V C0G DNP", C0603)  # apart: the long values stay readable
        s.dnp += [rref, cref]
        # text above and below KiCad's DNP cross (right-anchored: the parts are turned 90 degrees)
        s.field_ov += [f"{rref}=2.79,-3.81,8.89,3.81", f"{cref}=2.79,-3.81,8.8,3.81"]   # R's value right of the wire
        s.poly(node, (x, ysn), ra)
        s.poly(rb, ca)
        gx = x + 20.32 + 12.7                    # GND at the end of a stub, clear of the capacitor's value text
        s.poly(cb, (gx, ysn))
        s.sym("GND", (gx, ysn))

    def caps_to_gnd(*pairs):
        for kind, ref, x, y, val, fp in pairs:
            top, bot = v(kind, ref, x, y, val, fp)
            s.sym("GND", bot)

    # ---- A. 12 V input ---------------------------------------------------------------------
    ox, oy = box("A", "1. 12 V INPUT AND PROTECTION: jack J9501 -> eFuse U9508 -> fuse F9501 -> filter -> VIN",
                 "Makes VIN, the protected 12 V that feeds the +5V buck (2) and the VDRV boost (4). The eFuse U9508 is "
                 "an electronic switch: on only between 8.6 V and 13.2 V (R9522 - R9524, R9561), raises VIN "
                 "at 2.5 V/ms (C9543), switches off 4 ms after the current passes 1.74 A (R9525; 1.58-1.89 A; above 3.3 A it "
                 "first limits to 1.76 A) and blocks a reversed adapter. It then retries every 0.54 s until the fault "
                 "is gone. F9501 (2 A resettable fuse) backs it up. L9505 with C9545 / C9501 keeps switching noise off "
                 "the cable. Its own parts go to EFUSE_RTN, never GND (that disables its reverse protection).")
    ry = oy + 30.48
    ux = ox + 86.36                                                              # eFuse centre
    s.field_ov.append("J1=-7.62,-7.62,-7.62,-5.08")
    s.part("Connector:Barrel_Jack", "J1", ox + 10.16, ry + 2.54, "12 V in (5.5x2.1)",
           "Connector_BarrelJack:BarrelJack_CUI_PJ-063AH_Horizontal")
    s.poly("J1.2", (ox + 20.32, ry + 5.08))
    s.sym("GND", (ox + 20.32, ry + 5.08))
    s.field_ov.append("U8=-10.16,-22.86,-10.16,-20.32")                           # above the FLT pull-up wire
    s.field_ov += [f"R{n}=-10.16,-0.64,-10.16,1.91" for n in (22, 23, 24, 61)]  # divider text left, clear of the SHDN wire
    s.part("Power_Management:TPS26600PWP", "U8", ux, ry + 12.7, "TPS26600PWPR",
           "Package_SO:HTSSOP-16-1EP_4.4x5mm_P0.65mm_EP3.4x5mm_Mask2.66x2.46mm_ThermalVias")
    c44t, c44b = v("C", "C44", ox + 35.56, ry, "100n 50V X7R", C0603)
    s.sym("GND", c44b)
    # damping (2026-12-08): the cable's 1 uH rang with the jack's ceramics up to 20 V at plug-in and on around 13.2 V
    # for ~100 us, which tripped the eFuse's over-voltage cut-off; at 12.6 V its OVP pin (1.14 V) stays above the
    # 1.085-1.125 V release, so the board never started (sim main_plug). An RC damper across the jack absorbs that
    # ring (2026-12-24, replacing a 100 uF electrolytic that a reversed adapter would have reverse-biased): R9562
    # 4.7 R in series with C9560 + C9562 (2 x 10 uF 50 V, about 14 uF at 12 V). R ~ the cable/C9544 ring's 3.2 R
    # impedance damps it; R x C (about 66 us) is well above L / R of the cable (about 20 us), so the current
    # decays slowly enough that the jack never rises above the adapter. All ceramic: no polarity
    # the capacitors hang from a short bus below C9544's value text; their vertical values run down between
    # D9519's text and the eFuse divider's
    r62t, r62b = v("R", "R62", ox + 45.72, ry, "4.7 1%", R1206)
    c60t, c60b = v("C", "C60", ox + 43.18, ry + 15.24, "10u 50V X7R 1210", C1210)
    c62t, c62b = v("C", "C62", ox + 53.34, ry + 15.24, "10u 50V X7R 1210", C1210)
    s.poly(c60t, c62t)
    s.poly(r62b, (None, ry + 15.24))
    s.sym("GND", c60b)
    s.sym("GND", c62b)
    s.field_ov.append("TP13=1.27,-6.35,1.27,-3.81")                              # name and net above the wire
    r22t, r22b = v("R", "R22", ux - 17.78, ry, "100k 1%", R0603)                   # UVLO/OVP divider, pins in line
    r23t, r23b = v("R", "R23", ux - 17.78, ry + 7.62, "5.6k 1%", R0603)            # with UVLO and OVP
    r24t, r24b = v("R", "R24", ux - 17.78, ry + 15.24, "10k 1%", R0603)
    # R61 in series makes 10.51k from two Basic parts (10.5k is an extended part): over-voltage cut-off 12.7-13.8 V with 1 % parts,
    # under the LM2731's 14 V input maximum and above a 12 V adapter's 12.6 V
    r61t, r61b = v("R", "R61", ux - 17.78, ry + 22.86, "510 1%", R0603)          # top pin on R24's bottom pin
    s.poly("J1.1", flag(ox + 22.86, ry), tp("TP13", ox + 30.48, ry, "VIN_JACK"), c44t, r62t, r22t, "U8.1")
    # TVS across the jack, below it (2026-12-08): bidirectional, so a reversed adapter does not forward-bias it
    s.poly((ox + 22.86, ry), (None, ry + 12.7))
    _, d33b = v("TVS", "D33", ox + 22.86, ry + 12.7, "SMBJ24CA", "Diode_SMD:D_SMB")
    s.sym("GND", d33b)
    s.field_ov[-1] = "D33=-2.54,-1.27,-2.54,1.27"                                 # text left, under the jack
    s.netname("VIN_JACK", (ox + 48.26, ry))                  # left of R9522: the FLT pull-up leaves right of it
    # jack indicator under the jack, wired to the VIN_JACK line: green = adapter in, red = adapter reversed
    s.poly((ox + 27.94, ry), led("R39", "D15", "D19", ox + 27.94, ry + 15.24, "10k 1%", "VIN_JACK"))
    s.poly(r23t, r22b, "U8.3")                                                 # UVLO
    s.poly(r24t, r23b, "U8.5")                                                   # OVP
    s.nc("U8.6")  # MODE open: auto-retry (pins 4 and 13 are no-connect pins of the symbol)
    # SHDN (internal pull-up, 2.7 V): open = on. Its test point switches the whole board off when grounded
    s.poly("U8.7", (ux - 15.24, None), (None, ry + 33.02))
    s.part("Connector:TestPoint", "TP20", ux - 15.24, ry + 33.02, "SHDN", TPFP, rot=180)
    s.field_ov.append("TP20=-2.54,1.27,-2.54,3.81")                              # text left of the pad, clear of its wire
    # RTN (pin 8) and the PowerPad are the eFuse's reference, kept apart from GND: the reverse-polarity block
    # sits between RTN and GND inside the chip, and tying them disables it (TPS2660 datasheet 9.3.5.5)
    s.pwr("GND", "U8.9")
    # control pins on the right: each wire runs to its part, the lowest pin to the nearest column
    c43t, c43b = v("C", "C43", ux + 20.32, ry + 25.4, "47n 50V X7R", C0603)       # dVdT: 2.5 V/ms (inrush <= 1.3 A)
    r25t, r25b = v("R", "R25", ux + 33.02, ry + 22.86, "6.8k 1%", R0603)          # ILIM: trips at 1.74 A (1.58-1.89 A)
    r27t, r27b = v("R", "R27", ux + 45.72, ry + 5.08, "100k 1%", R0603)           # FLT pull-up to the input
    r26t, r26b = v("R", "R26", ux + 58.42, ry + 15.24, "15k 1%", R0603)           # IMON
    # EFUSE_RTN: one wired rail under the eFuse joins its RTN pin (8, PowerPad 17 stacked) and every part that must
    # return to it (UVLO/OVP divider, dVdT, ILIM, IMON; datasheet 9.3.5.5), so the eFuse's own reference reads as
    # one net, apart from GND. It runs below C9543's value text, inside the box frame.
    yr = ry + 40.64
    s.poly(r61b, (None, yr), (ux + 58.42, yr), r26b)
    for pin in ("U8.8", c43b, r25b):
        s.poly(pin, (None, yr))
    s.netname("EFUSE_RTN", (ux + 38.1, yr))
    s.poly("U8.12", c43t)
    s.poly("U8.11", r25t)
    s.poly("U8.14", tp("TP15", ux + 27.94, ry + 12.7, "FLT"), r27b)
    # FLT pull-up to the eFuse's input: wired over the chip to the VIN_JACK line, crossing the OUT line (no dot)
    s.poly((ux - 17.78, ry), (None, ry - 5.08), (ux + 45.72, ry - 5.08), r27t)
    s.poly("U8.10", r26t, tp("TP14", ux + 66.04, ry + 15.24, "IMON"))
    f1, f2 = h("F", "F1", ux + 73.66, ry, "SMD1812P200TF16", "Fuse:Fuse_1812_4532Metric")
    s.field_ov.append("F1=2.79,-2.54,8.13,-5.08")                                # both above, clear of D9514
    d14k, d14a = v("D", "D14", ux + 68.58, ry, "SS14", SMA, k_top=True)        # K eFuse OUT, anode GND
    s.sym("GND", d14a)
    s.field_ov.append("D14=-11.43,-0.64,-11.43,1.91")                             # text left, clear of F9501
    c59t, c59b = v("C", "C59", ux + 38.1, ry, "100n 50V X7R", C0603)              # OUT: >= 0.1 uF (TPS2660 p.6)
    s.sym("GND", c59b)
    s.field_ov.append("C59=-8.89,-1.27,-17.78,1.27")                              # text left, clear of R9527 and FLT
    s.poly("U8.15", c59t, d14k, f1)
    for i, line in enumerate(textwrap.wrap(
            "Jack LED D9515 on, VIN LED D9502 off: eFuse off (wrong adapter or fault). Red D9519: adapter reversed. "
            "FLT TP9515 low = fault; IMON TP9514 1.17 V/A. TP9520 (SHDN) to GND: board off. D9533: jack TVS.", 54)):
        s.note(line, ux + 63.5, ry + 25.4 + 4.32 * i)          # below the VIN LEDs' GND symbols, 4 lines
    s.netname("VIN_PROT", (ux + 60.96, ry))
    # input filter: keeps the switchers' input ripple off the 12 V cable (C45 - L5 - C1, C1's ESR damps it)
    caps_to_gnd(("C", "C45", ux + 91.44, ry, "10u 50V X7R 1210", C1210))
    l5a, l5b = h("L", "L5", ux + 99.06, ry, "1u Isat>=4A", "Inductor_SMD:L_Sunlord_SWPA4030S")
    s.poly(f2, "C45.1", l5a)
    s.netname("VIN_F", (ux + 83.82, ry))
    caps_to_gnd(("CP", "C1", ux + 114.3, ry, "100u 50V", "Capacitor_SMD:CP_Elec_8x10"),
                ("C", "C2", ux + 123.19, ry, "100n 50V X7R", C0603))
    r1 = led("R1", "D2", "D20", ux + 137.16, ry, "10k 1%", "VIN")       # clear of C2's value: D9502's name sits left of it
    s.poly(l5b, "C1.1", "C2.1", flag(ux + 132.08, ry), r1, tp("TP1", ux + 142.24, ry, "VIN"), (ux + 152.4, ry))
    s.sym("VIN", (ux + 152.4, ry))

    # ---- B. +5V: TPS54302 buck --------------------------------------------------------------
    ox, oy = box("B", "2. +5V: TPS54302 step-down (buck) converter U9501, VIN -> 5.07 V, 3 A max",
                 "Makes +5V for everything except the TX drivers: the +3V3, 3V3_MIC and +3V3A regulators, the ±6V5 "
                 "converters of the receivers, and the logic: 1.3 A typical, 1.9 A worst case. U9501 switches VIN at 400 kHz into L9501; "
                 "C9506 - C9508 and C9557 smooth the output. Output set by R9504 / R9505: 0.596 V x (1 + 75k / 10k) = "
                 "5.07 V. R9502 / R9503 keep it off until VIN passes 7.3 V; it then ramps up over 5 ms. 5V_REG also "
                 "switches on the VDRV boost (4).",
                 "Test: +5V at TP9502, LED D9503 on. JP9501 (open as built) keeps every +5V load off until it is soldered closed.")
    ry = oy + 30.48
    s.field_ov.append("U1=-10.16,-10.16,-10.16,-7.62")
    s.part("Regulator_Switching:TPS54302", "U1", ox + 58.42, ry + 2.54, "TPS54302DDCR",
           "Package_TO_SOT_SMD:SOT-23-6")
    caps_to_gnd(("C", "C3", ox + 12.7, ry, "10u 50V X7R 1210", C1210), ("C", "C4", ox + 22.86, ry, "100n 50V X7R", C0603))
    r2t, r2b = v("R", "R2", ox + 33.02, ry, "510k 1%", R0603)
    r3t, r3b = v("R", "R3", ox + 33.02, ry + 12.7, "100k 1%", R0603)
    s.poly(r2b, r3t)
    s.sym("GND", r3b)
    s.sym("VIN", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), "C3.1", "C4.1", r2t, "U1.3")
    s.poly((ox + 33.02, ry + 10.16), (ox + 40.64, None), (None, ry + 5.08), "U1.5")  # EN, below R9502's value text
    s.netname("EN_5V", (ox + 40.64, ry + 5.08))
    s.sym("GND", "U1.1")
    s.field_ov.append("C5=5.08,-3.81,5.08,-1.27")                               # right of the snubber wire
    c5t, c5b = v("C", "C5", ox + 76.2, ry - 7.62, "100n 50V X7R", C0603)       # BOOT
    s.poly("U1.6", (ox + 71.12, None), (None, ry - 7.62), c5t)
    s.poly(c5b, (None, ry + 2.54))
    l1a, l1b = h("L", "L1", ox + 81.28, ry + 2.54, "10u Isat>=8A", L1040)
    snubber("R28", "C46", (ox + 80.01, ry + 2.54), ox + 80.01, ry - 15.24)           # SW_5V, above C9505's text
    s.poly("U1.2", (ox + 76.2, ry + 2.54), l1a)                                 # SW
    s.netname("SW_5V", (ox + 74.93, ry + 2.54), 180)
    s.netname("BOOT_5V", (ox + 71.12, ry - 7.62), 180)
    yo = ry + 2.54
    r4t, r4b = v("R", "R4", ox + 96.52, yo, "75k 1%", R0603)
    c8t, c8b = v("C", "C8", ox + 109.22, yo, "100p 50V C0G", C0603)
    r5t, r5b = v("R", "R5", ox + 96.52, yo + 12.7, "10k 1%", R0603)
    s.poly(r4b, r5t)
    s.sym("GND", r5b)
    # three 22 uF (TI's table: 44 uF): the third holds a 1.5 A load step within 5 % with the ceramics at 60 % of
    # their value (DC bias, tolerance); TI's transient sizing 2 x dI / (fsw x dV) asks for 30 uF effective
    caps_to_gnd(("C", "C6", ox + 119.38, yo, "22u 25V X5R 1206", C1206), ("C", "C7", ox + 127.0, yo, "22u 25V X5R 1206", C1206),
                ("C", "C57", ox + 134.62, yo, "22u 25V X5R 1206", C1206))
    ja, jb = jp("JP1", ox + 144.78, yo, "+5V")
    s.poly(l1b, r4t, c8t, "C6.1", "C7.1", "C57.1", ja)
    s.poly(c8b, r4b)
    s.poly(r4b, (ox + 73.66, None), (None, ry + 5.08), "U1.4")                  # FB
    s.netname("FB_5V", (ox + 73.66, yo + 7.62))
    s.netname("5V_REG", l1b)
    r6 = led("R6", "D3", "D21", ox + 165.1, yo, "4.7k 1%", "+5V")
    s.poly(jb, r6, tp("TP2", ox + 185.42, yo, "+5V"), flag(ox + 198.12, yo), (ox + 210.82, yo))
    s.sym("+5V", (ox + 210.82, yo))

    # ---- G. ground test points --------------------------------------------------------------------
    ox, oy = box("G", "HOW TO READ THESE SHEETS; GROUND TEST POINTS",
                 "Power 1 (this sheet): sections 1-5. Power 2: sections 6-8, the power tree and the first power-up "
                 "steps. Buck = switching step-down converter, boost = step-up, LDO = quiet linear regulator. "
                 "A rail name ending _REG is the regulator side of a solder jumper "
                 "(JP, open as built), the plain name is the load side. Crossed-out parts are not fitted (DNP); the transducers are "
                 "hand-soldered. Unitless resistor values are ohms. Every rail has "
                 "a test point (TP) and an indicator on its load side: green LED = rail up, the red LED beside it = "
                 "rail reversed (a fault). The unnamed ground symbols are GND, the board's one ground net. Scope "
                 "ground: TP9509, TP9510 here; TP9516 - TP9519 over the board.")
    s.sym("GND", *(tp(f"TP{n}", ox + 7.62 + 15.24 * (k % 4), oy + 38.1 + 17.78 * (k // 4), "GND")
                   for k, n in enumerate((9, 10, 16, 17, 18, 19))), flag(ox + 53.34, oy + 55.88))

    # ---- C. +-6V5: TPS61085 boost + LMR33630B inverting buck-boost ---------------------------------------
    ox, oy = box("C", "6. ±6V5 PRE-REGULATORS: TPS61085 boost U9502 (+6V5) and LMR33630B inverting converter U9509 (-6V5), "
                 "from +5V",
                 "Make +6V5 and -6V5, the raw supplies of the receivers' low-noise regulators (7); nothing else uses "
                 "them. +6V5: U9502 steps +5V up through L9502 and D9504; output set by R9508 / R9509: 1.238 V x (1 + "
                 "63.4k / 15k) = 6.47 V; R9507 + C9513 tune its control loop. -6V5: U9509 is a buck converter wired to "
                 "invert, through L9503; output set by R9511 / R9512: -1.0 V x (1 + 82k / 15k) = -6.47 V. Its ground "
                 "pins, pad, C9509 and C9520 sit on -6V5_REG, not GND (on the board too). D9506 stops -6V5 swinging "
                 "positive at power-up. L9506 + C9555 (damped by R9534 + C9556) filter its ripple.",
                 "Test: TP9503 (+6V5) and TP9504 (-6V5), LEDs D9505 / D9507. JP9505 / JP9506 (open as built) connect the rails.")
    # +6V5 boost (top row): +5V -> L2 -> SW -> D4 -> 6V5_REG
    cx, cy = ox + 55.88, oy + 40.64
    yi, ysw = oy + 27.94, oy + 35.56                                             # +5V rail, switch row
    s.part("Regulator_Switching:TPS61085DGK", "U2", cx, cy, "TPS61085DGKR", "Package_SO:VSSOP-8_3x3mm_P0.65mm")
    s.field_ov.append("U2=-12.7,15.24,-12.7,17.78")                              # below the IC
    caps_to_gnd(("C", "C11", ox + 12.7, yi, "10u 25V X7R 1206", C1206), ("C", "C12", ox + 22.86, yi, "1u 25V X7R", C0603))
    s.sym("+5V", (ox + 5.08, yi))
    s.field_ov.append("L2=-17.78,-5.08,-17.78,-2.54")                            # text left, above the IC
    l2t, l2b = v("L", "L2", cx + 12.7, yi, "10u Isat>=5A", L8040)               # bottom pin on the SW wire, a grid
    # step right of the SW pin, so the coil stays clear of the IC
    s.poly((ox + 5.08, yi), "C11.1", "C12.1", (ox + 38.1, yi), l2t)
    s.poly((ox + 38.1, yi), (None, ysw), "U2.6")                                 # IN
    s.poly("U2.3", (ox + 38.1, None), (None, ysw))                              # EN: on with +5V
    s.pwr("GND", "U2.7")                                                         # FREQ low = 650 kHz
    s.pwr("GND", "U2.4")
    s.netname("SW_P", (ox + 69.85, ysw))                                         # between L2 and D4
    d4a, d4k = h("D", "D4", ox + 76.2, ysw, "SS14", SMA)
    s.poly("U2.5", l2b, d4a)
    r8t, r8b = v("R", "R8", ox + 93.98, ysw, "63.4k 1%", R0603)
    r9t, r9b = v("R", "R9", ox + 93.98, ysw + 10.16, "15k 1%", R0603)
    s.poly(r8b, r9t)
    s.sym("GND", r9b)
    s.poly("U2.2", (ox + 78.74, None), (None, ysw + 7.62), r8b)                 # FB
    s.netname("FB_6V5", (ox + 78.74, ysw + 7.62))
    r7t, r7b = v("R", "R7", ox + 71.12, cy + 5.08, "18k 1%", R0603)              # COMP: R then C to GND
    s.poly("U2.1", r7t)
    c13a, c13b = h("C", "C13", ox + 71.12, cy + 17.78, "2.2n 50V X7R", C0603)  # below R7's value text
    s.poly(r7b, c13a)
    s.poly(c13b, (ox + 81.28, None))
    s.sym("GND", (ox + 81.28, cy + 17.78))
    c18t, c18b = v("C", "C18", ox + 35.56, cy + 7.62, "100n 50V X7R", C0603)     # soft start
    s.poly("U2.8", (ox + 35.56, None), c18t)
    s.sym("GND", c18b)
    caps_to_gnd(("C", "C15", ox + 106.68, ysw, "10u 25V X7R 1206", C1206),
                ("C", "C16", ox + 116.84, ysw, "10u 25V X7R 1206", C1206))
    j5a, j5b = jp("JP5", ox + 124.46, ysw, "+6V5")
    s.poly(d4k, r8t, "C15.1", "C16.1", j5a)
    s.netname("6V5_REG", d4k)
    r10 = led("R10", "D5", "D22", ox + 139.7, ysw, "4.7k 1%", "+6V5")
    s.poly(j5b, r10, tp("TP3", ox + 152.4, ysw, "+6V5"), flag(ox + 167.64, ysw), (ox + 175.26, ysw))
    s.sym("+6V5", (ox + 175.26, ysw))

    # -6V5 inverting buck-boost (bottom row): IC ground = -6V5_REG; SW -> L3 -> GND
    cx, cy = ox + 55.88, oy + 78.74
    yi = cy - 5.08                                                               # +5V rail at the VIN pin
    s.part("Regulator_Switching:LMR33640ADDA", "U9", cx, cy, "LMR33630BDDAR",
           "Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias")
    s.field_ov.append("U9=-35.56,-12.7,-35.56,-10.16")                           # above the input caps
    s.props["U9"] = {"Datasheet": "https://www.ti.com/lit/ds/symlink/lmr33630.pdf",   # the base symbol's are the
                     "Description": "SIMPLE SWITCHER synchronous buck regulator, 3.8-36 V in, 3 A, "  # LMR33640A's
                                    "1.4 MHz (B version), adjustable output, HSOIC-8 (DDA)"}
    caps_to_gnd(("C", "C19", ox + 12.7, yi, "10u 25V X7R 1206", C1206))         # input to GND
    c20t, c20b = v("C", "C20", ox + 22.86, yi, "10u 50V X7R 1210", C1210)       # input to the IC ground (11.5 V)
    c14t, c14b = v("C", "C14", ox + 33.02, yi, "100n 50V X7R", C0603)           # HF bypass at the pins
    s.lbl("-6V5_REG", c20b, c14b)
    s.sym("+5V", (ox + 5.08, yi))
    s.poly((ox + 5.08, yi), "C19.1", c20t, c14t, "U9.2")                         # VIN
    s.poly("U9.3", (ox + 43.18, None), (None, yi))                              # EN: on with +5V
    c9t, c9b = v("C", "C9", ox + 40.64, cy + 7.62, "1u 25V X7R", C0603)          # VCC to the IC ground
    s.poly("U9.6", (ox + 40.64, None), c9t)
    s.lbl("-6V5_REG", c9b, "U9.1")                                               # GND, pad (pin 9 stacked)
    s.nc("U9.4")                                                                 # PG unused
    c17t, c17b = v("C", "C17", ox + 73.66, cy - 12.7, "100n 50V X7R", C0603)     # BOOT
    s.field_ov.append("C17=2.54,-1.27,2.54,1.27")                               # across, clear of SW_N
    s.poly("U9.7", (ox + 68.58, None), (None, cy - 12.7), c17t)
    l3a, l3b = h("L", "L3", ox + 81.28, cy - 2.54, "4.7u Isat>=5A", L6045)
    s.field_ov.append("L3=2.54,-2.54,3.81,2.54")                                # value clear of its GND
    s.poly("U9.8", l3a)                                                          # SW
    s.poly(c17b, (None, cy - 2.54))
    s.netname("SW_N", "U9.8")
    s.poly(l3b, (ox + 91.44, None))
    s.sym("GND", (ox + 91.44, cy - 2.54))
    # divider: GND -> R11 -> FB -> R12 -> -6V5_REG; CFF C10 across R11 (DNP)
    yo = cy + 7.62                                                               # -6V5_REG output row
    r11t, r11b = v("R", "R11", ox + 101.6, cy - 10.16, "82k 1%", R0603)        # right of the FB wire,
    r12t, r12b = v("R", "R12", ox + 101.6, cy, "15k 1%", R0603)                # so their names clear it
    c10t, c10b = v("C", "C10", ox + 109.22, cy - 10.16, "47p 50V C0G DNP", C0603)
    s.dnp.append("C10")
    s.field_ov.append("C10=3.81,-1.27,3.81,1.27")               # across, right of the part: the long value stays short
    s.poly(r11t, (None, cy - 12.7), (ox + 104.14, None))
    s.poly((ox + 104.14, cy - 12.7), (ox + 109.22, None), c10t)
    s.sym("GND", (ox + 104.14, cy - 12.7))
    s.poly(c10b, r11b, r12t)
    s.poly("U9.5", (ox + 96.52, None), (None, cy), r12t)          # FB
    s.netname("FB_M6V5", (ox + 96.52, cy + 2.54), 180)
    caps_to_gnd(*[("C", ref, ox + x, yo, "10u 25V X7R 1206", C1206)
                  for ref, x in (("C21", 116.84), ("C22", 127.0), ("C53", 137.16), ("C54", 147.32))])
    # rail clamps D6, D12, D13: SS54 (5 A die, about 0.15 V at 0.1 A) rather than SS14, so they hold a dead rail
    # well inside the LDOs' 0.3 V reverse rating (sim: SS14 left 14-20 mV of margin)
    d6a, d6k = v("D", "D6", ox + 157.48, yo, "SS54", SMA)                       # clamp: anode -6V5_REG, K GND
    s.sym("GND", d6k)
    l6a, l6b = h("L", "L6", ox + 172.72, yo, "4.7u Isat>=5A", L6045)            # post filter
    s.field_ov.append("L6=-3.81,-5.08,-3.81,-2.54")                             # both above, clear of D6's text
    s.poly(r12b, "C21.1", "C22.1", "C53.1", "C54.1", flag(ox + 152.4, yo), d6a, l6a)  # flag: U9509's GND is this
    s.netname("-6V5_REG", "C21.1")
    caps_to_gnd(("C", "C55", ox + 187.96, yo, "10u 25V X7R 1206", C1206))
    yd = yo + 10.16                                                              # damping: R34 + C56 to GND
    r34a, r34b = h("R", "R34", ox + 195.58, yd, "1 1%", R0603)
    c56a, c56b = h("C", "C56", ox + 213.36, yd, "22u 25V X5R 1206", C1206)
    s.poly((ox + 195.58, yo), r34a)
    s.poly(r34b, c56a)
    s.poly(c56b, (ox + 228.6, None))                                             # GND past C9556's value
    s.sym("GND", (ox + 228.6, yd))
    j6a, j6b = jp("JP6", ox + 231.14, yo, "-6V5")
    s.poly(l6b, "C55.1", (ox + 195.58, yo), j6a)
    s.netname("-6V5_F", "C55.1")
    r13 = led("R13", "D7", "D23", ox + 246.38, yo, "4.7k 1%", "-6V5", negative=True)
    s.poly(j6b, r13, tp("TP4", ox + 259.08, yo, "-6V5"), flag(ox + 271.78, yo), (ox + 281.94, yo))
    s.sym("-6V5", (ox + 281.94, yo))
    # snubbers (DNP) on the switch nodes, joined by their labels
    for rref, cref, net, ysn in (("R29", "C47", "SW_P", oy + 30.48), ("R30", "C48", "SW_N", oy + 66.04)):
        s.poly((ox + 190.5, ysn), (ox + 195.58, ysn))
        s.netname(net, (ox + 190.5, ysn))
        # 1206 resistors (2026-12-09): with 470 pF, SW_N (11.5 V at 1.4 MHz) burns 87 mW, SW_P 15 mW
        snubber(rref, cref, (ox + 195.58, ysn), ox + 195.58, ysn, rfp=R1206)

    # ---- D. analog LDOs ------------------------------------------------------------------------
    ox, oy = box("D", "7. ±5VA: low-noise LDOs LP38798 U9503 (+5VA), TPS7A3301 U9504 (-5VA)",
                 "Make the clean ±5 V supplies of the 64 receiver op-amps (OPA1678), about 0.3 A on each rail. The "
                 "linear regulators remove the ±6V5 converters' switching ripple. +5VA = 1.2 V x (1 + 47.5k / 15k) = "
                 "5.00 V (R9532 / R9533); -5VA = -1.176 V x (1 + 715k / 220k) = -5.00 V (R9514 / R9515). R9537 / R9538 "
                 "hold U9503's enable at 3.2 V; C9526 is its charge-pump capacitor.",
                 "Test: TP9505 / TP9506, LEDs D9516 / D9517 (0.5 mA each, a steady load the LDOs do not notice); "
                 "JP9502 / JP9503 (open as built) connect the rails.")
    cx, cy = ox + 40.64, oy + 40.64
    ry = cy - 15.24
    # LP38798 (datasheet SNOSCT6F, Figure 40): IN 1-3 and OUT 10-12 stacked in the symbol
    s.field_ov.append("U3=-7.62,-12.7,-7.62,-10.16")
    s.part("aesa:LP38798", "U3", cx, cy, "LP38798SD-ADJ/NOPB",
           "Package_SON:WSON-12-1EP_4x4mm_P0.5mm_EP2.6x3mm_ThermalVias")
    caps_to_gnd(("C", "C23", ox + 10.16, ry, "10u 25V X7R 1206", C1206))
    s.sym("+6V5", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), "C23.1", (cx - 20.32, ry), (cx - 15.24, ry), "U3.1")
    # EN: 100k/100k from IN = 3.2 V, inside 1.2 V ... VIN - VDO (datasheet); a defined level instead of the
    # internal pull-up alone, so switching noise from the +-6V5 converters beside it cannot toggle the LDO
    r37t, r37b = v("R", "R37", cx - 20.32, ry, "100k 1%", R0603)
    r38t, r38b = v("R", "R38", cx - 20.32, cy, "100k 1%", R0603)
    s.poly(r37b, r38t)
    s.poly("U3.5", r38t)
    s.sym("GND", r38b)
    s.pwr("GND", "U3.7")                                                         # GND, GND(CP), exposed pad
    c26t, c26b = v("C", "C26", cx - 12.7, cy + 15.24, "10n 50V X7R", C0603)      # CP storage (low leakage)
    s.poly("U3.4", (None, cy + 15.24), c26t)
    s.sym("GND", c26b)
    caps_to_gnd(("C", "C24", cx + 30.48, ry, "10u 25V X7R 1206", C1206), ("C", "C25", cx + 40.64, ry, "10u 25V X7R 1206", C1206))
    j2a, j2b = jp("JP2", cx + 50.8, ry, "+5VA")
    s.poly("U3.11", (cx + 15.24, ry), "C24.1", "C25.1", j2a)
    s.netname("5VA_REG", "C25.1")
    # R1/R2 below the output caps' value text: R1 SET -> FB, R2 FB -> GND
    r32t, r32b = v("R", "R32", cx + 22.86, cy + 2.54, "47.5k 1%", R0603)
    r33t, r33b = v("R", "R33", cx + 22.86, cy + 12.7, "15k 1%", R0603)
    s.poly("U3.9", (cx + 22.86, None), r32t)
    s.poly(r32b, r33t)                                                           # FB node between R1 and R2
    s.poly("U3.8", (cx + 17.78, None), (None, cy + 10.16), r32b)
    s.sym("GND", r33b)
    d12k, d12a = v("D", "D12", cx + 99.06, ry, "SS54", SMA, k_top=True)          # clamp: K +5VA, anode GND
    s.field_ov.append("D12=-8.89,-0.64,-8.89,1.91")                              # text left, inside the frame
    s.sym("GND", d12a)
    r40 = led("R40", "D16", "D24", cx + 66.04, ry, "4.7k 1%", "+5VA")
    s.poly(j2b, r40, tp("TP5", cx + 78.74, ry, "+5VA"), flag(cx + 91.44, ry), d12k, (cx + 106.68, ry))
    for i, line in enumerate(textwrap.wrap(
            "D9512 / D9513 keep each rail from being pulled past GND while the other is up (start-up, power-down, an open jumper): the op-amps draw their current from rail to rail.", 36)):
        s.note(line, cx + 53.34, cy + 11.43 + 4.32 * i)        # below the +5VA LEDs' GND symbols
    s.sym("+5VA", (cx + 106.68, ry))
    cx, cy = ox + 40.64, oy + 81.28
    ry = cy - 5.08
    s.field_ov.append("U4=-7.62,-12.7,-7.62,-10.16")
    s.part("Regulator_Linear:TPS7A3301RGW", "U4", cx, cy, "TPS7A3301RGWR",
           "Package_DFN_QFN:Texas_RGW0020A_VQFN-20-1EP_5x5mm_P0.65mm_EP3.15x3.15mm_ThermalVias")
    caps_to_gnd(("C", "C27", ox + 10.16, ry, "10u 25V X7R 1206", C1206))
    s.sym("-6V5", (ox + 2.54, ry))                                                 # its name sits right of it
    s.poly((ox + 2.54, ry), "C27.1", (cx - 15.24, ry), "U4.15")
    s.poly("U4.13", (cx - 15.24, None), (None, ry))                              # EN to IN
    c28t, c28b = v("C", "C28", cx - 20.32, cy + 2.54, "100n 50V X7R", C0603)     # NR/SS: soft start 1.2 ms/nF = 120 ms
    s.sym("GND", c28b)
    s.poly("U4.14", c28t)
    s.netname("NR_M5VA", c28t)
    s.tie("GND", "U4.21", "U4.7")
    s.field_ov += ["R14=2.54,-1.27,2.54,1.27", "R15=2.54,-1.27,2.54,1.27"]  # clear of the FB label
    r14t, r14b = v("R", "R14", cx + 20.32, ry, "715k 1%", R0603)
    c29t, c29b = v("C", "C29", cx + 38.1, ry, "10n 50V C0G", C0603)
    r15t, r15b = v("R", "R15", cx + 20.32, cy + 7.62, "220k 1%", R0603)
    s.poly(r14b, r15t)
    s.sym("GND", r15b)
    caps_to_gnd(("C", "C30", cx + 53.34, ry, "22u 16V X7R 1210", C1210))
    j3a, j3b = jp("JP3", cx + 60.96, ry, "-5VA")
    s.poly("U4.1", r14t, c29t, "C30.1", j3a)
    s.poly("U4.3", r14b, c29b)                                                   # FB
    s.netname("FB_M5VA", r14b, 180)
    s.netname("-5VA_REG", "C30.1")
    d13a, d13k = v("D", "D13", cx + 96.52, ry, "SS54", SMA)                      # clamp: anode -5VA, K GND
    s.field_ov.append("D13=12.7,6.35,12.7,8.89")                                 # text below the -5VA symbol's
    s.sym("GND", d13k)
    r41 = led("R41", "D17", "D25", cx + 73.66, ry, "4.7k 1%", "-5VA", negative=True)
    s.poly(j3b, r41, tp("TP6", cx + 86.36, ry, "-5VA"), d13a, flag(cx + 99.06, ry), (cx + 109.22, ry))
    s.sym("-5VA", (cx + 109.22, ry))

    # ---- H. 3V3_MIC --------------------------------------------------------------------------------
    ox, oy = box("H", "5. 3V3_MIC: filtered +3V3 for the 8 MEMS microphones",
                 "Ferrite bead FB9501 and C9538 keep the logic noise on +3V3 out of the microphones' supply. Test: "
                 "TP9511, LED D9511. Remove FB9501 to disconnect the microphones.")
    ry = oy + 25.4
    fa, fb_ = h("FB", "FB1", ox + 10.16, ry, "600R@100MHz 0603", "Inductor_SMD:L_0603_1608Metric")
    caps_to_gnd(("C", "C38", ox + 30.48, ry, "10u 16V X5R", C0805))   # clear of D9511's name, left of that LED
    r21 = led("R21", "D11", "D28", ox + 45.72, ry, "2k 1%", "3V3_MIC")
    s.sym("+3V3", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), fa)
    s.poly(fb_, "C38.1", r21, tp("TP11", ox + 66.04, ry, "3V3_MIC"), flag(ox + 78.74, ry), (ox + 91.44, ry))
    s.sym("3V3_MIC", (ox + 91.44, ry))

    # ---- E. VDRV ----------------------------------------------------------------------------------
    ox, oy = box("E", "4. VDRV 15 V: LM2731 step-up (boost) converter U9505, VIN -> 15.4 V, for the TX drivers",
                 "Makes VDRV for the 32 gate drivers: up to 0.24 A with all 64 elements in continuous wave. U9505 switches "
                 "L9504; D9508 passes the energy to the output. Output 1.23 V x (1 + 150k / 13k) = 15.4 V (R9517 / R9518). "
                 "R9516 / R9536 start it once +5V is up, after the eFuse has started. Stopped, a boost still passes VIN through "
                 "L9504 and D9508: VDRV is near 11.6 V whenever 12 V is in, and only the J9502 shunt removes it. R9535 damps "
                 "the surge into a shorted VDRV; the eFuse then cuts it. C9550: VIN bulk at the end of its track. D9530 + "
                 "R9543 clamp VDRV near 17 V if R9517 opens (drivers' rating 20 V).",
                 "Test: 15.4 V at J9502 pin 1 (LED D9531) or TP9507 (LED D9509). Fit or pull the J9502 shunt only with power off.")
    cx, cy = ox + 45.72, oy + 45.72                                            # below the notes
    ry = cy - 12.7
    s.field_ov.append("U5=7.62,10.16,7.62,12.7")
    s.part("Regulator_Switching:LM2731XMF", "U5", cx, cy, "LM2731XMF", "Package_TO_SOT_SMD:SOT-23-5")
    caps_to_gnd(("C", "C31", ox + 10.16, ry, "10u 50V X7R 1210", C1210),
                ("CP", "C50", ox + 20.32, ry, "100u 50V", "Capacitor_SMD:CP_Elec_8x10"))   # damped VIN bulk
    # SHDN divider from 5V_REG (+5V before JP9501): R16 hangs below the EN wire, its label pointing down, clear of VIN
    r16t, r16b = v("R", "R16", cx - 25.4, cy + 2.54, "51k 1%", R0603)
    r36t, r36b = v("R", "R36", cx - 15.24, cy + 2.54, "100k 1%", R0603)         # SHDN divider: 3.4 V
    l4a, l4b = h("L", "L4", cx, ry, "10u Isat>=2A", L6045)
    s.field_ov.append("L4=3.81,-3.3,1.79,3.3")                  # value ends left of the wire down to SW (right-anchored)
    s.sym("VIN", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), "C31.1", "C50.1", (cx - 12.7, ry), l4a)
    s.lbl("5V_REG", r16b)                                                        # +5V before JP9501
    s.sym("GND", r36b)
    s.poly((cx - 12.7, ry), (None, cy - 2.54), "U5.5")                           # VIN
    s.poly(r16t, r36t, "U5.4")                                                    # EN (SHDN)
    s.netname("EN_VDRV", (cx - 20.32, cy + 2.54))
    s.sym("GND", "U5.2")
    s.poly(l4b, (None, cy - 2.54))                                                # SW: L4 down to the SW pin
    d8a, d8k = h("D", "D8", cx + 17.78, cy - 2.54, "SS14", SMA)
    s.poly("U5.1", d8a)
    s.netname("SW_VDRV", (cx + 10.16, cy - 2.54))
    snubber("R31", "C49", (cx + 12.7, cy - 2.54), cx + 12.7, cy - 17.78)             # SW_VDRV
    r17t, r17b = v("R", "R17", cx + 27.94, cy - 2.54, "150k 1%", R0603)
    c32t, c32b = v("C", "C32", cx + 40.64, cy - 2.54, "180p 50V C0G", C0603)
    r18t, r18b = v("R", "R18", cx + 27.94, cy + 10.16, "13k 1%", R0603)
    s.poly(r17b, r18t)
    s.sym("GND", r18b)
    caps_to_gnd(("C", "C33", cx + 53.34, cy - 2.54, "10u 50V X7R 1210", C1210),
                ("C", "C34", cx + 66.04, cy - 2.54, "10u 50V X7R 1210", C1210))
    # R35 damps a VDRV short: without it the VIN capacitors empty through L4 and D8 into the short, under-damped,
    # and L4's current drives VIN to -1.1 V (TPS54302 / LM2731 VIN minimum -0.3 V); with 0.47 ohm VIN stays above
    # 0 V (PSpice vd_short, 2026-11-30). One 16 mJ pulse: metal-alloy 2512. Costs 0.11 V and 27 mW at 0.24 A.
    r35a, r35b = h("R", "R35", cx + 72.39, cy - 2.54, "0.47 3W 2512 alloy", R2512)
    s.field_ov.append("R35=15.0,-5.08,15.0,-2.54")  # above the wire, ending before J9502 (rotated: right-anchored)
    s.part("Connector_Generic:Conn_01x02", "J2", cx + 91.44, cy - 2.54, "TX power (shunt)",
           "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
    s.poly(d8k, r17t, c32t, "C33.1", "C34.1", r35a)
    s.poly(r35b, "J2.1")
    s.poly("U5.3", (cx + 22.86, None), (None, cy + 5.08), r17b)                 # FB
    s.poly(c32b, (None, cy + 8.89), (cx + 27.94, None))       # C32 joins FB below R17's value text
    s.netname("FB_VDRV", (cx + 22.86, cy + 5.08), 180)
    s.netname("VDRV_REG", "C33.1")
    caps_to_gnd(("CP", "C35", cx + 86.36, cy + 10.16, "47u 50V", "Capacitor_SMD:CP_Elec_6.3x7.7"))
    r19 = led("R19", "D9", "D26", cx + 99.06, cy + 10.16, "10k 1%", "VDRV")
    s.poly("J2.2", (cx + 83.82, None), (None, cy + 10.16), "C35.1", r19, tp("TP7", cx + 116.84, cy + 10.16, "VDRV"),
           flag(cx + 139.7, cy + 10.16), (cx + 149.86, cy + 10.16))   # flag clear of D32 above it
    s.sym("VDRV", (cx + 149.86, cy + 10.16))
    # Over-voltage clamp (schematic review, 2026-12-05). The LM2731 has no over-voltage protection: if R17 or its
    # joint opens, FB falls to GND, the boost runs at full duty and VDRV climbs toward the 22 V switch rating, past
    # the UCC27524s' 20 V. D30 + R43 from VDRV_REG to FB then hold VDRV at about Vz + 1.23 V (16-18 V, PSpice
    # vd_fbopen). In normal running D30 sees 14.2 V, below its 15.3 V minimum: microamps at most. Wired, not
    # labelled: R43 to the FB node's corner, D30's cathode up between C33 and C34 to the VDRV_REG line.
    r43a, r43b = h("R", "R43", cx + 35.56, cy + 22.86, "1k 1%", R0603)
    dza, dzk = h("DZ", "D30", cx + 50.8, cy + 22.86, "BZT52C16", "Diode_SMD:D_SOD-123")
    s.field_ov.append("D30=0,-4.32,0,4.32")                                      # text clear of the body
    s.poly(r43b, dza)
    s.poly(r43a, (cx + 22.86, None), (None, cy + 5.08))
    s.poly(dzk, (cx + 59.69, None), (None, cy - 2.54))
    # VDRV_REG indicator: J9502 pin 1 stays live with the shunt off, and this shows it. Wired from the VDRV_REG
    # line before R35, over the shunt header.
    r44 = led("R44", "D31", "D32", cx + 121.92, cy - 15.24, "10k 1%", "VDRV_REG")
    s.poly((cx + 69.85, cy - 2.54), (None, cy - 20.32), (cx + 121.92, None), r44)

    # ---- F. +3V3 -----------------------------------------------------------------------------------
    ox, oy = box("F", "3. +3V3: TLV75733P linear regulator (LDO) U9506, +5V -> 3.3 V",
                 "Makes +3V3 for the logic: ADC digital I/O, clock buffers, the other logic, and the mics (through 5). "
                 "Load under 0.15 A (part rated 1 A). C9551 (100 uF) is bulk storage at the end of the long +5V track "
                 "from the buck, shared with the +3V3A regulator. Test: TP9508, LED D9510; JP9504 (open as built) connects it.")
    cx, cy = ox + 33.02, oy + 30.48
    ry = cy - 2.54
    s.field_ov.append("U6=-7.62,-10.16,-7.62,-7.62")
    s.part("Regulator_Linear:TLV75733PDBV", "U6", cx, cy, "TLV75733PDBVR", "Package_TO_SOT_SMD:SOT-23-5")
    caps_to_gnd(("CP", "C51", ox + 7.62, ry, "100u 50V", "Capacitor_SMD:CP_Elec_8x10"),    # damped +5V bulk
                ("C", "C36", ox + 17.78, ry, "10u 16V X5R", C0805))          # value clear of the EN wire
    s.sym("+5V", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), "C51.1", "C36.1", (cx - 10.16, ry), "U6.1")
    s.poly("U6.3", (cx - 10.16, None), (None, ry))                               # EN to IN
    s.nc("U6.4")
    s.sym("GND", "U6.2")
    caps_to_gnd(("C", "C37", cx + 15.24, ry, "10u 25V X7R 1206", C1206))
    j4a, j4b = jp("JP4", cx + 25.4, ry, "+3V3")
    s.poly("U6.5", "C37.1", j4a)
    s.netname("3V3_REG", "C37.1")
    r20 = led("R20", "D10", "D27", cx + 45.72, ry, "2k 1%", "+3V3")
    s.poly(j4b, r20, tp("TP8", cx + 66.04, ry, "+3V3"), flag(cx + 78.74, ry), (cx + 91.44, ry))
    s.sym("+3V3", (cx + 91.44, ry))

    # ---- I. +3V3A ----------------------------------------------------------------------------------
    ox, oy = box("I", "8. +3V3A for the ADCs: TPS7A8400A low-noise LDO U9507",
                 "Makes +3V3A, the analog supply (AVDD) of the 16 ADCs: about 0.45 A (0.8 W in U9507), 1.42 W at the "
                 "0.8 A worst case (thermal vias under its pad). Output = 0.8 V plus the pins tied to GND: 1.6 V + 0.8 V + "
                 "0.1 V = 3.3 V. C9542 sets the soft start and filters the reference; C9552 lowers the noise. Output: "
                 "47 + 10 + 10 uF as TI recommends (C9540, C9541, C9558); after DC bias about 35 uF remain, over the "
                 "25 uF it needs for stability. Test: TP9512, LED D9518; JP9507 (open as built) connects it (while open, no TX: the "
                 "ADC inputs would be driven with their supply off).")
    cx, cy = ox + 40.64, oy + 43.18
    ry = cy - 17.78                                                              # room for U7's fields above it
    # TPS7A8400A (datasheet SBVS291C): IN 15-17, OUT 1/19/20, GND 8/18/pad stacked in the symbol
    s.field_ov.append("U7=-7.62,-15.24,-7.62,-12.7")
    s.part("aesa:TPS7A8400A", "U7", cx, cy, "TPS7A8400ARGRR",
           "Package_DFN_QFN:QFN-20-1EP_3.5x3.5mm_P0.5mm_EP2x2mm_ThermalVias")
    caps_to_gnd(("C", "C39", ox + 12.7, ry, "10u 25V X7R 1206", C1206))
    s.sym("+5V", (ox + 5.08, ry))
    s.poly((ox + 5.08, ry), "C39.1", (cx - 15.24, ry), "U7.15")
    s.poly("U7.15", "U7.14")                                                     # EN to IN
    s.nc("U7.12", "U7.4")                                                        # BIAS, PG
    c42t, c42b = v("C", "C42", cx - 22.86, cy + 7.62, "1u 25V X7R", C0603)       # NR/SS: noise, soft start
    s.poly("U7.13", (cx - 22.86, None), c42t)
    s.sym("GND", c42b)
    s.nc("U7.9", "U7.7", "U7.5")                                                 # 400 mV, 200 mV, 50 mV open
    s.tie("GND", "U7.11", "U7.10", "U7.6", "U7.8")                               # 1.6 V + 0.8 V + 0.1 V, GND
    c52t, c52b = v("C", "C52", cx + 20.32, ry, "10n 50V C0G", C0603)             # C_FF: FB to OUT
    caps_to_gnd(("C", "C58", cx + 27.94, ry, "10u 25V X7R 1206", C1206),
                ("C", "C40", cx + 35.56, ry, "47u 10V X5R 1206", C1206), ("C", "C41", cx + 45.72, ry, "10u 25V X7R 1206", C1206))
    j7a, j7b = jp("JP7", cx + 53.34, ry, "+3V3A")
    s.poly("U7.1", (cx + 15.24, ry), c52t, "C58.1", "C40.1", "C41.1", j7a)
    s.poly("U7.2", "U7.1")                                                       # SNS to OUT (Kelvin on the board)
    s.poly("U7.3", (cx + 20.32, None), c52b)                                     # FB to C_FF
    s.netname("3V3A_REG", "C41.1")
    r42 = led("R42", "D18", "D29", cx + 66.04, ry, "2k 1%", "+3V3A")
    s.poly(j7b, r42, tp("TP12", cx + 76.2, ry, "+3V3A"), flag(cx + 88.9, ry), (cx + 99.06, ry))
    s.sym("+3V3A", (cx + 99.06, ry))

    # ---- N. power tree and bring-up --------------------------------------------------------------
    box("N", "POWER TREE, FIRST POWER-UP",
        "POWER TREE (sections in brackets): jack J9501 -> eFuse U9508 -> VIN (1). VIN -> buck U9501 -> +5V (2); "
        "VIN -> boost U9505 -> VDRV, TX (4). +5V -> LDO U9506 -> +3V3 (3) -> FB9501 -> 3V3_MIC (5). +5V -> U9502 / "
        "U9509 -> ±6V5 (6) -> LDOs U9503 / U9504 -> ±5VA, receivers (7). +5V -> LDO U9507 -> +3V3A, ADCs (8).",
        "FIRST POWER-UP (more: docs/power_supply_design_simulation_plan.md, section 7). The jumpers come open; solder "
        "them closed one at a time, power off:",
        "1. J9502 shunt off. 12 V, limit 1.5 A (start-up charges VIN): VIN 12 V (TP9501), TP9515 high, TP9514 1.17 V per A.",
        "2. 5.07 V on JP9501's _REG pad, then solder it closed: +5V at TP9502, LED on. Limit 2 A.",
        "3. Same (_REG pad, close, TP, LED): JP9504 +3V3, JP9507 +3V3A, JP9505 +6V5, JP9506 -6V5, JP9502 +5VA, JP9503 -5VA.",
        "4. VDRV 15.1-15.7 V at J9502 pin 1 (lower: Zener D9530 leaks). Power off, fit the shunt.",
        "5. Solder JP9901 (header sheet) closed. Ribbon: plug or unplug only with both boards off.",
        "Green LED = rail up; dark = jumper open or rail down; red = reversed.")
    for sh in sheets.values():
        sh.build()


SHEETS = {"adc": adc, "tx_group": tx_group, "en_buf": en_buf, "clk_buf": clk_buf, "mic": mic, "temp": temp,
          "iso8_tx": iso8_tx, "iso8_rx": iso8_rx, "i2c_iso": i2c_iso, "headers": headers, "power": power}

if __name__ == "__main__":
    for name in (sys.argv[1:] or SHEETS):
        SHEETS[name]()
