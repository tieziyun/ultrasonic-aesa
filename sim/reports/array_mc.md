# Array: beam quality with real element errors

**Question:** Real transducers and printed ducts differ in strength and phase. How much does that spoil the beam (side lobes, pointing), how much does calibration recover, and do the FPGA's 0.4 µs transmit steps matter?

**Answer (PASS):** Calibration matters, the 0.4 µs transmit steps do not. With Allevato's measured element spread (±15 %, ±62°) the round-trip side lobes reach -18.2 dB in the worst 5 % of arrays; calibrated (±5 %, ±8°) they stay at or below -22.8 dB, 4–6 dB better, close to the ideal array's -26.2 dB. Receive-only beams (one-ping imaging) are the weak point: -8.0 dB uncalibrated, -11.3 dB calibrated (ideal -13.1 dB). Rounding the transmit delays to 0.4 µs changes the side lobes by less than 0.28 dB either way (the rounding puts at most about 3° of phase on any element). The beam is 13° wide on receive and 9° on the round trip straight ahead.

## Why it matters

Side lobes are ghost copies of every bright echo in the image; their level sets how faint an object next to a bright one can still be seen. Every published 40 kHz array needed per-element calibration (DESIGN_BRIEF open item 10); this shows how much it buys and how good the elements must be.

## What is simulated

The 8 × 8 array at the waveguide face (4.1 mm pitch, 3.3 mm square outlets) at 40 kHz, far field. Each element gets a random amplitude and phase error, separately for transmit and receive: uncalibrated ±15 % / ±62°, calibrated ±5 % / ±8° (uniform), the spreads Allevato measured on Darmstadt's 8 × 8 waveguide array before and after calibration. Receive delays are exact (digital); transmit delays are exact or rounded to 0.2 µs or 0.4 µs. 150 random arrays per case, steered 0°, 30° and 60° in azimuth; the round trip is the transmit beam times the receive beam (line-by-line imaging), receive-only is the one-ping case.

## How to read the plot

Top left: one receive beam steered to 30°, for an ideal, a calibrated and an uncalibrated array. Top right: the spread of the round-trip side lobes over all arrays. Bottom left: one calibrated round-trip beam over the whole field of view. Bottom right: calibrated side lobes against the transmit step.

![Array: beam quality with real element errors](array_mc.png)

## The numbers

12 checks pass, 0 fail; 6 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Ideal array, steered 0°: side lobes, receive / round trip | -26.2 | dB | — | — | receive -13.1 dB; beam 12.9° receive, 8.6° round trip |
| Ideal array, steered 30°: side lobes, receive / round trip | -24.6 | dB | — | — | receive -12.3 dB; beam 14.1° receive, 10.7° round trip |
| Ideal array, steered 60°: side lobes, receive / round trip | -23.3 | dB | — | — | receive -11.7 dB; beam 25.7° receive, 18.8° round trip |
| Calibrated (±5 %, ±8°), steered 0°: round-trip side lobes, worst 5 % | -25.3 | dB | ≤ -20 | yes | median -25.8 dB; one image's ghost of a bright echo |
| Calibrated, steered 0°: receive-only side lobes, worst 5 % | -12.5 | dB | ≤ -10 | yes | one-ping imaging (wide transmit, receive beams only) relies on these |
| Calibrated, steered 0°: pointing error added by the element errors, worst 5 % | 0.16 | ° | ≤ 0.5 | yes | the ideal array already points 0.00° toward broadside (each outlet's own beam pulls it; fixed, so the imaging software corrects it with a table) |
| Calibrated (±5 %, ±8°), steered 30°: round-trip side lobes, worst 5 % | -24 | dB | ≤ -20 | yes | median -24.6 dB; one image's ghost of a bright echo |
| Calibrated, steered 30°: receive-only side lobes, worst 5 % | -11.8 | dB | ≤ -10 | yes | one-ping imaging (wide transmit, receive beams only) relies on these |
| Calibrated, steered 30°: pointing error added by the element errors, worst 5 % | 0.0885 | ° | ≤ 0.5 | yes | the ideal array already points 0.33° toward broadside (each outlet's own beam pulls it; fixed, so the imaging software corrects it with a table) |
| Calibrated (±5 %, ±8°), steered 60°: round-trip side lobes, worst 5 % | -22.8 | dB | ≤ -20 | yes | median -23.4 dB; one image's ghost of a bright echo |
| Calibrated, steered 60°: receive-only side lobes, worst 5 % | -11.3 | dB | ≤ -10 | yes | one-ping imaging (wide transmit, receive beams only) relies on these |
| Calibrated, steered 60°: pointing error added by the element errors, worst 5 % | 0.144 | ° | ≤ 0.5 | yes | the ideal array already points 1.10° toward broadside (each outlet's own beam pulls it; fixed, so the imaging software corrects it with a table) |
| Uncalibrated (±15 %, ±62°), steered 0°: round-trip side lobes, worst 5 % | -19.2 | dB | — | — | median -22.3 dB; receive-only worst 5 % -9.0 dB |
| Uncalibrated (±15 %, ±62°), steered 30°: round-trip side lobes, worst 5 % | -19.6 | dB | — | — | median -21.9 dB; receive-only worst 5 % -8.5 dB |
| Uncalibrated (±15 %, ±62°), steered 60°: round-trip side lobes, worst 5 % | -18.2 | dB | — | — | median -21.4 dB; receive-only worst 5 % -8.0 dB |
| 0.4 µs transmit steps, steered 0°: change of the round-trip side lobes (median) | 0 | dB | ≤ 1 | yes | delays rounded to the 10 MHz shift clock's grid (6° of phase) |
| 0.4 µs transmit steps, steered 30°: change of the round-trip side lobes (median) | 5.303e-04 | dB | ≤ 1 | yes | delays rounded to the 10 MHz shift clock's grid (6° of phase) |
| 0.4 µs transmit steps, steered 60°: change of the round-trip side lobes (median) | -0.271 | dB | ≤ 1 | yes | delays rounded to the 10 MHz shift clock's grid (6° of phase) |

## Assumptions

- Far field, single frequency (40 kHz); the waveguide's duct delays are taken as already compensated, their print tolerance is part of the phase spread.
- Element errors uniform and independent, transmit and receive drawn separately; Allevato's spreads were measured on Murata MA40S4S, ours (CUSP-TR80) are not yet known.
- Outlets radiate as square pistons in a rigid face; no coupling between ducts.
- Side lobes are taken outside a circle of 1.05 × the first-null radius of a uniform 8-element line around the peak; grid 161 × 161 in u-v (about 1° steps near broadside).

Run 2026-12-07 23:46 with Python (array factor, Monte Carlo) by `sim/run.py array_mc`. Testbench: `sim/array_beams.py`.
