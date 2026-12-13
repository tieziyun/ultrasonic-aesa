# Power architecture and power budget

Written for: the designer, who wants to understand the power tree and know whether the 12 V adapter and every regulator stay within their ratings.

The numbers come from `scripts/power_budget.py` (run `python scripts/power_budget.py` after any change to the power sheets). The loads come from the netlist of `kicad/aesa.kicad_sch` (2026-11-28); the ratings and thermal resistances come from the datasheets in `docs/datasheets/`.

## 1. How the power works

One 12 V adapter feeds one barrel jack. Everything else is made from that 12 V by nine regulators:

```
12 V jack ─ TPS26600 eFuse (breaker 1.74 A, off above 13.2 V) ─ 2 A polyfuse ─ VIN (12 V)
   │
   ├─ TPS54302 buck ─────────────────────────────── +5V (5.07 V, 3 A max)
   │     ├─ TPS7A8400A LDO ────────────────────────── +3V3A (3.3 V) ─ AVDD of 16 ADCs
   │     ├─ TLV75733P LDO ─────────────────────────── +3V3 (3.3 V) ─ ADC IO, clock buffers
   │     │     └─ ferrite FB1 ──────────────────────── 3V3_MIC ─ 8 mics
   │     ├─ TPS61085 boost ────────────────────────── +6V5 (+6.47 V)
   │     ├─ LMR33630B inverting buck-boost ────────── −6V5 (−6.47 V)
   │     │     ├─ LP38798 LDO ───────────────────────── +5VA (5.0 V) ─ op-amps, positive
   │     │     └─ TPS7A3301 LDO (negative) ─────────── −5VA (−5.0 V) ─ op-amps, negative
   │     └─ 74HCT595 ×16 and 74AHCT1G125 ×4 (on +5V)
   │
   └─ LM2731 boost ─────────────────────────────── VDRV (15.4 V, 18 V max) ─ 32 × UCC27524
                                                    (TX drive, 64 channels)
```

Why two kinds of regulator:

- **Switchers** (buck, boost, inverter) change the voltage by storing energy in an inductor. They lose only 10–20 % of the power, but their switching ripple is noise. They are used for the power-hungry rails.
- **LDOs** are linear: they drop the extra voltage as heat, P = (Vin − Vout) × I. They are used where noise matters, the ADCs and the op-amps. An LDO only works when its input is above the output: the +5VA LDO runs from +6V5 (1.47 V headroom), and the +3V3A LDO from +5V (1.8 V).
- **Why ±6V5 before the ±5VA LDOs:** a 5 V output from a 6.5 V input leaves 1.5 V for the LDO to clean up the switcher's ripple, and the op-amps see the cleaned supply only.
- **Why the isolation jumpers and LEDs:** each rail can be cut to find a fault, and each switcher and LDO can be powered and measured on its own (CLAUDE.md, testability rule).

Each part in the chain, with its rating and its share of the load:

| Stage (sheet section) | Part (package) | In → out | Rating | Load typ / worst | Feeds |
|---|---|---|---|---|---|
| A: input protection | TPS26600 eFuse (HTSSOP-20) | 12 V → 12 V | ILIM 1.76 A, circuit breaker 1.74 A (1.58–1.89 A; R 6.8 kΩ), OVP 13.2 V, UVLO 8.6 V | 0.68 / 1.36 A (at 11.4 V) | everything |
| B: +5V | TPS54302 buck (SOT-23-6) | 12 V → 5.07 V | 3 A, high-side limit 4 A min | 1.28 / 1.93 A | the three LDOs and ±6V5 |
| C: +6V5 | TPS61085 boost (VSSOP-8), 650 kHz | 5.07 V → +6.47 V | switch limit 2.0 A min, VIN 2.3–6 V | 0.38 / 0.48 A input | +5VA LDO |
| C: −6V5 | LMR33630B buck wired as an inverting buck-boost (HSOIC-8), 1.4 MHz | 5.07 V → −6.47 V | peak limit 3.85 A min; sees VIN + │VOUT│ = 11.5 V of its 36 V | 0.38 / 0.48 A input | −5VA LDO |
| D: ±5VA | LP38798 (+5VA, WSON-12) and TPS7A3301 (−5VA) LDOs | 6.5 V → 5.0 V | LP38798 800 mA, 3–20 V in; TPS7A3301 1 A | 0.26 / 0.32 A each | 64 OPA1678 each |
| I: +3V3A | TPS7A8400A LDO (VQFN-20) | 5.07 V → 3.3 V | 3 A, 1.1–6.5 V in | 0.45 / 0.80 A | 16 ADC AVDD |
| F: +3V3 | TLV75733PDBVR LDO (SOT-23-5) | 5.07 V → 3.3 V | 1.2 A limit min | 0.05 / 0.15 A | ADC IO, clock buffers, mic ferrite |
| E: VDRV | LM2731 boost (SOT-23-5) | 12 V → 15.4 V | switch 1.4 A min, VIN 2.7–14 V | 0.24 A CW worst (pulse-echo: quiescent) | 32 UCC27524 (VDD max 18 V) |
| H: 3V3_MIC | GZ1608D601 ferrite 600 Ω | 3.3 V → 3.3 V | — | 8 mA | 8 mics |

