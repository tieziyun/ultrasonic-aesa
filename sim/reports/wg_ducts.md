# Waveguide: which duct shape loses least, and what does it cost?

**Question:** How much sound does the front waveguide lose, which shape and pitch lose least, and what does the smaller face cost the beam?

**Answer (PASS):** About **3.0 dB one way** on average (corner duct 3.4 dB, centre 2.8 dB), inside the 6 dB budget, for ducts that lean up to 55° with 15 mm bends, stay 4.5 mm round (single-mode) through the bends and end as 3.3 mm squares at a 4.1 mm pitch: the waveguide stands 95 mm above the cans. The bigger cost is not friction but the smaller face: 33 mm instead of 160 mm makes the beam 13° wide and an echo 18 dB weaker than the bare panel's (ghost-ridden) main lobe; a target seen at 5 m is then seen to about 2.5 m.

## Why it matters

The waveguide gathers the 64 transducers (20 mm apart) into outlets 4.1 mm apart so the beam steers without ghosts. Its ducts lose sound by friction and reflections, and the smaller face widens the beam. The design has to balance steering range, loss, height and printability.

## What is simulated

Every duct follows the corner duct's curve scaled to its own sideways travel (no duct crosses another): a straight 3 mm socket, a 15 mm taper from 9.8 to 4.5 mm, then arc - straight lean - arc, then a 6 mm straight exit onto the square outlet. Where neighbours crowd it the duct turns rectangular, never wider than one sound mode allows. Swept: the corner duct's largest lean, its bend radius, and the outlet pitch.

## How to read the plot

Top left: loss one way of the corner (longest) duct against its largest lean, for four bend radii; the dashed line is the centre duct. Top right: waveguide height and corner duct length (and the narrowest duct dimension, ×20). Bottom left: one row of the chosen design from the side. Bottom right: outlet pitch against the steering range without ghosts (blue) and the echo against the bare panel (red).

![Waveguide: which duct shape loses least, and what does it cost?](wg_ducts.png)

## The numbers

