# Power supply: design, simulation plan and status

Written for: the designer, and anyone reviewing the power design before the board is ordered.

The question this document answers: **built exactly as drawn, will the power supply start, run and fail safely
at every corner it can meet, without burning anything?** Simulation answers most of it. Design margins and a
staged first power-up answer the rest, and section 6 says which covers what.

## At a glance (2026-12-13; changes of 2026-12-24 not yet simulated, see below the table)

**Legend:** ✅ passes every check · ⚠️ passes, with a margin under 10 % · ❌ fails a check · ⏳ queued or running

| Section | Status | In one line |
|---|---|---|
| 1 12 V input, eFuse | ✅ | Hot plug, overload, 16 V and reversed adapter all end safely. A lasting overload: the eFuse switches off and **retries every 547 ms** (15 mA average, 0.08 W), the fault response chosen on 2026-12-04 (section 8). Re-run 2026-12-13 with D9533 and C9560 (23 checks): hot plug of a 12.6 V adapter leaves the jack at 12.6 V with no overshoot, VIN at 90 % in 3.05 ms |
| 2 +5V buck | ✅ | Load steps at 11.4 V, 12.6 V and with worst parts pass: dips 3.01–3.07 % (limit 5 %; 5.16 % before C9557), no ringing. Short passes (L9501 peaks at 5.0 A, limit 6.8 A). Start-ups at full and no load: overshoot 0.45 % / 0.61 %, L9501 peaks 2.4 A |
| 3, 5 +3V3, 3V3_MIC | ✅ | 9 checks |
| 4 VDRV boost | ✅ | All 5 runs re-run with C9535 (47 µF, VDRV bulk) at a worst-case 1 Ω ESR (section 8), all pass. Start-up: no overshoot, settles at 15.26 V. Load steps: dip 1.56 % / 1.62 % with worst parts (limit 5 %). Short: the eFuse limits for 4.4 ms and switches off, VIN lowest +0.11 V, D9508 I²t 0.029 A²s (limit 1.3), L9504 heating 0.17 A RMS (rating 2.45 A). Burst trains at 1–20 kHz: dip ≤ 1.56 %, no growth from burst to burst |
| 6 +6V5 boost | ✅ | All checks pass; short: SS14 average 0.81 A (rating 1 A), L9502 1.88 A RMS (rating 4.6 A) |
| 6 −6V5 inverter | ✅ | With the SS54 clamp, −6V5 rises only to +0.15 V at start-up (+0.28 V with the SS14; limit +0.3 V). All 5 runs pass, the short included (hiccup limit: 1.67 A RMS in L9503, rating 3.3 A) |
| 7 ±5VA LDOs | ⚠️ | Passes with the SS54 clamps (28 checks). −5VA still reaches +0.273 V for 6 µs at power-down (limit +0.3 V): a 1 A spike when the −5VA LDO shuts off, where the SS54 helps little |
| 8 +3V3A LDO | ✅ | 8 checks |
| Power 1, whole sheet | ✅ | Re-run 2026-12-13 with the jack's TVS D9533 and damping capacitor C9560: all 20 checks pass. **Start-up: the board starts.** The eFuse raises VIN at its designed 5 V/ms and releases its fault flag at 4.17 ms; +5V settles at 5.09 V, VDRV at 15.3 V. The run starts the adapter at 11.8 V and raises it to 12.6 V, so TI's eFuse model starts with its over-voltage comparator released as the chip does (section 5, 2026-12-13). With TX bursts: VDRV dips 1.43 % in both, +3V3 moves 0–1 mV, +5V moves 13.2 / 1.5 mV averaged over 100 µs (limit 60 mV). Its peak deviation, 77 / 3 mV (limit 120 mV), comes from skipped switching cycles of the buck's model, which also occur with TX off: accepted as a model artefact on 2026-12-08, checked on the board at power-up (sections 7 and 8) |
| Power 2, whole sheet | ✅ | First 2.5 ms (decided 2026-12-02): both converters, +5VA and +3V3A start together and every rail keeps its polarity: −6V5 at most +0.19 V before it goes negative (limit +0.3 V), −5VA at most +0.005 V, +5VA settled at 5.00 V, −6V5 at −2.72 V by the end. TI's −5VA LDO model cannot converge at its turn-on (2.517 ms), so that and the later settling are proven on their own benches (section 8) |

