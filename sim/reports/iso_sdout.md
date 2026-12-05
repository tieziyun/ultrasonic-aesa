# ADC data to the FPGA through the board-to-board buffer

**Question:** Does ADC data reach the FPGA cleanly and in time through the SN74LVC8T245 buffer and the ribbon?

**Answer (PASS):** Only with a series resistor at the buffer's output. Without one, its 8 Ω, sub-nanosecond output rings on the ribbon to 6.6 V / -3.4 V at the FPGA pin, far outside its ratings, with 15 edges for 5. With the design's **100 Ω** the worst (fast) buffer arrives at 3.30 V / -0.00 V with clean edges, and the data still reaches the FPGA with **19 ns** to spare in its 54 ns window.

## Why it matters

The buffer (added so either board can be powered alone) drives the ribbon with an 8-15 Ω output and edges under 1 ns; without a matched series resistor the edges ring and the FPGA reads extra bits.

## What is simulated

ADC SDOUT → 33 Ω → 200 mm trace → buffer (IBIS figures, TI scem494) → series R → 30 mm → 15 cm ribbon → AXU3EGB trace → FPGA pin, data toggling at every 18.432 MHz BCLK; series R and the buffer's fast / typical / slow corners stepped.

## How to read the plot

The voltage at the FPGA pin for each case. Dotted line: switching point; red bands: outside the ratings.

![ADC data to the FPGA through the board-to-board buffer](iso_sdout.png)

## The numbers

10 checks pass, 0 fail; 10 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| no series R, fast buffer: highest at the FPGA pin | 6.59 | V | — | — |  |
| no series R, fast buffer: lowest at the FPGA pin | -3.36 | V | — | — |  |
| no series R, fast buffer: edges at the FPGA (as many as sent: 5) | 15 |  | — | — |  |
| 33 Ω, fast: highest at the FPGA pin | 4.53 | V | — | — |  |
| 33 Ω, fast: lowest at the FPGA pin | -1.23 | V | — | — |  |
| 33 Ω, fast: edges at the FPGA (as many as sent: 5) | 5 |  | — | — |  |
| 68 Ω, fast: highest at the FPGA pin | 3.44 | V | — | — |  |
| 68 Ω, fast: lowest at the FPGA pin | -0.137 | V | — | — |  |
| 68 Ω, fast: edges at the FPGA (as many as sent: 5) | 5 |  | — | — |  |
| 100 Ω, fast (design): highest at the FPGA pin | 3.3 | V | ≤ 3.6 | yes | FPGA HD bank: VCCO + 0.55 V absolute; 3.6 V kept as margin |
| 100 Ω, fast (design): lowest at the FPGA pin | -7.112e-04 | V | ≥ -0.3 | yes | FPGA: −0.55 V absolute |
| 100 Ω, fast (design): edges at the FPGA (as many as sent: 5) | 5 |  | 5 … 5 | yes | an extra crossing would be read as an extra bit |
| 100 Ω, typical (design): highest at the FPGA pin | 3.3 | V | ≤ 3.6 | yes | FPGA HD bank: VCCO + 0.55 V absolute; 3.6 V kept as margin |
| 100 Ω, typical (design): lowest at the FPGA pin | -9.154e-05 | V | ≥ -0.3 | yes | FPGA: −0.55 V absolute |
| 100 Ω, typical (design): edges at the FPGA (as many as sent: 5) | 5 |  | 5 … 5 | yes | an extra crossing would be read as an extra bit |
| 100 Ω, slow (design): highest at the FPGA pin | 3.3 | V | ≤ 3.6 | yes | FPGA HD bank: VCCO + 0.55 V absolute; 3.6 V kept as margin |
| 100 Ω, slow (design): lowest at the FPGA pin | -3.890e-06 | V | ≥ -0.3 | yes | FPGA: −0.55 V absolute |
| 100 Ω, slow (design): edges at the FPGA (as many as sent: 5) | 5 |  | 5 … 5 | yes | an extra crossing would be read as an extra bit |
| Round trip FPGA BCLK pin → ADC → SDOUT at the FPGA pin, worst case | 35.2 | ns | — | — | datasheet maximums, plus the simulated flight from the buffer (slow corner) |
| Left for the FPGA's own input delay and setup (one BCLK = 54.25 ns) | 19 | ns | ≥ 10 | yes | the FPGA latches SDOUT one BCLK after the ADC launches it (TX_EDGE = 1) |

## Assumptions

- Op-amp: TI's OPA167x model (`sim/models/OPA167x.lib`): gain, bandwidth, noise, output swing, overload.
- Diodes (BAV99): 1N4148 junction model, the same die.
- Transducer (CUSP-TR80-15-2500-TH): standard electrical equivalent (Butterworth–Van Dyke) with C0 = 2.0 nF and Rm = 3 kΩ from the datasheet; its sharpness Q (20–40) is an assumption.
- Gate driver, clock buffers and the FPGA outputs: simple behavioural models (values in each netlist header).
- The channel circuit is exported from `kicad/channel.kicad_sch` at the start of every run.

Run 2026-12-05 15:11 with LTspice by `sim/run.py iso_sdout`. Testbench: `sim/iso_sdout.cir`.
