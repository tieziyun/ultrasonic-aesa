# Array: from targets to images, end to end

**Question:** With everything that degrades the signal (waveguide loss, air, noise, element errors, transmit leakage, the 24-bit ADC at 192 kSPS), do both imaging modes find targets where they are, how far do they see, how finely do they separate two objects, and how fast?

**Answer (PASS):** The chain works end to end: from simulated ADC samples (noise, calibrated element errors, transmit leakage, 24-bit quantisation) both imaging modes put isolated targets within 0.5° and 1 cm of where they are. **One ping** (one corner element transmitting, 55 listening) makes a whole frame in 38 ms (26 frames/s) and still sees a 5 cm ball at 6 m 24 dB above the noise, and separates two balls 14° apart in 3 of 8 phase relations of their echoes. **Line by line** (64 transmitting a beam per direction) sees the same ball 61 dB above the noise and separates the pair in 5 of 8 (median dip 3.6 dB against 1.2 dB). Two echoes that arrive exactly in phase merge in both modes at these spacings: that is physics, not the processing. Line by line needs 4.6 s per 121-direction slice. So: one ping for live 3D, line by line for detail in a chosen direction. The processing here (baseband, delay, sum) is the model for the FPGA design.

## Why it matters

This is what the panel is for. It ties the receiver, array and waveguide results together, chooses between the two imaging modes, and is the reference model (with test data) for the FPGA design (DESIGN_BRIEF open item 8).

## What is simulated

Targets in the horizontal plane: 5 cm balls and a person (levels and fall-off from sim/waveguide.py). Each channel: an 8-cycle 40 kHz ping through the transducer's resonance twice (Q 30) and the receiver's band-pass (Q 2); 0.12 V for one element pair at 1 m on the reference reflector, 3 dB waveguide loss each way, 1.3 dB/m air absorption, the outlets' directivity, calibrated element errors (±5 %, ±8°), 2.7 µV of receiver noise, then 24-bit samples at 192 kSPS. One ping: the corner element transmits, with its leakage into the 55 listeners 3 or more pitches away (leak_budget). Line by line: all 64 transmit a beam per direction (1° steps), all 64 listen. Images: baseband, delay to each pixel, sum.

## How to read the plot

Top: the four-target scene in both modes, seen from above (+ marks the true targets; dB re the brightest after range compensation (r² and air loss), as a sonar display would show it; the person is 26 dB brighter than the balls). Arcs through a target are its side lobes along the range circle. Bottom left: how clearly two balls at 2 m are separated against their spacing. Bottom right: the scene cut at 2 m through the two balls at ±7° (in this phase relation one ping shows them, pushed out to ±10° by their overlap; line by line barely shows a dip).

![Array: from targets to images, end to end](imaging.png)

## The numbers

