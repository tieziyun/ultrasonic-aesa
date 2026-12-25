# Ultrasonic AESA panel

A 40 kHz in-air phased array, an acoustic "AESA". It has 64 transducers in an 8 × 8 grid, and each one can transmit or listen under FPGA control, element by element and ping by ping. Eight wideband MEMS microphones sit around the edge of the grid. Every element's raw waveform (amplitude and phase) is digitised and streamed to an ALINX AXU3EGB (Zynq UltraScale+ ZU3EG) board, which does the beamforming.

Uses: 3-D sonar imaging, gesture and hand tracking, Doppler motion sensing, and continuous-wave split mode, where some elements transmit while the rest listen.

**Status (2026-12-13):** the schematic is complete: ERC 0 violations, 19 of 19 design checks pass, every part has a datasheet, a 3D model and an LCSC number, except the 64 transducers, which are bought elsewhere and hand-soldered (about $357 of parts per board). Every simulation passes: 20 of the receiver, transmitter, array, microphone supply, clocks and board-to-board link, and 47 PSpice-for-TI runs of the power supply with TI's own models. Every part is placed on the board; routing is under way block by block. Requirements, decisions and parts: [DESIGN_BRIEF.md](DESIGN_BRIEF.md). Rules for the FPGA design: [docs/fpga_developer_notes.md](docs/fpga_developer_notes.md).

## Read the schematic

**[docs/schematics/aesa_schematic.pdf](docs/schematics/aesa_schematic.pdf)**: the whole schematic in one PDF, one A3 page per sheet, regenerated on every schematic change. Page 1 is a block diagram of how the signal flows; click a block to open its sheet, and "<< up to" at the top of each page to go back. The bookmarks follow the hierarchy. Hover over a part to see its value, maker's part number, LCSC number, footprint and datasheet; click it to open the datasheet (Acrobat, Edge, Firefox and most viewers).

| Page | Sheet | What it is |
|---|---|---|
| 1 | top | **Block diagram**: FPGA → headers → isolation wall → TX drive → transceivers → receive amplifiers → ADCs → back through the wall to the FPGA, plus mics, sensors and power. The wall's left side runs on the FPGA board's power, its right side on the panel's |
| 2 | `headers` | The two 40-pin ribbon headers to the AXU3EGB, idle pulls, I²C pull-ups, FPGA_3V3, the two mic bus headers (not fitted) |
| 3–4 | group, `iso8_tx` ×3 | Isolation to the panel: SN74LVC8T245 buffers for the TX lines (47 Ω outputs) |
| 5–7 | group, `iso8_rx` ×3, `i2c_iso` ×3 | Isolation to the FPGA and I²C: SN74LVC8T245 for ADC, mic and alert data (100 Ω outputs), TCA9517A for I²C. With these, either board can be powered first |
| 8–9 | group, `clk_buf` ×10 | The 10 clock buffers; one 74LVC2G34 with 47 Ω series outputs (the clocks need no isolation: the 74LVC2G34 is safe unpowered) |
| 10–12 | group, `tx_group` ×16, `en_buf` ×4 | TX drive: a 74HCT595 shift register and two UCC27524 gate drivers per 4 elements; TX-enable buffers |
| 13–14 | group, `channel` ×64 | The 8 × 8 array; one transceiver: crossed-diode T/R switch, CUSP-TR80 element, limiter, OPA1678 gain stage, 40 kHz band-pass |
| 15–16 | group, `adc` ×16 | The 16 ADCs and their I²C groups; one TLV320ADC5140, 4 channels at 192 kSPS, TDM to the FPGA |
| 17–18 | group, `mic` ×8 | The 8 microphones, paired on 4 data lines; one SPH0641LU4H-1 |
| 19–20 | group, `temp` ×4 | Four TMP1075 temperature sensors beside the hot parts |
| 21 | `power` | Power 1: 12 V jack → eFuse → VIN, +5V buck, VDRV 15 V boost (switchable, with its over-voltage clamp), +3V3, 3V3_MIC, ground test points |
| 22 | `power_analog` | Power 2 (analog): ±6V5 → low-noise ±5VA for the receivers, +3V3A for the ADCs; the power tree and the first power-up checklist |

