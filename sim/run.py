"""Run the LTspice testbenches and write a plain-language report for each one.

Every simulation goes through this script, so every run leaves a report:
  sim/reports/<name>.md + <name>.png   question, answer, why it matters, how to read the plot, numbers
  sim/reports/README.md                overview of all tests, in signal-path order

  %LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe sim\\run.py            (all)
  %LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe sim\\run.py rx_chain   (one)

Before running, the transceiver channel is exported from kicad/channel.kicad_sch (sim/gen/channel.cir),
so the channel tests always simulate the current schematic. To add a test: write sim/<name>.cir and
add an entry to SIMS with its question, explanation and checks.
"""

import datetime
import hashlib
import math
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ltraw import integrate, read_raw as _read_raw  # noqa: E402

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"
GEN = HERE / "gen"
LTSPICE = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ADI" / "LTspice" / "LTspice.exe"
KICAD_CLI = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0" / "bin" / "kicad-cli.exe"
NODE_MAP = {"GND": "0", "+5VA": "VP5A", "-5VA": "VN5A"}
SOUND = 343.0          # m/s in air
WAVELEN = SOUND / 40e3  # 8.6 mm at 40 kHz
ADC_FS = 1.414         # TLV320ADC5140 single-ended full scale, V peak (1 Vrms)
ADC_DIV = 909 / (2000 + 909)  # 2k / (1k || 10 k ADC input): RX_OUT -> ADC pin
ECHO_1M = 0.12         # V at the element terminals for a target at 1 m: CUSA-TR65 datasheet figure, kept as
                       # the reference (the CUSP-TR80 sheet gives none; it transmits 5 dB stronger)
RED, GREEN, GREY = "#d62728", "#2ca02c", "#7f7f7f"


class _CI(dict):
    """LTspice keeps the case of node names: look them up case-insensitively."""
    def __getitem__(self, k):
        if dict.__contains__(self, k):
            return dict.__getitem__(self, k)
        for kk in self:
            if kk.lower() == k.lower():
                return dict.__getitem__(self, kk)
        raise KeyError(k)


def read_raw(path):
    return _CI(_read_raw(path))


# ---- export, run, parse --------------------------------------------------------------------
def export_channel():
    """Channel circuit straight from kicad/channel.kicad_sch (parts carry Sim.* fields set by
    scripts/sch_sim.py), as sim/gen/channel.cir: /XD -> XD, GND -> 0, +5VA -> VP5A, -5VA -> VN5A."""
    GEN.mkdir(exist_ok=True)
    raw = GEN / "channel_kicad.cir"
    subprocess.run([str(KICAD_CLI), "sch", "export", "netlist", "--format", "spice", "-o", str(raw),
                    str(HERE.parent / "kicad" / "channel.kicad_sch")], check=True, capture_output=True)
    out = ["* Channel exported from kicad/channel.kicad_sch by sim/run.py: do not edit"]
    for line in raw.read_text(encoding="utf-8").splitlines():
        if line.startswith((".title", ".end")) or not line.strip():
            continue
        if line.startswith(".include"):
            out.append(line)
            continue
        tok = line.split()
        out.append(" ".join([tok[0]] + [NODE_MAP.get(x, x.lstrip("/")) for x in tok[1:]]))
    (GEN / "channel.cir").write_text("\n".join(out) + "\n", encoding="utf-8")


def run_ltspice(cir, timeout=600):
    subprocess.run([str(LTSPICE), "-b", str(cir)], cwd=HERE, timeout=timeout, check=False)
    text = cir.with_suffix(".log").read_bytes().replace(b"\x00", b"").decode("latin-1")
    if "Fatal Error" in text or "Error" in text.split("Total elapsed")[0][-400:]:
        raise RuntimeError(f"{cir.name}: {text[:400]}")
    return text


def parse_value(s):
    """'0.633' -> 0.633; '(26.97dB,168.08°)' -> (26.97, 168.08)."""
    s = s.strip()
    m = re.match(r"\(([-\d.e+]+)dB,([-\d.e+]+)", s)
    return (float(m.group(1)), float(m.group(2))) if m else float(s)


def parse_meas(text):
    """{name: [value per step]} from an LTspice log (plain and .step formats)."""
    text = text.replace(chr(13), "")  # Windows line endings in LTspice logs
    out = {}
    for line in text.splitlines():
        m = re.match(r"^(\w+): (.*)$", line)
        if not m or "=" not in m.group(2):
            continue
        when = re.search(r" AT ([-\d.e+]+)\s*$", m.group(2))  # WHEN results: the value is the AT point
        if when:
            out.setdefault(m.group(1).lower(), []).append(float(when.group(1)))
            continue
        v = re.search(r"=\s*(\([^)]*\)|[-\d.e+]+)", m.group(2))
        if v:
            out.setdefault(m.group(1).lower(), []).append(parse_value(v.group(1)))
    for block in re.finditer(r"^Measurement: (\w+)\n[^\n]*\n((?:\s+\d+\t[^\n]*\n)+)", text, re.M):
        out[block.group(1).lower()] = [parse_value(l.split("\t")[1]) for l in block.group(2).strip("\n").split("\n")]
    return out


def steps(t):
    s = [0] + [k for k in range(1, len(t)) if t[k] < t[k - 1]]
    return list(zip(s, s[1:] + [len(t)]))


def db2lin(db):
    return 10 ** (db / 20)


# ---- checks ----------------------------------------------------------------------------------
class Check:
    def __init__(self, label, value, unit, lo=None, hi=None, why=""):
        self.label, self.value, self.unit, self.lo, self.hi, self.why = label, value, unit, lo, hi, why

    @property
    def status(self):
        if self.value is None:
            return "FAIL"
        if (self.lo is not None and self.value < self.lo) or (self.hi is not None and self.value > self.hi):
            return "FAIL"
        return "pass" if (self.lo is not None or self.hi is not None) else "info"

    def limit(self):
        if self.lo is not None and self.hi is not None:
            return f"{self.lo:.3g} … {self.hi:.3g}"
        if self.lo is not None:
            return f"≥ {self.lo:.3g}"
        if self.hi is not None:
            return f"≤ {self.hi:.3g}"
        return "—"


def fmt(v):
    if v is None:
        return "—"
    a = abs(v)
    return f"{v:.3g}" if (a >= 1e-3 or a == 0) and a < 1e5 else f"{v:.3e}"


def finish(ax, xlabel=None, ylabel=None, legend=True):
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.grid(True, which="both", alpha=0.3)
    if legend:
        ax.legend(loc="best", fontsize=8)


# ---- receiver --------------------------------------------------------------------------------
def rx_chain():
    m = parse_meas(run_ltspice(HERE / "rx_chain.cir"))
    db = lambda k: m[k][0][0]  # noqa: E731
    deg = lambda k: m[k][0][1]  # noqa: E731
    g = db("r_adc")
    lin = db2lin(g)
    pk = ECHO_1M * lin
    dbfs = 20 * math.log10(pk / ADC_FS)
    checks = [
        Check("Gain from the element's echo voltage to the ADC input pin, 40 kHz", g, "dB", 14, 19,
              why=f"×{lin:.1f}: a 1 m echo (0.12 V) arrives as {pk:.2f} V peak"),
        Check("1 m echo relative to the ADC full scale (±1.41 V)", dbfs, "dBFS", -12, -3,
              why="room above it for closer, stronger echoes; the receiver itself clips at ±4.2 V = ±1.27 V here"),
        Check("Gain of the amplifier (element side of the divider), 40 kHz", db("r_out"), "dB", 25, 30),
        Check("ADC input divider at 40 kHz (2k/1k, 100 nF, 10 k input)", db("r_div"), "dB", -11.5, -9.5,
              why=f"×{db2lin(db('r_div')):.2f}"),
        Check("Phase shift of the 100 nF coupling at 40 kHz", abs(deg("r_div")), "°", hi=1.0,
              why="its 150 Hz corner is far below the band; any spread between channels is calibrated out"),
        Check("Signal lost because the receiver loads the transducer", db("r_xd"), "dB", lo=-1.0,
              why="the 2.2 nF transducer is a weak source; the receiver must not load it"),
        Check("Pass band, lower edge (−3 dB)", m["f_lo"][0] / 1e3, "kHz", 25, 35, why="rejects low-frequency noise"),
        Check("Pass band, upper edge (−3 dB)", m["f_hi"][0] / 1e3, "kHz", 45, 60,
              why="wide enough for short pings (range resolution)"),
        Check("Phase change from 39 to 41 kHz", abs(deg("r_amp39") - deg("r_amp41")), "°", hi=20,
              why="fixed per channel, removed by calibration"),
    ]
    answer = (f"A 1 m echo (0.12 V at the transducer) reaches the ADC as **{pk:.2f} V peak**, {abs(dbfs):.1f} dB below "
              f"its ±1.41 V full scale: the receiver amplifies ×{lin:.1f} ({g:.1f} dB) at 40 kHz after the 2k/1k divider and "
              f"passes {m['f_lo'][0] / 1e3:.0f}–{m['f_hi'][0] / 1e3:.0f} kHz. The ADC's own filter is digital and flat "
              f"to about 86 kHz, so nothing is lost at 40 kHz.")
    d = read_raw(HERE / "rx_chain.raw")
    f = [abs(x) for x in d["frequency"]]
    ref = d["V(xdo)"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for name, lab, col in (("V(rx_out)", "amplifier output (RX_OUT)", "tab:blue"), ("V(adc)", "at the ADC input pin", GREEN)):
        ax.semilogx(f, [20 * math.log10(abs(v / r)) for v, r in zip(d[name], ref)], label=lab, color=col)
    ax.axvspan(m["f_lo"][0], m["f_hi"][0], color=GREEN, alpha=0.08, label="pass band")
    ax.axvline(40e3, color=GREY, ls=":")
    ax.annotate(f"40 kHz: ×{lin:.1f} (+{g:.0f} dB)\n1 m echo → {pk:.2f} V ({dbfs:.0f} dBFS)", xy=(40e3, g),
                xytext=(1.5e5, g + 6), arrowprops=dict(arrowstyle="->"))
    ax.set_ylim(-40, 35)
    finish(ax, "frequency (Hz)", "signal ÷ echo at transducer (dB)")
    return checks, fig, answer


def rx_noise():
    run_ltspice(HERE / "rx_noise.cir")
    d = read_raw(HERE / "rx_noise.raw")
    f = [abs(x) for x in d["frequency"]]
    on = [abs(x) for x in d["V(onoise)"]]
    g = read_raw(HERE / "rx_chain.raw")  # gain transducer -> ADC pin, from the rx_chain run
    gf = [abs(x) for x in g["frequency"]]
    gh = [abs(a / b) for a, b in zip(g["V(adc)"], g["V(xdo)"])]

    def gain_at(fx):
        return gh[min(range(len(gf)), key=lambda i: abs(gf[i] - fx))]
    inn = [o / gain_at(fx) for o, fx in zip(on, f)]
    k = min(range(len(f)), key=lambda i: abs(f[i] - 40e3))
    band = integrate(f, [x * x for x in on], 30e3, 50e3) ** 0.5
    # TLV320ADC5140: SNR 107 dB (A-weighted, 2 Vrms differential, DRE off); single-ended 1 Vrms full scale
    # taken 6 dB worse -> about 9 uV rms in a 20 kHz band; same width as 30-50 kHz.
    adc_noise = 1.0 / db2lin(101)
    total = (band ** 2 + adc_noise ** 2) ** 0.5
    echo_adc = ECHO_1M * gain_at(40e3)
    snr = 20 * math.log10(echo_adc / math.sqrt(2) / total)
    e_min = total / gain_at(40e3) * math.sqrt(2) * db2lin(10)  # echo 10 dB above the noise, at the transducer
    checks = [
        Check("Receiver noise at the ADC input pin, 30–50 kHz", band * 1e6, "µV rms", hi=20,
              why="the FPGA's digital filter keeps only this band"),
        Check("ADC's own noise in the same band (estimate, not simulated)", adc_noise * 1e6, "µV rms",
              why="TLV320ADC5140 SNR 107 dB differential, taken 6 dB worse single-ended"),
        Check("Noise density at 40 kHz, at the ADC input pin", on[k] * 1e9, "nV/√Hz", hi=150),
        Check("Same, referred back to the transducer", inn[k] * 1e9, "nV/√Hz", hi=50,
              why="mostly the transducer's own loss resistance and the 4.7 kΩ protection resistor"),
        Check("1 m echo above the total noise (receiver + ADC)", snr, "dB", lo=60),
        Check("Weakest echo that is still 10 dB above the noise", e_min * 1e6, "µV",
              why=f"{ECHO_1M / e_min:.0f}× weaker than a 1 m echo"),
    ]
    answer = (f"In the band that matters (30–50 kHz) the receiver adds **{band * 1e6:.0f} µV rms** of noise at the ADC input, "
              f"about the same as the ADC itself (~{adc_noise * 1e6:.0f} µV). A 1 m echo is **{snr:.0f} dB** above "
              f"the total. An echo is still clearly detectable (10 dB above noise) down to about "
              f"{e_min * 1e6:.0f} µV at the transducer, {ECHO_1M / e_min:.0f}× weaker than a 1 m echo.")
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.loglog(f, [x * 1e9 for x in on], label="receiver noise at the ADC input pin", color="tab:blue")
    ax.loglog(f, [x * 1e9 for x in inn], label="same noise, referred back to the transducer", color="tab:orange")
    adc_density = adc_noise / math.sqrt(20e3)
    ax.axhline(adc_density * 1e9, color=RED, ls="--", label="ADC's own noise (estimate)")
    ax.axvspan(30e3, 50e3, color=GREEN, alpha=0.1, label="band that matters (30–50 kHz)")
    finish(ax, "frequency (Hz)", "noise (nV per √Hz)")
    return checks, fig, answer


def rx_mc():
    """200 copies of the exported channel, each R and C at a random value inside the tolerance its
    schematic Value states (1 % if given; C0G 5 %, X5R/X7R 10 % otherwise; resistors 1 %).
    LTspice's own mc() + .step misbehaves on this netlist, so the copies are generated here, 10 per run."""
    import random
    rnd = random.Random(20261020)
    sheet = (HERE.parent / "kicad" / "channel.kicad_sch").read_text(encoding="utf-8")
    tol = {}
    for blk in sheet.split("\n\t(symbol\n")[1:]:
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        val = re.search(r'\(property "Value" "([^"]*)"', blk)
        if ref and val:
            v = val.group(1)
            pct = re.search(r"([\d.]+)\s*%", v)
            tol[ref.group(1)] = (float(pct.group(1)) / 100 if pct else 0.10 if re.search("X[57]R", v)
                                 else 0.05 if "C0G" in v else 0.01)
    chan = [l for l in (GEN / "channel.cir").read_text().splitlines() if l and not l.startswith("*")]
    include = [l for l in chan if l.startswith(".include")]
    parts = [l for l in chan if not l.startswith(".")]
    keep = {"0", "VP5A", "VN5A"}
    mult = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "Meg": 1e6}

    def num(s):
        m_ = re.match(r"([\d.]+)(Meg|[pnumk])?$", s)
        return float(m_.group(1)) * mult.get(m_.group(2) or "", 1)

    n, batch = 200, 10
    head = ["* Channel Monte Carlo, written by sim/run.py from gen/channel.cir (do not edit)", *include,
            ".param ECHO_AC=1 QM=20", ".func echo(t)=0", "VP VP5A 0 5", "VN VN5A 0 -5", "XREF xdo 0 CUSP_TR80"]
    lines, m = list(head), {}
    for i in range(n):
        s = f"_{i}"
        for l in parts:
            tok = l.split()
            ref = tok[0]
            if ref[0] in "RC":
                val = num(tok[3]) * (1 + rnd.uniform(-tol.get(ref, 0.01), tol.get(ref, 0.01)))
                tok = [ref + s] + [x if x in keep else x + s for x in tok[1:3]] + [f"{val:.6g}"]
            else:
                tok = [ref + s] + [x if x in keep else x + s for x in tok[1:-1]] + [tok[-1]]
            lines.append(" ".join(tok))
        u = lambda t: 1 + rnd.uniform(-t, t)  # noqa: E731
        # ADC input network (sim/models/adc_in.lib) with its tolerances: 1 % resistors, 10 % X7R coupling cap,
        # and the ADC's 10 k input impedance, assumed +-20 % (the datasheet gives it as typical only)
        lines += [f"Rdrv_on{s} DRV_OUT{s} 0 0.4", f"Rtop{s} RX_OUT{s} DIV{s} {2e3 * u(0.01):.6g}",
                  f"Rbot{s} DIV{s} 0 {1e3 * u(0.01):.6g}", f"Ccpl{s} DIV{s} ADC{s} {100e-9 * u(0.1):.6g}",
                  f"Rin{s} ADC{s} 0 {10e3 * u(0.2):.6g}", f".meas AC g{i} FIND V(ADC{s})/V(xdo) AT 40k"]
        if (i + 1) % batch == 0:
            cir = HERE / "rx_mc.cir"
            cir.write_text("\n".join(lines + [".ac lin 1 40k 40k", ".end"]) + "\n")
            m.update(parse_meas(run_ltspice(cir, timeout=120)))
            lines = list(head)
    gains = [m[f"g{i}"][0][0] for i in range(n)]
    phases = [m[f"g{i}"][0][1] for i in range(n)]
    mean = lambda x: sum(x) / len(x)  # noqa: E731
    sd = lambda x: (sum((a - mean(x)) ** 2 for a in x) / (len(x) - 1)) ** 0.5  # noqa: E731
    mm = sd(phases) / 360 * WAVELEN * 1e3
    checks = [
        Check("Average gain at 40 kHz, element to ADC input pin", mean(gains), "dB", 15, 18.5,
              why="27 dB amplifier, then the 2k/1k divider (−10 dB)"),
        Check("Gain spread between channels (standard deviation)", sd(gains), "dB", hi=0.5),
        Check("Gain spread, best to worst channel", max(gains) - min(gains), "dB", hi=2.0),
        Check("Phase spread between channels (standard deviation)", sd(phases), "°", hi=3.0,
              why=f"= the wave arriving {mm:.2f} mm early or late; calibration removes it"),
        Check("Phase spread, best to worst channel", max(phases) - min(phases), "°", hi=12.0),
    ]
    answer = (f"With real part tolerances the 64 channels differ by **{sd(gains):.2f} dB in gain** and "
              f"**{sd(phases):.1f}° in phase** (standard deviation; {max(phases) - min(phases):.1f}° from best to worst "
              f"of 200). {sd(phases):.1f}° is like the echo arriving {mm:.2f} mm early or late, small next to the "
              f"{WAVELEN * 1e3:.1f} mm wavelength, and fixed for each channel, so a one-time calibration in the FPGA "
              f"removes it.")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2))
    a1.hist(gains, bins=25, color="tab:blue")
    a1.set_title(f"gain: spread {sd(gains):.2f} dB (std)")
    a2.hist(phases, bins=25, color="tab:orange")
    a2.set_title(f"phase: spread {sd(phases):.1f}° (std)")
    finish(a1, "gain at 40 kHz (dB)", "number of channels (of 200)", legend=False)
    finish(a2, "phase at 40 kHz (°)", None, legend=False)
    return checks, fig, answer


