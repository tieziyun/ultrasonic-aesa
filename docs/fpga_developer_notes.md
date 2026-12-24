# FPGA developer notes

Written for: whoever writes the FPGA design (ALINX AXU3EGB, Zynq UltraScale+) that drives this panel. Everything
the FPGA side must do or must never do, collected from the schematic, the datasheets and the simulations. Each
point says where it comes from. **Add to this file whenever a design choice puts a rule on the FPGA side.**

Started 2026-12-04.

## 1. Must never

1. **Never drive the 15 grounded header pins high.** On the AXU3EGB, header pins 3–36 are all FPGA I/O. Our board
   ties 7 of them on J1 and 8 on J2 to its ground, as shields between ribbon conductors (marked **GND** in the pin
   tables, section 10). Driving one high shorts that FPGA output to ground. **Drive all 15 low** (an output fixed
   at 0, LVCMOS33, in the top level from the first design on): that makes each one a real ground return at the FPGA
   end too, and the clock and board-to-board signal-quality simulations (`clock_si`, `clock_si_drive`, `iso_sdout`,
   `iso_sdi`) model every shield conductor as ground at both ends. Left as unused pins (Vivado's weak pull-down)
   they return almost nothing at the FPGA end, and the ribbon's ringing and crosstalk are then worse than simulated.
   During configuration they are not driven; if PUDC_B enables the configuration pull-ups, each pull-up feeds our
   ground a fraction of a milliamp, which is harmless. Series resistors in these lines (suggested by the review)
   were not added: they would spoil the return they are there for. *Source: `scripts/pinmap.py`; AXU3EGB user
   manual Rev 1.0, Part 3.8; schematic review 2026-12-24.*
2. **Never plug or unplug the ribbon cables while either board is powered.** Contacts mate in no fixed order.
   *User rule, 2026-12-04.*
3. **Never power up the MEMS mics' clock straight into ultrasonic mode.** Start MIC_CLK_IN at 1.024–2.475 MHz
   (standard mode), then raise it to 3.072–4.8 MHz (ultrasonic mode, needed for 40 kHz). Mode change takes up to
   10 ms. *Source: SPH0641LU4H-1 datasheet ("Do not power up into ultrasonic mode").*
   This also covers the panel powering up **after** the FPGA (allowed) and an eFuse auto-retry: the mic clock
   buffers and the mics both run from +3V3, so a running MIC_CLK_IN reaches the mics the moment they get power.
   Hold MIC_CLK_IN low (or at 1.024–2.475 MHz) until the panel answers on I²C. *Source: schematic review
   2026-12-07 (CLKB9/CLKB10 on +3V3; 3V3_MIC = +3V3 through FB9501).*
4. **Never release ADC_SHDNZ before the panel's supplies have settled.** The panel answers on I²C (the TMP1075s,
   on +3V3) long before its analog rails are up: −5VA ramps for about 120 ms (TPS7A3301 soft start, 1.2 ms per nF
   of its 100 nF NR/SS capacitor) and +3V3A for about 130 ms (PSpice). **Wait at least 0.5 s after the panel first
   answers on I²C** (also after every eFuse auto-retry: a panel that stopped answering and answers again has just
   restarted). *Source: TLV320ADC5140 datasheet, power-up sequence; TPS7A33 datasheet (soft start);
   `sim/reports/pwr_ldo3v3a.md`; schematic review 2026-12-24.*

## 2. Power and the two boards

- **Either board can be powered first, or alone** (board-to-board buffers, added 2026-12-04). Every line between
  the boards except the five clocks passes a buffer that is high-impedance whenever either board is unpowered:
  6 × SN74LVC8T245 for the data and control lines, 3 × TCA9517A for the six I²C lines (sheets `isolation_tx` and `isolation_rx`). The
  clocks go to 74LVC2G17 buffers (Schmitt-trigger inputs), which tolerate inputs while unpowered and are pulled down.
- The buffers' FPGA side is powered from the AXU3EGB's own **+3.3V on header pins 39/40** (net FPGA_3V3 on our
  board, a few mA). LED D9901 (green) on our board lights when it is present.
- **ISO_OE_N (J1 pin 4) enables the buffers.** It has a 10 k pull-up to FPGA_3V3, so the buffers stay off while the
  FPGA configures. Drive it **low** once the design is running; drive it high (or let it float) to cut the panel off.