Each block that repeats is drawn once and reused, so a change to `channel` applies to all 64 channels. KiCad's own export of every instance (143 pages) is left in `build/aesa_schematic_full.pdf`.

## Key numbers

| | |
|---|---|
| Elements | 64 × Same Sky CUSP-TR80-15-2500-TH (40 kHz transceiver, Ø9.8 mm) + 8 × SPH0641LU4H-1 MEMS mics |
| TX drive | 0–15 V square wave per element, 16 serial data lines at 10 MHz, per-element per-sample control |
| RX chain | Gain ×22 (+27 dB) in the amplifier, ×6.7 (+16.5 dB) to the ADC pin after the input divider; 31–51 kHz pass band; 1 m echo 93 dB above the noise ([simulated](sim/reports/README.md)) |
| ADC | 16 × TI TLV320ADC5140, 24-bit, 192 kSPS per channel, all 64 channels sampled at once, TDM to the FPGA, I²C configuration |
| Power | One 12 V barrel jack, regulated 12 V 2 A (24 W) adapter. Every rail has a test point, an isolation jumper and an indicator: green LED = rail up, red = rail reversed, built to survive a fault |
| Board | One 4-layer board, 192 × 335 mm (JLC04161H-7628, ENIG): transducers on the front, all SMT parts on the back |
| FPGA link | Two 40-pin ribbons, 3.3 V LVCMOS, about 15 cm, through buffers so either board can be powered first |

## Repository

| Path | Contents |
|---|---|
| [GETTING_STARTED.md](GETTING_STARTED.md) | Setting up a Windows PC for this project: software, install steps, checks, moving computers |
| [DESIGN_BRIEF.md](DESIGN_BRIEF.md) | Requirements, decisions with reasons and sources, parts, pinouts, open questions |
| `kicad/` | KiCad 10 project `aesa.kicad_pro`, the source of truth |
| `scripts/` | Generators: `build_cells.py` (every cell sheet except `channel`: ADC, TX, buffers, mic, headers, power), `gen_top.py` (block diagram, group sheets, references), `sch_annotate.py` (channel title and notes), `export_pdf.py` (PDFs), plus field and LCSC helpers |
| `skidl/` | Reference spec of each block in SKiDL (values, nets, LCSC numbers) |
| `sim/` | Simulations, all run by `sim/run.py`, which writes [sim/reports/](sim/reports/README.md): LTspice testbenches (the channel circuit is exported from the KiCad schematic before every run) and the PSpice-for-TI power benches (`psp_*.py`: netlists built from the power sheets and cross-checked against them) |
| `docs/schematics/` | The schematic PDF (one page per sheet, linked) |
| `docs/*.md` | [fpga_developer_notes.md](docs/fpga_developer_notes.md) (every rule for the FPGA design), [waveguide.md](docs/waveguide.md) (what the front waveguide must do), [power_budget.md](docs/power_budget.md) (power tree, budget, temperatures), [power_supply_design_simulation_plan.md](docs/power_supply_design_simulation_plan.md) (power design, simulations, bring-up), [power_ics.md](docs/power_ics.md) (power ICs: model, price, stock), [routing_and_emi.md](docs/routing_and_emi.md), [design-check.md](docs/design-check.md) (`scripts/check_design.py`), [bom.md](docs/bom.md) |
| `docs/assembly/` | Assembly drawing (front and back with every reference), for building and repair |
| `docs/datasheets/` | A datasheet PDF for every part on the board, with an [index](docs/datasheets/README.md); kept in step with the BOM by `scripts/datasheets.py` |
| [CLAUDE.md](CLAUDE.md) | Working rules for the AI assistant on this project |

