# Transmitter: bursts, square chirps and Barker codes with a matched filter

**Question:** The drive is 1-bit (0 / 15 V square waves on a 0.4 µs grid). Can it send chirps and Barker codes cleanly, does a matched filter work on what comes back, and what does each buy over today's 8-cycle burst in signal-to-noise, range resolution, side lobes and tolerance to moving targets?

**Answer (PASS):** **Square drives are fine:** in every case the square wave's harmonics reach the sound at -30 dBc or less; what the transducer sends is a clean 40 kHz waveform. **The matched filter works** with every waveform. Against today's 8-cycle burst (same drive voltage, matched filter on both) it gains: 4 ms burst +17.5 / +20.0 dB (Q 20 / 40) but blurs the range to 71 cm; tapered chirp +15.1 / +15.7 dB at 11 / 17 cm (burst: 9 / 17 cm), side lobes -42 / -48 dB; Barker-13 at 12 cycles per chip +14.5 / +15.2 dB at 11 / 20 cm, side lobes -21 / -18 dB. A target closing at 1 m/s moves the chirp's peak by -5 cm and the Barker code's by -6 cm, losing -1.6 / -5.3 dB.

## Why it matters

A longer coded pulse carries more energy at the same drive voltage, and a matched filter squeezes it back into a short peak: more range without louder hardware. The transducers are narrow resonators (Q 20–40), which limits how much bandwidth any waveform can use. FPGA option, no hardware change (DESIGN_BRIEF open item 8, docs/fpga_developer_notes.md section 6).

## What is simulated

Six 1-bit drives made on the FPGA's 0.4 µs grid: the 8-cycle burst, a 4 ms burst, a 4 ms square chirp 38.5→41.5 kHz (plain, and tapered at the ends by the duty cycle), and Barker-13 with 12 and 20 cycles per chip (a '−' chip = the square wave shifted by half a period). Transmit: the schematic's channel driven at 15 V (LTspice); the element's motional current is the sound. Receive: that sound as the echo in a listening element's motional branch, through the schematic's receiver and ADC network (LTspice), sampled at 192 kSPS. Matched filter: complex baseband (mixer + FIR, as in sim/imaging.py) correlated with the noise-free echo, noise 13.5 µV rms at the ADC in 30–50 kHz (rx_noise). Each at transducer Q 20 and 40.

## How to read the plot

Top left: the compressed echo of four waveforms at Q 40, each against its own peak (range side lobes and width). Top right: signal-to-noise gain over the 8-cycle burst. Bottom left: range resolution. Bottom right: what the FPGA sends for the tapered chirp (narrow pulses where the taper starts) and the Barker code (at the chip boundary one pulse lasts a whole period: the square wave jumps by half a period).

![Transmitter: bursts, square chirps and Barker codes with a matched filter](tx_codes.png)

## The numbers