- **While the panel is off, the FPGA's inputs from it float** (the buffers are high-impedance): ADC_SDOUT1–16,
  MIC_DATA0–3, TEMP_ALERT. Enable weak pull-downs on those pins.
- **The panel can drop out and come back on its own.** Its input eFuse is a circuit breaker with auto-retry: after
  an overload above about 1.74 A (1.58–1.89 A) it switches off and retries every 540 ms (user decision 2026-12-04, simulated in
  `sim/reports/pwr_input.md`). Treat a panel that stops answering on I²C as powered down: TX off, **stop MIC_CLK_IN, ADC_BCLK and
  ADC_FSYNC**, and re-run the whole bring-up (section 3) when it answers again, starting the mic clock in standard
  mode, since the ADCs lose their configuration and the mics must not power up into ultrasonic mode.
- Header pin 2 (+5V) of the AXU3EGB is not connected on our board. Pins 1, 37, 38 are GND.
- **Cables: two standard 40-way IDC ribbons, straight through (pin n to pin n), at most 15 cm.** Both ends are
  keyed box headers (the AXU3EGB's are BH2x20P, ours XDFH-0254-2×20P), so a socket fits only the right way
  round. Both sockets crimped on the same face of the cable, red stripe at pin 1; no crossed (pin 1 ↔ 2) cable.
  Folding or half-twisting the flat cable to suit the boards' positions changes nothing electrically. Twist-free
  mounting: the AXU3EGB behind the panel, components facing away from it, both header edges at the top (both boards'
  headers have pin 1 at the left end seen from their component side): each ribbon then arches over the top edge,
  about 6–8 cm. The panel's back silkscreen names the AXU3EGB header each ribbon goes to. Seen from the AXU3EGB's
  component side, **J46 is the left header (schematic J15) and J45 the right one (J16)** (user, from the board
  drawing, 2026-12-07). Seen from behind, the panel's J9901 (TX → J46) is on the right, so in this mounting the two
  ribbons cross once, one over the other: harmless. Mounting the AXU3EGB facing the panel instead makes them run
  parallel, each with a half-twist. The timing and signal
  simulations assume 15 cm. Our J9901 goes to the AXU3EGB's J46 (its schematic calls it J15: EX_IO1, banks
  43/44), J9902 to J45 (schematic J16: EX_IO2, banks 45/46). *Source: AXU3EGB user manual Rev 1.0 Part 3.8;
  AXU3EGB schematic Rev 1.0 page 18.*

## 3. Bring-up order

1. **Reset state, first thing in the design:** ISO_OE_N = 1 (buffers off), TX_EN_FPGA = 0, TX_OE_N = 1,
   TX_CLR_N = 0, ADC_SHDNZ = 0, all clocks low. Behind the buffers the panel holds the same states with its own
   resistors whenever the buffers are off (10 k: TX_EN_FPGA and TX_CLR_N to GND, TX_OE_N to +5V (the 595s' own supply, so their outputs are off from the
   moment they have power), ADC_SHDNZ to GND;
   100 k pull-downs on every panel-side buffer pin and on the clocks).
2. **During FPGA configuration** ISO_OE_N is held high by its pull-up, so no FPGA pin state reaches the panel's
   control lines; only the clocks are direct. They are pulled down by 50–100 kΩ on our side (100 k in each clock buffer they enter), but if the AXU3EGB holds
   PUDC_B low, its configuration pull-ups (stronger) win and the five clocks sit **high** until the design starts.
   That is static and harmless (nothing is latched while TX_OE_N and ISO_OE_N are high), but do not read a high
   clock during configuration as a fault. *Source: schematic review 2026-12-06; UltraScale+ PUDC_B behaviour.*
3. Drive ISO_OE_N = 0. Wait until the panel answers on I²C (it is powered), **wait 0.5 s more** (its analog rails,
   section 1 rule 4), then raise **ADC_SHDNZ** and configure the 16 ADCs (section 5), then start BCLK and FSYNC.
4. Configure the four temperature sensors and write their alert limit (section 7).
5. TX: TX_CLR_N = 1, shift an all-zero frame into all 16 595s, latch it, then TX_OE_N = 0, then TX_EN_FPGA = 1.

## 4. I/O settings

