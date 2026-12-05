# Waveguide: what would a duct do to a MEMS mic?

**Question:** If each MEMS mic listens through its own duct to the waveguide's front face, how much signal does it lose, and how much view does it gain?

**Answer (PASS):** A 145 mm duct of 3.5 mm costs the mic about **3 dB on average** over 20–80 kHz (-2.9 dB at 40 kHz, -6.6 dB at 80 kHz) and adds a ±4 dB ripple every 1.2 kHz (the tube's resonances; calibrated once per mic). In return the mic sees ±60° at 80 kHz from the front face instead of being hidden beyond 26° toward the array. Flaring the mouth to 5 mm wins back the loss (-1.0 dB) but narrows the view at 80 kHz to ±37°.

## Why it matters

Without a duct, the waveguide's body hides part of each mic's view, and its wall sits a few mm from the mic hole. A duct to the front face clears the view but filters the mic's 20–80 kHz band.

## What is simulated

A 145 mm duct from the mic hole to an outlet beside the 8 × 8 outlets (the same 55° lean as the transducer ducts), closed at the mic. Five versions: 3.5 mm, 2.5 mm, 5 mm, 3.5 mm with a flared mouth, and 3.5 mm with a damping screen in the mouth.

## How to read the plot

Pressure at the mic against the same mic without a duct, over frequency. Thick lines: averaged over 2 kHz; thin lines: the fine ripple of the tube's resonances. Shaded: the 20–80 kHz band the mics are used for.

![Waveguide: what would a duct do to a MEMS mic?](wg_mic.png)

## The numbers

2 checks pass, 0 fail; 16 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Without a duct: view toward the array hidden beyond | 26 | ° | — | — | the waveguide's outer column of ducts, seen from the mic holes at x = 8.45 / 181.95 |
| uniform 3.5 mm: average change 20–80 kHz | -3.19 | dB | — | — | 40 kHz -2.9 dB, 80 kHz -6.6 dB (2 kHz averages) |
| uniform 3.5 mm: ripple (5–95 % of the band) | 7.65 | dB | — | — | peaks and dips every 1.2 kHz: the duct's own resonances |
| uniform 3.5 mm: view at 80 kHz (−6 dB half-angle) | 59.8 | ° | — | — |  |
| 3.5 mm, mouth flared to 5 mm over 15 mm: average change 20–80 kHz | -1.03 | dB | — | — | 40 kHz -1.2 dB, 80 kHz -2.7 dB (2 kHz averages) |
| 3.5 mm, mouth flared to 5 mm over 15 mm: ripple (5–95 % of the band) | 5.21 | dB | — | — | peaks and dips every 1.2 kHz: the duct's own resonances |
| 3.5 mm, mouth flared to 5 mm over 15 mm: view at 80 kHz (−6 dB half-angle) | 37.2 | ° | — | — |  |
| uniform 2.5 mm (one mode up to 80 kHz): average change 20–80 kHz | -3.73 | dB | — | — | 40 kHz -3.3 dB, 80 kHz -8.6 dB (2 kHz averages) |
| uniform 2.5 mm (one mode up to 80 kHz): ripple (5–95 % of the band) | 8.99 | dB | — | — | peaks and dips every 1.2 kHz: the duct's own resonances |
| uniform 2.5 mm (one mode up to 80 kHz): view at 80 kHz (−6 dB half-angle) | 90 | ° | — | — |  |
| uniform 5 mm: average change 20–80 kHz | -2.85 | dB | — | — | 40 kHz -3.0 dB, 80 kHz -4.1 dB (2 kHz averages) |
| uniform 5 mm: ripple (5–95 % of the band) | 5.06 | dB | — | — | peaks and dips every 1.2 kHz: the duct's own resonances |
| uniform 5 mm: view at 80 kHz (−6 dB half-angle) | 37.2 | ° | — | — |  |
| 3.5 mm + a resistive screen (ρc/S) in the mouth: average change 20–80 kHz | -7.24 | dB | — | — | 40 kHz -6.9 dB, 80 kHz -10.0 dB (2 kHz averages) |
| 3.5 mm + a resistive screen (ρc/S) in the mouth: ripple (5–95 % of the band) | 6.09 | dB | — | — | peaks and dips every 1.2 kHz: the duct's own resonances |
| 3.5 mm + a resistive screen (ρc/S) in the mouth: view at 80 kHz (−6 dB half-angle) | 59.8 | ° | — | — |  |
| Recommended (uniform 3.5 mm): loss at 80 kHz | 6.64 | dB | ≤ 8 | yes | the top of the mics' band, where friction is highest |
| Recommended: view at 80 kHz | 59.8 | ° | ≥ 45 | yes | against 26° toward the array without a duct |

## Assumptions

- Textbook duct acoustics, not a field simulation (`sim/waveguide.py`): plane waves in ducts below the first cross-mode cut-off, so bends only delay the wave; ducts as lossy transmission lines in short steps.
- Wall friction: Kirchhoff's formula for smooth walls at 20 °C. FDM layer lines and rough resin add some; the test print measures it.
- Outlet: a flanged piston when one duct radiates alone; a plane wave leaving the face (ρc per cell area, divided by cos(steer angle)) when all 64 fire as a beam.
- Transducer: a 9.8 mm piston (80° beam) matched to its own inlet; the spread between ducts uses a velocity-driven transducer instead.
- Array gain: 4π × face area / λ² for the waveguide (λ/2 outlets), 64 × the element's directivity for the bare panel. Ghost (grating) lobes of the bare panel are not counted against it.
- Mic duct: closed at the mic (its port and cavity are tiny), the mouth radiating into a flanged-piston impedance; the reference is the same mic in its board hole, both seeing the blocked pressure of a baffle.
- Check of the model: the same formulas give 9.7 dB for Rutsch's published 80 mm duct (measured about 10 dB).

Run 2026-12-05 21:23 with Python (textbook duct acoustics) by `sim/run.py wg_mic`. Testbench: `sim/waveguide.py`.
