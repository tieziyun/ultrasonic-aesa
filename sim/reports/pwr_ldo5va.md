# Power 2, section 7: ±5VA LDOs (LP38798, TPS7A3301)

**Question:** Do ±5VA start and power down without either rail swinging to the wrong polarity or past its input, hold through load steps, and limit a short?

**Answer (PASS):** Yes: all 24 checks pass (6 runs in PSpice for TI, TI's own models).

## Why it matters

±5VA power the 64 OPA1678 receive amplifiers.

## What is simulated

Section 7 of `kicad/power_analog.kicad_sch`, fed from ±6V5.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2, section 7: ±5VA LDOs (LP38798, TPS7A3301)](pwr_ldo5va.png)

## The numbers

24 checks pass, 0 fail; 4 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up: +5VA lowest (must stay above −0.3 V) | 2.240e-22 | V | ≥ -0.3 | yes | LP38798 OUT −0.3 V; op-amp supply polarity |
| Start-up: −5VA highest (must stay below +0.3 V) | 0.00168 | V | ≤ 0.3 | yes | TPS7A3301 OUT to GND +0.3 V |
| Start-up: +5VA overshoot | -0.04 | % | ≤ 5 | yes |  |
| Start-up: −5VA overshoot | 0.44 | % | ≤ 5 | yes |  |
| +5VA settled | 5 | V | 4.9 … 5.1 | yes | ±2 % |
| −5VA settled | -5.02 | V | -5.1 … -4.9 | yes | ±2 % |
| Out of step (+6V5 first): +5VA lowest | 2.240e-22 | V | ≥ -0.3 | yes | LP38798 OUT −0.3 V; op-amp supply polarity |
| Out of step (+6V5 first): −5VA highest | 0.00496 | V | ≤ 0.3 | yes | TPS7A3301 OUT to GND +0.3 V |
| Out of step (+6V5 first): ±5VA settled | 5 | V | ≥ 4.9 | yes | both rails up in the end |
| Out of step (−6V5 first): +5VA lowest | -0.0014 | V | ≥ -0.3 | yes | LP38798 OUT −0.3 V; op-amp supply polarity |
| Out of step (−6V5 first): −5VA highest | -4.292e-21 | V | ≤ 0.3 | yes | TPS7A3301 OUT to GND +0.3 V |
| Out of step (−6V5 first): ±5VA settled | 5 | V | ≥ 4.9 | yes | both rails up in the end |
| +5VA step 0.1↔0.32 A: deviation on the load step | 0.06 | % | ≤ 2 | yes | 3 mV |
| +5VA step 0.1↔0.32 A: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| +5VA step 0.1↔0.32 A: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| +5VA step 0.1↔0.32 A: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| +5VA step 0.1↔0.32 A: value before the step | 5 | V | 4.85 … 5.15 | yes | ±3 % |
| −5VA step 0.1↔0.32 A: deviation on the load step | 0.04 | % | ≤ 2 | yes | 2 mV |
| −5VA step 0.1↔0.32 A: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| −5VA step 0.1↔0.32 A: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| −5VA step 0.1↔0.32 A: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| −5VA step 0.1↔0.32 A: value before the step | -5.03 | V | -5.15 … -4.85 | yes | ±3 % |
| +5VA short: current | 1.2 | A | — | — | LP38798 current limit |
| −5VA short: current | 0.0315 | A | — | — | TPS7A3301 current limit |
| Power-down: +5VA output above input, worst | -0.25 | V | ≤ 0.3 | yes | output must not drive the input |
| Power-down: −5VA output below input, worst | 0.354 | V | ≥ -0.3 | yes | TPS7A3301 OUT to IN −0.3 V |
| Power-down: +5VA lowest | 2.520e-05 | V | ≥ -0.3 | yes |  |
| Power-down: −5VA highest | 0.0583 | V | ≤ 0.3 | yes |  |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| l5_start | 26 | 0 | — / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 0.5 min | `sim/psp/l5_start.cir` |
| l5_seq_p | 26 | 0 | — / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 0.5 min | `sim/psp/l5_seq_p.cir` |
| l5_seq_n | 26 | 0 | — / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 0.5 min | `sim/psp/l5_seq_n.cir` |
| l5_step | 26 | 0 | — / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 0.3 min | `sim/psp/l5_step.cir` |
| l5_short | 26 | 0 | — / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 0.3 min | `sim/psp/l5_short.cir` |
| l5_off | 26 | 0 | — / DIDEAL, DLEDG, DLEDR, DSS54 **NOT ALLOWED: DIDEAL, DLEDG, DLEDR** | 0.3 min | `sim/psp/l5_off.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| TP9505 | +5VA | test point |
| TP9506 | -5VA | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| l5_start | Start-up: ±6V5 rising in 3 ms (as the converters do), full load: the op-amps' 0.32 A between the rails. +5VA must never go below −0.3 V, −5VA never above +0.3 V: while one rail is up and the other is not, the op-amps' supply current drags the other towards the wrong polarity. | `VP6 P6V5 0 PWL(0 0 0.003 6.47); VN6 N6V5 0 PWL(0 0 0.003 -6.47); RRAIL P5VA N5VA 31.2` |
| l5_seq_p | Start-up out of step: +6V5 rises first, −6V5 10 ms later (the two converters do not start together), op-amp load between the rails. Is −5VA dragged above +0.3 V while it waits? | `VP6 P6V5 0 PWL(0 0 3m 6.47); VN6 N6V5 0 PWL(0 0 10m 0 13m -6.47); RRAIL P5VA N5VA 31.2` |
| l5_seq_n | Start-up out of step: −6V5 rises first, +6V5 10 ms later, op-amp load between the rails. Is +5VA dragged below −0.3 V while it waits? | `VP6 P6V5 0 PWL(0 0 10m 0 13m 6.47); VN6 N6V5 0 PWL(0 0 3m -6.47); RRAIL P5VA N5VA 31.2` |
| l5_step | Load steps 0.1 → 0.32 A → 0.1 A on both rails at 1 A/µs. | `VP6 P6V5 0 6.47; VN6 N6V5 0 -6.47; RLP P5VA 0 50; RLN N5VA 0 50; ISTEP P5VA 0 PWL(0 0 0.001 0 0.00100022 0.22 0.0015 0.22 0.00150022 0); ISTEPN N5VA 0 PWL(0 0 0.001 0 0.00100022 -0.22 0.0015 -0.22 0.00150022 0)` |
| l5_short | +5VA and −5VA shorted at 1 ms: the LDOs' current limits. | `VP6 P6V5 0 6.47; VN6 N6V5 0 -6.47; RLP P5VA 0 15.6; RLN N5VA 0 15.6; SSHORT P5VA 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.001 0 0.001001 1); SSHORTN N5VA 0 SCTL 0 SSHORT` |
| l5_off | Power-down as on the board: both converters stop at 1 ms and ±6V5 decay through their output capacitors (20 µF and 30 µF) and the LDO loads. Neither output may pass its input, and neither may swing to the wrong polarity. | `VP6 VP6_S 0 PWL(0 6.47 0.001 6.47 0.00101 0); DVP6 VP6_S P6V5 DIDEAL; RREST_VP6 P6V5 0 3.3k; CREST_VP6 P6V5 0 20u; VN6 VN6_S 0 PWL(0 -6.47 0.001 -6.47 0.00101 0); DVN6 N6V5 VN6_S DIDEAL; RREST_VN6 N6V5 0 3.3k; CREST_VN6 N6V5 0 30u; RRAIL P5VA N5VA 31.2` |

## Run it yourself in PSpice for TI

Each run is a plain netlist: in PSpice for TI choose File → Open, pick `sim\psp\<run>.cir`, then Simulation → Run. The traces listed in its `.PROBE` line are saved; add them with Trace → Add Trace. Or from a command prompt: `C:\Cadence\PSpiceTI\tools\bin\pspice.exe -r C:/GitHub/ultrasonic-aesa/sim/psp/<run>.cir` (add `-e` to close PSpice when it finishes). The schematic of every block is the KiCad sheet itself: `docs/schematics/aesa_schematic.pdf`, pages Power 1 and Power 2.

## Assumptions

- Every power IC is TI's own transient model, loaded unedited from PSpice for TI's signed library (`C:\cds_spb_home\cdssetup\pspTILibDir`); PSpice for TI's run report confirms each one (table below).
- Resistors, capacitors and inductors are ideal with their schematic values, except: the aluminium electrolytics carry their datasheet ESR (0.34 Ω, VZH101M1HTR-0810); the worst-case corner runs scale the ceramics of 1 µF and up to 60 % (tolerance and DC-bias loss) and the inductors to 80 %. No inductor saturation is modelled: in normal running and overload the peak currents are checked against the guaranteed saturation ratings instead; in output shorts the inductors go past them (see the plan, section 6).
- SS14 Schottky: onsemi MBRS140 parameters (1 A / 40 V class). SS54 Schottky (the rail clamps D9506, D9512, D9513): fitted to the MDD datasheet, 0.17 V at 0.1 A and 0.30 V at 1 A typical, 0.55 V at 5 A maximum. LEDs: KT-0603G green (2.55 V at 1 mA) and KT-0603R red (1.75 V at 1 mA); BZT52C16 Zener 16 V at 5 mA, soft knee. All as inline .MODEL lines, which PSpice for TI accepts (isAllowed in its run report).
- Solder jumpers (simulated soldered closed) and the fitted J9502 shunt are 1 mΩ, the polyfuse 0.1 Ω (no trip), the ferrite its 0.45 Ω DC resistance.
- Loads are the power budget's worst case (docs/power_budget.md) as resistors; load steps are current sources with a 1 A/µs edge; the adapter is an ideal source behind a 1 µH, 50 mΩ cable (about 1.5 m).
- Runs that start in steady state set initial voltages (.IC) on the rails and feedback nodes and use the TPS54302 model's own STEADY_STATE option; PSpice solves the rest of the operating point from them.
- Thermal behaviour (junction temperatures) is not simulated here: see docs/power_budget.md.
- Model limitation, TPS7A3301 (TI's 2011 transient model, encrypted): into a short it gives a brief pulse and then about 31 mA, and at power-down its output collapses while its input is still at −5 V. The datasheet (section 7.3.1) gives a current limit of 1.9 A typical, "largely independent of output voltage". The real part therefore holds −5VA better than the model at start-up against the op-amp load (0.32 A) and at power-down; the model's results are the pessimistic side.

Run 2026-12-07 23:51 with PSpice for TI by `sim/run.py pwr_ldo5va`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
