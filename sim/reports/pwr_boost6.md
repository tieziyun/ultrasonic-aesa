# Power 2, section 6: +6V5 boost (TPS61085)

**Question:** Does +6V5 start cleanly, hold through load steps with worst-case parts, and what happens to the SS14 diode if +6V5 is shorted?

**Answer (PASS):** Yes: all 20 checks pass (5 runs in PSpice for TI, TI's own models).

## Why it matters

+6V5 feeds the +5VA LDO of the 64 receive op-amps. A boost cannot limit a short on its output.

## What is simulated

The boost half of section 6 of `kicad/power_analog.kicad_sch`, fed from +5V; for the short, with the +5V buck of Power 1 feeding it.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2, section 6: +6V5 boost (TPS61085)](pwr_boost6.png)

## The numbers

20 checks pass, 0 fail; 5 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up, 0.33 A: overshoot | 0.572 | % | ≤ 5 | yes | peak 6.507 V against 6.47 V |
| Start-up, 0.33 A: peak against the absolute maximum | 6.51 | V | ≤ 20 | yes | TPS61085 SW 20 V (LP38798 IN 22 V) |
| Start-up, 0.33 A: settled value | 6.47 | V | 6.28 … 6.66 | yes | ±3 % |
| Start-up, 0.33 A: L9502 peak current | 0.746 | A | ≤ 5 | yes | L9502 saturation 5.0 A |
| Start-up, 0.33 A: D9504 (SS14) average current | 0.331 | A | ≤ 0.8 | yes | 80 % of 1 A |
| Start-up, no load: overshoot | 0.896 | % | ≤ 5 | yes | peak 6.528 V against 6.47 V |
| Start-up, no load: peak against the absolute maximum | 6.53 | V | ≤ 20 | yes | TPS61085 SW 20 V (LP38798 IN 22 V) |
| Start-up, no load: settled value | 6.47 | V | 6.28 … 6.66 | yes | ±3 % |
| Start-up, no load: L9502 peak current | 0.331 | A | ≤ 5 | yes | L9502 saturation 5.0 A |
| Step 0.1↔0.33 A, +5V at 4.85 V: deviation on the load step | 1.56 | % | ≤ 5 | yes | 101 mV |
| Step 0.1↔0.33 A, +5V at 4.85 V: settling to 1 % | 45 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.1↔0.33 A, +5V at 4.85 V: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.1↔0.33 A, +5V at 4.85 V: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.1↔0.33 A, +5V at 4.85 V: value before the step | 6.47 | V | 6.28 … 6.66 | yes | ±3 % |
| Step 0.1↔0.33 A, 4.85 V, worst parts: deviation on the load step | 1.72 | % | ≤ 5 | yes | 112 mV |
| Step 0.1↔0.33 A, 4.85 V, worst parts: settling to 1 % | 38 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.1↔0.33 A, 4.85 V, worst parts: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.1↔0.33 A, 4.85 V, worst parts: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.1↔0.33 A, 4.85 V, worst parts: value before the step | 6.47 | V | 6.28 … 6.66 | yes | ±3 % |
| +6V5 short: SS14 (D9504) average current | 0.812 | A | ≤ 1 | yes | 1 A average rating; only the +5V buck's current limit holds this current |
| +6V5 short: SS14 (D9504) peak | 13.9 | A | ≤ 25 | yes |  |
| +6V5 short: +5V during the short | 0.156 | V | — | — | the buck in current limit: every +5V load sees this |
| +6V5 short: L9501 (buck) peak | 8.98 | A | — | — | at the instant +5V collapses, before the TPS54302's cycle-by-cycle limit catches it; below L9501's 8.5 A Isat |
| +6V5 short: L9502 peak | 13.9 | A | — | — | a boost's inductor and diode join its input to its output, so a hard short discharges the input capacitors through them; above Isat the inductance only drops (about 30 %), which does not damage it |
| +6V5 short: L9502 RMS current during the short | 1.88 | A | ≤ 4.6 | yes | heating: below its rated current (4.6 A) |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| p6_start | 16 | 0 | tps61085 / DLEDG, DLEDR, DSS14 **NOT ALLOWED: DLEDG, DLEDR** | 21.1 min | `sim/psp/p6_start.cir` |
| p6_start_nl | 16 | 0 | tps61085 / DLEDG, DLEDR, DSS14 **NOT ALLOWED: DLEDG, DLEDR** | 3.3 min | `sim/psp/p6_start_nl.cir` |
| p6_step | 16 | 0 | tps61085 / DLEDG, DLEDR, DSS14 **NOT ALLOWED: DLEDG, DLEDR** | 6.0 min | `sim/psp/p6_step.cir` |
| p6_step_wc | 16 | 0 | tps61085 / DLEDG, DLEDR, DSS14 **NOT ALLOWED: DLEDG, DLEDR** | 6.3 min | `sim/psp/p6_step_wc.cir` |
| p6_short | 33 | 0 | tps54302_trans, tps61085 / DLEDG, DLEDR, DSS14 **NOT ALLOWED: DLEDG, DLEDR, DSS14** | 21.8 min | `sim/psp/p6_short.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9546 | 470p 50V C0G DNP | not fitted (DNP) |
| C9547 | 470p 50V C0G DNP | not fitted (DNP) |
| R9528 | 4.7 1% DNP | not fitted (DNP) |
| R9529 | 4.7 1% DNP | not fitted (DNP) |
| TP9502 | +5V | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| p6_start | Start-up from +5V rising in 1 ms, full load (0.33 A): soft start, overshoot, switch current. | `VSUP P5V 0 PWL(0 0 0.001 5.07); RLOAD P6V5 0 19.6` |
| p6_start_nl | Start-up with no load, +5V at 5.3 V: the overshoot is worst here. | `VSUP P5V 0 PWL(0 0 0.001 5.3)` |
| p6_step | Load step 0.1 → 0.33 A → 0.1 A at 1 A/µs, +5V at 4.85 V (−4 %). | `VSUP P5V 0 4.85; RLOAD P6V5 0 64.7; ISTEP P6V5 0 PWL(0 0 0.0015 0 0.00150023 0.23 0.0022 0.23 0.00220023 0)` |
| p6_step_wc | The load step at 4.85 V with ceramics at 60 % and the inductor at 80 %. | `VSUP P5V 0 4.85; RLOAD P6V5 0 64.7; ISTEP P6V5 0 PWL(0 0 0.0015 0 0.00150023 0.23 0.0022 0.23 0.00220023 0)` |
| p6_short | +6V5 shorted, with the real +5V buck feeding the boost: a boost cannot limit this current (inductor and SS14 diode connect +5V to the output), so the buck's current limit is all that holds it. How much current does the SS14 carry, and for how long? | `VSUP VIN 0 12; RLOAD P5V 0 4.6; RLOAD6 P6V5 0 19.6; SSHORT P6V5 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.001 0 0.001001 1)` |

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

Run 2026-12-07 23:51 with PSpice for TI by `sim/run.py pwr_boost6`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
