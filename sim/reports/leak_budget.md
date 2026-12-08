# Array: transmit leakage in split and continuous-wave mode

**Question:** In split and continuous-wave mode some elements transmit 15 V while others listen for microvolt echoes. How much leaks across through the waveguide, which listeners stay usable, and how much stray coupling may the board add?

**Answer (PASS):** In split and CW mode the waveguide's crosstalk overloads the **direct neighbours** of a transmitter: 0.43 V reaches them, +7 dB beyond the receiver's linear range (0.19 V at the element). Two pitches away it is marginal (-2 dB); **three or more pitches away** the leakage stays at or below -8 dB with one corner transmitting (55 listeners left); four corners give -6 dB typically (-2 dB if all leakage adds in phase), and blocks, columns or halves of transmitters overload. Rule for the firmware: listen only with elements at least 3 pitches from every transmitter, or cut the drive duty to about 7 % to use the neighbours. Rule for the board: keep the stray capacitance from any DRV trace into another channel's LIM node below about 1.3 pF. In split mode a listener 3 pitches away hears an echo from 0.11–0.19 m, against 0.20–0.36 m when the transmitting element listens itself.

## Why it matters

Continuous wave and split mode are fixed requirements. Leakage at exactly 40 kHz cannot be filtered: if it drives a receiver beyond its linear range, that receiver is blind; if it stays linear and steady, the FPGA can subtract it. Darmstadt's measurements show the waveguide couples neighbouring channels strongly.

## What is simulated

Crosstalk through a printed waveguide from Jäger's measurement (8 × 8 matrix, read from his figure 3.12), fitted against distance. Drive: the 40 kHz part of the 0–15 V square wave (9.5 V). Linear limit: 0.19 V at the element, where the op-amps start to clip (rx_overload, rx_chain). Five transmit patterns, leakage summed in phase (worst case); the guard distance is how far a listener sits from the nearest transmitter. Board coupling: a stray capacitance from a DRV net into another channel's LIM node. Split-mode blind zone: the leakage decays with the transmitter's ring-down after an 8-cycle ping; the listener is ready once its amplifier output is quiet below 0.1 V, as in tx_burst.

## How to read the plot

Top left: Jäger's measured crosstalk and the fit. Top right: leakage at every listener with the four corners transmitting (above 0 dB: overloaded). Bottom left: the worst listener for each transmit pattern against the guard distance. Bottom right: the split-mode blind zone against the listener's distance from the transmitter (quiet below 0.1 V at RX_OUT, as in tx_burst).

![Array: transmit leakage in split and continuous-wave mode](leak_budget.png)

## The numbers

6 checks pass, 0 fail; 5 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| Crosstalk model against Jäger's measured matrix (RMS difference) | 1.38 | dB | ≤ 3 | yes | fit: −27 dB next door, −31.5 dB per decade of distance |
| Leakage on a direct neighbour of one transmitter, CW | 7.14 | dB re linear limit | — | — | 0.43 V at the element against 0.19 V where the op-amps start to clip |
| one corner element transmits (recommended): worst listener ≥ 3 pitches away, CW | -7.89 | dB re linear limit | ≤ -6 | yes | 55 listeners; next door: +7.1 dB |
| the four corners transmit (Mueller 2024): worst listener ≥ 3 pitches away, CW, typical (random phase) | -6.12 | dB re linear limit | ≤ -3 | yes | 28 listeners; all in phase (worst case) -1.5 dB |
| a 2 x 2 block in one corner transmits: worst listener ≥ 3 pitches away, CW | 2.11 | dB re linear limit | — | — | typical -3.7 dB; overloads: not for split or CW mode |
| one edge column transmits: worst listener ≥ 3 pitches away, CW | 7.59 | dB re linear limit | — | — | typical -1.2 dB; overloads: not for split or CW mode |
| the left half transmits, the right half listens: worst listener ≥ 3 pitches away, CW | 16 | dB re linear limit | — | — | typical +1.6 dB; overloads: not for split or CW mode |
| Drive duty that lets a direct neighbour listen (6 dB inside the linear range) | 7.07 | % | — | — | the 40 kHz part scales with sin(π·duty): -13.1 dB of transmit power |
| Board: allowed stray capacitance from any DRV net into another channel's LIM node | 1.28 | pF | ≥ 0.3 | yes | keeps the board's electrical leakage 10 dB under the acoustic leakage 3 pitches away; a layout rule for the channel blocks |
| Split-mode blind zone, listener 3 pitches away, Q = 20 | 0.11 | m | ≤ 0.2 | yes | next door: 0.23 m; the transmitting element listening itself: 0.20–0.36 m (tx_burst) |
| Split-mode blind zone, listener 3 pitches away, Q = 40 | 0.186 | m | ≤ 0.2 | yes | next door: 0.36 m; the transmitting element listening itself: 0.20–0.36 m (tx_burst) |

## Assumptions

- Crosstalk from Jäger's waveguide (MA40S4S, 80 mm equal-length ducts); ours (CUSP-TR80, 96–133 mm ducts) is not measured: treat the numbers as ±10 dB, and measure on the first board.
- Leakage from several transmitters adds in phase (worst case).
- The receiver's linear range is set by the op-amps' ±4.2 V swing; the ADC itself has more.
- Board coupling: capacitive only, into the LIM node (the most sensitive point that is not a virtual ground); supply and ground coupling are not included.
- Blind zone: the leakage decays with the transmitter's ring-down time constant Q/(π·40 kHz); the listener is ready once its amplifier output is below 0.1 V (as tx_burst), plus 0.45 ms of op-amp recovery if the leakage drove it past its linear range.

Run 2026-12-07 23:15 with Python (leakage budget) by `sim/run.py leak_budget`. Testbench: `sim/leakage.py`.
