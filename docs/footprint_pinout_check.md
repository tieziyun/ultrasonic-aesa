# Footprint and pin-out check (before ordering)

Checked 2026-12-07 against the datasheets in [datasheets/](datasheets/). The sources are the schematic netlist (symbol pin
number → pin name → net) and the footprint files (pads, pitch, exposed pad, mask, paste). Every IC, diode, LED, connector,
the MEMS mic and the transducer was checked. Resistors, capacitors and inductors were not: their two pads have no polarity.

**Result: no pin-out or footprint error that would make the board unusable.** One minor point, not a fault: the eFuse's
thermal-pad mask opening (see the table).

## ICs

| Part (count) | Package | Pin-out vs datasheet | Footprint vs datasheet |
|---|---|---|---|
| TLV320ADC5140 (16) | WQFN-24 RTW 4×4 | 1–24 + thermal pad (VSS) match (p. 4–5) | 0.5 mm pitch, EP 2.70 × 2.70 = TI drawing 4206249 |
| OPA1678 (64) | SOIC-8 | standard dual (1 OUT A … 8 V+) matches (p. 3) | standard SOIC-8 |
| UCC27524 (32) | SOIC-8 | ENA 1, INA 2, GND 3, INB 4, OUTB 5, VDD 6, OUTA 7, ENB 8 match | standard SOIC-8 |
| 74HCT595 (16) | SO-16 | Nexperia Q0–Q7 / DS / SHCP / STCP / MR = KiCad QA–QH / SER / SRCLK / RCLK / SRCLR, same pins | standard SO-16 |
| SN74LVC8T245 (6) | TSSOP-24 | VCCA 1, DIR 2, A1–A8 3–10, GND 11–13, B8–B1 14–21, OE 22, VCCB 23–24 match | standard TSSOP-24 |
| TCA9517A (3) | VSSOP-8 | VCCA 1, SCLA 2, SDAA 3, GND 4, EN 5, SDAB 6, SCLB 7, VCCB 8 match | standard VSSOP-8 |
| TPD2E2U06DRL (1, U9901, 2026-12-08) | SOT-553 | NC 1, NC 2, IO1 3, GND 4, IO2 5 match (TI datasheet, DRL package); NC pins left open, as the datasheet allows | KiCad SOT-553 (0.5 mm pitch, pads 0.15 mm apart: a pad-to-pad rule of 0.127 mm in aesa.kicad_dru) |
| SN74LVC2G17 (10) | SC-70-6 | 1A 1, GND 2, 2A 3, 2Y 4, VCC 5, 1Y 6 match (2026-12-24, replacing the SN74LVC2G34 with the same pinout) | standard SC-70-6 |
| SN74AHCT1G125 (4) | SOT-23-5 | OE 1 (inverted input in the symbol), A 2, GND 3, Y 4, VCC 5 match | standard SOT-23-5 |
| TMP1075 (4) | VSSOP-8 | SDA 1, SCL 2, ALERT 3, GND 4, A2 5, A1 6, A0 7, V+ 8 match | standard VSSOP-8 |
| TPS54302 | SOT-23-6 | GND 1, SW 2, VIN 3, FB 4, EN 5, BOOT 6 match | standard SOT-23-6 |
| TPS61085 | VSSOP-8 | COMP 1, FB 2, EN 3, GND 4, SW 5, IN 6, FREQ 7, SS 8 match | standard VSSOP-8 |
| LM2731X | SOT-23-5 | SW 1, GND 2, FB 3, SHDN 4, VIN 5 match | standard SOT-23-5 |
| TLV75733P | SOT-23-5 | IN 1, GND 2, EN 3, NC 4, OUT 5 match | standard SOT-23-5 |
| LMR33630B | HSOIC-8 DDA | PGND 1, VIN 2, EN 3, PG 4, FB 5, VCC 6, BOOT 7, SW 8, pad AGND match | KiCad footprint drawn for DDA0008J; the datasheet lists DDA0008J and DDA0008B, both fit its 2.6 × 3.1 mm mask/paste opening |
| LP38798 | WSON-12 DNT0012B | 1–12 + DAP match (p. 3) | EP 2.6 × 3.0 = TI drawing |
| TPS7A3301 | VQFN-20 RGW | OUT 1/20, FB 3, GND 7, EN 13, NR/SS 14, IN 15/16, NC elsewhere match | TI's own RGW0020A footprint, EP 3.15 |
| TPS7A8400A | VQFN-20 RGR | OUT 1/19/20, SNS 2, FB 3, PG 4, 50mV–1.6V on 5/6/7/9/10/11 (the "A" part has no 25mV pin), GND 8/18, BIAS 12, NR/SS 13, EN 14, IN 15–17 match. 3.3 V = 1.6V + 800mV + 100mV pins to GND | 3.5 × 3.5, 0.5 mm, EP 2.0 vs TI 2.05: fine |
| TPS26600 | HTSSOP-16 PWP | IN 1/2, UVLO 3, NC 4/13, OVP 5, MODE 6, SHDN 7, RTN 8, GND 9, IMON 10, ILIM 11, dVdT 12, FLT 14, OUT 15/16, pad RTN match | copper 3.4 × 5 = TI; **mask opening over the thermal pad 2.66 × 2.46 mm, from an older TI drawing (now 3.3 × 3.3)**: less solder under the pad, harmless at its 0.15 W. Optional fix: a project copy of the footprint with a 3.3 × 3.3 opening |

