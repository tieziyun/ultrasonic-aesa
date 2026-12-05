# Front waveguide: what it must do, and the recommended design

Written for: whoever designs and prints the waveguide that sits on the front of the panel. It assumes no
acoustics background. Numbers come from four places, marked in the text:

- **[board]**: measured from `kicad/aesa.kicad_pcb` (2026-12-05, after the buffer strip moved everything below the header row down 20 mm). Coordinates in mm, origin at the board's
  top-left corner, y pointing down, seen from the front.
- **[paper]**: from the published waveguides in [literature/README.md](literature/README.md).
- **[model]**: from the duct model `sim/waveguide.py`, reports
  [wg_ducts](../sim/reports/wg_ducts.md) and [wg_mic](../sim/reports/wg_mic.md). Textbook duct acoustics; it
  gives 9.7 dB for Darmstadt's published 80 mm duct, which measured about 10 dB.
- **[estimate]**: worked out here from textbook formulas.

Check [model] and [estimate] numbers with the test print (section 10) before relying on them.

**Contents:** 1 Why a waveguide · 2 What it adds, what it costs · 3 What is fixed on the board · 4 Requirements ·
5 Recommended design · 6 The MEMS mics · 7 Options · 8 Numbers at a glance · 9 What the board provides ·
10 How to test it · 11 Sources

## 1. Why a waveguide

The panel steers its beam electronically, like a radar. To do that without ghost images ("grating lobes"), the
elements must be at most **half a wavelength apart: λ/2 = 4.3 mm** at 40 kHz. The transducers are 9.8 mm wide and
sit **20 mm** apart on the board, so they cannot be that close. A waveguide fixes this: one small tube (duct) per
transducer carries the sound from the transducer to an outlet on a flat front face, and the **outlets** sit 4.1 mm
apart. To the outside world the array then looks like 64 tiny sources at λ/2.

Without it, at 20 mm pitch, a target straight ahead also shows up as ghosts at ±25° and ±59°
([literature/lambda_half_primer.md](literature/lambda_half_primer.md), section 3). The same duct carries the
echo back, so it works for transmit and receive.

This follows the TU Darmstadt 8×8 array (Allevato 2021; its waveguides: Rutsch 2019 and 2021), the closest
published design to this panel.

## 2. What it adds, what it costs

### 2.1 What the panel can do with it that it cannot do without it

| Use | Why it needs the waveguide |
|---|---|
| **3D imaging of a whole room from one ping** | One element (or a wide beam) pings; the FPGA forms every direction from the same 64 echoes at once. Darmstadt runs this at 29 frames/s over ±80°. Without the waveguide every object shows up 2–4 times (ghosts at ±25° and ±59°), so a room cannot be mapped |
| **Steering a beam to any angle** (±90° at 4.1 mm pitch) | The sound goes only where it is aimed: tracking one person or object, pinging one sector harder, and keeping sound away from people and pets in other directions (brief, section 10). Without it, part of every beam leaves through the ghost directions |
| **Passive acoustic camera without ghosts** | Compressed-air and gas leaks, electrical arcing and corona, and worn bearings hiss at 38–42 kHz. Listening only, the array places each source once, anywhere in the field |
| **Simple beamforming from 13 cm out** | A 33 mm face is in its far field beyond about 0.13 m (D²/λ), so plain steering delays work for hands and gestures at 0.2–1 m. The bare 160 mm panel is in its near field out to about 3 m, so indoors every point would need its own focusing delays |
| **A shorter blind zone** | Part of the transducer's 1.8 ms ring-down now passes inside the ducts, so the nearest target moves from about 0.31 m to about **0.2 m from the face** [estimate] |
| **Doppler in one chosen direction** (continuous wave in split mode) | Motion, breathing or air flow measured along a steered beam, with no ghost directions mixing in |
| **Mics at the face** (with the mic ducts of section 6) | The 8 wideband mics hear from the same plane as the outlets, with a clear view, so mic and array data line up |

Not a good fit, even with the waveguide: mid-air haptics and acoustic levitation need about 150 dB at a focus
from hundreds of elements, far beyond 64 elements behind ducts.

The waveguide comes off with a few screws (section 4.3), so the panel keeps both modes: **with it**, the
whole field without ghosts; **without it**, a 160 mm aperture with a 2.7° beam, sharp but with ghosts, useful
when the scene is known to lie in a narrow cone.

### 2.2 What it costs

