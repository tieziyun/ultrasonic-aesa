"""Testbenches for the power supply in PSpice for TI: one block at a time, then the sheets.

Each bench: the parts of one block (a section of the power sheets, or part of one), exactly as the schematic has
them (sim/pspnet.py), plus the testbench: an ideal supply on the block's input rail (or a 12 V adapter with its
cable on the jack's net), loads on its output rails, and for fault tests a switch that shorts a rail. Nothing
else is added. What each bench answers is in its "what" text; the limits it is checked against are in
sim/run.py (psp_* functions).

Load values are the power budget's (docs/power_budget.md): worst case = design load; "no load" = only the
block's own LED and feedback divider. Corners: input at -5 % / +5 %, and ceramic capacitors at 60 % of their
value (tolerance plus DC-bias loss) with inductors at 80 % (their -20 % tolerance): the worst case for
stability and ripple.
"""

OPTIONS = [".OPTIONS RELTOL=0.003 ABSTOL=1E-10 VNTOL=1E-5 GMIN=1E-10 ITL4=100",
           ".AUTOCONVERGE ITL1=1000 ITL2=1000 ITL4=1000 RELTOL=0.05 ABSTOL=1.0E-6 VNTOL=.001 PIVTOL=1.0E-10"]

# block -> list of (sheet, sections, explicit refs or None)
BOOST = {"U9502", "L9502", "D9504", "C9511", "C9512", "C9513", "C9515", "C9516", "C9518", "R9507", "R9508",
         "R9509", "R9510", "D9505", "D9522", "JP9505", "C9547", "R9529"}   # D9505/D9522: the +6V5 indicator
BLOCKS = {
    "input": [("power", {"A"}, None)],
    "buck5": [("power", {"B"}, None)],
    "vdrv": [("power", {"E"}, None)],
    "ldo3v3": [("power", {"F", "H"}, None)],
    "boost6": [("power_analog", {"C"}, BOOST)],
    "inv6": [("power_analog", {"C"}, "NOT_BOOST")],
    "ldo5va": [("power_analog", {"D"}, None)],
    "ldo3v3a": [("power_analog", {"I"}, None)],
    "main": [("power", {"A", "B", "E", "F", "H"}, None)],
    "analog": [("power_analog", {"C", "D", "I"}, None)],
    "input_vdrv": [("power", {"A", "E"}, None)],
    "buck5_boost6": [("power", {"B"}, None), ("power_analog", {"C"}, BOOST)],
}

# design loads (ohms at the nominal rail voltage)
R_VIN = "9.3"        # whole board from 12 V: 1.29 A (15.5 W worst case)
R_5V = "2.55"        # +5V 1.99 A (all its loads, incl. both LDOs and the +-6V5 converters)
R_5V_REST = "2.76"   # +5V less the +3V3 LDO on the same sheet: 1.84 A
R_VDRV = "64.2"      # VDRV 0.24 A (64 elements in CW)
R_3V3 = "22"         # +3V3 0.15 A
R_MIC = "412"        # 3V3_MIC 8 mA
R_6V5 = "19.6"       # +6V5 / -6V5: the 5VA LDOs' 0.32 A plus their ground current, 0.33 A
R_5VA = "15.6"       # +5VA / -5VA 0.32 A, to ground
R_RAIL = "31.2"      # the 64 OPA1678 as they load the rails: 0.32 A from +5VA to -5VA (their supply
                     # current flows rail to rail, not to ground): 10 V / 0.32 A
R_3V3A = "4.125"     # +3V3A 0.8 A (16 ADC AVDD at twice the 192 kSPS estimate)

CABLE = ["LCABLE ADP CAB 1u", "RCABLE CAB VIN_JACK 0.05"]  # 1.5 m adapter lead: ~1 uH, 50 mOhm
SHORT_MODEL = ".MODEL SSHORT VSWITCH(RON=0.02 ROFF=1MEG VON=0.6 VOFF=0.4)"


def si(s):
    """'1.6m' -> 0.0016 (PWL times are written as plain numbers)."""
    s = str(s)
    mult = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3}
    return float(s[:-1]) * mult[s[-1]] if s[-1] in mult else float(s)


def _f(x):
    """A time for a PWL source: 6 significant digits unless that would merge two close points."""
    s = f"{x:.6g}"
    return s if float(s) == round(x, 12) else f"{x:.10g}"


def short(node, t):
    """A 20 mOhm short from node to ground, closing at time t."""
    t = si(t)
    return [f"SSHORT {node} 0 SCTL 0 SSHORT", f"VSCTL SCTL 0 PWL(0 0 {_f(t)} 0 {_f(t + 1e-6)} 1)", SHORT_MODEL]


def step(node, i0, i1, t1, t2, slew=1e6, name="ISTEP"):
    """Current load on node: i0, stepped to i1 at t1 and back at t2, at slew A/s."""
    t1, t2 = si(t1), si(t2)
    dt = abs(i1 - i0) / slew
    return [f"{name} {node} 0 PWL(0 {i0} {_f(t1)} {i0} {_f(t1 + dt)} {i1} {_f(t2)} {i1} {_f(t2 + dt)} {i0})"]