Every input and output voltage is inside its part's range: the TPS54302 takes 4.5–28 V, the TPS61085 2.3–6 V (we give 5.07 V, 0.93 V below its limit; its output must be at least VIN + 0.5 V, and 6.47 V is), the LMR33630B 3.8–36 V across its pins (it sees 5.07 + 6.47 = 11.5 V), the LP38798 up to 20 V (we give 6.47 V), the TPS7A8400A up to 6.5 V (we give 5.07 V), and the UCC27524 VDD up to 18 V (15.4 V nominal).

## 2. Power budget

Scenario "worst" is the design case: all 64 elements transmit continuously (CW, 0.24 A on VDRV), the ADCs draw twice their 192 kSPS estimate, the op-amps draw 5 mA per package. Scenario "typ" is expected use: pulse-echo (VDRV draws only its quiescent current), ADCs at 0.45 A.

**Input from the 12 V adapter**

| | typ | worst |
|---|---|---|
| buck input (W) | 7.37 | 11.12 |
| VDRV boost input (W) | 0.36 | 4.35 |
| total input (W) | 7.73 | 15.47 |
| adapter current at 12.0 V (A) | 0.64 | 1.29 |
| adapter current at 11.4 V, 5 % low (A) | 0.68 | 1.36 |

- Adapter rating 2 A (12 V, 24 W; decided 2026-11-29): the worst case uses **68 %**, margin 0.64 A.
- eFuse circuit breaker: 1.74 A nominal, 1.58 A minimum with tolerances (R9525 = 6.8 kΩ, since 2026-12-07): the worst case leaves **0.22 A (16 %)**. Above it the eFuse switches off after about 4 ms and retries every 540 ms; it does not damage anything, but a nuisance trip would show up as the board resetting. During start-up it limits the current to 1.76 A.

**Rails** (typ / worst): +5V 1.28 / 1.93 A; +6V5 and −6V5 output 3.31 / 4.14 W; +3V3A 0.45 / 0.80 A; +5VA and −5VA 0.26 / 0.32 A each; +3V3 0.05 / 0.15 A; VDRV quiescent / 0.24 A CW.

