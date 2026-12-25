# External review tools

Second opinions beside the project's own checks (KiCad ERC/DRC, `check_design.py`, `block_check.py`, the
schematic-reviewer and layout-reviewer subagents). Found by a search in six languages on 2026-12-24; almost
every tool is in English, and none replaces an engineer's review.

Every finding these tools give is a candidate: check it in the netlist and the datasheet before acting on it.

## 1. Schematic: tried on 2026-12-24

Run on the whole design after the ADC and buffer sheets were redrawn (2364 parts, 1441 nets).

| Tool | What ran | Result |
|---|---|---|
| **Universal Netlist** 2.0.2 (IntelligentElectron, Apache-2.0) | its own ERC on `aesa.kicad_pro` | 1 error, a false alarm (eFuse SHDN, below); 335 warnings that only flag unnamed nets |
| **kicad-happy** 2.3.1 (installed plugin) | `analyze_schematic.py` (1158 findings, almost all detections), protocol checks, SPICE stage | no real fault; SPICE stage skipped 505 of 506 circuits (its ngspice runs fail on Windows) |
| **kicad-mcp-pro** 4.38.1 (oaslananka, AGPL-3.0) | `run_erc`, `project_quality_gate`, `sch_check_power_flags`, `sch_visual_qa`, `sch_cosmetic_score` | ERC 0 (KiCad's own), schematic gates PASS; cosmetic points only |
| **Boulder hardware skills** 0.21.0 (gkochievi, MIT) | `board-review/scripts/kicad_review.py --kicad-cli` | no real schematic fault (board items in section 2) |
| **Hardware Design Toolkit** (ctresb, MIT) | `battery-and-power/scripts/check_rails.py` with every IC's supply range typed from our datasheets | 22 of 22 supply checks pass |
| **skidl-skills** (nickkraakman) | `validate-footprints.py` on `skidl/channel.py`; SKiDL ERC through `skidl/hybrid_test.py` | footprints valid; ERC no errors or warnings |
| **NextBoard** (LeoKemp223, Chinese) | its schematic checklist (`review-checklists.md`, 原理图评审), applied by hand | every item covered or not applicable (no MCU, USB, RF or battery) |

Not tried, each needs the user:
- **revlo-cli** (rebels-software, Apache-2.0): needs an OpenAI or Anthropic API key and sends the schematic to that service.
- **Traceformer.io**: hosted; the design is uploaded.
- **DRCY** (arXiv 2603.15672): runs on AllSpice Hub, needs an account there.

### Points worth acting on

1. **Cosmetics** (kicad-mcp-pro `sch_visual_qa`): **fixed 2026-12-25**, 23 warnings down to 1 (a false alarm, below).
   - The rail indicators' GND symbols touched the LEDs' emission arrows, which reach 0.76 mm past the cathode end:
     the LED with its cathode on top now hangs a grid step below the wire, and the other ends a grid step above
     its GND (`led()` in `build_cells.py`). The notes under the +VIN and +5VA indicators moved down to make room.
   - IC names and values sat inside the outline of the pins. `sch_fields.py` now puts them above the top pins
     (right of the body); the one-gate buffers (clk_buf, en_buf) carry theirs right of the output pin.
   - Channel sheet: U101's name and value below the op-amp; the −5VA symbols point down, away from U101C and C102.
   - L9502 moved a grid step right, off U9502's corner.
   - Cosmetic scores now: channel 82, headers 60 (it is graded on orientation), every other sheet 94–100.
2. **MPN fields**: **added 2026-12-25**. Every part with a part number (2241 of 2364; the test points and solder
   jumpers are bare copper) has a hidden MPN field. `sch_lcsc.py` writes it from `scripts/mpn.json`, which
   `bom.py` writes beside `parts.json`; the board footprints get it through `place.py --keep`.
3. **Tightest supply margins** (from `check_rails.py`), both inside the limits:
   - TLV75733P input: 5.5 V maximum against +5V's 5.27 V worst case.
   - TLV320ADC5140 AVDD: 3.0–3.6 V against +3V3A's 3.23–3.37 V.

### False alarms (checked; no need to look again)

| Tool | Finding | Why it is wrong |
|---|---|---|
| Universal Netlist | U9508 ~SHDN undriven (only TP9520) | The chip drives it to 2.7 V (2–3.4 V) itself through about 10 µA (TPS2660 datasheet: V(SHDN) 2.7 V at 0.1 µA in the electrical characteristics; "Low Current Shutdown Control"): open = on, test point to GND = off |
| kicad-happy, Boulder | No pull-ups on F_ADC_SCL, F_ADC_SDA1–4, F_TEMP_SDA | Each has 2.2 k to FPGA_3V3 on the i2c_iso sheet; the tools do not treat a supply that arrives through the header as a rail |
| kicad-happy, Boulder | No pull-ups on AIR_SCL/AIR_SDA | They reach the panel bus, which has its pull-ups, through R9914/R9915 (33 Ω) |
| kicad-happy | IC power pins with no DC source on FPGA_3V3 | FPGA_3V3 comes in on the header |
| kicad-happy | U9509 GND pin on −6V5_REG | Inverting buck-boost: the IC's ground is the negative output |
| kicad-happy | VIN_F has no source | It is fed through fuse F9501 |
| kicad-happy | Circular enable on U9502 | EN is tied to VIN |
| kicad-happy | Rails behind open solder jumpers have no source | Deliberate: the jumpers are soldered closed one rail at a time at bring-up |
| kicad-happy | TMP1075 address conflict | A1/A0 = 00, 01, 10, 11 |
| kicad-happy | U9508 MODE needs a pull-down | Wrong advice: MODE open is the circuit breaker with auto-retry we chose, and MODE is referred to RTN, not GND |
| kicad-happy | PG of U9507/U9509 has no pull-up | Unused on purpose (no power-good line, 2026-12-24) |
| kicad-happy | R9502 510 k pull-up too high | It is the top of the TPS54302 EN divider (510k/100k, off below about 7.3 V) |
| kicad-happy | TX_EN1–4 are UARTs crossing domains | They are enable lines |
| Boulder | 41 near-duplicate net names | The same local net in each instance of a repeated sheet, or ± rail pairs |
| Boulder | U9509 VCC has no capacitor to GND | Its capacitor goes to −6V5_REG, the IC's ground |
| kicad-mcp-pro | U101 and its pin-3 GND symbol (#PWR107) overlap on the channel sheet | The tool merges the three units of the OPA1678 into one outline: the supply unit's pins make the op-amp unit look 15 mm tall. The GND symbol clears the drawn op-amp, and moving it would put it on the INV2 wire |
| NextBoard checklist | No test points on the ADC and TX data lines or the mic bus | The mic bus is reached through J9903/J9904 (brief section 5); the data lines at the ribbon headers |

## 2. Board: for later, when the board is placed and routed

### Tools and how to run them

| Tool | Board checks | How |
|---|---|---|
| **Universal Netlist** | `run_drc` (opens, shorts, dangling copper, isolated pours), `query_board_distance` (any two pins, parts, nets, the edge), `query_board_net`, `get_board_rules`, `render_board` (crops on parts or nets) | Windows binary from the GitHub release (`gh release download -R IntelligentElectron/universal-netlist -p "universal-netlist-windows-x64.exe"`, check `checksums.txt`); then `universal-netlist-windows-x64.exe run_drc --board <abs path>\aesa.kicad_pcb`. Use single commands only: in MCP-server mode the binary updates itself. `npx` needs Node 22.15 or newer (this machine has 20) |
| **kicad-happy** | `analyze_pcb.py --full`, `cross_analysis.py`, EMC (`emc/scripts/analyze_emc.py`, 44 rules), `analyze_thermal.py`, `analyze_gerbers.py` | Already installed (plugin). Set `PYTHONUTF8=1` on Windows |
| **kicad-mcp-pro** | `project_quality_gate` with `manufacturer: jlcpcb` (PCB, placement, DFM gates), `pcb_visual_qa`, `dfm_run_manufacturer_check` | Python 3.13 or newer (we have 3.14): `python -m venv <dir>`, then `<dir>\Scripts\python -m pip install kicad-mcp-pro`. Call its tools over MCP (`serve --transport stdio --mode readonly --profile full --project-dir <dir>`); set `KICAD_MCP_KICAD_CLI` to KiCad's kicad-cli. **Run it on a copy of `kicad/`**: it writes an `output/` folder into the project even read-only |
| **Boulder** `board-review` | decoupling distance per IC power pin, thermal vias under exposed pads, track width against current (`--current NET=AMPS`), edge clearance, silkscreen over pads, ESD near connectors, fiducials, EMC (pour stitching, fast nets over plane gaps, return vias) | `git clone https://github.com/gkochievi/boulder-hardware-skills`; `python skills\board-review\scripts\kicad_review.py <copy>\aesa.kicad_pro --kicad-cli --kicad-cli-cmd "%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe" --json -o review.json` (standard library only) |
| **pcb-review** (pjcau, esp32-emu-turbo) | scored review by domain (power integrity and others) | not tried yet |
| **Hardware Design Toolkit** `build-package` | release gate: fab files, assembler BOM/CPL with stock check | needs its `hw/` workspace layout |
| **DRCY**, **Traceformer.io** | hosted reviews | need an account and an upload |

### Items they already raised on the unrouted board (2026-12-24)

Look at these when the board is placed and routed. Many will change by then.

- **C9530** (−5VA_REG): pad 1 at 0.0 mm from the board edge (Boulder; kicad-mcp-pro lists it outside the board). Probably one of the 2 `copper_edge_clearance` DRC violations.
- **U9507** (TPS7A8400A, +3V3A): Boulder found the nearest +5V capacitor 235 mm from its IN pins. Its input capacitor in the schematic is C9539 (10 µF); check where C9539 sits.
- **U9505** (LM2731, VDRV boost): nearest VIN capacitor 35.4 mm from its VIN pin.
- Capacitors farther than 3–5 mm:
  - U9508 OUT: 6.7 mm.
  - U9503: 6.4 and 6.7 mm.
  - U9509: 5.4 mm.
  - TMP1075s and TCA9517As: 3.8–4.1 mm.
  - −6V5 at U9504: only bulk capacitors.
- −5VA and −6V5 have short tracks of 0.25–0.30 mm, below the Power class width of 0.50 mm.
- Silkscreen of L9501 and C9507 over neighbouring pads.
- TVS D9533 is 10.1 mm from the jack J9501 (Boulder's limit is 10 mm).
- kicad-mcp-pro's placement gate:
  - Transducer footprints LSxx01 overlap capacitors Cxx02/Cxx06/Cxx07 in every channel; check whether that is intended.
  - Its "connectors far from the edge" items measure from the part's centre and include the solder jumpers; ignore them.
- Both inner GND zones are stored unfilled; the gates count that as blocking. `block_check.py` refills before DRC.