def rx_overload():
    """Echo amplitudes are the open-circuit peak at the element terminals (XREF in the netlist): the
    EMF scale is calibrated first, then one run per amplitude (LTspice's .step is very slow here)."""
    template = (HERE / "rx_overload.cir").read_text()

    def run(ampl, late, tag):
        cir = GEN / f"rx_overload_{tag}.cir"
        cir.write_text(template.replace("AMPL", f"{ampl:.6g}").replace("LATE", f"{late:.6g}")
                       .replace(".include gen/", ".include ")
                       .replace(".include models/", ".include ../models/"))
        return parse_meas(run_ltspice(cir, timeout=900)), cir
    cal, _ = run(0.1, 0.1, "cal")
    k_main = cal["echo_pk"][0] / 0.1   # terminal peak per volt of EMF, first echo
    k_late = cal["late_ref"][0] / 0.1
    late_v = 0.01                      # weak echo afterwards: 10 mV at the element (12x weaker than 1 m)
    cases = [(ECHO_1M, "0.12 V: object at 1 m"), (1.2, "1.2 V: 10× stronger (near object)"),
             (6.0, "6 V: 50× stronger (very near)")]
    checks, ref_late, curves = [], None, []
    expect_late = late_v * db2lin(27.0) * ADC_DIV
    for amp, lab in cases:
        m, cir = run(amp / k_main, late_v / k_late, f"{amp:g}V")
        d = read_raw(cir.with_suffix(".raw"))
        t, v, va = d["time"], d["V(rx_out)"], d["V(adc)"]
        # electronics: when does the amplifier leave saturation (output below 3.9 V of its ~4.2 V swing)?
        sat = [x for x, y in zip(t, v) if 0.1e-3 < x < 1.45e-3 and abs(y) > 3.9]
        unsat = (max(sat) - 0.35e-3) * 1e3 if sat else 0.0
        # physics: when has the transducer's own ringing faded below 50 mV at the amplifier output?
        busy = [x for x, y in zip(t, v) if 0.35e-3 < x < 1.5e-3 and abs(y) > 0.05]
        quiet = (max(busy) - 0.35e-3) * 1e3 if busy else 0.0
        still = busy and max(busy) > 1.44e-3
        if ref_late is None:
            ref_late = m["late_pk"][0]
        checks += [Check(f"{lab}: highest voltage at the ADC input", max(m["adc_pk"][0], -m["adc_min"][0]), "V", hi=ADC_FS,
                         why="inside the ADC's ±1.41 V full scale: the amplifier's ±4.2 V swing × 0.31 divider"),
                   Check(f"{lab}: amplifier back out of saturation, after the echo ends", max(unsat, 0.0), "ms",
                         hi=1.0, why="the electronics recover; 0 = never saturated"),
                   Check(f"{lab}: transducer's own ringing below 50 mV, after the echo ends", quiet, "ms",
                         why="the transducer is a resonator; "
                             + ("still faintly ringing when the next echo arrives" if still else "faded")),
                   Check(f"{lab}: the later weak echo at the ADC input", m["late_pk"][0], "V",
                         0.8 * expect_late, 1.2 * expect_late,
                         why=f"expected about {expect_late:.3f} V (10 mV × 22 × 0.31): no lasting effect")]
        curves.append((t, va, lab, quiet, max(m["adc_pk"][0], -m["adc_min"][0]), unsat, still))
    worst_sat = max(c[5] for c in curves)
    answer = (f"No. Even an echo 50× stronger than a 1 m echo stays inside the ADC's ±1.41 V full scale "
              f"(**{max(c[4] for c in curves):.2f} V** at most: the clamp diodes and the amplifier's ±5 V rails limit "
              f"the swing to ±4.2 V, and the 2k/1k divider scales it by 0.31), and the amplifier comes out of saturation at most **{worst_sat:.2f} ms** after the echo ends. "
              f"What remains is the transducer itself ringing on (it is a resonator, like a struck bell): after the "
              f"strongest echo that ringing is still faintly there when the next echo arrives 1.15 ms later, but the "
              f"weak echo still comes through at {ref_late:.3f} V every time, as expected for a 10 mV echo. A strong "
              f"echo leaves no lasting effect on the electronics.")
    fig, ax = plt.subplots(figsize=(9.5, 5))
    for (t, v, lab, *_), col in zip(curves, ("tab:blue", "tab:orange", RED)):
        ax.plot([x * 1e3 for x in t], v, lw=0.6, label=lab, color=col)
    ax.axvspan(0.1, 0.35, color=GREY, alpha=0.12)
    ax.text(0.12, 1.55, "strong echo\narrives", fontsize=8)
    ax.axvspan(1.5, 1.75, color=GREEN, alpha=0.12)
    ax.text(1.52, 1.55, "weak echo\n(10 mV)", fontsize=8)
    ax.axhline(ADC_FS, color=RED, ls="--", lw=0.8)
    ax.axhline(-ADC_FS, color=RED, ls="--", lw=0.8, label="ADC full scale ±1.41 V")
    ax.set_ylim(-1.8, 1.8)
    finish(ax, "time (ms)", "voltage at the ADC input pin (V)")
    return checks, fig, answer


# ---- transmitter -----------------------------------------------------------------------------
def tx_burst():
    template = (HERE / "tx_burst.cir").read_text()
    burst_start, burst_end = 0.1e-3, 0.1e-3 + 8 / 40e3
    checks, res, raws = [], {}, {}
    for q in (20, 40):
        cir = HERE / f"tx_burst_q{q}.cir"
        cir.write_text(re.sub(r"QM=\d+", f"QM={q}", template, count=1))
        m = parse_meas(run_ltspice(cir))
        res[q] = {k: v[0] for k, v in m.items()}
        raws[q] = read_raw(cir.with_suffix(".raw"))
    v = res[20]
    checks += [
        Check("Voltage on the transducer during the ping", v["xd_pk"], "V", 13, 15.5,
              why="15 V supply minus one diode drop"),
        Check("Peak current from the gate driver", v["i_pk"], "A", hi=1.0, why="UCC27524 is rated 5 A"),
        Check("Amplifier input during the ping, positive peak", v["lim_pk"], "V", hi=0.9,
              why="the clamp diodes keep the 15 V away from the op-amp"),
        Check("Amplifier input during the ping, negative peak", v["lim_min"], "V", lo=-0.9),
        Check("Heat in the 47 Ω drive resistor (during the ping)", v["p_rdrv"] * 1e3, "mW", hi=50, why="rated 100 mW"),
        Check("Heat in the 4.7 kΩ protection resistor (during the ping)", v["p_rlim"] * 1e3, "mW", hi=50,
              why="rated 100 mW"),
        Check("Highest voltage at the ADC input during the ping", v["adc_pk"], "V", hi=ADC_FS, why="ADC full scale ±1.41 V"),
    ]
    ready = {}
    for q in (20, 40):
        t_ready = res[q]["t_100mv"]
        ready[q] = (t_ready - burst_end, SOUND * (t_ready - burst_start) / 2)
        checks.append(Check(f"Time until the element can listen again (Q = {q})", ready[q][0] * 1e3, "ms", hi=2.5,
                            why=f"echoes from closer than {ready[q][1]:.2f} m arrive while it is still ringing"))
    answer = (f"Yes. The transducer gets **{v['xd_pk']:.1f} V** pulses, the driver peaks at {v['i_pk']:.2f} A "
              f"(rated 5 A) and the clamp keeps the amplifier input within **{v['lim_pk']:+.2f} / {v['lim_min']:+.2f} V**. "
              f"After the ping the transducer keeps ringing for a while, and its own receiver hears that: it can "
              f"hear echoes again **{ready[20][0] * 1e3:.1f}–{ready[40][0] * 1e3:.1f} ms** after the ping, so it misses "
              f"objects closer than about **{ready[20][1]:.2f}–{ready[40][1]:.2f} m**. (The two numbers bracket the "
              f"transducer's unknown Q.) In split mode other elements listen, which avoids this blind zone.")
    fig, axs = plt.subplots(3, 1, figsize=(9.5, 8.5), sharex=True)
    d = raws[20]
    t = [x * 1e3 for x in d["time"]]
    axs[0].plot(t, d["V(xd)"], lw=0.6, color="tab:blue", label="voltage on the transducer")
    axs[1].plot(t, d["V(lim)"], lw=0.6, color="tab:orange", label="amplifier input (after the clamp)")
    for q, col in ((20, "tab:green"), (40, "tab:purple")):
        dq = raws[q]
        axs[2].plot([x * 1e3 for x in dq["time"]], dq["V(rx_out)"], lw=0.6, color=col,
                    label=f"amplifier output (RX_OUT), transducer Q = {q}")
        axs[2].axvline((burst_end + ready[q][0]) * 1e3, color=col, ls="--", lw=1)
        axs[2].text((burst_end + ready[q][0]) * 1e3 + 0.03, 3.4 if q == 20 else 2.4,
                    f"ready (Q={q}): objects beyond {ready[q][1]:.2f} m", color=col, fontsize=8)
    axs[2].axhspan(-0.1, 0.1, color=GREEN, alpha=0.25, label="quiet enough to hear echoes (±0.1 V)")
    for a in axs:
        a.axvspan(burst_start * 1e3, burst_end * 1e3, color=GREY, alpha=0.15)
    axs[0].text(0.12, 15.5, "ping: 8 cycles", fontsize=8)
    axs[0].set_ylim(-2, 18)
    axs[1].set_ylim(-1, 1)
    finish(axs[0], None, "V")
    finish(axs[1], None, "V")
    finish(axs[2], "time (ms)", "V")
    return checks, fig, answer


def tx_cw():
    m = parse_meas(run_ltspice(HERE / "tx_cw.cir", timeout=1200))
    v = lambda k: m[k][0]  # noqa: E731
    i_el = v("i_vdrv")
    p_tot = i_el * 15.0
    parts = [("47 Ω drive resistor", v("p_rdrv")), ("4.7 kΩ protection resistor", v("p_rlim")),
             ("33 kΩ bleed resistor", v("p_bleed")), ("sound (transducer)", v("p_elem"))]
    rest = p_tot - sum(p for _, p in parts)
    parts.append(("driver switches, diodes", rest))
    checks = [
        Check("Supply current per transmitting element", i_el * 1e3, "mA", hi=5.0,
              why="C·V²·f alone would be 1.3 mA; see the power split below"),
        Check("Supply current with all 64 elements transmitting", i_el * 64 * 1e3, "mA", hi=900,
              why="the 15 V boost converter can deliver about 0.9 A"),
        Check("Heat in the 47 Ω drive resistor", v("p_rdrv") * 1e3, "mW", hi=50, why="rated 100 mW"),
        Check("Heat in the 4.7 kΩ protection resistor", v("p_rlim") * 1e3, "mW", hi=50, why="rated 100 mW"),
        Check("Heat in the 33 kΩ bleed resistor", v("p_bleed") * 1e3, "mW", hi=50),
        Check("Power turned into sound (model)", v("p_elem") * 1e3, "mW"),
        Check("Current through the clamp diodes (average)", v("i_clamp") * 1e3, "mA", hi=50, why="BAV99 rated 200 mA"),
        Check("Voltage swing on the transducer", v("xd_pp"), "V", 13, 16),
    ]
    answer = (f"Each transmitting element draws **{i_el * 1e3:.1f} mA** ({p_tot * 1e3:.0f} mW) from the 15 V supply; all "
              f"64 together draw **{i_el * 64 * 1e3:.0f} mA**, about a quarter of what the supply can give. No part "
              f"runs hot: the biggest single loss is the receiver's own 4.7 kΩ protection resistor at "
              f"{v('p_rlim') * 1e3:.0f} mW (rated 100 mW). Only about {v('p_elem') * 1e3:.0f} mW becomes sound.")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
    names = [n for n, _ in parts]
    vals = [p * 1e3 for _, p in parts]
    a1.barh(names, vals, color=["tab:blue", "tab:orange", "tab:grey", GREEN, "tab:purple"])
    for i, x in enumerate(vals):
        a1.text(x + 0.5, i, f"{x:.1f} mW", va="center", fontsize=8)
    a1.set_title(f"where the {p_tot * 1e3:.0f} mW per element goes")
    finish(a1, "power (mW)", None, legend=False)
    d = read_raw(HERE / "tx_cw.raw")
    t = [x * 1e3 for x in d["time"]]
    a2.plot(t, d["V(xd)"], lw=0.8, label="voltage on the transducer (V)")
    a2.plot(t, [x * 100 for x in d["I(R101)"]], lw=0.8, label="drive current × 100 (A)")
    a2.set_xlim(5.8, 5.9)
    a2.set_title("four cycles in steady state")
    finish(a2, "time (ms)", None)
    return checks, fig, answer


TXF_CASES = [  # name, label, step (s), list of (high steps, low steps) repeated
    ("ideal", "ideal 40.000 kHz (reference)", None, None),
    ("fixed62", "fixed 62 steps of 0.4 µs: 40.32 kHz", 0.4e-6, [(31, 31)]),
    ("fixed63", "fixed 63 steps of 0.4 µs: 39.68 kHz", 0.4e-6, [(31, 32)]),
    ("alt", "62 / 63 steps alternating: 40.000 kHz average", 0.4e-6, [(31, 31), (31, 32)]),
    ("s20", "20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz", 0.2e-6, [(62, 63)]),
]


def _txf_pwl(path, step, pattern, t_end=3.05e-3, t0=10e-6, edge=10e-9):
    """1-bit drive pattern as an LTspice PWL file (logic 0/1, 10 ns edges)."""
    pts, t, k = [(0.0, 0.0), (t0, 0.0)], t0, 0
    while t < t_end:
        if pattern is None:
            hi = lo = 12.5e-6
        else:
            h, l = pattern[k % len(pattern)]
            hi, lo = h * step, l * step
        pts += [(t + edge, 1.0), (t + hi, 1.0), (t + hi + edge, 0.0), (t + hi + lo, 0.0)]
        t += hi + lo
        k += 1
    path.write_text("\n".join(f"{a:.9e} {b:g}" for a, b in pts) + "\n")


def _tone(t, x, f, t1, t2):
    """Amplitude and phase of the f component of x(t) over [t1, t2] (uniformly resampled at 4 MHz)."""
    import numpy as np
    tt = np.arange(t1, t2, 0.25e-6)
    xx = np.interp(tt, t, x)
    z = 2 * np.mean(xx * np.exp(-2j * np.pi * f * tt))
    return abs(z), np.angle(z)


def _cycle_phase(t, x, f, t1, t2):
    """Phase of each cycle (one period window, sine fit) against a steady tone at f, linear trend removed, in degrees."""
    import numpy as np
    per = 1.0 / f
    ph = []
    k = 0
    while t1 + (k + 1) * per <= t2:
        sel = (t >= t1 + k * per) & (t < t1 + (k + 1) * per)
        ph.append(np.angle(np.sum(x[sel] * np.exp(-2j * np.pi * f * t[sel]))))
        k += 1
    ph = np.unwrap(np.asarray(ph))
    n = np.arange(len(ph))
    return np.degrees(ph - np.polyval(np.polyfit(n, ph, 1), n))


def _band(t, x, f_lo=20e3, f_hi=80e3):
    """x band-limited to f_lo..f_hi (uniform t), for display."""
    import numpy as np
    X = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), t[1] - t[0])
    X[(fr < f_lo) | (fr > f_hi)] = 0
    return np.fft.irfft(X, len(x))


def tx_freq():
    import numpy as np
    template = (HERE / "tx_freq.cir").read_text()
    res = {}
    for name, label, step, pat in TXF_CASES:
        _txf_pwl(GEN / f"txfreq_{name}.pwl", step, pat)
        for q in (20, 40):
            cir = HERE / f"tx_freq_{name}_q{q}.cir"
            cir.write_text(template.replace("CASE", name).replace("QM=20", f"QM={q}"))
            run_ltspice(cir, timeout=1200)
            d = read_raw(cir.with_suffix(".raw"))
            t = np.asarray(d["time"], float)
            # motional current = element current minus the current into C0 (2.0 nF, sim/models/aesa_parts.lib).
            # The C0 charging spikes last about 94 ns (47 ohm x 2 nF), shorter than any resampling grid, so integrate
            # the element current into charge on LTspice's own time points first: the motional charge
            # q_m = integral(i_el) - C0 * V(XD) is smooth, and its derivative on a 20 MHz grid is the motional current.
            t_raw = t
            iel = np.asarray(d["I(R101)"], float) - np.asarray(d["I(R102)"], float) - np.asarray(d["I(R103)"], float)
            q_el = np.concatenate([[0.0], np.cumsum(0.5 * (iel[1:] + iel[:-1]) * np.diff(t_raw))])
            q_m = q_el - 2.0e-9 * np.asarray(d["V(XD)"], float)
            t = np.arange(0.0, t_raw[-1], 0.05e-6)
            im = np.gradient(np.interp(t, t_raw, q_m), t)
            d = {"V(lg)": np.interp(t, t_raw, np.asarray(d["V(lg)"], float))}
            a40, _ = _tone(t, im, 40e3, 2e-3, 3e-3)
            f_avg = 40e3 if name in ("ideal", "alt", "s20") else (1 / (62 * 0.4e-6) if name == "fixed62" else 1 / (63 * 0.4e-6))
            a_main, _ = _tone(t, im, f_avg, 2e-3, 3e-3)
            a20, _ = _tone(t, im, 20e3, 2e-3, 3e-3)
            a60, _ = _tone(t, im, 60e3, 2e-3, 3e-3)
            # cycle-to-cycle phase: a sine fit over each period against a steady tone at the drive frequency
            ph = _cycle_phase(t, _band(t, im, 10e3, 90e3), f_avg, 2e-3, 3e-3)  # edge residue removed first
            res[(name, q)] = dict(a=a_main, a20=a20, a60=a60, jit=float(np.max(np.abs(ph))), ph=ph,
                                  t=t, im=im, lg=np.asarray(d["V(lg)"], float))
    ref = {q: res[("ideal", q)]["a"] for q in (20, 40)}
    db = lambda name, q: 20 * math.log10(res[(name, q)]["a"] / ref[q])  # noqa: E731
    checks = []
    for name, label, _, _ in TXF_CASES[1:]:
        for q in (20, 40):
            lim = dict(lo=-0.2) if name in ("alt", "s20") else {}
            checks.append(Check(f"{label}: sound vs ideal, Q = {q}", db(name, q), "dB", **lim,
                                why="motional current (the part that makes sound) at the drive frequency"))
    for name in ("alt", "s20"):
        for q in (20, 40):
            r = res[(name, q)]
            side = 20 * math.log10(max(r["a20"], r["a60"]) / r["a"])
            checks.append(Check(f"{dict((c[0], c[1]) for c in TXF_CASES)[name]}: strongest by-product (20 or 60 kHz), "
                                f"Q = {q}", side, "dBc", hi=-30,
                                why="the alternation repeats every 50 µs, so it can make 20 and 60 kHz; the transducer "
                                    "filters them"))
            checks.append(Check(f"{dict((c[0], c[1]) for c in TXF_CASES)[name]}: cycle-to-cycle phase wobble, Q = {q}",
                                r["jit"], "°", hi=5, why="zero crossings of the sound against a steady 40 kHz; "
                                                          "beam steering needs a few degrees at most"))
    # resonance tolerance (analytic BVD): how the fixed frequencies fare if the transducer is not exactly at 40 kHz
    q_bvd = 30
    fs_off = np.linspace(-1000, 1000, 201)
    def resp(fdrive, fs):  # motional admittance magnitude, normalised to resonance
        x = q_bvd * (fdrive / fs - fs / fdrive)
        return 1 / np.sqrt(1 + x ** 2)
    answer = (f"Use **alternating 62- and 63-step periods**: it gives the full 40 kHz output "
              f"({db('alt', 20):+.2f} dB at Q 20, {db('alt', 40):+.2f} dB at Q 40 against an ideal 40.000 kHz), "
              f"its 20/60 kHz by-products stay below "
              f"{max(20 * math.log10(max(res[('alt', q)]['a20'], res[('alt', q)]['a60']) / res[('alt', q)]['a']) for q in (20, 40)):.0f} dBc "
              f"and the sound's phase wobbles by at most {max(res[('alt', q)]['jit'] for q in (20, 40)):.1f}° (the ideal drive "
              f"shows {max(res[('ideal', q)]['jit'] for q in (20, 40)):.1f}°: that is the measurement's own floor). "
              f"A fixed 62- or 63-step period is 0.8 % off and costs {db('fixed62', 40):.1f} / {db('fixed63', 40):.1f} dB "
              f"at Q 40 ({db('fixed62', 20):.1f} / {db('fixed63', 20):.1f} dB at Q 20), per pass. A 20 MHz clock is as "
              f"good ({db('s20', 40):+.2f} dB) but needs the set-up time re-checked; alternation needs no hardware or "
              f"timing change. Mixing 62- and 63-step periods in other ratios can also tune the frequency anywhere "
              f"from 39.68 to 40.32 kHz, to match the transducers' measured resonance.")
    fig, axs = plt.subplots(2, 2, figsize=(11.5, 8))
    names = [c for c in TXF_CASES[1:]]
    xs = np.arange(len(names))
    for k, q in enumerate((20, 40)):
        axs[0, 0].bar(xs + (k - 0.5) * 0.38, [db(c[0], q) for c in names], 0.38, label=f"transducer Q = {q}")
    axs[0, 0].axhline(-0.2, color=GREEN, ls="--", lw=1, label="−0.2 dB limit for the exact-40 kHz options")
    axs[0, 0].set_xticks(xs)
    axs[0, 0].set_xticklabels(["fixed 62\n40.32 kHz", "fixed 63\n39.68 kHz", "62/63 alt.\n40.000 kHz", "20 MHz\n40.000 kHz"],
                              fontsize=8)
    axs[0, 0].set_title("sound at the drive frequency, against an ideal 40.000 kHz")
    finish(axs[0, 0], None, "dB")
    r = res[("alt", 40)]
    w = (r["t"] > 2.0e-3) & (r["t"] < 2.1e-3)
    axs[0, 1].plot(r["t"][w] * 1e6, r["lg"][w] * 1.0, lw=0.8, color="tab:grey", label="drive bit (0/1)")
    imb = _band(r["t"], r["im"])
    axs[0, 1].plot(r["t"][w] * 1e6, imb[w] / np.max(np.abs(imb[w])), lw=1.0, color="tab:blue",
                   label="sound (motional current, 20-80 kHz, normalised)")
    axs[0, 1].set_title("62/63 alternation, Q = 40: four cycles")
    finish(axs[0, 1], "time (µs)", None)
    for name, col in (("alt", "tab:blue"), ("s20", "tab:green"), ("fixed62", "tab:orange")):
        ph = res[(name, 40)]["ph"]
        axs[1, 0].plot(np.arange(len(ph)), ph, ".-", lw=0.7, color=col,
                       label=dict((c[0], c[1]) for c in TXF_CASES)[name])
    axs[1, 0].set_title("phase of each cycle against a steady tone (Q = 40)")
    finish(axs[1, 0], "cycle", "phase (°)")
    for fd, col, lab in ((40e3, "tab:blue", "40.000 kHz (alternation or 20 MHz)"), (1 / (62 * 0.4e-6), "tab:orange", "40.32 kHz"),
                         (1 / (63 * 0.4e-6), "tab:red", "39.68 kHz")):
        axs[1, 1].plot(fs_off, 20 * np.log10(resp(fd, 40e3 + fs_off)), color=col, label=lab)
    axs[1, 1].set_title(f"if the transducer's resonance is off 40 kHz (Q = {q_bvd}, model)")
    finish(axs[1, 1], "transducer resonance − 40 kHz (Hz)", "sound per pass (dB)")
    return checks, fig, answer