16 checks pass, 0 fail; 10 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| one ping: 5 cm ball at 2 m, straight ahead: angle error | 0 | ° | ≤ 1 | yes | found at +0.0°, 2.00 m; image step 0.5° |
| one ping: 5 cm ball at 2 m, straight ahead: range error | 0 | cm | ≤ 2 | yes | range step 1 cm |
| one ping: 5 cm ball at 2 m, straight ahead: echo above the image's noise | 55.4 | dB | — | — | peak against the RMS of an empty stretch of the same image |
| one ping: person at 4 m, 30° to the side: angle error | 0 | ° | ≤ 1 | yes | found at +30.0°, 4.00 m; image step 0.5° |
| one ping: person at 4 m, 30° to the side: range error | 0 | cm | ≤ 2 | yes | range step 1 cm |
| one ping: person at 4 m, 30° to the side: echo above the image's noise | 63.1 | dB | — | — | peak against the RMS of an empty stretch of the same image |
| one ping: 5 cm ball at 6 m, 30° to the other side: angle error | 0.5 | ° | ≤ 1 | yes | found at -30.5°, 6.01 m; image step 0.5° |
| one ping: 5 cm ball at 6 m, 30° to the other side: range error | 1 | cm | ≤ 2 | yes | range step 1 cm |
| one ping: 5 cm ball at 6 m, 30° to the other side: echo above the image's noise | 24.4 | dB | ≥ 10 | yes | peak against the RMS of an empty stretch of the same image |
| line by line: 5 cm ball at 2 m, straight ahead: angle error | 0 | ° | ≤ 1 | yes | found at +0.0°, 2.00 m; image step 0.5° |
| line by line: 5 cm ball at 2 m, straight ahead: range error | 0 | cm | ≤ 2 | yes | range step 1 cm |
| line by line: 5 cm ball at 2 m, straight ahead: echo above the image's noise | 92.1 | dB | — | — | peak against the RMS of an empty stretch of the same image |
| line by line: person at 4 m, 30° to the side: angle error | 0 | ° | ≤ 1 | yes | found at +30.0°, 4.00 m; image step 0.5° |
| line by line: person at 4 m, 30° to the side: range error | 0 | cm | ≤ 2 | yes | range step 1 cm |
| line by line: person at 4 m, 30° to the side: echo above the image's noise | 99.5 | dB | — | — | peak against the RMS of an empty stretch of the same image |
| line by line: 5 cm ball at 6 m, 30° to the other side: angle error | 0 | ° | ≤ 1 | yes | found at -30.0°, 6.00 m; image step 0.5° |
| line by line: 5 cm ball at 6 m, 30° to the other side: range error | 0 | cm | ≤ 2 | yes | range step 1 cm |
| line by line: 5 cm ball at 6 m, 30° to the other side: echo above the image's noise | 61.2 | dB | ≥ 10 | yes | peak against the RMS of an empty stretch of the same image |
| Two 5 cm balls at 2 m, 10° apart, one ping: median dip between them | 0.939 | dB | — | — | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 1 of 8; worst (echoes in phase) 0.3 dB |
| Two 5 cm balls at 2 m, 10° apart, line by line: median dip between them | 1.08 | dB | — | — | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 3 of 8; worst (echoes in phase) 0.4 dB |
| Two 5 cm balls at 2 m, 14° apart, one ping: median dip between them | 1.2 | dB | — | — | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 3 of 8; worst (echoes in phase) 0.3 dB |
| Two 5 cm balls at 2 m, 14° apart, line by line: median dip between them | 3.59 | dB | ≥ 3 | yes | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 5 of 8; worst (echoes in phase) 0.7 dB |
| Two 5 cm balls at 2 m, 20° apart, one ping: median dip between them | 3.44 | dB | — | — | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 4 of 8; worst (echoes in phase) 0.2 dB |
| Two 5 cm balls at 2 m, 20° apart, line by line: median dip between them | 12 | dB | ≥ 3 | yes | over 8 phase relations of the two echoes; seen as two (dip ≥ 3 dB) in 8 of 8; worst (echoes in phase) 9.4 dB |
| Frame time, one ping (range 6.5 m) | 37.9 | ms | — | — | 26 frames/s, 2D or 3D alike |
| Frame time, line by line, one 121-direction slice | 4.59 | s | — | — | a full 3D scan (121 × 121 directions) would take 9 min |

## Assumptions

- One plane (elevation 0); the full 8 × 8 array at the waveguide face, far field.
- Echo levels from the waveguide model's reference reflector and target table; a real hand or person is not a point.
- Transducer Q 30 on transmit and receive; the receiver band-pass as in rx_chain.
- Noise white in 30–50 kHz, 2.7 µV rms at the element; element errors as after calibration.
- Delay-and-sum with linear interpolation of the baseband signal; no apodisation, no compounding.

Run 2026-12-07 23:39 with Python (end-to-end synthetic imaging) by `sim/run.py imaging`. Testbench: `sim/imaging.py`.
