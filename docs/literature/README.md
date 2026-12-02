# Literature

Background reading for the panel: phased-array basics, and the published work on 40 kHz air-coupled arrays and
their waveguides that this design follows. Collected 2026-12-01.

The repository is public, so a PDF is stored here only when its licence allows sharing (Creative Commons).
Everything else is linked; most of the linked papers can be read free at the link.

## Start here

1. [lambda_half_primer.md](lambda_half_primer.md): what λ/2 means, why the waveguide is needed, with this panel's
   numbers and a figure. Written for this project.
2. MIT Lincoln Laboratory, *Introduction to Radar Systems*, lecture 6 (antennas and phased arrays), below.
3. Allevato et al. 2021 (the 8×8 array this design follows), then the waveguide papers.

## Stored here

| File | What it is | Why it matters here | Licence |
|---|---|---|---|
| [MIT-LL_radar_course_L01_introduction.pdf](MIT-LL_radar_course_L01_introduction.pdf) | Lincoln Laboratory radar course, lecture 1: what a radar measures and how | The basic ideas behind pulse-echo imaging | CC BY-NC-SA 4.0 (MIT OpenCourseWare RES.LL-001) |
| [MIT-LL_radar_course_L06_antennas_phased_arrays.pdf](MIT-LL_radar_course_L06_antennas_phased_arrays.pdf) | Lecture 6: antennas, beam width, phased arrays, grating lobes | The λ/2 rule and why arrays steer; same mathematics as this sonar | CC BY-NC-SA 4.0 |
| [MIT-LL_radar_course_L08_doppler_signal_processing.pdf](MIT-LL_radar_course_L08_doppler_signal_processing.pdf) | Lecture 8: moving-target indication and pulse-Doppler processing | Doppler and continuous-wave modes (motion, breathing) | CC BY-NC-SA 4.0 |
| [Laurijssen_2024_MEMS_arrays_3D-printed_waveguides_arXiv-2406.07663.pdf](Laurijssen_2024_MEMS_arrays_3D-printed_waveguides_arXiv-2406.07663.pdf) | University of Antwerp (eRTIS group): 3D-printed (resin) waveguides that shrink a MEMS-microphone array's pitch | A second, independent waveguide design; printing and measured results | CC BY-NC-ND 4.0 (arXiv) |
| [Mueller_2024_calibration_air-coupled_arrays_arXiv-2406.14355.pdf](Mueller_2024_calibration_air-coupled_arrays_arXiv-2406.14355.pdf) | TU Darmstadt: calibrating air-coupled ultrasonic arrays for 3D imaging (per-channel gain and phase errors) | Every waveguide duct adds its own delay; this is how to measure and remove it | CC BY-NC-ND 4.0 (arXiv preprint; journal version in *Signal Processing* 2024, CC BY) |