AMC_ERR = {"ideal": (0.0, 0.0), "calibrated": (0.05, 8.0), "uncalibrated": (0.15, 62.0)}  # Allevato 2023, 4.5


def array_mc():
    """Beam quality of the 8 x 8 array with real element errors, before and after calibration, and with the
    transmit delays on the FPGA's 0.4 us (or 0.2 us) grid (sim/array_beams.py)."""
    import numpy as np
    sys.path.insert(0, str(HERE))
    import array_beams as ab
    trials, steers = 150, (0, 30, 60)
    st = {}
    for name, (amp, ph) in AMC_ERR.items():
        for s in steers:
            st[(name, s, None)] = ab.monte_carlo(s, amp, ph, None, trials=1 if name == "ideal" else trials, seed=s + 7)
    for step in (0.2e-6, 0.4e-6):
        for s in steers:
            st[("calibrated", s, step)] = ab.monte_carlo(s, *AMC_ERR["calibrated"], step, trials=trials, seed=s + 7)
    p95 = lambda key, mode, col=0: float(np.percentile(st[key][mode][:, col], 95))  # noqa: E731
    med = lambda key, mode, col=0: float(np.median(st[key][mode][:, col]))  # noqa: E731
    checks = []
    for s in steers:
        checks.append(Check(f"Ideal array, steered {s}°: side lobes, receive / round trip",
                            st[("ideal", s, None)]["pe"][0, 0], "dB",
                            why=f"receive {st[('ideal', s, None)]['rx'][0, 0]:.1f} dB; beam "
                                f"{st[('ideal', s, None)]['rx'][0, 1]:.1f}° receive, "
                                f"{st[('ideal', s, None)]['pe'][0, 1]:.1f}° round trip"))
    for s in steers:
        checks.append(Check(f"Calibrated (±5 %, ±8°), steered {s}°: round-trip side lobes, worst 5 %",
                            p95(("calibrated", s, None), "pe"), "dB", hi=-20,
                            why=f"median {med(('calibrated', s, None), 'pe'):.1f} dB; one image's ghost of a bright echo"))
        checks.append(Check(f"Calibrated, steered {s}°: receive-only side lobes, worst 5 %",
                            p95(("calibrated", s, None), "rx"), "dB", hi=-10,
                            why="one-ping imaging (wide transmit, receive beams only) relies on these"))
        ideal_pull = st[("ideal", s, None)]["pe"][0, 2]
        checks.append(Check(f"Calibrated, steered {s}°: pointing error added by the element errors, worst 5 %",
                            p95(("calibrated", s, None), "pe", 2) - ideal_pull, "°", hi=0.5,
                            why=f"the ideal array already points {ideal_pull:.2f}° toward broadside (each outlet's own "
                                f"beam pulls it; fixed, so the imaging software corrects it with a table)"))
    for s in steers:
        checks.append(Check(f"Uncalibrated (±15 %, ±62°), steered {s}°: round-trip side lobes, worst 5 %",
                            p95(("uncalibrated", s, None), "pe"), "dB",
                            why=f"median {med(('uncalibrated', s, None), 'pe'):.1f} dB; receive-only worst 5 % "
                                f"{p95(('uncalibrated', s, None), 'rx'):.1f} dB"))
    for s in steers:
        d = med(("calibrated", s, 0.4e-6), "pe") - med(("calibrated", s, None), "pe")
        checks.append(Check(f"0.4 µs transmit steps, steered {s}°: change of the round-trip side lobes (median)",
                            d, "dB", hi=1.0, why="delays rounded to the 10 MHz shift clock's grid (6° of phase)"))
    gain_cal = {s: p95(("uncalibrated", s, None), "pe") - p95(("calibrated", s, None), "pe") for s in steers}
    answer = (f"Calibration matters, the 0.4 µs transmit steps do not. With Allevato's measured element spread "
              f"(±15 %, ±62°) the round-trip side lobes reach "
              f"{max(p95(('uncalibrated', s, None), 'pe') for s in steers):.1f} dB in the worst 5 % of arrays; "
              f"calibrated (±5 %, ±8°) they stay at or below "
              f"{max(p95(('calibrated', s, None), 'pe') for s in steers):.1f} dB, "
              f"{min(gain_cal.values()):.0f}–{max(gain_cal.values()):.0f} dB better, close to the ideal array's "
              f"{st[('ideal', 0, None)]['pe'][0, 0]:.1f} dB. Receive-only beams (one-ping imaging) are the weak point: "
              f"{max(p95(('uncalibrated', s, None), 'rx') for s in steers):.1f} dB uncalibrated, "
              f"{max(p95(('calibrated', s, None), 'rx') for s in steers):.1f} dB calibrated (ideal "
              f"{st[('ideal', 0, None)]['rx'][0, 0]:.1f} dB). Rounding the transmit delays to 0.4 µs changes the side "
              f"lobes by less than {max(abs(med(('calibrated', s, 0.4e-6), 'pe') - med(('calibrated', s, None), 'pe')) for s in steers) + 0.005:.2f} dB "
              f"either way (the rounding puts at most about 3° of phase on any element). "
              f"The beam is {st[('ideal', 0, None)]['rx'][0, 1]:.0f}° wide on receive and "
              f"{st[('ideal', 0, None)]['pe'][0, 1]:.0f}° on the round trip straight ahead.")
    fig, axs = plt.subplots(2, 2, figsize=(12, 8.5))
    for (amp, ph), lab, col in (((0, 0), "ideal", "black"), (AMC_ERR["calibrated"], "calibrated (one array)", "tab:green"),
                                (AMC_ERR["uncalibrated"], "uncalibrated (one array)", RED)):
        th, lv = ab.cut(30, amp, ph, seed=11)
        axs[0, 0].plot(th, lv, lw=1.0, color=col, label=lab)
    axs[0, 0].set_ylim(-40, 2)
    axs[0, 0].set_title("receive beam steered to 30°, azimuth cut")
    finish(axs[0, 0], "angle (°)", "dB re peak")
    data, labels = [], []
    for name in ("calibrated", "uncalibrated"):
        for s in steers:
            data.append(st[(name, s, None)]["pe"][:, 0])
            labels.append(f"{'cal.' if name == 'calibrated' else 'uncal.'}\n{s}°")
    axs[0, 1].boxplot(data, whis=(5, 95), showfliers=False)
    axs[0, 1].set_xticks(range(1, len(labels) + 1))
    axs[0, 1].set_xticklabels(labels, fontsize=8)
    for k, s in enumerate(steers):
        axs[0, 1].plot([k + 1, k + 4], [st[("ideal", s, None)]["pe"][0, 0]] * 2, "k_", ms=18)
    axs[0, 1].axhline(-20, color=GREEN, ls="--", lw=1, label="−20 dB limit (calibrated)")
    axs[0, 1].set_title(f"round-trip side lobes, {trials} arrays (whiskers 5–95 %)")
    finish(axs[0, 1], None, "dB")
    U, V, vis = ab.grid(201)
    rng = np.random.default_rng(3)
    u0 = math.sin(math.radians(30))
    P = ab.pattern(U, V, ab.weights(rng, *AMC_ERR["calibrated"]), ab.steer_phase(u0, 0, 0.4e-6)) * \
        ab.pattern(U, V, ab.weights(rng, *AMC_ERR["calibrated"]), ab.steer_phase(u0, 0))
    L = np.where(vis, 20 * np.log10(P / P.max() + 1e-9), np.nan)
    im = axs[1, 0].imshow(L, extent=(-1, 1, -1, 1), origin="lower", vmin=-45, vmax=0, cmap="viridis")
    fig.colorbar(im, ax=axs[1, 0], label="dB re peak")
    axs[1, 0].set_title("round trip, calibrated, steered 30°, 0.4 µs transmit steps (u = sinθ·cosφ)")
    axs[1, 0].set_xlabel("u")
    axs[1, 0].set_ylabel("v")
    for k, (step, lab) in enumerate(((None, "exact"), (0.2e-6, "0.2 µs (20 MHz)"), (0.4e-6, "0.4 µs (10 MHz)"))):
        axs[1, 1].plot(steers, [med(("calibrated", s, step), "pe") for s in steers], "o-", label=f"median, {lab}")
        axs[1, 1].plot(steers, [p95(("calibrated", s, step), "pe") for s in steers], "s--", alpha=0.6,
                       label=f"worst 5 %, {lab}")
    axs[1, 1].set_title("calibrated round-trip side lobes against the transmit step")
    finish(axs[1, 1], "steering angle (°)", "dB")
    return checks, fig, answer


def leak_budget():
    """Split / CW mode: transmit leakage (Jäger's measured waveguide crosstalk) into listening elements against the
    receiver's linear range; the guard distance it implies; the board's allowed stray coupling (sim/leakage.py)."""
    import numpy as np
    sys.path.insert(0, str(HERE))
    import leakage as lk
    db_lin = lambda v: 20 * math.log10(v / lk.V_LIN)  # noqa: E731  (dB re the receiver's linear limit)
    rms_fit = lk.fit_check()
    worst = {}
    for name, (desc, tx) in lk.CONFIGS.items():
        L = lk.leakage(tx)
        for g in (1, 2, 3, 4):
            m = lk.guard_mask(tx, g)
            worst[(name, g)] = db_lin(np.nanmax(np.where(m, L, np.nan))) if m.any() else None
    # duty that keeps a direct neighbour of one transmitter 6 dB inside the linear range
    lead1 = lk.V_TX * 10 ** (lk.coupling_db(1.0) / 20)
    need = lk.V_LIN * 10 ** (-6 / 20) / lead1
    duty_nb = math.asin(min(1.0, need)) / math.pi
    # board stray coupling allowed into another channel's LIM node (R103 4.7 k from XD, C106 100 pF to GND; looking
    # back through R103 the element's C0 is about 2 k at 40 kHz): keep it 10 dB under the acoustic leakage that a
    # listener 3 pitches away gets
    w = 2 * math.pi * 40e3
    z_lim = 1 / abs(1 / (4.7e3 + 2.0e3) + 1j * w * 100e-12)
    target = 10 ** ((lk.coupling_db(3.0) - 10) / 20) * 0.85   # referred to LIM (XD -> LIM about 0.85 at 40 kHz)
    c_lim_pf = target / (w * z_lim) * 1e12
    # split-mode pulse: after an 8-cycle ping the leakage decays with the transmitter's ring-down (time constant
    # Q / (pi f)). The listener is ready once its amplifier output (RX_OUT) is quiet below 0.1 V, the same test as
    # tx_burst; a listener driven past its linear range first needs the op-amps' 0.45 ms recovery (rx_overload).
    t_end = 8 / 40e3
    quiet = 0.1 / ((0.80 / 0.12) / ADC_DIV)        # 0.1 V at RX_OUT, referred to the element
    bz = {}
    for q in (20, 40):
        tau = q / (math.pi * 40e3)
        for g in (1, 2, 3):
            l0 = lk.V_TX * 10 ** (lk.coupling_db(float(g)) / 20)
            t_dec = tau * math.log(l0 / quiet) if l0 > quiet else 0.0
            t_rec = 0.45e-3 if l0 > lk.V_LIN else 0.0
            bz[(q, g)] = SOUND * (t_end + t_dec + t_rec) / 2
    checks = [Check("Crosstalk model against Jäger's measured matrix (RMS difference)", rms_fit, "dB", hi=3.0,
                    why="fit: −27 dB next door, −31.5 dB per decade of distance"),
              Check("Leakage on a direct neighbour of one transmitter, CW", db_lin(lead1), "dB re linear limit",
                    why=f"{lead1:.2f} V at the element against {lk.V_LIN:.2f} V where the op-amps start to clip")]
    typ = {}
    for name, (desc, tx) in lk.CONFIGS.items():
        Lp = lk.leakage(tx, coherent=False)
        m = lk.guard_mask(tx, 3)
        typ[name] = db_lin(np.nanmax(np.where(m, Lp, np.nan))) if m.any() else None
    for name, (desc, tx) in lk.CONFIGS.items():
        n3 = int(lk.guard_mask(tx, 3).sum())
        if name == "corner1":
            checks.append(Check(f"{desc} (recommended): worst listener ≥ 3 pitches away, CW", worst[(name, 3)],
                                "dB re linear limit", hi=-6.0, why=f"{n3} listeners; next door: {worst[(name, 1)]:+.1f} dB"))
        elif name == "corners4":
            checks.append(Check(f"{desc}: worst listener ≥ 3 pitches away, CW, typical (random phase)", typ[name],
                                "dB re linear limit", hi=-3.0,
                                why=f"{n3} listeners; all in phase (worst case) {worst[(name, 3)]:+.1f} dB"))
        else:
            checks.append(Check(f"{desc}: worst listener ≥ 3 pitches away, CW", worst[(name, 3)], "dB re linear limit",
                                why=f"typical {typ[name]:+.1f} dB; overloads: not for split or CW mode"))
    checks += [
        Check("Drive duty that lets a direct neighbour listen (6 dB inside the linear range)", duty_nb * 100, "%",
              why=f"the 40 kHz part scales with sin(π·duty): {20 * math.log10(math.sin(math.pi * duty_nb)):.1f} dB of "
                  f"transmit power"),
        Check("Board: allowed stray capacitance from any DRV net into another channel's LIM node", c_lim_pf, "pF",
              lo=0.3, why="keeps the board's electrical leakage 10 dB under the acoustic leakage 3 pitches away; "
                          "a layout rule for the channel blocks"),
    ]
    for q in (20, 40):
        checks.append(Check(f"Split-mode blind zone, listener 3 pitches away, Q = {q}", bz[(q, 3)], "m", hi=0.20,
                            why=f"next door: {bz[(q, 1)]:.2f} m; the transmitting element listening itself: 0.20–0.36 m "
                                f"(tx_burst)"))
    answer = (f"In split and CW mode the waveguide's crosstalk overloads the **direct neighbours** of a transmitter: "
              f"{lead1:.2f} V reaches them, {db_lin(lead1):+.0f} dB beyond the receiver's linear range "
              f"({lk.V_LIN:.2f} V at the element). Two pitches away it is marginal "
              f"({worst[('corner1', 2)]:+.0f} dB); **three or more pitches away** the leakage stays at or below "
              f"{worst[('corner1', 3)]:+.0f} dB with one corner transmitting ({int(lk.guard_mask(lk.CONFIGS['corner1'][1], 3).sum())} "
              f"listeners left); four corners give {typ['corners4']:+.0f} dB typically ({worst[('corners4', 3)]:+.0f} dB "
              f"if all leakage adds in phase), and blocks, columns or halves of transmitters overload. Rule for the "
              f"firmware: listen only with elements at least 3 pitches from every transmitter, or cut the drive duty to about "
              f"{duty_nb * 100:.0f} % to use the neighbours. Rule for the board: keep the stray capacitance from any "
              f"DRV trace into another channel's LIM node below about {c_lim_pf:.1f} pF. In split mode a listener 3 "
              f"pitches away hears an echo from {bz[(20, 3)]:.2f}–{bz[(40, 3)]:.2f} m, against 0.20–0.36 m when the "
              f"transmitting element listens itself.")
    fig, axs = plt.subplots(2, 2, figsize=(11.5, 8.5))
    r, c = np.meshgrid(range(8), range(8), indexing="ij")
    d = np.hypot(r, c)
    axs[0, 0].plot(d[d > 0], lk.JAEGER[d > 0], "o", ms=4, label="Jäger 2019, fig. 3.12 (read from the colours)")
    dd = np.linspace(1, 10, 100)
    axs[0, 0].plot(dd, lk.coupling_db(dd), color=RED, label="fit used here")
    axs[0, 0].set_title("crosstalk through a printed waveguide")
    finish(axs[0, 0], "distance (pitches)", "dB (received / drive voltage)")
    Lm = lk.leakage(lk.CONFIGS["corners4"][1])
    im = axs[0, 1].imshow(20 * np.log10(Lm / lk.V_LIN), cmap="RdYlGn_r", vmin=-30, vmax=10)
    fig.colorbar(im, ax=axs[0, 1], label="dB re linear limit")
    for rr in range(8):
        for cc in range(8):
            v = Lm[rr, cc]
            axs[0, 1].text(cc, rr, "TX" if np.isnan(v) else f"{20 * math.log10(v / lk.V_LIN):.0f}", ha="center",
                           va="center", fontsize=7)
    axs[0, 1].set_title("CW, four corners transmitting: leakage at each listener")
    axs[0, 1].set_xticks([])
    axs[0, 1].set_yticks([])
    names = list(lk.CONFIGS)
    x = np.arange(len(names))
    for k, g in enumerate((1, 2, 3, 4)):
        vals = [worst[(n, g)] if worst[(n, g)] is not None else np.nan for n in names]
        axs[1, 0].bar(x + (k - 1.5) * 0.2, vals, 0.2, label=f"listeners ≥ {g} pitch{'es' if g > 1 else ''} away")
    axs[1, 0].axhline(0, color="black", lw=1)
    axs[1, 0].axhline(-6, color=GREEN, ls="--", lw=1, label="6 dB inside the linear range")
    axs[1, 0].set_xticks(x)
    axs[1, 0].set_xticklabels(["1 corner", "4 corners", "2×2 block", "edge column", "half"], fontsize=8)
    axs[1, 0].set_title("worst listener, CW, against the guard distance")
    finish(axs[1, 0], None, "dB re linear limit")
    for q, ls in ((20, "-"), (40, "--")):
        axs[1, 1].plot([1, 2, 3], [bz[(q, g)] for g in (1, 2, 3)], "o" + ls, label=f"Q = {q}")
    axs[1, 1].axhspan(0.20, 0.36, color=GREY, alpha=0.25, label="transmitter listening itself (tx_burst)")
    axs[1, 1].set_title("split-mode blind zone (8-cycle ping)")
    finish(axs[1, 1], "listener's distance from the transmitter (pitches)", "closest echo (m)")
    return checks, fig, answer


BARKER13 = [1, 1, 1, 1, 1, -1, -1, 1, 1, -1, 1, -1, 1]
TXC_STEP = 0.4e-6          # the FPGA's transmit step (10 MHz TX_SCK, 4 bits per line)
TXC_CASES = [  # name, label, kind, parameters
    ("burst8", "8-cycle burst (today)", "burst", dict(cycles=8)),
    ("burst160", "4 ms burst (160 cycles)", "burst", dict(cycles=160)),
    ("chirp", "square chirp 38.5→41.5 kHz, 4 ms", "chirp", dict(f0=38.5e3, f1=41.5e3, T=4e-3, taper=False)),
    ("chirp_taper", "same chirp, duty-cycle taper", "chirp", dict(f0=38.5e3, f1=41.5e3, T=4e-3, taper=True)),
    ("barker12", "Barker-13, 12 cycles per chip (3.9 ms)", "barker", dict(cyc=12)),
    ("barker20", "Barker-13, 20 cycles per chip (6.5 ms)", "barker", dict(cyc=20)),
]