def burst_train(node, amp, t0, segments, slew=1e6, name="ITRAIN"):
    """TX bursts as a current load on node: from t0, for each (rate, duration) segment, square bursts of amp
    at that repeat rate (half on, half off), edges at slew A/s. One PWL source, written on continuation lines."""
    dt = amp / slew
    pts, t = [(0.0, 0.0)], si(t0)
    for rate, dur in segments:
        per, end = 1.0 / rate, t + si(dur)
        while t + per <= end + 1e-12:
            pts += [(t, 0.0), (t + dt, amp), (t + per / 2, amp), (t + per / 2 + dt, 0.0)]
            t += per
        t = end
    words = [f"{_f(a)} {b:g}" for a, b in pts]
    lines = [f"{name} {node} 0 PWL("]
    for k in range(0, len(words), 8):
        lines.append("+ " + " ".join(words[k:k + 8]))
    lines[-1] += ")"
    return lines


def burst_segments(name):
    """[(rate, start, end)] of a bench's burst train, for the checks."""
    return TRAINS[name]


def ramp(name, node, v, t_rise):
    """A supply rising from 0 to v in t_rise."""
    return [f"{name} {node} 0 PWL(0 0 {_f(si(t_rise))} {v})"]


# The LM2731's SHDN is divided from 5V_REG (R9516 / R9536), so the VDRV block benches, which leave the buck out,
# drive 5V_REG: steady for benches that start running, and as the buck makes it for the start-up (EN at VIN 7.3 V,
# 0.61 ms into a 1 ms ramp to 12 V, then its internal 5 ms soft start). In the short the bench holds 5V_REG up;
# on the board +5V falls with VIN, which only switches the boost off sooner.
V5_ON = "V5 5V_REG 0 5.07"
V5_BUCK = "V5 5V_REG 0 PWL(0 0 0.61m 0 5.61m 5.07)"

DIDEAL = ".MODEL DIDEAL D(IS=1E-3 N=0.1 RS=1M)  ; near-ideal diode (20 mV at 2 A): a supply that cannot sink"


def unplug(name, node, v, t_off, rest_r, rest_c, neg=False):
    """Power-down as on the board: the upstream supply switches off at t_off and can only source current (it
    stops; it does not pull the rail down), so the rail decays through its other loads (rest_r) and its other
    capacitance (rest_c), which sit outside the block on the board."""
    t = si(t_off)
    a, k = (f"{name}_S", node) if not neg else (node, f"{name}_S")
    return [f"{name} {name}_S 0 PWL(0 {v} {_f(t)} {v} {_f(t + 10e-6)} 0)", f"D{name} {a} {k} DIDEAL",
            f"RREST_{name} {node} 0 {rest_r}", f"CREST_{name} {node} 0 {rest_c}", DIDEAL]


def switched_load(node, r, t, name="SOVL"):
    """An extra resistive load r on node, connected at time t."""
    t = si(t)
    return [f"{name} {node} 0 {name}_C 0 {name}_M", f"V{name}_C {name}_C 0 PWL(0 0 {_f(t)} 0 {_f(t + 1e-6)} 1)",
            f".MODEL {name}_M VSWITCH(RON={r} ROFF=1MEG VON=0.6 VOFF=0.4)"]


# the eFuse's element line as pspnet writes it (what-if benches replace it)
EFUSE_X = ("X_U9508 Net__U9508___FLT__ EFUSE_RTN U9508_SHDN_N U9508_MODE Net__U9508_ILIM_ U9508_NC_0 U9508_NC_1 "
           "Net__U9508_dVdT_ Net__U9508_IMON_ Net__U9508_UVLO_ Net__U9508_OVP_ EFUSE_RTN VIN_PROT VIN_PROT VIN_JACK "
           "VIN_JACK 0 TPS26600_TRANS")


def B(name, block, what, src, load=(), tran="0 2m", probes=(), ic=(), params=None, corner=None, timeout=3600, edits=None,
      extra_opts=()):
    """edits: {schematic netlist line: [replacement lines]}, only for what-if benches (a part not yet on the sheet).
    extra_opts: lines added after the solver options (see psp_queue.netlist)."""
    return dict(name=name, block=block, what=what, src=list(src), load=list(load), tran=tran, probes=list(probes),
                ic=list(ic), params=params or {}, corner=corner or {}, timeout=timeout, edits=edits or {},
                extra_opts=list(extra_opts))


CORNER = {"CSCALE": 0.6, "LSCALE": 0.8}
I_TX = 0.24   # VDRV, all 64 elements in CW
# TX burst trains: repeat rates around the VDRV boost's loop response and the 12 V input filter's resonance
# (L9505 1 uH with the VIN capacitors, about 11 kHz), 2 ms each, starting once VIN is at 12 V
TRAIN_RATES = [(1e3, "2m"), (5e3, "2m"), (11e3, "2m"), (20e3, "2m")]
# 2026-12-24: the eFuse now raises VIN at 2.5 V/ms (C9543 47 nF, was 5.3 V/ms), so the start-up ends about 2 ms
# later than before (VIN settled by about 6 ms instead of 4.5 ms, +5V by about 9.5 ms instead of 7.5 ms): the trains,
# the bursts and the VDRV short each moved 1-2 ms later, so they still act on running rails (each bench checks that)
TRAINS = {"vd_train": [(1e3, 9e-3, 11e-3), (5e3, 11e-3, 13e-3), (11e3, 13e-3, 15e-3), (20e3, 15e-3, 17e-3)],
          "main_tx": [(None, 12e-3, 12.5e-3), (None, 14e-3, 14.5e-3)]}
SS54302 = {"U9501": "STEADY_STATE=1"}

