# Design check

Run 2026-12-13 18:37 by `scripts/check_design.py` on a fresh netlist of `kicad/aesa.kicad_sch`. **19 pass, 0 warn, 0 fail.**

| # | Check | Result |
|---|---|---|
| 1 | [ERC](#1) | **PASS** |
| 2 | [Part counts and references](#2) | **PASS** |
| 3 | [Footprints exist and match the symbol pins](#3) | **PASS** |
| 4 | [LCSC numbers](#4) | **PASS** |
| 5 | [Datasheets in docs/datasheets/ for every part](#5) | **PASS** |
| 6 | [3D model for every part](#6) | **PASS** |
| 7 | [TX chain, all 64 elements (header -> buffer -> 595 -> UCC27524 -> DRVn -> channel)](#7) | **PASS** |
| 8 | [RX chain (channel -> RXn -> divider -> ADC input) and ADC wiring to J2](#8) | **PASS** |
| 9 | [Clocks: buffered, <= 4 loads per output, traced to the right header pin](#9) | **PASS** |
| 10 | [FPGA header pin maps (scripts/pinmap.py), buffers and GND around clocks](#10) | **PASS** |
| 11 | [No signal above 3.3 V reaches an FPGA pin](#11) | **PASS** |
| 12 | [IC supply rails](#12) | **PASS** |
| 13 | [Decoupling on every IC supply pin](#13) | **PASS** |
| 14 | [Capacitor voltage ratings vs rail voltage](#14) | **PASS** |
| 15 | [Polarity: electrolytics, rectifiers, LEDs](#15) | **PASS** |
| 16 | [Regulator outputs computed from the divider values in the netlist](#16) | **PASS** |
| 17 | [Testability rule: every rail has a test point, isolation and a robust indicator (green + red LED)](#17) | **PASS** |
| 18 | [Single-pin and unconnected nets](#18) | **PASS** |
| 19 | [Power budget (estimates from datasheet currents)](#19) | **PASS** |

<a id="1"></a>
## 1. ERC: PASS

kicad-cli ERC on the full hierarchy: 0 violations.

<a id="2"></a>
## 2. Part counts and references: PASS

2362 parts, 141 distinct values.
| Part | Count |
|---|---|
| OPA1678IDR | 64 |
| CUSP-TR80-15-2500-TH | 64 |
| BAV99 | 128 |
| UCC27524DR | 32 |
| 74HCT595D | 16 |
| 74AHCT1G125 | 4 |
| 74LVC2G34 | 10 |
| TLV320ADC5140 | 16 |
| SPH0641LU4H-1 | 8 |
| TPS54302DDCR | 1 |
| TPS61085DGKR | 1 |
| LMR33630BDDAR | 1 |
| LP38798SD-ADJ/NOPB | 1 |
| TPS7A8400ARGRR | 1 |
| TPS7A3301RGWR | 1 |
| LM2731XMF | 1 |
| TLV75733PDBVR | 1 |
| SN74LVC8T245PWR | 6 |
| TCA9517ADGKR | 3 |

Duplicate references: 0.

<a id="3"></a>
## 3. Footprints exist and match the symbol pins: PASS

44 distinct footprints, all checked for existence and pad numbers.

<a id="4"></a>
## 4. LCSC numbers: PASS

Parts with an LCSC number: 2175; consigned/hand-solder: 64; **TBD: 0** (0 distinct values); no field: 0.

TBD values (count): 

<a id="5"></a>
## 5. Datasheets in docs/datasheets/ for every part: PASS

95 distinct parts, 95 with a datasheet PDF (scripts/datasheets.py, run by bom.py).

<a id="6"></a>
## 6. 3D model for every part: PASS

2239 footprints with a model that resolves; pad-only footprints (test pads, solder jumpers, fiducials, holes) need none. Substitutes for models missing from KiCad's library: MODEL_SUBST in place.py; own parts: scripts/make_3d.py.

<a id="7"></a>
## 7. TX chain, all 64 elements (header -> buffer -> 595 -> UCC27524 -> DRVn -> channel): PASS

Traced 64 elements: header pin, board-to-board buffer, shift-register SER and output, driver input/output, DRVn, channel R_drv. Errors: 0.

<a id="8"></a>
## 8. RX chain (channel -> RXn -> divider -> ADC input) and ADC wiring to J2: PASS

Checked: R_out of each channel into its ADC cell (ADC k = ceil(n/4), input 4k + 1 - n: common.adc_port), the 2k/1k divider, 100 nF coupling to INxP, INxM AC-grounded; SDOUT through 33 R and a board-to-board buffer to its J2 pin; SHDNZ, SCL, SDA of the group, BCLK/FSYNC of the group, address pins, and that no two ADCs share bus + address. Errors: 0.

<a id="9"></a>
## 9. Clocks: buffered, <= 4 loads per output, traced to the right header pin: PASS

| Buffered clock | Loads | |
|---|---|---|
| ADC_BCLK_A | 0 | ok |
| ADC_BCLK_B | 0 | ok |
| ADC_BCLK_C | 0 | ok |
| ADC_BCLK_D | 0 | ok |
| ADC_FSYNC_A | 0 | ok |
| ADC_FSYNC_B | 0 | ok |
| ADC_FSYNC_C | 0 | ok |
| ADC_FSYNC_D | 0 | ok |
| MIC_CLK_A | 2 | ok |
| MIC_CLK_B | 2 | ok |
| MIC_CLK_C | 2 | ok |
| MIC_CLK_D | 2 | ok |
| TX_LATCH_A | 4 | ok |
| TX_LATCH_B | 4 | ok |
| TX_LATCH_C | 4 | ok |
| TX_LATCH_D | 4 | ok |
| TX_SCK_A | 4 | ok |
| TX_SCK_B | 4 | ok |
| TX_SCK_C | 4 | ok |
| TX_SCK_D | 4 | ok |

Errors: 0.

<a id="10"></a>
## 10. FPGA header pin maps (scripts/pinmap.py), buffers and GND around clocks: PASS

53 signal pins (every one except the 5 clocks through a board-to-board buffer), 21 GND pins, 4 FPGA_3V3 pins (the buffers' FPGA side), 2 open (+5V). Errors: 0.

<a id="11"></a>
## 11. No signal above 3.3 V reaches an FPGA pin: PASS

Every board-driven header net and its driver's supply (directly or through the 33 R source resistor). Errors: 0.

<details><summary>47 driven header pins</summary>

- J9901.10 F_TX_SDI4 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.11 F_TX_SDI7 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.12 F_TX_SDI6 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.13 F_TX_SDI9 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.14 F_TX_SDI8 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.15 F_TX_SDI11 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.16 F_TX_SDI10 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.17 F_TX_SDI13 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.18 F_TX_SDI12 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.19 F_TX_SDI15 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.20 F_TX_SDI14 <- U16201 (SN74LVC8T245PWR, 3.3 V)
- J9901.21 F_TX_CLR_N <- U16301 (SN74LVC8T245PWR, 3.3 V)
- J9901.22 F_TX_OE_N <- U16301 (SN74LVC8T245PWR, 3.3 V)
- J9901.24 F_TX_EN_FPGA <- U16301 (SN74LVC8T245PWR, 3.3 V)
- J9901.25 F_MIC_DATA0 <- U16601 (SN74LVC8T245PWR, 3.3 V)
- J9901.27 F_MIC_DATA2 <- U16601 (SN74LVC8T245PWR, 3.3 V)
- J9901.28 F_MIC_DATA1 <- U16601 (SN74LVC8T245PWR, 3.3 V)
- J9901.30 F_MIC_DATA3 <- U16601 (SN74LVC8T245PWR, 3.3 V)
- J9901.5 F_TX_SDI1 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.6 F_TX_SDI0 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.7 F_TX_SDI3 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.8 F_TX_SDI2 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9901.9 F_TX_SDI5 <- U16101 (SN74LVC8T245PWR, 3.3 V)
- J9902.10 F_ADC_SDOUT2 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.11 F_ADC_SDOUT3 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.12 F_ADC_SDOUT4 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.13 F_ADC_SDOUT5 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.14 F_ADC_SDOUT6 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.15 F_ADC_SDOUT7 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.16 F_ADC_SDOUT8 <- U16401 (SN74LVC8T245PWR, 3.3 V)
- J9902.17 F_ADC_SDOUT9 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.18 F_ADC_SDOUT10 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.19 F_ADC_SDOUT11 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.20 F_ADC_SDOUT12 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.21 F_ADC_SDOUT13 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.22 F_ADC_SDOUT14 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.23 F_ADC_SDOUT15 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.24 F_ADC_SDOUT16 <- U16501 (SN74LVC8T245PWR, 3.3 V)
- J9902.25 F_ADC_SDA2 <- U17201 (TCA9517ADGKR, 3.3 V)
- J9902.26 F_ADC_SDA3 <- U17201 (TCA9517ADGKR, 3.3 V)
- J9902.27 F_ADC_SDA4 <- U17301 (TCA9517ADGKR, 3.3 V)
- J9902.28 F_TEMP_SDA <- U17301 (TCA9517ADGKR, 3.3 V)
- J9902.29 F_TEMP_ALERT <- U16601 (SN74LVC8T245PWR, 3.3 V)
- J9902.5 F_ADC_SHDNZ <- U16301 (SN74LVC8T245PWR, 3.3 V)
- J9902.7 F_ADC_SCL <- U17101 (TCA9517ADGKR, 3.3 V)
- J9902.8 F_ADC_SDA1 <- U17101 (TCA9517ADGKR, 3.3 V)
- J9902.9 F_ADC_SDOUT1 <- U16401 (SN74LVC8T245PWR, 3.3 V)

</details>

<a id="12"></a>
## 12. IC supply rails: PASS

Every OPA1678, TLV320ADC5140, 74HCT595, UCC27524, 74AHCT1G125, 74LVC2G34 and SPH0641 checked. Errors: 0.

<a id="13"></a>
## 13. Decoupling on every IC supply pin: PASS

253 IC supply pins checked. Errors: 0.

<a id="14"></a>
## 14. Capacitor voltage ratings vs rail voltage: PASS

Rule: rating >= 1.2 x voltage (fail), >= 1.5 x for ceramics (warn). Errors: 0, warnings: 0.

<a id="15"></a>
## 15. Polarity: electrolytics, rectifiers, LEDs: PASS

Errors: 0.

- D9901 green: anode Net-(D9901-A), cathode GND
- D9902 red: anode GND, cathode Net-(D9901-A)
- C9501 100u 50V: + on VIN, - on GND: ok
- C9535 47u 50V: + on VDRV, - on GND: ok
- C9550 100u 50V: + on VIN, - on GND: ok
- C9551 100u 50V: + on +5V, - on GND: ok
- C9560 100u 50V: + on VIN_JACK, - on GND: ok
- D9502 green: anode Net-(D9502-A), cathode GND
- D9503 green: anode Net-(D9503-A), cathode GND
- D9508 SS14: anode SW_VDRV, cathode VDRV_REG
- D9509 green: anode Net-(D9509-A), cathode GND
- D9510 green: anode Net-(D9510-A), cathode GND
- D9511 green: anode Net-(D9511-A), cathode GND
- D9514 SS14: anode GND, cathode VIN_PROT
- D9515 green: anode Net-(D9515-A), cathode GND
- D9519 red: anode GND, cathode Net-(D9515-A)
- D9520 red: anode GND, cathode Net-(D9502-A)
- D9521 red: anode GND, cathode Net-(D9503-A)
- D9526 red: anode GND, cathode Net-(D9509-A)
- D9527 red: anode GND, cathode Net-(D9510-A)
- D9528 red: anode GND, cathode Net-(D9511-A)
- D9531 green: anode Net-(D9531-A), cathode GND
- D9532 red: anode GND, cathode Net-(D9531-A)
- D9504 SS14: anode SW_P, cathode 6V5_REG
- D9505 green: anode Net-(D9505-A), cathode GND
- D9506 SS54: anode -6V5_REG, cathode GND
- D9507 green: anode GND, cathode Net-(D9507-K)
- D9512 SS54: anode GND, cathode +5VA
- D9513 SS54: anode -5VA, cathode GND
- D9516 green: anode Net-(D9516-A), cathode GND
- D9517 green: anode GND, cathode Net-(D9517-K)
- D9518 green: anode Net-(D9518-A), cathode GND
- D9522 red: anode GND, cathode Net-(D9505-A)
- D9523 red: anode Net-(D9507-K), cathode GND
- D9524 red: anode GND, cathode Net-(D9516-A)
- D9525 red: anode Net-(D9517-K), cathode GND
- D9529 red: anode GND, cathode Net-(D9518-A)

<a id="16"></a>
## 16. Regulator outputs computed from the divider values in the netlist: PASS

| Rail | From the netlist | Target | Error |
|---|---|---|---|
| +5V TPS54302 | 5.066 V | 5.0 V | +1.3 % |
| +6V5 TPS61085 boost | 6.471 V | 6.5 V | -0.5 % |
| -6V5 LMR33630B inverting buck-boost | -6.467 V | -6.5 V | +0.5 % |
| VDRV LM2731X | 15.422 V | 15.0 V | +2.8 % |
| -5VA TPS7A3301 | -4.998 V | -5.0 V | +0.0 % |
| 5VA LP38798 | 5.000 V | 5.0 V | -0.0 % |
| 3V3A TPS7A8400A ANY-OUT | 3.300 V | 3.3 V | +0.0 % |

TPS54302 EN UVLO start-up threshold: 7.50 V (needs < 11.5 V at the jack after the diode: ok).

<a id="17"></a>
## 17. Testability rule: every rail has a test point, isolation and a robust indicator (green + red LED): PASS

| Rail | Test point | Isolation | Indicator (R, green, red) | Lit at | Fault V | LED current at fault | R power at fault |
|---|---|---|---|---|---|---|---|
| VIN_JACK | TP9513 | - (input) | R9539 10k 1%, D9515, D9519 | 0.95 mA | 30 V | 2.8 mA | 80 mW |
| VIN | TP9501 | - (input) | R9501 10k 1%, D9502, D9520 | 0.95 mA | 30 V | 2.8 mA | 80 mW |
| +5V | TP9502 | JP9501 | R9506 4.7k 1%, D9503, D9521 | 0.53 mA | 16 V | 3.0 mA | 43 mW |
| +6V5 | TP9503 | JP9505 | R9510 4.7k 1%, D9505, D9522 | 0.84 mA | 16 V | 3.0 mA | 43 mW |
| -6V5 | TP9504 | JP9506 | R9513 4.7k 1%, D9507, D9523 | 0.84 mA | 16 V | 3.0 mA | 43 mW |
| +5VA | TP9505 | JP9502 | R9540 4.7k 1%, D9516, D9524 | 0.53 mA | 16 V | 3.0 mA | 43 mW |
| -5VA | TP9506 | JP9503 | R9541 4.7k 1%, D9517, D9525 | 0.53 mA | 16 V | 3.0 mA | 43 mW |
| +3V3A | TP9512 | JP9507 | R9542 2k 1%, D9518, D9529 | 0.40 mA | 16 V | 7.1 mA | 101 mW |
| VDRV_REG | J9502 pin 1 (via R9535) | - (input) | R9544 10k 1%, D9531, D9532 | 1.29 mA | 25 V | 2.3 mA | 54 mW |
| VDRV | TP9507 | J9502 | R9519 10k 1%, D9509, D9526 | 1.29 mA | 25 V | 2.3 mA | 54 mW |
| +3V3 | TP9508 | FB9501, JP9504 | R9520 2k 1%, D9510, D9527 | 0.40 mA | 16 V | 7.1 mA | 101 mW |
| 3V3_MIC | TP9511 | FB9501 | R9521 2k 1%, D9511, D9528 | 0.40 mA | 16 V | 7.1 mA | 101 mW |
| FPGA_3V3 | TP9901 | JP9901 | R9913 2k 1%, D9901, D9902 | 0.40 mA | 16 V | 7.1 mA | 101 mW |

Limits at the fault voltage: LED current <= 12 mA (half its rating), resistor <= 125 mW (half a 1206's); lit at >= 0.3 mA. Fault voltage: 30 V jack and VIN (wrong or reversed adapter), 25 V VDRV (boost with its feedback open), 16 V every other rail (shorted to VDRV). Each LED holds the other's reverse voltage to its forward drop, at most about 3 V (rating 5 V).

<a id="18"></a>
## 18. Single-pin and unconnected nets: PASS

Single-pin nets: 3. Unexpected: []
Intentionally unconnected pins (no-connect flags): 126: GPIO1 x16, MICBIAS x16, QE x16, QF x16, QG x16, QH' x16, QH x16, NC x5, Pin_2 x2, PG x2, 50mV x1, 200mV x1, 400mV x1, BIAS x1, MODE x1

<a id="19"></a>
## 19. Power budget (estimates from datasheet currents): PASS

| Rail | Load | Qty | Typ mA | Max mA |
|---|---|---|---|---|
| +5VA | OPA1678 (dual, 2 x 2.0 mA typ, 2.5 max) | 64 | 256 | 320 |
| +3V3A | TLV320ADC5140 AVDD (21 mA at 48 kSPS, about 28 mA estimated at 192 kSPS) | 16 | 448 | 560 |
| -5VA | OPA1678 | 64 | 256 | 320 |
| +3V3 | ADC IOVDD + 74LVC2G34 + mics + LEDs + I2C pull-ups | 1 | 60 | 100 |
| +5V | 74HCT595 (static ~0.1 mA, dynamic at 10 MHz ~2 mA) | 16 | 32 | 64 |
| +5V | TPS61085 input for +6V5 (0.26 A typ / 0.32 A max at 6.47 V, 85 %) | 1 | 390 | 480 |
| +5V | LMR33630B input for -6V5 (0.26 A typ / 0.32 A max at 6.47 V, 85 %) | 1 | 390 | 480 |
| +5V | TPS7A8400A input for +3V3A (= its load) | 1 | 450 | 560 |
| +5V | TLV75733P input (+3V3 load) | 1 | 60 | 100 |
| VDRV | 64 elements CW at 40 kHz, 3.73 mA each (sim/reports/tx_cw.md: C V^2 f, 47 R, 4.7 k limiter, element) | 64 | 239 | 256 |
| VDRV | UCC27524 quiescent | 32 | 32 | 48 |

| Rail | Total typ | Total max | Regulator limit | Margin |
|---|---|---|---|---|
| +5VA | 256 mA | 320 mA | 1000 mA | 68 % |
| +3V3A | 448 mA | 560 mA | 1000 mA | 44 % |
| -5VA | 256 mA | 320 mA | 1000 mA | 68 % |
| +3V3 | 60 mA | 100 mA | 1000 mA | 90 % |
| +5V | 1322 mA | 1684 mA | 3000 mA | 44 % |
| VDRV | 271 mA | 304 mA | 900 mA | 66 % |

VIN (12 V): +5V buck input about 5 V x 1.7 A / 0.9 / 12 V = 0.8 A, plus VDRV boost 15 V x 0.12 A / 0.85 / 12 V = 0.35 A (all 64 elements in CW): about 1.15 A of the 2 A adapter, under the 2 A polyfuse hold current.