- All four banks on the headers (43–46) run at **3.3 V**: use **LVCMOS33**. *Source: AXU3EGB manual ("the IO level
  standard of BANK43~46 is 3.3V").*
- Every output to the ribbon: **DRIVE 4, SLEW SLOW**. That roughly matches the 100 Ω ribbon, so clocks arrive at
  3.32 V / −0.02 V with no termination parts. At DRIVE 8 they overshoot to 3.7 V and dip to −0.42 V, near the
  buffers' −0.5 V limit, so do not use DRIVE 8: the board has no termination parts for it.
  *Source: `sim/reports/clock_si_drive.md`.*
- Odd header pins are the N side, even pins the P side of a pair. All signals are single-ended.
- **Timing through the buffers** (datasheet maximums, 3.3 V both sides): SN74LVC8T245 6.3 ns to the panel,
  6.1 ns to the FPGA, plus its 47 Ω / 100 Ω series resistor; TCA9517A about 100–200 ns (irrelevant at 100 kHz).
  The clocks are not buffered this way: 74LVC2G17, 2.2–5.4 ns (3.3 V, −40 to 85 °C; 5.9 ns up to 125 °C). Signal quality simulated: `sim/reports/iso_sdout.md`,
  `iso_sdi.md`, `iso_i2c.md`.

## 5. ADCs (16 × TLV320ADC5140)

- **TDM, ADC as slave:** the FPGA makes **BCLK 18.432 MHz** and **FSYNC 192 kHz** (one each, fanned out on the panel
  to four groups A–D). All 64 channels sample at the same instant.
- **GPIO1 is not connected** on any ADC (pin 22). Its default (GPIO1_CFG = 2, interrupt output, open drain) is fine; never configure it as an input (it would float). *Source: schematic review 2026-12-08; TLV320ADC5140 datasheet, P0_R33.*
- **Debug access:** every clock, I²C and control line on the panel side of the buffers has a test pad at the far end of its net (TP9902–TP9931, DESIGN_BRIEF 9.3): scope BCLK/FSYNC there, not at the clock buffer, where the series termination shows a half-height step.
- **Data:** ADC k (1–16) sends on **ADC_SDOUTk**: 4 slots × 24 bits per frame. Set TX_EDGE = 1; the FPGA latches
  SDOUT one BCLK after the ADC launches it.
- **SDOUT timing budget** (worst case, from the FPGA's BCLK pin back to its SDOUT pin, `sim/reports/iso_sdout.md`):
  ribbon and AXU3EGB trace 1.1 ns + clock buffer 5.4 ns + board 1 ns + ADC BCLK-to-SDOUT 18 ns + ADC to buffer 1.5 ns
  + board-to-board buffer 6.1 ns + simulated flight through its 100 Ω, our trace and the ribbon (slow corner) ≈ **36 ns**,
  against one BCLK period of 54.25 ns: about **18 ns** left for the FPGA's own input delay and setup. (The 74LVC2G17
  clock buffer, since 2026-12-24, is 1.2 ns slower than the 74LVC2G34 it replaced; `iso_sdout` is to be re-run.)
- **Make the SDOUT capture point adjustable and calibrate it at bring-up.** The budget above is datasheet maximums
  plus estimated trace lengths; the fastest parts arrive up to about 10 ns earlier. Capture SDOUT through an IDELAY (or
  on a BCLK phase from an MMCM), sweep it once with a known input on a channel (for example a sine from a signal
  generator, or every channel muted), and use the middle of the window with no bit errors. 16 lines share one
  setting: they have the same path length within a nanosecond or two. *Source: schematic review 2026-12-24.*
- **Channel map:** ADC k takes elements 4(k−1)+1 … 4k. TDM channel c of ADC k carries element **4(k−1)+5−c**
  (channel 1 = the last element of its group). *Source: `DESIGN_BRIEF.md`, adc sheet.*
- **I²C:** ADC_SCL is shared; **ADC_SDA1–4** each serve one group of four ADCs: SDAg → ADC 4g−3 … 4g. Inside a group
  the addresses are **0x4C, 0x4D, 0x4E, 0x4F** (7-bit) for ADC 4g−3, 4g−2, 4g−1, 4g. Configuration can use I²C
  broadcast (I2C_BRDCAST_EN, page 0 register 2).
- **Boot settings per channel:** CHx_INSRC = single-ended (01), CHx_IMP = 10 k (01), AC-coupled, fixed 0 dB gain,
  **DRE and AGC off** (they change gain on the fly and break channel matching). Also ADC_FSCALE 2.75 V (1 Vrms
  single-ended full scale), AREG_SELECT = 1, TX_EDGE = 1. *Source: adc sheet notes.*
- **I²C speed: 100 kHz.** ADC_SCL carries 20 devices (16 ADCs, 4 sensors) with a 2.2 kΩ pull-up: it rises in
  344 ns (30–70 %, simulated in `sim/reports/iso_i2c.md`), over the 300 ns that 400 kHz allows.
- **Hold SDA at least 300 ns after SCL falls** before changing it. ADC_SCL and the SDA lines pass different
  TCA9517A buffers (SCL through I2CB1; SDA2–4 and TEMP_SDA through I2CB2–3), so they reach the panel with tens of
  ns of skew, and each buffer adds about 100–200 ns. At 100 kHz this costs nothing. *Source: schematic review
  2026-12-05; TCA9517A datasheet.*
- Keep I²C traffic out of the receive window (read the sensors between captures).

## 6. Transmit (16 × 74HCT595 → 64 drivers)

- **TX_SDI0–15:** line k drives TX group k+1, which drives elements 4k+1 … 4k+4 on its outputs QA–QD, in order.
  Each frame is 4 bits per line. In a 595 the bit shifted first ends up furthest along, so after 4 clocks the
  **first** bit is on QD (element 4k+4) and the **last** on QA (element 4k+1).
- **Change TX_SDI on the falling edge of TX_SCK.** The data lines pass a board-to-board buffer (up to 6.3 ns), the
  clock only its 74LVC2G17 (2.2–5.4 ns), so data arrives up to about 5 ns after the clock; half a 10 MHz period
  (50 ns) covers it: about 45 ns of set-up (the 595 needs 24 ns at 125 °C) and 45 ns of hold (needs 3 ns)
  (`sim/reports/iso_sdi.md` gave 44 / 46 ns with the earlier 74LVC2G34; these figures shift its result by the new
  buffer's datasheet delays until it is re-run).
- **TX_SCK** (shift clock) 10 MHz, **TX_LATCH** (store clock) every 0.4 µs (2.5 MHz frames): every element updates on
  the same edge, so each element's drive is a 1-bit waveform with 0.4 µs resolution (about 6° at 40 kHz).
- **Exactly 40.0 kHz needs care:** a 40 kHz period is 62.5 steps of 0.4 µs, so a fixed square wave can only be
  39.68 kHz (63 steps) or 40.32 kHz (62 steps), a little off the transducer's narrow resonance (Q 20–40). Either
  alternate 62- and 63-step periods (31 + 31 / 31 + 32 steps high + low), which averages exactly 40.000 kHz with
  0.4 µs of jitter and changes nothing else, or run TX_SCK at 20 MHz (0.2 µs steps, 3° of phase): then a period is
  125 steps, but the falling-edge launch above leaves only about 19 ns of set-up against the 595's 24 ns at 125 °C,
  so the data must be launched at a tuned phase and `sim/iso_sdi` re-run at 20 MHz first. **Simulated
  (`sim/reports/tx_freq.md`): use the 62/63 alternation.** It gives the full output of an ideal 40.000 kHz drive,
  by-products at 20/60 kHz below −51 dBc and no measurable phase wobble; a fixed 62- or 63-step period loses
  1.3–1.4 dB per pass at Q 40. Other mixes of 62- and 63-step periods tune the frequency anywhere from 39.68 to
  40.32 kHz, so the drive can follow the transducers' measured resonance. *Source: literature review 2026-12-07;
  `sim/reports/iso_sdi.md`, `sim/reports/tx_freq.md`.*
- **The 0.4 µs steps are fine for steering:** rounding the transmit delays to 0.4 µs changes the round-trip side
  lobes by less than 0.3 dB. Calibration is what matters: it lowers them by 4–6 dB. *Source:
  `sim/reports/array_mc.md`.*
- **Calibration lives here too:** per-element delay (0.4 µs steps) and per-element duty cycle (1.6 % steps) correct
  each transmitter's phase and amplitude, as Allevato did (errors ±15 % / ±62° down to ±5 % / ±8°). Record the
  board and air temperature with every calibration: a duct's level swings ±4.8 dB over −25 to 75 °C (Rutsch).
- **Per element:** transmit = toggle its bit at the drive frequency; listen = hold 0. This gives split mode and
  continuous wave (CW) with no extra lines.
- **Transmit waveforms: burst (default), tapered square chirp, Barker-13.** All are 1-bit patterns on the same
  0.4 µs grid; steering delays apply to the whole pattern of each element. *Source: `sim/reports/tx_codes.md`
  (LTspice, the schematic's channel on transmit and receive, matched filter in Python).*
  - **How to make them.** A phase accumulator per element, advanced every 0.4 µs: bit = (phase fraction < duty).
    Burst: constant 40 kHz increment (this is the 62/63 alternation done implicitly), duty 0.5. **Square chirp:**
    the increment ramps linearly from 38.5 to 41.5 kHz over 4 ms. **Taper** (recommended): duty =
    asin(w(t)) / π with w a Tukey window (25 % cosine ends), so the 40 kHz part follows w; 1.6 % duty steps are
    enough. **Barker-13** (+ + + + + − − + + − + − +, 12 cycles = 0.3 ms per chip): duty 0.5, and the bit is
    inverted during '−' chips (the square wave jumps by half a period; one high or low lasts a full period at each
    sign change).
  - **Matched filter on receive:** complex baseband (mixer + FIR, section 9), decimate to about 12 kSPS complex,
    correlate each channel with its replica. The replica is that channel's echo from a flat reflector recorded at
    calibration (it then includes each channel's own transducer and filter); a computed one also works. A 4 ms
    replica is about 48 complex taps per channel. Beamform after the filter (or before: it is linear).
  - **What they buy** (same 15 V drive, against the 8-cycle burst): tapered chirp +15 dB signal-to-noise, range
    resolution 11 / 17 cm at Q 20 / 40 (burst 9 / 17), side lobes −42 / −48 dB; Barker-13 +15 dB, 11 / 20 cm,
    side lobes about −20 dB; a plain 4 ms burst +18–20 dB but 71 cm resolution. +15 dB takes a 5 cm ball from about
    6 m to about 9 m.
  - **Limits:** an element is deaf while it transmits, so a 4 ms waveform blinds the transmitting element to 0.69 m:
    listen with other elements (split mode rules below) or use coded waveforms for far targets only. A target
    moving at 1 m/s (233 Hz Doppler) shifts the chirp's peak by about 6 cm and loses 2 dB; the Barker code loses
    4–5 dB (longer chips: worse, −18 cm at 20 cycles per chip), so prefer the chirp when things move. The transducers'
    narrow band caps resolution near the burst's whatever the code.
- **Split mode and CW: listen only with elements at least 3 pitches from every transmitter.** The waveguide's
  crosstalk puts 0.43 V on a transmitter's direct neighbours, 7 dB beyond the receiver's linear range; 2 pitches
  away is marginal, 3 or more is at least 8 dB inside it with one corner element transmitting (55 listeners left).
  Four transmitting corners are acceptable (−6 dB typically); a 2 × 2 block, a column or half the array overloads
  its listeners. To use the neighbours anyway, cut the transmitters' duty cycle to about 7 %. A listener 3 pitches
  away hears echoes from 0.11–0.19 m (blind zone), against 0.20–0.36 m when the transmitting element listens
  itself. *Source: `sim/reports/leak_budget.md` (crosstalk measured by Jäger, ±10 dB).*
- **TX_EN_FPGA** (through a board-to-board buffer, then four 74AHCT1G125 on the panel) enables the drivers; **TX_OE_N** high puts all 595 outputs
  in high-Z (driver inputs then pulled low); **TX_CLR_N** low clears the shift registers.
- **Limit continuous CW until the board's temperatures are measured.** The VDRV boost (LM2731) is estimated at
  135 °C in continuous CW with all 64 elements at the worst case. Watch TEMP2 (section 7). *Source:
  `docs/power_budget.md`.*

## 7. Temperature sensors (4 × TMP1075)

- On **TEMP_SDA** (separate from the ADCs' data lines, so a faulty sensor cannot block ADC configuration), clock on
  the shared **ADC_SCL**. Addresses 0x48–0x4B:

  | Sensor | Address | Where |
  |---|---|---|
  | TEMP1 (U15101) | 0x48 | beside the +5V buck (TPS54302) |
  | TEMP2 (U15201) | 0x49 | beside the VDRV boost (LM2731) |
  | TEMP3 (U15301) | 0x4A | beside the +3V3A LDO (TPS7A8400A) |
  | TEMP4 (U15401) | 0x4B | in the array area |

- **TEMP_ALERT** (open drain, 10 k pull-up, the four ALERT pins tied together): write a limit at boot and drop
  TX_EN_FPGA at once when it asserts.
- A sensor reads the board next to its chip; the chip's junction runs P × ψJB hotter (LM2731 37.5 °C/W, TPS54302
  34.8 °C/W). Read them about once a second, between captures.

## 8. MEMS microphones (8 × SPH0641LU4H-1, PDM)

- **MIC_CLK_IN** is one FPGA output, buffered on the panel into four clocks (one per mic pair).
- Each pair shares one data line. The mic with SELECT = VDD drives DATA after the **rising** edge (latch it on the
  falling edge); the mic with SELECT = GND drives after the **falling** edge (latch it on the rising edge).

  | Data line | SELECT = VDD (latch on falling edge) | SELECT = GND (latch on rising edge) |
  |---|---|---|
  | MIC_DATA0 | MIC1 | MIC2 |
  | MIC_DATA1 | MIC3 | MIC4 |
  | MIC_DATA2 | MIC5 | MIC6 |
  | MIC_DATA3 | MIC7 | MIC8 |

- Clock range and start-up: see section 1, rule 3.
- **Ignore the mic data while the array transmits** and for the ring-down after it (about 2 ms). The mics sit
  beside the transmit outlets (closer still with the waveguide's mic ducts) and overload on every ping.
  *Source: docs/waveguide.md section 6.*

## 9. Front waveguide

With the waveguide fitted (docs/waveguide.md, recommended design: option B), every element sits behind its own
duct, 96 mm (centre) to 133 mm (corner) long.

- **Subtract each duct's delay** on transmit and receive before beamforming: delay = path length / c. Corner
  against centre differs by about 109 µs. Take the 64 path lengths from the waveguide's CAD, then replace them
  with the per-channel calibration against a far reflector (print tolerance alone is ±8° of phase).
- **Correct the delays for temperature:** c = 331.3 × √(1 + T/273.15) m/s with T from TEMP4 (array area). Corner
  against centre drifts 2.7° of phase per °C if left uncorrected.
- **Range:** subtract the duct delay (both ways) from every echo time.
- **Blind zone:** part of the ring-down passes inside the ducts, so echoes count from about 0.2 m in front of the
  face instead of 0.31 m.
- Steering: with the 4.1 mm outlet pitch any angle up to ±90° is free of ghosts (±76° at 0 °C). Use far-field
  steering delays beyond about 0.13 m from the face (its far field begins at D²/λ).
- Without the waveguide (it is removable), the delays above are zero and the 20 mm pitch gives ghosts at ±25°
  and ±59°.

*Source: sim/reports/wg_ducts.md (duct model), docs/waveguide.md sections 2 and 5.*

### Imaging: the reference model

`sim/imaging.py` makes the panel's ADC samples for a scene (noise, calibrated element errors, transmit leakage,
24-bit quantisation) and images them; use it as the golden model and test-data source for the FPGA's processing.

- **Baseband with a mixer and an FIR low-pass**, not an FFT-based Hilbert transform: the FFT version is circular and
  wraps the large transmit leakage at the start of a record onto echoes at its end (it put a 6 m target 6° off in
  the simulation). The model: multiply by the 40 kHz carrier, 129-tap low-pass at 10 kHz (192 kSPS).
- **Delay at baseband, then put the carrier phase back:** interpolate the baseband samples to each pixel's delay
  and multiply by exp(j2π·40 kHz·delay). Interpolating the 40 kHz signal itself at 192 kSPS gave 2–4° of angle error.
- **Two modes** (`sim/reports/imaging.md`): one ping (one corner element transmits, the 55 elements 3 or more
  pitches from it listen, every pixel from the same record) gives a frame every 38 ms at 6.5 m range and sees a
  5 cm ball at 6 m 24 dB above the noise; line by line (all 64 transmit a beam per direction) sees it 61 dB above
  the noise and separates two objects better (14° apart: 5 of 8 phase relations against 3 of 8), but takes 4.6 s
  per 121-direction slice. Both put isolated targets within 0.5° and 1 cm.
- **Show the image range-compensated** (× r² and the air loss, 2.6 dB per metre of range), as sonar displays do.

## 10. Header pin tables

The AXU3EGB user manual Rev 1.0 (2021-03-27, Part 3.8) names the board's headers **J45** (banks 45/46) and **J46**
(banks 43/44): **our J1 plugs into J46, our J2 into J45** (our sheets use the same names since 2026-12-04). FPGA
balls are from the manual's tables; check them against ALINX's own constraint file and the silkscreen on your board
before relying on them. Our pin map: `scripts/pinmap.py`. On our board the header-side nets of buffered signals are
named F_<signal>.

**J1 (our board) → AXU3EGB J46**

| Pin | Our signal | FPGA direction | AXU3EGB pin | FPGA ball | Note |
|---|---|---|---|---|---|
| 1 | GND | — | GND | — | ground |
| 2 | open | — | +5V | — | not connected on our side |
| 3 | **GND** | **never drive high** | B43_L2_N | AG11 | FPGA I/O tied to our ground (ribbon shield) |
| 4 | **ISO_OE_N** | out, **drive low once configured** | B43_L2_P | AF11 | enables our board-to-board buffers (10 k pull-up to FPGA_3V3 keeps them off) |
| 5 | TX_SDI1 | out | B44_L8_N | AB14 | through a buffer |
| 6 | TX_SDI0 | out | B44_L8_P | AB15 | through a buffer |
| 7 | TX_SDI3 | out | B44_L9_N | W13 | through a buffer |
| 8 | TX_SDI2 | out | B44_L9_P | W14 | through a buffer |
| 9 | TX_SDI5 | out | B44_L11_N | W11 | through a buffer |
| 10 | TX_SDI4 | out | B44_L11_P | W12 | through a buffer |
| 11 | TX_SDI7 | out | B43_L10_N | Y10 | through a buffer |
| 12 | TX_SDI6 | out | B43_L10_P | W10 | through a buffer |
| 13 | TX_SDI9 | out | B43_L12_N | AB9 | through a buffer |
| 14 | TX_SDI8 | out | B43_L12_P | AB10 | through a buffer |
| 15 | TX_SDI11 | out | B44_L3_N | AH13 | through a buffer |
| 16 | TX_SDI10 | out | B44_L3_P | AG13 | through a buffer |
| 17 | TX_SDI13 | out | B44_L12_N | AA12 | through a buffer |
| 18 | TX_SDI12 | out | B44_L12_P | Y12 | through a buffer |
| 19 | TX_SDI15 | out | B44_L1_N | AE14 | through a buffer |
| 20 | TX_SDI14 | out | B44_L1_P | AE15 | through a buffer |
| 21 | TX_CLR_N | out | B44_L5_N | AD14 | through a buffer |
| 22 | TX_OE_N | out | B44_L5_P | AD15 | through a buffer |
| 23 | **GND** | **never drive high** | B44_L6_N | AC13 | FPGA I/O tied to our ground (ribbon shield) |
| 24 | TX_EN_FPGA | out | B44_L6_P | AC14 | through a buffer |
| 25 | MIC_DATA0 | in | B44_L10_N | Y13 | through a buffer |
| 26 | **GND** | **never drive high** | B44_L10_P | Y14 | FPGA I/O tied to our ground (ribbon shield) |
| 27 | MIC_DATA2 | in | B44_L2_N | AH14 | through a buffer |
| 28 | MIC_DATA1 | in | B44_L2_P | AG14 | through a buffer |
| 29 | **GND** | **never drive high** | B43_L8_N | AC11 | FPGA I/O tied to our ground (ribbon shield) |
| 30 | MIC_DATA3 | in | B43_L8_P | AB11 | through a buffer |
| 31 | **GND** | **never drive high** | B43_L7_N | AD10 | FPGA I/O tied to our ground (ribbon shield) |
| 32 | TX_SCK | out | B43_L7_P | AD11 | direct (clock buffer) |
| 33 | **GND** | **never drive high** | B43_L6_N | AD12 | FPGA I/O tied to our ground (ribbon shield) |
| 34 | MIC_CLK_IN | out | B43_L6_P | AC12 | direct (clock buffer) |
| 35 | **GND** | **never drive high** | B44_L7_N | AB13 | FPGA I/O tied to our ground (ribbon shield) |
| 36 | TX_LATCH | out | B44_L7_P | AA13 | direct (clock buffer) |
| 37 | GND | — | GND | — | ground |
| 38 | GND | — | GND | — | ground |
| 39 | FPGA_3V3_HDR | — | +3.3V | — | powers the FPGA side of our buffers (a few mA) |
| 40 | FPGA_3V3_HDR | — | +3.3V | — | powers the FPGA side of our buffers (a few mA) |

**J2 (our board) → AXU3EGB J45**

| Pin | Our signal | FPGA direction | AXU3EGB pin | FPGA ball | Note |
|---|---|---|---|---|---|
| 1 | GND | — | GND | — | ground |
| 2 | open | — | +5V | — | not connected on our side |
| 3 | **GND** | **never drive high** | B45_L9_N | B10 | FPGA I/O tied to our ground (ribbon shield) |
| 4 | **GND** | **never drive high** | B45_L9_P | C11 | FPGA I/O tied to our ground (ribbon shield) |
| 5 | ADC_SHDNZ | out | B45_L5_N | F10 | through a buffer |
| 6 | **GND** | **never drive high** | B45_L5_P | G11 | FPGA I/O tied to our ground (ribbon shield) |
| 7 | ADC_SCL | out (open drain) | B45_L12_N | C12 | through a buffer |
| 8 | ADC_SDA1 | bidir (open drain) | B45_L12_P | D12 | through a buffer |
| 9 | ADC_SDOUT1 | in | B45_L11_N | A11 | through a buffer |
| 10 | ADC_SDOUT2 | in | B45_L11_P | A12 | through a buffer |
| 11 | ADC_SDOUT3 | in | B45_L6_N | F11 | through a buffer |
| 12 | ADC_SDOUT4 | in | B45_L6_P | F12 | through a buffer |
| 13 | ADC_SDOUT5 | in | B46_L6_N | E13 | through a buffer |
| 14 | ADC_SDOUT6 | in | B46_L6_P | E14 | through a buffer |
| 15 | ADC_SDOUT7 | in | B46_L3_N | A13 | through a buffer |
| 16 | ADC_SDOUT8 | in | B46_L3_P | B13 | through a buffer |
| 17 | ADC_SDOUT9 | in | B46_L2_N | A14 | through a buffer |
| 18 | ADC_SDOUT10 | in | B46_L2_P | B14 | through a buffer |
| 19 | ADC_SDOUT11 | in | B46_L4_N | C13 | through a buffer |
| 20 | ADC_SDOUT12 | in | B46_L4_P | C14 | through a buffer |
| 21 | ADC_SDOUT13 | in | B46_L12_N | L13 | through a buffer |
| 22 | ADC_SDOUT14 | in | B46_L12_P | L14 | through a buffer |
| 23 | ADC_SDOUT15 | in | B45_L4_N | H12 | through a buffer |
| 24 | ADC_SDOUT16 | in | B45_L4_P | J12 | through a buffer |
| 25 | ADC_SDA2 | bidir (open drain) | B46_L11_N | J14 | through a buffer |
| 26 | ADC_SDA3 | bidir (open drain) | B46_L11_P | K14 | through a buffer |
| 27 | ADC_SDA4 | bidir (open drain) | B46_L10_N | H13 | through a buffer |
| 28 | TEMP_SDA | bidir (open drain) | B46_L10_P | H14 | through a buffer |
| 29 | TEMP_ALERT | in (open drain, active low) | B46_L7_N | F13 | through a buffer |
| 30 | **GND** | **never drive high** | B46_L7_P | G13 | FPGA I/O tied to our ground (ribbon shield) |
| 31 | **GND** | **never drive high** | B46_L9_N | G14 | FPGA I/O tied to our ground (ribbon shield) |
| 32 | ADC_BCLK | out | B46_L9_P | G15 | direct (clock buffer) |
| 33 | **GND** | **never drive high** | B46_L5_N | D14 | FPGA I/O tied to our ground (ribbon shield) |
| 34 | ADC_FSYNC | out | B46_L5_P | D15 | direct (clock buffer) |
| 35 | **GND** | **never drive high** | B46_L1_N | A15 | FPGA I/O tied to our ground (ribbon shield) |
| 36 | **GND** | **never drive high** | B46_L1_P | B15 | FPGA I/O tied to our ground (ribbon shield) |
| 37 | GND | — | GND | — | ground |
| 38 | GND | — | GND | — | ground |
| 39 | FPGA_3V3_HDR | — | +3.3V | — | powers the FPGA side of our buffers (a few mA) |
| 40 | FPGA_3V3_HDR | — | +3.3V | — | powers the FPGA side of our buffers (a few mA) |

## 11. Open items that will change this file

- The AXU3EGB's PUDC_B setting (pull-ups during configuration). With ISO_OE_N it no longer matters for the panel's
  control lines, only for the five clocks (section 3, step 2: they may sit high during configuration).