**Switcher and LDO temperatures** (Tj = T_ambient + P_chip × θJA, θJA from the JEDEC thermal table; chip share 80 % of a switcher's loss, the rest in its inductor, diodes and capacitors; limit 125 °C):

| Part | Typ P_loss | Worst P_loss | Tj typ, 25 / 40 °C | Tj worst, 25 / 40 °C | θJA needed for worst at 40 °C |
|---|---|---|---|---|---|
| TPS54302 buck (θJA 119) | 0.88 W | 1.33 W | 109 / 124 °C | **152 / 167 °C** | **80 °C/W** |
| LM2731 VDRV (θJA 210) | 0.05 W | 0.65 W | 34 / 49 °C | **135 / 150 °C** | **163 °C/W** |
| TPS61085 +6V5 (θJA 189) | 0.29 W | 0.37 W | 69 / 84 °C | 80 / 95 °C | — |
| LMR33630B −6V5 (θJA 43) | 0.29 W | 0.37 W | 35 / 50 °C | 38 / 53 °C | — |
| TPS7A8400A +3V3A (θJA 43.4) | 0.80 W | 1.42 W | — | 86 / 101 °C | — |
| LP38798 +5VA (θJA 35.4), TPS7A3301 −5VA (θJA 40) | 0.38 / 0.39 W | 0.47 / 0.48 W | — | 42 / 57 °C, 44 / 59 °C | — |
| TLV75733P +3V3 (θJA 180, conservative) | 0.09 W | 0.27 W | — | 73 / 88 °C | — |

Switch currents: the LM2731 peaks at 0.45 A of 1.4 A min (32 %). The TPS54302 carries 1.93 A of its 3 A rating (64 %), and its high-side limit is 4 A min. The TPS61085 boost runs at duty 0.33 and peaks at 0.61 A of its 2.0 A minimum switch limit (31 %; datasheet eqs. 1, 3, 4). The LMR33630B inverter runs at duty 0.60; its inductor (and switch) current averages Io × (1 + │Vo│ / (η Vin)) = 0.80 A and peaks at 1.03 A of its 3.85 A minimum peak limit (27 %; TI SNVA856 eqs. 2, 4, 5), 0.87 A typical (23 %).

## 3. Findings, most important first

**1. The two SOT-23 switchers are too hot on the board as drawn (must decide).** The brief assumed θJA 35 °C/W for every part. That holds for the QFN/DFN regulators with thermal vias, not for the SOT-23 switchers: the TPS54302 is 119 °C/W and the LM2731 is 210 °C/W on a JEDEC board. On the board the only copper near the buck is the two inner GND planes (checked: no outer-layer pour within 5 mm). Consequences:
- TPS54302 at worst case: 152 °C at 25 °C ambient. Even pulse-echo (typ) reaches 124 °C at 40 °C in an enclosure.
- LM2731 in continuous CW: 135 °C at 25 °C. Pulse-echo is fine (34 °C).

Recommendation (criterion 3, thermal; traded against copper area and the ground plane's noise, criterion 1): put a GND pour of about 1 cm² on the outer layer around the buck's GND pin and the LM2731's GND pin, with 4 or more stitching vias to In1 and In2 (the EVM of the TPS54302 reaches 57 °C/W with its copper; we need ≤ 80 °C/W worst at 40 °C, and ≤ 163 for the LM2731). Keep the pour off the SW node (CLAUDE.md: no heatsink on a switcher's SW node, and the pour must not run under the RX traces). Then measure the case temperature with the worst-case load (all 64 CW, 40 °C ambient) before trusting it. If the LM2731 still runs too hot in CW, options are: limit CW bursts in firmware (a duty cycle), or lower VDRV, which trades transmit amplitude.

**2. The 12 V adapter: 12 V 2 A (24 W), decided 2026-11-29.** The worst case, 1.36 A at 11.4 V, uses 68 % of it (criterion 2, hard to burn: an adapter run near its rating sags and runs hot; criterion 5, cheap: a 2 A adapter costs about the same as 1.5 A). The eFuse still sets the limit: its circuit breaker opens at 1.74 A (1.58 A minimum, R9525 = 6.8 kΩ), which leaves 16 % above the worst case; a larger adapter is safe, since the eFuse limits the current. It must be a regulated adapter: the eFuse stays off above 13.2 V. No change to the board.

**3. The ±6V5 converters have wide margins; the −6V5 inverter needs its post filter (done).** Both peak currents are about 30 % of their parts' minimum limits (section 2), L9502 saturates above the TPS61085's maximum limit (5 A against 3.2 A). L9503 is borderline: 4.97 A guaranteed (5.5 A typical) against the LMR33630B's 5.05 A maximum, so at the top of the IC's limit spread a short can push it slightly into saturation (Sunlord's Isat is a 30 % inductance drop, not a cliff); the IC's cycle-by-cycle limit and hiccup still act, and the PSpice short puts 1.67 A RMS in it against its 3.3 A rating. Accepted 2026-11-30 (DESIGN_BRIEF.md, −6V5). An inverting buck-boost draws pulsed current at both input and output, so −6V5 carries more ripple than a boost's output; the post filter L9506 + C9555 (damped by R9534 + C9556) sits after the feedback point and before the −5VA LDO (TI SNVA856 7.5). The warmest of the two is the TPS61085 (no exposed pad, θJA 189 °C/W): 95 °C at 40 °C in the worst case, inside 125 °C. Board: the LMR33630B's ground and pad are −6V5_REG, so its copper is a −6V5_REG island, not GND.

**4. The +3V3A LDO (TPS7A8400A, 3 A) carries 27 % of its rating in the worst case, but the ADC current at 192 kSPS is not in the datasheet.** The datasheet gives 23.6 mA per ADC at 48 kSPS with DRE on (the brief used 21 mA). The current barely changes between 16 kSPS (18.6 mA) and 48 kSPS (20.2 mA), so 192 kSPS should be around 25–30 mA, close to the brief's 0.45 A total. The worst case here (0.8 A, double that) is the design margin. Action: measure the AVDD current on the first ADC board, with the 192 kSPS configuration running. The LDO's 1.42 W at 0.8 A gives an 86 °C junction at 25 °C (101 °C at 40 °C), so the measurement matters more for heat than for current.

**5. Everything else passes.** Input voltages are inside every part's range; the ±6V5 outputs are set by 1 % resistors on the TPS61085's 1.238 V ±0.65 % and the LMR33630B's 1.0 V ±1.5 % references, far from the LP38798 input limit of 20 V and inside the TPS7A3301's −3 to −36 V range; the UCC27524 VDD is 15.4 V nominal, 18 V recommended maximum; the LM2731 switch limit (1.4 A min) is 3× its peak current. The FPGA headers touch our rails only at GND (checked in the netlist), so the FPGA board cannot back-feed a rail.

## 4. Assumptions and what is not verified

- Efficiencies (buck 88 %, VDRV boost 85 %, TPS61085 85 % from its datasheet curves, LMR33630B as an inverter 85 % from TI SNVA856) are assumed. They set the input current; verify on the bench with the power meter, to confirm the margins to the adapter and the eFuse.
- The 80 % chip share of a switcher's loss is an estimate.
- θJA values are the JEDEC board figures from the datasheets. The copper of the real board may do better or worse; the measurement in finding 1 settles it.
- The TLV75733P is the DBV package in the netlist, and its θJA is not legible in the datasheet text; 180 °C/W is used as a conservative value. Its loss is small.
- Inrush at power-up, inductor saturation during load steps, and the LEDs' current are not in the budget.
- Pulse-echo VDRV average current is not simulated; the CW case bounds it.

## 5. Where the numbers come from

- Load per rail: netlist of `kicad/aesa.kicad_sch` (parts on each net), with the typical current per part from the datasheets: TLV320ADC5140 (`tlv320adc5140.pdf`, typical supply current table), OPA1678 (`opa1678.pdf`, quiescent current), SPH0641LU4H-1, UCC27524 (`ucc27524.pdf`, VDD quiescent and static), 74AHCT1G125 (`sn74ahct1g125.pdf`).
- Ratings: TPS54302 current limit (`tps54302.pdf`, current-limit table), TPS61085 switch limit 2.0–3.2 A (`tps61085.pdf` §7.5), LMR33630 current limits 3.85–5.05 A peak and 2.9–4.1 A valley (`lmr33630.pdf` §7.5), LM2731 switch limit (`lm2731.pdf`), TPS26600 current limit table (`tps2660.pdf`), LP38798 800 mA and 20 V (`lp38798.pdf`), TPS7A8400A 3 A and 6.5 V (`tps7a84a.pdf`), TPS7A3301 (`tps7a33.pdf`), TLV757P 1.2 A minimum current limit (`tlv757p.pdf`).
- Thermal: TPS54302 table §5.4 (`tps54302.pdf` p. 4, rendered), LM2731 §6.4, TPS61085 (DGK 189.3 °C/W, `tps61085.pdf` §7.4), LMR33630 (DDA 42.9 °C/W, `lmr33630.pdf` §7.4), TPS7A8400A (RGR 43.4 °C/W, `tps7a84a.pdf` §6.4), LP38798 (DNT 35.4 °C/W, `lp38798.pdf` §6.4), TPS26600 (38.6 °C/W).
- TX load: `sim/reports/tx_cw.md` (0.24 A at 15.4 V, all 64 elements in CW).