| Cost | How much | Source |
|---|---|---|
| **Wider beam** | 13° wide (−3 dB) instead of 2.7°: at 3 m, objects closer than about 0.7 m side by side merge | [model] |
| **Weaker echo** | About **18 dB** weaker than the bare panel's main lobe: 12 dB because a 33 mm face gathers and focuses less sound than a 160 mm one (physics, not a defect), 6 dB friction (3 dB each way) | [model] |
| What that does to range | Indoors, little: beyond a few metres the air itself absorbs 2.6 dB/m of an echo, so 18 dB costs only about 25–35 % of the reach. Noise-limited estimates: imaging the whole field from one ping (fast), a person to about 12 m and a hand to about 6 m; a steered scan (one direction per ping, slow), a person to about 20 m and a hand to about 15 m. Clutter, side lobes and the transducer's 15 m rating cut these in practice; Darmstadt's similar system imaged 0.5–6 m | [model], from `sim/reports/rx_noise.md` |
| Delays to subtract | Each duct has its own length (96–133 mm), so the FPGA subtracts each one's delay and corrects it for temperature (section 5.4) | [model] |
| Height | About 10 cm on the front of the board | [model] |
| The mics' view | Partly hidden unless the mics get ducts too (section 6) | [model] |
| Dust | Open ducts collect dust: indoor use only. Rutsch's thesis covers clogging and protective films | [paper] |

## 3. What is fixed on the board

| Item | Value | Source |
|---|---|---|
| Board | 192 × 335 mm, 1.6 mm thick, 3 mm 45° bevels on the corners | [board] |
| Transducers | 64 × CUSP-TR80-15-2500-TH: can Ø9.8 mm, 7.0 mm tall, mesh top, 80° beam, on the **front**; leads soldered on the back | [board], datasheet |
| Transducer centres | 8 × 8 grid at **20.0 mm** pitch: x = 26, 46 … 166; y = 99.5, 119.5 … 239.5 | [board] |
| Array centre | x = 96.0, y = 169.5 | [board] |
| Array footprint | cans span x = 21.1 … 170.9, y = 94.6 … 244.4 (150 × 150 mm) | [board] |
| Element numbering | CH n sits at column (n−1)//8, row (n−1)%8: numbered down the columns from the top-left | [board], brief 9.1 |
| MEMS mic ports | 8 holes through the board, Ø0.5 mm, mics on the back: x = **8.45** (left) and **181.95** (right), y = 109.55, 149.55, 189.55, 229.55 | [board] |
| Mounting holes (M3) | corners (6, 6), (186, 6), (6, 329.1), (186, 329.1); **mid-sides (6, 169.5) and (186, 169.5), level with the array centre** | [board] |
| Other parts on the front | none. The through-hole headers and the jack sit at the top edge (y < 40), far from the array; their pins stick out a little on the front | [board] |

## 4. Requirements

Each requirement says why. "Must" items are needed for the panel to work; "should" items make it better or easier.

### 4.1 Acoustic

1. **Outlet pitch: must be 4.3 mm or less; 4.1 mm is better.** λ/2 depends on frequency and on the speed of sound,
   which falls in the cold. The transducers pass 39–41 kHz.

   | Outlet pitch | Steering without ghosts, 41 kHz, 10 °C | Beam width | Echo against 4.1 mm | Note |
   |---|---|---|---|---|
   | 4.1 mm | ±90° (no ghosts anywhere) | 13.3° | — | recommended; ±76° at 0 °C |
   | 4.3 mm | ±66° | 12.7° | +1.1 dB | Darmstadt's figure (λ/2 at 40 kHz, 20 °C) |
   | 4.6 mm | ±52° | 11.8° | +2.4 dB | if ±50° is enough |
   | 5.0 mm | ±40° | 10.9° | +4.1 dB | |

   [model] Rule: no ghosts up to angle θ when pitch ≤ λ / (1 + sin θ). A larger pitch gives a larger face, so a
   narrower beam and a stronger echo, but a smaller ghost-free field.
2. **Ducts must stay narrower than one sound mode allows wherever they bend.** Narrower than the cut-off, sound
   travels down a duct as one plain wave, and a bend only delays it. Wider, a bend stirs up sideways modes that
   scramble the phase and lose sound. Cut-off at 41 kHz, 0 °C [estimate]: **4.7 mm round, 4.0 mm square or
   rectangular** (longer side). The inlet (9.8 mm) is wider, so: **taper first, bend afterwards.**
