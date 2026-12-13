# Power 1, section 1: 12 V input and TPS26600 eFuse

**Question:** Does the 12 V input survive plugging in, a wrong adapter (16 V, reversed) and an overload, and switch on cleanly?

**Answer (PASS):** Yes: all 23 checks pass (7 runs in PSpice for TI, TI's own models).

## Why it matters

The eFuse is the board's only protection against the adapter: a spike or a slow turn-off here reaches every part.

## What is simulated

Section 1 of `kicad/power.kicad_sch` (jack side to VIN) with the whole board as a 9.3 Ω load; the adapter behind its cable. Four runs: hot plug at 12.6 V, a 2.5 A overload, 16 V in, −12.6 V in.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 1, section 1: 12 V input and TPS26600 eFuse](pwr_input.png)

## The numbers

23 checks pass, 0 fail; 18 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Hot plug: spike on the jack (VIN_JACK) | 12.6 | V | ≤ 40 | yes | 80 % of the 50 V rating of the jack-side capacitors; TPS26600 IN 62 V |
| Hot plug: VIN peak | 12.2 | V | ≤ 14.5 | yes | LM2731 VIN 14.5 V (TPS54302 30 V) |
| Hot plug: inrush peak from the adapter | 28.3 | A | — | — | cable current; the ceramic caps on the jack charge first, then the eFuse ramps VIN |
| Hot plug: eFuse fault flag stays high | 12.5 | V | ≥ 1 | yes | FLT is open-drain to VIN through its pull-up: low = fault |
| Hot plug: VIN reached | 12.2 | V | ≥ 12 | yes | the eFuse is fully on (SHDN left open, held high by its internal pull-up): VIN within 5 % of the adapter |
| Hot plug: time to 90 % of VIN | 3.05 | ms | — | — | set by the eFuse dV/dT capacitor (soft start limits inrush) |
| Overload 2.5 A: VIN before | 11.6 | V | ≥ 11 | yes |  |
| Overload 2.5 A: VIN at the end (eFuse off) | 3.400e-07 | V | ≤ 1 | yes | circuit-breaker mode (MODE open): off after the overload timeout; it retries 540 ms later (in_retry) |
| Overload: peak input current | 2.39 | A | — | — | the eFuse limits it until the breaker opens |
| Overload: eFuse OUT lowest at turn-off | 9.631e-08 | V | ≥ -0.3 | yes | TPS26600 OUT to RTN −0.3 V minimum: the 1 µH filter inductor kicks it negative |
| Overload: VIN lowest at turn-off | 9.486e-08 | V | ≥ -0.3 | yes | every IC on VIN: −0.3 V minimum |
| Overload: time to switch off | 5.4 | ms | ≤ 10 | yes | datasheet: circuit-breaker timeout 4 ms typical |
| Lasting overload, MODE open: restarts in 1.3 s | 2 |  | — | — | VIN rising back through 5 V after the eFuse switched off |
| Lasting overload, MODE open: time from switch-off to the first restart | 547 | ms | — | — | datasheet: 540 ms retry delay in circuit-breaker mode (from the overload) |
| Lasting overload, MODE open: eFuse dissipation, average after the overload starts | 0.0788 | W | — | — | (12 V − eFuse OUT) × input current, averaged over time: the heat in its HTSSOP-16 |
| Lasting overload, MODE open: input current peak during restarts | 1.77 | A | — | — | each restart soft-starts into the overload, then the breaker opens again |
| Lasting overload, MODE open: average input current over the run after the first trip | 0.0152 | A | — | — | what a lasting short costs on average (heat in the eFuse and the load) |
| Lasting overload, MODE open: VIN lowest | 6.760e-08 | V | ≥ -0.3 | yes | every IC on VIN: −0.3 V minimum |
| Lasting overload, MODE open: eFuse OUT lowest | 4.186e-08 | V | ≥ -0.3 | yes | TPS26600 OUT to RTN −0.3 V minimum |
| Lasting overload, MODE open: VIN at the end | 6.760e-08 | V | — | — |  |
| Lasting overload, 402 kΩ MODE: restarts in 1.3 s | 0 |  | ≤ 0 | yes | VIN rising back through 5 V after the eFuse switched off; latch: none allowed |
| Lasting overload, 402 kΩ MODE: eFuse dissipation, average after the overload starts | 6.14 | W | — | — | (12 V − eFuse OUT) × input current, averaged over time: the heat in its HTSSOP-16 |
| Lasting overload, 402 kΩ MODE: input current peak during restarts | 1.77 | A | — | — | each restart soft-starts into the overload, then the breaker opens again |
| Lasting overload, 402 kΩ MODE: average input current over the run after the first trip | 1.77 | A | — | — | what a lasting short costs on average (heat in the eFuse and the load) |
| Lasting overload, 402 kΩ MODE: VIN lowest | 3.71 | V | ≥ -0.3 | yes | every IC on VIN: −0.3 V minimum |
| Lasting overload, 402 kΩ MODE: eFuse OUT lowest | 3.73 | V | ≥ -0.3 | yes | TPS26600 OUT to RTN −0.3 V minimum |
| Lasting overload, 402 kΩ MODE: VIN at the end | 8.36 | V | — | — |  |
| Lasting overload, TPS26601: restarts in 1.3 s | 0 |  | ≤ 0 | yes | VIN rising back through 5 V after the eFuse switched off; latch: none allowed |
| Lasting overload, TPS26601: eFuse dissipation, average after the overload starts | 0.0176 | W | — | — | (12 V − eFuse OUT) × input current, averaged over time: the heat in its HTSSOP-16 |
| Lasting overload, TPS26601: input current peak during restarts | 0.00147 | A | — | — | each restart soft-starts into the overload, then the breaker opens again |
| Lasting overload, TPS26601: average input current over the run after the first trip | 0.00147 | A | — | — | what a lasting short costs on average (heat in the eFuse and the load) |
| Lasting overload, TPS26601: VIN lowest | 6.760e-08 | V | ≥ -0.3 | yes | every IC on VIN: −0.3 V minimum |
| Lasting overload, TPS26601: eFuse OUT lowest | 6.903e-08 | V | ≥ -0.3 | yes | TPS26600 OUT to RTN −0.3 V minimum |
| Lasting overload, TPS26601: VIN at the end | 6.778e-08 | V | — | — |  |
| Input 16 V: VIN peak | 12.5 | V | ≤ 14.5 | yes | LM2731 VIN 14.5 V (TPS54302 30 V) |
| Input 16 V: VIN at the end | 0.177 | V | ≤ 1 | yes | over-voltage cut-off at 13.2 V (12.9-13.6 V) |
| Input 16 V: jack voltage | 16 | V | ≤ 40 | yes |  |
| Reversed adapter: jack ringing on contact | -12.6 | V | ≥ -40 | yes | 80 % of the 50 V jack capacitor; TPS26600 IN −60 V |
| Reversed adapter: VIN lowest | -4.204e-05 | V | ≥ -0.3 | yes | every IC on VIN: -0.3 V minimum |
| Reversed adapter: current past the jack indicator | 0.005 | mA | ≤ 1 | yes | the eFuse's reverse blocking: adapter current minus the indicator's |
| Reversed adapter: jack indicator current (red D9519 lit) | 1.08 | mA | — | — | expected (12.6 - 1.8 V) / 10 k = 1.1 mA: the red LED shows the reversed adapter |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| in_hotplug | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 0.3 min | `sim/psp/in_hotplug.cir` |
| in_overload | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 0.3 min | `sim/psp/in_overload.cir` |
| in_ovp | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 0.3 min | `sim/psp/in_ovp.cir` |
| in_reverse | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 0.3 min | `sim/psp/in_reverse.cir` |
| in_retry | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 3.0 min | `sim/psp/in_retry.cir` |
| in_retry_latch | 25 | 0 | tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 2.8 min | `sim/psp/in_retry_latch.cir` |
| in_retry_26601 | 25 | 0 | tps26601_trans / DLEDG, DLEDR, DSS14, DTVS24 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24** | 3.0 min | `sim/psp/in_retry_26601.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| J9501 | 12 V in (5.5x2.1) | 12 V jack: the testbench drives its net |
| TP9501 | VIN | test point |
| TP9513 | VIN_JACK | test point |
| TP9514 | IMON | test point |
| TP9515 | FLT | test point |
| TP9520 | SHDN | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| in_hotplug | Plugging a 12.6 V adapter (+5 %) in through its 1 µH cable, whole-board load: the voltage spike on the jack, the eFuse's soft turn-on (inrush), VIN rising cleanly. | `VADP ADP 0 PWL(0 0 1u 12.6); LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3` |
| in_overload | An overload: 2.5 A drawn from VIN once it is up. The eFuse must limit the current and switch off (circuit-breaker mode with MODE open; it retries 540 ms later, see in_retry). | `VADP ADP 0 12; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3; SOVL VIN 0 SOVL_C 0 SOVL_M; VSOVL_C SOVL_C 0 PWL(0 0 0.025 0 0.025001 1)` |
| in_ovp | Adapter fault: the input steps from 12 V to 16 V. VIN must be cut off before it passes 14.5 V (the LM2731's absolute maximum). | `VADP ADP 0 PWL(0 12 25m 12 25.1m 16); LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3` |
| in_reverse | A reversed adapter (−12.6 V): no current may pass the eFuse, VIN stays at 0; the jack indicator's red LED (D9519, through R9539) lights. | `VADP ADP 0 PWL(0 0 1u -12.6); LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3` |
| in_retry | A lasting overload (2.5 A from VIN from 25 ms on), for 1.3 s: does the eFuse retry (datasheet: 540 ms in circuit-breaker mode with MODE open) or stay off, and what does each retry put through the board? | `VADP ADP 0 12; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3; SOVL VIN 0 SOVL_C 0 SOVL_M; VSOVL_C SOVL_C 0 PWL(0 0 0.025 0 0.025001 1)` |
| in_retry_latch | What-if: the same lasting overload with 402 kΩ from MODE to RTN (datasheet: current limiting with latch). Does the eFuse stay off for the whole 1.3 s? | `VADP ADP 0 12; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3; SOVL VIN 0 SOVL_C 0 SOVL_M; VSOVL_C SOVL_C 0 PWL(0 0 0.025 0 0.025001 1)` |
| in_retry_26601 | What-if: the same lasting overload with a TPS26601 in place of the TPS26600 (same model pins; datasheet: MODE open = circuit breaker with latch). Does it stay off for the whole 1.3 s? | `VADP ADP 0 12; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VIN 0 9.3; SOVL VIN 0 SOVL_C 0 SOVL_M; VSOVL_C SOVL_C 0 PWL(0 0 0.025 0 0.025001 1)` |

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

Run 2026-12-09 14:21 with PSpice for TI by `sim/run.py pwr_input`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