def _txc_bits(kind, p):
    """The 1-bit drive on the FPGA's 0.4 µs grid: high while the phase's fraction is below the duty cycle;
    a Barker '-' chip inverts the pattern (a half-period shift = 180°). Returns (bits, duration)."""
    import numpy as np
    f = 40e3
    if kind == "burst":
        T = p["cycles"] / f
    elif kind == "chirp":
        T = p["T"]
    else:
        T = 13 * p["cyc"] / f
    t = np.arange(int(round(T / TXC_STEP))) * TXC_STEP
    duty = np.full(len(t), 0.5)
    sign = np.ones(len(t))
    if kind == "chirp":
        k = (p["f1"] - p["f0"]) / T
        ph = p["f0"] * t + 0.5 * k * t ** 2
        if p["taper"]:            # Tukey window (25 % cosine ends) made with the duty cycle: 40 kHz part ~ sin(pi d)
            a = 0.25
            w = np.ones(len(t))
            edge = t < a * T / 2
            w[edge] = 0.5 * (1 - np.cos(2 * math.pi * t[edge] / (a * T)))
            edge = t > T - a * T / 2
            w[edge] = 0.5 * (1 - np.cos(2 * math.pi * (T - t[edge]) / (a * T)))
            duty = np.arcsin(np.clip(w, 0, 1)) / math.pi
    else:
        ph = f * t
        if kind == "barker":
            sign = np.array(BARKER13)[np.minimum((t * f / p["cyc"]).astype(int), 12)]
    bits = (np.mod(ph, 1.0) < duty).astype(int)
    bits = np.where(sign < 0, 1 - bits, bits)
    return bits, T


def _txc_pwl(path, bits, t0=10e-6, edge=10e-9):
    pts, prev = [(0.0, 0.0)], 0
    for k, b in enumerate(bits):
        if b != prev:
            tk = t0 + k * TXC_STEP
            pts += [(tk, float(prev)), (tk + edge, float(b))]
            prev = b
    tk = t0 + len(bits) * TXC_STEP
    if prev:
        pts += [(tk, 1.0), (tk + edge, 0.0)]
    path.write_text("\n".join(f"{a:.9e} {b:g}" for a, b in pts) + "\n")


def tx_codes():
    """Burst, square chirps and Barker codes: transmit and receive on the channel, then a matched filter."""
    import numpy as np
    sys.path.insert(0, str(HERE))
    import imaging as im
    FS = im.FS
    K_ECHO = 2.0                 # V of echo in the listener's motional branch per A of the sender's motional current
    T_E0 = 0.2e-3                # echo start in the receive run
    NOISE_ADC = 13.5e-6          # V rms at the ADC pin in 30-50 kHz (receiver 10 uV + ADC 9 uV, rx_noise)
    V_MOVE = 1.0                 # m/s toward the panel (walking pace) for the motion check
    rng = np.random.default_rng(7)
    nz = rng.standard_normal(int(FS))           # 1 s of noise, band-limited to 30-50 kHz
    Z = np.fft.rfft(nz)
    fr = np.fft.rfftfreq(len(nz), 1 / FS)
    Z[(fr < 30e3) | (fr > 50e3)] = 0
    nz = np.fft.irfft(Z, len(nz))
    nz *= NOISE_ADC / nz.std()
    tn = np.arange(len(nz)) / FS
    nzb = im.baseband(nz[None, :], tn)[0]
    tx_tmpl, rx_tmpl = (HERE / "tx_code.cir").read_text(), (HERE / "rx_code.cir").read_text()
    res = {}
    for name, label, kind, p in TXC_CASES:
        bits, T = _txc_bits(kind, p)
        _txc_pwl(GEN / f"code_{name}.pwl", bits)
        for q in (20, 40):
            tag = f"{name}_q{q}"
            cir = HERE / f"tx_code_{tag}.cir"
            cir.write_text(tx_tmpl.replace("CASE", name).replace("QM=20", f"QM={q}")
                           .replace("TSTOP", f"{T + 2.5e-3:.6g}"))
            run_ltspice(cir, timeout=3600)
            d = read_raw(cir.with_suffix(".raw"))
            t_raw = np.asarray(d["time"], float)
            iel = np.asarray(d["I(R101)"], float) - np.asarray(d["I(R102)"], float) - np.asarray(d["I(R103)"], float)
            q_el = np.concatenate([[0.0], np.cumsum(0.5 * (iel[1:] + iel[:-1]) * np.diff(t_raw))])
            q_m = q_el - 2.0e-9 * np.asarray(d["V(XD)"], float)
            t = np.arange(0.0, t_raw[-1], 0.05e-6)
            imot = np.gradient(np.interp(t, t_raw, q_m), t)
            # square-wave by-products: power above the band (90-210 kHz: 3rd and 5th harmonics) against 30-50 kHz
            S = np.abs(np.fft.rfft(imot)) ** 2
            fq = np.fft.rfftfreq(len(imot), t[1] - t[0])
            hdb = 10 * math.log10(S[(fq > 90e3) & (fq < 210e3)].sum() / S[(fq > 30e3) & (fq < 50e3)].sum())
            # echo: the sender's motional current (after a 2-sample-per-us smoothing) into the listener
            te = np.arange(0.0, t[-1], 0.2e-6)
            ie = np.interp(te, t, imot)
            pts = np.column_stack([te + T_E0, K_ECHO * ie])
            (GEN / f"code_{tag}_echo.pwl").write_text("0 0\n" + "\n".join(f"{a:.9e} {b:.6e}" for a, b in pts) + "\n")
            rcir = HERE / f"rx_code_{tag}.cir"
            rcir.write_text(rx_tmpl.replace("CASE", tag).replace("QM=20", f"QM={q}")
                            .replace("TSTOP", f"{T_E0 + t[-1] + 3e-3:.6g}"))
            run_ltspice(rcir, timeout=3600)
            r = read_raw(rcir.with_suffix(".raw"))
            tr = np.asarray(r["time"], float)
            # the ADC: its decimation filter is flat to about 86 kHz; resample V(ADC) at 192 kSPS
            tf = np.arange(0.0, tr[-1], 1e-6)
            vf = np.interp(tf, tr, np.asarray(r["V(ADC)"], float))
            Vf = np.fft.rfft(vf)
            Vf[np.fft.rfftfreq(len(vf), 1e-6) > 86e3] = 0
            vf = np.fft.irfft(Vf, len(vf))
            ts = np.arange(0.0, tf[-1], 1 / FS)
            x = np.interp(ts, tf, vf)
            xb = im.baseband(x[None, :], ts)[0]
            # replica: the noise-free echo as recorded (what a calibration on a flat reflector gives)
            a = np.abs(xb)
            on = np.where(a > 1e-3 * a.max())[0]
            rep = xb[on[0]:on[-1] + 1]
            mf = lambda s: np.convolve(s, np.conj(rep[::-1]), mode="full")   # noqa: E731
            y = mf(xb)
            ya = np.abs(y)
            k0 = int(np.argmax(ya))
            # noise through the same filter: complex rms
            yn = mf(nzb[:200000])
            yn = yn[len(rep):-len(rep)]
            snr = 20 * math.log10(ya[k0] / np.sqrt(np.mean(np.abs(yn) ** 2)))
            # main lobe: down to the first minimum each side; side lobes beyond it
            lo = k0
            while lo > 0 and ya[lo - 1] < ya[lo]:
                lo -= 1
            hi = k0
            while hi < len(ya) - 1 and ya[hi + 1] < ya[hi]:
                hi += 1
            side = np.concatenate([ya[:lo], ya[hi + 1:]])
            psl = 20 * math.log10(side.max() / ya[k0]) if len(side) else -99.0
            half = np.where(ya >= ya[k0] / 2)[0]
            half = half[(half >= lo) & (half <= hi)]
            res_cm = (half[-1] - half[0]) / FS * SOUND / 2 * 100
            # motion: the echo of a target closing at V_MOVE is time-compressed by (1 + 2v/c)
            s = 1 + 2 * V_MOVE / SOUND
            t_on = ts[on[0]]
            xd = np.interp(t_on + (ts - t_on) * s, ts, x, left=0, right=0)
            yd = np.abs(mf(im.baseband(xd[None, :], ts)[0]))
            kd = int(np.argmax(yd))
            # range shift beyond the true change of the echo's start (none here: the compression is about its start)
            res[(name, q)] = dict(T=T, hdb=hdb, snr=snr, psl=psl, res=res_cm, ya=ya, k0=k0,
                                  dloss=20 * math.log10(yd[kd] / ya[k0]),
                                  dshift=(kd - k0) / FS * SOUND / 2 * 100, bits=bits, imot=imot, t=t)
    checks = []
    ref = {q: res[("burst8", q)]["snr"] for q in (20, 40)}
    for name, label, kind, p in TXC_CASES:
        for q in (20, 40):
            r = res[(name, q)]
            pre = f"{label}, Q {q}"
            checks.append(Check(f"{pre}: square-wave by-products (90–210 kHz) in the sound", r["hdb"], "dBc", hi=-30.0,
                                why="the transducer's resonance removes the square wave's 3rd and 5th harmonics"))
            if name != "burst8":
                checks.append(Check(f"{pre}: signal-to-noise after the matched filter, against the 8-cycle burst",
                                    r["snr"] - ref[q], "dB", why=f"same peak drive; transmit lasts {r['T'] * 1e3:.1f} ms"))
            checks.append(Check(f"{pre}: range resolution (matched-filter peak, −6 dB width)", r["res"], "cm",
                                why="c × width / 2"))
            checks.append(Check(f"{pre}: highest range side lobe", max(r["psl"], -60.0), "dB",
                                why="outside the main lobe" if r["psl"] > -60 else
                                "none: the compressed echo falls smoothly (shown as −60 dB)"))
            checks.append(Check(f"{pre}: target closing at 1 m/s: peak lost / range error", r["dloss"], "dB",
                                why=f"range error {r['dshift']:+.1f} cm (233 Hz Doppler shift)"))
    g = lambda n, q: res[(n, q)]["snr"] - ref[q]  # noqa: E731
    answer = (f"**Square drives are fine:** in every case the square wave's harmonics reach the sound at "
              f"{max(r['hdb'] for r in res.values()):.0f} dBc or less; what the transducer sends is a clean 40 kHz "
              f"waveform. **The matched filter works** with every waveform. Against today's 8-cycle burst (same "
              f"drive voltage, matched filter on both) it gains: 4 ms burst {g('burst160', 20):+.1f} / "
              f"{g('burst160', 40):+.1f} dB (Q 20 / 40) but blurs the range to {res[('burst160', 20)]['res']:.0f} cm; "
              f"tapered chirp {g('chirp_taper', 20):+.1f} / {g('chirp_taper', 40):+.1f} dB at "
              f"{res[('chirp_taper', 20)]['res']:.0f} / {res[('chirp_taper', 40)]['res']:.0f} cm (burst: "
              f"{res[('burst8', 20)]['res']:.0f} / {res[('burst8', 40)]['res']:.0f} cm), side lobes "
              f"{res[('chirp_taper', 20)]['psl']:.0f} / {res[('chirp_taper', 40)]['psl']:.0f} dB; Barker-13 at 12 "
              f"cycles per chip {g('barker12', 20):+.1f} / {g('barker12', 40):+.1f} dB at "
              f"{res[('barker12', 20)]['res']:.0f} / {res[('barker12', 40)]['res']:.0f} cm, side lobes "
              f"{res[('barker12', 20)]['psl']:.0f} / {res[('barker12', 40)]['psl']:.0f} dB. A target closing at "
              f"1 m/s moves the chirp's peak by {res[('chirp_taper', 20)]['dshift']:+.0f} cm and the Barker code's by "
              f"{res[('barker12', 20)]['dshift']:+.0f} cm, losing {res[('chirp_taper', 20)]['dloss']:.1f} / "
              f"{res[('barker12', 20)]['dloss']:.1f} dB.")
    fig, axs = plt.subplots(2, 2, figsize=(12, 9))
    show = ["burst8", "burst160", "chirp_taper", "barker12"]
    labels = {n: l for n, l, _, _ in TXC_CASES}
    for n in show:
        r = res[(n, 40)]
        kk = np.arange(len(r["ya"])) - r["k0"]
        sel = np.abs(kk) < 0.012 * FS
        axs[0, 0].plot(kk[sel] / FS * SOUND / 2 * 100, 20 * np.log10(r["ya"][sel] / r["ya"][r["k0"]] + 1e-9),
                       label=labels[n])
    axs[0, 0].set_ylim(-60, 3)
    axs[0, 0].set_xlim(-100, 100)
    axs[0, 0].set_title("matched-filter output, Q 40 (each to its own peak)")
    finish(axs[0, 0], "range from the target (cm)", "dB")
    names = [n for n, _, _, _ in TXC_CASES]
    xx = np.arange(len(names))
    for j, q in enumerate((20, 40)):
        axs[0, 1].bar(xx + (j - 0.5) * 0.38, [res[(n, q)]["snr"] - ref[q] for n in names], 0.38, label=f"Q {q}")
    axs[0, 1].set_xticks(xx)
    axs[0, 1].set_xticklabels([n.replace("_", "\n") for n in names], fontsize=8)
    axs[0, 1].set_title("signal-to-noise gain over the 8-cycle burst")
    finish(axs[0, 1], None, "dB")
    for j, q in enumerate((20, 40)):
        axs[1, 0].bar(xx + (j - 0.5) * 0.38, [res[(n, q)]["res"] for n in names], 0.38, label=f"Q {q}")
    axs[1, 0].set_xticks(xx)
    axs[1, 0].set_xticklabels([n.replace("_", "\n") for n in names], fontsize=8)
    axs[1, 0].set_title("range resolution (−6 dB width of the compressed echo)")
    finish(axs[1, 0], None, "cm")
    for n, t_a, txt in (("chirp_taper", 0.0, "tapered chirp, its first 0.3 ms"),
                        ("barker12", 1.35e-3, "Barker-13, 1.35–1.65 ms: the + → − chip boundary at 1.5 ms")):
        r = res[(n, 20)]
        tt = np.arange(len(r["bits"])) * TXC_STEP
        sel = (tt >= t_a) & (tt < t_a + 0.3e-3)
        off = 0 if n == "chirp_taper" else 1.5
        axs[1, 1].step((tt[sel] - t_a) * 1e3, r["bits"][sel] + off, where="post", lw=0.7, label=txt)
    axs[1, 1].set_title("what the FPGA sends (1-bit, 0.4 µs grid)")
    finish(axs[1, 1], "time in the window (ms)", "bit (offset)")
    return checks, fig, answer


IMG_SINGLE = [("5 cm ball at 2 m, straight ahead", (2.0, 0.0, -32.0, 40)),
              ("person at 4 m, 30° to the side", (4.0, 30.0, -6.0, 40)),
              ("5 cm ball at 6 m, 30° to the other side", (6.0, -30.0, -32.0, 40))]


def imaging():
    """End-to-end: targets -> ADC samples -> delay-and-sum images, both imaging modes (sim/imaging.py)."""
    import numpy as np
    sys.path.insert(0, str(HERE))
    import imaging as im
    import leakage as lk
    rng = np.random.default_rng(2026)
    rx = im.listeners(3)
    rg = np.arange(0.3, 6.5, 0.01)
    az = np.arange(-60, 60.5, 0.5)
    t_max = 0.040
    err_rx, err_tx = im.element_errors(rng), im.element_errors(rng)

    def peak(I, r0, a0, azs):
        sel = (np.abs(rg[:, None] - r0) < 0.3) & (np.abs(azs[None, :] - a0) < 8)
        k = np.unravel_index(np.argmax(np.where(sel, I, 0)), I.shape)
        nf = np.sqrt(np.mean(I[(rg > 3.0) & (rg < 3.6)] ** 2)) if r0 > 3.7 or r0 < 2.9 else \
            np.sqrt(np.mean(I[(rg > 5.0) & (rg < 5.6)] ** 2))
        return rg[k[0]], azs[k[1]], 20 * math.log10(I[k] / nf)

    def sla_image(targets, dirs):
        cols = []
        for d in dirs:
            t, x, tpk = im.record_sla(targets, t_max, rng, err_tx, err_rx, d)
            cols.append(im.column_sla(t, x, tpk, d, rg))
        return np.array(cols).T

    acc = {}
    for label, tg in IMG_SINGLE:
        t, x, tpk = im.record_mla([tg], t_max, rng, err_rx, leak_db=lk.coupling_db)
        acc[("mla", label)] = peak(im.image_mla(t, x, tpk, rx, az, rg), tg[0], tg[1], az)
        dirs = np.arange(tg[1] - 12, tg[1] + 12.5, 0.5)
        acc[("sla", label)] = peak(sla_image([tg], dirs), tg[0], tg[1], dirs)
    res2, res_all = {}, {}
    phases = np.arange(0, 360, 45)        # relative phase of the two echoes (set by shifting one ball by <= 2 mm)
    for sep in (10.0, 14.0, 20.0):
        dips = {"mla": [], "sla": []}
        for phd in phases:
            dr = phd / 360 * (SOUND / 40e3) / 2
            pair = [(2.0, -sep / 2, -32.0, 40), (2.0 + dr, sep / 2, -32.0, 40)]
            t, x, tpk = im.record_mla(pair, t_max, rng, err_rx, leak_db=lk.coupling_db)
            Im = im.image_mla(t, x, tpk, rx, az, rg)
            dirs = np.arange(-25, 25.5, 0.5)
            Is = sla_image(pair, dirs)
            for mode, I, azs in (("mla", Im, az), ("sla", Is, dirs)):
                k = np.argmin(np.abs(rg - 2.0))
                row = I[k - 3:k + 4].max(axis=0)
                a1, a2 = np.argmin(np.abs(azs + sep / 2)), np.argmin(np.abs(azs - sep / 2))
                pk1, pk2 = row[max(a1 - 6, 0):a1 + 7].max(), row[a2 - 6:a2 + 7].max()
                dips[mode].append(min(20 * math.log10(min(pk1, pk2) / row[a1:a2 + 1].min()), 40.0))
        for mode in ("mla", "sla"):
            d = np.array(dips[mode])
            res2[(mode, sep)] = float(np.median(d))
            res_all[(mode, sep)] = (int(np.sum(d >= 3.0)), len(d), float(d.min()))
    scene = [(2.0, -7.0, -32.0, 40), (2.0, 7.0, -32.0, 40), (4.0, 30.0, -6.0, 40), (6.0, -30.0, -32.0, 40)]
    t, x, tpk = im.record_mla(scene, t_max, rng, err_rx, leak_db=lk.coupling_db)
    Im_scene = im.image_mla(t, x, tpk, rx, az, rg)
    dirs_full = np.arange(-60, 61, 1.0)
    Is_scene = sla_image(scene, dirs_full)
    t_ping = 2 * 6.5 / SOUND
    checks = []
    for mode, name in (("mla", "one ping"), ("sla", "line by line")):
        for label, tg in IMG_SINGLE:
            r, a, snr = acc[(mode, label)]
            checks.append(Check(f"{name}: {label}: angle error", abs(a - tg[1]), "°", hi=1.0,
                                why=f"found at {a:+.1f}°, {r:.2f} m; image step 0.5°"))
            checks.append(Check(f"{name}: {label}: range error", round(abs(r - tg[0]) * 100, 2), "cm", hi=2.0,
                                why="range step 1 cm"))
            checks.append(Check(f"{name}: {label}: echo above the image's noise", snr, "dB",
                                hi=None, lo=10.0 if "6 m" in label else None,
                                why="peak against the RMS of an empty stretch of the same image"))
    for sep in (10.0, 14.0, 20.0):
        for mode, name in (("mla", "one ping"), ("sla", "line by line")):
            ok, n, worst = res_all[(mode, sep)]
            checks.append(Check(f"Two 5 cm balls at 2 m, {sep:.0f}° apart, {name}: median dip between them",
                                res2[(mode, sep)], "dB", lo=3.0 if (mode == "sla" and sep >= 14) else None,
                                why=f"over {n} phase relations of the two echoes; seen as two (dip ≥ 3 dB) in {ok} "
                                    f"of {n}; worst (echoes in phase) {worst:.1f} dB"))
    checks += [Check("Frame time, one ping (range 6.5 m)", t_ping * 1e3, "ms", why=f"{1 / t_ping:.0f} frames/s, "
                     "2D or 3D alike"),
               Check("Frame time, line by line, one 121-direction slice", 121 * t_ping, "s",
                     why=f"a full 3D scan (121 × 121 directions) would take {121 * 121 * t_ping / 60:.0f} min")]
    sm, ss = acc[("mla", IMG_SINGLE[2][0])][2], acc[("sla", IMG_SINGLE[2][0])][2]
    answer = (f"The chain works end to end: from simulated ADC samples (noise, calibrated element errors, transmit "
              f"leakage, 24-bit quantisation) both imaging modes put isolated targets within "
              f"{max(abs(acc[(m, l)][1] - tg[1]) for m in ('mla', 'sla') for l, tg in IMG_SINGLE):.1f}° and "
              f"{max(abs(acc[(m, l)][0] - tg[0]) for m in ('mla', 'sla') for l, tg in IMG_SINGLE) * 100:.0f} cm of where they "
              f"are. **One ping** (one corner element transmitting, 55 listening) makes a whole frame in "
              f"{t_ping * 1e3:.0f} ms ({1 / t_ping:.0f} frames/s) and still sees a 5 cm ball at 6 m {sm:.0f} dB above "
              f"the noise, and separates two balls 14° apart in {res_all[('mla', 14.0)][0]} of {res_all[('mla', 14.0)][1]} phase relations "
              f"of their echoes. **Line by line** (64 transmitting a beam per direction) sees the same ball {ss:.0f} dB "
              f"above the noise and separates the pair in {res_all[('sla', 14.0)][0]} of {res_all[('sla', 14.0)][1]} "
              f"(median dip {res2[('sla', 14.0)]:.1f} dB against {res2[('mla', 14.0)]:.1f} dB). Two echoes that arrive "
              f"exactly in phase merge in both modes at these spacings: that is physics, not the processing. Line by line needs {121 * t_ping:.1f} s per 121-direction slice. So: "
              f"one ping for live 3D, line by line for detail in a chosen direction. The processing here "
              f"(baseband, delay, sum) is the model for the FPGA design.")
    fig, axs = plt.subplots(2, 2, figsize=(12, 9))
    for ax, I, azs, title in ((axs[0, 0], Im_scene, az, "one ping (corner transmits, 55 listen)"),
                              (axs[0, 1], Is_scene, dirs_full, "line by line (121 pings)")):
        A, R = np.meshgrid(np.radians(azs), rg)
        G = I * (rg ** 2 * 10 ** (2 * im.AIR_DB_M * rg / 20))[:, None]     # time-gain: undo spreading and air loss
        L = 20 * np.log10(G / G.max() + 1e-12)
        pc = ax.pcolormesh(R * np.sin(A), R * np.cos(A), L, vmin=-50, vmax=0, shading="auto", cmap="magma")
        for (r, a, _, _) in scene:
            ax.plot(r * math.sin(math.radians(a)), r * math.cos(math.radians(a)), "c+", ms=10)
        ax.set_aspect("equal")
        ax.set_title(title + "; + = true targets")
        fig.colorbar(pc, ax=ax, label="dB re brightest, range-compensated")
        finish(ax, "across (m)", "ahead (m)", legend=False)
    for mode, col in (("mla", "tab:blue"), ("sla", "tab:orange")):
        axs[1, 0].plot([10, 14, 20], [res2[(mode, s)] for s in (10.0, 14.0, 20.0)], "o-", color=col,
                       label="one ping" if mode == "mla" else "line by line")
    axs[1, 0].axhline(3, color=GREEN, ls="--", lw=1, label="3 dB: seen as two")
    axs[1, 0].set_title("two 5 cm balls at 2 m: median dip over 8 echo phases")
    finish(axs[1, 0], "separation (°)", "dB")
    for mode, col, I, azs in (("one ping", "tab:blue", Im_scene, az), ("line by line", "tab:orange", Is_scene, dirs_full)):
        k = np.argmin(np.abs(rg - 2.0))
        row = I[k - 3:k + 4].max(axis=0)
        axs[1, 1].plot(azs, 20 * np.log10(row / row.max()), color=col, label=mode)
    for a in (-7, 7):
        axs[1, 1].axvline(a, color=GREY, ls=":")
    axs[1, 1].set_xlim(-40, 40)
    axs[1, 1].set_ylim(-40, 2)
    axs[1, 1].set_title("scene, cut at 2 m: the two balls at ±7°")
    finish(axs[1, 1], "angle (°)", "dB re peak")
    return checks, fig, answer


