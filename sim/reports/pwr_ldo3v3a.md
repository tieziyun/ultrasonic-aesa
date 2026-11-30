# Power 2, section 8: +3V3A LDO (TPS7A8400A)

**Question:** Does +3V3A start within the ADCs' rating, hold through load steps, limit a short and power down cleanly?

**Answer (FAIL):** 1 of 6 checks fail: l3a_step: simulation ran (4 runs in PSpice for TI, TI's own models).

## Why it matters

+3V3A is the analog supply (AVDD) of the 16 ADCs: absolute maximum 3.9 V.

## What is simulated

Section 8 of `kicad/power_analog.kicad_sch`, fed from +5V.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 2, section 8: +3V3A LDO (TPS7A8400A)](pwr_ldo3v3a.png)

## The numbers

4 checks pass, 1 fail; 1 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| l3a_step: simulation ran | — |  | — | **NO** | not run |
| Start-up: overshoot | -0.0303 | % | ≤ 5 | yes |  |
| Start-up: peak against the absolute maximum | 3.3 | V | ≤ 3.9 | yes | TLV320ADC5140 AVDD 3.9 V |
| +3V3A settled | 3.3 | V | 3.23 … 3.37 | yes | ±2 % |
| +3V3A short: current | 1 | A | — | — | TPS7A8400A current limit (3 A rated) |
| Power-down: output above input, worst | 8.230e-05 | V | ≤ 0.3 | yes | output must not drive the input |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| l3a_start | 7 | 0 | tps7a84_trans / — | 0.3 min | `sim/psp/l3a_start.cir` |
| l3a_step | — | — | — / — | 0.0 min | `sim/psp/l3a_step.cir` |
| l3a_short | 7 | 0 | tps7a84_trans / — | 0.1 min | `sim/psp/l3a_short.cir` |
| l3a_off | 7 | 0 | tps7a84_trans / — | 0.1 min | `sim/psp/l3a_off.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| TP9512 | +3V3A | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| l3a_start | Start-up from +5V rising in 1 ms, full load (0.8 A). | `VSUP P5V 0 PWL(0 0 0.001 5.07); RLOAD P3V3A 0 4.125` |
| l3a_step | Load step 0.45 → 0.8 A → 0.45 A at 1 A/µs. | `VSUP P5V 0 5.07; RLOAD P3V3A 0 7.33; ISTEP P3V3A 0 PWL(0 0 0.001 0 0.00100035 0.35 0.0015 0.35 0.00150035 0)` |
| l3a_short | +3V3A shorted: the LDO's current limit. | `VSUP P5V 0 5.07; RLOAD P3V3A 0 4.125; SSHORT P3V3A 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.001 0 0.001001 1)` |
| l3a_off | Power-down as on the board: the buck stops at 1 ms and +5V decays through the rest of its load (1.2 A) and capacitance (the buck's 44 µF and the 100 µF C9551). | `VSUP VSUP_S 0 PWL(0 5.07 0.001 5.07 0.00101 0); DVSUP VSUP_S P5V DIDEAL; RREST_VSUP P5V 0 4.2; CREST_VSUP P5V 0 144u; RLOAD P3V3A 0 4.125` |

## Run it yourself in PSpice for TI

Each run is a plain netlist: in PSpice for TI choose File → Open, pick `sim\psp\<run>.cir`, then Simulation → Run. The traces listed in its `.PROBE` line are saved; add them with Trace → Add Trace. Or from a command prompt: `C:\Cadence\PSpiceTI\tools\bin\pspice.exe -r C:/GitHub/ultrasonic-aesa/sim/psp/<run>.cir` (add `-e` to close PSpice when it finishes). The schematic of every block is the KiCad sheet itself: `docs/schematics/aesa_schematic.pdf`, pages Power 1 and Power 2.

## Assumptions

- Every power IC is TI's own transient model, loaded unedited from PSpice for TI's signed library (`C:\cds_spb_home\cdssetup\pspTILibDir`); PSpice for TI's run report confirms each one (table below).
- Resistors, capacitors and inductors are ideal with their schematic values, except: the aluminium electrolytics carry their datasheet ESR (0.34 Ω, VZH101M1HTR-0810); the worst-case corner runs scale the ceramics of 1 µF and up to 60 % (tolerance and DC-bias loss) and the inductors to 80 %. No inductor saturation is modelled: the peak currents are checked against the saturation ratings instead.
- SS14 Schottky: onsemi MBRS140 parameters (1 A / 40 V class). Green LEDs: generic 2.0 V diode. Both as inline .MODEL lines, which PSpice for TI accepts (isAllowed in its run report).
- Bridged solder jumpers and the fitted J9502 shunt are 1 mΩ, the polyfuse 0.1 Ω (no trip), the ferrite its 0.45 Ω DC resistance.
- Loads are the power budget's worst case (docs/power_budget.md) as resistors; load steps are current sources with a 1 A/µs edge; the adapter is an ideal source behind a 1 µH, 50 mΩ cable (about 1.5 m).
- Runs that start in steady state set initial voltages (.IC) on the rails and feedback nodes and use the TPS54302 model's own STEADY_STATE option; PSpice solves the rest of the operating point from them.
- Thermal behaviour (junction temperatures) is not simulated here: see docs/power_budget.md.

Run 2026-11-29 03:09 with PSpice for TI by `sim/run.py pwr_ldo3v3a`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
