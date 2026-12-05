# I2C through the TCA9517A buffers

**Question:** Do the I2C lines rise fast enough on both sides of the TCA9517A, and is its panel-side low read as low?

**Answer (PASS):** Yes. At 100 kHz both sides rise well inside the 1000 ns allowed: 31 ns on the FPGA side, 344 ns on ADC_SCL with all 20 chips, 97 ns on an ADC_SDA line. The TCA9517A's panel-side low (0.55 V) stays below the 0.99 V the chips need. 400 kHz would not work on ADC_SCL (it needs 300 ns).

## Why it matters

The TCA9517A separates the FPGA's I2C from the panel's; the panel side carries all 20 chips on ADC_SCL and has a 0.5 V 'buffered low'.

## What is simulated

Both sides with their 2.2 kΩ pull-ups and estimated capacitance (pins from the datasheets and IBIS, traces at 1 pF/cm); the buffer as an open-drain switch, to 0 V on the FPGA side and 0.52 V on the panel side.

## How to read the plot

One release of each line from low; the dotted line is the highest voltage the panel chips read as low.

![I2C through the TCA9517A buffers](iso_i2c.png)

## The numbers

5 checks pass, 0 fail; 0 rows are for information.

| What | Value | Unit | Limit | OK? | What it means |
|---|---|---|---|---|---|
| FPGA side (A): rise time 30-70 % | 31.5 | ns | ≤ 1e+03 | yes | 100 kHz Standard mode: 1000 ns |
| Panel side (B), ADC_SCL with 20 chips: rise time 30-70 % | 344 | ns | ≤ 1e+03 | yes | 100 kHz: 1000 ns (400 kHz would need 300 ns) |
| Panel side (B), an ADC_SDA line: rise time 30-70 % | 97 | ns | ≤ 1e+03 | yes |  |
| FPGA side (A): low level | 0.0297 | V | ≤ 0.4 | yes | I2C: 0.4 V at 3 mA |
| Panel side (B): low level (TCA9517A 'buffered low') | 0.545 | V | ≤ 0.7 | yes | the ADCs and TMP1075 read below 0.99 V (0.3 x 3.3 V) as low; 0.3 V margin |

## Assumptions

- Op-amp: TI's OPA167x model (`sim/models/OPA167x.lib`): gain, bandwidth, noise, output swing, overload.
- Diodes (BAV99): 1N4148 junction model, the same die.
- Transducer (CUSP-TR80-15-2500-TH): standard electrical equivalent (Butterworth–Van Dyke) with C0 = 2.0 nF and Rm = 3 kΩ from the datasheet; its sharpness Q (20–40) is an assumption.
- Gate driver, clock buffers and the FPGA outputs: simple behavioural models (values in each netlist header).
- The channel circuit is exported from `kicad/channel.kicad_sch` at the start of every run.

Run 2026-12-05 15:11 with LTspice by `sim/run.py iso_i2c`. Testbench: `sim/iso_i2c.cir`.