BENCHES = [
    # ---- 1. 12 V input and eFuse ------------------------------------------------------------------------
    B("in_hotplug", "input", "Plugging a 12.6 V adapter (+5 %) in through its 1 µH cable, whole-board load: the "
      "voltage spike on the jack, the eFuse's soft turn-on (inrush), VIN rising cleanly.",
      ["VADP ADP 0 PWL(0 0 1u 12.6)"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"], "0 30m",
      ["V([VIN_JACK])", "V([VIN])", "I(LCABLE)", "V([Net__U9508___FLT__])"]),
    B("in_overload", "input", "An overload: 2.5 A drawn from VIN once it is up. The eFuse must limit the current "
      "and switch off (circuit-breaker mode with MODE open; it retries 540 ms later, see in_retry).",
      ["VADP ADP 0 12"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"] + switched_load("VIN", 9.6, "25m"), "0 40m",
      ["V([VIN_PROT])", "V([VIN])", "I(LCABLE)", "V([Net__U9508___FLT__])"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12"]),
    # in_overload stops at 40 ms; the datasheet gives a 540 ms retry delay in circuit-breaker mode (MODE open,
    # TPS26600: "circuit breaker with auto-retry"), so these two run 1.3 s with the overload left on (2026-12-03)
    B("in_retry", "input", "A lasting overload (2.5 A from VIN from 25 ms on), for 1.3 s: does the eFuse retry "
      "(datasheet: 540 ms in circuit-breaker mode with MODE open) or stay off, and what does each retry put "
      "through the board?",
      ["VADP ADP 0 12"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"] + switched_load("VIN", 9.6, "25m"), "0 1.3",
      ["V([VIN_PROT])", "V([VIN])", "I(LCABLE)", "V([Net__U9508___FLT__])"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12"], timeout=14400),
    B("in_retry_latch", "input", "What-if: the same lasting overload with 402 kΩ from MODE to RTN (datasheet: "
      "current limiting with latch). Does the eFuse stay off for the whole 1.3 s?",
      ["VADP ADP 0 12"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"] + switched_load("VIN", 9.6, "25m"), "0 1.3",
      ["V([VIN_PROT])", "V([VIN])", "I(LCABLE)", "V([Net__U9508___FLT__])"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12"], timeout=14400,
      edits={"RNC_U9508_MODE U9508_MODE EFUSE_RTN 100MEG": ["R_MODE U9508_MODE EFUSE_RTN 402k"]}),
    B("in_retry_26601", "input", "What-if: the same lasting overload with a TPS26601 in place of the TPS26600 "
      "(same model pins; datasheet: MODE open = circuit breaker with latch). Does it stay off for the whole 1.3 s?",
      ["VADP ADP 0 12"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"] + switched_load("VIN", 9.6, "25m"), "0 1.3",
      ["V([VIN_PROT])", "V([VIN])", "I(LCABLE)", "V([Net__U9508___FLT__])"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12"], timeout=14400,
      edits={EFUSE_X: ['.LIB "C:/cds_spb_home/cdssetup/pspTILibDir/TPS26601_TRANS.LIB"',
                       EFUSE_X.replace("TPS26600_TRANS", "TPS26601_TRANS")]}),
    B("in_ovp", "input", "Adapter fault: the input steps from 12 V to 16 V. VIN must be cut off before it passes "
      "14.5 V (the LM2731's absolute maximum).",
      ["VADP ADP 0 PWL(0 12 25m 12 25.1m 16)"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"], "0 30m",
      ["V([VIN_JACK])", "V([VIN_PROT])", "V([VIN])", "I(LCABLE)"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12"]),
    B("in_reverse", "input", "A reversed adapter (−12.6 V): no current may pass the eFuse, VIN stays at 0; the jack "
      "indicator's red LED (D9519, through R9539) lights.",
      ["VADP ADP 0 PWL(0 0 1u -12.6)"] + CABLE, [f"RLOAD VIN 0 {R_VIN}"], "0 10m",
      ["V([VIN_JACK])", "V([VIN])", "I(LCABLE)", "I(R_R9539)"]),  # PSpice for TI: at most 4 probes here
    # ---- 2. +5V buck --------------------------------------------------------------------------------------
    B("b5_start", "buck5", "Start-up at the full 1.99 A load, VIN rising in 1 ms: soft start, overshoot, "
      "inductor peak.", ramp("VSUP", "VIN", 12, "1m"), [f"RLOAD P5V 0 {R_5V}"], "0 9m",
      ["V([P5V])", "I(L_L9501)", "I(VSUP)"], timeout=28800),
    B("b5_start_nl", "buck5", "Start-up with no load (only its LED): the overshoot is worst here.",
      ramp("VSUP", "VIN", 12.6, "1m"), [], "0 9m", ["V([P5V])", "I(L_L9501)"], timeout=28800),
    B("b5_step_lo", "buck5", "Load step 0.5 → 1.99 A → 0.5 A at 1 A/µs, VIN 11.4 V (−5 %).",
      ["VSUP VIN 0 11.4"], [f"RLOAD P5V 0 10.1"] + step("P5V", 0, 1.49, "1m", "1.6m"), "0 2.2m",
      ["V([P5V])", "I(L_L9501)"], ic=["V(P5V)=5.07", "V(5V_REG)=5.07", "V(FB_5V)=0.596"], params=SS54302),
    B("b5_step_hi", "buck5", "The same load step at VIN 12.6 V (+5 %).",
      ["VSUP VIN 0 12.6"], [f"RLOAD P5V 0 10.1"] + step("P5V", 0, 1.49, "1m", "1.6m"), "0 2.2m",
      ["V([P5V])", "I(L_L9501)"], ic=["V(P5V)=5.07", "V(5V_REG)=5.07", "V(FB_5V)=0.596"], params=SS54302),
    B("b5_step_wc", "buck5", "The load step at VIN 11.4 V with ceramics at 60 % and the inductor at 80 %: the "
      "worst case for stability.",
      ["VSUP VIN 0 11.4"], [f"RLOAD P5V 0 10.1"] + step("P5V", 0, 1.49, "1m", "1.6m"), "0 2.2m",
      ["V([P5V])", "I(L_L9501)"], ic=["V(P5V)=5.07", "V(5V_REG)=5.07", "V(FB_5V)=0.596"], params=SS54302,
      corner=CORNER),
    B("b5_short", "buck5", "+5V shorted at full load: the buck must limit its current (inductor below "
      "saturation) and not run away.",
      ["VSUP VIN 0 12"], [f"RLOAD P5V 0 {R_5V}"] + short("P5V", "1m"), "0 4m",
      ["V([P5V])", "I(L_L9501)", "I(VSUP)"], ic=["V(P5V)=5.07", "V(5V_REG)=5.07", "V(FB_5V)=0.596"],
      params=SS54302),
    # ---- 3. VDRV boost ------------------------------------------------------------------------------------
    B("vd_start", "vdrv", "Start-up at the full CW load (0.24 A), VIN rising in 1 ms. The output caps first charge "
      "to VIN through the inductor and diode; the LM2731 (no soft start) switches on when its SHDN, divided from "
      "5V_REG, crosses its threshold: 5V_REG follows the buck, which starts at VIN 7.3 V and soft-starts in 5 ms.",
      ramp("VSUP", "VIN", 12, "1m") + [V5_BUCK], [f"RLOAD VDRV 0 {R_VDRV}"], "0 7m",
      ["V([VDRV])", "I(L_L9504)", "I(D_D9508)", "I(VSUP)"]),
    # Fault: the top feedback resistor R9517 open (a cracked part or a dry joint). FB falls to GND and the LM2731,
    # which has no over-voltage protection, runs at full duty; the clamp D9530 + R9543 into FB must hold VDRV under
    # the UCC27524s' 20 V. No load (only the indicators) and VIN at +5 % give the highest VDRV.
    B("vd_fbopen", "vdrv", "Fault: R9517 open, start-up at VIN 12.6 V with no load. The Zener clamp D9530 + R9543 "
      "must hold VDRV below 18 V (the gate drivers' recommended maximum; 20 V absolute).",
      ramp("VSUP", "VIN", 12.6, "1m") + [V5_BUCK], [], "0 12m",
      ["V([VDRV])", "V([VDRV_REG])", "V([SW_VDRV])", "I(D_D9530)"],
      edits={"R_R9517 VDRV_REG FB_VDRV 150k": ["R_R9517 VDRV_REG FB_VDRV 1G  ; what-if: R9517 open"]}),
    B("vd_fbopen_hi", "vdrv", "The same fault with the Zener at its 17.1 V maximum (BZT52C16 tolerance): VDRV must "
      "stay below the gate drivers' 20 V absolute maximum.",
      ramp("VSUP", "VIN", 12.6, "1m") + [V5_BUCK], [], "0 12m",
      ["V([VDRV])", "V([VDRV_REG])", "V([SW_VDRV])", "I(D_D9530)"],
      edits={"R_R9517 VDRV_REG FB_VDRV 150k": ["R_R9517 VDRV_REG FB_VDRV 1G  ; what-if: R9517 open"],
             "D_D9530 Net__D9530_A_ VDRV_REG DZ16": ["D_D9530 Net__D9530_A_ NZMAX DZ16",
                                                     "VZMAX VDRV_REG NZMAX 1.1  ; what-if: 16 V + 1.1 V = Vz maximum"]}),
    B("vd_step", "vdrv", "TX burst: VDRV load 0 → 0.24 A → 0 at 1 A/µs, VIN 11.4 V.",
      ["VSUP VIN 0 11.4", V5_ON], step("VDRV", 0, 0.24, "1.5m", "2.3m"), "0 3m", ["V([VDRV])", "I(L_L9504)"],
      ic=["V(VDRV)=15.4", "V(VDRV_REG)=15.4", "V(FB_VDRV)=1.23"]),
    B("vd_step_wc", "vdrv", "The TX burst at VIN 11.4 V with ceramics at 60 % and the inductor at 80 %.",
      ["VSUP VIN 0 11.4", V5_ON], step("VDRV", 0, 0.24, "1.5m", "2.3m"), "0 3m", ["V([VDRV])", "I(L_L9504)"],
      ic=["V(VDRV)=15.4", "V(VDRV_REG)=15.4", "V(FB_VDRV)=1.23"], corner=CORNER),
    B("vd_short", "input_vdrv", "VDRV shorted with the 12 V input and eFuse in place: a boost cannot limit "
      "this current (inductor and diode connect VIN to the output), so the VIN capacitors empty into the short "
      "through L9504, D9508 and R9535 (which damps it) until the eFuse cuts it.",
      ["VADP ADP 0 12", V5_ON] + CABLE, [f"RLOAD VDRV 0 {R_VDRV}", f"RREST VIN 0 12"] + short("VDRV", "7.5m"), "0 14.3m",
      ["V([VIN_PROT])", "V([VIN])", "I(L_L9504)", "I(R_R9535)"],  # short at 7.5 ms: the eFuse model redoes its
      # soft start whatever .IC says, and the worst case is a short with VIN at 12 V (11.6 V by 5 ms at the old
      # 5.3 V/ms ramp; about 6 ms expected at 2.5 V/ms, so the short moved from 6.5 to 7.5 ms on 2026-12-24)
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12", "V(VDRV)=15.4", "V(VDRV_REG)=15.4", "V(FB_VDRV)=1.23"],
      timeout=14400),  # ended at 13.5 ms with the short at 6.5 ms: by 12 ms the eFuse was off, and past 13.6 ms
    # PSpice's step collapsed (1e-13 s) with every node near 0 V. Both move with the short: it now ends at 14.3 ms
    B("vd_train", "input_vdrv", "TX burst trains: all 64 elements in CW switched on and off (0 <-> 0.24 A on VDRV) "
      "at 1, 5, 11 and 20 kHz, 2 ms each, with the adapter, cable, eFuse and input filter in place. Does any rate "
      "excite the boost's loop or the input filter (about 11 kHz) into growing ringing, and do VIN, the adapter "
      "current and L9504 stay within limits?",
      ["VADP ADP 0 12", V5_ON] + CABLE, ["RREST VIN 0 12", "RIDLE VDRV 0 15.4k"] + burst_train("VDRV", I_TX, "9m", TRAIN_RATES),
      "0 17m", ["V([VIN])", "V([VDRV])", "I(LCABLE)", "I(L_L9504)"],
      ic=["V(VIN_PROT)=12", "V(VIN_F)=12", "V(VIN)=12", "V(VDRV)=15.4", "V(VDRV_REG)=15.4", "V(FB_VDRV)=1.23"],
      timeout=30000),  # 5.4 h for 15 ms on 2026-12-12; now 17 ms
    # ---- 4. +3V3 LDO and 3V3_MIC --------------------------------------------------------------------------
    B("l33_start", "ldo3v3", "Start-up from +5V rising in 1 ms, full load (0.15 A, mics 8 mA).",
      ramp("VSUP", "P5V", 5.07, "1m"), [f"RLOAD P3V3 0 {R_3V3}", f"RMIC 3V3_MIC 0 {R_MIC}"], "0 4m",  # 4 ms since
      # 2026-12-24: +3V3 now charges the ADC sheets' 164 uF as well (about 185 uF in all), at the LDO's current limit
      ["V([P3V3])", "V([3V3_MIC])", "I(VSUP)"]),
    B("l33_step", "ldo3v3", "Load step 0.05 → 0.15 A → 0.05 A at 1 A/µs.",
      ["VSUP P5V 0 5.07"], ["RLOAD P3V3 0 66", f"RMIC 3V3_MIC 0 {R_MIC}"] + step("P3V3", 0, 0.1, "1m", "1.5m"),
      "0 2m", ["V([P3V3])", "V([3V3_MIC])"], ic=["V(P3V3)=3.3", "V(3V3_REG)=3.3", "V(3V3_MIC)=3.3"]),
    B("l33_short", "ldo3v3", "+3V3 shorted: the LDO's current limit.",
      ["VSUP P5V 0 5.07"], [f"RLOAD P3V3 0 {R_3V3}"] + short("P3V3", "1m"), "0 3m",
      ["V([P3V3])", "I(VSUP)"], ic=["V(P3V3)=3.3", "V(3V3_REG)=3.3", "V(3V3_MIC)=3.3"]),
    B("l33_off", "ldo3v3", "Power-down as on the board: the +5V buck stops at 1 ms and +5V decays through the rest of its load (1.84 A) and capacitance (the buck's 44 µF). The output must never rise more than 0.3 V above the input.",
      unplug("VSUP", "P5V", 5.07, "1m", "2.76", "44u"), [f"RLOAD P3V3 0 {R_3V3}", f"RMIC 3V3_MIC 0 {R_MIC}"], "0 4m",
      ["V([P5V])", "V([P3V3])", "V([3V3_REG])"], ic=["V(P3V3)=3.3", "V(3V3_REG)=3.3", "V(3V3_MIC)=3.3"]),
    # ---- 5. +6V5 boost -------------------------------------------------------------------------------------
    B("p6_start", "boost6", "Start-up from +5V rising in 1 ms, full load (0.33 A): soft start, overshoot, "
      "switch current.", ramp("VSUP", "P5V", 5.07, "1m"), [f"RLOAD P6V5 0 {R_6V5}"], "0 12m",
      ["V([P6V5])", "I(L_L9502)", "I(D_D9504)", "I(VSUP)"]),
    B("p6_start_nl", "boost6", "Start-up with no load, +5V at 5.3 V: the overshoot is worst here.",
      ramp("VSUP", "P5V", 5.3, "1m"), [], "0 12m", ["V([P6V5])", "I(L_L9502)"]),
    B("p6_step", "boost6", "Load step 0.1 → 0.33 A → 0.1 A at 1 A/µs, +5V at 4.85 V (−4 %).",
      ["VSUP P5V 0 4.85"], ["RLOAD P6V5 0 64.7"] + step("P6V5", 0, 0.23, "1.5m", "2.2m"), "0 3m",
      ["V([P6V5])", "I(L_L9502)"], ic=["V(P6V5)=6.47", "V(6V5_REG)=6.47", "V(FB_6V5)=1.238",
                                         "V(Net__U9502_SS_)=1.3"]),
    B("p6_step_wc", "boost6", "The load step at 4.85 V with ceramics at 60 % and the inductor at 80 %.",
      ["VSUP P5V 0 4.85"], ["RLOAD P6V5 0 64.7"] + step("P6V5", 0, 0.23, "1.5m", "2.2m"), "0 3m",
      ["V([P6V5])", "I(L_L9502)"], ic=["V(P6V5)=6.47", "V(6V5_REG)=6.47", "V(FB_6V5)=1.238",
                                         "V(Net__U9502_SS_)=1.3"], corner=CORNER),
    B("p6_short", "buck5_boost6", "+6V5 shorted, with the real +5V buck feeding the boost: a boost cannot "
      "limit this current (inductor and SS14 diode connect +5V to the output), so the buck's current limit is "
      "all that holds it. How much current does the SS14 carry, and for how long?",
      ["VSUP VIN 0 12"], [f"RLOAD P5V 0 4.6", f"RLOAD6 P6V5 0 {R_6V5}"] + short("P6V5", "1m"), "0 4m",
      ["V([P5V])", "I(L_L9501)", "I(L_L9502)", "I(D_D9504)"],
      ic=["V(P5V)=5.07", "V(5V_REG)=5.07", "V(FB_5V)=0.596", "V(P6V5)=6.47", "V(6V5_REG)=6.47",
          "V(FB_6V5)=1.238", "V(Net__U9502_SS_)=1.3"], params=SS54302),
    # ---- 6. -6V5 inverting buck-boost ----------------------------------------------------------------------
    B("n6_start", "inv6", "Start-up from +5V rising in 1 ms, full load (0.33 A): soft start, overshoot, "
      "inductor peak, and −6V5 must never go above +0.3 V (TPS7A3301 input).",
      ramp("VSUP", "P5V", 5.07, "1m"), [f"RLOAD N6V5 0 {R_6V5}"], "0 8m",
      ["V([N6V5])", "V([N6V5_REG])", "I(L_L9503)", "I(VSUP)"]),
    B("n6_start_nl", "inv6", "Start-up with no load, +5V at 5.3 V.",
      ramp("VSUP", "P5V", 5.3, "1m"), [], "0 8m", ["V([N6V5])", "V([N6V5_REG])", "I(L_L9503)"]),
    # The inverter benches start from zero and act after the soft start: initial conditions do not set the
    # LMR33630B model's soft-start state (runs started from them were still ramping at 3 ms).
    B("n6_step", "inv6", "Load step 0.1 → 0.33 A → 0.1 A at 1 A/µs, +5V at 4.85 V, after the soft start.",
      ramp("VSUP", "P5V", 4.85, "1m"), ["RLOAD N6V5 0 64.7"] + step("N6V5", 0, -0.23, "8m", "8.7m"),
      "0 9.5m", ["V([N6V5])", "V([N6V5_REG])", "I(L_L9503)"]),
    B("n6_step_wc", "inv6", "The load step at 4.85 V with ceramics at 60 % and inductors at 80 %.",
      ramp("VSUP", "P5V", 4.85, "1m"), ["RLOAD N6V5 0 64.7"] + step("N6V5", 0, -0.23, "8m", "8.7m"),
      "0 9.5m", ["V([N6V5])", "V([N6V5_REG])", "I(L_L9503)"], corner=CORNER),
    B("n6_short", "inv6", "−6V5 shorted (after the post filter) at full load, after the soft start: the LMR33630B's current limit.",
      ramp("VSUP", "P5V", 5.07, "1m"), [f"RLOAD N6V5 0 {R_6V5}"] + short("N6V5", "5.2m"), "0 7.2m",
      ["V([N6V5])", "V([N6V5_REG])", "I(L_L9503)", "I(VSUP)"], timeout=7200),  # short at 5.2 ms (−6V5 settled by
    # 5 ms): with it at 8 ms, PSpice's step collapsed at 5.63 ms in steady running (SS54 clamp, 2026-11-30)
    # ---- 7. +-5VA LDOs ------------------------------------------------------------------------------------
    B("l5_start", "ldo5va", "Start-up: ±6V5 rising in 3 ms (as the converters do), full load: the op-amps' 0.32 A "
      "between the rails. +5VA must never go below −0.3 V, −5VA never above +0.3 V: while one rail is up and "
      "the other is not, the op-amps' supply current drags the other towards the wrong polarity.",
      ramp("VP6", "P6V5", 6.47, "3m") + ramp("VN6", "N6V5", -6.47, "3m"),
      [f"RRAIL P5VA N5VA {R_RAIL}"], "0 400m", ["V([P5VA])", "V([N5VA])", "V([P6V5])",
                                                                   "V([N6V5])"]),
    B("l5_seq_p", "ldo5va", "Start-up out of step: +6V5 rises first, −6V5 10 ms later (the two converters do not "
      "start together), op-amp load between the rails. Is −5VA dragged above +0.3 V while it waits?",
      ["VP6 P6V5 0 PWL(0 0 3m 6.47)", "VN6 N6V5 0 PWL(0 0 10m 0 13m -6.47)"],
      [f"RRAIL P5VA N5VA {R_RAIL}"], "0 400m", ["V([P5VA])", "V([N5VA])", "V([P6V5])", "V([N6V5])"]),
    B("l5_seq_n", "ldo5va", "Start-up out of step: −6V5 rises first, +6V5 10 ms later, op-amp load between the "
      "rails. Is +5VA dragged below −0.3 V while it waits?",
      ["VP6 P6V5 0 PWL(0 0 10m 0 13m 6.47)", "VN6 N6V5 0 PWL(0 0 3m -6.47)"],
      [f"RRAIL P5VA N5VA {R_RAIL}"], "0 400m", ["V([P5VA])", "V([N5VA])", "V([P6V5])", "V([N6V5])"]),
    B("l5_step", "ldo5va", "Load steps 0.1 → 0.32 A → 0.1 A on both rails at 1 A/µs.",
      ["VP6 P6V5 0 6.47", "VN6 N6V5 0 -6.47"],
      ["RLP P5VA 0 50", "RLN N5VA 0 50"] + step("P5VA", 0, 0.22, "1m", "1.5m") +
      step("N5VA", 0, -0.22, "1m", "1.5m", name="ISTEPN"),
      "0 2m", ["V([P5VA])", "V([N5VA])"],
      ic=["V(5VA_REG)=5.0", "V(P5VA)=5.0", "V(N5VA_REG)=-5.03", "V(N5VA)=-5.03", "V(FB_M5VA)=-1.184",
          "V(NR_M5VA)=-1.176", "V(Net__U9503_SET_)=0.5"]),
    B("l5_short", "ldo5va", "+5VA and −5VA shorted at 1 ms: the LDOs' current limits.",
      ["VP6 P6V5 0 6.47", "VN6 N6V5 0 -6.47"], [f"RLP P5VA 0 {R_5VA}", f"RLN N5VA 0 {R_5VA}"] +
      short("P5VA", "1m") + ["SSHORTN N5VA 0 SCTL 0 SSHORT"], "0 3m",
      ["V([P5VA])", "V([N5VA])", "I(VP6)", "I(VN6)"],
      ic=["V(5VA_REG)=5.0", "V(P5VA)=5.0", "V(N5VA_REG)=-5.03", "V(N5VA)=-5.03", "V(FB_M5VA)=-1.184",
          "V(NR_M5VA)=-1.176", "V(Net__U9503_SET_)=0.5"]),
    B("l5_off", "ldo5va", "Power-down as on the board: both converters stop at 1 ms and ±6V5 decay through their output capacitors (20 µF and 30 µF) and the LDO loads. Neither output may pass its input, and neither may swing to the wrong polarity.",
      unplug("VP6", "P6V5", 6.47, "1m", "3.3k", "20u") + unplug("VN6", "N6V5", -6.47, "1m", "3.3k", "30u", neg=True),
      [f"RRAIL P5VA N5VA {R_RAIL}"], "0 5m",
      ["V([P6V5])", "V([N6V5])", "V([5VA_REG])", "V([N5VA_REG])"],  # 4 traces at most; the rails are
      # the REG nodes behind a 1 mOhm jumper
      ic=["V(5VA_REG)=5.0", "V(P5VA)=5.0", "V(N5VA_REG)=-5.03", "V(N5VA)=-5.03", "V(FB_M5VA)=-1.184",
          "V(NR_M5VA)=-1.176", "V(Net__U9503_SET_)=0.5"]),
    # ---- 8. +3V3A LDO -------------------------------------------------------------------------------------
    B("l3a_start", "ldo3v3a", "Start-up from +5V rising in 1 ms, full load (0.8 A).",
      ramp("VSUP", "P5V", 5.07, "1m"), [f"RLOAD P3V3A 0 {R_3V3A}"], "0 200m", ["V([P3V3A])", "I(VSUP)"]),
    # The +3V3A benches start from zero and act after the soft start (99 % at 127 ms): initial conditions on the
    # pins do not set the TPS7A84 model's internal state, and runs started from them sat at 1.67 V.
    B("l3a_step", "ldo3v3a", "Load step 0.45 → 0.8 A → 0.45 A at 1 A/µs, after the soft start.",
      ["VSUP P5V 0 5.07"], ["RLOAD P3V3A 0 7.33"] + step("P3V3A", 0, 0.35, "150m", "150.5m"), "0 151m",
      ["V([P3V3A])"]),
    B("l3a_short", "ldo3v3a", "+3V3A shorted at full load, after the soft start: the LDO's current limit.",
      ["VSUP P5V 0 5.07"], [f"RLOAD P3V3A 0 {R_3V3A}"] + short("P3V3A", "150m"), "0 152m",
      ["V([P3V3A])", "I(VSUP)"]),
    B("l3a_off", "ldo3v3a", "Power-down as on the board: after the soft start, the buck stops at 150 ms and +5V decays through the rest of its load (1.2 A) and capacitance (the buck's 44 µF and the 100 µF C9551).",
      unplug("VSUP", "P5V", 5.07, "150m", "4.2", "144u"), [f"RLOAD P3V3A 0 {R_3V3A}"], "0 153m",
      ["V([P5V])", "V([P3V3A])", "V([3V3A_REG])"]),
    # ---- 9. whole sheets ----------------------------------------------------------------------------------
    # The adapter is on from t = 0 at 11.8 V and rises to 12.6 V from 0.5 to 1 ms (2026-12-13): the eFuse still runs
    # its whole soft start from 0 V. At 12.6 V the OVP pin (1.14 V) sits inside the OVP comparator's hysteresis band
    # (falls below 1.10 V to release, rises above 1.19 V to trip; TPS2660 datasheet 7.5). On a board the pin rises
    # from 0 V with the input, so the comparator comes up released and the eFuse starts (datasheet 9.3.2: only a pin
    # above V(OVPR) turns the FET off). TI's model has no such history: started inside the band (adapter on at
    # 12.6 V, or a clean plug-in) it comes up tripped or released depending on solver details (it started without
    # the TVS and not with it). At 11.8 V the pin is at 1.068 V, below the lowest release level (1.085 V), so the
    # model starts released, as the chip does; tested 2026-12-13 (VIN_PROT 9.9 V at 2.5 ms). The plug-in itself is
    # checked by in_hotplug (docs/power_supply_design_simulation_plan.md, section 5)
    B("main_plug", "main", "Power 1, the whole sheet, from a 12.6 V adapter through its cable, at the worst-case "
      "load (analog sheet as its +5V current): the eFuse's soft start from 0 V, then the buck, VDRV and +3V3 "
      "starting together. Does the eFuse stay on, does every rail come up without overshoot past a downstream "
      "part's rating? (The adapter starts at 11.8 V and reaches 12.6 V at 1 ms, so TI's eFuse model starts with "
      "its over-voltage comparator released, as the chip does; the plug-in itself: in_hotplug.)",
      ["VADP ADP 0 PWL(0 11.8 0.5m 11.8 1m 12.6)"] + CABLE,
      [f"RLOAD P5V 0 {R_5V_REST}", f"RLVD VDRV 0 {R_VDRV}", f"RL33 P3V3 0 {R_3V3}", f"RMIC 3V3_MIC 0 {R_MIC}"],
      "0 14m", ["V([Net__U9508___FLT__])", "V([VIN])", "V([P5V])", "V([VDRV])"], timeout=36000),  # 6.7 h on 2026-12-06; a slow night took 14 h
    B("main_tx", "main", "Power 1, the whole sheet, as the board starts: plugged in at 12 V with TX off (the FPGA "
      "holds the drivers disabled), then two TX bursts with all 64 elements in CW (0.24 A on VDRV, 0.5 ms each, at "
      "12 and 14 ms), with the rest of the board at its worst-case load. How much does a burst disturb VIN, +5V "
      "(which feeds the receivers' supplies) and +3V3?",
      ["VADP ADP 0 12"] + CABLE,
      [f"RLOAD P5V 0 {R_5V_REST}", f"RL33 P3V3 0 {R_3V3}", f"RMIC 3V3_MIC 0 {R_MIC}", "RIDLE VDRV 0 15.4k"]
      + step("VDRV", 0, I_TX, "12m", "12.5m", name="IBURST1") + step("VDRV", 0, I_TX, "14m", "14.5m", name="IBURST2"),
      "0 15.5m", ["V([VIN])", "V([P5V])", "V([VDRV])", "V([P3V3])"], timeout=43200),  # 5.9 h for 13.5 ms on 2026-12-13
    B("analog_up", "analog", "Power 2, the whole sheet, from +5V rising in 1 ms at the worst-case loads, for the first "
      "2.5 ms: both converters, +5VA and +3V3A starting together. Do the rails keep their polarity (no +5VA below "
      "−0.3 V, no −6V5 or −5VA above +0.3 V) and stay within their parts' ratings?",
      ramp("VSUP", "P5V", 5.07, "1m"), [f"RRAIL P5VA N5VA {R_RAIL}", f"RLA P3V3A 0 {R_3V3A}"],
      # 2.5 ms (user decision 2026-12-02): at 2.517 ms, as -6V5 passes -2.9 V and the -5VA LDO (TPS7A3301) turns on,
      # TI's model fails to converge every time (three tries, RELTOL 0.0018 to 0.01 and a full restart: a jump inside
      # the model, not a tolerance). By 2.5 ms +5VA is settled, both converters are running and -6V5 is at -2.9 V.
      # The -5VA turn-on and settling (l5_start, l5_seq_n), -6V5 settling (n6_start) and +3V3A (l3a_start) are
      # covered by their own benches. The run simulates about 1 ms per hour.
      "0 2.5m", ["V([N6V5])", "V([P5VA])", "V([N5VA])", "V([P3V3A])"], timeout=21600,
      # the LMR33630B forces strict options (no GMIN, no AutoConverge); with them the LP38798 model diverged at
      # 0.59 ms (+5V near 3 V, before the boost starts). A mild AutoConverge, used only where a step fails to
      # converge, relaxes RELTOL to at most 0.003 (the setting the LP38798's own benches ran at): it gets past that
      extra_opts=[".AUTOCONVERGE ITL1=1000 ITL2=1000 ITL4=1000 RELTOL=0.003 ABSTOL=1.0E-9 VNTOL=1.0E-4 PIVTOL=1.0E-10"]),
]

# PSpice for TI allows at most 4 probed traces once a circuit holds more than one imported (TI) model
# (ORPSIM-16583): the multi-IC benches (two ICs or more) probe 4 signals.
# run order: start-ups and faults first (the "does it burn" questions), then performance, then the sheets
ORDER = ["in_hotplug", "in_overload", "in_ovp", "in_reverse", "in_retry", "in_retry_latch", "in_retry_26601",
         "l33_start", "l33_short", "l33_off", "l3a_start", "l3a_short", "l3a_off",
         "l5_start", "l5_seq_p", "l5_seq_n", "l5_short", "l5_off",
         "b5_start", "b5_start_nl", "b5_short", "vd_start", "vd_fbopen", "vd_fbopen_hi", "vd_short",
         "p6_start", "p6_start_nl", "p6_short", "n6_start", "n6_start_nl", "n6_short",
         "l33_step", "l3a_step", "l5_step", "b5_step_lo", "b5_step_hi", "b5_step_wc", "vd_step", "vd_step_wc",
         "p6_step", "p6_step_wc", "n6_step", "n6_step_wc", "vd_train", "main_plug", "main_tx", "analog_up"]
assert sorted(ORDER) == sorted(b["name"] for b in BENCHES)
BY_NAME = {b["name"]: b for b in BENCHES}