3. **Inlet: must cover the transducer's face and seal to it.**
   - Each duct starts as a socket over one can (Ø9.8 mm, 0.2–0.3 mm clearance), with a soft gasket (foam or
     silicone ring) between the can's top and the duct.
   - The seal stops sound leaking into the neighbouring ducts.
   - The softness stops one transducer's vibration reaching the others through rigid plastic (mechanical
     crosstalk).
   - Darmstadt's plug-in assembly does this (Rutsch 2021) [paper].
4. **Walls between ducts: should be at least 0.8 mm and airtight** (two perimeters with a 0.4 mm FDM nozzle, or
   resin). Gaps let sound leak between ducts, which blurs the beam. At the face, thinner walls (0.5 mm in resin)
   make the outlets bigger: they then fill 77 % of the face instead of 65 %.
5. **Known delay per duct: must be equal or measured.** Sound takes 2.9 µs per mm of duct. A 1 mm length error is
   0.29 µs, or 42° of phase at 40 kHz. Either way, **calibrate every channel** after assembly (Mueller 2024):
   print tolerance alone (±0.2 mm) is ±8° of phase.
6. **Loss: should be under 6 dB one way.** [model] The recommended design loses **3.0 dB** on average (section 5.3).
7. **Flat front face: must be.** All 64 outlets end in one plane, square to the board. The beamforming assumes a
   flat array.
8. **Smooth, clear bores: should be.** FDM layer lines (0.1–0.2 mm) are far smaller than λ (8.6 mm) but add some
   friction; support material left inside a duct blocks it. Design the ducts to print without internal supports
   (outlets up).

### 4.2 Geometry

The transducers sit 20 mm apart, so the ducts must gather a 150 mm wide array into a 33 mm wide face.

- **The worst duct is a corner one.** It must move 55.7 mm sideways in x and in y, 78.7 mm diagonally, between
  inlet and outlet.
- **How steeply it leans sets the height.** Steeper is shorter (less friction) until the ducts crowd each other
  at mid-height, where they are leaning most and must narrow. Leans of 50–60° lose least [model]:

  | Largest lean of the corner duct (15 mm bends) | Height above the cans | Corner duct | Loss, corner duct |
  |---|---|---|---|
  | 40° | 129 mm | 156 mm | 3.9 dB |
  | 50° | 104 mm | 139 mm | 3.6 dB |
  | **55°** | **95 mm** | **133 mm** | **3.4 dB** |
  | 60° | 87 mm | 129 mm | 3.5 dB |
  | 70° | 74 mm | 123 mm | 3.5 dB, ducts 1.3 mm wide at mid-height |

- **Hold the ducts' order:** CH01 (top-left transducer seen from the front) must come out at the top-left outlet,
  and so on. The FPGA maps elements by position (brief 9.1); a swapped pair of ducts is a swapped pair of
  channels.

### 4.3 Mechanical

1. **The MEMS mic holes must stay open**, and the mics should keep a clear view: see section 6.
2. **Mounting (decided 2026-12-05): a light frame to the six existing M3 holes**, the four corners (6, 6),
   (186, 6), (6, 329.1), (186, 329.1) and the two mid-sides (6, 169.5), (186, 169.5), level with the array centre.
   - No new holes: inside the array each column's drive and receive lanes run its full height on the front copper
     (1.2 mm left between columns), and the margins carry the VIN trunk on the back (x ≈ 4.5 mm) and the TX
     trunk on the front (from x 11.5 mm).
   - The frame's arms stand on spacers of at least 3 mm: the front carries the solder joints of the through-hole
     parts on the back (ribbon headers along the top edge, the jack, the shunt header J9502 at the bottom left,
     the mic bus headers J9903/J9904 beside the mic columns).