9 checks pass, 0 fail; 26 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Corner duct (longest): loss one way, all 64 firing | 3.36 | dB | ≤ 6 | yes | wall friction 3.20 dB, the rest reflections; requirement 3.1.6 |
| Centre duct (shortest): loss one way | 2.77 | dB | ≤ 6 | yes | wall friction 2.27 dB |
| All 64 ducts, beam straight ahead: average loss | 2.95 | dB | ≤ 6 | yes |  |
| Beam steered 45°: average loss | 2.74 | dB | ≤ 6 | yes |  |
| Beam steered 60°: average loss | 2.78 | dB | ≤ 6 | yes |  |
| Beam steered 75°: average loss | 3.55 | dB | ≤ 6 | yes | the face matches the air less well at grazing angles |
| Largest duct size in the bends | 4.5 | mm | ≤ 4.74 | yes | round diameter: one sound mode only below 4.74 mm at 41 kHz, 0 °C, so the bends only delay the wave |
| Narrowest duct dimension (mid-height, where the ducts lean most) | 2.29 | mm | ≥ 2 | yes | stays open when printed (0.4 mm nozzle or resin) and adds little friction |
| Taper 9.8 → 4.5 mm over 15 mm: reflection | -22.8 | dB | ≤ -20 | yes | |R| = 0.073: the inlet hardly notices the narrowing |
| Outlet reflection, one duct alone | 0.419 |  | — | — | |R|; Rutsch measured 0.55 on a 3.4 mm outlet |
| Outlet reflection, all 64 firing together | 0.214 |  | — | — | |R|: the 3.3 mm square outlets fill 65 % of the face |
| Waveguide height above the cans | 94.7 | mm | — | — |  |
| Corner duct length | 133 | mm | — | — |  |
| Centre duct length | 95.7 | mm | — | — |  |
| Delay difference corner − centre | 109 | µs | — | — | 37.5 mm; the FPGA subtracts each duct's delay (option B) |
| That difference's phase drift | 2.68 | °/°C | — | — | corrected from TEMP4 as delay = length / c(T) |
| Output spread between the 64 ducts | 2.22 | dB | — | — | unequal lengths sit differently on the outlet's small reflection; calibrated out on receive |
| One duct on its own, on axis, against the bare transducer | 10.5 | dB | — | — | what a bench test of one duct shows; the same model gives 9.7 dB for Rutsch's 80 mm duct, published about 10 dB |
| Beam width (−3 dB), waveguide | 13.3 | ° | — | — | face 32.8 mm wide; the bare panel's 160 mm gives 2.7° but with ghosts |
| Array gain one way: waveguide − bare panel | -6.13 | dB | — | — | a smaller face makes a wider beam; physics, not friction |
| Echo from a small target: waveguide − bare panel | -18.2 | dB | — | — | two-way: gain on transmit and receive, plus friction both ways |
| Reach for a target the bare panel sees at 5 m | 2.54 | m | — | — | 1/r⁴ spreading and 1.3 dB/m air absorption; at 2 m: 0.84 m |
| Beam width steered 45° / 60° / 75° | 26.6 | ° | — | — | value at 60°; 19° at 45°, 51° at 75° (the face looks narrower) |
| Reach, waveguide, steered scan (one direction per ping): wall | 33.1 | m | — | — | noise-limited, echo 15 dB above noise; 129 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, steered scan (one direction per ping): person (target strength about −12 dB) | 21.9 | m | — | — | noise-limited, echo 15 dB above noise; 129 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, steered scan (one direction per ping): hand or 5 cm ball (about −38 dB) | 14.6 | m | — | — | noise-limited, echo 15 dB above noise; 129 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, wide ping (all 64, whole field per ping): wall | 26.9 | m | — | — | noise-limited, echo 15 dB above noise; 111 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, wide ping (all 64, whole field per ping): person (target strength about −12 dB) | 16.7 | m | — | — | noise-limited, echo 15 dB above noise; 111 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, wide ping (all 64, whole field per ping): hand or 5 cm ball (about −38 dB) | 10.1 | m | — | — | noise-limited, echo 15 dB above noise; 111 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, single-element ping (whole field per ping): wall | 20.8 | m | — | — | noise-limited, echo 15 dB above noise; 93 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, single-element ping (whole field per ping): person (target strength about −12 dB) | 12 | m | — | — | noise-limited, echo 15 dB above noise; 93 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, waveguide, single-element ping (whole field per ping): hand or 5 cm ball (about −38 dB) | 6.31 | m | — | — | noise-limited, echo 15 dB above noise; 93 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, bare panel, steered scan (with ghosts): wall | 39.5 | m | — | — | noise-limited, echo 15 dB above noise; 147 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, bare panel, steered scan (with ghosts): person (target strength about −12 dB) | 27.4 | m | — | — | noise-limited, echo 15 dB above noise; 147 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |
| Reach, bare panel, steered scan (with ghosts): hand or 5 cm ball (about −38 dB) | 19.6 | m | — | — | noise-limited, echo 15 dB above noise; 147 dB at 1 m on the reference reflector. Not counted: clutter, side lobes, the transducer's 15 m rating |

## Assumptions

- Textbook duct acoustics, not a field simulation (`sim/waveguide.py`): plane waves in ducts below the first cross-mode cut-off, so bends only delay the wave; ducts as lossy transmission lines in short steps.
- Wall friction: Kirchhoff's formula for smooth walls at 20 °C. FDM layer lines and rough resin add some; the test print measures it.
- Outlet: a flanged piston when one duct radiates alone; a plane wave leaving the face (ρc per cell area, divided by cos(steer angle)) when all 64 fire as a beam.
- Transducer: a 9.8 mm piston (80° beam) matched to its own inlet; the spread between ducts uses a velocity-driven transducer instead.
- Array gain: 4π × face area / λ² for the waveguide (λ/2 outlets), 64 × the element's directivity for the bare panel. Ghost (grating) lobes of the bare panel are not counted against it.
- Mic duct: closed at the mic (its port and cavity are tiny), the mouth radiating into a flanged-piston impedance; the reference is the same mic in its board hole, both seeing the blocked pressure of a baffle.
- Check of the model: the same formulas give 9.7 dB for Rutsch's published 80 mm duct (measured about 10 dB).

Run 2026-12-05 21:23 with Python (textbook duct acoustics) by `sim/run.py wg_ducts`. Testbench: `sim/waveguide.py`.
