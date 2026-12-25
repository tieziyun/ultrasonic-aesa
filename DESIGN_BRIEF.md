# Hybrid 8×8 Ultrasonic Transceiver Panel — Design Brief

An acoustic "AESA": a 40 kHz in-air phased array. Every one of its 64 elements can transmit and receive under per-element FPGA control, and 8 wideband MEMS microphones sit around the grid. It feeds an ALINX AXU3EGB (Zynq UltraScale+ ZU3EG) board, which does the beamforming.

This file holds the requirements, the decisions and why they were made, the parts and the open questions. Update it whenever a decision changes. It records the design as it is now; replaced parts are not kept as history.

**Contents:** 1 Status · 2 Requirements · 3 Architecture · 4 Key numbers · 5 Circuit blocks · 6 Power · 7 Link to the FPGA board · 8 Schematic organisation · 9 Board layout · 10 Heat, enclosure, safety · 11 Open items · 12 Decisions · 13 References

## 1. Status (2026-12-13)

| Area | State |
|---|---|
| Schematic | Complete in KiCad (`kicad/aesa.kicad_pro`, the source of truth; PDF [docs/schematics/aesa_schematic.pdf](docs/schematics/aesa_schematic.pdf)). ERC 0 violations. Design checks 19 of 19 pass ([docs/design-check.md](docs/design-check.md)). Every IC, diode, LED, connector, mic and transducer checked against its datasheet's pin table and package drawing: no errors ([docs/footprint_pinout_check.md](docs/footprint_pinout_check.md), 2026-12-07, with the list to check at JLCPCB's placement preview). Every part has an LCSC number except the 64 hand-soldered transducers ([docs/bom.md](docs/bom.md), about $355 of parts per board). Checked against public pre-layout schematic checklists on 2026-12-08; what that added is in section 12. |
| Simulations | Receiver, transmitter, array, microphone supply, clocks and board-to-board link: 20 simulations. Power: 47 PSpice-for-TI runs with TI's own models, built straight from the power sheets, in 10 reports. All 30 reports passed on 2026-12-13 ([sim/reports/](sim/reports/README.md)), but the schematic review changes of 2026-12-24 (section 12) make several of them stale until re-run: every 12 V input bench and both whole-sheet runs (jack damper, eFuse soft start), the ±5VA and +3V3A LDO benches and `analog_up` (−5VA soft start, channel decoupling), +3V3 (`l33_*`), and the clock, mic-clock and board-to-board simulations (clock buffer now the 74LVC2G17). Since 2026-12-24 every PSpice bench also carries the decoupling of the other sheets on each rail it reaches (`CBOARD_<rail>` in the netlist: +3V3 164 µF, ±5VA 64 µF each, VDRV 35 µF, +3V3A 18 µF, +5V 2 µF). The whole-sheet start-up run explains a quirk of TI's eFuse model from the datasheet (section 6.3). |
| Board | Placed, and being routed block by block (section 9). All schematic parts are on the board (2026-12-05). The board-to-board buffers sit in a 20 mm strip under the ribbon headers; everything below moved down with its copper, so the board is 192 × 335 mm. |
| Next | Routing, in the order of section 11 (items 1–3): switcher copper first, then the new power parts and LDO sections 7–8, then the buffer strip and the 36 parts added 2026-12-08/09. |

## 2. Requirements (fixed by the user; do not drop or change them without asking)

- **Hybrid panel:** 64 transceivers in an 8×8 grid **plus 8 wideband MEMS microphones** (SPH0641LU4H-1, PDM) around the grid edge.
- **Raw waveform on every transceiver channel** (amplitude and phase). Envelope-only receivers are not acceptable.
- **Per-element transmit/listen mode** on all 64 channels, set by the FPGA (needed for split mode and continuous wave).
- **Easy to power, easy to test:** one 12 V barrel jack (5.5 × 2.1 mm, regulated 12 V 2 A adapter) and nothing else. Every rail has a test point, a way to isolate it, and an indicator LED (user, 2026-12-05: on every power line, hard to break when the circuit has gone wrong). Every block can be tested on its own. Parts are standard, in production and documented.
- **Judge every choice on** (user, 2026-10-23): low interference between blocks, hard to burn and safe, good thermal behaviour, easy to manufacture at JLCPCB, cheap, hard to damage while soldering, easy to test.

### What the board must support

| Application | How the hardware supports it |
|---|---|
| Indoor 3D imaging and people tracking, about 0.3–5 m | 8×8 receive beamforming; MIMO (fire one element, all listen) |
| Gesture and hand tracking, cm to 2 m | **Split mode**: a few elements transmit while the rest listen, so the listeners are not ringing; sub-mm motion from echo phase |
| Doppler: motion, vibration, breathing, falls | **Continuous wave** in split mode |
| Passive acoustic camera | Transceivers hear about 39–41 kHz (gas leaks, arcing); the MEMS mics add 20–80 kHz (bats, broadband sources) |

Out of scope: outdoor long range, underwater, anything near people's ears at high drive (40 kHz is audible to pets; keep it indoors).

## 3. Architecture

- **64 transceivers, 8×8.** Each element has its own driver, a T/R switch and limiter, a receive amplifier and its own ADC channel.
- **Per-element mode per ping:** transmit, listen, or both. This is what makes split mode and continuous wave possible, and it is the most important requirement of the front end.
- **8 MEMS microphones** around the grid (PDM, 4 data lines, pairs share a line).
- **Front waveguide** (3D-printed tubes) brings the effective element spacing down to 4.1 mm (just under λ/2), so beamforming has no grating lobes. Recommended design (duct model, `sim/reports/wg_ducts.md`): unequal ducts 96–133 mm long, 95 mm tall, 3 dB loss one way, 13° beam; the 8 mics get ducts of their own. What it adds and costs, and the design: [docs/waveguide.md](docs/waveguide.md).
- **One 4-layer board, 192 × 335 mm.** Transducers on the front (hand-soldered, through-hole); every SMT part on the back, so assembly is single-sided; each channel's front end sits directly behind its element.
- **One cable:** two ribbons to the AXU3EGB, through board-to-board buffers so either board can be powered first (section 7).

