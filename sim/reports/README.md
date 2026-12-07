# Simulations: what they show

The panel sends 40 kHz pings from its 64 transducers and listens for the echoes. Each element has its own driver (transmit) and its own amplifier and ADC channel (receive). These simulations follow that path and answer one question each; click a question for the full report with its plot.

The transceiver channel is exported from the KiCad schematic before every run, so the results always match the current design. All of them come from `sim/run.py`.

| Part | Question | Answer | Result |
|---|---|---|---|
| Receiver | [When an echo arrives, how big is the signal that reaches the ADC, and how much room is left for stronger echoes?](rx_chain.md) | A 1 m echo (0.12 V at the transducer) reaches the ADC as **0.80 V peak**, 4.9 dB below its ±1.41 V full scale: the receiver amplifies ×6.7 (16.5 dB) at 40 kHz after the 2k/1k divider and passes 31–51 kHz. | **PASS** |
| Receiver | [How quiet is the receiver compared with the echoes it has to hear, and compared with the ADC?](rx_noise.md) | In the band that matters (30–50 kHz) the receiver adds **10 µV rms** of noise at the ADC input, about the same as the ADC itself (~9 µV). | **PASS** |
| Receiver | [Real resistors and capacitors are never exactly their value. How different will the 64 receive channels be in gain and phase?](rx_mc.md) | With real part tolerances the 64 channels differ by **0.12 dB in gain** and **1.3° in phase** (standard deviation; 6.3° from best to worst of 200). 1.3° is like the echo arriving 0.03 mm early or late, small next to the 8.6 mm wavelength, and fixed for each channel, so a one-time calibration in the FPGA removes it. | **PASS** |
| Receiver | [Does a very strong echo (from a close object) damage or confuse the receiver, and how soon can it hear the next, weak echo?](rx_overload.md) | No. Even an echo 50× stronger than a 1 m echo stays inside the ADC's ±1.41 V full scale (**1.25 V** at most: the clamp diodes and the amplifier's ±5 V rails limit the swing to ±4.2 V, and the 2k/1k divider scales it by 0.31), and the amplifier comes out of saturation at most **0.45 ms** after the echo ends. | **PASS** |
| Transmitter | [When an element sends a ping, is the drive safe for every part, and how soon after can the same element hear an echo?](tx_burst.md) | Yes. The transducer gets **14.2 V** pulses, the driver peaks at 0.28 A (rated 5 A) and the clamp keeps the amplifier input within **+0.63 / -0.45 V**. | **PASS** |
| Transmitter | [In continuous-wave mode (Doppler, split mode) an element transmits all the time. How much current does it draw from the 15 V supply, and does any part get too hot?](tx_cw.md) | Each transmitting element draws **3.6 mA** (54 mW) from the 15 V supply; all 64 together draw **231 mA**, about a quarter of what the supply can give. | **PASS** |
| Microphones | [Do the ferrite bead and capacitors keep digital noise on the 3.3 V rail out of the microphones' supply, without creating a resonance?](mic_supply.md) | Yes. Digital noise at the microphones' clock frequency (3 MHz) is cut by **72 dB** (to 1/4156), and the filter's resonance near 36 kHz peaks by only 1.4 dB, so it does not amplify noise in the ultrasonic band. | **PASS** |
| Clocks | [Does each clock arrive at all four chips clean, with one crossing per edge and no dangerous overshoot?](clock_si.md) | Yes. With the 47 Ω resistor the clock reaches the farthest of the four chips with clean edges (3.30 V / -0.00 V, one crossing per edge). | **PASS** |
| Clocks | [The clocks come from the FPGA over a 15 cm ribbon cable. Which FPGA output strength gives clean edges at our end?](clock_si_drive.md) | DRIVE 4. At that setting the FPGA's output roughly matches the ribbon, so clocks arrive clean (3.32 V / -0.02 V). | **PASS** |
| Clocks | [The mic clock runs 200-300 mm down the sides of the array. Does every mic see an edge within its 3 ns limit, with no false clocks?](mic_clock_si.md) | Only with one clock output per mic pair. | **PASS** |
| Board-to-board | [Does ADC data reach the FPGA cleanly and in time through the SN74LVC8T245 buffer and the ribbon?](iso_sdout.md) | Only with a series resistor at the buffer's output. | **PASS** |
| Board-to-board | [Does TX data reach the farthest 74HCT595 cleanly and with enough set-up and hold time?](iso_sdi.md) | Only with a series resistor. Without one the buffer rings on the 250 mm trace to 6.1 V / -2.8 V with 12 edges for 6. | **PASS** |
| Board-to-board | [Do the I2C lines rise fast enough on both sides of the TCA9517A, and is its panel-side low read as low?](iso_i2c.md) | Yes. At 100 kHz both sides rise well inside the 1000 ns allowed: 31 ns on the FPGA side, 344 ns on ADC_SCL with all 20 chips, 97 ns on an ADC_SDA line. | **PASS** |
| Waveguide | [How much sound does the front waveguide lose, which shape and pitch lose least, and what does the smaller face cost the beam?](wg_ducts.md) | About **3.0 dB one way** on average (corner duct 3.4 dB, centre 2.8 dB), inside the 6 dB budget, for ducts that lean up to 55° with 15 mm bends, stay 4.5 mm round (single-mode) through the bends and end as 3.3 mm squares at a 4.1 mm pitch: the waveguide stands 95 mm above the cans. | **PASS** |
| Waveguide | [If each MEMS mic listens through its own duct to the waveguide's front face, how much signal does it lose, and how much view does it gain?](wg_mic.md) | A 145 mm duct of 3.5 mm costs the mic about **3 dB on average** over 20–80 kHz (-2.9 dB at 40 kHz, -6.6 dB at 80 kHz) and adds a ±4 dB ripple every 1.2 kHz (the tube's resonances; calibrated once per mic). | **PASS** |
| Power | [Does the 12 V input survive plugging in, a wrong adapter (16 V, reversed) and an overload, and switch on cleanly?](pwr_input.md) | Yes: all 23 checks pass (7 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does the +5V buck start without overshoot, hold +5V through load steps at any input voltage and with worst-case parts, and survive a short?](pwr_buck5.md) | Yes: all 24 checks pass (6 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does VDRV start within the gate drivers' rating, hold through a TX burst, and is a VDRV short stopped before something burns?](pwr_vdrv.md) | Yes: all 58 checks pass (7 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does +3V3 start cleanly, hold through load steps, limit a short, and power down without driving its input?](pwr_ldo3v3.md) | Yes: all 9 checks pass (4 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does +6V5 start cleanly, hold through load steps with worst-case parts, and what happens to the SS14 diode if +6V5 is shorted?](pwr_boost6.md) | Yes: all 20 checks pass (5 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does −6V5 start without ever going positive, hold through load steps with worst-case parts, and survive a short?](pwr_inv6.md) | Yes: all 17 checks pass (5 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Do ±5VA start and power down without either rail swinging to the wrong polarity or past its input, hold through load steps, and limit a short?](pwr_ldo5va.md) | Yes: all 24 checks pass (6 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Does +3V3A start within the ADCs' rating, hold through load steps, limit a short and power down cleanly?](pwr_ldo3v3a.md) | Yes: all 8 checks pass (4 runs in PSpice for TI, TI's own models). | **PASS** |
| Power | [Plugging in a 12.6 V adapter with the whole board at its worst-case load: does the eFuse stay on, and does every rail come up without overshooting a downstream part's rating?](power_main.md) | the simulation did not run | **ERROR** |
| Power | [With +5V rising and both converters, +5VA and +3V3A starting together, do the rails keep their polarity and stay within their parts' ratings for the first 2.5 ms?](power_analog.md) | Yes: all 8 checks pass (1 runs in PSpice for TI, TI's own models). | **PASS** |

## Run them

```
cd C:\GitHub\ultrasonic-aesa
%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe sim\run.py
```

Add test names (for example `rx_chain tx_burst`) to run only those.

## Look at the waveforms yourself in LTspice

1. Run the tests once (above), so `sim\gen\channel.cir` exists.
2. Open a testbench: `"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe" -Run sim\tx_burst_q20.cir`.
3. LTspice runs it and opens an empty (black) plot window: it does not choose signals for you.
4. Click in the black window, right-click → **Add Traces**, pick for example V(xd), V(lim), V(rx_out), then OK. Use **Plot Settings → Add Plot Pane** to give each signal its own pane.
