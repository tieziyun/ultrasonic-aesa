# TX data to the shift registers through the board-to-board buffer

**Question:** Does TX data reach the farthest 74HCT595 cleanly and with enough set-up and hold time?

**Answer (PASS):** Only with a series resistor. Without one the buffer rings on the 250 mm trace to 6.1 V / -2.8 V with 12 edges for 6. With the design's **47 Ω** it arrives at 3.45 V / -0.15 V, clean, and the 595 gets 44 ns of set-up (needs 24) and 46 ns of hold (needs 3) when SDI changes on the falling edge of TX_SCK.

## Why it matters

The buffer's fast output drives our board's traces to the 595s; ringing or skew against TX_SCK would shift the wrong bits in.

## What is simulated

FPGA (DRIVE 4) → AXU3EGB trace → ribbon → 30 mm → buffer (IBIS figures) → series R → 250 mm → 595 input; series R and the buffer's corners stepped. Timing from the datasheets' delays and the simulated flight.

## How to read the plot

The voltage at the farthest 595's data input for each case.

![TX data to the shift registers through the board-to-board buffer](iso_sdi.png)

## The numbers

8 checks pass, 0 fail; 9 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| no series R, fast buffer: highest at the 595 input | 6.11 | V | — | — |  |
| no series R, fast buffer: lowest at the 595 input | -2.82 | V | — | — |  |
| no series R, fast buffer: edges at the 595 (as many as sent: 6) | 12 |  | — | — |  |
| 33 Ω, fast: highest at the 595 input | 3.97 | V | — | — |  |
| 33 Ω, fast: lowest at the 595 input | -0.667 | V | — | — |  |
| 33 Ω, fast: edges at the 595 (as many as sent: 6) | 6 |  | — | — |  |
| 47 Ω, fast (design): highest at the 595 input | 3.45 | V | ≤ 3.6 | yes | 74HCT595 at 5 V: VCC + 0.5 V absolute; 3.6 V kept as margin |
| 47 Ω, fast (design): lowest at the 595 input | -0.152 | V | ≥ -0.3 | yes | 74HCT595: −0.5 V absolute |
| 47 Ω, fast (design): edges at the 595 (as many as sent: 6) | 6 |  | 6 … 6 | yes |  |
| 68 Ω, fast: highest at the 595 input | 3.3 | V | — | — |  |
| 68 Ω, fast: lowest at the 595 input | 0 | V | — | — |  |
| 68 Ω, fast: edges at the 595 (as many as sent: 6) | 6 |  | — | — |  |
| 47 Ω, slow (design): highest at the 595 input | 3.3 | V | ≤ 3.6 | yes | 74HCT595 at 5 V: VCC + 0.5 V absolute; 3.6 V kept as margin |
| 47 Ω, slow (design): lowest at the 595 input | 0 | V | ≥ -0.3 | yes | 74HCT595: −0.5 V absolute |
| 47 Ω, slow (design): edges at the 595 (as many as sent: 6) | 6 |  | 6 … 6 | yes |  |
| Set-up time at the 595 (SDI on the falling SCK edge), worst case | 44.3 | ns | ≥ 24 | yes | 74HCT595 needs 16 ns at 25 °C, 24 ns at 125 °C (datasheet) |
| Hold time at the 595, worst case | 45.8 | ns | ≥ 3 | yes | 74HCT595 needs 3 ns (datasheet) |

## Assumptions

- Op-amp: TI's OPA167x model (`sim/models/OPA167x.lib`): gain, bandwidth, noise, output swing, overload.
- Diodes (BAV99): 1N4148 junction model, the same die.
- Transducer (CUSP-TR80-15-2500-TH): standard electrical equivalent (Butterworth–Van Dyke) with C0 = 2.0 nF and Rm = 3 kΩ from the datasheet; its sharpness Q (20–40) is an assumption.
- Gate driver, clock buffers and the FPGA outputs: simple behavioural models (values in each netlist header).
- The channel circuit is exported from `kicad/channel.kicad_sch` at the start of every run.

Run 2026-12-05 15:11 with LTspice by `sim/run.py iso_sdi`. Testbench: `sim/iso_sdi.cir`.