12 checks pass, 0 fail; 46 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| 8-cycle burst (today), Q 20: square-wave by-products (90–210 kHz) in the sound | -31 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| 8-cycle burst (today), Q 20: range resolution (matched-filter peak, −6 dB width) | 9.11 | cm | — | — | c × width / 2 |
| 8-cycle burst (today), Q 20: highest range side lobe | -60 | dB | — | — | none: the compressed echo falls smoothly (shown as −60 dB) |
| 8-cycle burst (today), Q 20: target closing at 1 m/s: peak lost / range error | -1.95 | dB | — | — | range error -0.3 cm (233 Hz Doppler shift) |
| 8-cycle burst (today), Q 40: square-wave by-products (90–210 kHz) in the sound | -30.3 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| 8-cycle burst (today), Q 40: range resolution (matched-filter peak, −6 dB width) | 17 | cm | — | — | c × width / 2 |
| 8-cycle burst (today), Q 40: highest range side lobe | -60 | dB | — | — | none: the compressed echo falls smoothly (shown as −60 dB) |
| 8-cycle burst (today), Q 40: target closing at 1 m/s: peak lost / range error | -2.23 | dB | — | — | range error -0.2 cm (233 Hz Doppler shift) |
| 4 ms burst (160 cycles), Q 20: square-wave by-products (90–210 kHz) in the sound | -34.6 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| 4 ms burst (160 cycles), Q 20: signal-to-noise after the matched filter, against the 8-cycle burst | 17.5 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| 4 ms burst (160 cycles), Q 20: range resolution (matched-filter peak, −6 dB width) | 70.9 | cm | — | — | c × width / 2 |
| 4 ms burst (160 cycles), Q 20: highest range side lobe | -60 | dB | — | — | none: the compressed echo falls smoothly (shown as −60 dB) |
| 4 ms burst (160 cycles), Q 20: target closing at 1 m/s: peak lost / range error | -10.2 | dB | — | — | range error -32.2 cm (233 Hz Doppler shift) |
| 4 ms burst (160 cycles), Q 40: square-wave by-products (90–210 kHz) in the sound | -36 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| 4 ms burst (160 cycles), Q 40: signal-to-noise after the matched filter, against the 8-cycle burst | 20 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| 4 ms burst (160 cycles), Q 40: range resolution (matched-filter peak, −6 dB width) | 73.8 | cm | — | — | c × width / 2 |
| 4 ms burst (160 cycles), Q 40: highest range side lobe | -60 | dB | — | — | none: the compressed echo falls smoothly (shown as −60 dB) |
| 4 ms burst (160 cycles), Q 40: target closing at 1 m/s: peak lost / range error | -10.4 | dB | — | — | range error -33.5 cm (233 Hz Doppler shift) |
| square chirp 38.5→41.5 kHz, 4 ms, Q 20: square-wave by-products (90–210 kHz) in the sound | -33.1 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| square chirp 38.5→41.5 kHz, 4 ms, Q 20: signal-to-noise after the matched filter, against the 8-cycle burst | 15.6 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| square chirp 38.5→41.5 kHz, 4 ms, Q 20: range resolution (matched-filter peak, −6 dB width) | 10.4 | cm | — | — | c × width / 2 |
| square chirp 38.5→41.5 kHz, 4 ms, Q 20: highest range side lobe | -20.2 | dB | — | — | outside the main lobe |
| square chirp 38.5→41.5 kHz, 4 ms, Q 20: target closing at 1 m/s: peak lost / range error | -1.73 | dB | — | — | range error -5.8 cm (233 Hz Doppler shift) |
| square chirp 38.5→41.5 kHz, 4 ms, Q 40: square-wave by-products (90–210 kHz) in the sound | -33 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| square chirp 38.5→41.5 kHz, 4 ms, Q 40: signal-to-noise after the matched filter, against the 8-cycle burst | 15.8 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| square chirp 38.5→41.5 kHz, 4 ms, Q 40: range resolution (matched-filter peak, −6 dB width) | 16.1 | cm | — | — | c × width / 2 |
| square chirp 38.5→41.5 kHz, 4 ms, Q 40: highest range side lobe | -28.7 | dB | — | — | outside the main lobe |
| square chirp 38.5→41.5 kHz, 4 ms, Q 40: target closing at 1 m/s: peak lost / range error | -2.01 | dB | — | — | range error -5.7 cm (233 Hz Doppler shift) |
| same chirp, duty-cycle taper, Q 20: square-wave by-products (90–210 kHz) in the sound | -33.2 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| same chirp, duty-cycle taper, Q 20: signal-to-noise after the matched filter, against the 8-cycle burst | 15.1 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| same chirp, duty-cycle taper, Q 20: range resolution (matched-filter peak, −6 dB width) | 11.4 | cm | — | — | c × width / 2 |
| same chirp, duty-cycle taper, Q 20: highest range side lobe | -42.1 | dB | — | — | outside the main lobe |
| same chirp, duty-cycle taper, Q 20: target closing at 1 m/s: peak lost / range error | -1.64 | dB | — | — | range error -5.4 cm (233 Hz Doppler shift) |
| same chirp, duty-cycle taper, Q 40: square-wave by-products (90–210 kHz) in the sound | -33.2 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| same chirp, duty-cycle taper, Q 40: signal-to-noise after the matched filter, against the 8-cycle burst | 15.7 | dB | — | — | same peak drive; transmit lasts 4.0 ms |
| same chirp, duty-cycle taper, Q 40: range resolution (matched-filter peak, −6 dB width) | 17.3 | cm | — | — | c × width / 2 |
| same chirp, duty-cycle taper, Q 40: highest range side lobe | -47.8 | dB | — | — | outside the main lobe |
| same chirp, duty-cycle taper, Q 40: target closing at 1 m/s: peak lost / range error | -1.86 | dB | — | — | range error -5.8 cm (233 Hz Doppler shift) |
| Barker-13, 12 cycles per chip (3.9 ms), Q 20: square-wave by-products (90–210 kHz) in the sound | -32.5 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| Barker-13, 12 cycles per chip (3.9 ms), Q 20: signal-to-noise after the matched filter, against the 8-cycle burst | 14.5 | dB | — | — | same peak drive; transmit lasts 3.9 ms |
| Barker-13, 12 cycles per chip (3.9 ms), Q 20: range resolution (matched-filter peak, −6 dB width) | 10.7 | cm | — | — | c × width / 2 |
| Barker-13, 12 cycles per chip (3.9 ms), Q 20: highest range side lobe | -20.8 | dB | — | — | outside the main lobe |
| Barker-13, 12 cycles per chip (3.9 ms), Q 20: target closing at 1 m/s: peak lost / range error | -5.34 | dB | — | — | range error -6.1 cm (233 Hz Doppler shift) |
| Barker-13, 12 cycles per chip (3.9 ms), Q 40: square-wave by-products (90–210 kHz) in the sound | -32.4 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| Barker-13, 12 cycles per chip (3.9 ms), Q 40: signal-to-noise after the matched filter, against the 8-cycle burst | 15.2 | dB | — | — | same peak drive; transmit lasts 3.9 ms |
| Barker-13, 12 cycles per chip (3.9 ms), Q 40: range resolution (matched-filter peak, −6 dB width) | 19.7 | cm | — | — | c × width / 2 |
| Barker-13, 12 cycles per chip (3.9 ms), Q 40: highest range side lobe | -18.1 | dB | — | — | outside the main lobe |
| Barker-13, 12 cycles per chip (3.9 ms), Q 40: target closing at 1 m/s: peak lost / range error | -3.82 | dB | — | — | range error -4.3 cm (233 Hz Doppler shift) |
| Barker-13, 20 cycles per chip (6.5 ms), Q 20: square-wave by-products (90–210 kHz) in the sound | -33.4 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| Barker-13, 20 cycles per chip (6.5 ms), Q 20: signal-to-noise after the matched filter, against the 8-cycle burst | 18 | dB | — | — | same peak drive; transmit lasts 6.5 ms |
| Barker-13, 20 cycles per chip (6.5 ms), Q 20: range resolution (matched-filter peak, −6 dB width) | 13 | cm | — | — | c × width / 2 |
| Barker-13, 20 cycles per chip (6.5 ms), Q 20: highest range side lobe | -21.8 | dB | — | — | outside the main lobe |
| Barker-13, 20 cycles per chip (6.5 ms), Q 20: target closing at 1 m/s: peak lost / range error | -5.81 | dB | — | — | range error -18.0 cm (233 Hz Doppler shift) |
| Barker-13, 20 cycles per chip (6.5 ms), Q 40: square-wave by-products (90–210 kHz) in the sound | -33.7 | dBc | ≤ -30 | yes | the transducer's resonance removes the square wave's 3rd and 5th harmonics |
| Barker-13, 20 cycles per chip (6.5 ms), Q 40: signal-to-noise after the matched filter, against the 8-cycle burst | 19 | dB | — | — | same peak drive; transmit lasts 6.5 ms |
| Barker-13, 20 cycles per chip (6.5 ms), Q 40: range resolution (matched-filter peak, −6 dB width) | 20.5 | cm | — | — | c × width / 2 |
| Barker-13, 20 cycles per chip (6.5 ms), Q 40: highest range side lobe | -20.4 | dB | — | — | outside the main lobe |
| Barker-13, 20 cycles per chip (6.5 ms), Q 40: target closing at 1 m/s: peak lost / range error | -5.4 | dB | — | — | range error -17.2 cm (233 Hz Doppler shift) |

## Assumptions

- Sender and listener are identical elements (BVD model, Q 20 or 40); the echo is a scaled copy of the sender's motional current (a flat reflector, no waveguide or air filtering).
- Same drive voltage for every waveform: longer waveforms carry more energy, which is the point.
- The replica is the noise-free echo (in practice: recorded on a flat reflector at calibration).
- Motion: the echo time-compressed by 1 + 2v/c (v = 1 m/s), Doppler 233 Hz.
- The listener is not the sender (split or another element): the blind zone of a transmitting element grows with the waveform's length (c × T / 2: 0.69 m for 4 ms).

Run 2026-12-08 01:17 with LTspice by `sim/run.py tx_codes`. Testbench: `sim/tx_code.cir`, `sim/rx_code.cir`.