3. **Location: the 64 sockets themselves.** Each socket fits over its can with 0.2–0.3 mm clearance, so the
   waveguide drops on in one position (Darmstadt's plug-in waveguide works the same way). No dowel holes.
   The front silkscreen shows the base outline with a mark at the CH01 corner (CH01 top left), and a ring
   around each mic hole for its duct's gasket.
4. **Material:**
   - PETG or ASA (the enclosure's material; PLA softens near 60 °C). The array area runs only a few degrees above
     room temperature, so PLA would also do, as Darmstadt used [paper].
   - Resin (SLA) prints the fine outlets most accurately, but is limited by build volume. The Antwerp group printed
     the fine part in resin and the outer frame by FDM [paper].
5. **Removable:** the panel must stay testable. The waveguide comes off with a few screws, and the transducers
   stay soldered.
6. **Nothing solid in front of the face.** Plastic reflects 40 kHz almost completely. Any grille or cover goes
   around the face, not over it.

## 5. Recommended design

### 5.1 Shape of one duct, from the transducer up

| Part | Length | Size | Why |
|---|---|---|---|
| Socket with gasket | 3 mm above the can | Ø9.8 mm | seals to the can (4.1 item 3) |
| **Straight taper** | 15 mm | Ø9.8 → Ø4.5 mm (a 10° cone), coaxial with the can | narrow enough to bend before bending; reflects only −23 dB [model] |
| **Bending part** | arc – straight lean – arc | Ø4.5 mm round while there is room; rectangular where neighbours crowd it (at least 2.3 mm across, at most 4.0 mm along) | stays single-mode, so the bends only delay the wave |
| Straight exit | 6 mm | onto a **3.3 mm square** outlet | every outlet ends perpendicular to the flat face |

### 5.2 How the 64 ducts fit together

- **Every duct follows the same curve, scaled to its own sideways travel.** The corner duct leans at most 55° with
  15 mm bend radii; a duct that moves half as far leans less. The bundle then converges evenly from 20 mm to
  4.1 mm pitch, and no duct crosses another.
- Heights [model]: the face stands **95 mm above the cans** (102 mm above the board). The corner ducts are 133 mm
  long, the centre ones 96 mm.
- Darmstadt's Bézier ducts work the same way (cubic curves, perpendicular at both ends) [paper]. A straight lean
  with short arcs is shorter for the same steepest lean.

![One row of ducts from the side](../sim/reports/wg_ducts.png)

*Plot: top left, loss against lean; bottom left, one row of the recommended design from the side.*

### 5.3 Loss budget, one way [model]

| Where | Loss |
|---|---|
| Wall friction | 2.3 dB (centre duct) – 3.2 dB (corner duct) |
| Taper reflection | 0.02 dB |
| Outlet reflection, all 64 firing (beam) | 0.2 dB (\|R\| = 0.21; one duct alone: 0.42, Rutsch measured 0.55) |
| **Total, average of 64 ducts** | **3.0 dB** straight ahead; 2.8 dB steered 45–60°; 3.6 dB steered 75° |

**A bench test of one duct will show about 10.5 dB, not 3 dB.** It compares one outlet with the bare transducer
on axis, and a 3.3 mm outlet spreads its sound over a much wider angle than the 9.8 mm transducer (80° beam). That
is not lost: in the array, the 64 outlets add up into the beam. Darmstadt's 80 mm duct measured about 10 dB the
same way [paper].

The unequal lengths make the 64 outputs differ by up to 2.2 dB [model]: on receive the calibration removes it; on
transmit it slightly raises the side lobes.

### 5.4 Unequal delays (option B)

- Corner and centre ducts differ by 37.5 mm, **109 µs** [model]. The FPGA subtracts each duct's delay: first from
  the CAD path lengths, then from the per-channel calibration (Mueller 2024). Darmstadt showed the beam is then
  the same as with equal-length ducts [paper].
- The delays scale with the speed of sound: corner against centre drifts 2.7° of phase per °C. The FPGA computes
  each delay as length / c(T), with T from sensor TEMP4 in the array area.

## 6. The MEMS mics

**The problem.** The mics sit on the back of the board and hear through 0.5 mm holes at x = 8.45 and 181.95, in
two columns of four beside the array. The waveguide's outer column of ducts rises 10–14 mm from those holes, so
[model]:
- each mic's view **toward the array is hidden beyond about 25°** from straight ahead (outward it stays clear to 90°);
- the duct wall, 5–10 mm from the hole, reflects sound back into it, comparable to the wavelength at 40–80 kHz
  (8.6–4.3 mm), so the mic's response gets peaks and dips.

**Option 1: leave them.** Keep the waveguide's base within its outline (x = 19.4 … 172.7 mm) and cover
the outer face near the mics with felt to stop the reflections. Straight ahead (±25°) nothing changes; beyond
that, only one column hears a source, so the left/right comparison is lost.

**Option 2, recommended: a duct for each mic.** Eight more ducts, from each mic hole to an outlet just outside the
8 × 8 outlets (two per side), printed with the rest. Nothing on the board changes.

| Mic duct (145 mm, 55° lean) | Average 20–80 kHz | 40 kHz | 80 kHz | Ripple | View at 80 kHz |
|---|---|---|---|---|---|
| **3.5 mm round** (recommended) | **−3.2 dB** | −2.9 dB | −6.6 dB | ±4 dB every 1.2 kHz | **±60°** |
| 3.5 mm, mouth flared to 5 mm | −1.0 dB | −1.2 dB | −2.7 dB | ±2.6 dB | ±37° |
| 2.5 mm round | −3.7 dB | −3.3 dB | −8.6 dB | ±4.5 dB | ±90° |
| 5 mm round | −2.9 dB | −3.0 dB | −4.1 dB | ±2.5 dB | ±37° |

[model] Against the same mic in its board hole. The ripple is the tube's own resonances (one every c / 2L): a
fixed pattern, removed by calibrating each mic once (Laurijssen 2024 did this). A wider mouth gathers more sound
but listens in a narrower cone at high frequency.

Details that matter:
- **Seal the duct to the board** with a thin gasket around the hole, and keep the duct 3.5 mm wide right down to
  it: do not narrow it to the hole's size. The Antwerp ducts, narrow cylinders taped to the board, cost up to about
  15 dB [paper].
- Gentle bends: above 50 kHz a 3.5 mm duct carries a second, sideways mode; the mic, centred at the closed end,
  hardly hears it, but sharp bends waste sound into it.
- The mic outlets sit beside the transmit outlets, so the mics hear every ping loudly: the FPGA ignores mic data
  while the array transmits (already in [fpga_developer_notes.md](fpga_developer_notes.md)).
- Direction finding with the mics gets coarser: the two columns end about 40 mm apart instead of 173 mm.

## 7. Options

| Option | What it means | For | Against |
|---|---|---|---|
| A. Equal-length ducts, flat face | Rutsch 2019, scaled to our 20 mm pitch | No delays to subtract; temperature moves all channels together | The inner ducts must meander 37 mm extra in a crowded space: more friction, harder to print |
| **B. Unequal-length ducts, flat face** (recommended, section 5) | Rutsch 2021: one smooth curve per duct, delays subtracted by the FPGA | Shortest ducts, least loss; easiest to print; Darmstadt's shortened waveguide gave about 5 dB more sound than its equal-length one [paper, thesis] | Per-duct delays from CAD plus calibration, corrected for temperature (TEMP4) |
| C. Smaller pitch on the board | Re-place the array at about 11–12 mm so the waveguide shrinks to Darmstadt's size | Short waveguide, low loss | The channel electronics no longer fit behind their elements; a new board layout. Not recommended |
| D. No waveguide: sparse spiral array | Allevato 2022/2023: transducers on an irregular spiral, ghosts smear into a low background | No waveguide at all; wide aperture, sharp beam | A different transducer layout on the board; a new board |

**Recommendation: B**, as in section 5. Print one row of 8 ducts first, including a corner duct (section 10).

## 8. Numbers at a glance

| Quantity | Value | Source |
|---|---|---|
| Wavelength at 40 kHz, 20 °C | 8.6 mm (λ/2 = 4.3 mm) | — |
| Outlet pitch | 4.1 mm (±90° without ghosts) | 4.1 item 1 |
| Outlets | 8 × 8, 3.3 mm square inside, 0.8 mm walls; face 33 mm wide | 5.1 |
| Inlet | socket over a Ø9.8 mm can, gasket, straight taper to Ø4.5 mm over 15 mm | 5.1 |
| Duct size in the bends | Ø4.5 mm round, or rectangular ≤ 4.0 mm along and ≥ 2.3 mm across | 5.1 [model] |
| Largest lean | 55° (corner duct), 15 mm bend radii | 5.2 [model] |
| Height | 95 mm above the cans | 5.2 [model] |
| Duct lengths | 96 mm (centre) to 133 mm (corner) | 5.2 [model] |
| Delay | 2.9 µs per mm; corner − centre 109 µs, drifting 2.7°/°C | 5.4 [model] |
| Loss one way | 3.0 dB average (beam); a single duct on a bench: about 10.5 dB on axis | 5.3 [model] |
| Beam | 13° wide; echo 18 dB below the bare panel's main lobe | 2.2 [model] |
| Mic ducts | 145 mm, 3.5 mm: −3 dB average, ±60° view at 80 kHz | 6 [model] |
| Base outline | x = 19.35 … 172.65, y = 92.85 … 246.15 mm (front silkscreen, CH01 corner marked) | 4.3 [board] |
| Mic holes | Ø0.5 mm at x = 8.45 / 181.95, y = 109.55 … 229.55; gasket rings Ø7 on the front silkscreen | 3 [board] |
| Mounting | frame to the six M3 holes: four corners and the mid-sides (6, 169.5), (186, 169.5); spacers ≥ 3 mm | 4.3 [board] |

## 9. What the board provides (decided 2026-12-05)

What the waveguide needs from the board is settled, so the waveguide can be designed after the board is made:

1. **Mounting:** the six existing M3 holes (no new ones), section 4.3 item 2.
2. **Location:** the sockets over the 64 cans (no dowel holes), section 4.3 item 3.
3. **Front silkscreen:** the base outline with the CH01 corner marked, "CH01"–"CH64" under the cans, and a
   gasket ring around each mic hole (drawn by `scripts/place.py`, `waveguide_silk`).

The mic ducts need nothing more: the front of the board around the mic holes is free of parts.

## 10. How to test it

1. **Test print, one row:** 8 ducts in a line, from a corner duct to a centre one, on a flat plate with sockets
   at 20 mm, plus one mic duct.
2. **Loss and delay per duct:** drive one transducer through its duct and listen with a reference mic at a fixed
   distance, on axis, then without the duct. Expect about 10.5 dB on axis (section 5.3); the time shift is the
   delay (2.9 µs per mm).
3. **Crosstalk:** drive one transducer and listen at the neighbouring outlets. Aim for at least 20 dB below the
   driven one [estimate].
4. **Mic duct:** a broadband sweep (20–80 kHz) from a fixed speaker, with and without the duct. Expect about
   −3 dB on average and a ripple every 1.2 kHz (section 6).
5. **On the panel:** measure every channel's delay and gain against a far reflector (Mueller 2024), store the
   table for the FPGA, then check a beam pattern for ghosts by steering across a point reflector.

## 11. Sources

- G. Allevato et al., "Real-Time 3-D Imaging Using an Air-Coupled Ultrasonic Phased-Array", IEEE TUFFC 68(3),
  2021: the 8×8 array this panel follows. [DOI](https://doi.org/10.1109/TUFFC.2020.3005292)
- M. Rutsch et al., "Wave propagation in an acoustic waveguide for ultrasonic phased arrays", IEEE IUS 2019: 64
  equal-length ducts, 80 mm, 10 mm inlet to 3.4 mm outlet, PLA.
  [digest](https://ewh.ieee.org/conf/ius/2019/media/files/0315.pdf)
- M. Rutsch et al., "Waveguide for air-coupled ultrasonic phased-arrays with propagation time compensation and
  plug-in assembly", JASA 150, 2021: cubic Bézier ducts of unequal length on one PCB; with the delays subtracted,
  the same beam as equal-length ducts, sound level within 2 dB; outlet reflection 0.55.
  [free copy](https://doi.org/10.26083/tuprints-00027708)
- M. Rutsch, "Duct acoustics for air-coupled ultrasonic phased arrays", doctoral thesis, TU Darmstadt, 2023:
  losses dominated by the outlet's wide beam; a shortened waveguide gave about 5 dB more sound than the
  equal-length reference; clogging and protective films. [TUprints](https://tuprints.ulb.tu-darmstadt.de/23129)
- C. Haugwitz et al., "A 220 kHz Air-Coupled Spiral Ultrasonic Phased Array Using Waveguides", IEEE IUS 2024:
  quotes about 10 dB per duct for Darmstadt's 40 kHz waveguide; at 220 kHz, 35 dB.
  [author copy](https://d-nb.info/1371701288/34)
- D. Laurijssen et al., "Broadband MEMS Microphone Arrays with Reduced Aperture Through 3D-Printed Waveguides",
  2024 (resin inset in an FDM frame, up to about 15 dB, per-mic calibration):
  [stored here](literature/Laurijssen_2024_MEMS_arrays_3D-printed_waveguides_arXiv-2406.07663.pdf)
- T. Müller et al., calibration of air-coupled ultrasonic arrays, 2024:
  [stored here](literature/Mueller_2024_calibration_air-coupled_arrays_arXiv-2406.14355.pdf)
- G. Allevato et al., sparse spiral arrays without a waveguide, IEEE OJ-UFFC 2022 and 2023: option D.
  [2022](https://doi.org/10.1109/OJUFFC.2022.3142710), [2023](https://doi.org/10.1109/OJUFFC.2023.3303132)
- Duct formulas (mode cut-off, wall friction, radiation impedance): L. E. Kinsler et al., *Fundamentals of
  Acoustics*, chapters on waveguides, radiation and absorption; A. D. Pierce, *Acoustics*.