Course source: [MIT OpenCourseWare RES.LL-001](https://ocw.mit.edu/courses/res-ll-001-introduction-to-radar-systems-spring-2007/)
and [Lincoln Laboratory's course page](https://www.ll.mit.edu/outreach/introduction-radar-systems) (all ten
lectures).

## Linked (read at the link)

### The array this design follows (TU Darmstadt, Kupnik group)

| Paper | What it shows | Access |
|---|---|---|
| Allevato et al., "Real-Time 3-D Imaging Using an Air-Coupled Ultrasonic Phased-Array", *IEEE TUFFC* 68(3), 2021 ([DOI](https://doi.org/10.1109/TUFFC.2020.3005292), [abstract](https://pubmed.ncbi.nlm.nih.gov/32746193/)) | 8×8 transceivers at 40 kHz behind a waveguide to λ/2: ±80° field of view, 0.5–3 m, 29 frames/s from one ping | Paywalled |
| Allevato et al., "3D imaging method for an air-coupled 40 kHz ultrasound phased-array" (8 pages, [PDF](https://d-nb.info/1214848524/34)) | The imaging method of the 8×8 array: one ping, receive beamforming into many directions at once | Free (no licence stated, so not stored) |
| Allevato et al., "Air-Coupled Ultrasonic Spiral Phased Array for High-Precision Beamforming and Imaging", *IEEE OJ-UFFC*, 2022 ([DOI](https://doi.org/10.1109/OJUFFC.2022.3142710)) | Sparse spiral layout without a waveguide: sharper beam, wide field of view | Free (CC BY) |
| Allevato et al., "Two-Scale Sparse Spiral Array Design for 3D Ultrasound Imaging in Air", *IEEE OJ-UFFC*, 2023 ([DOI](https://doi.org/10.1109/OJUFFC.2023.3303132)) | 64-element spiral prototype: up to 2.3° resolution, ±80°, 0.2 to 5 m and more | Free (CC BY) |
| G. Allevato, doctoral thesis on 3D in-air sonar, TU Darmstadt, 2023 ([TUprints](https://tuprints.ulb.tu-darmstadt.de/24425)) | The whole system: arrays, imaging methods, measurements | Free |

### Waveguides

| Paper | What it shows | Access |
|---|---|---|
| Rutsch et al., "Wave propagation in an acoustic waveguide for ultrasonic phased arrays", IEEE IUS 2019 ([4-page digest](https://ewh.ieee.org/conf/ius/2019/media/files/0315.pdf), [DOI](https://doi.org/10.1109/ULTSYM.2019.8926307)) | 64 equal-length ducts, 80 mm long, 10 mm inlet to 3.4 mm outlet, for MA40S4S transducers; printed in PLA | Digest free; full paper paywalled |
| Rutsch et al., "Waveguide for air-coupled ultrasonic phased-arrays with propagation time compensation and plug-in assembly", *JASA* 150, 2021 ([DOI](https://doi.org/10.1121/10.0006969), [free copy](https://doi.org/10.26083/tuprints-00027708)) | Curved (Bézier) ducts of unequal length with a flat input: about 5 dB louder, delays compensated in software, faster assembly | Free copy at TUprints |
| M. Rutsch, doctoral thesis on duct acoustics for waveguides, TU Darmstadt, 2023 ([TUprints](https://tuprints.ulb.tu-darmstadt.de/23129)) | Models and measurements of duct loss, bends, length; clogging and water resistance | Free |
| A. Jäger, doctoral thesis, TU Darmstadt ([TUprints](https://tuprints.ulb.tu-darmstadt.de/id/eprint/9005)) | The 8×8 air-coupled array built on a 3D-printed waveguide | Free |
| Jäger et al., "Non-contact ultrasound with optimum electronic steering angle to excite Lamb waves in thin metal sheets", IEEE IUS 2019 ([4-page digest](https://ewh.ieee.org/conf/ius/2019/media/files/0405.pdf)) | The waveguide array used for contactless stress measurement in steel sheets | Digest free |
| "A 220 kHz Air-Coupled Spiral Ultrasonic Phased Array Using Waveguides" (TU Dresden) ([record](https://fis.tu-dresden.de/portal/en/publications/a-220-khz-aircoupled-spiral-ultrasonic-phased-array-using-waveguides(7adc6afb-094b-410c-8bdc-77af36a1e0fc).html)) | Equal-length tapered waveguides on a spiral layout at 220 kHz: 9° beam, −10 dB side lobes | Record only |

### Phased-array basics (other)

| Source | What it is | Access |
|---|---|---|
| Analog Devices, "Phased Array Antenna Patterns, Part 1: Linear Array Beam Characteristics and Array Factor", *Analog Dialogue* 54(2), 2020 ([article](https://www.analog.com/en/resources/analog-dialogue/articles/phased-array-antenna-patterns-part1.html)) | Clear introduction to steering, beam width and the d > λ/2 limit, for electronics engineers | Free |
| Wikipedia, [Phased array](https://en.wikipedia.org/wiki/Phased_array) and [Grating lobes](https://en.wikipedia.org/wiki/Grating_lobes) | Quick overviews | Free |

The TU Darmstadt repository (TUprints) blocks automated downloads, so its free PDFs are linked rather than
stored. The CC BY papers may be downloaded by hand from their links and added here.
