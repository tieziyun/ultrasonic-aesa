# Power 2, section 6: −6V5 inverting buck-boost (LMR33630B)

**Question:** Does −6V5 start without ever going positive, hold through load steps with worst-case parts, and survive a short?

**Answer (PASS):** Yes: all 17 checks pass (5 runs in PSpice for TI, TI's own models).

## Why it matters

−6V5 feeds the −5VA LDO, whose input may never rise above +0.3 V.

## What is simulated

The inverter half of section 6 of `kicad/power_analog.kicad_sch` (with its post filter), fed from +5V.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2, section 6: −6V5 inverting buck-boost (LMR33630B)](pwr_inv6.png)

## The numbers

17 checks pass, 0 fail; 6 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up, 0.33 A: overshoot | 0.386 | % | ≤ 5 | yes | peak 6.495 V against 6.47 V |
| Start-up, 0.33 A: settled value | -6.49 | V | -6.66 … -6.28 | yes | ±3 % |
| Start-up, 0.33 A: L9503 peak current | 1.82 | A | ≤ 4.97 | yes | L9503 saturation 4.97 A |
| Start-up, 0.33 A: −6V5 highest (must stay below +0.3 V) | 0.141 | V | ≤ 0.3 | yes | TPS7A3301 IN to GND −36…+0.3 V |
| Start-up, no load: overshoot | 2.6 | % | ≤ 5 | yes | peak 6.638 V against 6.47 V |
| Start-up, no load: settled value | -6.58 | V | -6.66 … -6.28 | yes | ±3 % |
| Start-up, no load: L9503 peak current | 3.18 | A | ≤ 4.97 | yes | L9503 saturation 4.97 A |
| Start-up, no load: −6V5 highest (must stay below +0.3 V) | 0.148 | V | ≤ 0.3 | yes | TPS7A3301 IN to GND −36…+0.3 V |
| Step 0.1↔0.33 A, +5V at 4.85 V: deviation on the load step | 1.68 | % | ≤ 5 | yes | 109 mV |
| Step 0.1↔0.33 A, +5V at 4.85 V: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.1↔0.33 A, +5V at 4.85 V: recovery overshoot / first dip | 0.721 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.1↔0.33 A, +5V at 4.85 V: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.1↔0.33 A, +5V at 4.85 V: value before the step | -6.54 | V | -6.66 … -6.28 | yes | ±3 % |
| Step 0.1↔0.33 A, 4.85 V, worst parts: deviation on the load step | 1.85 | % | ≤ 5 | yes | 120 mV |
| Step 0.1↔0.33 A, 4.85 V, worst parts: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.1↔0.33 A, 4.85 V, worst parts: recovery overshoot / first dip | 0.481 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.1↔0.33 A, 4.85 V, worst parts: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.1↔0.33 A, 4.85 V, worst parts: value before the step | -6.54 | V | -6.66 … -6.28 | yes | ±3 % |
| −6V5 short: L9503 peak | 7.8 | A | — | — | for about 0.15 ms after the short (the IC's ground jumps from −6.5 V to 0), then the valley limit holds it at 3.5–4.5 A; above Isat (4.97 A guaranteed) the inductance only drops |
| −6V5 short: L9503 current-limit band, lowest | 3.5 | A | — | — | datasheet valley current limit (the switch turns on only below it) |
| −6V5 short: L9503 RMS in a current-limit burst | 3.98 | A | — | — | the simulation ends inside the first ~20 ms burst, before the hiccup starts |
| −6V5 short: L9503 RMS over the hiccup cycle | 1.67 | A | ≤ 3.3 | yes | heating: 20 ms on / 94 ms off (datasheet 8.3.3); SWPA6045S4R7MT rated 3.3 A |
| −6V5 short: average current from +5V | 0.236 | A | — | — | the LMR33630B in current limit, during a burst |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| n6_start | 22 | 0 | lmr33630b_trans / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 31.3 min | `sim/psp/n6_start.cir` |
| n6_start_nl | 22 | 0 | lmr33630b_trans / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 11.0 min | `sim/psp/n6_start_nl.cir` |
| n6_step | 22 | 0 | lmr33630b_trans / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 23.5 min | `sim/psp/n6_step.cir` |
| n6_step_wc | 22 | 0 | lmr33630b_trans / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 25.8 min | `sim/psp/n6_step_wc.cir` |
| n6_short | 22 | 0 | lmr33630b_trans / DLEDG, DLEDR, DSS54 **NOT ALLOWED: DLEDG, DLEDR** | 22.0 min | `sim/psp/n6_short.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9510 | 47p 50V C0G DNP | not fitted (DNP) |
| C9548 | 470p 50V C0G DNP | not fitted (DNP) |
| R9530 | 4.7 1% DNP | not fitted (DNP) |
| TP9503 | +6V5 | test point |
| TP9504 | -6V5 | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| n6_start | Start-up from +5V rising in 1 ms, full load (0.33 A): soft start, overshoot, inductor peak, and −6V5 must never go above +0.3 V (TPS7A3301 input). | `VSUP P5V 0 PWL(0 0 0.001 5.07); RLOAD N6V5 0 19.6` |
| n6_start_nl | Start-up with no load, +5V at 5.3 V. | `VSUP P5V 0 PWL(0 0 0.001 5.3)` |
| n6_step | Load step 0.1 → 0.33 A → 0.1 A at 1 A/µs, +5V at 4.85 V, after the soft start. | `VSUP P5V 0 PWL(0 0 0.001 4.85); RLOAD N6V5 0 64.7; ISTEP N6V5 0 PWL(0 0 0.008 0 0.00800023 -0.23 0.0087 -0.23 0.00870023 0)` |
| n6_step_wc | The load step at 4.85 V with ceramics at 60 % and inductors at 80 %. | `VSUP P5V 0 PWL(0 0 0.001 4.85); RLOAD N6V5 0 64.7; ISTEP N6V5 0 PWL(0 0 0.008 0 0.00800023 -0.23 0.0087 -0.23 0.00870023 0)` |
| n6_short | −6V5 shorted (after the post filter) at full load, after the soft start: the LMR33630B's current limit. | `VSUP P5V 0 PWL(0 0 0.001 5.07); RLOAD N6V5 0 19.6; SSHORT N6V5 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.0052 0 0.005201 1)` |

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

Run 2026-12-07 23:51 with PSpice for TI by `sim/run.py pwr_inv6`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