**Why one board** (decided 2026-10-20):
- *Cost:* one PCB and one SMT setup, and no connectors carrying 64 analog lines.
- *Noise:* the high-impedance element node (3 kΩ source) stays a few mm long instead of crossing a connector.
- *Practice:* flat ultrasonic arrays commonly put transducers and drivers on one PCB ([arXiv 1901.07317](https://arxiv.org/pdf/1901.07317), [SonicSurface](https://z.jpralves.net/post/2021/08/05/sonicsurface-phased-array-for-levitation-mid-air-tactile-feedback-and-target-directional-speakers.html), [US10315224](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10315224)).
- *Rejected:* a two-board stack (most expensive, sensitive lines through a connector) and a split with the ADCs on a second board (still two boards).

## 4. Key numbers

| Quantity | Value |
|---|---|
| Frequency | 40 kHz; λ = 8.6 mm in air; λ/2 = 4.3 mm |
| Element pitch on the board | 20 mm (a waveguide brings it to λ/2 at the face) |
| Range resolution | about 5–8 cm (transducer bandwidth about 2 kHz) |
| Angular resolution, 8 elements at λ/2 | about 14°; MIMO improves it |
| Air absorption | about 1.3 dB/m; people at 3–5 m, large flat targets up to about 10 m |
| Blind zone (whole-array pulse-echo) | ringing about 1.8 ms ⇒ about 0.3–0.4 m; about 0.2 m from the face with the waveguide, whose ducts hold part of the ring-down; split mode avoids most of it |
| TX drive | 0–15.4 V square wave per element, any 1-bit pattern at 0.4 µs steps |
| RX gain | ×21.4 (26.6 dB) at 40 kHz, then ×0.31 into the ADC; 1 m echo = 0.80 V peak at the ADC (−4.9 dBFS) |
| RX sampling | 192 kSPS, 24-bit, all 64 channels at the same instant |
| RX data rate | 295 Mbit/s on 16 TDM lines (18.4 Mbit/s each) |
| Memory per ping (5 m) | about 0.75 MB raw |
| Beamforming load | about 0.5 G multiply-adds per second (easy for the ZU3EG) |
| Power | 12 V, 15.5 W worst case (all 64 elements in CW), about 8.5 W of heat |

## 5. Circuit blocks

### 5.1 Main parts

| Function | Part | Why |
|---|---|---|
| Transceiver ×64 | **Same Sky CUSP-TR80-15-2500-TH** | 40 kHz TX/RX in one, Ø9.8 × 7 mm, 105 dB SPL at 10 V / 30 cm, −75 dBV/µbar, 80° beam, 2000 pF, ring-down 1.6 ms, 0.2–15 m. About $1.65. Not sealed (indoor use behind the waveguide). Pad 1 (square) = the "+" lead. [datasheet](docs/datasheets/CUSP-TR80-15-2500-TH.pdf) |
| MEMS mic ×8 | **Knowles/Syntiant SPH0641LU4H-1** | PDM, 100 Hz–80 kHz, the mic of the eRTIS sonar. Bottom port Ø0.325 mm: on the back, with a hole through the board. Needs a C0G bypass. Lifecycle to watch: one distributor lists it "not for new designs" (2026-10-23). |
| ADC ×16 | **TI TLV320ADC5140** | 4 channels, run at 192 kSPS (decimation filter flat to about 86 kHz), SNR 107 dB, TDM slave, I²C control. About $3.30. Fallback if stock runs out: ADAU1979 (different pinout). |
| RX amplifier ×64 | **TI OPA1678** (dual) | Low noise on ±5 V, two stages per channel |
| Gate driver ×32 | **TI UCC27524** (dual) | One half per element, from VDRV |
| TX shift register ×16 | **Nexperia 74HCT595D** | 4 elements each; TTL inputs accept 3.3 V logic at 5 V |

Rejected: Murata MA40H1S-R (end of life), MA40S4S/R (not for new designs), HC-SR04 modules (their MCU adds jitter and gives only an echo pulse), TUSS4470 (its output is a log envelope, no phase).

### 5.2 Transceiver channel (×64, sheet `channel`)

Reference: the TU Darmstadt array (reference 1), which uses an HV7355 pulser, TX810 T/R switches, AD8335 VGAs and an AD7761 ADC per 8 elements. We keep its signal chain (unipolar square drive, raw waveform capture) with cheaper parts in stock at LCSC, because our drive voltage is low.

- **TX:** half a UCC27524 from VDRV (15.4 V) → 47 Ω → **BAV99 crossed diodes** → element. With the driver at GND the diodes are off, so the element is isolated and listens; ringing above about 0.6 V is damped through them. 14.2 V pulses at the element (simulated).
- **Element:** CUSP-TR80, 33 kΩ bleed to GND (73 µs recovery after transmit).
- **RX protection:** 4.7 kΩ series, BAV99 clamp to GND (±0.77 V; 3 mA while transmitting), 100 pF to GND (RF filter, 340 kHz).
- **Gain:** OPA1678 on ±5VA. Stage 1 non-inverting ×6, AC-coupled at 800 Hz, 33 pF across its 10 k feedback (roll-off near 480 kHz). Stage 2 multiple-feedback band-pass, f0 = 39.8 kHz, Q = 2, gain −4. Out through 100 Ω to the ADC cell (2k/1k divider there). Digital TGC in the FPGA instead of an analog VGA.
- **Matching:** 1 % resistors and 1 nF C0G 1 % capacitors in the filters (5 % parts would give up to ±11° phase spread). Simulated spread: 0.12 dB in gain ([sim/reports/rx_mc.md](sim/reports/rx_mc.md)).
- **Noise:** 10 µV rms added in 30–50 kHz at the ADC input; a 1 m echo sits 93 dB above it.
- **Op-amp supply:** 1 µF X7R at each of U101's ±5VA pins (C101, C102; 100 nF until 2026-12-24). The 64 channels together hold 64 µF on each rail along its column trunks, next to the 20–22 µF at the LDOs.
- About 16 parts per channel. One GND net and one continuous plane; each DRV and XD line returns over unbroken plane to its own driver.

### 5.3 Transmit drive (sheets `tx_group` ×16, `en_buf` ×4)

- **16 data lines, one 74HCT595D per 4 elements** (QA–QD), shared shift clock, latch, /OE and /SRCLR. 16 lines × 4 bits was chosen over 8 × 8 to halve the shift clock (8 × 8 would save about $2.70 per board at a 20 MHz clock).
- The FPGA shifts a 64-bit frame at **10 MHz** and latches it every **0.4 µs**. All 64 outputs change on the same edge, so each element's drive is any 1-bit pattern with 0.4 µs resolution (about 6° of a 40 kHz period). **Transmit = toggle the bit, listen = hold 0**: per-element mode comes from the bit stream, with no extra lines.
- **Safe at power-up:** the UCC27524 EN pins have 200 kΩ pull-ups to VDRV, so they never meet an FPGA pin. Four 74AHCT1G125 on +5V drive them (TX_EN1–4), fed from TX_EN_FPGA with a 10 k pull-down. /OE has a 10 k pull-up to **+5V**, the 595s' own supply (outputs off from their first volt, driver inputs pulled low; a pull-up to +3V3 would come up after the 595s, whose storage registers wake random), /SRCLR a 10 k pull-down. The drivers stay off until the FPGA enables them.
- **VDRV is never fully off while 12 V is in:** a stopped boost passes VIN through L9504 and D9508, so VDRV sits near 11.6 V before the LM2731 starts. Only the J9502 shunt removes it; fit or pull the shunt only with the power off.
- **Removable:** VDRV reaches the drivers through a shunt header (J9502); pull it and no element can transmit.
- **Continuous wave, all 64 elements:** 3.7 mA per element, 0.24 A from VDRV ([sim/reports/tx_cw.md](sim/reports/tx_cw.md)).
- **Transmit waveforms (FPGA options, no hardware change; [sim/reports/tx_codes.md](sim/reports/tx_codes.md)):** the
  1-bit drive can send more than plain bursts. The transducer's resonance removes the square wave's harmonics
  (−30 dBc or less in the sound), so what leaves is a clean 40 kHz waveform, and a matched filter (correlation with
  the echo recorded at calibration) compresses a long waveform back into a short peak. At the same 15 V drive, against
  today's 8-cycle burst:

  | Waveform | Made by | Signal-to-noise | Range resolution (Q 20 / 40) | Range side lobes | Target at 1 m/s |
  |---|---|---|---|---|---|
  | 8-cycle burst (default) | 40 kHz square wave | reference | 9 / 17 cm | none | −2 dB, 0 cm |
  | **Square chirp, 38.5→41.5 kHz, 4 ms, tapered** (recommended for range) | phase accumulator swept in frequency; taper by the duty cycle | **+15 dB** | 11 / 17 cm | −42 / −48 dB | −2 dB, −6 cm |
  | **Barker-13, 12 cycles per chip, 3.9 ms** (option) | 40 kHz square wave, inverted (half-period shift) during the code's '−' chips | +15 dB | 11 / 20 cm | −21 / −18 dB | −4…−5 dB, −4…−6 cm |
  | 4 ms burst | 160 cycles | +18…+20 dB | 71 / 74 cm | none | −10 dB, −33 cm |

  +15 dB carries a 5 cm ball from about 6 m to about 9 m. The price is the transmit time: a transmitting element
  is deaf for it (4 ms = 0.69 m), so use coded waveforms with listeners that do not transmit (split mode, leak_budget
  rules) or for far targets. The transducers' narrow band (Q 20–40) caps the range resolution near the burst's
  whatever the waveform; coding buys signal-to-noise, not sharper range. Barker-13 is phase-only (constant duty,
  the simplest to generate) but its side lobes stay near −20 dB and it is more sensitive to moving targets; the
  tapered chirp is the better default for long range. FPGA details: [docs/fpga_developer_notes.md](docs/fpga_developer_notes.md) section 6.
- Upgrade path for more range: HV7355 (up to 150 V, needs ±5 V and VPP) in the driver's place.

### 5.4 ADCs (sheet `adc` ×16)

- ADC k digitises elements 4(k−1)+1 … 4k. A 2k/1k divider per input scales the amplifier's ±4.2 V worst case into the 1 Vrms full scale; inputs single-ended and AC-coupled, 10 kΩ setting.
- **TDM slave:** the FPGA drives BCLK 18.432 MHz and FSYNC 192 kHz to all 16 (one clock tree), so all 64 channels sample at once. Each ADC returns one SDOUT line (4 slots × 24 bits) through 33 Ω.
- **I²C:** SCL shared, one SDA per group of 4 ADCs, addresses 0x4C–0x4F inside a group; broadcast writes configure all. **DRE and AGC off, fixed gain** (they change gain on the fly and would break channel matching).
- AVDD from its own low-noise LDO (+3V3A), IOVDD from +3V3. ADC_SHDNZ holds them in shutdown until the FPGA releases it.
- Firmware details (channel map, register settings, timing): [docs/fpga_developer_notes.md](docs/fpga_developer_notes.md).

### 5.5 MEMS microphones (sheet `mic` ×8)

- Four pairs along the grid edge; the two mics of a pair share a DATA line (SELECT = VDD / GND). Each has 33 Ω on DATA and a 100 nF C0G bypass (1206: no 100 nF C0G 0805 is stocked).
- Supply 3V3_MIC: +3V3 through a 600 Ω ferrite and 10 µF (simulated, [sim/reports/mic_supply.md](sim/reports/mic_supply.md)).
- **Clock:** one FPGA output, fanned out on the panel to **one output per mic pair** (MIC_CLK_A–D, through 47 Ω). One output per side gave the nearest mics staircase edges outside the mic's 3 ns limit ([sim/reports/mic_clock_si.md](sim/reports/mic_clock_si.md)). Pulled down so the mics see no clock while the FPGA configures.
- Ultrasonic mode needs a 3.072–4.8 MHz clock, and the mic must not power up in that mode: start at 1.024–2.475 MHz, then raise it.
- **Mic bus headers J9903 (left) and J9904 (right), not fitted** (user, 2026-12-05): 2×4, 2.54 mm, on the `headers` sheet. Each carries its column's two clocks and two data lines, each beside a GND pin, plus 3V3_MIC. They give logic-analyser access to the PDM bus (the mic lines have no other test points) and a way to cable front-mounted mics if the waveguide's mic ducts disappoint; such a board replaces the board's mics, never both. On the board each goes **between its column's two mic pairs** (left: below MK14201 at y 149.55, above the M3 hole at y 169.5), so it sits at the far end of both clock traces as the series termination needs. Placed 2026-12-05 at x 9.8–16 / 181.2–187.4, y 152.5–165; simulated with its pads: 1.3 ns edges at worst against the mic's 1.5 ns ([sim/reports/mic_clock_si.md](sim/reports/mic_clock_si.md)). A 10 pF logic-analyser probe slows them to 1.8 ns while clipped on: use a low-capacitance probe or expect occasional bit errors while probing.

### 5.6 Clock distribution (sheet `clk_buf` ×10)

- Five clocks come from the FPGA: TX_SCK, TX_LATCH, ADC_BCLK, ADC_FSYNC, MIC_CLK_IN. Each goes to 74LVC2G17 buffers (Schmitt-trigger inputs, since 2026-12-24: the clocks arrive over 15 cm of ribbon, where a slow or ringing edge must not double-clock; both gates on one input, 100 k pull-down), and **each output drives at most 4 loads, clustered at the far end of its trace, through its own 47 Ω** (with the buffer's about 20 Ω this matches the 61 Ω tracks). A series-terminated line only gives clean edges at loads near its end.
- The ADC and mic clock buffers sit under the headers; the four TX buffers sit under the TX rows, so the long runs carry the slow FPGA edges, not the buffered ones.
- The clocks do not pass the board-to-board buffers: the 74LVC2G17 already tolerates an input while unpowered (Ioff). Propagation 2.2–5.4 ns at 3.3 V (was 1.4–4.2 ns with the 74LVC2G34): the ADC data window loses about 1.2 ns (FPGA notes).

### 5.7 Temperature sensors (sheet `temp` ×4)

- Four TI TMP1075 (±1 °C, VSSOP-8): beside the +5V buck, beside the VDRV boost, beside the +3V3A LDO, and in the array. Each goes on the same side and copper as the chip it watches.
- They share ADC_SCL but have their own data line (TEMP_SDA), so a faulty sensor cannot block ADC configuration. Their open-drain ALERTs are tied together on TEMP_ALERT: the FPGA writes a limit at boot and drops TX_EN when it asserts.
- A sensor reads the board beside its chip; the junction runs P × ψJB hotter (LM2731 37.5, TPS54302 34.8 °C/W).

## 6. Power

All power ICs are TI parts with datasheets and TI simulation models; both power sheets are simulated in PSpice for TI ([docs/power_supply_design_simulation_plan.md](docs/power_supply_design_simulation_plan.md)). Budget and temperatures: [docs/power_budget.md](docs/power_budget.md).

### 6.1 Power tree

| Rail | Made by | From | Value | Load (typ / max) | Feeds |
|---|---|---|---|---|---|
| VIN | TPS26600 eFuse, polyfuse, filter | 12 V jack | 12 V | 1.36 A worst case | +5V buck, VDRV boost |
| +5V | TPS54302 buck (3 A) | VIN | 5.07 V | 1.3 / 1.9 A | logic, all other regulators |
| +3V3 | TLV75733P LDO | +5V | 3.30 V | < 0.15 A | ADC I/O, clock buffers, logic |
| 3V3_MIC | 600 Ω ferrite + 10 µF | +3V3 | 3.3 V | 10 mA | 8 mics |
| VDRV | LM2731 boost | VIN | 15.4 V | 0.24 A in CW | 32 gate drivers (through shunt J9502) |
| +6V5 / −6V5 | TPS61085 boost / LMR33630B inverting | +5V | ±6.47 V | 0.26 / 0.32 A each | the ±5VA LDOs only |
| +5VA | LP38798 low-noise LDO | +6V5 | 5.00 V | 0.26 / 0.32 A | 64 op-amps |
| −5VA | TPS7A3301 low-noise LDO | −6V5 | −5.00 V | 0.3 A | 64 op-amps |
| +3V3A | TPS7A8400A low-noise LDO | +5V | 3.30 V | 0.45 / 0.8 A | ADC analog supply |
| FPGA_3V3 | the AXU3EGB's +3.3V (header pins 39/40) | — | 3.3 V | a few mA | FPGA side of the board-to-board buffers |

**Adapter:** regulated 12 V, 2 A (24 W), centre positive. Worst case is 15.5 W (1.36 A at 11.4 V, 68 % of 2 A). A bigger adapter is safe (the eFuse limits the current); it must be regulated, because the eFuse stays off above 13.2 V (12.7–13.8 V with tolerances) and the LM2731 takes at most 14 V.

### 6.2 Every rail: isolate, measure, see

Each rail runs: regulator node `*_REG` → solder jumper (open as delivered, soldered closed one rail at a time at the first power-up, user 2026-12-06; VDRV through the shunt header J9502) → load side with a **test point** and an **indicator**.

**Indicators** (user, 2026-12-05: on every power line, hard to break):
- On every rail, including the 12 V jack, the analog rails, FPGA_3V3 and VDRV_REG before the TX shunt (J9502 pin 1 stays live with the shunt pulled, and its indicator shows it). That is 13 indicators.
- Each one is a 1206 resistor in series with a **green LED (rail up)**, and a **red LED across the green one the other way round (rail reversed, a fault)**.
- **Why it is hard to break:** each LED holds the other's reverse voltage to its own forward drop: about 2 V across the green, at most about 3 V across the red (both rated 5 V). The 1206 resistor limits the current if a rail is shorted to a higher one. At the worst single-fault voltage, every LED stays under 7.1 mA (the limit is 12.5 mA, half the red LED's 25 mA rating; the green is rated 30 mA) and every resistor under 101 mW (half its 250 mW is the limit). Worst-case voltages: 30 V on the jack and VIN (wrong or reversed adapter), 25 V on VDRV (boost with its feedback open), 16 V on every other rail (shorted to VDRV). `check_design.py` checks every indicator against these limits.
- **Brightness:** 0.4–1.3 mA (KT-0603G, 210–430 mcd at 5 mA, so plainly lit). On the analog rails that is a steady 0.4–0.5 mA load the LDOs do not notice.
- **Resistors** (all JLCPCB Basic): 10k on the jack, VIN, VDRV_REG and VDRV; 4.7k on +5V, ±6V5 and ±5VA; 2k on the 3.3 V rails.
- **Reading them:**

  | Jack green | Jack red | VIN green | Meaning |
  |---|---|---|---|
  | off | off | off | no adapter |
  | on | off | on | input normal |
  | off | on | off | adapter reversed (the eFuse blocks it) |
  | on | off | off or flickering | eFuse off: wrong adapter (above 13.2 V or below 8.6 V), or an overload (it retries every 0.54 s) |

  Downstream, a dark green LED means that rail is down, and a red one means it is reversed. Open the rail's jumper (solder wick) and measure both sides.

**Ground test points** for scope grounds: TP9509/TP9510 at the supply, TP9516 between the ribbon headers, TP9517/TP9518 beside the array, TP9519 beside the TX rows.

**First power-up:** the checklist is on the Power 2 sheet. The full procedure is in the power plan, section 7.

### 6.3 12 V input

- **At the jack:** an RC damper, R9562 (4.7 Ω 1206) in series with C9560 + C9562 (2 × 10 µF 50 V X7R 1210, about 14 µF at 12 V), absorbs the cable's ring at plug-in. Without damping the ring went above the eFuse's 13.2 V cut-off, which then stays off at 12.6 V because it releases only below about 12.2 V (11.8–12.7 V with the comparator's and the 1 % resistors' tolerances) (found by the whole-sheet plug-in simulation, 2026-12-09). Until 2026-12-24 a 100 µF 50 V electrolytic did this; the schematic review found that a reversed adapter puts −12 V across it, since it sits before the eFuse's reverse block. Ceramics have no polarity; 4.7 Ω matches the cable's ring impedance (√(1 µH / 100 nF) ≈ 3 Ω) and R·C ≈ 66 µs is well above the cable's L/R, so the ring is damped without overshoot. A series diode was considered and rejected: a precharged capacitor no longer damps a re-plug or a bouncing contact, and the jack would then ring to about 14.3 V for 3–5 µs, against the eFuse's 6 µs typical over-voltage delay. Keep the three parts beside the jack (back side, at the old electrolytic's place). Not yet simulated: the input benches must be re-run. At 12.6 V the eFuse's OVP pin (1.14 V) sits inside its comparator's hysteresis band (releases below 1.10 V, trips above 1.19 V): the chip starts, because the pin rises from 0 V with the input, but TI's model, started inside the band, comes up tripped or not at random. So the whole-sheet run starts the adapter at 11.8 V and raises it to 12.6 V (power plan section 5, 2026-12-13). The divider cannot put 12.6 V below the release level without letting the worst-case cut-off pass the LM2731's 14 V input maximum, so it is kept; the cost is that after a real over-voltage trip, an adapter above about 12.2 V (11.8–12.7 V with tolerances) keeps the board off until it is re-plugged. The first power-up plugs the adapter in ten times and checks that the board starts each time.
- **Path:** jack → **TPS26600 eFuse** → 2 A polyfuse (back-up) → filter (10 µF, 1 µH, 100 µF electrolytic whose ESR damps it; about 57 dB at 400 kHz) → VIN.
- **The eFuse:**
  - Survives about 55 V on its input: the OVP pin reaches its 5 V absolute maximum (to RTN) through the divider at
    55 V input (4 V recommended maximum at 44 V). Blocks reverse polarity down to −60 V.
  - On only between 8.6 V and 13.2 V (divider 100k / 5.6k / 10k + 510 Ω; over-voltage 12.9–13.5 V from the comparator's tolerance, 12.7–13.8 V with the 1 % resistors too: under the LM2731's 14 V input maximum, and 0.7 % above a 12.6 V adapter at the worst corner; the pin sits at 1.14 V at 12.6 V, 1.16 V at the worst corner, under the lowest trip level of 1.17 V).
  - Raises VIN at 2.5 V/ms (C9543 47 nF on dVdT, since 2026-12-24; was 22 nF, 5.3 V/ms). With the board's about 330 µF on VIN and VDRV, 5.3 V/ms drew about 1.75 A of inrush, inside the 1.58–1.89 A breaker band; 2.5 V/ms draws at most about 1.3 A. The ramp to 12 V takes about 5 ms; PGOOD follows 0.875 ms + 20 µs per nF of C9543 later.
  - Circuit breaker set at 1.74 A (R9525 = 6.8 kΩ; 1.58–1.89 A with tolerances, so a 16 % margin over the 1.36 A worst-case load and under the 2 A adapter; was 7.5 kΩ with 5 % margin, changed 2026-12-07 after the schematic review): it switches off about 4 ms after the current passes that; above about 3.3 A (fast trip) it first limits the current to 1.76 A at once. At start-up it limits to 1.76 A while raising VIN.
  - Blocks a reversed adapter.
- **After an overload it retries every 540 ms** (circuit breaker with auto-retry, MODE open; user decision 2026-12-04).
  - Simulated with a 1.3 s overload: restarts every 547 ms, 15 mA average from the adapter, 0.08 W in the eFuse.
  - Chosen over latch-off, which needs the TPS26601 (VQFN-24 only, $6.36): both are safe, but auto-retry recovers from a nuisance trip by itself and is easier to rework.
  - "Current limiting with latch" (402 kΩ MODE to RTN) is not used: it holds 1.77 A at a sagging VIN (down to 3.7 V), 6.1 W in the eFuse.
- **Only faults drawing more than 1.74 A (1.58–1.89 A) from VIN trip it** (a VIN or VDRV short); the other rails limit their own shorts.
- **D9533** (SMBJ24CA, bidirectional TVS, 600 W) across the jack: clamps ESD and surges to 38.9 V at 15.5 A, under the eFuse's 62 V rating. Bidirectional, so a reversed adapter does not forward-bias it (the eFuse blocks that); its 24 V stand-off keeps it off for any 12–24 V adapter (19 V laptop adapters included), which the eFuse's 13.2 V over-voltage cut-off then blocks. Place it by the jack.
- **D9514** (SS14) across the eFuse output absorbs the input inductor's negative kick when it switches off (datasheet 10.1). It sits close to U9508's OUT and GND pins.
- **EFUSE_RTN:** the eFuse's RTN pin, its pad and its support parts sit on their own net, not GND. The reverse-polarity block is between RTN and GND inside the chip, and tying them would disable it (datasheet 9.3.5.5). On the board: a small RTN copper island under U9508.
- **Test points:** adapter voltage TP9513, VIN TP9501, FLT TP9515 (low = fault), IMON TP9514 (1.17 V per A typical, 1.08–1.28), SHDN TP9520 (open = on, its internal pull-up holds it at 2.7 V; ground it to switch the whole board off while testing).
- **Long supply runs:** the switchers sit at the bottom edge, far from the ADCs, so VIN runs about 280 mm from the jack and +5V about 300 mm back up to the top LDOs. A 100 µF 50 V electrolytic sits at each far end (C9550 on VIN, C9551 on +5V); its ESR damps the feed inductance against the ceramic capacitors. Route both trunks 2 mm wide.
- **Snubbers:** unfitted RC snubbers (4.7 Ω + 470 pF, DNP) on SW_5V, SW_P, SW_N and SW_VDRV, fitted only if a measurement shows ringing. Fitted, the resistor burns C × V² × f (27 / 15 / 87 / 69 mW with 470 pF): R9529 and R9530 are 1206 (250 mW); R9528 and R9531 stay 0603 (100 mW; R9531's pads are already routed), so SW_VDRV gets 220 pF or less. How to size one: the first power-up plan, step 6.

### 6.4 The regulators

- **+5V, TPS54302 buck:** TI reference design at 400 kHz. L9501 10 µH (Isat 8.5 A, above the 6 A maximum switch limit). 75k/10k + 100 pF set 5.07 V; the EN divider 510k/100k keeps it off below about 7.3 V of VIN. 10 µF 50 V in; 3 × 22 µF out (the third holds a 1.5 A load step within 5 % with the ceramics at 60 % of their value, PSpice).
- **+3V3, TLV75733P:** stable with ceramics, 10 µF in and out.
- **VDRV, LM2731 boost** to 15.4 V (150k/13k, 180 pF):
  - **Switched on by the buck's output** (5V_REG through 51k, with 100k to GND: 3.4 V on SHDN), not by VIN. Fed from VIN, the boost ran from 1 V of VIN and drew full power while the eFuse was still starting, which tripped it (PSpice). The TX drivers' 5 V logic is therefore up before their supply.
  - 10 µH, SS14, 2 × 10 µF 50 V out.
  - Then **R9535**, 0.47 Ω metal-alloy 2512. A boost cannot limit an output short, and without R9535 the discharge drives VIN to −1.1 V (rating −0.3 V). With it, VIN stays above 0 V. Costs 0.11 V and 27 mW.
  - Then the shunt J9502, then 47 µF bulk.
  - **Over-voltage clamp** (schematic review, 2026-12-05): the LM2731 has no over-voltage protection. If R9517 (the top feedback resistor) or its joint opens, FB falls to GND, the boost runs at full duty, and VDRV climbs toward the 22 V switch rating, past the 20 V absolute maximum of all 32 gate drivers. A BZT52C16 Zener (D9530) with 1 kΩ (R9543) from VDRV_REG to FB then holds VDRV at about Vz + 1.2 V: 16–18 V across the Zener's tolerance (PSpice `vd_fbopen`, `vd_fbopen_hi`). In normal running the Zener sees 14.2 V, below its 15.3 V minimum, so it passes microamps at most. Cost: one Extended part.
- **+6V5, TPS61085 boost** at 650 kHz (away from the inverter's 1.4 MHz):
  - 63.4k/15k set 6.47 V; COMP 18k + 2.2 nF; soft start 100 nF.
  - L9502 10 µH (Isat 5 A); SS14; 2 × 10 µF out.
  - A short on +6V5 bypasses the switch through L9502 and D9504; then only the buck's current limit holds it (PSpice: within the parts' ratings).
- **−6V5, LMR33630B wired as an inverting buck-boost** (TI SNVA856):
  - Its GND, pad and VCC capacitor sit on −6V5_REG, and L9503 4.7 µH returns SW to GND.
  - 82k/15k set −6.47 V. The IC sees 11.5 V of its 36 V.
  - D9506 (SS54) stops −6V5 swinging positive at power-up.
  - A post filter (4.7 µH + 10 µF, damped by 1 Ω + 22 µF) removes its pulsed output ripple.
  - Accepted: L9503's 4.97 A saturation rating sits 2 % under the IC's highest current limit. That only matters in a short, where the IC's limit and hiccup still act.
  - On the board, its pad and the copper around it are −6V5_REG, not GND.
- **+5VA, LP38798:**
  - 47.5k/15k set 5.00 V.
  - EN is held at 3.2 V by a 100k/100k divider, so switching noise cannot toggle it.
  - 10 nF charge-pump capacitor; 10 µF in, 2 × 10 µF out.
  - 0.5 W in the LDO: thermal vias under its pad.
- **−5VA, TPS7A3301:** 715k/220k set −5.00 V; 10 nF feed-forward, 100 nF NR/SS, 22 µF out. The datasheet's soft start is 1.2 ms per nF of NR/SS: 120 ms with 100 nF (1 µF, used until 2026-12-24, gave 1.2 s). TI's PSpice model ramps about 40 times faster than that (99 % in 32 ms with 1 µF), so trust the datasheet and measure it at bring-up.
- **Rail clamps D9512/D9513** (SS54, on ±5VA after the jumpers):
  - The op-amps draw their current rail to rail, so while one rail is up and the other is not (start-up, power-down, an open jumper), they would pull the dead rail past GND. The clamps hold it within one Schottky drop of GND, inside the LDOs' ±0.3 V output rating.
  - SS54 rather than SS14: it drops about 0.15 V at 0.1 A instead of 0.3 V, which leaves margin.
  - Keep the clamps a few mm from the hot LDOs, so their leakage stays low.
- **+3V3A, TPS7A8400A:**
  - Pins tied for 0.8 + 1.6 + 0.8 + 0.1 = 3.3 V; SNS to OUT; 10 nF feed-forward; 1 µF NR/SS.
  - 47 µF + 10 µF + 10 µF out, TI's recommended set (C9540, C9541, C9558): about 35 µF remain after DC bias, over the 25 µF it needs for stability.
  - 0.8 W at the typical 0.45 A, 1.42 W at the 0.8 A worst case: thermal vias; junction about 86 °C at 25 °C ambient in the worst case.

## 7. Link to the FPGA board

### 7.1 Signals

- **Single-ended 3.3 V LVCMOS** over two 15 cm ribbons. That is the standard choice at 10–20 MHz, and the AXU3EGB's 3.3 V HD banks cannot drive LVDS anyway.
- **FPGA outputs at DRIVE 4, SLEW SLOW:** about 80 Ω, nearly matched to the ribbon. Clocks arrive at 3.32 V / −0.02 V with no termination parts ([sim/reports/clock_si_drive.md](sim/reports/clock_si_drive.md)).
- **GND** beside every clock conductor in the ribbon.

| Function | Pins |
|---|---|
| TX: 16 data, shift clock, latch, /OE, /SRCLR, TX_EN | 21 |
| ADC: 16 SDOUT, BCLK, FSYNC, SHDNZ, SCL, 4 SDA | 23 |
| MEMS mics: 4 data, 1 clock | 5 |
| Temperature sensors: TEMP_SDA, TEMP_ALERT | 2 |
| Board-to-board buffer enable ISO_OE_N | 1 |
| **Total** | **52**, plus GND on the other header pins and FPGA_3V3 on pins 39/40 |

### 7.2 Board-to-board buffers: either board can be powered first (decided 2026-12-04)

- **The buffers:** every line between the boards except the five clocks passes a buffer that is high-impedance when either board is unpowered.
  - 6 × SN74LVC8T245 for the data and control lines (VCC isolation, Ioff).
  - 3 × TCA9517A for the six I²C lines.
  - Sheets `iso8_tx` (under the group `isolation_tx`), `iso8_rx` and `i2c_iso` (under `isolation_rx`). On page 1 they form a wall between the headers and the rest of the panel, with the clocks passing through the gap between its two halves.
- **Power and enable:** the buffers' FPGA side runs from the AXU3EGB's own +3.3V (FPGA_3V3). Their enable, ISO_OE_N (J1 pin 4), has a 10 k pull-up, so they stay off while the FPGA configures. The panel side has 100 k pull-downs, so every line sits low while the buffers are off.
- **Series resistors**, found by simulation: the buffer's 8–15 Ω, sub-ns outputs rang to 6.6 V / −3.4 V without them.
  - **47 Ω** on the outputs to the 595s: 3.45 V / −0.15 V; 44 ns set-up, 46 ns hold.
  - **100 Ω** on the outputs to the ribbon: 3.30 V / 0.00 V; 19 ns left in the 54 ns ADC data window.
  - Simulations: [sim/reports/iso_sdout.md](sim/reports/iso_sdout.md), [iso_sdi.md](sim/reports/iso_sdi.md).
- **I²C:** rises in 344 ns on ADC_SCL (20 devices), so the bus runs at **100 kHz** ([iso_i2c.md](sim/reports/iso_i2c.md)).
  - The TCA9517A's panel side drives a "buffered low" of 0.45–0.6 V, and every panel device must pull below 0.45 V for the buffer to pass its low on. The TLV320ADC5140 and TMP1075 guarantee 0.4 V at 3 mA, and the 2.2 kΩ pull-ups draw 1.5 mA, so it passes with about 50 mV to spare. **Do not fit panel-side I²C pull-ups below 2.2 kΩ** (R9905–R9910).
  - The datasheet's application section shows VCCA below VCCB. Here both are 3.3 V from different regulators, so either can be a few tens of mV higher. The recommended operating conditions allow it; this is a known, accepted deviation (schematic review 2026-12-05).
- **What the buffers do not cover:** unpowered behaviour rests on the datasheets (IBIS models do not include it). Plugging or unplugging the ribbon with either board on is not allowed (user rule, 2026-12-04).

### 7.3 Header pinout

The AXU3EGB user manual Rev 1.0, Part 3.8, names the headers **J46** (banks 43/44) and **J45** (banks 45/46).
- **AXU3EGB header pins:** 1, 37, 38 GND; 2 +5V (not connected on our board); 39, 40 +3.3V (FPGA_3V3); 3–36 FPGA I/O.
- **J1 → J46:**
  - Signals: ISO_OE_N 4, TX_SDI0–15 on 5–20, TX_CLR_N 21, TX_OE_N 22, TX_EN_FPGA 24, MIC_DATA0 25, MIC_DATA2 27, MIC_DATA1 28, MIC_DATA3 30, **TX_SCK 32, MIC_CLK_IN 34, TX_LATCH 36**.
  - GND 1, 3, 23, 26, 29, 31, 33, 35, 37, 38.
- **J2 → J45:**
  - Signals: ADC_SHDNZ 5, ADC_SCL 7, ADC_SDA1 8, ADC_SDOUT1–16 on 9–24, ADC_SDA2–4 on 25–27, TEMP_SDA 28, TEMP_ALERT 29, **ADC_BCLK 32, ADC_FSYNC 34**.
  - GND 1, 3, 4, 6, 30, 31, 33, 35–38.
- **Clock shielding:** each clock conductor (32, 34, 36) has GND on both neighbours.
- **15 FPGA I/O pins are tied to our GND** as ribbon shields. **The FPGA must never drive them high.**
- Full pin table with FPGA balls, and every rule for the FPGA design: [docs/fpga_developer_notes.md](docs/fpga_developer_notes.md).

### 7.4 Bandwidth: no link is a bottleneck

| Link | Rate needed | Limit | Margin |
|---|---|---|---|
| ADC data, 16 TDM lines | 18.4 Mbit/s per line (BCLK 18.432 MHz), 295 Mbit/s in all | ADC BCLK ≤ 25 MHz | Round trip FPGA → clock buffer → ADC → board-to-board buffer → FPGA about 35 ns worst case: latch SDOUT one BCLK after launch (TX_EDGE = 1), 19 ns left. Zynq PL → DDR and gigabit Ethernet both carry 49 MB/s |
| ADC set-up, I²C | about 25 writes per ADC at boot | 100 kHz | broadcast configures all 16 in about 10 ms; never in the data path |
| TX frames, 16 lines | 4 bits per line every 0.4 µs (10 MHz) | 74HCT595 fmax 57 MHz; clock tree simulated at 20 MHz | 20 MHz would halve the step to 0.2 µs with no hardware change, but the falling-edge data launch then leaves about 19 ns of set-up against the 595's 24 ns at 125 °C: launch at a tuned phase and re-run `iso_sdi` first (open item 9) |
| MEMS mics, 4 PDM lines | 3.072–4.8 MHz, both edges | mic ultrasonic mode | trivial |

## 8. Schematic organisation

- **Project** `kicad/aesa.kicad_pro`.
  - The top sheet is a block diagram of the signal flow; click a block to open it.
  - Group sheets (`tx`, `array`, `adcs`, `mics`, `temps`, `clocks`, `isolation_tx`, `isolation_rx`) place the reused cells.
  - `power`, `power_analog` and `headers` sit directly under the top.
- **One sheet per repeated block, instantiated N times** (user rule, 2026-10-20), so there is one sheet to change. Inter-sheet nets are global labels; there is one GND net.
- **Scripts:**
  - `channel` is drawn with the KiCad MCP server.
  - Every other cell sheet comes from `scripts/build_cells.py`.
  - The ADC and buffer sheets (`adc`, `iso8_tx`, `iso8_rx`, `i2c_iso`) are drawn with wires (2026-12-24, schematic review): every pin reaches its part by a wire, and each decoupling capacitor is drawn on its own supply pin's wire. Labels remain only at the sheet ports, on supplies and as names of nets the board refers to (INP1–4, INM1–4, VREF, AREG, DREG; BO1–8, AO1–8). The redraw left the netlist unchanged, net names included.
  - Every part with a maker's part number carries a hidden MPN field beside its LCSC field (2026-12-25; `scripts/mpn.json`, written by `bom.py`); test points and solder jumpers, bare copper, have none. The sheets pass kicad-mcp-pro's visual check but for one false alarm (`docs/review_tools.md`): no text or symbol sits on another part, and the indicator LEDs' arrows clear their wires and GND symbols. Neither change touched the netlist.
  - The top sheet, group sheets and references come from `scripts/gen_top.py`, which also writes the PDF.
- **Every page is A3.** The power supply fills two sheets in boxed sections: Power 1 has 1 12 V input, 2 +5V, 3 +3V3, 4 VDRV, 5 3V3_MIC; Power 2 has 6 ±6V5, 7 ±5VA, 8 +3V3A, plus the bring-up checklist. Notes name parts by their printed references.

| Sheet | Instances | Contents |
|---|---|---|
| `channel` | 64 (CH01–CH64) | One transceiver channel (section 5.2). Ports DRV_OUT, RX_OUT |
| `adc` | 16 (ADC01–16) | TLV320ADC5140 (project symbol from `scripts/make_symbols.py`), 2k/1k dividers, 33 Ω on SDOUT, decoupling per datasheet Figure 172. Port INm feeds ADC channel 5−m (the order the lanes reach the pins without crossing), so TDM channel c carries element 4(k−1)+5−c |
| `tx_group` | 16 (TXG01–16) | 74HCT595 + 2 × UCC27524, elements 4k−3 … 4k on DRV1–4 in order |
| `en_buf` | 4 (TXEN1–4) | 74AHCT1G125: TX_EN_FPGA → TX_ENj (8 drivers each) |
| `clk_buf` | 10 (CLKB1–10) | 74LVC2G17, 47 Ω per output, 100 k pull-down on the input |
| `mic` | 8 (MIC1–8) | SPH0641LU4H-1, 100 nF C0G, 33 Ω on DATA |
| `temp` | 4 (TEMP1–4) | TMP1075 + 100 nF, addresses 0x48–0x4B |
| `iso8_tx` | 3 (ISO1–3) | SN74LVC8T245 to the panel, 47 Ω on its outputs |
| `iso8_rx` | 3 (ISO4–6) | SN74LVC8T245 to the FPGA, 100 Ω on its outputs |
| `i2c_iso` | 3 (I2CB1–3) | TCA9517A, 2 I²C lines each, 2.2 k pull-ups on the FPGA side |
| `headers` | 1 | J1/J2 2×20 IDC headers, idle pulls (TX off, ADC_SHDNZ low), 2.2 k I²C pull-ups, ISO_OE_N pull-up, FPGA_3V3 jumper, test point and indicator; J9905 (not fitted) 1×4 header for an off-board air-temperature sensor on the TEMP I²C bus |
| `power`, `power_analog` | 1 each | Section 6 |

- **References:**

  | Block | References |
  |---|---|
  | Channel n | R n01… |
  | ADC k | U(70+k)01… |
  | TX group k | 1(00+k)xx |
  | TX enable buffers | 121xx |
  | Clock buffers | 131xx–140xx |
  | Mics | 141xx–148xx |
  | Temperature sensors | 151xx–154xx |
  | Board-to-board buffers | 161xx–166xx |
  | I²C buffers | 171xx–173xx |
  | Power (both sheets) | 95xx |
  | Headers | 99xx |

- **Library deviations:**
  - The TLV320ADC5140 symbol is in the project library `kicad/aesa.kicad_sym`.
  - The 74HCT595D and 74AHCT1G125 use their base symbols (74HC595, 74LVC1G125; same pinout), because the MCP loader breaks on `extends`.

## 9. Board layout

### 9.1 Floorplan

- **Board:** 192 × 335 mm, 4 layers, JLCPCB JLC04161H-7628 (1.6 mm), ENIG.
  - Layers: F.Cu front, In1 and In2 solid GND planes, B.Cu back.
  - 3 mm 45° bevel on every corner. Parts at least 3 mm from the edge (the jack flush on purpose), copper at least 0.5 mm.
- **Two solid GND planes** shield the 15 V drive traces on the back from the receive traces on the front. There is one GND net, partitioned by placement only (TI SLYT512).
  - The planes join SMD pads solidly and through-hole pads with thermal reliefs, so hand-soldered parts can be soldered.
- **Element pitch 20 mm:**
  - The front ends fill about 45 % of each cell's back.
  - That leaves a 2.5 mm soldering keep-out around every transducer pad, room for probes, and distance between channels.
  - Trade-off: about 17 % more board area and a longer waveguide.
- **All cables leave the top edge:**
  - The two ribbon headers sit side by side in the middle.
  - The jack, eFuse and polyfuse are at the top of the left edge, beside the buffer strip.
  - The quiet +3V3A and +3V3 LDOs are top right, next to the ADCs.
- **Top to bottom:**
  1. Ribbon headers and their pulls, the FPGA_3V3 indicator.
  2. **The board-to-board buffer strip** (2026-12-05): ISO1–3, ISO6, I2CB1–3, ISO4–5 in one row of 15 × 17.5 mm and 11 × 9 mm blocks (`ISO_ROW` in `scripts/place.py`), so the FPGA-side lines stay a few mm long.
  3. The 6 ADC and mic clock buffers (the 5 FPGA clocks cross the strip to reach them).
  4. 16 ADC blocks in 2 rows.
  5. The array, each channel block behind its element.
  6. 16 TX groups in 2 rows, with the 4 TX clock buffers under them.
  7. The switching regulators and ±5VA LDOs, as far as possible from the ADCs.
  - The 4 enable buffers sit in the left margin. 4 mics run down each side, with the mic bus headers between their pairs. 4 temperature sensors (TEMP1 buck, TEMP2 boost, TEMP3 +3V3A LDO, TEMP4 array). There are 6 M3 holes and 3 fiducials.
- **Channels are numbered down the columns** (CH n: column (n−1)//8, row (n−1)%8). **This is the element map the firmware must use.**
  - TX group k and ADC k sit directly below and above the column of CH 4k−3 … 4k, so every DRV and RX run is a straight vertical line.
  - On F.Cu each column has a DRV lane on its left and an RX lane on its right, about 10 mm apart over the plane (about −56 dB of crosstalk).
- **Blocks** (user rule): one layout per schematic block, copied to every instance and grouped (CH01–CH64, ADC01–16, TXG01–16, CLKB1–10, TXEN1–4, MIC1–8, TEMP1–4, ISO1–6, I2CB1–3, Headers, and the power sections PWR1–PWR8).
- **Silkscreen:**
  - References only on connectors, jumpers, LEDs, holes and fiducials; test points show their rail name. Values hidden.
  - The front carries the board name, revision and safety notes (12 V only, protection limits, TX shunt).
  - The JLCPCB order number goes bottom right.

### 9.2 Rules

- **Net classes:**

  | Class | Width / clearance | Nets |
  |---|---|---|
  | HighCurrent | 1.0 mm | VIN, VIN_JACK, VIN_PROT, +5V, 5V_REG, SW_5V |
  | Power | 0.5 mm | other rails, `*_REG`, switch nodes |
  | Drive | 0.35 / 0.3 mm | DRV, XD |
  | Analog | 0.25 / 0.25 mm | RX |
  | Clock | 0.2 / 0.2 mm | clocks |
  | Default | 0.2 / 0.15 mm | everything else |

  Feedback, enable and soft-start nodes stay in Default on purpose: thin, short and away from switch nodes.
- **Custom DRC** (`kicad/aesa.kicad_dru`):
  - TX drive at least 1 mm from receive nets.
  - Switch nodes at least 2 mm from receive nets.
  - Clocks at least 0.4 mm and receive tracks at least 0.5 mm from other signals.
  - JLCPCB limits: vias 0.3 mm drill / 0.6 mm pad, track 0.127 mm minimum.
- **Stray capacitance from any DRV trace into another channel's LIM node: below about 1.3 pF** (then it couples less
  than the waveguide's crosstalk 3 pitches away, minus 10 dB; `sim/reports/leak_budget.md`). Each channel's DRV
  and LIM sit in its own block, so this matters where channels meet and where DRV tracks pass another channel.
- **Routing plan and EMI checklist:** [docs/routing_and_emi.md](docs/routing_and_emi.md).

### 9.3 Test and repair access

- **Rails:** every rail has a test point, an isolation jumper and an indicator (section 6.2).
- **Receivers:** every channel has a 1.0 mm test pad on RX_OUT after its 100 Ω (TP101–TP6401), so a probe never loads the op-amp.
- **TX drive:** each element's drive can be probed on its transducer pad on the front.
- **FPGA lines:** every one can be probed on the header pins on the back.
- **Assembly drawing** [docs/assembly/aesa_assembly.pdf](docs/assembly/aesa_assembly.pdf): every reference, front and back, for finding a part during repair.
- **Clocks and control lines:** 30 test pads TP9902–TP9931 (1.0 mm, back) on the panel side of the board-to-board buffers, each at the far end of its net: ADC_BCLK_A–D, ADC_FSYNC_A–D, TX_SCK_A–D, TX_LATCH_A–D (series-terminated clocks are clean only there), ADC_SCL, ADC_SDA1–4, TEMP_SDA, TEMP_ALERT, TX_EN1–4, TX_OE_N, TX_CLR_N, ADC_SHDNZ. The mic clocks and data are on the J9903/J9904 holes. Scope ground: the nearest GND via. Where a pad had no room for its net name on the silkscreen, the assembly drawing names it.
- **3D models:** every part has one. Project models are in `kicad/aesa.3dshapes` (`scripts/make_3d.py`).

### 9.4 How it is routed (user, 2026-11-04)

1. Every block and power section is routed and passes, by the user (in KiCad) or by Claude (`scripts/route_block.py`, scripted tracks).
2. Claude checks it (`scripts/block_check.py --only=NAME`, plus a review against the datasheet's layout guidance).
3. The block is copied to its other instances (`scripts/copy_block.py`).
4. The connections between blocks are routed last.

- No whole-board autorouting: it gave poor results for its cost.
- `place.py --keep` keeps hand placement and copper over a rebuild.

## 10. Heat, enclosure, safety

- **Heat** (worst case, all 64 elements in CW): about 8.5 W in total, 6.5 W in normal pulse-echo use.
  - Hottest parts: +3V3A LDO 0.8 W (1.42 W worst case), +5V buck 0.7 W, VDRV boost 0.7 W (CW only), ±6V5 converters and ±5VA LDOs 0.3–0.5 W each.
  - QFN parts with thermal vias run at 60–70 °C at 25 °C ambient.
  - **The two SOT-23 switchers (TPS54302, LM2731) pass 125 °C at worst-case load on the board as drawn.** They need copper (open item 2; the copper they need is in [docs/power_budget.md](docs/power_budget.md)).
  - No heatsinks: the inner GND planes spread the heat. If one is ever added, put it only on an LDO, never on a switch node.
- **Enclosure (3D-printed):**
  - PETG or ASA, not PLA (PLA softens near 60 °C).
  - Vent slots at most 5 mm wide (mice get through 6–7 mm).
  - Nothing solid in front of the transducers: plastic reflects 40 kHz almost completely. The front is the waveguide or a grille with large open area.
  - Run the cables inside printed conduits.
- **Animals:** mice, pet rodents, cats and dogs hear 40 kHz, so active pings are audible to them.
  - Mouse calls (50–80 kHz) are outside the transducers' band but inside the MEMS mics', so passive listening needs no transmission.
  - Active sonar finds mice at 1–2 m; mount the panel low, looking along the floor.
- **Sound level:** one element gives 100 dB SPL at 30 cm, and 64 elements focused add up to 36 dB. That is above the ~110 dB occupational limits for airborne ultrasound.
  - The firmware must limit transmit power (elements, duty, VDRV) for home use, and never focus on people or pets at short range.

## 11. Open items

| # | Item | Blocks |
|---|---|---|
| 1 | Route the buffer strip (ISO1–6, I2CB1–3) and the header-to-strip and strip-to-panel connections; only the 5 FPGA clocks cross the strip, about 20 mm longer than before. Also route the 2026-12-08/09 additions (36 parts, placed): the 30 test pads, D9533 and the jack damper (R9562, C9560, C9562, placed on the back side) by the jack, TP9520, and R9914 / R9915 / U9901 by J9905 | inter-block routing |
| 2 | **Copper for the two SOT-23 switchers** (TPS54302, LM2731), which pass 125 °C at worst-case load as drawn | power routing |
| 3 | Route the new power parts and redo the copper of the LDO sections 7 and 8 | power routing |
| 4 | Ribbon cables (checked 2026-12-05): both ends are keyed box headers numbered alike, so two standard straight-through 40-way IDC ribbons, at most 15 cm, need no twist or crossing ([docs/fpga_developer_notes.md](docs/fpga_developer_notes.md) section 2). Left: compare with the silkscreen of the board in hand | — Mounting (2026-12-07): with the AXU3EGB behind the panel, its components facing away and both header edges at the top, pin 1 points the same way at both ends, so each ribbon arches over the top edge with no twist (about 6–8 cm). Facing the panel, each ribbon needs a harmless half-twist. Back silkscreen beside each header names its AXU3EGB header (J46 TX, J45 ADCs). J46 is the AXU3EGB's left header seen from its component side (schematic J15), J45 the right (J16), so in the twist-free mounting the two ribbons cross once, harmlessly; facing the panel they run parallel with a half-twist each. Swapping our two headers would give both, but means moving them and mirroring the buffer strip under them: not worth it for a cosmetic gain (2026-12-07) |
| 5 | After routing: re-run the board-to-board simulations with the real trace lengths (now estimates: 200 mm ADC to buffer, 250 mm buffer to the farthest 595) | — |
| 6 | **Done 2026-12-13:** the user's placement of the power parts since commit `52e66ec` (buck at the bottom left, power row and TX clock buffers shifted) is kept and recorded in section 12 | — |
| 7 | Firmware rules, all in [docs/fpga_developer_notes.md](docs/fpga_developer_notes.md): never drive the 15 grounded header pins high; I²C at 100 kHz; never plug the ribbon with either board on | — |
| 8 | **Start the FPGA design** (literature review 2026-12-07: the published systems are as much processing as hardware). Bring-up first: I²C set-up of the ADCs and sensors, capture of the 16 ADC data lines, the TX shift-register sequencer, raw data to a PC. Then both imaging modes (one ping with receive beamforming in all directions; line-by-line transmit-and-receive beamforming), the transmit waveform options (burst, tapered square chirp, Barker-13) with a matched filter (section 5.3), blind-zone removal by subtracting an empty-scene frame, digital gain over time, per-element delay and duty-cycle calibration. A Vivado project with the header pins assigned would also confirm the I/O settings and the ADC data timing (not needed before ordering: a timing problem is fixed inside the FPGA). **Reference model and test data: `sim/imaging.py`** (`sim/reports/imaging.md`: both modes find targets within 0.5° and 1 cm; one ping 26 frames/s, line by line 4.6 s per slice but sharper; split-mode rules in `sim/reports/leak_budget.md`) | FPGA |
| 9 | **Exact 40.0 kHz transmit:** at 0.4 µs steps a fixed period is 39.68 or 40.32 kHz; alternate 62- and 63-step periods, or move TX_SCK to 20 MHz after re-checking the set-up time ([docs/fpga_developer_notes.md](docs/fpga_developer_notes.md) section 6). **Simulated 2026-12-07 (`sim/reports/tx_freq.md`): alternation gives the full output of an ideal drive; use it** | FPGA |
| 10 | **Calibration plan and test set-up:** every published array needed per-element calibration. Minimum: one reference source straight ahead. Better: a pan-tilt mount, a spare CUSP-TR80 as reference transmitter, a 40 kHz-capable measurement mic, 100 mm steel spheres as targets, a large room or outdoors with time gating. Record the temperature with each calibration | test |
| 11 | **Pre-select the transducers:** buy about 10 % spares, measure each one's resonance and sensitivity, fit the best-matched 64, pin 1 ("+") the same way on every one (Allevato recommends pre-selection plus calibration) | assembly |
| 12 | **First board: measure the round-trip echo against transmit frequency.** A piezo that both transmits and receives has its receive peak above its transmit peak (3 kHz on Darmstadt's MA40S4S). The CUSP-TR80 datasheet shows 39.9 kHz transmit and 39.8 kHz receive, under unstated loading; our receiver loads it almost open-circuit. If the peaks are apart, transmit between them (firmware) | test |
| 13 | **Waveguide:** each duct's inlet perpendicular to the duct's centre line (Rutsch: otherwise higher modes). Our ducts are 96–133 mm; Rutsch's 80 → 28 mm shortening gave +5 dB and a 57 % smaller blind zone, so measure our blind zone rather than trust the estimate. Optional: a hydrophobic fabric over the outlets (IPx7, no effect on steering) | waveguide |
| 14 | **Air temperature** (speed of sound, steering, duct calibration): the four TMP1075 measure the board, not the air. **Done 2026-12-07:** J9905 (not fitted, right board edge) takes an off-board sensor module in free air (e.g. SHT4x, I²C 0x44) on the TEMP bus, pins GND, 3V3, SDA, SCL (Qwiic order). The cable lands on the ADCs' I²C bus, so R9914 / R9915 (33 Ω in series; 100 Ω until 2026-12-24, which with the 1.5 mA pull-up current left too little of the TCA9517A's 0.45 V buffered-low input margin) and U9901 (TPD2E2U06, two-line ESD clamp, 1.5 pF) sit at the connector (2026-12-08). Without it, estimate the speed of sound from a reflector at a known distance | firmware |

## 12. Decisions

| Decision | Date | Where |
|---|---|---|
| Discrete front end, crossed-diode T/R switch | 2026-10-19 | 5.2 |
| One 4-layer board | 2026-10-20 | 3 |
| One sheet per repeated block | 2026-10-20 | 8 |
| 16 × 74HCT595 TX streaming at 10 MHz | 2026-10-20 | 5.3 |
| CUSP-TR80 transducer, 20 mm pitch | 2026-10-23 | 5.1, 9.1 |
| 16 × TLV320ADC5140 at 192 kSPS | 2026-10-23 | 5.4 |
| ENIG finish | 2026-10-24 | 9.1 |
| All power ICs TI, simulated in PSpice for TI | 2026-11-28 | 6 |
| Regulated 12 V 2 A adapter | 2026-11-29 | 6.1 |
| eFuse auto-retry | 2026-12-04 | 6.3 |
| Board-to-board buffers (power either board first) | 2026-12-04 | 7.2 |
| Indicator on every power line, green + red, fault-proof | 2026-12-05 | 6.2 |
| VDRV over-voltage clamp (Zener into FB) | 2026-12-05 | 6.4 |
| Waveguide: frame to the six existing M3 holes, located by its sockets on the cans, outline on the front silkscreen; unequal ducts (option B) | 2026-12-05 | [docs/waveguide.md](docs/waveguide.md) 4.3, 9 |
| Mic bus headers J9903/J9904, not fitted | 2026-12-05 | 5.5 |
| Board-to-board buffers in one strip under the ribbon headers; board grows 20 mm to 192 × 335 mm | 2026-12-05 | 9 |
| Schematic review fixes: TX_OE_N pull-up to +5V; eFuse over-voltage 13.2 V (R9561 510 Ω in series with R9524, Basic parts); third +3V3A output capacitor; 10 µF on FPGA_3V3; transducers marked hand-soldered instead of DNP; J9502 shunt on the BOM. VDRV clamp kept, checked at bring-up; clock buffers TI SN74LVC2G34DCKR (C14461) | 2026-12-06 | 5.3, 6, 7.2 |
| Pre-layout checklist additions: 30 test pads on the panel-side clocks, I²C and control lines (far end of each net); 100 Ω + TPD2E2U06 ESD clamp on the off-board air-sensor I²C header J9905; SMBJ24CA bidirectional TVS on the 12 V jack; test point TP9520 on the eFuse's SHDN | 2026-12-08 | 6.3, 9.3, 11 |
| Power-part placement as moved by the user since `52e66ec` kept (buck at the bottom left, power row and TX clock buffers shifted): the board file is the record; `place.py --keep` and `copy_block.py` leave it in place | 2026-12-13 | 9 |
| C9560, 100 µF electrolytic across the jack: damps the plug-in ring that tripped the eFuse's over-voltage cut-off and kept the board off at 12.6 V (replaced 2026-12-24, next row) | 2026-12-09 | 6.3 |
| Schematic review (external, 2026-12-24): jack damper R9562 4.7 Ω + C9560/C9562 2 × 10 µF 50 V ceramic instead of the electrolytic (a reversed adapter reverse-biased it; series diode rejected, section 6.3); eFuse dVdT C9543 47 nF (2.5 V/ms, inrush ≤ 1.3 A); −5VA NR/SS C9528 100 nF (120 ms); R9914/R9915 33 Ω; clock buffers 74LVC2G17 (Schmitt inputs, C50714); channel op-amp decoupling C101/C102 1 µF (64 µF along each ±5VA rail); +5V budget 1.9 A worst case. PSpice benches now carry the other sheets' decoupling. Sims affected are listed in section 1, not yet re-run. Not adopted: series resistors in the ribbon's shield pins (the FPGA drives them low instead) and a +3V3A power-good line to the FPGA (user, 2026-12-24: the FPGA waits 0.5 s after the panel answers on I²C, and an eFuse trip shows as I²C silence). The ADC and buffer sheets were redrawn with wires, decoupling at the pins (same netlist) | 2026-12-24 | 5.2, 5.6, 6.3, 6.4, 8 |

## 13. References

More background, the waveguide papers and a primer on λ/2: [docs/literature/README.md](docs/literature/README.md).

1. Allevato, Kupnik et al. (TU Darmstadt), *Real-Time 3-D Imaging Using an Air-Coupled Ultrasonic Phased-Array*, IEEE TUFFC: 8×8 transceivers at 40 kHz, waveguide to λ/2, Zynq-7010, ±80° field of view, 0.5–3 m, 29 frames/s. [PubMed](https://pubmed.ncbi.nlm.nih.gov/32746193/), [IEEE](https://ieeexplore.ieee.org/iel7/58/9363464/09126862.pdf). Companion imaging paper: [d-nb.info PDF](https://d-nb.info/1214848524/34). **The closest published match to this design.**
2. eRTIS (University of Antwerp): 1 transmitter + 32 SPH0641LU4H-1 MEMS mics, broadband FM sweep, 3D in-air sonar. [arXiv](https://arxiv.org/pdf/2308.05504)
3. HiRIS: 1024-channel MEMS microphone array for in-air imaging. [arXiv](https://arxiv.org/html/2402.13110v1)
4. dylanmsu/Ultrasonic_Phased_Array: open-source Zynq transmit phased array (a 7-bit phase per transducer). Reusable TX logic. [GitHub](https://github.com/dylanmsu/Ultrasonic_Phased_Array)
5. SonicSurface (16×16 TX array, FPGA) and Ultraino (64 channels, Arduino Mega): open transmit-only levitation arrays. [SonicSurface](https://www.instructables.com/SonicSurface-Phased-array-for-Levitation-Mid-air-T/), [Ultraino paper](https://doi.org/10.1109/tuffc.2017.2769399)
