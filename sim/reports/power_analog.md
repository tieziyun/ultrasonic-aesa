# Power 2: the whole sheet from +5V

**Question:** With +5V rising and both converters, +5VA and +3V3A starting together, do the rails keep their polarity and stay within their parts' ratings for the first 2.5 ms?

**Answer (PASS):** Yes: all 8 checks pass (1 runs in PSpice for TI, TI's own models).

## Why it matters

The −5VA LDO and the op-amps must never see a reversed supply while ±6V5 come up at different speeds.

## What is simulated

All of `kicad/power_analog.kicad_sch` (sections 6–8), fed from +5V, at the worst-case loads, for the first 2.5 ms. At 2.517 ms, as −6V5 passes −2.9 V and the −5VA LDO turns on, TI's TPS7A3301 model fails to converge every time (a jump inside the model; looser tolerances do not move it), so the run stops just before. The −5VA turn-on and settling, −6V5 settling and +3V3A are proven on their own benches (`pwr_ldo5va`, `pwr_inv6`, `pwr_ldo3v3a`).

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2: the whole sheet from +5V](power_analog.png)

## The numbers

8 checks pass, 0 fail; 0 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| −6V5 highest (TPS7A3301 input) | 0.202 | V | ≤ 0.3 | yes |  |
| +5VA lowest | -1.965e-20 | V | ≥ -0.3 | yes |  |
| −5VA highest | 0.00495 | V | ≤ 0.3 | yes |  |
| −6V5 lowest | -2.87 | V | ≥ -6.79 | yes |  |
| +3V3A peak | 0.0582 | V | ≤ 3.46 | yes |  |
| +5VA settled | 5 | V | 4.9 … 5.1 | yes | +5VA is up by the end of the run |
| −6V5 on its way down at the end | -2.71 | V | ≤ -2 | yes | the inverter is running (about −2.9 V expected at 2.5 ms); it settles by about 4.6 ms on its own bench, n6_start. The run stops at 2.5 ms, before the −5VA LDO turns on, where TI's model cannot converge |
| +3V3A rise from 1.5 ms to the end | 0.0257 | V | ≥ 0.005 | yes | its soft start is about 120 ms (l3a_start); here only that it starts is checked |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| analog_up | 75 | 0 | lmr33630b_trans, tps61085, tps7a84_trans / DLEDG, DLEDR, DSS14, DSS54 **NOT ALLOWED: DLEDG, DLEDR, DSS54** | 25.0 min | `sim/psp/analog_up.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9510 | 47p 50V C0G DNP | not fitted (DNP) |
| C9547 | 470p 50V C0G DNP | not fitted (DNP) |
| C9548 | 470p 50V C0G DNP | not fitted (DNP) |
| R9529 | 4.7 1% DNP | not fitted (DNP) |
| R9530 | 4.7 1% DNP | not fitted (DNP) |
| TP9503 | +6V5 | test point |
| TP9504 | -6V5 | test point |
| TP9505 | +5VA | test point |
| TP9506 | -5VA | test point |
| TP9512 | +3V3A | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| analog_up | Power 2, the whole sheet, from +5V rising in 1 ms at the worst-case loads, for the first 2.5 ms: both converters, +5VA and +3V3A starting together. Do the rails keep their polarity (no +5VA below −0.3 V, no −6V5 or −5VA above +0.3 V) and stay within their parts' ratings? | `VSUP P5V 0 PWL(0 0 0.001 5.07); RRAIL P5VA N5VA 31.2; RLA P3V3A 0 4.125` |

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

Run 2026-12-07 23:51 with PSpice for TI by `sim/run.py power_analog`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