# ---- supplies and clocks -----------------------------------------------------------------------
def mic_supply():
    m = parse_meas(run_ltspice(HERE / "mic_supply.cir"))
    db = lambda k: m[k][0][0]  # noqa: E731
    checks = [
        Check("Noise at the mic clock frequency (3.07 MHz) let through", db("h_3m"), "dB", hi=-40,
              why=f"cut to 1/{db2lin(-db('h_3m')):.0f}"),
        Check("Noise at 100 MHz let through", db("h_100m"), "dB", hi=-40),
        Check("Resonance peak of the ferrite + 10 µF", m["h_pk"][0][0], "dB", hi=3.0,
              why="a big peak would amplify noise in the mics' ultrasonic band"),
        Check("Resonance frequency", m["f_pk"][0] / 1e3, "kHz"),
        Check("Low-frequency noise let through at 40 kHz", db("h_40k"), "dB",
              why="not filtered here; the microphone's own supply rejection handles it"),
    ]
    answer = (f"Yes. Digital noise at the microphones' clock frequency (3 MHz) is cut by **{-db('h_3m'):.0f} dB** "
              f"(to 1/{db2lin(-db('h_3m')):.0f}), and the filter's resonance near {m['f_pk'][0] / 1e3:.0f} kHz peaks by "
              f"only {m['h_pk'][0][0]:.1f} dB, so it does not amplify noise in the ultrasonic band.")
    d = read_raw(HERE / "mic_supply.raw")
    f = [abs(x) for x in d["frequency"]]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.semilogx(f, [20 * math.log10(abs(x)) for x in d["V(out)"]], label="noise on +3V3 → noise at the mics")
    ax.axvline(3.072e6, color=GREY, ls=":")
    ax.annotate(f"mic clock 3 MHz: {db('h_3m'):.0f} dB", xy=(3.072e6, db("h_3m")), xytext=(2e5, -50),
                arrowprops=dict(arrowstyle="->"))
    ax.annotate(f"resonance: +{m['h_pk'][0][0]:.1f} dB only", xy=(m["f_pk"][0], m["h_pk"][0][0]), xytext=(2e3, -20),
                arrowprops=dict(arrowstyle="->"))
    finish(ax, "frequency (Hz)", "fraction let through (dB)")
    return checks, fig, answer


def clock_steps(name, labels, node):
    run_ltspice(HERE / f"{name}.cir")
    d = read_raw(HERE / f"{name}.raw")
    t = d["time"]
    rows = []
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for (i0, i1), lab in zip(steps(t), labels):
        w = [d[node][k] for k in range(i0, i1) if t[k] > 100e-9]
        cr, st = 0, None
        for k in range(i0, i1):
            if t[k] < 100e-9:
                continue
            x = d[node][k]
            st = x > 1.65 if st is None else st
            if (x > 1.75 and not st) or (x < 1.55 and st):
                st, cr = not st, cr + 1
        rows.append((lab, max(w), min(w), cr))
        ax.plot([x * 1e9 for x in t[i0:i1]], d[node][i0:i1], lw=0.9, label=lab)
    ax.axhline(1.65, color=GREY, ls=":", label="switching point (1.65 V)")
    ax.axhspan(3.6, 5, color=RED, alpha=0.1)
    ax.axhspan(-1.5, -0.3, color=RED, alpha=0.1, label="outside the safe range")
    ax.set_ylim(-1.3, 4.6)
    ax.set_xlim(0, 160)
    finish(ax, "time (ns)", "clock voltage (V)")
    return rows, fig


def clock_si():
    rows, fig = clock_steps("clock_si", ["without series resistor", "with 47 Ω series resistor (design)"], "V(l4)")
    _, vmax, vmin, cr = rows[1]
    checks = [Check("Overshoot at the farthest chip, with 47 Ω", vmax, "V", hi=3.6, why="parts rated 3.3 V + 0.5 V"),
              Check("Undershoot at the farthest chip, with 47 Ω", vmin, "V", lo=-0.3, why="parts rated −0.5 V"),
              Check("Edges counted per clock (2 per period, 8 expected)", cr, "", 8, 8,
                    why="more would mean false clocking"),
              Check("Overshoot without the resistor (comparison)", rows[0][1], "V"),
              Check("Undershoot without the resistor (comparison)", rows[0][2], "V")]
    answer = (f"Yes. With the 47 Ω resistor the clock reaches the farthest of the four chips with clean edges "
              f"({vmax:.2f} V / {vmin:+.2f} V, one crossing per edge). Without it, the trace would ring to "
              f"{rows[0][1]:.1f} V / {rows[0][2]:.1f} V, outside the chips' ratings.")
    return checks, fig, answer


def clock_si_drive():
    labels = ["FPGA DRIVE 8 (~40 Ω)", "~60 Ω", "FPGA DRIVE 4 (~80 Ω, design)"]
    rows, fig = clock_steps("clock_si_drive", labels, "V(hin)")
    checks = []
    for lab, vmax, vmin, cr in rows:
        design = "design" in lab
        checks += [Check(f"{lab}: overshoot at our clock buffer", vmax, "V", hi=3.6 if design else None),
                   Check(f"{lab}: undershoot at our clock buffer", vmin, "V", lo=-0.3 if design else None,
                         why="buffer rated −0.5 V" if design else ""),
                   Check(f"{lab}: edges counted (8 expected)", cr, "", 8 if design else None, 8 if design else None)]
    d8, d4 = rows[0], rows[2]
    answer = (f"DRIVE 4. At that setting the FPGA's output roughly matches the ribbon, so clocks arrive clean "
              f"({d4[1]:.2f} V / {d4[2]:+.2f} V). At DRIVE 8 they would overshoot to {d8[1]:.1f} V and dip to "
              f"{d8[2]:.2f} V, close to the buffer's −0.5 V limit.")
    return checks, fig, answer


def mic_clock_si():
    """Mic clock edges at every mic for the old wiring and the one-output-per-pair design."""
    run_ltspice(HERE / "mic_clock_si.cir")
    d = read_raw(HERE / "mic_clock_si.raw")
    t = d["time"]
    labels = ["4 mics on one output, 33 Ω (previous)", "4 mics on one output, 47 Ω",
              "one output per mic pair, 47 Ω (design)", "design + mic bus header past the pair (A, C)",
              "design + header 30 mm before the pair (B, D)", "as before, logic-analyser probe on the header"]
    vil, vih = 0.99, 2.31
    fig, axs = plt.subplots(2, 3, figsize=(12, 8), sharey=True)
    axs = axs.flatten()
    checks, worst = [], {}
    for mode, ((i0, i1), lab, ax) in enumerate(zip(steps(t), labels, axs)):
        design = mode >= 2
        probe = mode == 5      # a probe is temporary: shown for information, no limits
        for n in (("V(m1)", "V(m2)") if design else ("V(m1)", "V(m2)", "V(m3)", "V(m4)")):
            ts, vs = t[i0:i1], d[n][i0:i1]
            w = [(x, v) for x, v in zip(ts, vs) if 340e-9 < x < 385e-9]   # one rising edge
            tl = next(x for x, v in w if v > vil)
            th = next(x for x, v in w if v > vih)
            cr, st = 0, None                                               # threshold crossings
            for x, v in zip(ts, vs):
                if x < 50e-9:
                    continue
                st = v > 1.65 if st is None else st
                if (v > vih and not st) or (v < vil and st):
                    st, cr = not st, cr + 1
            mic = f"mic {n[3]}"
            edge = (th - tl) * 1e9
            worst[mode] = max(worst.get(mode, 0), edge)
            checks.append(Check(f"{lab}: {mic}, edge time from 0.3 to 0.7 VDD", edge, "ns",
                                hi=1.5 if design and not probe else None,
                                why="datasheet: edges ≤ 3 ns (10–90 %), i.e. ≤ 1.5 ns between the thresholds"
                                if design else ""))
            if design and not probe:
                checks += [Check(f"{lab}: {mic}, overshoot", max(vs), "V", hi=3.6, why="mic input rated 3.6 V"),
                           Check(f"{lab}: {mic}, undershoot", min(vs), "V", lo=-0.3, why="mic input rated −0.3 V"),
                           Check(f"{lab}: {mic}, threshold crossings (4 expected)", cr, "", 4, 4,
                                 why="more would mean a false clock")]
            ax.plot([x * 1e9 for x in ts], vs, lw=0.9, label=mic)
        ax.axhspan(vil, vih, color=GREY, alpha=0.15, label="undecided zone (0.3–0.7 VDD)")
        ax.set_title(lab, fontsize=9)
        ax.set_xlim(340, 372)
        finish(ax, "time (ns)", "clock voltage at the mic (V)" if mode % 3 == 0 else None, legend=mode == 0)
    answer = (f"Only with one clock output per mic pair. With one output feeding all four mics of a side, the mics "
              f"nearest the buffer see a staircase edge ({worst[0]:.1f} ns between the logic thresholds at 33 Ω, "
              f"{worst[1]:.1f} ns at 47 Ω; the mic allows about 1.5 ns, i.e. 3 ns edges): the reflection from the "
              f"far end arrives late. With one output per pair, 47 Ω, every mic sees a clean edge "
              f"({worst[2]:.1f} ns at worst) with no overshoot. The unfitted mic bus headers keep it clean: "
              f"{worst[3]:.1f} ns with the header past the pair, {worst[4]:.1f} ns with it 30 mm before; a "
              f"logic-analyser probe on the header gives {worst[5]:.1f} ns while it is clipped on.")
    return checks, fig, answer


# ---- power supplies --------------------------------------------------------------------------------
EXTRA = {}  # name -> extra report sections (markdown lines), written after the numbers


import psp_checks  # noqa: E402  (PSpice-for-TI power benches: checks, plots, proof)
import psp_queue  # noqa: E402
import psp_benches  # noqa: E402


def psp_block(key):
    """One power block simulated in PSpice for TI: run its benches (sim/psp_queue.py; a bench whose netlist is
    unchanged is not run again), then check them against the limits in sim/psp_checks.py."""
    names, _ = psp_checks.BLOCKS[key]()
    for n in names:
        psp_queue.run_one(psp_benches.BY_NAME[n])
    names, rows = psp_checks.BLOCKS[key]()
    checks = [Check(*r) for r in rows]
    EXTRA[key] = psp_checks.proof_md(names)
    fig = psp_checks.plot(None, names, None)
    fails = [c for c in checks if c.status == "FAIL"]
    n_ok = sum(c.status == "pass" for c in checks)
    answer = ((f"Yes: all {n_ok} checks pass" if not fails else
               f"{len(fails)} of {len(checks)} checks fail: " + "; ".join(c.label for c in fails))
              + f" ({len(names)} runs in PSpice for TI, TI's own models).")
    return checks, fig, answer


PSP_ASSUMPTIONS = [
    "Every power IC is TI's own transient model, loaded unedited from PSpice for TI's signed library "
    "(`C:\\cds_spb_home\\cdssetup\\pspTILibDir`); PSpice for TI's run report confirms each one (table below).",
    "Resistors, capacitors and inductors are ideal with their schematic values, except: the aluminium "
    "electrolytics carry their datasheet ESR (0.34 Ω, VZH101M1HTR-0810); the worst-case corner runs scale the "
    "ceramics of 1 µF and up to 60 % (tolerance and DC-bias loss) and the inductors to 80 %. No inductor "
    "saturation is modelled: in normal running and overload the peak currents are checked against the guaranteed "
    "saturation ratings instead; in output shorts the inductors go past them (see the plan, section 6).",
    "SS14 Schottky: onsemi MBRS140 parameters (1 A / 40 V class). SS54 Schottky (the rail clamps D9506, D9512, "
    "D9513): fitted to the MDD datasheet, 0.17 V at 0.1 A and 0.30 V at 1 A typical, 0.55 V at 5 A maximum. LEDs: "
    "KT-0603G green (2.55 V at 1 mA) and KT-0603R red (1.75 V at 1 mA); BZT52C16 Zener 16 V at 5 mA, soft knee. All "
    "as inline .MODEL lines, which PSpice for TI accepts (isAllowed in its run report).",
    "Solder jumpers (simulated soldered closed) and the fitted J9502 shunt are 1 mΩ, the polyfuse 0.1 Ω (no trip), the ferrite its "
    "0.45 Ω DC resistance.",
    "Loads are the power budget's worst case (docs/power_budget.md) as resistors; load steps are current "
    "sources with a 1 A/µs edge; the adapter is an ideal source behind a 1 µH, 50 mΩ cable (about 1.5 m).",
    "Runs that start in steady state set initial voltages (.IC) on the rails and feedback nodes and use the "
    "TPS54302 model's own STEADY_STATE option; PSpice solves the rest of the operating point from them.",
    "Every rail a run reaches also carries the decoupling of the other sheets (CBOARD_<rail>, summed from KiCad's "
    "netlist of the whole design: +3V3 164 µF at the ADCs, ±5VA 64 µF each in the channels, VDRV 35 µF at the gate "
    "drivers, +3V3A 18 µF, +5V 2 µF), as one ideal capacitor at the regulator's output; corner runs scale them too.",
    "Thermal behaviour (junction temperatures) is not simulated here: see docs/power_budget.md.",
]

TPS7A3301_NOTE = (
    "Model limitation, TPS7A3301 (TI's 2011 transient model, encrypted): into a short it gives a brief pulse and "
    "then about 31 mA, and at power-down its output collapses while its input is still at −5 V. The datasheet "
    "(section 7.3.1) gives a current limit of 1.9 A typical, \"largely independent of output voltage\". The real "
    "part therefore holds −5VA better than the model at start-up against the op-amp load (0.32 A) and at "
    "power-down; the model's results are the pessimistic side. Its soft start is also about 40 times faster than "
    "the datasheet's 1.2 ms per nF of NR/SS (99 % in 32 ms with 1 µF, where the datasheet gives 1.2 s): on the board, "
    "−5VA with C9528 = 100 nF takes about 120 ms, not the few ms simulated here. Measure it at bring-up.")
TPS7A84_NOTE = (
    "The +3V3A runs start from zero and act after the soft start (+3V3A reaches 99 % at 127 ms): initial "
    "conditions on the pins do not set the TPS7A84 model's internal soft-start state.")

# ---- descriptions --------------------------------------------------------------------------------
# ---- board-to-board buffers (isolation sheet) --------------------------------------------------------------------
def _edges(t, v, i0, i1, after, lo=1.2, hi=1.8):
    """Threshold crossings with hysteresis (false edges show up as extra crossings)."""
    cr, st = 0, None
    for k in range(i0, i1):
        if t[k] < after:
            continue
        x = v[k]
        st = x > (lo + hi) / 2 if st is None else st
        if (x > hi and not st) or (x < lo and st):
            st, cr = not st, cr + 1
    return cr


def _cross(t, v, i0, i1, after, level):
    return next((t[k] for k in range(i0, i1) if t[k] > after and v[k] > level), None)


def _iso_plot(d, t, cases, node, ylabel, lim_hi, lim_lo, xlim):
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for (i0, i1), lab in zip(steps(t), cases):
        ax.plot([x * 1e9 for x in t[i0:i1]], d[node][i0:i1], lw=0.9, label=lab)
    ax.axhline(1.5, color=GREY, ls=":", label="switching point")
    ax.axhspan(lim_hi, 8, color=RED, alpha=0.1)
    ax.axhspan(-4, lim_lo, color=RED, alpha=0.1, label="outside the ratings")
    ax.set_ylim(-3.6, 7)
    ax.set_xlim(*xlim)
    finish(ax, "time (ns)", ylabel)
    return fig


