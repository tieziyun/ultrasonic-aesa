# Power supply verification: strategy and results

Written for: the designer, and anyone reviewing the power design before the board is ordered.

The question this answers: built exactly as drawn, will the power supply start, run and fail safely, at every
corner it can meet, without burning anything? Simulation answers most of it; margins in the design and a staged
first power-up answer the rest. This page says which is which.

## 1. What "it works" means here

| Area | Requirement | How it is verified |
|---|---|---|
| Start-up | Every rail rises monotonically, overshoot ≤ 5 %, no part past its absolute maximum rating, no rail ever at the wrong polarity, eFuse does not trip on the inrush | Simulation: every block alone (full load and no load), both sheets whole |
| Regulation | Switchers within ±3 %, LDOs within ±2 % | Simulation (steady state); 1 % resistors and the regulators' reference accuracy |
| Load steps | Deviation ≤ 5 % (switchers) / 2 % (LDOs), settled within 300 µs, damped (second peak ≤ half the first, i.e. phase margin above about 40°) | Simulation at input −5 % and +5 %, and with worst-case parts (ceramics at 60 %, inductors at 80 %) |
| Faults | A short on any rail, an overload, a 16 V or reversed adapter, plugging in: nothing exceeds its rating; the eFuse switches off when it must | Simulation of each fault |
| Power-down | No LDO output above its input by more than 0.3 V, no rail at the wrong polarity | Simulation with the rails decaying through their real loads |
| Thermal | Every junction below 125 °C at 40 °C ambient, worst-case load | Calculation (`docs/power_budget.md`), then a case-temperature measurement on the first board |
| Layout | Datasheet layout guidance (loops, sense lines, copper), no noise coupling into the receivers | Block checks and review (`scripts/block_check.py`, `docs/routing_and_emi.md`) |

## 2. How the simulations are built

- **Tool:** PSpice for TI 23.1, run headless (`pspice.exe -r -e`), one run at a time.
- **IC models:** TI's own transient models, loaded unedited from PSpice for TI's signed library. All nine power
  ICs have one, including the TPS26600 eFuse (encrypted, so it could not run in LTspice). PSpice for TI's run
  report lists every model it loaded and confirms it is a signed TI library.
- **Circuit:** generated from KiCad's own netlist of the power sheets (`sim/pspnet.py`), only the parts of the
  block under test, with their schematic values; read back and compared with KiCad's netlist again before
  every run. The KiCad sheets are the schematic: there is no second, redrawn copy that could drift.
- **Testbench:** only an ideal supply (or the adapter behind its 1 µH cable), loads at the power budget's worst
  case, current-step loads with a 1 A/µs edge, and a switch for faults.
- **Limits:** the absolute maximum ratings of every IC on a rail, from the datasheets in `docs/datasheets/`.
  The tightest ones set the start-up limits:

| Rail | Tightest limit | Set by |
|---|---|---|
| VIN | 14.5 V | LM2731 VIN (TPS54302 30 V) |
| +5V | 6.0 V | TLV75733P IN (TPS61085, TPS7A8400A, 74HCT595: 7 V) |
| +3V3, +3V3A | 3.9 V | TLV320ADC5140 IOVDD / AVDD |
| VDRV | 20 V (18 V recommended) | UCC27524 VDD |
| +6V5 | 20 V | TPS61085 SW (LP38798 IN 22 V) |
| −6V5 | must stay below +0.3 V | TPS7A3301 IN to GND |
| −5VA | below +0.3 V; OUT − IN ≥ −0.3 V | TPS7A3301 |
| +5VA | above −0.3 V | LP38798 OUT |
| eFuse OUT | above −0.3 V | TPS26600 OUT to RTN |

## 3. The test matrix

38 runs, one report per block in `sim/reports/` (index: `sim/reports/README.md`):

| Block | Start-up (full / no load) | Load step (−5 % / +5 % / worst parts) | Fault | Power-down | Report |
|---|---|---|---|---|---|
| 12 V input, TPS26600 | hot plug at 12.6 V through the cable | — | 2.5 A overload, 16 V in, −12.6 V in | — | `pwr_input` |
| +5V buck, TPS54302 | ✓ / ✓ | ✓ / ✓ / ✓ | +5V short | — | `pwr_buck5` |
| VDRV boost, LM2731 | ✓ | TX burst ✓ / — / ✓ | VDRV short with the eFuse | — | `pwr_vdrv` |
| +3V3 LDO, TLV75733P, 3V3_MIC | ✓ | ✓ | +3V3 short | ✓ | `pwr_ldo3v3` |
| +6V5 boost, TPS61085 | ✓ / ✓ | ✓ / — / ✓ | +6V5 short with the +5V buck feeding it | — | `pwr_boost6` |
| −6V5 inverter, LMR33630B | ✓ / ✓ | ✓ / — / ✓ | −6V5 short | — | `pwr_inv6` |
| ±5VA LDOs, LP38798 / TPS7A3301 | ✓ | ✓ | both shorted | ✓ | `pwr_ldo5va` |
| +3V3A LDO, TPS7A8400A | ✓ | ✓ | +3V3A short | ✓ | `pwr_ldo3v3a` |
| Power 1 whole sheet | plug-in at 12.6 V, worst-case load | — | — | — | `power_main` |
| Power 2 whole sheet | from +5V, worst-case loads | — | — | — | `power_analog` |

## 4. What simulation does not prove, and what covers it

| Gap | Covered by |
|---|---|
| Junction temperatures on the real copper | `docs/power_budget.md` (two SOT-23 switchers need copper: open decision 7(a)); case temperature measured at worst-case load on the first board |
| Layout parasitics, switching noise, EMI | Layout to each datasheet's guidance, block checks, ground planes; ripple measured at the test points |
| Part-to-part spread beyond the corners | Corners chosen at the bad end of every tolerance that matters (input ±5 %, ceramics −40 %, inductors −20 %); 1 % resistors |
| Model accuracy | TI's models are characterised against their silicon; the fault runs reproduce the datasheets' current limits and timings (a cross-check of the models) |
| Inductor saturation | Not modelled: every inductor's simulated peak is checked against its saturation rating |

## 5. Results

Filled in from the reports once the runs finish.

## 6. First power-up

Filled in with the results.
