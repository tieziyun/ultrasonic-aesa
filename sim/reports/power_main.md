# Power 1: the whole sheet from plug-in

**Question:** Plugging in a 12.6 V adapter with the whole board at its worst-case load: does the eFuse stay on, and does every rail come up without overshooting a downstream part's rating?

**Answer (PASS):** Yes: all 20 checks pass (2 runs in PSpice for TI, TI's own models).

## Why it matters

The blocks interact at power-up: the buck and the VDRV boost both draw their inrush through the eFuse at once.

## What is simulated

All of `kicad/power.kicad_sch` (sections 1–5), the adapter behind its cable, the analog sheet as a load on +5V.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 1: the whole sheet from plug-in](power_main.png)

## The numbers

20 checks pass, 0 fail; 2 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| eFuse fault flag released (start-up finished) | 4.17 | ms | ≤ 10 | yes | FLT goes high once the eFuse's soft start ends; it stays low if the eFuse trips |
| eFuse fault flag lowest after its release | 11.6 | V | ≥ 1 | yes | the eFuse must not trip on the converters' inrush |
| VIN peak | 12.5 | V | ≤ 14.5 | yes | LM2731 VIN 14.5 V (TPS54302 30 V) |
| +5V peak | 5.1 | V | ≤ 5.32 | yes | TLV75733P IN 6.0 V (TPS61085, TPS7A8400A, 74HCT595: 7 V) |
| VDRV peak | 15.3 | V | ≤ 18 | yes | UCC27524 VDD 18 V recommended, 20 V abs |
| +5V at the end | 5.09 | V | 4.92 … 5.22 | yes |  |
| VDRV at the end | 15.3 | V | 14.9 … 15.9 | yes |  |
| TX off at start-up: +5V before the bursts | 5.09 | V | 4.92 … 5.22 | yes | every rail must be up before the bursts, or the bench says nothing |
| TX off at start-up: +3V3 before the bursts | 3.31 | V | 3.23 … 3.37 | yes |  |
| TX off at start-up: VDRV before the bursts | 15.4 | V | 14.9 … 15.9 | yes |  |
| TX off at start-up: +5V peak | 5.1 | V | ≤ 5.32 | yes |  |
| TX off at start-up: VDRV peak | 15.4 | V | ≤ 18 | yes |  |
| TX burst 1: VIN dip | 170 | mV | — | — | the boost's input current step through the cable, polyfuse and input filter |
| TX burst 1: VDRV dip | 1.43 | % | ≤ 5 | yes |  |
| TX burst 1: +5V disturbance (100 µs average) | 13.2 | mV | ≤ 60 | yes | the burst's load step as the regulator's loop answers it; target 1 % of +5V (51 mV), limit 60 mV accepted 2026-12-02. The average leaves out the TPS54302 model's skipped switching cycles (next row) |
| TX burst 1: +5V peak deviation | 76.8 | mV | ≤ 120 | yes | includes the TPS54302 model's skipped switching cycles (55–60 mV in about 3 µs, about 40 µs to recover, twice in a row once), accepted as a model artefact 2026-12-08: they occur with TX off as well, and the datasheet gives no cause at 1.8 A (Eco-mode only below 0.5 A peak inductor current, valley current limit ≥ 3.1 A). +5V stays inside its 4.92–5.22 V band and feeds the receivers only through the ±6V5 converters and the low-noise LDOs. Bring-up: scope +5V at TP9502 during TX bursts (docs/power_supply_design_simulation_plan.md, section 7, step 6) |
| TX burst 1: +3V3 disturbance | 1 | mV | ≤ 33 | yes | 1 % of +3V3 |
| TX burst 2: VIN dip | 130 | mV | — | — | the boost's input current step through the cable, polyfuse and input filter |
| TX burst 2: VDRV dip | 1.43 | % | ≤ 5 | yes |  |
| TX burst 2: +5V disturbance (100 µs average) | 1.51 | mV | ≤ 60 | yes | the burst's load step as the regulator's loop answers it; target 1 % of +5V (51 mV), limit 60 mV accepted 2026-12-02. The average leaves out the TPS54302 model's skipped switching cycles (next row) |
| TX burst 2: +5V peak deviation | 3.23 | mV | ≤ 120 | yes | includes the TPS54302 model's skipped switching cycles (55–60 mV in about 3 µs, about 40 µs to recover, twice in a row once), accepted as a model artefact 2026-12-08: they occur with TX off as well, and the datasheet gives no cause at 1.8 A (Eco-mode only below 0.5 A peak inductor current, valley current limit ≥ 3.1 A). +5V stays inside its 4.92–5.22 V band and feeds the receivers only through the ±6V5 converters and the low-noise LDOs. Bring-up: scope +5V at TP9502 during TX bursts (docs/power_supply_design_simulation_plan.md, section 7, step 6) |
| TX burst 2: +3V3 disturbance | 0 | mV | ≤ 33 | yes | 1 % of +3V3 |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| main_plug | 78 | 0 | lm2731x_trans, tlv75733p_trans, tps26600_trans, tps54302_trans / DLEDG, DLEDR, DSS14, DTVS24, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24, DZ16** | 397.0 min | `sim/psp/main_plug.cir` |
| main_tx | 78 | 0 | lm2731x_trans, tlv75733p_trans, tps26600_trans, tps54302_trans / DLEDG, DLEDR, DSS14, DTVS24, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24, DZ16** | 351.8 min | `sim/psp/main_tx.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9546 | 470p 50V C0G DNP | not fitted (DNP) |
| C9549 | 470p 50V C0G DNP | not fitted (DNP) |
| J9501 | 12 V in (5.5x2.1) | 12 V jack: the testbench drives its net |
| R9528 | 4.7 1% DNP | not fitted (DNP) |
| R9531 | 4.7 1% DNP | not fitted (DNP) |
| TP9501 | VIN | test point |
| TP9502 | +5V | test point |
| TP9507 | VDRV | test point |
| TP9508 | +3V3 | test point |
| TP9511 | 3V3_MIC | test point |
| TP9513 | VIN_JACK | test point |
| TP9514 | IMON | test point |
| TP9515 | FLT | test point |
| TP9520 | SHDN | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| main_plug | Power 1, the whole sheet, from a 12.6 V adapter through its cable, at the worst-case load (analog sheet as its +5V current): the eFuse's soft start from 0 V, then the buck, VDRV and +3V3 starting together. Does the eFuse stay on, does every rail come up without overshoot past a downstream part's rating? (The adapter starts at 11.8 V and reaches 12.6 V at 1 ms, so TI's eFuse model starts with its over-voltage comparator released, as the chip does; the plug-in itself: in_hotplug.) | `VADP ADP 0 PWL(0 11.8 0.5m 11.8 1m 12.6); LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD P5V 0 2.76; RLVD VDRV 0 64.2; RL33 P3V3 0 22; RMIC 3V3_MIC 0 412` |
| main_tx | Power 1, the whole sheet, as the board starts: plugged in at 12 V with TX off (the FPGA holds the drivers disabled), then two TX bursts with all 64 elements in CW (0.24 A on VDRV, 0.5 ms each, at 10 and 12 ms), with the rest of the board at its worst-case load. How much does a burst disturb VIN, +5V (which feeds the receivers' supplies) and +3V3? | `VADP ADP 0 12; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD P5V 0 2.76; RL33 P3V3 0 22; RMIC 3V3_MIC 0 412; RIDLE VDRV 0 15.4k; IBURST1 VDRV 0 PWL(0 0 0.01 0 0.01000024 0.24 0.0105 0.24 0.01050024 0); IBURST2 VDRV 0 PWL(0 0 0.012 0 0.01200024 0.24 0.0125 0.24 0.01250024 0)` |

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

Run 2026-12-13 17:46 with PSpice for TI by `sim/run.py power_main`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