def iso_sdout():
    """ADC data through the board-to-board buffer (B to A) and the ribbon to the FPGA."""
    run_ltspice(HERE / "iso_sdout.cir")
    d = read_raw(HERE / "iso_sdout.raw")
    t = d["time"]
    cases = ["no series R, fast buffer", "33 Ω, fast", "68 Ω, fast", "100 Ω, fast (design)", "100 Ω, typical (design)",
             "100 Ω, slow (design)"]
    rows = []
    for (i0, i1), lab in zip(steps(t), cases):
        v = [d["V(fin)"][k] for k in range(i0, i1) if t[k] > 15e-9]
        want = _edges(t, d["V(bin)"], i0, i1, 15e-9)
        got = _edges(t, d["V(fin)"], i0, i1, 15e-9)
        tb = _cross(t, d["V(bin)"], i0, i1, 15e-9, 1.5)
        tf = _cross(t, d["V(fin)"], i0, i1, 15e-9, 1.5)
        rows.append((lab, max(v), min(v), got, want, (tf - tb) * 1e9 if tf and tb else None))
    checks = []
    for lab, vmax, vmin, got, want, dl in rows:
        design = "design" in lab
        checks += [Check(f"{lab}: highest at the FPGA pin", vmax, "V", hi=3.6 if design else None,
                         why="FPGA HD bank: VCCO + 0.55 V absolute; 3.6 V kept as margin" if design else ""),
                   Check(f"{lab}: lowest at the FPGA pin", vmin, "V", lo=-0.3 if design else None,
                         why="FPGA: −0.55 V absolute" if design else ""),
                   Check(f"{lab}: edges at the FPGA (as many as sent: {want})", float(got), "",
                         float(want) if design else None, float(want) if design else None,
                         why="an extra crossing would be read as an extra bit" if design else "")]
    slow = rows[5][5]
    # BCLK out of the FPGA to the ADC, SDOUT back: ribbon + AXU3EGB trace 1.1 ns, 74LVC2G17 5.4 ns max (datasheet,
    # 3.3 V, -40 to 85 °C; Schmitt-trigger inputs since the schematic review of 2026-12-24), our trace
    # 1 ns, ADC BCLK-to-SDOUT 18 ns max, ADC to buffer about 1.5 ns, buffer 6.1 ns max (datasheet, VCCA = VCCB = 3.3 V),
    # buffer to FPGA pin: simulated (slow corner)
    total = 1.1 + 5.4 + 1.0 + 18.0 + 1.5 + 6.1 + (slow or 0)
    margin = 1e9 / 18.432e6 - total
    checks += [Check("Round trip FPGA BCLK pin → ADC → SDOUT at the FPGA pin, worst case", total, "ns",
                     why="datasheet maximums, plus the simulated flight from the buffer (slow corner)"),
               Check("Left for the FPGA's own input delay and setup (one BCLK = 54.25 ns)", margin, "ns", lo=10.0,
                     why="the FPGA latches SDOUT one BCLK after the ADC launches it (TX_EDGE = 1)")]
    fig = _iso_plot(d, t, cases, "V(fin)", "voltage at the FPGA pin (V)", 3.85, -0.55, (10, 200))
    nr, d100 = rows[0], rows[3]
    answer = (f"Only with a series resistor at the buffer's output. Without one, its 8 Ω, sub-nanosecond output rings "
              f"on the ribbon to {nr[1]:.1f} V / {nr[2]:.1f} V at the FPGA pin, far outside its ratings, with "
              f"{nr[3]} edges for {nr[4]}. With the design's **100 Ω** the worst (fast) buffer arrives at "
              f"{d100[1]:.2f} V / {d100[2]:+.2f} V with clean edges, and the data still reaches the FPGA with "
              f"**{margin:.0f} ns** to spare in its 54 ns window.")
    return checks, fig, answer


def iso_sdi():
    """TX data through the board-to-board buffer (A to B) to the farthest 74HCT595."""
    run_ltspice(HERE / "iso_sdi.cir")
    d = read_raw(HERE / "iso_sdi.raw")
    t = d["time"]
    cases = ["no series R, fast buffer", "33 Ω, fast", "47 Ω, fast (design)", "68 Ω, fast", "47 Ω, slow (design)"]
    rows = []
    for (i0, i1), lab in zip(steps(t), cases):
        v = [d["V(l)"][k] for k in range(i0, i1) if t[k] > 15e-9]
        want = _edges(t, d["V(ain)"], i0, i1, 15e-9)
        got = _edges(t, d["V(l)"], i0, i1, 15e-9, 0.8, 2.0)          # 74HCT595 input thresholds
        ta = _cross(t, d["V(ain)"], i0, i1, 15e-9, 1.5)
        tl = _cross(t, d["V(l)"], i0, i1, 15e-9, 1.5)
        rows.append((lab, max(v), min(v), got, want, (tl - ta) * 1e9 if tl and ta else None))
    checks = []
    for lab, vmax, vmin, got, want, dl in rows:
        design = "design" in lab
        checks += [Check(f"{lab}: highest at the 595 input", vmax, "V", hi=3.6 if design else None,
                         why="74HCT595 at 5 V: VCC + 0.5 V absolute; 3.6 V kept as margin" if design else ""),
                   Check(f"{lab}: lowest at the 595 input", vmin, "V", lo=-0.3 if design else None,
                         why="74HCT595: −0.5 V absolute" if design else ""),
                   Check(f"{lab}: edges at the 595 (as many as sent: {want})", float(got), "",
                         float(want) if design else None, float(want) if design else None)]
    # SDI changes on the falling edge of TX_SCK, 50 ns before the rising edge that shifts it in. SCK takes the same
    # ribbon and a similar trace through a 74LVC2G17 (2.2-5.4 ns); SDI through the buffer (0.8-6.3 ns, datasheets).
    fast, slow = rows[2][5] or 0, rows[4][5] or 0
    setup = 50.0 - ((6.3 + slow) - (2.2 + fast))
    hold = 50.0 + ((0.8 + fast) - (5.4 + slow))
    checks += [Check("Set-up time at the 595 (SDI on the falling SCK edge), worst case", setup, "ns", lo=24.0,
                     why="74HCT595 needs 16 ns at 25 °C, 24 ns at 125 °C (datasheet)"),
               Check("Hold time at the 595, worst case", hold, "ns", lo=3.0, why="74HCT595 needs 3 ns (datasheet)")]
    fig = _iso_plot(d, t, cases, "V(l)", "voltage at the farthest 595 input (V)", 5.5, -0.5, (10, 330))
    nr, d47 = rows[0], rows[2]
    answer = (f"Only with a series resistor. Without one the buffer rings on the 250 mm trace to {nr[1]:.1f} V / "
              f"{nr[2]:.1f} V with {nr[3]} edges for {nr[4]}. With the design's **47 Ω** it arrives at "
              f"{d47[1]:.2f} V / {d47[2]:+.2f} V, clean, and the 595 gets {setup:.0f} ns of set-up (needs 24) and "
              f"{hold:.0f} ns of hold (needs 3) when SDI changes on the falling edge of TX_SCK.")
    return checks, fig, answer


def iso_i2c():
    """I2C rise times on both sides of a TCA9517A."""
    run_ltspice(HERE / "iso_i2c.cir")
    d = read_raw(HERE / "iso_i2c.raw")
    t = d["time"]

    def rise(n):   # 30 % to 70 % of 3.3 V on the first release at 6 us (I2C spec definition)
        t1 = _cross(t, d[n], 0, len(t), 6e-6, 0.3 * 3.3)
        t2 = _cross(t, d[n], 0, len(t), 6e-6, 0.7 * 3.3)
        return (t2 - t1) * 1e9 if t1 and t2 else None

    def low(n):
        return min(d[n][k] for k in range(len(t)) if 3e-6 < t[k] < 5.9e-6)

    ra, rb, rs = rise("V(pa)"), rise("V(pb)"), rise("V(ps)")
    checks = [Check("FPGA side (A): rise time 30-70 %", ra, "ns", hi=1000, why="100 kHz Standard mode: 1000 ns"),
              Check("Panel side (B), ADC_SCL with 20 chips: rise time 30-70 %", rb, "ns", hi=1000,
                    why="100 kHz: 1000 ns (400 kHz would need 300 ns)"),
              Check("Panel side (B), an ADC_SDA line: rise time 30-70 %", rs, "ns", hi=1000),
              Check("FPGA side (A): low level", low("V(pa)"), "V", hi=0.4, why="I2C: 0.4 V at 3 mA"),
              Check("Panel side (B): low level (TCA9517A 'buffered low')", low("V(pb)"), "V", hi=0.7,
                    why="the ADCs and TMP1075 read below 0.99 V (0.3 x 3.3 V) as low; 0.3 V margin")]
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for n, lab in (("V(pa)", "FPGA side (A), about 22 pF"), ("V(pb)", "panel side (B), ADC_SCL, about 155 pF"),
                   ("V(ps)", "panel side (B), an ADC_SDA line, about 42 pF")):
        ax.plot([x * 1e6 for x in t], d[n], lw=1.0, label=lab)
    ax.axhline(0.99, color=GREY, ls=":", label="panel chips read low below 0.99 V")
    finish(ax, "time (µs)", "I2C line (V)")
    answer = (f"Yes. At 100 kHz both sides rise well inside the 1000 ns allowed: {ra:.0f} ns on the FPGA side, "
              f"{rb:.0f} ns on ADC_SCL with all 20 chips, {rs:.0f} ns on an ADC_SDA line. The TCA9517A's panel-side low "
              f"({low('V(pb)'):.2f} V) stays below the 0.99 V the chips need. 400 kHz would not work on ADC_SCL "
              f"(it needs 300 ns).")
    return checks, fig, answer


# ---- front waveguide (textbook duct acoustics, sim/waveguide.py) -----------------------------------------
WG = dict(p_out=4.1, theta=55.0, r_bend=15.0, d_bend=4.5)   # the recommended design (docs/waveguide.md)
MIC_DUCT_L = 145.0     # mm, mic hole in the board to an outlet beside the 8 x 8 outlets (55° lean, 15 mm bends)


def wg_ducts():
    import numpy as np
    import waveguide as W
    f = np.array([W.F0])
    db = lambda x: 10 * math.log10(x)  # noqa: E731
    d = W.Design(**WG)
    tr = d.travels()
    segs = [d.segments(t) for t in tr]
    i_c, i_m = int(np.argmax(tr)), int(np.argmin(tr))
    cell = d.p_out ** 2
    t_arr = {a: np.array([W.transmission(f, s, W.load_array(cell, a))[0] for s in segs]) for a in (0, 45, 60, 75)}
    loss_c, loss_m = -db(t_arr[0][i_c]), -db(t_arr[0][i_m])
    zc = W.RHO * W.C20 / (d.s_out ** 2 * 1e-6)
    r_single = abs((W.load_single(f, d.s_out ** 2)[0] - zc) / (W.load_single(f, d.s_out ** 2)[0] + zc))
    r_array = abs((W.load_array(cell) - zc) / (W.load_array(cell) + zc))
    tap = segs[i_m][:31]
    A, B, C, D = W.abcd(f, tap)
    z2, z1 = W.RHO * W.C20 / (tap[-1].area * 1e-6), W.RHO * W.C20 / (tap[0].area * 1e-6)
    zin = (A * z2 + B) / (C * z2 + D)
    r_taper = float(abs((zin - z1) / (zin + z1))[0])
    vel = np.array([W.radiated_vs_free(f, s, W.load_array(cell))[0] for s in segs])
    lens = np.array([d.length(t) for t in tr])
    spread_mm = lens.max() - lens.min()
    lam = W.C20 / W.F0 * 1e3
    drift = spread_mm / lam * 360 * 0.5 / 293.15
    g_wg, g_bare = W.gain_db_waveguide(d.p_out), W.gain_db_bare()
    echo = 2 * (g_wg - g_bare) + 2 * db(t_arr[0].mean())
    size, rect = d.max_bend_size()
    cut = W.cutoff_mm(41e3, 0.0, square=rect)
    k = 2 * math.pi * W.F0 / W.C20
    onaxis = -db(float(W.transmission(f, segs[i_c], W.load_single(f, d.s_out ** 2))[0])) + \
        10 * math.log10(float(W.q_piston(W.KA_ELEMENT)[0]) / float(W.q_piston(k * d.s_out / math.sqrt(math.pi) / 1e3)[0]))
    checks = [
        Check("Corner duct (longest): loss one way, all 64 firing", loss_c, "dB", hi=6.0,
              why=f"wall friction {d.wall_loss_db(tr[i_c]):.2f} dB, the rest reflections; requirement 3.1.6"),
        Check("Centre duct (shortest): loss one way", loss_m, "dB", hi=6.0,
              why=f"wall friction {d.wall_loss_db(tr[i_m]):.2f} dB"),
        Check("All 64 ducts, beam straight ahead: average loss", -db(t_arr[0].mean()), "dB", hi=6.0),
        Check("Beam steered 45°: average loss", -db(t_arr[45].mean()), "dB", hi=6.0),
        Check("Beam steered 60°: average loss", -db(t_arr[60].mean()), "dB", hi=6.0),
        Check("Beam steered 75°: average loss", -db(t_arr[75].mean()), "dB", hi=6.0,
              why="the face matches the air less well at grazing angles"),
        Check("Largest duct size in the bends", size, "mm", hi=cut,
              why=f"{'longer side, rectangular' if rect else 'round diameter'}: one sound mode only below "
                  f"{cut:.2f} mm at 41 kHz, 0 °C, so the bends only delay the wave"),
        Check("Narrowest duct dimension (mid-height, where the ducts lean most)", d.min_bend_size(), "mm", lo=2.0,
              why="stays open when printed (0.4 mm nozzle or resin) and adds little friction"),
        Check("Taper 9.8 → 4.5 mm over 15 mm: reflection", 20 * math.log10(r_taper), "dB", hi=-20.0,
              why=f"|R| = {r_taper:.3f}: the inlet hardly notices the narrowing"),
        Check("Outlet reflection, one duct alone", r_single, "", why="|R|; Rutsch measured 0.55 on a 3.4 mm outlet"),
        Check("Outlet reflection, all 64 firing together", r_array, "",
              why=f"|R|: the {d.s_out:.1f} mm square outlets fill {d.s_out ** 2 / cell * 100:.0f} % of the face"),
        Check("Waveguide height above the cans", d.height, "mm"),
        Check("Corner duct length", lens.max(), "mm"),
        Check("Centre duct length", lens.min(), "mm"),
        Check("Delay difference corner − centre", spread_mm / W.C20 * 1e3, "µs",
              why=f"{spread_mm:.1f} mm; the FPGA subtracts each duct's delay (option B)"),
        Check("That difference's phase drift", drift, "°/°C", why="corrected from TEMP4 as delay = length / c(T)"),
        Check("Output spread between the 64 ducts", db(vel.max() / vel.min()), "dB",
              why="unequal lengths sit differently on the outlet's small reflection; calibrated out on receive"),
        Check("One duct on its own, on axis, against the bare transducer", onaxis, "dB",
              why=f"what a bench test of one duct shows; the same model gives {W.rutsch_like():.1f} dB for "
                  "Rutsch's 80 mm duct, published about 10 dB"),
        Check("Beam width (−3 dB), waveguide", W.hpbw_deg(N := 8 * d.p_out), "°",
              why=f"face {N:.1f} mm wide; the bare panel's 160 mm gives {W.hpbw_deg(160):.1f}° but with ghosts"),
        Check("Array gain one way: waveguide − bare panel", g_wg - g_bare, "dB",
              why="a smaller face makes a wider beam; physics, not friction"),
        Check("Echo from a small target: waveguide − bare panel", echo, "dB",
              why="two-way: gain on transmit and receive, plus friction both ways"),
        Check("Reach for a target the bare panel sees at 5 m", W.reach(5, echo), "m",
              why=f"1/r⁴ spreading and {W.AIR_DB_M} dB/m air absorption; at 2 m: {W.reach(2, echo):.2f} m"),
        Check("Beam width steered 45° / 60° / 75°", W.hpbw_deg(8 * d.p_out) / math.cos(math.radians(60)), "°",
              why=f"value at 60°; {W.hpbw_deg(8 * d.p_out) / math.cos(math.radians(45)):.0f}° at 45°, "
                  f"{W.hpbw_deg(8 * d.p_out) / math.cos(math.radians(75)):.0f}° at 75° (the face looks narrower)"),
    ]
    for mode, snr in W.echo_budgets(echo).items():
        for tgt in W.TARGETS:
            checks.append(Check(f"Reach, {mode}: {tgt}", W.reach_m(snr, tgt), "m",
                                why=f"noise-limited, echo 15 dB above noise; {snr:.0f} dB at 1 m on the reference "
                                    "reflector. Not counted: clutter, side lobes, the transducer's 15 m rating"))
    # plots
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.5))
    thetas = np.arange(35, 72.5, 2.5)
    for r in (10, 15, 20, 30):
        y = []
        for th in thetas:
            dd = W.Design(p_out=d.p_out, theta=th, r_bend=r, d_bend=d.d_bend)
            y.append(-db(W.transmission(f, dd.segments(dd.travels().max()), W.load_array(cell))[0])
                     if dd.ok and dd.min_bend_size() > 0.8 else np.nan)
        ax[0, 0].plot(thetas, y, label=f"corner duct, bends r = {r} mm", lw=2.2 if r == WG["r_bend"] else 1.2)
    y = [-db(W.transmission(f, W.Design(theta=th, r_bend=15).segments(W.Design(theta=th, r_bend=15).travels().min()),
                            W.load_array(cell))[0]) for th in thetas]
    ax[0, 0].plot(thetas, y, "k--", label="centre duct, r = 15 mm")
    ax[0, 0].plot([WG["theta"]], [loss_c], "o", color=RED, ms=9, label="chosen: 55°, r = 15 mm")
    finish(ax[0, 0], "largest lean of the corner duct (° from straight ahead)", "loss one way (dB)")
    hh, ll = [], []
    for th in thetas:
        dd = W.Design(theta=th, r_bend=15)
        hh.append(dd.height)
        ll.append(dd.length(dd.travels().max()))
    ax[0, 1].plot(thetas, hh, label="waveguide height above the cans")
    ax[0, 1].plot(thetas, ll, label="corner duct length")
    ax[0, 1].plot(thetas, [W.Design(theta=th, r_bend=15).min_bend_size() * 20 for th in thetas], ":",
                  label="narrowest duct dimension × 20")
    finish(ax[0, 1], "largest lean (°), bends r = 15 mm", "mm")
    c = (W.N_SIDE - 1) / 2
    for i in range(W.N_SIDE):
        x0 = (i - c) * W.PITCH_BOARD
        x1 = (i - c) * d.p_out
        z = np.concatenate([[0, d.l_socket + d.l_taper], d.l_socket + d.l_taper + d.zc,
                            [d.height]])
        x = np.concatenate([[x0, x0], x0 + (x1 - x0) * d.s, [x1]])
        ax[1, 0].plot(x, z, color="#1f77b4")
    ax[1, 0].set_aspect("equal")
    ax[1, 0].set_title("one row of ducts, seen from the side (centre lines)", fontsize=9)
    finish(ax[1, 0], "across the panel (mm, 0 = array centre)", "height above the cans (mm)", legend=False)
    pitches = np.arange(3.8, 7.05, 0.1)
    ax2 = ax[1, 1].twinx()
    ax[1, 1].plot(pitches, [W.ghost_free_deg(p) for p in pitches], color="#1f77b4",
                  label="steering without ghosts (41 kHz, 10 °C)")
    ech = []
    for p in pitches:
        dd = W.Design(p_out=p, theta=55, r_bend=15)
        tm = np.mean([W.transmission(f, dd.segments(t), W.load_array(p * p))[0] for t in dd.travels()[::7]])
        ech.append(2 * (W.gain_db_waveguide(p) - g_bare) + 2 * db(tm))
    ax2.plot(pitches, ech, color=RED, label="echo against the bare panel (dB)")
    ax[1, 1].axvline(d.p_out, color=GREY, ls=":")
    ax[1, 1].set_ylabel("± degrees")
    ax2.set_ylabel("dB", color=RED)
    ax[1, 1].legend(loc="upper right", fontsize=8)
    ax2.legend(loc="lower left", fontsize=8)
    finish(ax[1, 1], "outlet pitch (mm)", None, legend=False)
    answer = (f"About **{-db(t_arr[0].mean()):.1f} dB one way** on average (corner duct {loss_c:.1f} dB, centre "
              f"{loss_m:.1f} dB), inside the 6 dB budget, for ducts that lean up to 55° with 15 mm bends, stay "
              f"4.5 mm round (single-mode) through the bends and end as {d.s_out:.1f} mm squares at a "
              f"{d.p_out} mm pitch: the waveguide stands {d.height:.0f} mm above the cans. The bigger cost is not "
              f"friction but the smaller face: {8 * d.p_out:.0f} mm instead of 160 mm makes the beam "
              f"{W.hpbw_deg(8 * d.p_out):.0f}° wide and an echo {-echo:.0f} dB weaker than the bare panel's "
              f"(ghost-ridden) main lobe; a target seen at 5 m is then seen to about {W.reach(5, echo):.1f} m.")
    return checks, fig, answer


