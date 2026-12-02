# What λ/2 means: a short primer on phased arrays

Written for: the designer of this panel, coming to phased arrays from electronics. Radar and this sonar use the
same mathematics; only the wave is different (radio instead of sound).

## 1. Wavelength

A wave repeats every wavelength λ (lambda):

> λ = speed / frequency

| Wave | Speed | Frequency | λ |
|---|---|---|---|
| This panel: sound in air | 343 m/s | 40 kHz | **8.6 mm** |
| Car radar | 3 × 10⁸ m/s | 77 GHz | 3.9 mm |
| Motion-sensor radar | 3 × 10⁸ m/s | 24 GHz | 12.5 mm |

So a 40 kHz sonar has about the same wavelength as a 24 GHz radar, and the same array sizes and rules apply.
Half a wavelength, **λ/2, is 4.3 mm** here.

## 2. How a phased array steers without moving

Each element sends (or hears) the same wave. Echoes from a target off to one side reach the elements at
slightly different times: the far element hears it later, by the extra path

> extra path = d · sin θ

where d is the element spacing and θ the direction. The array "looks" towards θ by delaying each element's
signal to cancel exactly that extra path, then adding all channels: signals from θ add up in step (a strong
beam), signals from elsewhere arrive out of step and largely cancel. The FPGA does this delay-and-sum for many
directions at once, from one ping.

For a single frequency, a delay is the same as a phase shift: one wavelength of path is one full cycle (360°).
That is where the "phase" in phased array comes from.

## 3. Why the spacing must be at most λ/2

A phase can only be known modulo 360°. If the element spacing d is larger than λ/2, there are other directions
θ' whose path difference differs by a whole number of wavelengths. To the array they look identical to θ:

> sin θ' = sin θ ± m · λ / d    (m = 1, 2, …)

Any such θ' that exists (|sin θ'| ≤ 1) is a **grating lobe**: a full-strength copy of the beam pointing
somewhere else. An echo from θ' is then indistinguishable from one at θ: a ghost target.

- With **d = λ/2**, the nearest copy sits at sin θ' = sin θ ± 2, which is outside ±90° for every steering angle
  up to ±90°. No ghosts anywhere. That is the λ/2 rule ([MIT LL lecture 6](MIT-LL_radar_course_L06_antennas_phased_arrays.pdf):
  "To scan over all space without grating lobes, keep element separation d < λ/2").
- It is the spatial version of the sampling theorem: just as a signal needs two samples per cycle in time, a
  wave front needs two elements per wavelength across the array.

![Grating lobes for three spacings](figures/lambda_half_grating_lobes.png)

*8 elements at 40 kHz, steered straight ahead (blue) and to 30° (orange). Top: 4.3 mm (λ/2), one beam only. Middle:
11 mm, about as close as the Ø9.8 mm transducers can sit: ghosts at ±51° already when looking straight ahead.
Bottom: 20 mm, this board's pitch: ghosts every 25°. Script: [figures/make_grating_lobes.py](figures/make_grating_lobes.py).*

| Spacing | Ghost directions when looking straight ahead | Steering range without ghosts |
|---|---|---|
| 4.3 mm (λ/2) | none | ±90° |
| 6 mm (0.7 λ, smallest SMD transducer) | none | about ±25° |
| 11 mm (1.3 λ) | ±51° | none (ghosts appear at once) |
| 20 mm (2.3 λ, this board) | ±25°, ±59° | none |

This is why the panel needs the waveguide: its transducers are 9.8 mm wide, so they cannot be 4.3 mm apart, but
the waveguide's outlets can.

## 4. The other numbers that follow from λ

- **Beam width** (how sharp the image is) ≈ 0.89 · λ / (N · d) radians straight ahead: 8 elements at 4.3 mm
  give about 13°. A wider array (larger N · d) gives a sharper beam; it widens by 1/cos θ when steered off-axis.
  So a large aperture wants wide spacing and "no ghosts" wants tight spacing: with a fixed number of elements
  they conflict. Sparse spiral arrays are one compromise (wide aperture, irregular spacing, so the ghosts smear
  into a low background instead of full copies).
- **Range resolution** (depth) = speed / (2 × bandwidth): the transducers' 2 kHz bandwidth gives about 8.6 cm.
  It has nothing to do with the array; only the pulse length matters.
- **Doppler** (motion): a target moving at v towards the array shifts the echo by f_d = 2 v / λ: about 233 Hz
  per m/s here. The phase of the echo moves by 360° for every λ/2 = 4.3 mm of motion, which is why breathing
  (millimetres) is easy to see in continuous-wave mode.
- **Far field**: the simple beam formulas hold beyond about 2 D² / λ (D = array width): about 0.3 m for the
  34 mm waveguide aperture (0.4 m across its diagonal). Closer than that the array must focus, not just steer.

## 5. Where to read more

See [README.md](README.md) in this folder: the MIT Lincoln Laboratory radar lectures for the basics (lecture 6
for antennas and phased arrays), then the TU Darmstadt papers for this exact kind of array and its waveguide.
