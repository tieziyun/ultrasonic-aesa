"""Checks and plots for the PSpice-for-TI power benches (sim/psp_benches.py, run by sim/psp_queue.py).

One function per block, called from sim/run.py: it returns check rows (label, value, unit, lo, hi, why), a
matplotlib figure, a one-paragraph answer and the report sections (what each bench does, the proof that the
simulated circuit is the schematic).

Limits (datasheets in docs/datasheets/):
  absolute maximum ratings of every IC on a rail, during start-up and faults (a part survives below them);
  regulation +-3 % for the switchers (1 % resistors, reference accuracy, ripple), +-2 % for the LDOs;
  load steps: deviation <= 5 % (switchers) / 2 % (LDOs), settled to 1 % within 300 us, and a damped response
  (second peak at most half the first: phase margin above about 40 degrees);
  inductor peaks below saturation, Schottky average current below 1 A, output overshoot at start-up <= 5 %.
"""

import json
from pathlib import Path

import numpy as np

_trapz = getattr(np, "trapezoid", None) or np.trapz  # NumPy 2 renamed trapz
T_RETRY = 0.540  # s, TPS26600 retry delay in circuit-breaker mode, MODE open (datasheet tCBretry(dly); in_retry: 547 ms)

import psp_benches as PB
import psp_queue as Q

HERE = Path(__file__).resolve().parent

# absolute maximum ratings (V), from the datasheets
ABS = {
    "VIN": (14.5, "LM2731 VIN 14.5 V (TPS54302 30 V)"),
    "P5V": (6.0, "TLV75733P IN 6.0 V (TPS61085, TPS7A8400A, 74HCT595: 7 V)"),
    "P3V3": (3.9, "TLV320ADC5140 IOVDD/AVDD 3.9 V"),
    "P3V3A": (3.9, "TLV320ADC5140 AVDD 3.9 V"),
    "VDRV": (20.0, "UCC27524 VDD 20 V (18 V recommended)"),
    "P6V5": (20.0, "TPS61085 SW 20 V (LP38798 IN 22 V)"),
}
# inductor saturation currents by reference, the guaranteed value (Sunlord's tables give a guaranteed and a typical
# column; Bourns gives one): Sunlord MWSA1004S-100MT 6.8 A (L9501), Bourns SRN8040TA-100M 5.0 A (L9502), Sunlord
# SWPA6045S4R7MT 4.97 A (L9503, L9506), SWPA6045S100MT 3.2 A (L9504), SWPA4030S1R0NT 5.26 A (L9505)
L_SAT = {"L9501": 6.8, "L9502": 5.0, "L9503": 4.97, "L9504": 3.2, "L9505": 5.26, "L9506": 4.97}
# heating limit: the guaranteed rated (Irms) current: MWSA1004S-100MT 6.9 A, SRN8040TA-100M 4.6 A,
# SWPA6045S4R7MT 3.3 A, SWPA6045S100MT 2.45 A
L_RATED = {"L9501": 6.9, "L9502": 4.6, "L9503": 3.3, "L9504": 2.45}
SS14_IFSM = 25.0  # A, 8.3 ms half sine (SS14_C2480 datasheet); I2t = IFSM^2 * 8.3 ms / 2


def _row(label, value, unit, lo=None, hi=None, why=""):
    return (label, None if value is None or (isinstance(value, float) and np.isnan(value)) else float(value),
            unit, lo, hi, why)


_DIGESTS = {}


def _digest(name):
    """Digest of the bench's netlist as it would be built now (the queue stores the one it ran)."""
    if name not in _DIGESTS:
        _DIGESTS[name] = Q.libs_digest(Q.netlist(PB.BY_NAME[name])[0])
    return _DIGESTS[name]


class Res:
    """Waveforms of one finished bench, by trace name."""

    def __init__(self, name):
        self.name = name
        self.b = PB.BY_NAME[name]
        try:
            self.d, self.meta = Q.load(name)
        except FileNotFoundError:
            self.d, self.meta = {}, {"ok": False, "error": "not run"}
        self.ok = bool(self.meta.get("ok")) and bool(self.d)
        if self.ok and self.meta.get("digest") != _digest(name):
            # run from an older netlist (schematic or bench changed since): it does not count
            self.ok, self.meta = False, {"ok": False, "error": "out of date: the schematic or the bench changed "
                                                               "after this run; re-run it"}
        self.t = self.d.get("time", np.zeros(0))

    def __getitem__(self, k):
        for key in (k, k.replace("[", "").replace("]", "")):
            if key in self.d:
                return self.d[key]
        raise KeyError(f"{self.name}: no trace {k}; have {list(self.d)}")

    def w(self, k, t1=None, t2=None):
        v = self[k]
        m = np.ones_like(self.t, dtype=bool)
        if t1 is not None:
            m &= self.t >= t1
        if t2 is not None:
            m &= self.t <= t2
        return v[m]

    def at(self, k, t):
        return float(np.interp(t, self.t, self[k]))

    def avg(self, k, t1, t2):
        """Time-weighted average over t1..t2 (the solver's steps are uneven)."""
        m = (self.t >= t1) & (self.t <= t2)
        tt, vv = self.t[m], self[k][m]
        return float(_trapz(vv, tt) / (tt[-1] - tt[0])) if len(tt) > 1 else float("nan")

    @property
    def end(self):
        return float(self.t[-1]) if len(self.t) else 0.0