## Other polarised parts

| Part | Check |
|---|---|
| BAV99 (128) | KiCad's hidden pin names read 1 = K, 2 = A, but its drawing matches Nexperia's pinning (1 = anode D1, 2 = cathode D2, 3 = common). Both uses (crossed diodes DRV–XD, clamp LIM–GND) are back-to-back pairs, so they work either way round. |
| SS14, SS54 | Both SMA (DO-214AC), as the footprint. Every Schottky points the intended way (boost rectifiers, rail clamps D9506/D9512/D9513/D9514). |
| BZT52C16 | SOD-123, cathode on VDRV_REG. |
| SMBJ24CA (D9533, 2026-12-08) | SMB (DO-214AA), as the footprint. Bidirectional: no polarity, either way round. |
| LEDs (26) | Green LEDs anode to the resistor, red LEDs across them reversed; both turned over on −6V5 and −5VA. |
| SPH0641LU4H-1 (8) | Pins 1 DATA, 2 SELECT, 3 GND (ring), 4 CLOCK, 5 VDD match. Pads 0.725 × 0.522 at 1.675 / 0.822 mm, mirrored correctly from Knowles' bottom view. The footprint has a 0.5 mm hole through the board, centred on the sound port and the ring. |
| CUSP-TR80 (64) | 5.0 mm pitch, Ø2 mm pads, Ø0.9 mm holes, Ø9.8 mm body = Same Sky's recommended layout; pad 1 = "+". |
| 12 V jack PJ-063AH | Pin 1 = centre pin = VIN_JACK (centre-positive adapter), pin 2 = sleeve = GND. Slots and holes = CUI's recommended layout. |
| FPGA headers J9901 / J9902 | Pins 1, 37, 38 GND; 39/40 FPGA_3V3_HDR (the AXU3EGB's +3.3V); pin 2 (its +5V) open; no power on pins 3–36 (`scripts/pinmap.py`, AXU3EGB manual Part 3.8). Fifteen of pins 3–36 are tied to GND on our side: the FPGA must never drive them high ([fpga_developer_notes.md](fpga_developer_notes.md), rule 1). |

The board's footprints match the library (KiCad DRC: no footprint-library mismatches).

## Each IC's surrounding parts against TI's reference design (2026-12-07)

| IC | Compared with | Result |
|---|---|---|
| TLV320ADC5140 | ADCx140EVM-PDK schematic (TI SBAU335, section 6.1) | AVDD 1 µF + 100 nF, IOVDD 10 µF + 100 nF, AREG 10 µF + 100 nF, DREG 10 µF + 100 nF, VREF 1 µF, AVSS and pad to GND: the same as the EVM. MICBIAS open (the EVM fits 1 µF; MICBIAS is off after reset and unused here). GPIO1 open: after reset it is an interrupt output with an internal pull-up (datasheet register GPIO_CFG0, reset 22h). I²C addresses 0x4C–0x4F on each of the four SDA buses, none repeated. |
| TPS54302 | datasheet typical application | 10 µF + 2 × 100 nF + bulk at VIN, 100 nF boot, 3 × 22 µF output, 75k / 10k → 5.07 V |
| TPS61085 | datasheet | 100 nF soft start, 18 k + C compensation, FREQ to GND (650 kHz), 63.4k / 15k → 6.47 V |
| LMR33630 (inverting) | datasheet, inverting buck-boost | 10 µF + 100 nF from +5V to its ground (−6V5), 1 µF VCC, 100 nF boot, 82k / 15k → −6.47 V, 4 × 10 µF output |
| LM2731 | datasheet | 150k / 13k → 15.4 V, 180 pF feed-forward, 2 × 10 µF output |
| LP38798 | datasheet | 10 µF in, 10 nF charge pump (the value TI's tables use), 2 × 10 µF out, R2 = 15 kΩ inside the 12.9–100 kΩ range; the SET pin needs no capacitor (internal 0.08 Hz filter) |
| TPS7A3301 | datasheet | 10 µF in, 22 µF out, 100 nF NR/SS (120 ms soft start; 1 µF until 2026-12-24), 10 nF feed-forward, EN to IN |
| TPS7A8400A | datasheet | 47 + 10 + 10 µF out, 1 µF NR/SS, 10 nF feed-forward, BIAS and PG open (allowed), EN to IN |
| TLV75733P | datasheet | 1 µF + 10 µF in, 10 µF out, EN to IN |
| TPS26600 | datasheet | 100 nF at IN and at OUT (C9559, added 2026-12-07: the datasheet asks for at least 0.1 µF on OUT), 47 nF dVdT (2.5 V/ms; 22 nF until 2026-12-24), ILIM 6.8 k (trips at 1.74 A, 1.58–1.89 A), IMON 15 k, MODE open (auto-retry); SHDN open is allowed (it drives itself to 2.7 V, so the eFuse is on) |
| OPA1678, UCC27524, 74HCT595, SN74AHCT1G125, SN74LVC2G17, TMP1075, SN74LVC8T245, TCA9517A, SPH0641 | datasheets | 100 nF at every supply pin (both sides of each translator); 1 µF at each op-amp's ±5VA pin (since 2026-12-24); 1 µF + 100 nF at each gate driver as TI recommends; C0G at each mic. Logic levels: 3.3 V signals into the 5 V parts reach HCT/AHCT/UCC27524 inputs (TTL thresholds) |

## At JLCPCB's placement preview (before you pay)

JLCPCB shows each part on the board and asks you to confirm. A part placed rotated is the most common assembly
failure, so check pin 1 of one part of every type:

1. **ICs:** the dot or bevel on the chip sits at the footprint's pin-1 mark. Check the TLV320ADC5140, OPA1678,
   UCC27524, 74HCT595, SN74LVC8T245, TCA9517A, SN74LVC2G17, SN74AHCT1G125, TMP1075 and each power IC (TPS54302,
   TPS61085, LM2731, TLV75733P, LMR33630, LP38798, TPS7A3301, TPS7A8400A, TPS26600).
2. **Diodes:** the cathode band sits on pad 1 (the footprint's band side): SS14, SS54, BZT52C16.
3. **LEDs:** the cathode mark on pad 1, green and red alike.
4. **BAV99:** the single pin on the side away from pins 1 and 2.
5. **MEMS mics:** the port (round ring) over the board hole.
6. **2×20 headers:** the key slot faces the side drawn on the silkscreen, so the ribbon's red stripe lands on pin 1.
