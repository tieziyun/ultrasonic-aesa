# Power 2, section 8: +3V3A LDO (TPS7A8400A)

**Question:** Does +3V3A start within the ADCs' rating, hold through load steps, limit a short and power down cleanly?

**Answer (PASS):** Yes: all 8 checks pass (4 runs in PSpice for TI, TI's own models).

## Why it matters

+3V3A is the analog supply (AVDD) of the 16 ADCs: absolute maximum 3.9 V.

## What is simulated

Section 8 of `kicad/power_analog.kicad_sch`, fed from +5V.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2, section 8: +3V3A LDO (TPS7A8400A)](pwr_ldo3v3a.png)

## The numbers

8 checks pass, 0 fail; 2 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up: overshoot | -0.0303 | % | ≤ 5 | yes |  |
| Start-up: peak against the absolute maximum | 3.3 | V | ≤ 3.9 | yes | TLV320ADC5140 AVDD 3.9 V |
| +3V3A settled | 3.3 | V | 3.23 … 3.37 | yes | ±2 % |
| Step 0.45↔0.8 A: deviation on the load step | 0.0606 | % | ≤ 2 | yes | 2 mV |
| Step 0.45↔0.8 A: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| Step 0.45↔0.8 A: recovery overshoot / first dip | 0 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| Step 0.45↔0.8 A: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| Step 0.45↔0.8 A: value before the step | 3.3 | V | 3.2 … 3.4 | yes | ±3 % |
| +3V3A short: current | 1 | A | — | — | datasheet: short-circuit current 1.0 A typical under foldback (ILIM 3.7–4.7 A at 0.9 × VOUT) |
| Power-down: output above input, worst | -0.003 | V | ≤ 0.3 | yes | output must not drive the input |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| l3a_start | 11 | 0 | tps7a84_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 0.5 min | `sim/psp/l3a_start.cir` |
| l3a_step | 11 | 0 | tps7a84_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 0.5 min | `sim/psp/l3a_step.cir` |
| l3a_short | 11 | 0 | tps7a84_trans / DLEDG, DLEDR **NOT ALLOWED: DLEDR** | 0.5 min | `sim/psp/l3a_short.cir` |
| l3a_off | 11 | 0 | tps7a84_trans / DIDEAL, DLEDG, DLEDR **NOT ALLOWED: DIDEAL, DLEDR** | 0.5 min | `sim/psp/l3a_off.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| TP9512 | +3V3A | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| l3a_start | Start-up from +5V rising in 1 ms, full load (0.8 A). | `VSUP P5V 0 PWL(0 0 0.001 5.07); RLOAD P3V3A 0 4.125` |
| l3a_step | Load step 0.45 → 0.8 A → 0.45 A at 1 A/µs, after the soft start. | `VSUP P5V 0 5.07; RLOAD P3V3A 0 7.33; ISTEP P3V3A 0 PWL(0 0 0.15 0 0.15000035 0.35 0.1505 0.35 0.15050035 0)` |
| l3a_short | +3V3A shorted at full load, after the soft start: the LDO's current limit. | `VSUP P5V 0 5.07; RLOAD P3V3A 0 4.125; SSHORT P3V3A 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.15 0 0.150001 1)` |
| l3a_off | Power-down as on the board: after the soft start, the buck stops at 150 ms and +5V decays through the rest of its load (1.2 A) and capacitance (the buck's 44 µF and the 100 µF C9551). | `VSUP VSUP_S 0 PWL(0 5.07 0.15 5.07 0.15001 0); DVSUP VSUP_S P5V DIDEAL; RREST_VSUP P5V 0 4.2; CREST_VSUP P5V 0 144u; RLOAD P3V3A 0 4.125` |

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
- The +3V3A runs start from zero and act after the soft start (+3V3A reaches 99 % at 127 ms): initial conditions on the pins do not set the TPS7A84 model's internal soft-start state.

Run 2026-12-07 23:51 with PSpice for TI by `sim/run.py pwr_ldo3v3a`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