def wg_mic():
    import numpy as np
    import waveguide as W
    f = np.arange(15e3, 90e3, 25.0)
    band = (f >= 20e3) & (f <= 80e3)
    k = int(2000 / 25)
    L = MIC_DUCT_L
    cases = [("uniform 3.5 mm", W.uniform(3.5, L), 3.5, 0.0),
             ("3.5 mm, mouth flared to 5 mm over 15 mm", W.flared(3.5, L, 5.0, 15), 5.0, 0.0),
             ("uniform 2.5 mm (one mode up to 80 kHz)", W.uniform(2.5, L), 2.5, 0.0),
             ("uniform 5 mm", W.uniform(5.0, L), 5.0, 0.0),
             ("3.5 mm + a resistive screen (ρc/S) in the mouth", W.uniform(3.5, L), 3.5, 1.0)]
    res = {}
    for name, segs, dm, sc in cases:
        H = W.mic_duct(f, segs, math.pi * dm ** 2 / 4, screen=sc)
        p = np.abs(H) ** 2
        sm = 10 * np.log10(np.convolve(p, np.ones(k) / k, mode="same"))
        at = lambda fx: float(sm[np.argmin(abs(f - fx))])  # noqa: E731
        d_db = 20 * np.log10(np.abs(H[band]))
        res[name] = dict(H=H, sm=sm, avg=10 * math.log10(p[band].mean()), f40=at(40e3), f80=at(80e3),
                         rip=float(np.percentile(d_db, 95) - np.percentile(d_db, 5)), dm=dm)
    d = W.Design(**WG)
    shadow = W.mic_shadow_deg(d)
    rec = res["uniform 3.5 mm"]
    fl = res["3.5 mm, mouth flared to 5 mm over 15 mm"]
    checks = [Check("Without a duct: view toward the array hidden beyond", shadow, "°",
                    why="the waveguide's outer column of ducts, seen from the mic holes at x = 8.45 / 181.95")]
    for name, r in res.items():
        checks += [Check(f"{name}: average change 20–80 kHz", r["avg"], "dB",
                         why=f"40 kHz {r['f40']:+.1f} dB, 80 kHz {r['f80']:+.1f} dB (2 kHz averages)"),
                   Check(f"{name}: ripple (5–95 % of the band)", r["rip"], "dB",
                         why="peaks and dips every 1.2 kHz: the duct's own resonances"),
                   Check(f"{name}: view at 80 kHz (−6 dB half-angle)", W.mouth_half_angle_deg(r["dm"], 80e3), "°")]
    checks.append(Check("Recommended (uniform 3.5 mm): loss at 80 kHz", -rec["f80"], "dB", hi=8.0,
                        why="the top of the mics' band, where friction is highest"))
    checks.append(Check("Recommended: view at 80 kHz", W.mouth_half_angle_deg(3.5, 80e3), "°", lo=45.0,
                        why=f"against {shadow:.0f}° toward the array without a duct"))
    fig, ax = plt.subplots(figsize=(10, 5))
    for (name, r), col in zip(res.items(), ["#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd", "#8c564b"]):
        if name.startswith("uniform 3.5") or name.startswith("3.5 mm, mouth"):
            ax.plot(f / 1e3, 20 * np.log10(np.abs(r["H"])), color=col, lw=0.4, alpha=0.5)
        ax.plot(f / 1e3, r["sm"], color=col, lw=2, label=f"{name} (2 kHz average)")
    ax.axvspan(20, 80, color=GREY, alpha=0.08)
    ax.axhline(0, color="k", lw=0.8)
    finish(ax, "frequency (kHz)", "at the mic, against no duct (dB)")
    answer = (f"A {L:.0f} mm duct of 3.5 mm costs the mic about **{-rec['avg']:.0f} dB on average** over 20–80 kHz "
              f"({rec['f40']:+.1f} dB at 40 kHz, {rec['f80']:+.1f} dB at 80 kHz) and adds a ±{rec['rip'] / 2:.0f} dB "
              f"ripple every 1.2 kHz (the tube's resonances; calibrated once per mic). In return the mic sees ±"
              f"{W.mouth_half_angle_deg(3.5, 80e3):.0f}° at 80 kHz from the front face instead of being hidden "
              f"beyond {shadow:.0f}° toward the array. Flaring the mouth to 5 mm wins back the loss "
              f"({fl['avg']:+.1f} dB) but narrows the view at 80 kHz to ±{W.mouth_half_angle_deg(5, 80e3):.0f}°.")
    return checks, fig, answer


WG_ASSUMPTIONS = [
    "Textbook duct acoustics, not a field simulation (`sim/waveguide.py`): plane waves in ducts below the first "
    "cross-mode cut-off, so bends only delay the wave; ducts as lossy transmission lines in short steps.",
    "Wall friction: Kirchhoff's formula for smooth walls at 20 °C. FDM layer lines and rough resin add some; the "
    "test print measures it.",
    "Outlet: a flanged piston when one duct radiates alone; a plane wave leaving the face (ρc per cell area, "
    "divided by cos(steer angle)) when all 64 fire as a beam.",
    "Transducer: a 9.8 mm piston (80° beam) matched to its own inlet; the spread between ducts uses a "
    "velocity-driven transducer instead.",
    "Array gain: 4π × face area / λ² for the waveguide (λ/2 outlets), 64 × the element's directivity for the bare "
    "panel. Ghost (grating) lobes of the bare panel are not counted against it.",
    "Mic duct: closed at the mic (its port and cavity are tiny), the mouth radiating into a flanged-piston "
    "impedance; the reference is the same mic in its board hole, both seeing the blocked pressure of a baffle.",
    "Check of the model: the same formulas give 9.7 dB for Rutsch's published 80 mm duct (measured about 10 dB).",
]


