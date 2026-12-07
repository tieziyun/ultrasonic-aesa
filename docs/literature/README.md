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
| [Laurijssen_2024_MEMS_arrays_3D-printed_waveguides_arXiv-2406.07663.pdf](Laurijssen_2024_MEMS_arrays_3D-printed_waveguides_arXiv-2406.07663.pdf) | University of Antwerp (eRTIS group): 3D-printed (resin) waveguides that shrink a MEMS-microphone array's pitch | A second, independent waveguide design: 30 cylindrical ducts (pitch 3.8 → 1.8 mm), an SLA inset in an FDM frame. Measured: the ducts cost up to about 15 dB and need a per-mic transfer-function calibration, after which the beam matches the simulation and the grating lobes above 45 kHz are gone | CC BY-NC-ND 4.0 (arXiv) |
| [Mueller_2024_calibration_air-coupled_arrays_arXiv-2406.14355.pdf](Mueller_2024_calibration_air-coupled_arrays_arXiv-2406.14355.pdf) | TU Darmstadt: calibrating air-coupled ultrasonic arrays for 3D imaging (per-channel gain and phase errors) | Every waveguide duct adds its own delay; this is how to measure and remove it | CC BY-NC-ND 4.0 (arXiv preprint; journal version in *Signal Processing* 2024, CC BY) |
| [Jaeger_2019_airborne_ultrasound_phased_arrays_thesis.pdf](Jaeger_2019_airborne_ultrasound_phased_arrays_thesis.pdf) | A. Jäger, *Airborne ultrasound phased arrays*, doctoral thesis, TU Darmstadt, 2019 (116 pages) | **Start with this one.** The 8×8 40 kHz array on a 3D-printed waveguide: transducers, waveguide, transmit and receive electronics (T/R switch, variable-gain amplifier, ADC), GPU signal processing, characterisation (6 m range, 12° lateral resolution, about 1 m blind zone with every element transmitting and receiving) | CC BY-NC-ND 4.0 DE (TUprints 9005) |
| [Rutsch_2023_duct_acoustics_waveguides_thesis.pdf](Rutsch_2023_duct_acoustics_waveguides_thesis.pdf) | M. Rutsch, *Duct acoustics for air-coupled ultrasonic phased arrays*, doctoral thesis, TU Darmstadt, 2023 (149 pages) | How waveguides behave and how to design them: the duct inlet must be perpendicular to the duct's centre line (otherwise higher modes); losses about 10 dB, mostly diffraction at the small outlet; shortening the ducts from 80 to 28 mm gave +5 dB and a 57 % smaller blind zone; a duct's level swings ±4.8 dB over −25 to 75 °C; unequal duct lengths are fully corrected by delays; a hydrophobic fabric over the outlets gives IPx7 without affecting steering; the measurement rig (calibrated mic, goniometer, 111 dB dynamic range) | CC BY-SA 4.0 (TUprints 23129) |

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
| G. Allevato, *Ultrasonic Phased Arrays for 3D Sonar Imaging in Air*, doctoral thesis, TU Darmstadt, 2023 ([TUprints](https://tuprints.ulb.tu-darmstadt.de/24425)) | Five sonar systems with their electronics, FPGA and GPU processing. Key points for this panel: one ping with receive beamforming in all directions gives about 30 frames/s, line-by-line transmit-and-receive beamforming gives lower side lobes and longer range; the ring-down blind zone is removed by subtracting a pre-recorded empty-scene frame; calibration (delays plus per-element duty cycle) cut amplitude and phase errors from ±15 % / ±62° to ±5 % / ±8°; pre-select matched transducers; a narrow-band piezo used to both transmit and receive loses signal because its receive (parallel) resonance sits above its transmit (series) resonance, about 3 kHz on the MA40S4S; MEMS mics are the preferred receivers | Free, CC BY-SA 4.0, but 152 MB: over GitHub's 100 MB file limit, so linked, not stored |

### Waveguides

| Paper | What it shows | Access |
|---|---|---|
| Rutsch et al., "Wave propagation in an acoustic waveguide for ultrasonic phased arrays", IEEE IUS 2019 ([4-page digest](https://ewh.ieee.org/conf/ius/2019/media/files/0315.pdf), [DOI](https://doi.org/10.1109/ULTSYM.2019.8926307)) | 64 equal-length ducts, 80 mm long, 10 mm inlet to 3.4 mm outlet, for MA40S4S transducers; printed in PLA | Digest free; full paper paywalled |
| Rutsch et al., "Waveguide for air-coupled ultrasonic phased-arrays with propagation time compensation and plug-in assembly", *JASA* 150, 2021 ([DOI](https://doi.org/10.1121/10.0006969), [free copy](https://doi.org/10.26083/tuprints-00027708)) | Curved (Bézier) ducts of unequal length (80–86 mm path, cubic Bézier, perpendicular at both ends) on one flat PCB, 10 mm inlets to 3.4 mm outlets at 4.3 mm. With each duct's delay subtracted, the beam matches the equal-length design (measured 16.75° vs 18.25° wide, side lobes −8.3 vs −8 dB) and the sound level is within 2 dB. Outlet reflection 0.55; uncorrected, unequal lengths spread the outlet pressures by up to 9.5 dB | Free copy at TUprints |
| M. Rutsch, doctoral thesis on duct acoustics for waveguides, TU Darmstadt, 2023 | [Stored here](Rutsch_2023_duct_acoustics_waveguides_thesis.pdf); summary in the table above | CC BY-SA 4.0 |
| Haugwitz et al., "A 220 kHz Air-Coupled Spiral Ultrasonic Phased Array Using Waveguides", IEEE IUS 2024 (TU Darmstadt, TU Dresden) ([record](https://fis.tu-dresden.de/portal/en/publications/a-220-khz-aircoupled-spiral-ultrasonic-phased-array-using-waveguides(7adc6afb-094b-410c-8bdc-77af36a1e0fc).html), [author copy](https://d-nb.info/1371701288/34)) | 160 mm equal-length tapered ducts (13 → 2 mm) on a spiral at 220 kHz: 9° beam, −10 dB side lobes. One duct loses about 35 dB against the bare transducer, 24 dB of it the small outlet's wide beam; it quotes about 10 dB for Darmstadt's shorter 40 kHz waveguide. Phases scatter ±180° from print tolerance and need calibration | Author copy free |

### Axel Jäger and co-authors (TU Darmstadt, Kupnik group)

Every paper with A. Jäger as an author found on the group's publication list (checked 2026-12-05; DOIs checked against Crossref). Jäger built the group's first 3D-printed waveguide array. Descriptions of the paywalled papers come from their titles and abstracts.

| Year | Paper | What it shows | Access |
|---|---|---|---|
| 2015 | M. Hoffmann, A. Unger, A. Jäger, M. Kupnik, "Effect of transducer port cavities in invasive ultrasonic transit-time gas flowmeters", IEEE IUS 2015 ([DOI](https://doi.org/10.1109/ULTSYM.2015.0272)) | How a cavity in front of a transducer affects its sound (flow meters); background for the waveguide inlet | Paywalled |
| 2017 | A. Jäger, D. Großkurth, M. Rutsch, A. Unger, R. Golinske, H. Wang, S. Dixon, K. Hofmann, M. Kupnik, "Air-coupled 40-kHz ultrasonic 2D-phased array based on a 3D-printed waveguide structure", IEEE IUS 2017 ([DOI](https://doi.org/10.1109/ULTSYM.2017.8091892)) | The first 3D-printed waveguide: 64 MA40S4S transducers gathered to a 4.3 mm (λ/2) pitch, 8×8 | Paywalled |
| 2017 | A. Jäger, S. Johannesmann, L. Claes, M. Webersen, B. Henning, M. Kupnik, "Evaluating the influence of 3D-printing parameters on acoustic material properties", IEEE IUS 2017 ([DOI](https://doi.org/10.1109/ULTSYM.2017.8092398)) | How print settings change a printed part's acoustic properties: relevant to printing the waveguide walls | Paywalled |
| 2017 | A. Jäger, A. Unger, H. Wang, Y. Arnaudov, L. Kang, R. Su, D. Lines, S. N. Ramadas, S. Dixon, M. Kupnik, "Ultrasonic phased array for sound drift compensation in gas flow metering", IEEE IUS 2017 ([DOI](https://doi.org/10.1109/ULTSYM.2017.8092174)) | The waveguide array flush in a 146 mm gas pipe, steering ±30° up- and downstream to follow the flow: with steering, the signal drop at 41 m/s fell from 26–39 % to 13 % | Paywalled |
| 2017 | L. Kang, A. Feeney, R. Su, D. Lines, A. Jäger, H. Wang, Y. Arnaudov, S. N. Ramadas, M. Kupnik, S. Dixon, "Two-dimensional flexural ultrasonic phased array for flow measurement", IEEE IUS 2017 ([DOI](https://doi.org/10.1109/ULTSYM.2017.8092220), [author copy](https://strathprints.strath.ac.uk/69903/)) | The same flow problem with flexural transducers: the best steering angle moves from 30° to 40.5° upstream and to 22.5° downstream as flow rises to 2500 m³/h | Author copy free (© IEEE, personal use) |
| 2019 | A. Jäger, *Airborne ultrasound phased arrays*, doctoral thesis, TU Darmstadt ([TUprints](https://tuprints.ulb.tu-darmstadt.de/9005)) | **Start with this one.** [Stored here](Jaeger_2019_airborne_ultrasound_phased_arrays_thesis.pdf); summary in the table at the top | CC BY-NC-ND 4.0 |
| 2019 | G. Allevato, J. Hinrichs, D. Großkurth, M. Rutsch, J. Adler, A. Jäger, M. Pesavento, M. Kupnik, "3D imaging method for an air-coupled 40 kHz ultrasound phased-array", ICA 2019, Aachen ([free copy](https://d-nb.info/1214848524/34)) | **The system closest to this panel:** 8×8 MA40S4S behind a waveguide (35 × 35 mm face, λ/2), HV7355 pulsers at 20 Vpp, TX810 T/R switches, AD8335 gain stages, AD7761 ADCs at 200 kSPS, Zynq 7010; transmit-steered pulse-echo scans, ±50° field of view, 0.5–6 m | Free |
| 2019 | M. Rutsch, A. Jäger, A. Unger, T. Kaindl, M. Kupnik, "Wave propagation in an acoustic waveguide for ultrasonic phased arrays", IEEE IUS 2019 ([DOI](https://doi.org/10.1109/ULTSYM.2019.8926307), [digest](https://ewh.ieee.org/conf/ius/2019/media/files/0315.pdf)) | Also under Waveguides above: 64 equal-length ducts, 80 mm, 10 → 3.4 mm | Digest free |
| 2019 | A. Jäger, W. M. D. Wright, M. Kupnik, J. Hinrichs, G. Allevato, M. Sachsenweger, S. Kadel, D. Stasevich, W. Gebhard, G. Hübschen, T. Hahn-Jose, "Non-contact ultrasound with optimum electronic steering angle to excite Lamb waves in thin metal sheets for mechanical stress measurements", IEEE IUS 2019 ([DOI](https://doi.org/10.1109/ULTSYM.2019.8925900), [digest](https://ewh.ieee.org/conf/ius/2019/media/files/0405.pdf)) | The waveguide array steered to the angle that best excites Lamb waves in steel sheets: contactless stress measurement | Digest free |
| 2019 | C. Haugwitz, A. Jäger, G. Allevato, J. Hinrichs, A. Unger, S. Saul, J. Brötz, B. Matyschok, P. Pelz, M. Kupnik, "Flow metering of gases using ultrasonic phased-arrays at high velocities", IEEE IUS 2019 ([DOI](https://doi.org/10.1109/ULTSYM.2019.8925568)) | Steered beams following the sound drift in fast gas flow (the 2017 flow work, at higher velocities) | Paywalled |
| 2019 | M. Rutsch, O. Ben Dali, A. Jäger, G. Allevato, K. Beerstecher, J. Cardoletti, A. Radetinac, L. Alff, M. Kupnik, "Air-coupled ultrasonic bending plate transducer with piezoelectric and electrostatic transduction element combination", IEEE IUS 2019 ([DOI](https://doi.org/10.1109/ULTSYM.2019.8925701)) | A transducer design (bending plate, piezo plus electrostatic); background on air-coupled transducers | Paywalled |
| 2020 | J. Hinrichs, Y. Bendel, M. Rutsch, G. Allevato, M. Sachsenweger, A. Jäger, M. Kupnik, "Schlieren photography of 40 kHz leaky Lamb waves in air", IEEE IUS 2020 ([DOI](https://doi.org/10.1109/IUS46767.2020.9251532)) | Making 40 kHz sound fields visible with Schlieren optics: a way to see a beam or a duct's output | Paywalled |
| 2021 | G. Allevato, J. Hinrichs, M. Rutsch, J. Adler, A. Jäger, M. Pesavento, M. Kupnik, "Real-Time 3-D Imaging Using an Air-Coupled Ultrasonic Phased-Array", IEEE TUFFC 68(3) ([DOI](https://doi.org/10.1109/TUFFC.2020.3005292)) | Also above, under the array this design follows | See above |
| 2021 | M. Rutsch, A. Unger, G. Allevato, J. Hinrichs, A. Jäger, T. Kaindl, M. Kupnik, "Waveguide for air-coupled ultrasonic phased-arrays with propagation time compensation and plug-in assembly", JASA 150 ([DOI](https://doi.org/10.1121/10.0006969)) | Also above, under Waveguides | See above |
| 2024 | S. Soennecken, J. H. Dörsam, C. Haugwitz, A. Jäger, S. Wismath, N. Demuth, M. Kupnik, "Waveguide based acoustic levitation device for moving objects in a large volume", IEEE UFFC-JS 2024 ([DOI](https://doi.org/10.1109/UFFC-JS60046.2024.10793913)) | Waveguides used to levitate and move small objects (many more elements and much more sound than this panel) | Paywalled |
| 2025 | A. Jäger, S. Suppelt, C. Haugwitz, J. H. Dörsam, M. Kupnik, "Interactive Tool for Exploring Ultrasonic Far Field Phased Arrays", IEEE IUS 2025 ([DOI](https://doi.org/10.1109/IUS62464.2025.11201289)) | An interactive tool for exploring far-field beam patterns: useful for teaching and for checking steering choices | Paywalled |

Patents with A. Jäger as an inventor, as listed on the group's page: EP3799966A2, *Acoustic transducer and method for generating/receiving an acoustic wave* (O. Ben Dali, A. Jäger, M. Kupnik); US11869479B2, *1D ultrasonic converter unit* (T. Kaindl, R. Augenstein, M. Kupnik, A. Jäger, M. Rutsch). Search them by number on any patent site.

### Phased-array basics (other)

| Source | What it is | Access |
|---|---|---|
| Analog Devices, "Phased Array Antenna Patterns, Part 1: Linear Array Beam Characteristics and Array Factor", *Analog Dialogue* 54(2), 2020 ([article](https://www.analog.com/en/resources/analog-dialogue/articles/phased-array-antenna-patterns-part1.html)) | Clear introduction to steering, beam width and the d > λ/2 limit, for electronics engineers | Free |
| Wikipedia, [Phased array](https://en.wikipedia.org/wiki/Phased_array) and [Grating lobes](https://en.wikipedia.org/wiki/Grating_lobes) | Quick overviews | Free |

The TU Darmstadt repository (TUprints) blocks automated downloads, so its free PDFs are downloaded by hand.
The Jäger and Rutsch theses were added that way (2026-12-07); Allevato's is too large for GitHub. The Rutsch
JASA 2021 free copy is in copyright ("In Copyright" statement), so it stays a link. The CC BY papers may be
downloaded by hand from their links and added here.