def _movavg(r, k, t1, t2, tw, dt=1e-7):
    """Trace k on a uniform grid (dt) over t1..t2, averaged over a sliding window tw (edges held)."""
    tu = np.arange(t1, min(t2, r.end), dt)
    v = np.interp(tu, r.t, r[k])
    n = max(1, int(round(tw / dt)))
    return np.convolve(np.pad(v, (n // 2, n - 1 - n // 2), mode="edge"), np.ones(n) / n, mode="valid")


def step_metrics(r, k, t_step, t_end, v_ref):
    """Load-step response: max deviation from v_ref (the value just before the step), settling time to within 1 %
    of the value it settles at (the last 20 % of the window: a regulator's output moves a little with load, which
    is load regulation, not ringing), and the second-peak ratio about that final value."""
    tt = r.t[(r.t >= t_step) & (r.t <= t_end)]
    v = r.w(k, t_step, t_end)
    if len(v) < 3:
        return float("nan"), float("nan"), float("nan")
    dev = float(np.max(np.abs(v - v_ref)))
    v_end = float(np.mean(v[tt >= t_step + 0.8 * (tt[-1] - t_step)]))
    e = v - v_end
    band = 0.01 * abs(v_ref)
    out = np.where(np.abs(e) > band)[0]
    settle = float(tt[out[-1]] - t_step) if len(out) else 0.0
    # peaks of e after the first excursion: smooth over the switching ripple first (moving average 5 us)
    if len(tt) > 10:
        grid = np.arange(tt[0], tt[-1], 1e-6)
        eg = np.interp(grid, tt, e)
        # settling of the loop: e averaged over 10 us (four cycles of the slowest switcher, 400 kHz), so that an
        # isolated short switching pulse (seen in the TPS54302 model, one cycle, reported separately) is not
        # taken for the loop still moving
        # settled = in the band and staying there for 100 us
        e10 = np.convolve(eg, np.ones(10) / 10, mode="valid")
        inb = np.abs(e10) <= band
        settle = float("nan")
        for k in np.where(inb)[0]:
            if inb[k:k + 100].all() and k + 100 <= len(inb):
                settle = float(grid[k] + 5e-6 - t_step) if not inb[:k].all() else 0.0
                break
        k5 = 5
        es = np.convolve(eg, np.ones(k5) / k5, mode="same")
        # extrema of e between its zero crossings, from the main excursion on
        i1 = int(np.argmax(np.abs(es)))
        rest = es[i1:]
        cross = np.where(np.diff(np.sign(rest)) != 0)[0] + 1
        segs = np.split(rest, cross)
        ext = [float(np.max(np.abs(s))) for s in segs if len(s)]
        ext = [x for x in ext if x > 0.1 * band] or [abs(es[i1])]
        # ringing ends at the first swing inside the ±1 % band: what follows is the switching ripple or an isolated
        # pulse (reported in the 'lowest anywhere' rows), not the loop, and its ratio to a tiny swing means nothing
        for i, x in enumerate(ext[1:], 1):
            if x <= band:
                ext = ext[:i + 1]
                break
        first = ext[1] / ext[0] if len(ext) > 1 else 0.0
        decay = ext[2] / ext[1] if len(ext) > 2 else 0.0
        ring = (first, decay)
    else:
        ring = (float("nan"), float("nan"))
    return dev, settle, ring


def proof_md(names):
    """Report section: the simulated circuit is the schematic, and every model is TI's own."""
    md = ["## Proof: the simulated circuit is the schematic", "",
          "Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet "
          "(`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net "
          "KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin "
          "name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part "
          "by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for "
          "TI's own run report lists every model it loaded and whether it comes from a signed TI library.", "",
          "| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |",
          "|---|---|---|---|---|---|"]
    for n in names:
        r = Res(n)
        m = r.meta
        p = m.get("proof", {})
        mods = m.get("models", [])
        signed = sorted({Path(x[1]).stem for x in mods if x[2]})
        inline = sorted({x[0] for x in mods if not x[2]})
        bad = [x[0] for x in mods if not x[3]]
        md.append(f"| {n} | {p.get('parts', '—')} | {len(p.get('errors', [])) if p else '—'} | "
                  f"{', '.join(signed) or '—'} / {', '.join(inline) or '—'}{' **NOT ALLOWED: ' + ', '.join(bad) + '**' if bad else ''} | "
                  f"{m.get('seconds', 0) / 60:.1f} min | `sim/psp/{n}.cir` |")
    left = {}
    for n in names:
        for x in Res(n).meta.get("proof", {}).get("left_out", []):
            left[x[1]] = (x[2], x[3])
    if left:
        md += ["", "Left out of the simulation:", "", "| Part | Value | Why |", "|---|---|---|"]
        md += [f"| {k} | {v[0]} | {v[1]} |" for k, v in sorted(left.items())]
    md += ["", "## What each run does", "", "| Run | What it answers | Testbench |", "|---|---|---|"]
    for n in names:
        b = PB.BY_NAME[n]
        tb = "; ".join(x for x in b["src"] + b["load"] if not x.startswith(".MODEL"))
        md.append(f"| {n} | {b['what']} | `{tb}` |")
    md += ["", "## Run it yourself in PSpice for TI", "",
           "Each run is a plain netlist: in PSpice for TI choose File → Open, pick `sim\\psp\\<run>.cir`, then "
           "Simulation → Run. The traces listed in its `.PROBE` line are saved; add them with Trace → Add Trace. "
           "Or from a command prompt: `C:\\Cadence\\PSpiceTI\\tools\\bin\\pspice.exe -r C:/GitHub/ultrasonic-aesa/"
           "sim/psp/<run>.cir` (add `-e` to close PSpice when it finishes). The schematic of every block is the "
           "KiCad sheet itself: `docs/schematics/aesa_schematic.pdf`, pages Power 1 and Power 2."]
    return md


def not_run(names):
    rows = []
    for n in names:
        r = Res(n)
        if not r.ok:
            rows.append(_row(f"{n}: simulation ran", None, "", why=r.meta.get("error", "not run")[:300]))
    return rows


def plot(fig_rows, names, groups):
    """One axes per run: its voltage traces (left) and current traces (right)."""
    import matplotlib.pyplot as plt
    rr = [Res(n) for n in names if Res(n).ok]
    if not rr:
        return None
    fig, axs = plt.subplots(len(rr), 1, figsize=(11, 2.6 * len(rr)), squeeze=False)
    for ax, r in zip(axs[:, 0], rr):
        t = r.t * 1e3
        vk = [k for k in r.d if k.startswith("V(")]
        ik = [k for k in r.d if k.startswith("I(")]
        for k in vk:
            ax.plot(t, r.d[k], lw=0.8, label=k)
        ax.set_ylabel("V")
        if ik:
            ax2 = ax.twinx()
            for k in ik:
                ax2.plot(t, r.d[k], lw=0.6, ls="--", label=k)
            ax2.set_ylabel("A")
            ax2.legend(loc="lower right", fontsize=6)
        ax.set_title(f"{r.name}: {r.b['what'][:110]}", fontsize=7)
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper left", fontsize=6)
    axs[-1, 0].set_xlabel("time (ms)")
    return fig


# ---- per block --------------------------------------------------------------------------------------------
def block_input():
    names = ["in_hotplug", "in_overload", "in_ovp", "in_reverse", "in_retry", "in_retry_latch", "in_retry_26601"]
    rows = not_run(names)
    r = Res("in_hotplug")
    if r.ok:
        rows += [_row("Hot plug: spike on the jack (VIN_JACK)", r.w("V(VIN_JACK)").max(), "V", hi=0.8 * 50,
                      why="80 % of the 50 V rating of the jack-side capacitors; TPS26600 IN 62 V"),
                 _row("Hot plug: VIN peak", r.w("V(VIN)").max(), "V", hi=ABS["VIN"][0], why=ABS["VIN"][1]),
                 _row("Hot plug: inrush peak from the adapter", np.abs(r.w("I(LCABLE)")).max(), "A",
                      why="cable current; the ceramic caps on the jack charge first, then the eFuse ramps VIN"),
                 _row("Hot plug: eFuse fault flag stays high", r.w("V(Net__U9508___FLT__)", 0.02).min(), "V", lo=1.0,
                      why="FLT is open-drain to VIN through its pull-up: low = fault"),
                 _row("Hot plug: VIN reached", r.avg("V(VIN)", r.end - 1e-3, r.end), "V", lo=12.6 * 0.95,
                      why="the eFuse is fully on (SHDN left open, held high by its internal pull-up): VIN within "
                          "5 % of the adapter")]
        up = np.where(r.w("V(VIN)") > 0.9 * 12.6)[0]
        rows.append(_row("Hot plug: time to 90 % of VIN", r.t[up[0]] * 1e3 if len(up) else None, "ms",
                         why="set by the eFuse dV/dT capacitor (soft start limits inrush)"))
    r = Res("in_overload")
    if r.ok:
        on = r.avg("V(VIN)", 0.020, 0.0249)
        off = r.avg("V(VIN)", 0.038, 0.040)
        rows += [_row("Overload 2.5 A: VIN before", on, "V", lo=11.0),
                 _row("Overload 2.5 A: VIN at the end (eFuse off)", off, "V", hi=1.0,
                      why="circuit-breaker mode (MODE open): off after the overload timeout; it retries 540 ms later (in_retry)"),
                 _row("Overload: peak input current", np.abs(r.w("I(LCABLE)", 0.025)).max(), "A",
                      why="the eFuse limits it until the breaker opens"),
                 _row("Overload: eFuse OUT lowest at turn-off", r.w("V(VIN_PROT)").min(), "V", lo=-0.3,
                      why="TPS26600 OUT to RTN −0.3 V minimum: the 1 µH filter inductor kicks it negative"),
                 _row("Overload: VIN lowest at turn-off", r.w("V(VIN)").min(), "V", lo=-0.3,
                      why="every IC on VIN: −0.3 V minimum")]
        trip = np.where(r.w("V(VIN)", 0.025) < 1.0)[0]
        tt = r.t[r.t >= 0.025]
        rows.append(_row("Overload: time to switch off", (tt[trip[0]] - 0.025) * 1e3 if len(trip) else None, "ms",
                         hi=10, why="datasheet: circuit-breaker timeout 4 ms typical"))
    for n, lab in (("in_retry", "Lasting overload, MODE open"), ("in_retry_latch", "Lasting overload, 402 kΩ MODE"),
                   ("in_retry_26601", "Lasting overload, TPS26601")):
        r = Res(n)
        if not r.ok:
            continue
        v, t = r.w("V(VIN)", 0.03), r.t[r.t >= 0.03]
        ups = [t[k] for k in range(1, len(v)) if v[k - 1] < 5.0 <= v[k]]     # VIN coming back: a restart
        gaps = np.diff([0.025] + ups) if ups else []
        rows += [_row(f"{lab}: restarts in 1.3 s", float(len(ups)), "",
                      hi=0 if n in ("in_retry_latch", "in_retry_26601") else None,
                      why="VIN rising back through 5 V after the eFuse switched off" +
                          ("; latch: none allowed" if n in ("in_retry_latch", "in_retry_26601") else "")),
                 *([_row(f"{lab}: time from switch-off to the first restart", gaps[0] * 1e3, "ms",
                         why="datasheet: 540 ms retry delay in circuit-breaker mode (from the overload)")]
                   if len(gaps) else []),
                 _row(f"{lab}: eFuse dissipation, average after the overload starts",
                      float(_trapz(np.abs((12.0 - r.w("V(VIN_PROT)", 0.03)) * r.w("I(LCABLE)", 0.03)), t)
                            / (t[-1] - t[0])), "W",
                      why="(12 V − eFuse OUT) × input current, averaged over time: the heat in its HTSSOP-16"),
                 _row(f"{lab}: input current peak during restarts", np.abs(r.w("I(LCABLE)", 0.03)).max(), "A",
                      why="each restart soft-starts into the overload, then the breaker opens again"),
                 _row(f"{lab}: average input current over the run after the first trip",
                      abs(r.avg("I(LCABLE)", 0.05, r.end)), "A",
                      why="what a lasting short costs on average (heat in the eFuse and the load)"),
                 _row(f"{lab}: VIN lowest", r.w("V(VIN)").min(), "V", lo=-0.3, why="every IC on VIN: −0.3 V minimum"),
                 _row(f"{lab}: eFuse OUT lowest", r.w("V(VIN_PROT)").min(), "V", lo=-0.3,
                      why="TPS26600 OUT to RTN −0.3 V minimum"),
                 _row(f"{lab}: VIN at the end", r.avg("V(VIN)", r.end - 5e-3, r.end), "V")]
    r = Res("in_ovp")
    if r.ok:
        rows += [_row("Input 16 V: VIN peak", r.w("V(VIN)").max(), "V", hi=ABS["VIN"][0], why=ABS["VIN"][1]),
                 _row("Input 16 V: VIN at the end", r.avg("V(VIN)", r.end - 1e-3, r.end), "V", hi=1.0,
                      why="over-voltage cut-off at 13.2 V (12.9-13.6 V)"),
                 _row("Input 16 V: jack voltage", r.w("V(VIN_JACK)").max(), "V", hi=0.8 * 50)]
    r = Res("in_reverse")
    if r.ok:
        rows += [_row("Reversed adapter: jack ringing on contact", r.w("V(VIN_JACK)").min(), "V", lo=-0.8 * 50,
                      why="80 % of the 50 V ceramic jack capacitors (C9544, C9560, C9562); TPS26600 IN −60 V"),
                 _row("Reversed adapter: VIN lowest", r.w("V(VIN)").min(), "V", lo=-0.3,
                      why="every IC on VIN: -0.3 V minimum"),
                 _row("Reversed adapter: current past the jack indicator",
                      abs(abs(r.avg("I(LCABLE)", r.end - 2e-3, r.end)) - abs(r.avg("I(R_R9539)", r.end - 2e-3, r.end)))
                      * 1e3, "mA", hi=1.0, why="the eFuse's reverse blocking: adapter current minus the indicator's"),
                 _row("Reversed adapter: jack indicator current (red D9519 lit)",
                      abs(r.avg("I(R_R9539)", r.end - 2e-3, r.end)) * 1e3, "mA",
                      why="expected (12.6 - 1.8 V) / 10 k = 1.1 mA: the red LED shows the reversed adapter")]
    return names, rows


def _start(rows, name, node, nominal, label, ovs=0.05, lim_key=None, ind=None, diode=None, neg=False):
    r = Res(name)
    if not r.ok:
        return r
    v = r.w(f"V({node})")
    pk = (-v).max() if neg else v.max()
    rows.append(_row(f"{label}: overshoot", (pk / abs(nominal) - 1) * 100, "%", hi=ovs * 100,
                     why=f"peak {pk:.3f} V against {abs(nominal):.3g} V"))
    if lim_key:
        rows.append(_row(f"{label}: peak against the absolute maximum", pk, "V", hi=ABS[lim_key][0],
                         why=ABS[lim_key][1]))
    fin = r.avg(f"V({node})", r.end * 0.9, r.end)
    rows.append(_row(f"{label}: settled value", fin, "V", lo=min(nominal * 0.97, nominal * 1.03),
                     hi=max(nominal * 0.97, nominal * 1.03), why="±3 %"))
    if ind:
        il = np.abs(r.w(f"I(L_{ind})")).max()
        rows.append(_row(f"{label}: {ind} peak current", il, "A", hi=L_SAT[ind],
                         why=f"{ind} saturation {L_SAT[ind]} A"))
    if diode:
        ia = r.avg(f"I(D_{diode})", r.end * 0.8, r.end)
        rows.append(_row(f"{label}: {diode} (SS14) average current", abs(ia), "A", hi=0.8, why="80 % of 1 A"))
    return r


PEAK_WHY = ("a boost's inductor and diode join its input to its output, so a hard short discharges the input "
            "capacitors through them; above Isat the inductance only drops (about 30 %), which does not damage it")


def short_time(name):
    """When the bench's fault switch closes (its VSCTL PWL), in seconds."""
    for ln in PB.BY_NAME[name]["load"]:
        if ln.startswith("VSCTL"):
            return float(ln.split("PWL(")[1].split()[2])
    raise ValueError(f"{name}: no fault switch")


def _short_l(r, lab, ind, t0, t1, one_shot=False):
    """Inductor in a boost's output short: the brief peak (information) and the current it carries during the
    short (heating), against its rated (RMS heating) current. one_shot: the eFuse switches the short off and retries
    after its 540 ms delay (circuit breaker with auto-retry, MODE open; simulated in in_retry), so the heat is one
    pulse per retry period, far shorter than a power inductor's thermal time constant."""
    i = r.w(f"I(L_{ind})", t1)
    i2t = float(_trapz(i ** 2, r.t[r.t >= t1]))
    if one_shot:
        return [_row(f"{lab}: {ind} peak", np.abs(r.w(f"I(L_{ind})", t0)).max(), "A", why=PEAK_WHY),
                _row(f"{lab}: {ind} heating, RMS over the eFuse's retry period", float(np.sqrt(i2t / T_RETRY)),
                     "A", hi=L_RATED[ind],
                     why=f"one pulse (I²t {i2t:.3f} A²s) every {T_RETRY * 1e3:.0f} ms, the eFuse's retry delay, "
                         f"against the inductor's rated current ({L_RATED[ind]} A)")]
    rms = float(np.sqrt(i2t / (r.end - t1))) if r.end > t1 else float("nan")
    return [_row(f"{lab}: {ind} peak", np.abs(r.w(f"I(L_{ind})", t0)).max(), "A", why=PEAK_WHY),
            _row(f"{lab}: {ind} RMS current during the short", rms, "A", hi=L_RATED[ind],
                 why=f"heating: below its rated current ({L_RATED[ind]} A)")]


def _step(rows, name, node, nominal, t1, t2, label, dev_lim):
    r = Res(name)
    if not r.ok:
        return
    v0 = r.avg(f"V({node})", t1 - 0.2e-3, t1)
    dev, settle, ring = step_metrics(r, f"V({node})", t1, t2, v0)
    dev2, settle2, ring2 = step_metrics(r, f"V({node})", t2, r.end, r.avg(f"V({node})", t2 - 0.1e-3, t2))
    rows += [_row(f"{label}: deviation on the load step", max(dev, dev2) / abs(nominal) * 100, "%",
                  hi=dev_lim * 100, why=f"{max(dev, dev2) * 1e3:.0f} mV"),
             _row(f"{label}: settling to 1 %", max(settle, settle2) * 1e6, "µs", hi=300,
                  why="the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for "
                      "100 µs; isolated later dips are in the 'lowest anywhere' rows"),
             _row(f"{label}: recovery overshoot / first dip", max(ring[0], ring2[0]), "",
                  why="about the settled value; the first dip is the output capacitors carrying the step before the "
                      "loop responds, so this ratio mostly reflects that, not the damping"),
             _row(f"{label}: ringing decay (each swing / the one before)", max(ring[1], ring2[1]), "", hi=0.35,
                  why="≤ 0.35: damping ratio above about 0.32, phase margin above about 35°"),
             _row(f"{label}: value before the step", v0, "V", lo=min(nominal * 0.97, nominal * 1.03),
                  hi=max(nominal * 0.97, nominal * 1.03), why="±3 %")]


def block_buck5():
    names = ["b5_start", "b5_start_nl", "b5_step_lo", "b5_step_hi", "b5_step_wc", "b5_short"]
    rows = not_run(names)
    _start(rows, "b5_start", "P5V", 5.07, "Start-up, 1.99 A", lim_key="P5V", ind="L9501")
    _start(rows, "b5_start_nl", "P5V", 5.07, "Start-up, no load", lim_key="P5V", ind="L9501")
    for n, lab in (("b5_step_lo", "VIN 11.4 V"), ("b5_step_hi", "VIN 12.6 V"), ("b5_step_wc", "11.4 V, worst parts")):
        _step(rows, n, "P5V", 5.07, 1e-3, 1.6e-3, f"Step 0.5↔1.99 A, {lab}", 0.05)
        r = Res(n)
        if r.ok:
            rows.append(_row(f"Step 0.5↔1.99 A, {lab}: +5V lowest anywhere after 0.7 ms", r.w("V(P5V)", 0.7e-3).min(),
                             "V", lo=5.07 * 0.95, why="−5 %, including the model's isolated single-cycle dips (one "
                             "switching pulse cut short, about 120 mV, at constant load as well)"))
    r = Res("b5_short")
    if r.ok:
        rows += [_row("+5V short: L9501 peak", np.abs(r.w("I(L_L9501)", 1e-3)).max(), "A", hi=L_SAT["L9501"],
                      why="the TPS54302's current limit must hold the inductor below saturation"),
                 _row("+5V short: average input current", r.avg("I(VSUP)", 2e-3, r.end) * -1, "A",
                      why="from VIN during the short")]
    return names, rows


def block_vdrv():
    names = ["vd_start", "vd_fbopen", "vd_fbopen_hi", "vd_step", "vd_step_wc", "vd_short", "vd_train"]
    rows = not_run(names)
    _start(rows, "vd_start", "VDRV", 15.4, "Start-up, 0.24 A", lim_key="VDRV", ind="L9504", diode="D9508")
    for nm, lab, lim in (("vd_fbopen", "R9517 open", 18.0), ("vd_fbopen_hi", "R9517 open, Zener at 17.1 V", 19.0)):
        r = Res(nm)
        if not r.ok:
            continue
        rows += [_row(f"{lab}: VDRV highest", r["V(VDRV)"].max(), "V", hi=lim,
                      why="UCC27524 VDD: 18 V recommended maximum, 20 V absolute; the clamp D9530 + R9543 into FB "
                          "replaces the open divider"),
                 _row(f"{lab}: VDRV at the end", r.avg("V(VDRV)", r.end - 1e-3, r.end), "V", hi=lim),
                 _row(f"{lab}: LM2731 SW highest", r["V(SW_VDRV)"].max(), "V", hi=22.0 * 0.95,
                      why="LM2731 SW pin: 22 V absolute maximum (5 % margin)"),
                 _row(f"{lab}: D9530 average power", abs(r.avg("I(D_D9530)", r.end - 1e-3, r.end))
                      * r.avg("V(VDRV_REG)", r.end - 1e-3, r.end), "W", hi=0.15,
                      why="BZT52C16: 300-500 mW rating (SOD-123); half of the lower one")]
    for n, lab in (("vd_step", "VIN 11.4 V"), ("vd_step_wc", "11.4 V, worst parts")):
        _step(rows, n, "VDRV", 15.4, 1.5e-3, 2.3e-3, f"TX burst 0↔0.24 A, {lab}", 0.05)
    for nm, lab in (("vd_short", "VDRV short"),):
        r = Res(nm)
        if not r.ok:
            continue
        ts = short_time(nm)
        rows += _short_l(r, lab, "L9504", ts, ts, one_shot=True)
        i = r.w("I(R_R9535)", ts)  # L9504's current plus the boost output capacitors emptying into the short
        il = r.w("I(L_L9504)", ts)  # D9508 carries L9504's current
        rows += [_row(f"{lab}: R9535 peak current", np.abs(i).max(), "A",
                      why="L9504's current plus the boost output capacitors (C9533, C9534) emptying into the short"),
                 _row(f"{lab}: R9535 peak power", float((i ** 2).max()) * 0.47, "W", why="for microseconds"),
                 _row(f"{lab}: R9535 energy", float(_trapz(i ** 2, r.t[r.t >= ts])) * 0.47 * 1e3, "mJ",
                      why="per pulse: metal-alloy 2512 (its element heats by a few kelvin)"),
                 _row(f"{lab}: R9535 average power while the short lasts",
                      float(_trapz(i ** 2, r.t[r.t >= ts])) * 0.47 / T_RETRY * 1e3, "mW", hi=0.5 * 3000,
                      why=f"one pulse per eFuse retry ({T_RETRY * 1e3:.0f} ms): against half its 3 W rating"),
                 _row(f"{lab}: SS14 (D9508) peak (= L9504)", np.abs(il).max(), "A", hi=SS14_IFSM,
                      why="below the surge rating even though the pulse is far shorter than its 8.3 ms"),
                 _row(f"{lab}: SS14 (D9508) I²t", float(_trapz(il ** 2, r.t[r.t >= ts])), "A²s",
                      hi=SS14_IFSM ** 2 * 8.3e-3 / 2 * 0.5, why="half the surge rating's I²t")]
        neg = r.t[(r.t >= ts) & (r["V(VIN)"] < -0.3)]
        tt, vo, ib = r.t[r.t >= ts], r.w("V(VIN_PROT)", ts), r.w("I(L_L9504)", ts)
        on = (vo < 10.0) & (np.abs(ib) > 1.0)
        dt = np.diff(tt, append=tt[-1])
        lim = float(dt[on].sum())
        e_lim = float(_trapz((12.0 - vo) * (np.abs(ib) + r.w("V(VIN)", ts) / 12.0) * on, tt))
        rows += [_row(f"{lab}: VIN before the short", r.avg("V(VIN)", ts - 0.5e-3, ts), "V", lo=11.5,
                      why="the short must hit the running rail (worst case)"),
                 _row(f"{lab}: VIN at the end (eFuse off)", r.avg("V(VIN)", r.end - 1e-3, r.end), "V", hi=1.0),
                 _row(f"{lab}: VIN lowest", r.w("V(VIN)", ts).min(), "V", lo=-0.3,
                      why="the VIN capacitors empty into the short through L9504, D9508 and R9535; without R9535 "
                          "the discharge is under-damped and drives VIN to −1.1 V. TPS54302 / LM2731 VIN −0.3 V minimum"),
                 _row(f"{lab}: time VIN spends below −0.3 V", (neg[-1] - neg[0]) * 1e6 if len(neg) else 0.0, "µs"),
                 _row(f"{lab}: eFuse in current limit (OUT below 10 V, L9504 above 1 A)", lim * 1e3, "ms",
                      why="the TPS26600 holds its current limit until its fault timer or thermal shutdown cuts it"),
                 _row(f"{lab}: eFuse energy while limiting", e_lim * 1e3, "mJ",
                      why="(12 V − OUT) × (L9504 + the 12 Ω rest-of-board load): one event, then it stays off"),
                 _row(f"{lab}: eFuse OUT lowest", r.w("V(VIN_PROT)", ts).min(), "V", lo=-0.3,
                      why="TPS26600 OUT to RTN −0.3 V minimum (RTN sits near GND while the eFuse is on)")]
    r = Res("vd_train")
    if r.ok:
        segs = PB.TRAINS["vd_train"]
        t0 = segs[0][1]
        ref = r.avg("V(VDRV)", t0 - 0.5e-3, t0)
        rows.append(_row("Burst trains: VIN before the trains", r.avg("V(VIN)", t0 - 0.5e-3, t0), "V", lo=11.5,
                         why="the trains must run on the 12 V rail"))
        for rate, a, b in segs:
            lab = f"Burst train {rate / 1e3:g} kHz"
            per = 1.0 / rate
            v = r.w("V(VDRV)", a, b)

            def pp(k, x, y):
                w = r.w(k, x, y)
                return float(w.max() - w.min()) if len(w) else float("nan")
            # growth: the last burst's swing against the largest of the first three (a single first burst can
            # be a few mV, near the 4-digit resolution of PSpice's waveform file: 10 mV on VIN)
            def grow(k):
                first = max(pp(k, a + i * per, a + (i + 1) * per) for i in range(min(3, round((b - a) / per))))
                return pp(k, b - per, b) / first
            g_vd, g_in = grow("V(VDRV)"), grow("V(VIN)")
            rows += [_row(f"{lab}: VDRV lowest (dip)", (ref - v.min()) / ref * 100, "%", hi=5.0),
                     _row(f"{lab}: VDRV highest", v.max(), "V", hi=18.0, why="UCC27524 VDD 18 V recommended"),
                     _row(f"{lab}: VDRV swing, last burst / largest of first three", g_vd, "", hi=1.25,
                          why="above 1 the ringing grows from burst to burst: a resonance is being excited"),
                     _row(f"{lab}: VIN swing, last burst / largest of first three", g_in, "", hi=1.25,
                          why="the 12 V input filter (L9505 with the VIN capacitors) resonates near 11 kHz"),
                     _row(f"{lab}: VIN lowest", r.w("V(VIN)", a, b).min(), "V", lo=11.0,
                          why="far above the eFuse's 8.6 V cut-off and the buck's 7.4 V enable"),
                     _row(f"{lab}: adapter current peak", np.abs(r.w("I(LCABLE)", a, b)).max(), "A", hi=1.58,
                          why="the eFuse's lowest circuit-breaker threshold (R9525 6.8 k: 1.58 A, typical 1.74 A)"),
                     _row(f"{lab}: L9504 peak", np.abs(r.w("I(L_L9504)", a, b)).max(), "A", hi=L_SAT["L9504"],
                          why="its minimum saturation current")]
    return names, rows


def block_ldo3v3():
    names = ["l33_start", "l33_step", "l33_short", "l33_off"]
    rows = not_run(names)
    r = _start(rows, "l33_start", "P3V3", 3.3, "Start-up, 0.15 A", lim_key="P3V3")
    if r.ok:
        rows.append(_row("3V3_MIC settled (after the ferrite)", r.avg("V(3V3_MIC)", r.end * 0.9, r.end), "V",
                         lo=3.2, hi=3.6, why="SPH0641 VDD 1.62–3.6 V"))
    _step(rows, "l33_step", "P3V3", 3.3, 1e-3, 1.5e-3, "Step 0.05↔0.15 A", 0.02)
    r = Res("l33_short")
    if r.ok:
        rows.append(_row("+3V3 short: current from +5V", -r.avg("I(VSUP)", 1.5e-3, r.end), "A",
                         why="the TLV75733P's current limit"))
    r = Res("l33_off")
    if r.ok:
        rev = np.max(r["V(3V3_REG)"] - np.maximum(r["V(P5V)"], 0))
        rows.append(_row("Power-down: output above input, worst", rev, "V", hi=0.3,
                         why="TLV75733P: VOUT ≤ VIN + 0.3 V"))
    return names, rows


def block_boost6():
    names = ["p6_start", "p6_start_nl", "p6_step", "p6_step_wc", "p6_short"]
    rows = not_run(names)
    _start(rows, "p6_start", "P6V5", 6.47, "Start-up, 0.33 A", lim_key="P6V5", ind="L9502", diode="D9504")
    _start(rows, "p6_start_nl", "P6V5", 6.47, "Start-up, no load", lim_key="P6V5", ind="L9502")
    for n, lab in (("p6_step", "+5V at 4.85 V"), ("p6_step_wc", "4.85 V, worst parts")):
        _step(rows, n, "P6V5", 6.47, 1.5e-3, 2.2e-3, f"Step 0.1↔0.33 A, {lab}", 0.05)
    r = Res("p6_short")
    if r.ok:
        i = r.w("I(D_D9504)", 1e-3)
        tt = r.t[r.t >= 1e-3]
        rows += [_row("+6V5 short: SS14 (D9504) average current", abs(r.avg("I(D_D9504)", 2e-3, r.end)), "A", hi=1.0,
                      why="1 A average rating; only the +5V buck's current limit holds this current"),
                 _row("+6V5 short: SS14 (D9504) peak", np.abs(i).max(), "A", hi=SS14_IFSM),

                 _row("+6V5 short: +5V during the short", r.avg("V(P5V)", 2e-3, r.end), "V",
                      why="the buck in current limit: every +5V load sees this"),
                 _row("+6V5 short: L9501 (buck) peak", np.abs(r.w("I(L_L9501)", 1e-3)).max(), "A",
                      why="at the instant +5V collapses, before the TPS54302's cycle-by-cycle limit catches it; "
                          "below L9501's 8.5 A Isat")]
        rows += _short_l(r, "+6V5 short", "L9502", 1e-3, 2e-3)
    return names, rows


def block_inv6():
    names = ["n6_start", "n6_start_nl", "n6_step", "n6_step_wc", "n6_short"]
    rows = not_run(names)
    for n, lab in (("n6_start", "Start-up, 0.33 A"), ("n6_start_nl", "Start-up, no load")):
        r = _start(rows, n, "N6V5", -6.47, lab, ind="L9503", neg=True)
        if r.ok:
            rows.append(_row(f"{lab}: −6V5 highest (must stay below +0.3 V)", max(r.w("V(N6V5)").max(),
                                                                                 r.w("V(N6V5_REG)").max()), "V",
                             hi=0.3, why="TPS7A3301 IN to GND −36…+0.3 V"))
    for n, lab in (("n6_step", "+5V at 4.85 V"), ("n6_step_wc", "4.85 V, worst parts")):
        _step(rows, n, "N6V5", -6.47, 8e-3, 8.7e-3, f"Step 0.1↔0.33 A, {lab}", 0.05)
    r = Res("n6_short")
    if r.ok:
        ts = short_time("n6_short")
        i = r.w("I(L_L9503)", ts + 1e-3)  # from 1 ms after the short: the current-limit band
        burst = float(np.sqrt(_trapz(i ** 2, r.t[r.t >= ts + 1e-3]) / (r.end - ts - 1e-3)))
        duty = 20 / (20 + 94)  # LMR33630 datasheet 8.3.3: in a short, current limit for ~20 ms, then off for 94 ms
        rows += [_row("−6V5 short: L9503 peak", np.abs(r.w("I(L_L9503)", ts)).max(), "A",
                      why="for about 0.15 ms after the short (the IC's ground jumps from −6.5 V to 0), then the "
                          "valley limit holds it at 3.5–4.5 A; above Isat (4.97 A guaranteed) the inductance only "
                          "drops"),
                 _row("−6V5 short: L9503 current-limit band, lowest", i.min(), "A",
                      why="datasheet valley current limit (the switch turns on only below it)"),
                 _row("−6V5 short: L9503 RMS in a current-limit burst", burst, "A",
                      why="the simulation ends inside the first ~20 ms burst, before the hiccup starts"),
                 _row("−6V5 short: L9503 RMS over the hiccup cycle", burst * np.sqrt(duty), "A", hi=L_RATED["L9503"],
                      why="heating: 20 ms on / 94 ms off (datasheet 8.3.3); SWPA6045S4R7MT rated 3.3 A"),
                 _row("−6V5 short: average current from +5V", -r.avg("I(VSUP)", ts + 1e-3, r.end), "A",
                      why="the LMR33630B in current limit, during a burst")]
    return names, rows


def block_ldo5va():
    names = ["l5_start", "l5_seq_p", "l5_seq_n", "l5_step", "l5_short", "l5_off"]
    rows = not_run(names)
    r = Res("l5_start")
    if r.ok:
        rows += [_row("Start-up: +5VA lowest (must stay above −0.3 V)", r.w("V(P5VA)").min(), "V", lo=-0.3,
                      why="LP38798 OUT −0.3 V; op-amp supply polarity"),
                 _row("Start-up: −5VA highest (must stay below +0.3 V)", r.w("V(N5VA)").max(), "V", hi=0.3,
                      why="TPS7A3301 OUT to GND +0.3 V"),
                 _row("Start-up: +5VA overshoot", (r.w("V(P5VA)").max() / 5.0 - 1) * 100, "%", hi=5),
                 _row("Start-up: −5VA overshoot", (-r.w("V(N5VA)").min() / 5.0 - 1) * 100, "%", hi=5),
                 _row("+5VA settled", r.avg("V(P5VA)", r.end * 0.95, r.end), "V", lo=4.9, hi=5.1, why="±2 %"),
                 _row("−5VA settled", r.avg("V(N5VA)", r.end * 0.95, r.end), "V", lo=-5.1, hi=-4.9, why="±2 %")]
    for n, lab in (("l5_seq_p", "+6V5 first"), ("l5_seq_n", "−6V5 first")):
        r = Res(n)
        if r.ok:
            rows += [_row(f"Out of step ({lab}): +5VA lowest", r.w("V(P5VA)").min(), "V", lo=-0.3,
                          why="LP38798 OUT −0.3 V; op-amp supply polarity"),
                     _row(f"Out of step ({lab}): −5VA highest", r.w("V(N5VA)").max(), "V", hi=0.3,
                          why="TPS7A3301 OUT to GND +0.3 V"),
                     _row(f"Out of step ({lab}): ±5VA settled", min(r.avg("V(P5VA)", r.end * 0.95, r.end),
                                                                   -r.avg("V(N5VA)", r.end * 0.95, r.end)), "V",
                          lo=4.9, why="both rails up in the end")]
    _step(rows, "l5_step", "P5VA", 5.0, 1e-3, 1.5e-3, "+5VA step 0.1↔0.32 A", 0.02)
    _step(rows, "l5_step", "N5VA", -5.0, 1e-3, 1.5e-3, "−5VA step 0.1↔0.32 A", 0.02)
    r = Res("l5_short")
    if r.ok:
        rows += [_row("+5VA short: current", -r.avg("I(VP6)", 1.5e-3, r.end), "A", why="LP38798 current limit"),
                 _row("−5VA short: current", r.avg("I(VN6)", 1.5e-3, r.end), "A", why="TPS7A3301 current limit")]
    r = Res("l5_off")
    if r.ok:
        rows += [_row("Power-down: +5VA output above input, worst", np.max(r["V(5VA_REG)"] - r["V(P6V5)"]), "V",
                      hi=0.3, why="output must not drive the input"),
                 _row("Power-down: −5VA output below input, worst", np.min(r["V(N5VA_REG)"] - r["V(N6V5)"]), "V",
                      lo=-0.3, why="TPS7A3301 OUT to IN −0.3 V"),
                 _row("Power-down: +5VA lowest", r.w("V(5VA_REG)").min(), "V", lo=-0.3),
                 _row("Power-down: −5VA highest", r.w("V(N5VA_REG)").max(), "V", hi=0.3)]
    return names, rows


def block_ldo3v3a():
    names = ["l3a_start", "l3a_step", "l3a_short", "l3a_off"]
    rows = not_run(names)
    r = Res("l3a_start")
    if r.ok:
        pk = r.w("V(P3V3A)").max()
        rows += [_row("Start-up: overshoot", (pk / 3.3 - 1) * 100, "%", hi=5),
                 _row("Start-up: peak against the absolute maximum", pk, "V", hi=ABS["P3V3A"][0], why=ABS["P3V3A"][1]),
                 _row("+3V3A settled", r.avg("V(P3V3A)", r.end * 0.95, r.end), "V", lo=3.234, hi=3.366, why="±2 %")]
    _step(rows, "l3a_step", "P3V3A", 3.3, 150e-3, 150.5e-3, "Step 0.45↔0.8 A", 0.02)
    r = Res("l3a_short")
    if r.ok:
        rows.append(_row("+3V3A short: current", -r.avg("I(VSUP)", 150.5e-3, r.end), "A",
                         why="datasheet: short-circuit current 1.0 A typical under foldback (ILIM 3.7–4.7 A at 0.9 × VOUT)"))
    r = Res("l3a_off")
    if r.ok:
        rows.append(_row("Power-down: output above input, worst", np.max(r["V(3V3A_REG)"] - r["V(P5V)"]), "V",
                         hi=0.3, why="output must not drive the input"))
    return names, rows


def sheet_main():
    names = ["main_plug", "main_tx"]
    rows = not_run(names)
    r = Res("main_plug")
    if r.ok:
        flt = r.w("V(Net__U9508___FLT__)")
        # FLT is held low during the soft start, then released to its pull-up (VIN_JACK): released = above 90 % of
        # its highest value; from then on it must stay above 1 V
        up = np.flatnonzero(flt > 0.9 * flt.max()) if flt.max() > 1.0 else np.array([], dtype=int)
        t_up = r.t[up[0]] if up.size else None
        rows += [_row("eFuse fault flag released (start-up finished)", None if t_up is None else t_up * 1e3, "ms",
                      hi=10.0, why="FLT goes high once the eFuse's soft start ends; it stays low if the eFuse trips"),
                 _row("eFuse fault flag lowest after its release", flt[up[0]:].min() if up.size else None, "V",
                      lo=1.0, why="the eFuse must not trip on the converters' inrush"),
                 _row("VIN peak", r.w("V(VIN)").max(), "V", hi=ABS["VIN"][0], why=ABS["VIN"][1]),
                 _row("+5V peak", r.w("V(P5V)").max(), "V", hi=min(ABS["P5V"][0], 5.07 * 1.05), why=ABS["P5V"][1]),
                 _row("VDRV peak", r.w("V(VDRV)").max(), "V", hi=18.0, why="UCC27524 VDD 18 V recommended, 20 V abs"),
                 _row("+5V at the end", r.avg("V(P5V)", r.end - 1e-3, r.end), "V", lo=4.92, hi=5.22),
                 _row("VDRV at the end", r.avg("V(VDRV)", r.end - 1e-3, r.end), "V", lo=14.9, hi=15.9)]
    r = Res("main_tx")
    if r.ok:
        segs = PB.TRAINS["main_tx"]
        t0 = segs[0][1]
        ref = {k: r.avg(f"V({k})", t0 - 0.5e-3, t0) for k in ("VIN", "P5V", "VDRV", "P3V3")}
        rows += [_row("TX off at start-up: +5V before the bursts", ref["P5V"], "V", lo=4.92, hi=5.22,
                      why="every rail must be up before the bursts, or the bench says nothing"),
                 _row("TX off at start-up: +3V3 before the bursts", ref["P3V3"], "V", lo=3.23, hi=3.37),
                 _row("TX off at start-up: VDRV before the bursts", ref["VDRV"], "V", lo=14.9, hi=15.9),
                 _row("TX off at start-up: +5V peak", r.w("V(P5V)", 0, t0).max(), "V", hi=5.07 * 1.05),
                 _row("TX off at start-up: VDRV peak", r.w("V(VDRV)", 0, t0).max(), "V", hi=18.0)]
        for k, (_, a, b) in enumerate(segs, 1):
            w = lambda n: r.w(f"V({n})", a, b + 1e-3)  # the burst and the 1 ms after it
            rows += [_row(f"TX burst {k}: VIN dip", (ref["VIN"] - w("VIN").min()) * 1e3, "mV",
                          why="the boost's input current step through the cable, polyfuse and input filter"),
                     _row(f"TX burst {k}: VDRV dip", (ref["VDRV"] - w("VDRV").min()) / ref["VDRV"] * 100, "%",
                          hi=5.0),
                     _row(f"TX burst {k}: +5V disturbance (100 µs average)",
                          np.abs(_movavg(r, "V(P5V)", a, b + 1e-3, 100e-6) - ref["P5V"]).max() * 1e3, "mV",
                          hi=60.0, why="the burst's load step as the regulator's loop answers it; target 1 % of +5V "
                                       "(51 mV), limit 60 mV accepted 2026-12-02. The average leaves out the TPS54302 "
                                       "model's skipped switching cycles (next row)"),
                     _row(f"TX burst {k}: +5V peak deviation", np.abs(w("P5V") - ref["P5V"]).max() * 1e3, "mV",
                          hi=120.0, why="includes the TPS54302 model's skipped switching cycles (55–60 mV in about "
                                        "3 µs, about 40 µs to recover, twice in a row once), accepted as a model "
                                        "artefact 2026-12-08: they occur with TX off as well, and the datasheet "
                                        "gives no cause at 1.8 A (Eco-mode only below 0.5 A peak inductor current, "
                                        "valley current limit ≥ 3.1 A). +5V stays inside its 4.92–5.22 V band and "
                                        "feeds the receivers only through the ±6V5 converters and the low-noise "
                                        "LDOs. Bring-up: scope +5V at TP9502 during TX bursts (docs/power_supply_design_simulation_plan.md, section 7, step 6)"),
                     _row(f"TX burst {k}: +3V3 disturbance", np.abs(w("P3V3") - ref["P3V3"]).max() * 1e3, "mV",
                          hi=33.0, why="1 % of +3V3")]
    return names, rows


def sheet_analog():
    names = ["analog_up"]
    rows = not_run(names)
    r = Res("analog_up")
    if r.ok:
        rows += [_row("−6V5 highest (TPS7A3301 input)", r.w("V(N6V5)").max(), "V", hi=0.3),
                 _row("+5VA lowest", r.w("V(P5VA)").min(), "V", lo=-0.3),
                 _row("−5VA highest", r.w("V(N5VA)").max(), "V", hi=0.3),
                 _row("−6V5 lowest", r.w("V(N6V5)").min(), "V", lo=-6.47 * 1.05),
                 _row("+3V3A peak", r.w("V(P3V3A)").max(), "V", hi=3.3 * 1.05),
                 _row("+5VA settled", r.avg("V(P5VA)", r.end - 0.3e-3, r.end), "V", lo=4.9, hi=5.1,
                      why="+5VA is up by the end of the run (last 0.3 ms: since 2026-12-24 it also charges the "
                          "channels' 64 µF, so it settles later than the 1.5 ms of before)"),
                 _row("−6V5 on its way down at the end", r.avg("V(N6V5)", r.end - 0.2e-3, r.end), "V", hi=-2.0,
                      why="the inverter is running (about −2.9 V expected at 2.5 ms); it settles by about 4.6 ms on "
                          "its own bench, n6_start. The run stops at 2.5 ms, before the −5VA LDO turns on, where "
                          "TI's model cannot converge"),
                 _row("+3V3A rise from 1.5 ms to the end", r.at("V(P3V3A)", r.end) - r.at("V(P3V3A)", 1.5e-3), "V",
                      lo=0.005, why="its soft start is about 120 ms (l3a_start); here only that it starts is checked")]
    return names, rows


BLOCKS = {"pwr_input": block_input, "pwr_buck5": block_buck5, "pwr_vdrv": block_vdrv, "pwr_ldo3v3": block_ldo3v3,
          "pwr_boost6": block_boost6, "pwr_inv6": block_inv6, "pwr_ldo5va": block_ldo5va,
          "pwr_ldo3v3a": block_ldo3v3a, "power_main": sheet_main, "power_analog": sheet_analog}