SIMS = {
    "rx_chain": dict(
        fn=rx_chain, files=["rx_chain.cir"], part="Receiver",
        title="Receiver: how much does an echo get amplified?",
        question="When an echo arrives, how big is the signal that reaches the ADC, and how much room is left "
                 "for stronger echoes?",
        why="The ADC must see the echo well above its own noise but below its ±1.41 V full scale. The transducer "
            "datasheet gives about 0.12 V for an echo from an object 1 m away.",
        setup="One transceiver channel, exported from the schematic: the transducer (electrical model), the "
              "protection resistor and clamp diodes, the ×6 amplifier stage and the 40 kHz band-pass filter, then "
              "the ADC input network from the ADC sheet (2k/1k divider, 100 nF, the ADC's 10 kΩ input). A small sine "
              "wave is swept from 1 kHz to 1 MHz.",
        read="Left to right: frequency. Up: how much bigger the signal is than the echo voltage at the transducer, "
             "in dB (+20 dB = ×10). Blue: the amplifier output. Green: the ADC input pin, 10 dB lower because of "
             "the divider that fits the amplifier's ±4.2 V swing into the ADC's ±1.41 V. Both peak at 40 kHz, the "
             "transducers' frequency, and fall off on both sides, which keeps noise out."),
    "rx_noise": dict(
        fn=rx_noise, files=["rx_noise.cir"], part="Receiver",
        title="Receiver: how much noise does it add?",
        question="How quiet is the receiver compared with the echoes it has to hear, and compared with the ADC?",
        why="Noise sets the weakest echo that can be detected, so it sets the maximum range.",
        setup="The same channel, with LTspice's noise analysis: the thermal noise of every resistor, the op-amp's "
              "noise and the transducer's own internal loss.",
        read="Blue: noise at the ADC input pin. Orange: the same noise expressed as an echo voltage at the transducer "
             "(how big an echo would be just as large as the noise). Red dashed: the ADC's own noise. Only the "
             "shaded 30–50 kHz band matters, because the FPGA filters everything else away."),
    "rx_mc": dict(
        fn=rx_mc, files=["rx_mc.cir (generated)"], part="Receiver",
        title="Receiver: how alike are the 64 channels?",
        question="Real resistors and capacitors are never exactly their value. How different will the 64 receive "
                 "channels be in gain and phase?",
        why="Beamforming adds the 64 channels together with precise delays. If channels differ in phase, the beam "
            "points slightly wrong and gets wider. Fixed differences are removed by a one-time calibration, but "
            "they should be small to start with.",
        setup="200 simulated channels. In each one, every resistor and capacitor gets a random value inside the "
              "tolerance written on its schematic value (1 %, or 5 % for C0G and 10 % for X7R capacitors), plus the ADC "
              "input divider (1 %), its coupling capacitor (10 %) and the ADC's 10 kΩ input (assumed ±20 %).",
        read="Two histograms: how many of the 200 channels have a given gain (left) and phase (right) at 40 kHz. "
             "Narrow is good."),
    "rx_overload": dict(
        fn=rx_overload, files=["rx_overload.cir"], part="Receiver",
        title="Receiver: a strong echo from a close object",
        question="Does a very strong echo (from a close object) damage or confuse the receiver, and how soon can it "
                 "hear the next, weak echo?",
        why="Close objects return echoes many times stronger than distant ones. The receiver must survive them, "
            "and recover fast enough to hear what comes after.",
        setup="Three runs with a strong echo of 0.12 V (an object at 1 m), 1.2 V and 6 V at the transducer, then a "
              "weak 10 mV echo 1.4 ms later. Echo voltages are measured at the transducer terminals, the same way "
              "as in the gain test, so 0.12 V here is the same 1 m echo that gives 0.86 V at the ADC there.",
        read="Voltage at the ADC input pin over time, one colour per strength. The grey band is when the strong echo "
             "arrives; the trace goes on after it because the transducer keeps ringing (it is a resonator). "
             "The strong echoes are flattened where the amplifier saturates (±4.2 V, ±1.3 V after the divider), "
             "inside the dashed ±1.41 V ADC full scale. Each trace then decays back to zero, and the weak echo "
             "(green band) comes out the same size in all three runs."),
    "tx_burst": dict(
        fn=tx_burst, files=["tx_burst.cir"], part="Transmitter",
        title="Transmitter: sending a ping, and listening again",
        question="When an element sends a ping, is the drive safe for every part, and how soon after can the same "
                 "element hear an echo?",
        why="The 15 V drive must never reach the sensitive amplifier input. And the element can only hear echoes "
            "once its own ringing has died down, which sets the closest object it can see.",
        setup="The gate driver (modelled as a 15 V switch) sends 8 cycles at 40 kHz through the channel from the "
              "schematic, then holds low while the element listens. The transducer's sharpness (Q) is not in its "
              "datasheet, so the test runs with Q = 20 and Q = 40, which bracket its 1.8 ms ring-down time.",
        read="Top: the 0–14 V ping on the transducer (grey band). Middle: the amplifier input, held within "
             "±0.6 V by the clamp diodes during the ping. Bottom: the amplifier output. The receiver is overloaded during "
             "the ping and then hears the transducer ringing down; once the trace stays inside the green band, "
             "echoes can be heard. The dashed lines mark that moment and the matching closest distance."),
    "tx_cw": dict(
        fn=tx_cw, files=["tx_cw.cir"], part="Transmitter",
        title="Transmitter: continuous wave, current and heat",
        question="In continuous-wave mode (Doppler, split mode) an element transmits all the time. How much current "
                 "does it draw from the 15 V supply, and does any part get too hot?",
        why="This is the heaviest load on the 15 V supply and the hottest case for the drive and protection "
            "resistors.",
        setup="One element driven at 40 kHz without stopping, from the schematic's channel, until it reaches a "
              "steady state.",
        read="Left: where the power drawn by one element goes. Right: four cycles of the transducer voltage and "
             "drive current."),
    "tx_freq": dict(
        fn=tx_freq, files=["tx_freq.cir"], part="Transmitter",
        title="Transmitter: hitting 40 kHz with 0.4 µs steps",
        question="The transmit pattern steps in 0.4 µs, so a fixed square wave is 39.68 or 40.32 kHz, never 40.000. "
                 "How much sound does that cost, and is alternating 62- and 63-step periods (or a 20 MHz clock) a "
                 "clean way to hit 40.000 kHz?",
        why="The transducers are narrow resonators (Q 20–40), so a drive 0.8 % off their resonance loses sound on "
            "transmit, and again on receive. The FPGA can only toggle each element's bit on a 0.4 µs grid "
            "(10 MHz shift clock, 4 bits per line); 20 MHz would halve the step but needs the data set-up time "
            "re-checked (DESIGN_BRIEF open item 9).",
        setup="One element of the schematic's channel, driven at 15 V by five 1-bit patterns: an ideal 40.000 kHz "
              "square wave, fixed 62-step and 63-step periods, 62/63 alternating, and 0.2 µs steps (62 high, 63 "
              "low). Each runs 3 ms at transducer Q 20 and 40; the 40 kHz part of the motional current (the "
              "part that makes sound) is taken over 2–3 ms, in steady state.",
        read="Top left: sound at the drive frequency against the ideal 40.000 kHz drive. Top right: the "
             "alternating pattern and the sound it makes (band-limited to 20–80 kHz for display). Bottom left: how "
             "much each cycle's phase (a sine fit over the cycle) strays from a steady tone. Bottom right (model): if the transducers' resonance is not exactly 40.000 kHz, how each "
             "fixed frequency fares; mixing 62- and 63-step periods can also tune the frequency in between."),
    "tx_codes": dict(
        fn=tx_codes, files=["tx_code.cir", "rx_code.cir"], part="Transmitter",
        title="Transmitter: bursts, square chirps and Barker codes with a matched filter",
        question="The drive is 1-bit (0 / 15 V square waves on a 0.4 µs grid). Can it send chirps and Barker codes "
                 "cleanly, does a matched filter work on what comes back, and what does each buy over today's "
                 "8-cycle burst in signal-to-noise, range resolution, side lobes and tolerance to moving targets?",
        why="A longer coded pulse carries more energy at the same drive voltage, and a matched filter squeezes it "
            "back into a short peak: more range without louder hardware. The transducers are narrow resonators "
            "(Q 20–40), which limits how much bandwidth any waveform can use. FPGA option, no hardware change "
            "(DESIGN_BRIEF open item 8, docs/fpga_developer_notes.md section 6).",
        setup="Six 1-bit drives made on the FPGA's 0.4 µs grid: the 8-cycle burst, a 4 ms burst, a 4 ms square "
              "chirp 38.5→41.5 kHz (plain, and tapered at the ends by the duty cycle), and Barker-13 with 12 and 20 "
              "cycles per chip (a '−' chip = the square wave shifted by half a period). Transmit: the schematic's "
              "channel driven at 15 V (LTspice); the element's motional current is the sound. Receive: that sound "
              "as the echo in a listening element's motional branch, through the schematic's receiver and ADC "
              "network (LTspice), sampled at 192 kSPS. Matched filter: complex baseband (mixer + FIR, as in "
              "sim/imaging.py) correlated with the noise-free echo, noise 13.5 µV rms at the ADC in 30–50 kHz "
              "(rx_noise). Each at transducer Q 20 and 40.",
        read="Top left: the compressed echo of four waveforms at Q 40, each against its own peak (range side lobes "
             "and width). Top right: signal-to-noise gain over the 8-cycle burst. Bottom left: range resolution. "
             "Bottom right: what the FPGA sends for the tapered chirp (narrow pulses where the taper starts) and the "
             "Barker code (at the chip boundary one pulse lasts a whole period: the square wave jumps by half a "
             "period).",
        assumptions=["Sender and listener are identical elements (BVD model, Q 20 or 40); the echo is a scaled "
                     "copy of the sender's motional current (a flat reflector, no waveguide or air filtering).",
                     "Same drive voltage for every waveform: longer waveforms carry more energy, which is the point.",
                     "The replica is the noise-free echo (in practice: recorded on a flat reflector at calibration).",
                     "Motion: the echo time-compressed by 1 + 2v/c (v = 1 m/s), Doppler 233 Hz.",
                     "The listener is not the sender (split or another element): the blind zone of a transmitting "
                     "element grows with the waveform's length (c × T / 2: 0.69 m for 4 ms)."]),
    "array_mc": dict(
        fn=array_mc, files=["array_beams.py"], part="Array", tool="Python (array factor, Monte Carlo)",
        title="Array: beam quality with real element errors",
        question="Real transducers and printed ducts differ in strength and phase. How much does that spoil the "
                 "beam (side lobes, pointing), how much does calibration recover, and do the FPGA's 0.4 µs "
                 "transmit steps matter?",
        why="Side lobes are ghost copies of every bright echo in the image; their level sets how faint an object "
            "next to a bright one can still be seen. Every published 40 kHz array needed per-element calibration "
            "(DESIGN_BRIEF open item 10); this shows how much it buys and how good the elements must be.",
        setup="The 8 × 8 array at the waveguide face (4.1 mm pitch, 3.3 mm square outlets) at 40 kHz, far field. "
              "Each element gets a random amplitude and phase error, separately for transmit and receive: "
              "uncalibrated ±15 % / ±62°, calibrated ±5 % / ±8° (uniform), the spreads Allevato measured on "
              "Darmstadt's 8 × 8 waveguide array before and after calibration. Receive delays are exact (digital); "
              "transmit delays are exact or rounded to 0.2 µs or 0.4 µs. 150 random arrays per case, steered 0°, 30° "
              "and 60° in azimuth; the round trip is the transmit beam times the receive beam (line-by-line "
              "imaging), receive-only is the one-ping case.",
        read="Top left: one receive beam steered to 30°, for an ideal, a calibrated and an uncalibrated array. "
             "Top right: the spread of the round-trip side lobes over all arrays. Bottom left: one calibrated "
             "round-trip beam over the whole field of view. Bottom right: calibrated side lobes against the "
             "transmit step.",
        assumptions=["Far field, single frequency (40 kHz); the waveguide's duct delays are taken as already "
                     "compensated, their print tolerance is part of the phase spread.",
                     "Element errors uniform and independent, transmit and receive drawn separately; Allevato's "
                     "spreads were measured on Murata MA40S4S, ours (CUSP-TR80) are not yet known.",
                     "Outlets radiate as square pistons in a rigid face; no coupling between ducts.",
                     "Side lobes are taken outside a circle of 1.05 × the first-null radius of a uniform 8-element "
                     "line around the peak; grid 161 × 161 in u-v (about 1° steps near broadside)."]),
    "leak_budget": dict(
        fn=leak_budget, files=["leakage.py"], part="Array", tool="Python (leakage budget)",
        title="Array: transmit leakage in split and continuous-wave mode",
        question="In split and continuous-wave mode some elements transmit 15 V while others listen for microvolt "
                 "echoes. How much leaks across through the waveguide, which listeners stay usable, and how much "
                 "stray coupling may the board add?",
        why="Continuous wave and split mode are fixed requirements. Leakage at exactly 40 kHz cannot be filtered: "
            "if it drives a receiver beyond its linear range, that receiver is blind; if it stays linear and "
            "steady, the FPGA can subtract it. Darmstadt's measurements show the waveguide couples neighbouring "
            "channels strongly.",
        setup="Crosstalk through a printed waveguide from Jäger's measurement (8 × 8 matrix, read from his figure "
              "3.12), fitted against distance. Drive: the 40 kHz part of the 0–15 V square wave (9.5 V). Linear "
              "limit: 0.19 V at the element, where the op-amps start to clip (rx_overload, rx_chain). Five transmit "
              "patterns, leakage summed in phase (worst case); the guard distance is how far a listener sits from "
              "the nearest transmitter. Board coupling: a stray capacitance from a DRV net into another channel's "
              "LIM node. Split-mode blind zone: the leakage decays with the transmitter's ring-down after an "
              "8-cycle ping; the listener is ready once its amplifier output is quiet below 0.1 V, as in tx_burst.",
        read="Top left: Jäger's measured crosstalk and the fit. Top right: leakage at every listener with the four "
             "corners transmitting (above 0 dB: overloaded). Bottom left: the worst listener for each transmit "
             "pattern against the guard distance. Bottom right: the split-mode blind zone against the listener's "
             "distance from the transmitter (quiet below 0.1 V at RX_OUT, as in tx_burst).",
        assumptions=["Crosstalk from Jäger's waveguide (MA40S4S, 80 mm equal-length ducts); ours (CUSP-TR80, "
                     "96–133 mm ducts) is not measured: treat the numbers as ±10 dB, and measure on the first board.",
                     "Leakage from several transmitters adds in phase (worst case).",
                     "The receiver's linear range is set by the op-amps' ±4.2 V swing; the ADC itself has more.",
                     "Board coupling: capacitive only, into the LIM node (the most sensitive point that is not a "
                     "virtual ground); supply and ground coupling are not included.",
                     "Blind zone: the leakage decays with the transmitter's ring-down time constant Q/(π·40 kHz); the "
                     "listener is ready once its amplifier output is below 0.1 V (as tx_burst), plus 0.45 ms of "
                     "op-amp recovery if the leakage drove it past its linear range."]),
    "imaging": dict(
        fn=imaging, files=["imaging.py"], part="Array", tool="Python (end-to-end synthetic imaging)",
        title="Array: from targets to images, end to end",
        question="With everything that degrades the signal (waveguide loss, air, noise, element errors, transmit "
                 "leakage, the 24-bit ADC at 192 kSPS), do both imaging modes find targets where they are, how far "
                 "do they see, how finely do they separate two objects, and how fast?",
        why="This is what the panel is for. It ties the receiver, array and waveguide results together, chooses "
            "between the two imaging modes, and is the reference model (with test data) for the FPGA design "
            "(DESIGN_BRIEF open item 8).",
        setup="Targets in the horizontal plane: 5 cm balls and a person (levels and fall-off from sim/waveguide.py). "
              "Each channel: an 8-cycle 40 kHz ping through the transducer's resonance twice (Q 30) and the "
              "receiver's band-pass (Q 2); 0.12 V for one element pair at 1 m on the reference reflector, 3 dB "
              "waveguide loss each way, 1.3 dB/m air absorption, the outlets' directivity, calibrated element errors "
              "(±5 %, ±8°), 2.7 µV of receiver noise, then 24-bit samples at 192 kSPS. One ping: the corner element "
              "transmits, with its leakage into the 55 listeners 3 or more pitches away (leak_budget). Line by line: "
              "all 64 transmit a beam per direction (1° steps), all 64 listen. Images: baseband, delay to each "
              "pixel, sum.",
        read="Top: the four-target scene in both modes, seen from above (+ marks the true targets; dB re the "
             "brightest after range compensation (r² and air loss), as a sonar display would show it; the person is "
             "26 dB brighter than the balls). Arcs through a target are its side lobes along the range circle. Bottom left: how clearly two balls at 2 m are separated against their spacing. Bottom "
             "right: the scene cut at 2 m through the two balls at ±7° (in this phase relation one ping shows them, pushed "
             "out to ±10° by their overlap; line by line barely shows a dip).",
        assumptions=["One plane (elevation 0); the full 8 × 8 array at the waveguide face, far field.",
                     "Echo levels from the waveguide model's reference reflector and target table; a real hand "
                     "or person is not a point.",
                     "Transducer Q 30 on transmit and receive; the receiver band-pass as in rx_chain.",
                     "Noise white in 30–50 kHz, 2.7 µV rms at the element; element errors as after calibration.",
                     "Delay-and-sum with linear interpolation of the baseband signal; no apodisation, no "
                     "compounding."]),
    "mic_supply": dict(
        fn=mic_supply, files=["mic_supply.cir"], part="Microphones",
        title="Microphone supply filter",
        question="Do the ferrite bead and capacitors keep digital noise on the 3.3 V rail out of the microphones' "
                 "supply, without creating a resonance?",
        why="The MEMS microphones are sensitive to supply noise, and a ferrite with a large capacitor can resonate "
            "and amplify noise near its resonance.",
        setup="+3V3 → 600 Ω ferrite (GZ1608D601TF) → 10 µF + 8 × 100 nF at the microphones, with a typical ferrite model.",
        read="How much of the noise on +3V3 reaches the microphones, versus frequency. 0 dB = all of it, −60 dB = "
             "a thousandth."),
    "clock_si": dict(
        fn=clock_si, files=["clock_si.cir"], part="Clocks",
        title="Clocks on the board: one buffer feeding four chips",
        question="Does each clock arrive at all four chips clean, with one crossing per edge and no dangerous "
                 "overshoot?",
        why="A ringing clock can be counted twice (corrupting the TX pattern or the ADC data), and overshoot "
            "stresses the chip inputs.",
        setup="A 74LVC2G17 clock buffer drives a 60 Ω board trace with four chip inputs, 3 cm apart, at 20 MHz, "
              "with and without the 47 Ω series resistor.",
        read="The clock voltage at the farthest chip. The dotted line is where the chips decide between 0 and 1; "
             "the red bands are outside their ratings."),
    "clock_si_drive": dict(
        fn=clock_si_drive, files=["clock_si_drive.cir"], part="Clocks",
        title="Clocks from the FPGA: which FPGA drive strength?",
        question="The clocks come from the FPGA over a 15 cm ribbon cable. Which FPGA output strength gives clean "
                 "edges at our end?",
        why="The ribbon reflects the edges back and forth. The FPGA's drive strength (set in its constraints file) "
            "decides how much ringing arrives.",
        setup="FPGA output → 6 cm of FPGA-board trace → 15 cm ribbon → our clock buffer input, at 20 MHz, for "
              "three FPGA output strengths.",
        read="The clock voltage at our buffer's input for each drive strength. Same lines and bands as the board "
             "clock test."),
    "mic_clock_si": dict(
        fn=mic_clock_si, files=["mic_clock_si.cir"], part="Clocks",
        title="Mic clock: does every mic get a clean edge?",
        question="The mic clock runs 200-300 mm down the sides of the array. Does every mic see an edge within its "
                 "3 ns limit, with no false clocks?",
        why="The mics need fast clock edges (≤ 3 ns). A series resistor at the buffer only gives clean edges when "
            "the loads sit together at the far end of the trace; mics spread along the trace can see a staircase.",
        setup="A 74LVC2G17 output drives a 61 Ω (0.25 mm) board trace at 3.07 MHz: either all four mics of one "
              "side, 40 mm apart, 200 mm from the buffer, or one mic pair at the end of a 280 mm trace. The design "
              "is then repeated with the unfitted mic bus header (J9903/J9904, about 3 pF of pads) 10 mm past the "
              "pair or 30 mm before it, and with a 10 pF logic-analyser probe clipped on.",
        read="Each mic's clock voltage during one rising edge. The grey band is where the mic can't tell 0 from 1; "
             "the edge must cross it in about 1.5 ns."),
    "iso_sdout": dict(
        fn=iso_sdout, files=["iso_sdout.cir"], part="Board-to-board",
        title="ADC data to the FPGA through the board-to-board buffer",
        question="Does ADC data reach the FPGA cleanly and in time through the SN74LVC8T245 buffer and the ribbon?",
        why="The buffer (added so either board can be powered alone) drives the ribbon with an 8-15 Ω output and "
            "edges under 1 ns; without a matched series resistor the edges ring and the FPGA reads extra bits.",
        setup="ADC SDOUT → 33 Ω → 200 mm trace → buffer (IBIS figures, TI scem494) → series R → 30 mm → 15 cm "
              "ribbon → AXU3EGB trace → FPGA pin, data toggling at every 18.432 MHz BCLK; series R and the buffer's "
              "fast / typical / slow corners stepped.",
        read="The voltage at the FPGA pin for each case. Dotted line: switching point; red bands: outside the ratings."),
    "iso_sdi": dict(
        fn=iso_sdi, files=["iso_sdi.cir"], part="Board-to-board",
        title="TX data to the shift registers through the board-to-board buffer",
        question="Does TX data reach the farthest 74HCT595 cleanly and with enough set-up and hold time?",
        why="The buffer's fast output drives our board's traces to the 595s; ringing or skew against TX_SCK would "
            "shift the wrong bits in.",
        setup="FPGA (DRIVE 4) → AXU3EGB trace → ribbon → 30 mm → buffer (IBIS figures) → series R → 250 mm → 595 input; "
              "series R and the buffer's corners stepped. Timing from the datasheets' delays and the simulated flight.",
        read="The voltage at the farthest 595's data input for each case."),
    "iso_i2c": dict(
        fn=iso_i2c, files=["iso_i2c.cir"], part="Board-to-board",
        title="I2C through the TCA9517A buffers",
        question="Do the I2C lines rise fast enough on both sides of the TCA9517A, and is its panel-side low read as low?",
        why="The TCA9517A separates the FPGA's I2C from the panel's; the panel side carries all 20 chips on ADC_SCL and "
            "has a 0.5 V 'buffered low'.",
        setup="Both sides with their 2.2 kΩ pull-ups and estimated capacitance (pins from the datasheets and IBIS, "
              "traces at 1 pF/cm); the buffer as an open-drain switch, to 0 V on the FPGA side and 0.52 V on the panel side.",
        read="One release of each line from low; the dotted line is the highest voltage the panel chips read as low."),
    "wg_ducts": dict(
        fn=wg_ducts, files=["waveguide.py"], part="Waveguide", tool="Python (textbook duct acoustics)",
        title="Waveguide: which duct shape loses least, and what does it cost?",
        question="How much sound does the front waveguide lose, which shape and pitch lose least, and what does "
                 "the smaller face cost the beam?",
        why="The waveguide gathers the 64 transducers (20 mm apart) into outlets 4.1 mm apart so the beam steers "
            "without ghosts. Its ducts lose sound by friction and reflections, and the smaller face widens the "
            "beam. The design has to balance steering range, loss, height and printability.",
        setup="Every duct follows the corner duct's curve scaled to its own sideways travel (no duct crosses "
              "another): a straight 3 mm socket, a 15 mm taper from 9.8 to 4.5 mm, then arc - straight lean - arc, "
              "then a 6 mm straight exit onto the square outlet. Where neighbours crowd it the duct turns "
              "rectangular, never wider than one sound mode allows. Swept: the corner duct's largest lean, its bend "
              "radius, and the outlet pitch.",
        read="Top left: loss one way of the corner (longest) duct against its largest lean, for four bend radii; "
             "the dashed line is the centre duct. Top right: waveguide height and corner duct length (and the "
             "narrowest duct dimension, ×20). Bottom left: one row of the chosen design from the side. Bottom "
             "right: outlet pitch against the steering range without ghosts (blue) and the echo against the bare "
             "panel (red).",
        assumptions=WG_ASSUMPTIONS),
    "wg_mic": dict(
        fn=wg_mic, files=["waveguide.py"], part="Waveguide", tool="Python (textbook duct acoustics)",
        title="Waveguide: what would a duct do to a MEMS mic?",
        question="If each MEMS mic listens through its own duct to the waveguide's front face, how much signal "
                 "does it lose, and how much view does it gain?",
        why="Without a duct, the waveguide's body hides part of each mic's view, and its wall sits a few mm from "
            "the mic hole. A duct to the front face clears the view but filters the mic's 20–80 kHz band.",
        setup=f"A {MIC_DUCT_L:.0f} mm duct from the mic hole to an outlet beside the 8 × 8 outlets (the same 55° lean "
              "as the transducer ducts), closed at the mic. Five versions: 3.5 mm, 2.5 mm, 5 mm, 3.5 mm with a "
              "flared mouth, and 3.5 mm with a damping screen in the mouth.",
        read="Pressure at the mic against the same mic without a duct, over frequency. Thick lines: averaged over "
             "2 kHz; thin lines: the fine ripple of the tube's resonances. Shaded: the 20–80 kHz band the mics are "
             "used for.",
        assumptions=WG_ASSUMPTIONS),
    "pwr_input": dict(
        fn=lambda: psp_block("pwr_input"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 1, section 1: 12 V input and TPS26600 eFuse',
        question='Does the 12 V input survive plugging in, a wrong adapter (16 V, reversed) and an overload, and switch on cleanly?',
        why="The eFuse is the board's only protection against the adapter: a spike or a slow turn-off here reaches every part.",
        setup='Section 1 of `kicad/power.kicad_sch` (jack side to VIN) with the whole board as a 9.3 Ω load; the adapter behind its cable. Four runs: hot plug at 12.6 V, a 2.5 A overload, 16 V in, −12.6 V in.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_buck5": dict(
        fn=lambda: psp_block("pwr_buck5"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 1, section 2: +5V buck (TPS54302)',
        question='Does the +5V buck start without overshoot, hold +5V through load steps at any input voltage and with worst-case parts, and survive a short?',
        why="+5V feeds every other rail on the board; its overshoot limit is the TLV75733P's 6.0 V absolute maximum.",
        setup='Section 2 of `kicad/power.kicad_sch`, fed from VIN. Start-up at full and no load, load steps 0.5↔1.99 A at 11.4 V and 12.6 V and with worst-case parts, and a short.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_vdrv": dict(
        fn=lambda: psp_block("pwr_vdrv"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 1, section 4: VDRV boost (LM2731)',
        question="Does VDRV start within the gate drivers' rating, hold through a TX burst, and is a VDRV short stopped before something burns?",
        why='VDRV powers the 32 UCC27524 gate drivers (VDD 18 V recommended, 20 V absolute). A boost cannot limit a short on its output: only the eFuse can.',
        setup='Section 4 of `kicad/power.kicad_sch`, fed from VIN; for the short, sections 1 and 4 together with the adapter.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_ldo3v3": dict(
        fn=lambda: psp_block("pwr_ldo3v3"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 1, sections 3 and 5: +3V3 LDO (TLV75733P) and 3V3_MIC',
        question='Does +3V3 start cleanly, hold through load steps, limit a short, and power down without driving its input?',
        why="+3V3 feeds the ADCs' digital side, the clock buffers and (through a ferrite) the eight microphones.",
        setup='Sections 3 and 5 of `kicad/power.kicad_sch`, fed from +5V.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_boost6": dict(
        fn=lambda: psp_block("pwr_boost6"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 2, section 6: +6V5 boost (TPS61085)',
        question='Does +6V5 start cleanly, hold through load steps with worst-case parts, and what happens to the SS14 diode if +6V5 is shorted?',
        why='+6V5 feeds the +5VA LDO of the 64 receive op-amps. A boost cannot limit a short on its output.',
        setup='The boost half of section 6 of `kicad/power_analog.kicad_sch`, fed from +5V; for the short, with the +5V buck of Power 1 feeding it.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_inv6": dict(
        fn=lambda: psp_block("pwr_inv6"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 2, section 6: −6V5 inverting buck-boost (LMR33630B)',
        question='Does −6V5 start without ever going positive, hold through load steps with worst-case parts, and survive a short?',
        why='−6V5 feeds the −5VA LDO, whose input may never rise above +0.3 V.',
        setup='The inverter half of section 6 of `kicad/power_analog.kicad_sch` (with its post filter), fed from +5V.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "pwr_ldo5va": dict(
        fn=lambda: psp_block("pwr_ldo5va"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 2, section 7: ±5VA LDOs (LP38798, TPS7A3301)',
        question='Do ±5VA start and power down without either rail swinging to the wrong polarity or past its input, hold through load steps, and limit a short?',
        why='±5VA power the 64 OPA1678 receive amplifiers.',
        setup='Section 7 of `kicad/power_analog.kicad_sch`, fed from ±6V5.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS + [TPS7A3301_NOTE]),
    "pwr_ldo3v3a": dict(
        fn=lambda: psp_block("pwr_ldo3v3a"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 2, section 8: +3V3A LDO (TPS7A8400A)',
        question="Does +3V3A start within the ADCs' rating, hold through load steps, limit a short and power down cleanly?",
        why='+3V3A is the analog supply (AVDD) of the 16 ADCs: absolute maximum 3.9 V.',
        setup='Section 8 of `kicad/power_analog.kicad_sch`, fed from +5V.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS + [TPS7A84_NOTE]),
    "power_main": dict(
        fn=lambda: psp_block("power_main"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 1: the whole sheet from plug-in',
        question="Plugging in a 12.6 V adapter with the whole board at its worst-case load: does the eFuse stay on, and does every rail come up without overshooting a downstream part's rating?",
        why='The blocks interact at power-up: the buck and the VDRV boost both draw their inrush through the eFuse at once.',
        setup='All of `kicad/power.kicad_sch` (sections 1–5), the adapter behind its cable, the analog sheet as a load on +5V.',
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
    "power_analog": dict(
        fn=lambda: psp_block("power_analog"), part="Power", tool="PSpice for TI",
        files=["psp_benches.py", "pspnet.py", "psp_checks.py", "psp_queue.py"],
        title='Power 2: the whole sheet from +5V',
        question="With +5V rising and both converters, +5VA and +3V3A starting together, do the rails keep their polarity and stay within their parts' ratings for the first 2.5 ms?",
        why='The −5VA LDO and the op-amps must never see a reversed supply while ±6V5 come up at different speeds.',
        setup="All of `kicad/power_analog.kicad_sch` (sections 6–8), fed from +5V, at the worst-case loads, for the first 2.5 ms. At 2.517 ms, as −6V5 passes −2.9 V and the −5VA LDO turns on, TI's TPS7A3301 model fails to converge every time (a jump inside the model; looser tolerances do not move it), so the run stops just before. The −5VA turn-on and settling, −6V5 settling and +3V3A are proven on their own benches (`pwr_ldo5va`, `pwr_inv6`, `pwr_ldo3v3a`).",
        read='One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.',
        assumptions=PSP_ASSUMPTIONS),
}

ASSUMPTIONS = [
    "Op-amp: TI's OPA167x model (`sim/models/OPA167x.lib`): gain, bandwidth, noise, output swing, overload.",
    "Diodes (BAV99): 1N4148 junction model, the same die.",
    "Transducer (CUSP-TR80-15-2500-TH): standard electrical equivalent (Butterworth–Van Dyke) with C0 = 2.0 nF and "
    "Rm = 3 kΩ from the datasheet; its sharpness Q (20–40) is an assumption.",
    "Gate driver, clock buffers and the FPGA outputs: simple behavioural models (values in each netlist header).",
    "The channel circuit is exported from `kicad/channel.kicad_sch` at the start of every run.",
]


# ---- reports --------------------------------------------------------------------------------------
def write_report(name, spec, checks, fig, answer, err=None):
    REPORTS.mkdir(exist_ok=True)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    fails = [c for c in checks if c.status == "FAIL"]
    status = "ERROR" if err else ("FAIL" if fails else "PASS")
    lines = [f"# {spec['title']}", "", f"**Question:** {spec['question']}", ""]
    if err:
        lines += ["**Answer: the simulation did not run.**", "", "```", str(err)[:2000], "```"]
    else:
        lines += [f"**Answer ({status}):** {answer}", "",
                  "## Why it matters", "", spec["why"], "",
                  "## What is simulated", "", spec["setup"], ""]
        if fig is not None:
            fig.suptitle(spec["title"], fontsize=11)
            fig.tight_layout()
            fig.savefig(REPORTS / f"{name}.png", dpi=100)
            plt.close(fig)
            lines += ["## How to read the plot", "", spec["read"], "", f"![{spec['title']}]({name}.png)", ""]
        lines += ["## The numbers", "",
                  f"{sum(c.status == 'pass' for c in checks)} checks pass, {len(fails)} fail; "
                  f"{sum(c.status == 'info' for c in checks)} rows are for information.", "",
                  "| What | Value | Unit | Limit | OK? | What it means |", "|---|---|---|---|---|---|"]
        for c in checks:
            ok = {"pass": "yes", "FAIL": "**NO**", "info": "—"}[c.status]
            lines.append(f"| {c.label} | {fmt(c.value)} | {c.unit} | {c.limit()} | {ok} | {c.why} |")
    if not err and name in EXTRA:
        lines += [""] + EXTRA[name]
    lines += ["", "## Assumptions", "", *[f"- {a}" for a in spec.get("assumptions", ASSUMPTIONS)], "",
              f"Run {now} with {spec.get('tool', 'LTspice')} by `sim/run.py {name}`. Testbench: "
              + ", ".join(f"`sim/{f}`" for f in spec["files"]) + "."]
    (REPORTS / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return status


def write_index():
    rows = []
    for name, spec in SIMS.items():
        p = REPORTS / f"{name}.md"
        if not p.exists():
            rows.append(f"| {spec['part']} | {spec['question']} | not run yet | — |")
            continue
        text = p.read_text(encoding="utf-8")
        m = re.search(r"\*\*Answer \((\w+)\):\*\* (.*)", text)
        status, ans = (m.group(1), m.group(2)) if m else ("ERROR", "the simulation did not run")
        sentences = re.split(r"(?<=\.) (?=[A-Z])", ans)
        first = " ".join(sentences[:2]) if len(sentences[0]) < 40 and len(sentences) > 1 else sentences[0]
        rows.append(f"| {spec['part']} | [{spec['question']}]({name}.md) | {first} | **{status}** |")
    index = [
        "# Simulations: what they show", "",
        "The panel sends 40 kHz pings from its 64 transducers and listens for the echoes. Each element has its "
        "own driver (transmit) and its own amplifier and ADC channel (receive). These simulations follow that "
        "path and answer one question each; click a question for the full report with its plot.", "",
        "The transceiver channel is exported from the KiCad schematic before every run, so the results always "
        "match the current design. All of them come from `sim/run.py`.", "",
        "| Part | Question | Answer | Result |", "|---|---|---|---|", *rows, "",
        "## Run them", "",
        "```", "cd C:\\GitHub\\ultrasonic-aesa", "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe sim\\run.py",
        "```", "",
        "Add test names (for example `rx_chain tx_burst`) to run only those.", "",
        "## Look at the waveforms yourself in LTspice", "",
        "1. Run the tests once (above), so `sim\\gen\\channel.cir` exists.",
        "2. Open a testbench: `\"%LOCALAPPDATA%\\Programs\\ADI\\LTspice\\LTspice.exe\" -Run sim\\tx_burst_q20.cir`.",
        "3. LTspice runs it and opens an empty (black) plot window: it does not choose signals for you.",
        "4. Click in the black window, right-click → **Add Traces**, pick for example V(xd), V(lim), V(rx_out), "
        "then OK. Use **Plot Settings → Add Plot Pane** to give each signal its own pane.",
        "",
    ]
    (REPORTS / "README.md").write_text("\n".join(index), encoding="utf-8")


def main(names):
    if not LTSPICE.exists():
        raise SystemExit(f"LTspice not found at {LTSPICE}")
    export_channel()
    print("channel exported from KiCad -> sim/gen/channel.cir")
    for name in names or SIMS:
        spec = SIMS[name]
        try:
            checks, fig, answer = spec["fn"]()
            status = write_report(name, spec, checks, fig, answer)
        except Exception as e:  # report the failure instead of losing it
            import traceback
            status = write_report(name, spec, [], None, "", err=traceback.format_exc())
        print(f"{name}: {status} -> sim/reports/{name}.md")
    write_index()
    print("index: sim/reports/README.md")


if __name__ == "__main__":
    main(sys.argv[1:])