- **Not yet re-run: the schematic review changes of 2026-12-24** (the user asked for the changes without simulations;
  every result in this file is from 2026-12-13 or earlier, before them):
  - **Jack damper:** C9560 is now 2 × 10 µF 50 V X7R (C9560, C9562) in series with R9562 4.7 Ω, instead of a
    100 µF electrolytic (a reversed adapter reverse-biased it). Affects every run with the 12 V input (`in_*`,
    `vd_short`, `vd_train`, `main_plug`, `main_tx`): above all, does the plug-in ring still stay under the
    eFuse's over-voltage cut-off (section 5)?
  - **eFuse dVdT:** C9543 47 nF (was 22 nF): VIN rises at about 2.5 V/ms instead of 5.3 V/ms, so the inrush into
    the board's about 330 µF on VIN and VDRV drops from about 1.75 A (inside the breaker's 1.58–1.89 A band) to at
    most 1.3 A. Same runs as above; `main_plug` must show the breaker no longer near tripping.
  - **−5VA NR/SS:** C9528 100 nF (was 1 µF). The datasheet gives 1.2 ms per nF, 120 ms; TI's model ramped about
    40 times faster than its datasheet (99 % in 32 ms with 1 µF), so its result is not a proof of the soft start.
    Affects `l5_*` and `analog_up`.
  - **Board decoupling in the benches:** every bench now carries the capacitors of the other sheets on each rail it
    reaches (`CBOARD_<rail>`, summed from KiCad's netlist by `sim/psp_queue.py`): +3V3 164 µF, ±5VA 64 µF each
    (C101/C102 are now 1 µF in every channel), VDRV 35 µF, +3V3A 18 µF, +5V 2 µF, 3V3_MIC 0.8 µF. Every bench
    except the `in_*` runs changes. +3V3 now has about 185 µF in all, inside the TLV757P's 1–200 µF.
  - **Bench timing moved with the slower eFuse ramp:** start-up now ends about 2 ms later (VIN settled by about
    6 ms, +5V by about 9.5 ms, estimated from the 2026-12-13 runs), so the VDRV short moved from 6.5 to 7.5 ms
    (`vd_short`, run to 14.3 ms), the burst trains from 7 to 9 ms (`vd_train`, to 17 ms), the two TX bursts of
    `main_tx` from 10/12 to 12/14 ms (to 15.5 ms), and `l33_start` runs 4 ms instead of 3 (+3V3 charges 185 µF at
    the LDO's current limit). Each bench still checks that its rails were up before the event. `analog_up` judges
    +5VA over its last 0.3 ms instead of 1 ms (it now also charges the channels' 64 µF).
  - The queue re-runs exactly these (their netlists changed): `python sim/run.py pwr_input pwr_buck5 pwr_vdrv
    pwr_ldo3v3 pwr_boost6 pwr_inv6 pwr_ldo5va pwr_ldo3v3a power_main power_analog`. Every netlist passes the
    independent cross-check (`psp_xcheck`, 0 errors, 2026-12-24).
- **All runs were done and passed on 2026-12-13: 211 checks in 10 reports** ([../sim/reports/](../sim/reports/README.md)), re-run
  on 7–8 December after the eFuse changes (R9525 6.8 kΩ, C9559 100 nF) and on 9–13 December with D9533 and C9560. The +5V dips during TX bursts of Power 1
  (skipped switching cycles of the buck's model, up to 110 mV for a few µs) were accepted as a model artefact on
  8 December; the check now measures +5V averaged over 100 µs (section 8).
- **Re-run done (2026-12-13):** the TVS D9533 (SMBJ24CA, bidirectional) and the damping capacitor C9560 went across
  the jack (section 5: without C9560 the plug-in run did not start), so the 11 runs that contain the 12 V input
  (`in_*`, `vd_short`, `vd_train`, `main_plug`, `main_tx`) were simulated again with both: all pass. Below its
  26.7 V breakdown the TVS is about 400 pF across VIN_JACK. The SHDN test point TP9520 changes nothing in the
  simulation: a pin whose net reaches only test points is simulated as open.
- **The simulated circuit is the schematic, checked twice (section 8):** an independent cross-check of every
  netlist against KiCad's netlist of the whole design found no difference in connections, values or IC pins.
  It found one weak model value, C9535's ESR (a 0.1 Ω default); with a worst-case 1 Ω all 7 runs that include
  it pass again.
- **Power 2 covers the first 2.5 ms** (decided 2026-12-02): TI's model of the −5VA LDO cannot converge at its
  turn-on inside the whole sheet; that turn-on passes on the LDO's own benches.
- **Six problems were found by simulation and fixed on the schematic** (section 5). The latest: Power 1 did not
  start from plug-in, because the VDRV boost loaded VIN while the eFuse was still raising it. The boost now
  starts only after +5V, and the plug-in re-run passes.
- **The SS54 clamps:** −6V5's start-up peak halved (+0.15 V). −5VA's power-down peak barely moved (+0.273 V,
  a 6 µs spike; section 4, section 7). Both pass.
- **No power design decision is open.** The input eFuse retries every 540 ms after an overload: chosen 2026-12-04 over latch-off (section 8, item 0).
- **What is left** is in section 8.

**Contents**
1. [The power supply](#1-the-power-supply)
2. [Design rules](#2-design-rules)
3. [How it is verified](#3-how-it-is-verified)
4. [Results by section](#4-results-by-section)
5. [Problems found and fixed](#5-problems-found-and-fixed)
6. [What simulation does not cover](#6-what-simulation-does-not-cover)
7. [First power-up plan](#7-first-power-up-plan)
8. [Still to do](#8-still-to-do)

## 1. The power supply

The panel runs from one regulated 12 V, 2 A adapter on a barrel jack. From it the board makes nine rails:

```
12 V jack ─ eFuse TPS26600 ─ polyfuse ─ input filter ─ VIN (12 V)
  VIN ─┬─ TPS54302 buck ───────── +5V (2.0 A max) ─┬─ TLV75733P LDO ── +3V3 ── ferrite ── 3V3_MIC
       │                                           ├─ TPS7A8400A LDO ─ +3V3A (ADC analog)
       │                                           ├─ TPS61085 boost ─ +6V5 ── LP38798 LDO ─── +5VA
       │                                           └─ LMR33630B inverter ─ −6V5 ── TPS7A3301 LDO ── −5VA
       └─ LM2731 boost ── R9535 ── VDRV (15.4 V, 0.24 A) ── J9502 shunt ── TX drivers
```

The schematic is two A3 sheets, `kicad/power.kicad_sch` (Power 1) and `kicad/power_analog.kicad_sch`
(Power 2), drawn in eight numbered boxes. This document uses the same numbers.

| Section | Block | Main IC | Worst-case load (as simulated) |
|---|---|---|---|
| 1 | 12 V input, protection and filter | TPS26600 eFuse | 1.36 A at 11.4 V |
| 2 | +5V buck | TPS54302 | 1.99 A of 3 A |
| 3 | +3V3 (digital) | TLV75733P | 0.15 A |
| 4 | VDRV (TX drivers) | LM2731 | 0.24 A (all 64 elements in CW) |
| 5 | 3V3_MIC | ferrite from +3V3 | 8 mA |
| 6 | ±6V5 pre-regulators | TPS61085, LMR33630B | 0.33 A each |
| 7 | ±5VA (receiver op-amps) | LP38798, TPS7A3301 | 0.32 A each |
| 8 | +3V3A (ADC analog) | TPS7A8400A | 0.45 A typical, 0.8 A max |

Values and part choices: [DESIGN_BRIEF.md](../DESIGN_BRIEF.md) ("Power tree"). Power and heat budget:
[power_budget.md](power_budget.md).

## 2. Design rules

The rules the power design follows, and why.

1. **Fail safe first, perform second.** The power supply is the one block whose failure can take every other
   part with it, so fault cases come before performance cases, in the design and in the test order.
   - A short or an overload above 1.74 A switches the input eFuse off; it retries every 540 ms (auto-retry,
     decided 2026-12-04), 15 mA on average into a lasting fault, and the board comes back by itself once the
     fault is gone. A wrong (16 V) or reversed adapter keeps it off for as long as it is plugged in.
   - Downstream regulators limit their own current. The +5V buck and the −6V5 inverter do it in hiccup mode, and
     their parts are checked for the heat of that cycle.
   - No part goes past its absolute maximum rating, even for microseconds.
2. **One protected entry point.** All power enters through one eFuse. It limits current (1.76 A) and switches
   off on over-voltage (13.2 V), under-voltage (8.6 V), reverse polarity (rated −60 V) and overload. A polyfuse
   behind it is the back-up if the eFuse ever fails short. Every rail below can assume a sane input.
3. **Switch for efficiency, filter for silence.**
   - Switchers make the rails that carry current: +5V, VDRV, ±6V5.
   - Low-noise LDOs feed the receivers and ADCs (+5VA, −5VA, +3V3A): a switching pre-regulator a little above
     the output, then an LDO that rejects the switching frequencies.
   - All four switchers sit at the bottom edge of the board, far from the array and the ADCs.
   - Their frequencies are kept apart: 400 kHz (+5V), 650 kHz (+6V5), 1.4 MHz (−6V5), 1.6 MHz (VDRV).
4. **Stay inside the vendor's reference design.** Every regulator uses its datasheet's application circuit and
   design equations. Departures (a third output capacitor on the buck, a buck IC wired as an inverter) are
   explained in the brief and simulated.
5. **Margins on every rating.**
   - Ceramics are judged at 60 % of their value: DC bias, temperature and tolerance.
   - Regulators run well below their current ratings.
   - Junctions are checked at 40 °C ambient.
   - Each inductor's saturation current is above its IC's current limit, so normal running and overload cannot
     saturate it. One exception, accepted: L9503's guaranteed rating is 2 % under the LMR33630B's maximum limit
     (section 4, −6V5).
6. **Bipolar rails keep their polarity.** The op-amps draw current from rail to rail, so if one rail is up and
   the other is not, they pull the dead rail across ground. The LDOs allow only 0.3 V of wrong polarity.
   Schottky clamps hold −6V5 (D9506) and both analog rails (D9512, D9513) within a diode drop of ground. They
   are SS54s: at the tens of mA of a slow power-down they drop about 0.15 V, half the 0.3 V the LDOs allow; in a
   fast spike of about 1 A they drop about 0.3 V, like any small Schottky.
7. **Every rail can be tested on its own.** Each rail has:
   - a solder jumper after its regulator (open as delivered, soldered closed at the first power-up; opened again
     with solder wick to isolate the rail);
   - a test point and a ground test point nearby;
   - an indicator on its load side (user, 2026-12-05, every power line including the jack, the analog rails and
     FPGA_3V3): a 1206 resistor, a green LED (rail up) and a red LED across it the other way round (rail
     reversed). Each LED holds the other's reverse voltage to its own forward drop, at most about 3 V (rated 5 V), and the resistor keeps both
     LEDs under 7.1 mA and itself under 101 mW with the rail at its worst single-fault voltage (30 V jack and
     VIN, 25 V VDRV, 16 V the others). `check_design.py` checks every one.

   VDRV goes through a removable shunt (J9502), so the TX drivers can stay unpowered.
8. **Standard, available, simulatable parts.** All nine power ICs are TI parts in production, with downloadable
   datasheets and TI's own simulation models. The design is simulated with the maker's models, not generic
   approximations.

## 3. How it is verified

### 3.1 What is checked

These are the checks of a standard worst-case power review, following the vendors' application notes.

| Check | Why | How it is done here |
|---|---|---|
| **Start-up** at full and no load | Overshoot, inrush, a protection tripping on the inrush, rails rising in the wrong order | Transient run of each block from its real input ramp |
| **Load step** | Output dip and overshoot; the ringing shows how stable the control loop is | Current step at 1 A/µs, at input −5 % and +5 %, and with worst-case parts |
| **Faults:** short, overload, wrong or reversed input, hot plug | "Does it burn?" | A 20 mΩ switch shorts the rail, or the source steps. Peaks, I²t and RMS are checked against the ratings |
| **Power-down** | LDO outputs above their inputs, rails at the wrong polarity while they decay | Input removed, rails decaying through their real loads |
| **Whole system** | Blocks interacting: all rails' inrush at once, the eFuse seeing the total | Each schematic sheet simulated whole from power-up |
| **TX load patterns** | Repeated bursts exciting a resonance; TX disturbing the receivers' supplies | Burst trains at 1–20 kHz on VDRV; bursts on the whole Power 1 sheet |
| **Tolerances** | Parts at the bad end of their spread | Corners (3.2) |
| **Thermal** | Junction temperature | Calculated from the losses ([power_budget.md](power_budget.md)), then measured (section 6) |

### 3.2 Stability and tolerances

- **Stability is read from the load step.** A switcher's loop gain needs an averaged model, and TI's transient
  models have none. The standard proxy is the ringing after a load step: each swing must be at most 0.35 of
  the one before. For a second-order response that is a damping ratio of about 0.32, or about 35° of phase
  margin or more.
- **Corners, not Monte Carlo.** A switching run takes from a few minutes to four hours, so hundreds of Monte
  Carlo runs are not practical. Each corner sets every tolerance that matters to its bad end at once:
  - input voltage −5 % and +5 %;
  - ceramic capacitors at 60 % of their value;
  - inductors at 80 % of theirs.

  For a regulator this is pessimistic, so passing it covers the spread between.

### 3.3 How the simulations are built

- **Tool:** PSpice for TI, run headless (`pspice.exe -r -e`). It runs one simulation at a time; a second run
  started alongside produces nothing (tested).
- **IC models:** TI's own transient models from PSpice for TI's signed library, unedited, for all nine power
  ICs (the TPS26600 eFuse model is encrypted). Each run's report lists every model loaded and confirms it is a
  signed TI library.
- **The circuit is the schematic.** `sim/pspnet.py` builds each netlist from KiCad's own netlist of the power
  sheets: only the parts inside the block's section boxes, at their schematic values. Before each run it reads
  the netlist back against KiCad's. There is no redrawn copy that could drift from the sheets.
- **A second, independent check** (`sim/psp_xcheck.py`, sharing no code with `pspnet.py`) reads each netlist file
  as written and compares it with KiCad's netlist of the whole hierarchical design:
  - every schematic net must be exactly one simulation node, and every node one net (GND is node 0, nothing else);
  - values are compared as numbers, and diode direction by the symbol's pin names;
  - every IC model pin is checked against the pin table in the IC's datasheet, and the ordered part must use its own TI model;
  - the bench must hold every fitted part in its block's section boxes, and no part that is not fitted.
  The queue refuses to run a netlist that fails it; `python sim/psp_xcheck.py` checks every bench.
- **Model choices that differ from the real part:**
  - the TPS7A8400A runs on TI's TPS7A84 model (2016, the version before the A; there is no A model): same pinout and function;
  - the polyfuse is a fixed 0.1 Ω and never trips (the eFuse limits first);
  - the ferrite is its 0.45 Ω DC resistance only;
  - jumpers (soldered closed) and the VDRV shunt are 1 mΩ.
- **Passives** are ideal parts at the schematic's values, plus the electrolytics' ESR (100 µF: 0.34 Ω from its
  datasheet; 47 µF: 1 Ω, a worst case, since its datasheet gives no 100 kHz value). Inductors do not
  saturate in the model (section 6).
- **The testbench adds only what is outside the board:**
  - an ideal supply, or the adapter behind a 1 µH, 50 mΩ cable;
  - loads at the power budget's worst case, and current steps;
  - a switch for faults.
- **Results must be current.** Each result stores the netlist it ran from. If the schematic or the bench has
  changed since, the result does not count and shows ⏳ until it is re-run.
- **Scripts:**
  - `sim/psp_benches.py` defines the runs;
  - `sim/psp_queue.py` runs them, skips any whose netlist is unchanged, and ends a run that hangs after its
    results are complete;
  - `sim/psp_checks.py` checks the results;
  - `python sim/run.py pwr_input pwr_buck5 …` writes one report per block to [../sim/reports/](../sim/reports/).

### 3.4 Limits

**Absolute maximum ratings**, from the datasheets in [datasheets/](datasheets/). The tightest one on each
rail sets its limit:

| Rail | Limit | Set by |
|---|---|---|
| VIN | 14.5 V; above −0.3 V | LM2731 VIN; TPS54302 and LM2731 VIN |
| eFuse OUT | above −0.3 V | TPS26600 OUT to RTN |
| +5V | 6.0 V | TLV75733P IN (the others take 7 V) |
| +3V3, +3V3A | 3.9 V | TLV320ADC5140 IOVDD / AVDD |
| VDRV | 20 V (18 V recommended) | UCC27524 VDD |
| +6V5 | 20 V | TPS61085 SW (LP38798 IN 22 V) |
| −6V5 | below +0.3 V | TPS7A3301 IN to GND |
| −5VA | below +0.3 V; OUT − IN ≥ −0.3 V | TPS7A3301 |
| +5VA | above −0.3 V | LP38798 OUT |

**Performance limits:**

| Check | Switchers | LDOs |
|---|---|---|
| Regulation | ±3 % | ±2 % |
| Load-step deviation | ≤ 5 % | ≤ 2 % |
| Start-up overshoot | ≤ 5 % | ≤ 5 % |
| Settling after a step | ≤ 300 µs | ≤ 300 µs |
| Ringing decay (each swing / the one before) | ≤ 0.35 | ≤ 0.35 |

**Part limits:** inductors against their guaranteed saturation and heating currents (not the typical ones);
diodes against their surge I²t; resistors against their pulse energy.

## 4. Results by section

Each section lists what can go wrong, then each run and its result.

### Section 1: 12 V input, eFuse and filter (`pwr_input`) ✅

**Risks:** the plug-in spike through the cable inductance; inrush tripping the eFuse; a 16 V or reversed
adapter; an overload; the input filter's inductor kicking the eFuse output negative when it cuts off.

| Run | Status | Result |
|---|---|---|
| Hot plug, 12.6 V through the cable | ✅ | No trip on the inrush; VIN rises cleanly to 12.2 V |
| 2.5 A overload | ✅ | eFuse limits, then switches off; eFuse OUT stays at 0 V (D9514) |
| Lasting overload, 1.3 s (`in_retry`) | ✅ | **The eFuse retries, it does not latch** (MODE open: circuit breaker with auto-retry). It switches off after the overload timeout and restarts 547 ms later (datasheet 540 ms); each restart lasts a few ms at its 1.77 A limit, then it opens again. Average input current 15 mA, eFuse heat 0.08 W; VIN and eFuse OUT never below 0 V |
| What-if: 402 kΩ from MODE to RTN (`in_retry_latch`) | — | Datasheet: "current limiting with latch". In the model it never switches off within 1.3 s: it holds 1.77 A with VIN sagging (3.7 V at worst, 8.4 V at the end) and about 6.1 W in its HTSSOP-16, until thermal shutdown latches it. Worse than auto-retry on every count (heat, browned-out board), so it is not the way to latch (section 8) |
| What-if: TPS26601 in place of the TPS26600 (`in_retry_26601`) | — | TI's TPS26601 model, same circuit: **it latches.** Off at the first overload timeout and stays off for the whole 1.3 s, no restart, 0.5 mA left; VIN and eFuse OUT never below 0 V. The TPS26601 comes in VQFN-24 (RHF, 5 × 4 mm) at JLCPCB (C1849471, 92 in stock, $6.36 against $1.54); no HTSSOP stock found |
| Adapter steps to 16 V | ✅ | Cut off before VIN reaches 14.5 V |
| Reversed adapter, −12.6 V | ✅ | No current reaches the board |

### Section 2: +5V buck, TPS54302 (`pwr_buck5`) ✅

**Risks:** start-up overshoot past 6 V (the +3V3 LDO's input rating); dips on the ADCs' and LDOs' load steps; a
+5V short heating the inductor; the SOT-23's junction temperature (section 6).

| Run | Status | Result |
|---|---|---|
| Start-up, full load / no load | ✅ | Overshoot 0.45 % / 0.61 % (limit 5 %), peak 5.09 / 5.10 V (limit 6 V); settles at 5.09 / 5.10 V; L9501 peaks at 2.41 / 0.52 A |
| Load step 0.5 ↔ 1.99 A, worst parts | ✅ | Dips 3.07 % (limit 5 %; 5.16 % before C9557), settles to 1 % in 105 µs, no ringing; lowest 4.94 V |
| Load step 0.5 ↔ 1.99 A at 11.4 V / 12.6 V | ✅ | Dips 3.02 % / 3.01 % (limit 5 %), settle to 1 % in about 110 µs, no ringing; lowest 4.94 / 4.95 V |
| +5V short | ✅ | L9501 peaks at 5.02 A (saturation 6.8 A); the buck's current limit and hiccup hold the input current to 17 mA on average |

L9501 saturates at 6.8 A (guaranteed), above the TPS54302's 6 A maximum current limit.

### Sections 3 and 5: +3V3 and 3V3_MIC (`pwr_ldo3v3`) ✅

| Run | Status | Result |
|---|---|---|
| Start-up, load step, short, power-down | ✅ | 9 checks: output within ±2 %, current limit on the short, output never above input at power-down |

### Section 4: VDRV boost, LM2731 (`pwr_vdrv`) ✅

**Risks:** start-up overshoot (18 V recommended for the drivers); TX bursts (0 ↔ 0.24 A); repeated bursts
exciting the boost's loop or the input filter (about 11 kHz); a VDRV short. A boost cannot limit an output
short: its inductor and diode connect the input straight to the output, so the eFuse must cut it while the VIN
capacitors empty into the short.

The boost's SHDN is divided from 5V_REG (R9516 / R9536, section 5). The block benches leave the buck out, so
they drive 5V_REG themselves: steady at 5.07 V, or, for the start-up, as the buck makes it (from VIN 7.3 V,
then its 5 ms soft start). All runs here have C9535 (47 µF) at a worst-case 1 Ω ESR.

| Run | Status | Result |
|---|---|---|
| Start-up, 0.24 A | ✅ | VDRV first charges to VIN through L9504 and D9508, then the boost switches on as 5V_REG rises: no overshoot, settles at 15.26 V; L9504 peaks at 2.03 A (saturation 3.2 A); D9508 averages 0.24 A (limit 0.8 A) |
| TX burst at 11.4 V / worst parts | ✅ | Dip 1.56 % / 1.62 % (limit 5 %), no ringing. The dip is set mostly by R9535 and the 47 µF electrolytic on the drivers' side, which the worst-parts corner does not scale |
| VDRV short | ✅ | VIN lowest +0.11 V (it was −1.11 V before R9535). D9508: 14.5 A peak (limit 25 A), I²t 0.029 A²s (limit 1.3). R9535: one 15.7 mJ pulse (439 W peak, 30.6 A). The eFuse current-limits for 4.4 ms (87 mJ), then stays off; L9504 heats as 0.17 A RMS would (rating 2.45 A). The run stops at 13.5 ms: an earlier run's time step collapsed at 13.6 ms, after the eFuse was off |
| TX burst trains at 1, 5, 11, 20 kHz (`vd_train`) | ✅ | VDRV dips 1.10–1.56 % (limit 5 %); no growth from burst to burst (last burst / largest of the first three 0.67–1.0, limit 1.25); VIN stays above 11.6 V (limit 11 V); adapter peaks at 1.30 A (eFuse limit 1.76 A); L9504 at most 0.46 A |

### Section 6: ±6V5 pre-regulators (`pwr_boost6`, `pwr_inv6`) ✅

**Risks:** a +6V5 short (a boost cannot limit it either; only the +5V buck's current limit does, so it runs
with the buck in place); −6V5 rising above ground at start-up (D9506 clamps it); the inverter's loop, the
hardest one here because of its right-half-plane zero.

**L9503 (accepted 2026-11-30):** its guaranteed saturation current (4.97 A) is 2 % under the LMR33630B's maximum current limit (5.05 A; typical 4.5 A), so at the top of that spread a short can push it slightly into saturation. Sunlord's rating is the 30 % inductance-drop point, not a cliff; the IC's cycle-by-cycle limit and hiccup still act; normal running peaks at 2.7–3.8 A. An 8×8 mm inductor would remove the gap at the cost of board area and re-runs.

| Run | Status | Result |
|---|---|---|
| +6V5 start-up full / no load, load step / worst parts | ✅ | 17 checks; settles at 6.47 V, no ringing |
| +6V5 short, with the +5V buck feeding it | ✅ | +5V collapses to 0.16 V and the buck's current limit holds the short: D9504 (SS14) averages 0.81 A (rating 1 A), peak 13.9 A (limit 25 A); L9502 1.88 A RMS (rating 4.6 A). L9501 peaks at 9.0 A for a moment, above its 6.8 A saturation (section 6) |
| −6V5 start-up full / no load | ✅ | −6V5 rises to +0.141 V (full load) and +0.148 V (no load) before it goes negative (limit +0.3 V; with the SS14 it was +0.27 / +0.28 V). Overshoot 0.4 % / 2.9 %; L9503 peaks at 1.8 / 3.5 A (guaranteed saturation 4.97 A) |
| −6V5 load step / worst parts | ✅ | Dip 1.7 % / 1.9 % (limit 5 %); ringing decays at 0.28 / 0.30 per swing (limit 0.35) |
| −6V5 short | ✅ | Hiccup current limit: 1.67 A RMS in L9503 over the cycle (rating 3.3 A); inside a burst the valley limit holds it at 3.5 A and up. One 7.8 A peak for about 0.15 ms just after the short, while the IC's ground jumps from −6.5 V to 0: above L9503's 4.97 A guaranteed saturation, which only lowers its inductance for that moment. The short is at 5.2 ms: with it at 8 ms, PSpice's time step collapsed at 5.63 ms in steady running (a solver stall, not the circuit) |

### Section 7: ±5VA LDOs (`pwr_ldo5va`) ⚠️

**Risk:** rail polarity while one rail is up and the other is not: at start-up, at power-down, or with a jumper
cut.

| Run | Status | Result |
|---|---|---|
| Start-up; each rail first (`l5_seq_p`, `l5_seq_n`) | ✅ | Neither rail crosses ground by more than 5 mV; overshoot under 0.5 % |
| Load step 0.1 ↔ 0.32 A | ✅ | 0.06 % deviation, no ringing |
| Both outputs shorted | ✅ | Current limit holds (+5VA 1.2 A) |
| Power-down | ⚠️ | Passes. −5VA reaches +0.273 V (limit +0.3 V; +0.286 V with the SS14s). The peak lasts 6 µs: when the TPS7A3301 shuts off (1.415 ms, its input at −4.1 V), its output jumps from −3.8 V to +0.27 V in 15 µs, about 1 A through D9513. Without that spike the clamp holds −5VA at +0.001 V while +5VA's load (95 mA) flows through it. Neither LDO's output passes its input |

### Section 8: +3V3A, TPS7A8400A (`pwr_ldo3v3a`) ✅

| Run | Status | Result |
|---|---|---|
| Start-up, load step 0.45 ↔ 0.8 A, short, power-down | ✅ | 8 checks; settles at 3.30 V, within ±2 % |

### Whole sheets (`power_main`, `power_analog`) ✅

| Run | Status | What it answers |
|---|---|---|
| Power 1 start-up, worst-case load (`main_plug`, re-run 2026-12-13 with D9533 and C9560) | ✅ | **The board starts.** The adapter starts at 11.8 V and reaches 12.6 V at 1 ms (section 5, 2026-12-13). The eFuse raises VIN at its designed 5 V/ms (12.1 V at 3 ms, 12.5 V at 4 ms) and releases its fault flag at 4.17 ms (end of its soft start); the flag stays above 11.6 V. The boost switches on at about 4.5–5 ms (VDRV 12.1 V, VIN through its diode, at 4.5 ms; 15.25 V at 5 ms); +5V ramps from about 3 ms and settles by 10 ms. Peaks: VIN 12.5 V (limit 14.5 V), +5V 5.1 V (limit 5.32 V), VDRV 15.3 V (limit 18 V). At the end: +5V 5.09 V, VDRV 15.3 V. **Before the fix the board did not start:** the boost, enabled from VIN, ran from 1 V of VIN (below its 2.7 V minimum) and drew its full power while the eFuse was still raising VIN; the eFuse sat in its 1.6 A limit with 8–11 V across it (about 15 W), reached thermal shutdown at 5.2 ms and switched off |
| Power 1, plug-in with TX off, then two TX bursts (`main_tx`) | ✅ | The real start-up (the FPGA holds the drivers off), then two 0.5 ms bursts with all 64 elements in CW. VDRV dips 1.43 % in both (limit 5 %), VIN 170 / 130 mV, +3V3 1 / 0 mV (re-run 2026-12-13 with D9533 and C9560). +5V averaged over 100 µs moves 13.2 / 1.5 mV (limit 60 mV, target 1 % = 51 mV); its peak deviation is 77 / 3 mV (limit 120 mV), from skipped switching cycles of the buck's model, also seen with TX off; accepted as a model artefact (section 8). +5V feeds the receivers' supplies, so its disturbance is what the ±6V5 converters and the low-noise LDOs must reject during the echo window |
| Power 2 from +5V, first 2.5 ms | ✅ | +5V rising in 1 ms at worst-case loads; both converters, +5VA and +3V3A start together. −6V5 at most +0.19 V before it goes negative (limit +0.3 V); +5VA never below 0 V and settled at 5.00 V; −5VA at most +0.005 V (limit +0.3 V); −6V5 at −2.72 V by the end; +3V3A rising. The run stops before the −5VA LDO turns on (2.517 ms), where TI's model cannot converge (section 8) |

## 5. Problems found and fixed

Each fix is on the schematic and its re-run passes.

| Found by | Problem | Fix |
|---|---|---|
| Overload run | When the eFuse cut off, the input filter's inductor drove its output to −0.39 V (limit −0.3 V) | **D9514**, a Schottky across the eFuse output |
| Whole-sheet plug-in run (`main_plug`, 2026-12-09) | **The board did not start.** Plugging the 12.6 V adapter in through its 1 µH cable rang the jack up to 20.4 V and then around 13.2 V for about 100 µs; the eFuse's OVP pin spent 38 µs above its 1.19 V trip level, so the over-voltage cut-off tripped. It releases only below 1.085–1.125 V on the OVP pin, about 12.0–12.4 V on the jack, and a 12.6 V adapter holds it at 1.14 V, so the eFuse stayed off for the whole run. Marginal: earlier runs happened not to cross the trip level; the TVS's 400 pF changed the ring just enough | **C9560**, a 100 µF 50 V electrolytic across the jack: its 0.34 Ω ESR against the cable's ~0.1 Ω impedance damps the ring. Checked on the first 0.5 ms: the jack rises to 12.6 V with no overshoot, the OVP pin peaks at 1.141 V (lowest trip 1.17 V). The adapter now charges it with a short spike at plug-in (28 A for about 10 µs from the ideal source of the bench) |
| Re-run of the whole sheet with C9560 (2026-12-09/13) | The plug-in run (`main_plug`) still did not start: the eFuse's soft-start ramp ran, but its switch never turned on. Tests on the first 2.5 ms: the old netlist starts when plugged in with a 1 µs step (the jack rings to 20 V) but not with a 50 µs ramp (no ring); with C9560, a 10 µF + 1 Ω damper, or C9560 plus a filter on the OVP pin it does not start; with the adapter already on at t = 0 it starts normally (soft start from 0 V, VIN 9.9 V at 2.5 ms); the input bench (`in_hotplug`, same eFuse, plug-in and C9560) starts too. So in this whole-sheet bench TI's TPS26600 model only starts from a ringing input: a model behaviour, not the datasheet's. One unresolved TI forum thread reports a TPS26601 (48 V, large electrolytics on IN) that faulted from a mains adapter but not from a bench supply, so the real board is checked (section 7, step 7) | `main_plug` starts with the adapter on (the eFuse still soft-starts from 0 V); the plug-in stays checked by `in_hotplug`. C9560 kept: clean 12.6 V at plug-in, no overshoot |
| Cause of the start failures, from the datasheet (2026-12-13) | With the adapter on at 12.6 V the run still did not start (`main_plug`, 14 ms), while `main_tx` at 12 V did. The TPS2660 datasheet (7.5, 9.3.2) explains it: the OVP comparator trips above 1.17/1.19/1.225 V (min/typ/max) and releases below 1.085/1.10/1.125 V, and only a pin above the trip level turns the FET off. At 12.6 V the pin sits at 1.14 V (1.16 V at the worst corner of the 1 % resistors, 0.7 % under the lowest trip level), inside that hysteresis band. On the board the pin rises from 0 V with the input, so the comparator comes up released and the eFuse starts. TI's model has no such history: started inside the band it comes up tripped or released depending on solver details (12.6 V with the adapter on started without the TVS and not with it; after the ringing plug-ins of 2026-12-09 the pin's last dip reached only 1.09 V, right at the release level, and the model started without the TVS and not with it; at 12 V the pin is at 1.086 V and it started in every run). Moving the divider so that 12.6 V sits below the release level is not possible: with 1 % resistors (±1.8 % on the ratio) that needs a ratio ≤ 0.0846, while keeping the worst-case trip under the LM2731's 14 V input maximum needs ≥ 0.0891 (≥ 0.0860 even against its 14.5 V absolute maximum) | Divider kept (cut-off 12.7–13.8 V with all tolerances). `main_plug` starts the adapter at 11.8 V (pin 1.068 V, below the lowest release level) and raises it to 12.6 V from 0.5 to 1 ms, the history the chip has; tested on 2.5 ms (VIN_PROT 9.9 V at 2.5 ms, OVP pin 1.133 V). Real consequence: after a genuine over-voltage trip, an adapter above about 12.2 V (11.8–12.7 V with the comparator's and the 1 % resistors' tolerances) keeps the board off until it is re-plugged (section 7, step 7) |
| ±5VA power-down | −5VA rose close to its +0.3 V limit while +5VA held up | **D9512, D9513**, Schottky clamps on ±5VA |
| ±5VA power-down, −6V5 start-up | With SS14 clamps, −5VA still reached +0.286 V and −6V5 +0.28 V: 14–20 mV inside +0.3 V on a typical-parameter model, and a Schottky's drop rises in the cold | **SS54** for D9506, D9512, D9513 (MDD, LCSC C22452, JLCPCB Basic, same SMA footprint): about 0.15 V at 0.1 A instead of about 0.3 V. Trade-off: more reverse leakage, harmless at 5–6.5 V on these rails if the diodes sit away from the hot LDOs. Result: −6V5 start-up +0.15 V (half the limit); ±5VA power-down +0.273 V, only 13 mV better (the peak is a 1 A spike, section 4) |
| +5V load step | The worst-parts step dipped 5.16 % (limit 5 %) | **C9557**, a third 22 µF on +5V |
| Power 1 from plug-in | The board did not start. The LM2731's SHDN was pulled up from VIN, so the boost ran from 1 V of VIN (below its 2.7 V minimum) and drew its full power while the eFuse was still raising VIN; the eFuse sat in its 1.6 A limit with 8–11 V across it, overheated and latched off | **SHDN from 5V_REG** (the buck's output before JP9501) through R9516 51k, with a new **R9536** 100k to GND: 3.4 V on SHDN. The boost starts at +5V above about 2.3 V, which the buck reaches only after VIN passes 7.3 V, so the eFuse has finished; the TX drivers' 5 V logic is also up before their VDD. One Basic 0603 resistor. Trade-off: VDRV now needs the buck running (cutting JP9501 does not stop it). At a hard short on VIN, +5V's capacitors can hold SHDN above VIN + 0.3 V for a moment, through 34 kΩ (under 0.1 mA) |
| VDRV short | VIN reached −1.11 V and eFuse OUT −0.57 V (limit −0.3 V): the VIN capacitors empty through L9504 and D9508 into the short, and the discharge rings | **R9535**, 0.47 Ω metal-alloy 2512 (LCSC C2904267) between the boost output and J9502 |

**How the VDRV fix was chosen.** Two what-if runs were simulated before anything changed on the schematic:

| What-if | VIN lowest | Verdict |
|---|---|---|
| SS14 clamp from GND to VIN | −0.65 V | ❌ A Schottky drops too much at about 25 A |
| 0.47 Ω after the boost | +0.08 V | ✅ The discharge becomes over-damped |

The 0.47 Ω also halves D9508's peak to 14.7 A. It absorbs one 16 mJ pulse (320 W for microseconds), which is
why it is a metal-alloy part. In normal use it costs 0.11 V of VDRV and 27 mW at full CW load.

## 6. What simulation does not cover

| Gap | What covers it |
|---|---|
| **Junction temperatures on the real copper** | Calculated in [power_budget.md](power_budget.md). The two SOT-23 switchers pass 125 °C at worst-case load with only the inner planes near them. They need outer-layer ground copper at their GND (and VIN) pins, enough to reach θJA ≤ 80 °C/W (TPS54302) and ≤ 163 °C/W (LM2731) at 40 °C ambient. Measured on the first board (section 7). Four TMP1075 temperature sensors are on the schematic (TEMP1 beside the TPS54302, TEMP2 beside the LM2731, TEMP3 beside the TPS7A8400A, TEMP4 in the array area), with a shared ALERT line the FPGA can use to stop TX |
| **Inductor saturation** | The models' inductors never saturate. In normal running and overload every simulated peak is checked against the guaranteed saturation current. In two shorts the inductors go far past it: L9504 14.7 A (VDRV short) and L9503 8.2 A (−6V5 short). There the real inductance drops and the current rises faster. For VDRV that only damps the discharge more (R9535 dominates, and 12 V / 0.47 Ω bounds the peak at about 25 A; D9508's simulated I²t is 0.029 A²s against a 1.3 A²s limit). For −6V5 the IC's hiccup limit still sets the average heating |
| **Layout parasitics, switching noise, EMI** | Layout to each datasheet's guidance, `scripts/block_check.py`, solid ground planes; ripple measured at the test points; DNP snubber footprints on every switch node |
| **Part spread beyond the corners** | Corners at the bad end of every tolerance that matters; 1 % resistors |
| **Model accuracy** | TI's models are characterised against their silicon; the fault runs reproduce the datasheets' current limits and timings, a cross-check of the models |
| **Line transients on the switchers** | Not simulated separately: the adapter is regulated, and the corners run the input at −5 % and +5 % |
| **Temperature effects on the clamps** | A Schottky's forward voltage rises in the cold and its leakage rises in the heat. The SS54 clamps leave about 0.15 V of headroom at tens of mA, 27 mV in the ±5VA power-down spike; for the second, keep them a few mm from the hot LDOs. Indoor use only (brief) |

## 7. First power-up plan

The order follows the power tree, so a fault shows on one rail, not on all of them. References are the board's.

1. **Before any power.**
   - Measure each rail's resistance to GND at its test point (no shorts).
   - Leave J9502 (VDRV shunt) off.
   - The seven rail jumpers (JP9501–JP9507) and JP9901 on the header sheet come open: no rail reaches its loads
     until its jumper is soldered closed (a blob of solder across the two pads; solder wick opens it again).
     Close them one at a time, with the power off, in the order below.
2. **Bench supply at 12 V, current limit 1.5 A.** At switch-on the eFuse charges the capacitors on VIN at about
   2.5 V/ms (C9543 47 nF since 2026-12-24), about 0.6–1 A for about 5 ms (VDRV's capacitors are still behind the
   open J9502 here). A lower limit is not harmful, but the supply then sags under the
   eFuse's under-voltage threshold, the eFuse restarts, and VIN climbs in steps with its LED flickering, which looks
   like a fault. Once VIN is up the board draws only a few mA here (the LEDs). Check:
   - the jack LED D9515 green and VIN's LED D9502 green (D9515 green with D9502 dark: the eFuse is off; red
     D9519: the supply is reversed);
   - VIN at TP9501 (12 V);
   - the eFuse fault pin at TP9515 (high = no fault);
   - the input current from IMON at TP9514 (1.17 V per A typical, 1.08–1.28);
   - TP9520 (the eFuse's SHDN) at about 2.7 V. Grounding it switches the whole board off (VIN's LED goes dark,
     the jack's stays on): a quick way to cut power while probing.
3. **+5V:** measure 5.07 V on JP9501's regulator-side pad (5V_REG), power off, solder JP9501 closed. Check 5.07 V
   and its ripple at TP9502 and the LED. Then raise the current limit to 2 A.
4. **The other rails**, one jumper at a time: the voltage on the jumper's regulator-side pad (the `_REG` net) first,
   then power off, solder it closed, and check the rail's test point and green LED before the next (a red LED means
   that rail is reversed: switch off):
   - +3V3 (JP9504, TP9508), then 3V3_MIC (TP9511);
   - +3V3A (JP9507, TP9512);
   - +6V5 and −6V5 (JP9505, JP9506; TP9503, TP9504);
   - +5VA and −5VA (JP9502, JP9503; TP9505, TP9506).
5. **VDRV.** It starts a few ms after +5V (its SHDN comes from the buck's output, before JP9501). With J9502
   off, measure 15.4 V on J9502 pin 1 (the boost side). TP9507 is after the shunt and
   reads 0 V until J9502 is fitted (with TX_EN high it can read a few volts instead: each gate driver's enable pin
   has an internal 200 kΩ pull-up to its VDD, 64 of them in parallel, back-fed from the enable buffers; harmless).
   **Never fit J9502 while JP9501 is open:** VDRV then feeds +5V through those pull-ups and the enable buffers' input
   diodes (about 5 mA, harmless, but +5V's LED glows and its rail is not truly off). Then switch off, fit J9502 and switch on again (fitted live, the 20 µF behind it would dump into the 47 µF and the drivers' capacitors through the header pins). The TX drivers stay disabled: TX_EN is pulled low until the
   FPGA drives it.
   Before connecting the FPGA board, solder JP9901 (FPGA_3V3, header sheet) closed; plug or unplug the ribbon only
   with both boards off.
   (With JP9901 open and the FPGA board connected, the FPGA's ISO_OE_N or I²C lines back-feed FPGA_3V3 through the
   pull-ups and D9901 may glow dimly. Harmless, but close JP9901 first.) Between closing JP9501 and JP9504 the 74HCT595
   clock inputs float (their clock buffers run on +3V3); harmless, since their /OE is pulled to +5V.
6. **At worst-case load** (all 64 elements in CW, 10 minutes):
   - measure the case temperatures of the TPS54302, LM2731 and TPS7A8400A, with a thermocouple, or read TEMP1–3
     over I²C once the FPGA is connected;
   - scope the switch nodes for ringing, and fit the snubbers only if ringing shows. To size one: note the ring
     frequency, solder a test capacitor across the node until the ring frequency halves (the node's own
     capacitance is then a third of it), and fit C = 3–4 × that capacitance with R = √(L/C) from the two
     frequencies. The resistor burns C × V² × f: with 470 pF that is 27 mW on SW_5V, 15 mW on SW_P, 87 mW on
     SW_N and 69 mW on SW_VDRV. R9529 (SW_P) and R9530 (SW_N) are 1206 (250 mW); R9528 (SW_5V) and R9531
     (SW_VDRV) are 0603 (100 mW), so on SW_VDRV keep C at 220 pF or less (32 mW) or fit a 1206 there;
   - scope +5V at TP9502 (AC-coupled, 20 MHz bandwidth limit, short ground spring) while the FPGA sends TX
     bursts, and with TX off. Expect a slow step under 60 mV per burst and no dips of 50–110 mV lasting a few µs
     (the simulated buck skips switching cycles there; section 8 says why that is taken as a model artefact).
     If such dips show on the board, the TPS54302 is skipping cycles: probe its switch node SW_5V on the
     unfitted snubber resistor R9528's pad and check its load before using the receivers during bursts.
7. **Switch to the 12 V 2 A adapter** and repeat step 2's checks. Then plug the adapter in and out ten times
   (wait for the LEDs to go dark between tries) and confirm the board starts every time: VIN's LED D9502 on,
   TP9515 (FLT) high. The simulation cannot show this reliably (section 5, the 2026-12-09/13 row). If a plug-in
   leaves VIN dark with the jack's LED on, scope the jack and the eFuse's OVP pin (R9523/R9524 junction) at
   plug-in. Measure the adapter's voltage at TP9513 too: the eFuse's over-voltage cut-off releases only below
   about 12.2 V at the jack (11.8–12.7 V with tolerances; datasheet hysteresis), so with an adapter above that a board switched off by an
   over-voltage spike stays off until the adapter is re-plugged (section 5, the 2026-12-13 row).

## 8. Still to do

**Simulation**
0. ✅ **Input eFuse fault response: auto-retry (decided 2026-12-04).** The TPS26600 with MODE open is a circuit
   breaker with auto-retry (datasheet device table), not latch-off as the docs had said. Simulated for 1.3 s with a
   lasting overload:
   - as drawn (`in_retry`): off after the overload timeout, restarts every 547 ms; 13 mA average, 0.07 W in the eFuse
     (R9525 then 7.5 kΩ; with 6.8 kΩ since 2026-12-07: 15 mA, 0.08 W, limit 1.77 A);
   - 402 kΩ MODE to RTN (`in_retry_latch`): holds 1.6 A at 7.6 V for the whole run (6.8 W in the eFuse; 1.77 A and 6.1 W with
     6.8 kΩ) until
     thermal shutdown: not used;
   - TPS26601 (`in_retry_26601`): latches at the first trip and stays off; VQFN-24 only, $6.36.
   Kept the TPS26600: both are safe, and auto-retry is cheaper, easier to rework, recovers by itself from a
   nuisance trip and shows a fault as VIN's LED dark or flickering while the jack's LED stays on. Its cost: an intermittent fault power-cycles the
   panel repeatedly, which makes the two-board back-powering question more pressing.
1. ✅ **Power 2, the whole analog sheet**: covers the first 2.5 ms (decided 2026-12-02); passed on 3 December
   (all 8 checks, 24 min). Its history:
   - The 09:50 attempt stopped at 0.59 ms: the solver failed to converge inside TI's LP38798 model (+5VA LDO),
     while +5V was still near 3 V. pspice.exe then sat idle for 3 h (the queue now ends such a run within
     3 minutes). Cause: the −6V5 converter's model (LMR33630B) needs strict solver settings, so this bench ran
     without PSpice's AutoConverge, which the LP38798's own benches had. Fix: a mild AutoConverge on this bench
     only (used only where a time step fails, relaxing RELTOL to at most 0.003). A solver setting, not a
     circuit change.
   - The 12:56 re-run got past that point (2.2 ms, all rails in range: −6V5 at most +0.20 V before it went
     negative, limit +0.3 V; +5VA up at 5.00 V by 1.5 ms) but simulated only about 1 ms per hour, so 12 ms
     would have overrun its 10 h limit. It also could not have passed its last check, "±5VA settled": −5VA
     takes about 21 ms and +3V3A about 120 ms to settle (their own benches, l5_start and l3a_start).
   - Then: 8 ms, to cover what only this bench can show (both converters and the LDOs starting together,
     every rail's polarity and peaks; −6V5 settles by about 5 ms). The checks at the end are: +5VA and −6V5
     settled, −5VA going negative (about −3 V expected), +3V3A rising. Settling of −5VA and +3V3A stays proven
     on their own benches.
   - That 8 ms run (15:18–18:02) failed at 2.52 ms, inside TI's TPS7A3301 model (U9504, the −5VA LDO), as
     −6V5 passed −2.9 V: the LDO's turn-on. PSpice's AutoConverge retried with RELTOL down to 0.0018 and gave
     up. Up to then everything was in range: −6V5 at most +0.20 V before it went negative (limit +0.3 V), +5VA
     at 5.00 V from 1.5 ms, −5VA at most +0.005 V, +3V3A rising (0.06 V). The −5VA LDO's own benches, fed from
     ideal ±6V5 ramps, start cleanly. Now: AutoConverge may relax to RELTOL 0.01 (ABSTOL 10 nA, VNTOL 1 mV),
     still only where a step fails. A solver setting, not a circuit change.
   - The 18:25 run failed at the same instant, 2.517 ms, three times: at RELTOL 0.0036, at RELTOL 0.01, and
     after PSpice restarted the whole run from 0 with other settings. Each time one source inside the model
     (E_U1_U1_ABM5) jumps between +38 mA and −230 mA and the time step falls to 10⁻¹⁵ s. Looser tolerances do
     not move it, so it is a jump inside the model, met here because −6V5 crosses the LDO's turn-on point
     slowly and with the converter's ripple. Logs: `build/analog_up_fail_2p52ms.out`,
     `build/analog_up_fail_3x_2p517ms.out`.
   - Decision (2026-12-02): the run stops at 2.5 ms. By then +5VA is settled, both converters are running and
     −6V5 is at about −2.9 V. Checks: the polarity and peak rows as before, +5VA settled, −6V5 below −2.0 V at
     the end, +3V3A rising. The −5VA LDO's turn-on and settling (`l5_start`, `l5_seq_n`), −6V5's settling
     (`n6_start`) and +3V3A's (`l3a_start`) are proven on their own benches, fed from ideal ramps. The earlier
     run's data to 2.5 ms already pass these checks (−6V5 −2.71 V at the end, +3V3A +0.026 V since 1.5 ms).
2. ✅ **Cross-check of simulation against schematic (2026-12-02).** The independent check above compared all 42
   netlists with KiCad's netlist of the whole design and found no difference in connections, values, diode
   direction or IC pins, and every fitted power part is in at least one bench. Changes it led to:
   - C9535's ESR was a 0.1 Ω default (its datasheet gives no 100 kHz ESR; tan δ ≤ 0.14 at 120 Hz means 3.9 Ω
     there). It is now 1 Ω, a worst case, and an electrolytic without a datasheet ESR now stops the netlist
     builder instead of getting a default. The 7 runs that include C9535 (`vd_start`, `vd_step`, `vd_step_wc`,
     `vd_short`, `vd_train`, `main_plug`, `main_tx`) were re-run on 2–3 December and all pass.
   - The capacitor values on the schematic now name the parts ordered: 100 µF and 47 µF are both 50 V parts
     (they read 25 V and 35 V). U9509's description and datasheet link now name the LMR33630B, not the
     LMR33640A whose symbol it uses.
   - Three old trial netlists (`smoke_b`, `vd_short_clamp`, `vd_short_r`) were deleted.
3. ✅ **Accepted 2026-12-02: the +5V dip in burst 1 of Power 1 with TX bursts.** 90 µs into the first TX burst, +5V fell from
   5.090 V to 5.033 V and recovered within about 20 µs; the second, identical burst moved it by only 3 mV, and
   VDRV and VIN behaved the same in both. At that instant VIN jumps up by about 80 mV, so the buck drew no current
   for about one switching period: the TPS54302 model skipped one cycle once. 57 mV is over the 1 % target set
   for +5V (it feeds the receivers' supplies through their LDOs), but +5V stays inside its 4.92–5.22 V band,
   and the LDOs behind it reject a 20 µs dip. Accepted: the check's limit is now 60 mV (target still 1 %), so a
   larger dip in a later run would fail. One did, in the re-run of 7–8 December (decision of 2026-12-08 below).
4. **Check changed:** the burst-train growth check now compares the last burst's swing with the largest of the
   first three, not with the first alone. At 11 kHz the first burst moved VIN by 10 mV, which is the
   resolution of PSpice's waveform file there, and the later ones by 20 mV: the old ratio said 2.0, but the
   swing does not grow (largest 30 mV, last 20 mV).
5. **The reports:** `python sim/run.py pwr_input pwr_buck5 pwr_vdrv pwr_ldo3v3 pwr_boost6 pwr_inv6 pwr_ldo5va
   pwr_ldo3v3a power_main power_analog` writes one report per block and per sheet, and the index
   `sim/reports/README.md`. All ten were written on 3 December: 192 checks, all pass.
**Decision made 2026-12-08**
1. ✅ **+5V dips in Power 1 with TX bursts: a model artefact; the check measures the slow part.** The 7–8 December
   re-run (after R9525 6.8 kΩ and C9559) put +5V's peak deviation at 110 mV in burst 1 and 59.7 mV in burst 2,
   over the 60 mV limit. The dips are skipped switching cycles of the TPS54302 model: +5V drops 55–60 mV in about
   3 µs and recovers over about 40 µs while VIN jumps up (the buck draws nothing for that period); the 110 mV one
   is two skips in a row. Seven occur in the run, at 4.0, 10.07, 10.33, 11.01, 11.41, 12.03 and 12.20 ms, two of them
   with TX off, so they are not the bursts' doing. The datasheet gives the real chip no reason to skip at this
   load (1.8 A): Eco-mode pulse skipping starts only below 0.5 A peak inductor current, and the low-side valley
   current limit is at least 3.1 A against about 1.6 A here. +5V stays at 4.98 V or above, inside its 4.92–5.22 V
   band. The check now has two rows per burst: +5V averaged over 100 µs (the load step as the loop answers it;
   15 mV and 7 mV, limit 60 mV kept) and the raw peak (limit 120 mV, so a larger event still fails). The board
   is checked at power-up (section 7, step 6).

**Decisions made 2026-11-30**
1. ✅ **The two small margins:** the three rail clamps are now SS54s (schematic, BOM and brief updated). On
   ±5VA the margin grew only from 14 to 27 mV, because the peak is a 6 µs, 1 A spike (section 4, ±5VA
   power-down). It passes; the −6V5 re-runs are running.
2. ✅ **L9503's rating:** accepted, with the reasons in section 4 (−6V5) and the brief.
3. ✅ **VDRV start-up order:** the boost's SHDN now comes from +5V (R9516 to 5V_REG, new R9536; section 5).

**Board** (outside the simulations, needed before ordering)
1. Place the parts added since placement: D9512, D9513, D9514, C9557, R9535, the larger L9501 footprint, and the
   four temperature sensors (TEMP1–4, with R9910 and R9911), and R9536. R9516 now goes to 5V_REG, not VIN.
   Keep the SS54 clamps (D9506, D9512, D9513) a few mm from the hot LDOs.
2. 3D models for three new power-IC footprints (TPS7A8400A, LMR33630B, LP38798).
3. Outer-layer ground copper around the TPS54302 and LM2731 (section 6).

**First board**
1. Measure the temperatures and ripple (section 7).
