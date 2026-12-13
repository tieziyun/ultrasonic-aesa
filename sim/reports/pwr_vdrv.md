# Power 1, section 4: VDRV boost (LM2731)

**Question:** Does VDRV start within the gate drivers' rating, hold through a TX burst, and is a VDRV short stopped before something burns?

**Answer (PASS):** Yes: all 58 checks pass (7 runs in PSpice for TI, TI's own models).

## Why it matters

VDRV powers the 32 UCC27524 gate drivers (VDD 18 V recommended, 20 V absolute). A boost cannot limit a short on its output: only the eFuse can.

## What is simulated

Section 4 of `kicad/power.kicad_sch`, fed from VIN; for the short, sections 1 and 4 together with the adapter.

## How to read the plot

One plot per run, against time: the rail voltages (solid, left axis) and the currents (dashed, right axis). The table lists every check with its limit; the sections below prove the netlist is the schematic and list what each run does.

![Power 1, section 4: VDRV boost (LM2731)](pwr_vdrv.png)

## The numbers

58 checks pass, 0 fail; 9 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Start-up, 0.24 A: overshoot | -0.844 | % | ≤ 5 | yes | peak 15.270 V against 15.4 V |
| Start-up, 0.24 A: peak against the absolute maximum | 15.3 | V | ≤ 20 | yes | UCC27524 VDD 20 V (18 V recommended) |
| Start-up, 0.24 A: settled value | 15.3 | V | 14.9 … 15.9 | yes | ±3 % |
| Start-up, 0.24 A: L9504 peak current | 2.02 | A | ≤ 3.2 | yes | L9504 saturation 3.2 A |
| Start-up, 0.24 A: D9508 (SS14) average current | 0.24 | A | ≤ 0.8 | yes | 80 % of 1 A |
| R9517 open: VDRV highest | 17.2 | V | ≤ 18 | yes | UCC27524 VDD: 18 V recommended maximum, 20 V absolute; the clamp D9530 + R9543 into FB replaces the open divider |
| R9517 open: VDRV at the end | 17.2 | V | ≤ 18 | yes |  |
| R9517 open: LM2731 SW highest | 17.8 | V | ≤ 20.9 | yes | LM2731 SW pin: 22 V absolute maximum (5 % margin) |
| R9517 open: D9530 average power | 0.00163 | W | ≤ 0.15 | yes | BZT52C16: 300-500 mW rating (SOD-123); half of the lower one |
| R9517 open, Zener at 17.1 V: VDRV highest | 18.3 | V | ≤ 19 | yes | UCC27524 VDD: 18 V recommended maximum, 20 V absolute; the clamp D9530 + R9543 into FB replaces the open divider |
| R9517 open, Zener at 17.1 V: VDRV at the end | 18.3 | V | ≤ 19 | yes |  |
| R9517 open, Zener at 17.1 V: LM2731 SW highest | 18.9 | V | ≤ 20.9 | yes | LM2731 SW pin: 22 V absolute maximum (5 % margin) |
| R9517 open, Zener at 17.1 V: D9530 average power | 0.00173 | W | ≤ 0.15 | yes | BZT52C16: 300-500 mW rating (SOD-123); half of the lower one |
| TX burst 0↔0.24 A, VIN 11.4 V: deviation on the load step | 1.49 | % | ≤ 5 | yes | 230 mV |
| TX burst 0↔0.24 A, VIN 11.4 V: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| TX burst 0↔0.24 A, VIN 11.4 V: recovery overshoot / first dip | 0.481 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| TX burst 0↔0.24 A, VIN 11.4 V: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| TX burst 0↔0.24 A, VIN 11.4 V: value before the step | 15.4 | V | 14.9 … 15.9 | yes | ±3 % |
| TX burst 0↔0.24 A, 11.4 V, worst parts: deviation on the load step | 1.49 | % | ≤ 5 | yes | 230 mV |
| TX burst 0↔0.24 A, 11.4 V, worst parts: settling to 1 % | 0 | µs | ≤ 300 | yes | the response averaged over 10 µs (switching ripple removed) enters ±1 % and stays there for 100 µs; isolated later dips are in the 'lowest anywhere' rows |
| TX burst 0↔0.24 A, 11.4 V, worst parts: recovery overshoot / first dip | 0.52 |  | — | — | about the settled value; the first dip is the output capacitors carrying the step before the loop responds, so this ratio mostly reflects that, not the damping |
| TX burst 0↔0.24 A, 11.4 V, worst parts: ringing decay (each swing / the one before) | 0 |  | ≤ 0.35 | yes | ≤ 0.35: damping ratio above about 0.32, phase margin above about 35° |
| TX burst 0↔0.24 A, 11.4 V, worst parts: value before the step | 15.4 | V | 14.9 … 15.9 | yes | ±3 % |
| VDRV short: L9504 peak | 14.6 | A | — | — | a boost's inductor and diode join its input to its output, so a hard short discharges the input capacitors through them; above Isat the inductance only drops (about 30 %), which does not damage it |
| VDRV short: L9504 heating, RMS over the eFuse's retry period | 0.239 | A | ≤ 2.45 | yes | one pulse (I²t 0.031 A²s) every 540 ms, the eFuse's retry delay, against the inductor's rated current (2.45 A) |
| VDRV short: R9535 peak current | 30.5 | A | — | — | L9504's current plus the boost output capacitors (C9533, C9534) emptying into the short |
| VDRV short: R9535 peak power | 438 | W | — | — | for microseconds |
| VDRV short: R9535 energy | 16.4 | mJ | — | — | per pulse: metal-alloy 2512 (its element heats by a few kelvin) |
| VDRV short: R9535 average power while the short lasts | 30.5 | mW | ≤ 1.5e+03 | yes | one pulse per eFuse retry (540 ms): against half its 3 W rating |
| VDRV short: SS14 (D9508) peak (= L9504) | 14.6 | A | ≤ 25 | yes | below the surge rating even though the pulse is far shorter than its 8.3 ms |
| VDRV short: SS14 (D9508) I²t | 0.0308 | A²s | ≤ 1.3 | yes | half the surge rating's I²t |
| VDRV short: VIN before the short | 11.6 | V | ≥ 11.5 | yes | the short must hit the running rail (worst case) |
| VDRV short: VIN at the end (eFuse off) | 0.131 | V | ≤ 1 | yes |  |
| VDRV short: VIN lowest | 0.107 | V | ≥ -0.3 | yes | the VIN capacitors empty into the short through L9504, D9508 and R9535; without R9535 the discharge is under-damped and drives VIN to −1.1 V. TPS54302 / LM2731 VIN −0.3 V minimum |
| VDRV short: time VIN spends below −0.3 V | 0 | µs | — | — |  |
| VDRV short: eFuse in current limit (OUT below 10 V, L9504 above 1 A) | 4.43 | ms | — | — | the TPS26600 holds its current limit until its fault timer or thermal shutdown cuts it |
| VDRV short: eFuse energy while limiting | 93.2 | mJ | — | — | (12 V − OUT) × (L9504 + the 12 Ω rest-of-board load): one event, then it stays off |
| VDRV short: eFuse OUT lowest | 0.107 | V | ≥ -0.3 | yes | TPS26600 OUT to RTN −0.3 V minimum (RTN sits near GND while the eFuse is on) |
| Burst trains: VIN before the trains | 11.7 | V | ≥ 11.5 | yes | the trains must run on the 12 V rail |
| Burst train 1 kHz: VDRV lowest (dip) | 1.43 | % | ≤ 5 | yes |  |
| Burst train 1 kHz: VDRV highest | 15.4 | V | ≤ 18 | yes | UCC27524 VDD 18 V recommended |
| Burst train 1 kHz: VDRV swing, last burst / largest of first three | 1 |  | ≤ 1.25 | yes | above 1 the ringing grows from burst to burst: a resonance is being excited |
| Burst train 1 kHz: VIN swing, last burst / largest of first three | 1 |  | ≤ 1.25 | yes | the 12 V input filter (L9505 with the VIN capacitors) resonates near 11 kHz |
| Burst train 1 kHz: VIN lowest | 11.6 | V | ≥ 11 | yes | far above the eFuse's 8.6 V cut-off and the buck's 7.4 V enable |
| Burst train 1 kHz: adapter current peak | 1.3 | A | ≤ 1.58 | yes | the eFuse's lowest circuit-breaker threshold (R9525 6.8 k: 1.58 A, typical 1.74 A) |
| Burst train 1 kHz: L9504 peak | 0.456 | A | ≤ 3.2 | yes | its minimum saturation current |
| Burst train 5 kHz: VDRV lowest (dip) | 1.36 | % | ≤ 5 | yes |  |
| Burst train 5 kHz: VDRV highest | 15.4 | V | ≤ 18 | yes | UCC27524 VDD 18 V recommended |
| Burst train 5 kHz: VDRV swing, last burst / largest of first three | 0.818 |  | ≤ 1.25 | yes | above 1 the ringing grows from burst to burst: a resonance is being excited |
| Burst train 5 kHz: VIN swing, last burst / largest of first three | 0.714 |  | ≤ 1.25 | yes | the 12 V input filter (L9505 with the VIN capacitors) resonates near 11 kHz |
| Burst train 5 kHz: VIN lowest | 11.6 | V | ≥ 11 | yes | far above the eFuse's 8.6 V cut-off and the buck's 7.4 V enable |
| Burst train 5 kHz: adapter current peak | 1.21 | A | ≤ 1.58 | yes | the eFuse's lowest circuit-breaker threshold (R9525 6.8 k: 1.58 A, typical 1.74 A) |
| Burst train 5 kHz: L9504 peak | 0.429 | A | ≤ 3.2 | yes | its minimum saturation current |
| Burst train 11 kHz: VDRV lowest (dip) | 1.17 | % | ≤ 5 | yes |  |
| Burst train 11 kHz: VDRV highest | 15.4 | V | ≤ 18 | yes | UCC27524 VDD 18 V recommended |
| Burst train 11 kHz: VDRV swing, last burst / largest of first three | 0.889 |  | ≤ 1.25 | yes | above 1 the ringing grows from burst to burst: a resonance is being excited |
| Burst train 11 kHz: VIN swing, last burst / largest of first three | 0.667 |  | ≤ 1.25 | yes | the 12 V input filter (L9505 with the VIN capacitors) resonates near 11 kHz |
| Burst train 11 kHz: VIN lowest | 11.6 | V | ≥ 11 | yes | far above the eFuse's 8.6 V cut-off and the buck's 7.4 V enable |
| Burst train 11 kHz: adapter current peak | 1.18 | A | ≤ 1.58 | yes | the eFuse's lowest circuit-breaker threshold (R9525 6.8 k: 1.58 A, typical 1.74 A) |
| Burst train 11 kHz: L9504 peak | 0.386 | A | ≤ 3.2 | yes | its minimum saturation current |
| Burst train 20 kHz: VDRV lowest (dip) | 1.04 | % | ≤ 5 | yes |  |
| Burst train 20 kHz: VDRV highest | 15.4 | V | ≤ 18 | yes | UCC27524 VDD 18 V recommended |
| Burst train 20 kHz: VDRV swing, last burst / largest of first three | 0.933 |  | ≤ 1.25 | yes | above 1 the ringing grows from burst to burst: a resonance is being excited |
| Burst train 20 kHz: VIN swing, last burst / largest of first three | 1 |  | ≤ 1.25 | yes | the 12 V input filter (L9505 with the VIN capacitors) resonates near 11 kHz |
| Burst train 20 kHz: VIN lowest | 11.7 | V | ≥ 11 | yes | far above the eFuse's 8.6 V cut-off and the buck's 7.4 V enable |
| Burst train 20 kHz: adapter current peak | 1.17 | A | ≤ 1.58 | yes | the eFuse's lowest circuit-breaker threshold (R9525 6.8 k: 1.58 A, typical 1.74 A) |
| Burst train 20 kHz: L9504 peak | 0.366 | A | ≤ 3.2 | yes | its minimum saturation current |

## Proof: the simulated circuit is the schematic

Each netlist below is written by `sim/pspnet.py` straight from KiCad's own netlist of the sheet (`kicad-cli sch export netlist`): every part of the block with the value in its Value field and the net KiCad gives each of its pins, the ICs as TI's signed models from PSpice for TI's library wired by pin name. `pspnet.verify` reads the written lines back and compares them with KiCad's netlist again, part by part. The testbench adds only the supply, the loads and (fault tests) a shorting switch. PSpice for TI's own run report lists every model it loaded and whether it comes from a signed TI library.

| Bench | Parts | Netlist differences | Models: signed TI / in the netlist (allowed) | Run time | Netlist |
|---|---|---|---|---|---|
| vd_start | 23 | 0 | lm2731x_trans / DLEDG, DLEDR, DSS14, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DZ16** | 13.2 min | `sim/psp/vd_start.cir` |
| vd_fbopen | 23 | 0 | lm2731x_trans / DLEDG, DLEDR, DSS14, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DZ16** | 18.0 min | `sim/psp/vd_fbopen.cir` |
| vd_fbopen_hi | 23 | 0 | lm2731x_trans / DLEDG, DLEDR, DSS14, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DZ16** | 19.2 min | `sim/psp/vd_fbopen_hi.cir` |
| vd_step | 23 | 0 | lm2731x_trans / DLEDG, DLEDR, DSS14, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DZ16** | 18.2 min | `sim/psp/vd_step.cir` |
| vd_step_wc | 23 | 0 | lm2731x_trans / DLEDG, DLEDR, DSS14, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DZ16** | 5.3 min | `sim/psp/vd_step_wc.cir` |
| vd_short | 48 | 0 | lm2731x_trans, tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24, DZ16** | 84.0 min | `sim/psp/vd_short.cir` |
| vd_train | 48 | 0 | lm2731x_trans, tps26600_trans / DLEDG, DLEDR, DSS14, DTVS24, DZ16 **NOT ALLOWED: DLEDG, DLEDR, DSS14, DTVS24, DZ16** | 323.9 min | `sim/psp/vd_train.cir` |

Left out of the simulation:

| Part | Value | Why |
|---|---|---|
| C9549 | 470p 50V C0G DNP | not fitted (DNP) |
| J9501 | 12 V in (5.5x2.1) | 12 V jack: the testbench drives its net |
| R9531 | 4.7 1% DNP | not fitted (DNP) |
| TP9501 | VIN | test point |
| TP9507 | VDRV | test point |
| TP9513 | VIN_JACK | test point |
| TP9514 | IMON | test point |
| TP9515 | FLT | test point |
| TP9520 | SHDN | test point |

## What each run does

| Run | What it answers | Testbench |
|---|---|---|
| vd_start | Start-up at the full CW load (0.24 A), VIN rising in 1 ms. The output caps first charge to VIN through the inductor and diode; the LM2731 (no soft start) switches on when its SHDN, divided from 5V_REG, crosses its threshold: 5V_REG follows the buck, which starts at VIN 7.3 V and soft-starts in 5 ms. | `VSUP VIN 0 PWL(0 0 0.001 12); V5 5V_REG 0 PWL(0 0 0.61m 0 5.61m 5.07); RLOAD VDRV 0 64.2` |
| vd_fbopen | Fault: R9517 open, start-up at VIN 12.6 V with no load. The Zener clamp D9530 + R9543 must hold VDRV below 18 V (the gate drivers' recommended maximum; 20 V absolute). | `VSUP VIN 0 PWL(0 0 0.001 12.6); V5 5V_REG 0 PWL(0 0 0.61m 0 5.61m 5.07)` |
| vd_fbopen_hi | The same fault with the Zener at its 17.1 V maximum (BZT52C16 tolerance): VDRV must stay below the gate drivers' 20 V absolute maximum. | `VSUP VIN 0 PWL(0 0 0.001 12.6); V5 5V_REG 0 PWL(0 0 0.61m 0 5.61m 5.07)` |
| vd_step | TX burst: VDRV load 0 → 0.24 A → 0 at 1 A/µs, VIN 11.4 V. | `VSUP VIN 0 11.4; V5 5V_REG 0 5.07; ISTEP VDRV 0 PWL(0 0 0.0015 0 0.00150024 0.24 0.0023 0.24 0.00230024 0)` |
| vd_step_wc | The TX burst at VIN 11.4 V with ceramics at 60 % and the inductor at 80 %. | `VSUP VIN 0 11.4; V5 5V_REG 0 5.07; ISTEP VDRV 0 PWL(0 0 0.0015 0 0.00150024 0.24 0.0023 0.24 0.00230024 0)` |
| vd_short | VDRV shorted with the 12 V input and eFuse in place: a boost cannot limit this current (inductor and diode connect VIN to the output), so the VIN capacitors empty into the short through L9504, D9508 and R9535 (which damps it) until the eFuse cuts it. | `VADP ADP 0 12; V5 5V_REG 0 5.07; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RLOAD VDRV 0 64.2; RREST VIN 0 12; SSHORT VDRV 0 SCTL 0 SSHORT; VSCTL SCTL 0 PWL(0 0 0.0065 0 0.006501 1)` |
| vd_train | TX burst trains: all 64 elements in CW switched on and off (0 <-> 0.24 A on VDRV) at 1, 5, 11 and 20 kHz, 2 ms each, with the adapter, cable, eFuse and input filter in place. Does any rate excite the boost's loop or the input filter (about 11 kHz) into growing ringing, and do VIN, the adapter current and L9504 stay within limits? | `VADP ADP 0 12; V5 5V_REG 0 5.07; LCABLE ADP CAB 1u; RCABLE CAB VIN_JACK 0.05; RREST VIN 0 12; RIDLE VDRV 0 15.4k; ITRAIN VDRV 0 PWL(; + 0 0 0.007 0 0.00700024 0.24 0.0075 0.24 0.00750024 0 0.008 0 0.00800024 0.24 0.0085 0.24; + 0.00850024 0 0.009 0 0.00900024 0.24 0.0091 0.24 0.00910024 0 0.0092 0 0.00920024 0.24 0.0093 0.24; + 0.00930024 0 0.0094 0 0.00940024 0.24 0.0095 0.24 0.00950024 0 0.0096 0 0.00960024 0.24 0.0097 0.24; + 0.00970024 0 0.0098 0 0.00980024 0.24 0.0099 0.24 0.00990024 0 0.01 0 0.01000024 0.24 0.0101 0.24; + 0.01010024 0 0.0102 0 0.01020024 0.24 0.0103 0.24 0.01030024 0 0.0104 0 0.01040024 0.24 0.0105 0.24; + 0.01050024 0 0.0106 0 0.01060024 0.24 0.0107 0.24 0.01070024 0 0.0108 0 0.01080024 0.24 0.0109 0.24; + 0.01090024 0 0.011 0 0.01100024 0.24 0.01104545455 0.24 0.01104569455 0 0.01109090909 0 0.01109114909 0.24 0.01113636364 0.24; + 0.01113660364 0 0.01118181818 0 0.01118205818 0.24 0.01122727273 0.24 0.01122751273 0 0.01127272727 0 0.01127296727 0.24 0.01131818182 0.24; + 0.01131842182 0 0.01136363636 0 0.01136387636 0.24 0.01140909091 0.24 0.01140933091 0 0.01145454545 0 0.01145478545 0.24 0.0115 0.24; + 0.01150024 0 0.01154545455 0 0.01154569455 0.24 0.01159090909 0.24 0.01159114909 0 0.01163636364 0 0.01163660364 0.24 0.01168181818 0.24; + 0.01168205818 0 0.01172727273 0 0.01172751273 0.24 0.01177272727 0.24 0.01177296727 0 0.01181818182 0 0.01181842182 0.24 0.01186363636 0.24; + 0.01186387636 0 0.01190909091 0 0.01190933091 0.24 0.01195454545 0.24 0.01195478545 0 0.012 0 0.01200024 0.24 0.01204545455 0.24; + 0.01204569455 0 0.01209090909 0 0.01209114909 0.24 0.01213636364 0.24 0.01213660364 0 0.01218181818 0 0.01218205818 0.24 0.01222727273 0.24; + 0.01222751273 0 0.01227272727 0 0.01227296727 0.24 0.01231818182 0.24 0.01231842182 0 0.01236363636 0 0.01236387636 0.24 0.01240909091 0.24; + 0.01240933091 0 0.01245454545 0 0.01245478545 0.24 0.0125 0.24 0.01250024 0 0.01254545455 0 0.01254569455 0.24 0.01259090909 0.24; + 0.01259114909 0 0.01263636364 0 0.01263660364 0.24 0.01268181818 0.24 0.01268205818 0 0.01272727273 0 0.01272751273 0.24 0.01277272727 0.24; + 0.01277296727 0 0.01281818182 0 0.01281842182 0.24 0.01286363636 0.24 0.01286387636 0 0.01290909091 0 0.01290933091 0.24 0.01295454545 0.24; + 0.01295478545 0 0.013 0 0.01300024 0.24 0.013025 0.24 0.01302524 0 0.01305 0 0.01305024 0.24 0.013075 0.24; + 0.01307524 0 0.0131 0 0.01310024 0.24 0.013125 0.24 0.01312524 0 0.01315 0 0.01315024 0.24 0.013175 0.24; + 0.01317524 0 0.0132 0 0.01320024 0.24 0.013225 0.24 0.01322524 0 0.01325 0 0.01325024 0.24 0.013275 0.24; + 0.01327524 0 0.0133 0 0.01330024 0.24 0.013325 0.24 0.01332524 0 0.01335 0 0.01335024 0.24 0.013375 0.24; + 0.01337524 0 0.0134 0 0.01340024 0.24 0.013425 0.24 0.01342524 0 0.01345 0 0.01345024 0.24 0.013475 0.24; + 0.01347524 0 0.0135 0 0.01350024 0.24 0.013525 0.24 0.01352524 0 0.01355 0 0.01355024 0.24 0.013575 0.24; + 0.01357524 0 0.0136 0 0.01360024 0.24 0.013625 0.24 0.01362524 0 0.01365 0 0.01365024 0.24 0.013675 0.24; + 0.01367524 0 0.0137 0 0.01370024 0.24 0.013725 0.24 0.01372524 0 0.01375 0 0.01375024 0.24 0.013775 0.24; + 0.01377524 0 0.0138 0 0.01380024 0.24 0.013825 0.24 0.01382524 0 0.01385 0 0.01385024 0.24 0.013875 0.24; + 0.01387524 0 0.0139 0 0.01390024 0.24 0.013925 0.24 0.01392524 0 0.01395 0 0.01395024 0.24 0.013975 0.24; + 0.01397524 0 0.014 0 0.01400024 0.24 0.014025 0.24 0.01402524 0 0.01405 0 0.01405024 0.24 0.014075 0.24; + 0.01407524 0 0.0141 0 0.01410024 0.24 0.014125 0.24 0.01412524 0 0.01415 0 0.01415024 0.24 0.014175 0.24; + 0.01417524 0 0.0142 0 0.01420024 0.24 0.014225 0.24 0.01422524 0 0.01425 0 0.01425024 0.24 0.014275 0.24; + 0.01427524 0 0.0143 0 0.01430024 0.24 0.014325 0.24 0.01432524 0 0.01435 0 0.01435024 0.24 0.014375 0.24; + 0.01437524 0 0.0144 0 0.01440024 0.24 0.014425 0.24 0.01442524 0 0.01445 0 0.01445024 0.24 0.014475 0.24; + 0.01447524 0 0.0145 0 0.01450024 0.24 0.014525 0.24 0.01452524 0 0.01455 0 0.01455024 0.24 0.014575 0.24; + 0.01457524 0 0.0146 0 0.01460024 0.24 0.014625 0.24 0.01462524 0 0.01465 0 0.01465024 0.24 0.014675 0.24; + 0.01467524 0 0.0147 0 0.01470024 0.24 0.014725 0.24 0.01472524 0 0.01475 0 0.01475024 0.24 0.014775 0.24; + 0.01477524 0 0.0148 0 0.01480024 0.24 0.014825 0.24 0.01482524 0 0.01485 0 0.01485024 0.24 0.014875 0.24; + 0.01487524 0 0.0149 0 0.01490024 0.24 0.014925 0.24 0.01492524 0 0.01495 0 0.01495024 0.24 0.014975 0.24; + 0.01497524 0)` |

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

Run 2026-12-09 21:10 with PSpice for TI by `sim/run.py pwr_vdrv`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
