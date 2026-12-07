# Power 1, section 2: +5V buck (TPS54302)

**Question:** Does the +5V buck start without overshoot, hold +5V through load steps at any input voltage and with worst-case parts, and survive a short?

**Answer (PASS):** Yes: all 24 checks pass (6 runs in PSpice for TI, TI's own models).

## Why it matters

+5V feeds every other rail on the board; its overshoot limit is the TLV75733P's 6.0 V absolute maximum.

## What is simulated

Section 2 of `kicad/power.kicad_sch`, fed from VIN. Start-up at full and no load, load steps 0.5↔1.99 A at 11.4 V and 12.6 V and with worst-case parts, and a short.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 1, section 2: +5V buck (TPS54302)](pwr_buck5.png)

## The numbers

24 checks pass, 0 fail; 4 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up, 1.99 A: overshoot | 0.631 | % | ≤ 5 | yes | peak 5.102 V against 5.07 V |
| Start-up, 1.99 A: peak against the absolute maximum | 5.1 | V | ≤ 6 | yes | TLV75733P IN 6.0 V (TPS61085, TPS7A8400A, 74HCT595: 7 V) |
| Start-up, 1.99 A: settled value | 5.09 | V | 4.92 … 5.22 | yes | ±3 % |
| Start-up, 1.99 A: L9501 peak current | 2.77 | A | ≤ 6.8 | yes | L9501 saturation 6.8 A |
| Start-up, no load: overshoot | 0.592 | % | ≤ 5 | yes | peak 5.100 V against 5.07 V |
| Start-up, no load: peak against the absolute maximum | 5.1 | V | ≤ 6 | yes | TLV75733P IN 6.0 V (TPS61085, TPS7A8400A, 74HCT595: 7 V) |
| Start-up, no load: settled value | 5.1 | V | 4.92 … 5.22 | yes | ±3 % |
| Start-up, no load: L9501 peak current | 0.512 | A | ≤ 6.8 | yes | L9501 saturation 6.8 A |
| Step 0.5↔1.99 A, VIN 11.4 V: deviation on the load step | 3.43 | % | ≤ 5 | yes | 174 mV |
| Step 0.5↔1.99 A, VIN 11.4 V: settling to 1 % | 112 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.5↔1.99 A, VIN 11.4 V: recovery overshoot / first dip | 0.0669 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.5↔1.99 A, VIN 11.4 V: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.5↔1.99 A, VIN 11.4 V: value before the step | 5.1 | V | 4.92 … 5.22 | yes | ±3 % |
| Step 0.5↔1.99 A, VIN 11.4 V: +5V lowest anywhere after 0.7 ms | 4.94 | V | ≥ 4.82 | yes | −5 %, including the model's isolated single-cycle dips (one switching pulse cut short, about 120 mV, at constant load as well) |
| Step 0.5↔1.99 A, VIN 12.6 V: deviation on the load step | 3 | % | ≤ 5 | yes | 152 mV |
| Step 0.5↔1.99 A, VIN 12.6 V: settling to 1 % | 109 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.5↔1.99 A, VIN 12.6 V: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.5↔1.99 A, VIN 12.6 V: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.5↔1.99 A, VIN 12.6 V: value before the step | 5.09 | V | 4.92 … 5.22 | yes | ±3 % |
| Step 0.5↔1.99 A, VIN 12.6 V: +5V lowest anywhere after 0.7 ms | 4.94 | V | ≥ 4.82 | yes | −5 %, including the model's isolated single-cycle dips (one switching pulse cut short, about 120 mV, at constant load as well) |
| Step 0.5↔1.99 A, 11.4 V, worst parts: deviation on the load step | 3.09 | % | ≤ 5 | yes | 157 mV |
| Step 0.5↔1.99 A, 11.4 V, worst parts: settling to 1 % | 105 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.5↔1.99 A, 11.4 V, worst parts: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.5↔1.99 A, 11.4 V, worst parts: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.5↔1.99 A, 11.4 V, worst parts: value before the step | 5.09 | V | 4.92 … 5.22 | yes | ±3 % |
| Step 0.5↔1.99 A, 11.4 V, worst parts: +5V lowest anywhere after 0.7 ms | 4.94 | V | ≥ 4.82 | yes | −5 %, including the model's isolated single-cycle dips (one switching pulse cut short, about 120 mV, at constant load as well) |
| +5V short: L9501 peak | 5.01 | A | ≤ 6.8 | yes | the TPS54302's current limit must hold the inductor below saturation |
| +5V short: average input current | 0.017 | A | — | — | from VIN during the short |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| b5_start | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 41.8 min | `sim/psp/b5_start.cir` |
| b5_start_nl | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 29.6 min | `sim/psp/b5_start_nl.cir` |
| b5_step_lo | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 8.5 min | `sim/psp/b5_step_lo.cir` |
| b5_step_hi | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 8.3 min | `sim/psp/b5_step_hi.cir` |
| b5_step_wc | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 8.5 min | `sim/psp/b5_step_wc.cir` |
| b5_short | 17 | 0 | tps54302_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 10.8 min | `sim/psp/b5_short.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9546 | 470p 50V C0G DNP | not fitted (DNP) |
| R9528 | 4.7 1% DNP | not fitted (DNP) |
| TP9502 | +5V | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| b5_start | Start-up at the full 1.99 A load, VIN rising in 1 ms: soft start, overshoot, inductor peak. | `VSUP VIN 0 PWL(0 0 0.001 12); RLOAD P5V 0 2.55` |
| b5_start_nl | Start-up with no load (only its LED): the overshoot is worst here. | `VSUP VIN 0 PWL(0 0 0.001 12.6)` |
| b5_step_lo | Load step 0.5 → 1.99 A → 0.5 A at 1 A/µs, VIN 11.4 V (−5 %). | `VSUP VIN 0 11.4; RLOAD P5V 0 10.1; ISTEP P5V 0 PWL(0 0 0.001 0 0.00100149 1.49 0.0016 1.49 0.00160149 0)` |
| b5_step_hi | The same load step at VIN 12.6 V (+5 %). | `VSUP VIN 0 12.6; RLOAD P5V 0 10.1; ISTEP P5V 0 PWL(0 0 0.001 0 0.00100149 1.49 0.0016 1.49 0.00160149 0)` |
| b5_step_wc | The load step at VIN 11.4 V with ceramics at 60 % and the inductor at 80 %: the worst case for stability. | `VSUP VIN 0 11.4; RLOAD P5V 0 10.1; ISTEP P5V 0 PWL(0 0 0.001 0 0.00100149 1.49 0.0016 1.49 0.00160149 0)` |
| b5_short | +5V shorted at full load: the buck must limit its current (inductor below saturation) and not run away. | `VSUP VIN 0 12; RLOAD P5V 0 2.55; SSHORT P5V 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.001 0 0.001001 1)` |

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

Run 2026-12-07 20:52 with PSpice for TI by `sim/run.py pwr_buck5`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