## Rebuild

Set-up first: **[GETTING_STARTED.md](GETTING_STARTED.md)** lists every program needed (KiCad 10.0 per-user, its Python packages, the KiCad MCP server, Python 3.11, LTspice 24, PSpice for TI, optional Claude Code and Freerouting), how to install each, a check that all of them work, and how to move the project to another computer. Then run from the repository root in a Windows terminal:

```
set KPY=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe
set KCLI=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe
%KPY% scripts\build_cells.py
%KPY% scripts\sch_annotate.py
%KPY% scripts\sch_lcsc.py kicad\adc.kicad_sch kicad\tx_group.kicad_sch kicad\en_buf.kicad_sch kicad\clk_buf.kicad_sch kicad\mic.kicad_sch kicad\temp.kicad_sch kicad\iso8_tx.kicad_sch kicad\iso8_rx.kicad_sch kicad\i2c_iso.kicad_sch kicad\headers.kicad_sch kicad\power.kicad_sch kicad\power_analog.kicad_sch
%KPY% scripts\sch_sim.py kicad\power.kicad_sch kicad\power_analog.kicad_sch
%KPY% scripts\gen_top.py
%KCLI% sch erc kicad\aesa.kicad_sch
%KPY% scripts\check_design.py
python sim\run.py
```

`sim\run.py` with no names runs everything, including the PSpice power benches (several hours; a bench whose netlist has not changed is skipped). `python sim\psp_xcheck.py` checks every power netlist against the schematic on its own.

The `channel` sheet is drawn by hand (with the KiCad MCP server) and is not regenerated; everything else is. `gen_top.py` ends by exporting the schematic PDF, and the git pre-commit hook (`.githooks/pre-commit`, enabled with `git config core.hooksPath .githooks`) refuses a commit that changes a sheet without the matching PDF.

Board (placement, 3D models, assembly drawing):

```
%KPY% scripts\make_3d.py
%KPY% scripts\place.py --keep
%KPY% scripts\placement_check.py
%KCLI% pcb drc kicad\aesa.kicad_pcb
%KPY% scripts\assembly_pdf.py
```

BOM (needs internet: it queries JLCPCB for parts, stock and prices, and takes a few minutes):

```
%KPY% scripts\bom.py
%KPY% scripts\sch_lcsc.py --force kicad\channel.kicad_sch kicad\adc.kicad_sch kicad\tx_group.kicad_sch kicad\en_buf.kicad_sch kicad\clk_buf.kicad_sch kicad\mic.kicad_sch kicad\temp.kicad_sch kicad\iso8_tx.kicad_sch kicad\iso8_rx.kicad_sch kicad\i2c_iso.kicad_sch kicad\headers.kicad_sch kicad\power.kicad_sch kicad\power_analog.kicad_sch
%KPY% scripts\gen_top.py
```

`bom.py` writes the costed BOM `docs/bom.md`, the JLCPCB upload file `fab/bom_jlcpcb.csv`, `scripts/parts.json`, from which `sch_lcsc.py` fills every part's LCSC field, and `scripts/mpn.json`, from which it fills the MPN field.

## Next

1. Board routing, in the order of [DESIGN_BRIEF.md](DESIGN_BRIEF.md) section 11: copper for the two SOT-23 switchers, the new power parts and the LDO sections 7–8, then the buffer strip and the parts added 2026-12-08/09 (test pads, jack TVS and damping capacitor, air-sensor ESD clamp); then the connections between blocks (block-by-block workflow in CLAUDE.md) and fabrication outputs for JLCPCB.
2. After routing: re-run the board-to-board simulations with the real trace lengths.
3. Waveguide ([docs/waveguide.md](docs/waveguide.md)), the FPGA design ([docs/fpga_developer_notes.md](docs/fpga_developer_notes.md)) and the calibration set-up; first power-up follows [docs/power_supply_design_simulation_plan.md](docs/power_supply_design_simulation_plan.md) section 7.
