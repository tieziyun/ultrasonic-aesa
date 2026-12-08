# Transmitter: hitting 40 kHz with 0.4 µs steps

**Question:** The transmit pattern steps in 0.4 µs, so a fixed square wave is 39.68 or 40.32 kHz, never 40.000. How much sound does that cost, and is alternating 62- and 63-step periods (or a 20 MHz clock) a clean way to hit 40.000 kHz?

**Answer (PASS):** Use **alternating 62- and 63-step periods**: it gives the full 40 kHz output (-0.00 dB at Q 20, -0.00 dB at Q 40 against an ideal 40.000 kHz), its 20/60 kHz by-products stay below -51 dBc and the sound's phase wobbles by at most 0.2° (the ideal drive shows 0.2°: that is the measurement's own floor). A fixed 62- or 63-step period is 0.8 % off and costs -1.3 / -1.4 dB at Q 40 (-0.4 / -0.4 dB at Q 20), per pass. A 20 MHz clock is as good (+0.00 dB) but needs the set-up time re-checked; alternation needs no hardware or timing change. Mixing 62- and 63-step periods in other ratios can also tune the frequency anywhere from 39.68 to 40.32 kHz, to match the transducers' measured resonance.

## Why it matters

The transducers are narrow resonators (Q 20–40), so a drive 0.8 % off their resonance loses sound on transmit, and again on receive. The FPGA can only toggle each element's bit on a 0.4 µs grid (10 MHz shift clock, 4 bits per line); 20 MHz would halve the step but needs the data set-up time re-checked (DESIGN_BRIEF open item 9).

## What is simulated

One element of the schematic's channel, driven at 15 V by five 1-bit patterns: an ideal 40.000 kHz square wave, fixed 62-step and 63-step periods, 62/63 alternating, and 0.2 µs steps (62 high, 63 low). Each runs 3 ms at transducer Q 20 and 40; the 40 kHz part of the motional current (the part that makes sound) is taken over 2–3 ms, in steady state.

## How to read the plot

Top left: sound at the drive frequency against the ideal 40.000 kHz drive. Top right: the alternating pattern and the sound it makes (band-limited to 20–80 kHz for display). Bottom left: how much each cycle's phase (a sine fit over the cycle) strays from a steady tone. Bottom right (model): if the transducers' resonance is not exactly 40.000 kHz, how each fixed frequency fares; mixing 62- and 63-step periods can also tune the frequency in between.

![Transmitter: hitting 40 kHz with 0.4 µs steps](tx_freq.png)

## The numbers

12 checks pass, 0 fail; 4 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| fixed 62 steps of 0.4 µs: 40.32 kHz: sound vs ideal, Q = 20 | -0.37 | dB | — | — | motional current (the part that makes sound) at the drive frequency |
| fixed 62 steps of 0.4 µs: 40.32 kHz: sound vs ideal, Q = 40 | -1.33 | dB | — | — | motional current (the part that makes sound) at the drive frequency |
| fixed 63 steps of 0.4 µs: 39.68 kHz: sound vs ideal, Q = 20 | -0.433 | dB | — | — | motional current (the part that makes sound) at the drive frequency |
| fixed 63 steps of 0.4 µs: 39.68 kHz: sound vs ideal, Q = 40 | -1.45 | dB | — | — | motional current (the part that makes sound) at the drive frequency |
| 62 / 63 steps alternating: 40.000 kHz average: sound vs ideal, Q = 20 | -0.0026 | dB | ≥ -0.2 | yes | motional current (the part that makes sound) at the drive frequency |
| 62 / 63 steps alternating: 40.000 kHz average: sound vs ideal, Q = 40 | -0.00259 | dB | ≥ -0.2 | yes | motional current (the part that makes sound) at the drive frequency |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: sound vs ideal, Q = 20 | 5.613e-04 | dB | ≥ -0.2 | yes | motional current (the part that makes sound) at the drive frequency |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: sound vs ideal, Q = 40 | 5.754e-04 | dB | ≥ -0.2 | yes | motional current (the part that makes sound) at the drive frequency |
| 62 / 63 steps alternating: 40.000 kHz average: strongest by-product (20 or 60 kHz), Q = 20 | -50.8 | dBc | ≤ -30 | yes | the alternation repeats every 50 µs, so it can make 20 and 60 kHz; the transducer filters them |
| 62 / 63 steps alternating: 40.000 kHz average: cycle-to-cycle phase wobble, Q = 20 | 0.207 | ° | ≤ 5 | yes | zero crossings of the sound against a steady 40 kHz; beam steering needs a few degrees at most |
| 62 / 63 steps alternating: 40.000 kHz average: strongest by-product (20 or 60 kHz), Q = 40 | -52.6 | dBc | ≤ -30 | yes | the alternation repeats every 50 µs, so it can make 20 and 60 kHz; the transducer filters them |
| 62 / 63 steps alternating: 40.000 kHz average: cycle-to-cycle phase wobble, Q = 40 | 0.209 | ° | ≤ 5 | yes | zero crossings of the sound against a steady 40 kHz; beam steering needs a few degrees at most |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: strongest by-product (20 or 60 kHz), Q = 20 | -70.8 | dBc | ≤ -30 | yes | the alternation repeats every 50 µs, so it can make 20 and 60 kHz; the transducer filters them |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: cycle-to-cycle phase wobble, Q = 20 | 0.22 | ° | ≤ 5 | yes | zero crossings of the sound against a steady 40 kHz; beam steering needs a few degrees at most |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: strongest by-product (20 or 60 kHz), Q = 40 | -70.5 | dBc | ≤ -30 | yes | the alternation repeats every 50 µs, so it can make 20 and 60 kHz; the transducer filters them |
| 20 MHz clock, 0.2 µs steps (62 + 63): 40.000 kHz: cycle-to-cycle phase wobble, Q = 40 | 0.218 | ° | ≤ 5 | yes | zero crossings of the sound against a steady 40 kHz; beam steering needs a few degrees at most |

## Assumptions

- Op-amp: TI's OPA167x model (`sim/models/OPA167x.lib`): gain, bandwidth, noise, output swing, overload.
- Diodes (BAV99): 1N4148 junction model, the same die.
- Transducer (CUSP-TR80-15-2500-TH): standard electrical equivalent (Butterworth–Van Dyke) with C0 = 2.0 nF and Rm = 3 kΩ from the datasheet; its sharpness Q (20–40) is an assumption.
- Gate driver, clock buffers and the FPGA outputs: simple behavioural models (values in each netlist header).
- The channel circuit is exported from `kicad/channel.kicad_sch` at the start of every run.

Run 2026-12-07 22:36 with LTspice by `sim/run.py tx_freq`. Testbench: `sim/tx_freq.cir`.
