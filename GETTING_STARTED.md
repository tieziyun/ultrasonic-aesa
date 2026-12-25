# Getting started

How to set up a Windows PC to work on this project: open and edit the KiCad design, regenerate the schematic,
run every simulation, and work with Claude Code. Section 5 covers moving from another computer.

Everything below is Windows 10/11 (Home is enough). Commands are for a Command Prompt (`cmd.exe`) unless
a section says otherwise.

## 1. Software

| Software | Version used | Install to | Needed for | Required? |
|---|---|---|---|---|
| Git | 2.55 | default | cloning, the pre-commit hook | yes |
| KiCad | **10.0.6** | **per-user**: `%LOCALAPPDATA%\Programs\KiCad\10.0`, with the 3D models | the design itself; its Python runs every script in `scripts/` | yes |
| Extra packages in KiCad's Python | skidl 3.0.0, numpy, matplotlib, the MCP server's list (it brings pymupdf and requests) | KiCad's own Python | the generators (`build_cells.py` needs the MCP server's Python code), the schematic PDF with its part pop-ups (`export_pdf.py`, pymupdf), SKiDL spec | yes |
| KiCad MCP server (mixelpixx/KiCAD-MCP-Server) | **v2.8.2** | `C:\GitHub\tools\KiCAD-MCP-Server` | `scripts/build_cells.py` calls its handlers to draw every cell sheet; Claude Code draws the channel sheet with it | yes |
| Node.js | 20 LTS (20.14) | default | runs the KiCad MCP server | yes |
| Python (python.org, 64-bit) | **3.14** (3.14.11; since 2026-12-24, was 3.11, which still works) | per-user, **Add to PATH** ticked | `sim/run.py` and the PSpice tools in `sim/`; the review tools that need Python 3.13 or newer | yes |
| numpy, matplotlib, pymupdf | any recent (numpy 1 or 2) | that Python | the simulation reports and plots; reading datasheet PDFs | yes |
| LTspice | 24 (24.0.9) | default per-user: `%LOCALAPPDATA%\Programs\ADI\LTspice` | the signal-path simulations | yes |
| PSpice for TI | 23.1 (23.10.001) | default: `C:\Cadence\PSpiceTI`, user home `C:\cds_spb_home` | the power-supply simulations, with TI's signed models (they come with it) | yes, for power simulations |
| Claude Code | 2.x | — | AI-assisted work (`CLAUDE.md` holds its rules) | optional |
| kicad-happy plugin for Claude Code | 2.3.1, from `aklofas/kicad-happy` | Claude Code plugin | KiCad, BOM and part-search skills; the project enables it in `.claude/settings.json`. `scripts/datasheets.py` (the last step of `scripts/bom.py`) uses its LCSC lookup script | with Claude Code, and for `bom.py`'s datasheet step |
| Eclipse Temurin JRE | **25** (portable zip, folder `jdk-25.0.4.1+1-jre`) | `C:\GitHub\tools\jre25\` | runs Freerouting (needs Java 25) | optional |
| Freerouting | 2.5.0 (`fr-2.5.0.jar`) | `C:\GitHub\tools\freerouting\jar\` | autorouting; not part of the normal block-by-block routing | optional |
| Review tools: Universal Netlist 2.0.2, kicad-mcp-pro, Boulder `board-review` | see `docs/review_tools.md` | each in its own folder; kicad-mcp-pro in its own Python 3.13+ virtual environment | second-opinion checks of the schematic and the board | optional |
| A PDF viewer with tooltips | Acrobat, Edge or Firefox | — | the part pop-ups in `docs/schematics/aesa_schematic.pdf` | recommended |
| VS Code, GitHub CLI | any | — | editing, GitHub | optional |
| AMD Vivado | 2026.1 | `C:\AMDDesignTools` | the FPGA design (not in this repository yet) | later |

**Paths matter.** The scripts look for KiCad in `%LOCALAPPDATA%\Programs\KiCad\10.0` (so a per-user install),
LTspice in `%LOCALAPPDATA%\Programs\ADI\LTspice`, PSpice for TI in `C:\Cadence\PSpiceTI` with its models in
`C:\cds_spb_home\cdssetup\pspTILibDir`, and the helper tools in `C:\GitHub\tools`. Nothing depends on the
Windows user name. To keep the helper tools elsewhere, set a user environment variable `AESA_TOOLS` to that
folder (the scripts and `.mcp.json` both read it). Keep the repository at `C:\GitHub\ultrasonic-aesa`: Claude
Code keeps its project notes under a folder named after that path.

**Hardware:** 16 GB RAM works; 32 GB is better with KiCad, Vivado and a browser open together. PSpice for TI
runs one simulation at a time on about one core, so a fast single core matters more than many cores; the
whole-sheet power runs take 2.5–6 hours each on a laptop.

## 2. Install, step by step

1. **Git.** Install from git-scm.com.
2. **Clone the repository** and turn on its pre-commit hook (it refuses a schematic change committed without
   the regenerated schematic PDF):
   ```
   mkdir C:\GitHub
   cd /d C:\GitHub
   git clone https://github.com/tieziyun/ultrasonic-aesa.git
   cd ultrasonic-aesa
   git config core.hooksPath .githooks
   mkdir build
   ```
3. **KiCad 10.0** from kicad.org (Windows download, version 10.0.x). In the installer choose to install **for the
   current user only** (the scripts expect `%LOCALAPPDATA%\Programs\KiCad\10.0`) and keep the **3D models**
   component ticked (every footprint needs one). Then **start KiCad once** and accept the default global
   symbol and footprint library tables: they do not exist until KiCad has run. The project's own libraries
   (`kicad/aesa.kicad_sym`, `kicad/aesa.pretty`, `kicad/aesa.3dshapes`) are found through the project's own
   tables, with relative paths.
4. **Node.js 20 LTS** from nodejs.org.
5. **KiCad MCP server**, version 2.8.2 exactly (the generators call its Python handlers; another version may
   draw differently):
   ```
   mkdir C:\GitHub\tools
   git clone --branch v2.8.2 --depth 1 https://github.com/mixelpixx/KiCAD-MCP-Server.git C:\GitHub\tools\KiCAD-MCP-Server
   cd /d C:\GitHub\tools\KiCAD-MCP-Server
   npm install
   npm run build
   ```
   The project's `.mcp.json` starts it (`node C:\GitHub\tools\KiCAD-MCP-Server\dist\index.js`) with KiCad's
   Python.
6. **Packages in KiCad's Python** (SKiDL, plotting, and the MCP server's list):
   ```
   "%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe" -m pip install skidl==3.0.0 numpy matplotlib -r C:\GitHub\tools\KiCAD-MCP-Server\requirements.txt
   ```
7. **Python 3.14** from python.org (64-bit; tick "Add python.exe to PATH"), or from a terminal:
   ```
   winget install --id Python.Python.3.14 --exact --override "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 InstallLauncherAllUsers=0"
   ```
   Open a new terminal afterwards (the PATH change reaches only new ones); `python --version` must say 3.14.
   If `python` opens the Microsoft Store, turn off the `python.exe` entries under Settings → Apps → Advanced
   app settings → App execution aliases. Then:
   ```
   python -m pip install numpy matplotlib pymupdf
   ```
8. **LTspice 24** from analog.com/ltspice, default install. Start it once so it unpacks its component library.
9. **PSpice for TI** from ti.com/tool/PSPICE-FOR-TI (a free myTI account is needed to download it). Default
   install location. Start it once and sign in with the myTI account if it asks. TI's models used here come with it, signed, in
   `C:\cds_spb_home\cdssetup\pspTILibDir`: `TPS26600_TRANS`, `TPS26601_TRANS`, `TPS54302_TRANS`,
   `LM2731X_TRANS`, `TLV75733P_TRANS`, `tps61085`, `LMR33630B_TRANS`, `LP38798`, `TPS7A3301`, `TPS7A84_TRANS`.
   Never edit them: PSpice for TI then limits a run to 3 probed signals.
10. **Claude Code** (optional), from Anthropic's Claude Code documentation; sign in, then open it in the
    repository folder and add the plugin:
    ```
    /plugin marketplace add aklofas/kicad-happy
    /plugin install kicad-happy@kicad-happy
    ```
    The project's subagents (`.claude/agents/`) and the MCP server entry (`.mcp.json`) come with the repository.
    `/mcp` should list `kicad` as connected.
11. **Freerouting** (optional, autorouting only). Download the Temurin **JRE 25** zip for Windows x64 from
    adoptium.net and unpack it into `C:\GitHub\tools\jre25\`, so that `jre25\<its folder>\bin\java.exe` exists
    (any 25.x build; `scripts/route_lib.py` finds it). Put `fr-2.5.0.jar` from
    github.com/freerouting/freerouting/releases in `C:\GitHub\tools\freerouting\jar\`. Run it once, then set
    `"router": {"fanout": {"enabled": false}}` in `%APPDATA%\freerouting\freerouting.json` (its fanout stage puts a
    via on every pad and takes hours; the scripts place the ground vias themselves).
12. **Review tools** (optional, second opinions on the schematic and the board): install and run them as
    `docs/review_tools.md` describes, each in its own folder outside the repository. Run kicad-mcp-pro and Boulder
    on a copy of the `kicad` folder: they write output files into the project they read.

## 3. Check that everything works

From the repository folder, in a Command Prompt:

```
cd /d C:\GitHub\ultrasonic-aesa
set KPY=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe
set KCLI=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe
%KCLI% sch erc -o build\erc.rpt kicad\aesa.kicad_sch
%KPY% scripts\check_design.py
python sim\psp_xcheck.py
python sim\run.py mic_supply
copy sim\psp\in_ovp.cir build\
"C:\Cadence\PSpiceTI\tools\bin\pspice.exe" -r -e C:/GitHub/ultrasonic-aesa/build/in_ovp.cir
findstr /c:"JOB CONCLUDED" build\in_ovp.out
git restore docs/design-check.md sim/reports
```

What each line should show:

| Check | Expected |
|---|---|
| ERC | `Found 0 violations` (KiCad, the schematic and its libraries are found) |
| `check_design.py` | 19 lines `[PASS]`, ending `{'PASS': 19}` (KiCad's Python, pcbnew, footprints and 3D models) |
| `psp_xcheck.py` | `0 errors` (the power netlists match the schematic; finds TI's models) |
| `run.py mic_supply` | `mic_supply: PASS` in a few seconds (KiCad's netlist export, LTspice, numpy and matplotlib) |
| PSpice for TI | `JOB CONCLUDED` after about 20 s (PSpice runs headless and finds TI's library) |
| `git restore` | drops the re-dated report and design-check files the checks wrote |

Then open `kicad\aesa.kicad_pro` in KiCad, and the board, to see that the 3D viewer shows every part.

## 4. Working on it

- **Schematic:** edit the generator scripts, not the sheets (except `channel`), then run `gen_top.py` and the
  rest of the "Rebuild" list in `README.md`. The rules are in `CLAUDE.md`, section Workflow.
- **Board:** close the board in KiCad before running a board script (they refuse while KiCad's lock file is
  there), and reopen it afterwards.
- **Simulations:** `python sim\run.py <name>` (names in `sim/reports/README.md`). PSpice runs one simulation at a
  time: do not use PSpice for TI's window while a queue runs. A run whose netlist is unchanged is skipped. To end
  a queue after the current run, create an empty file `sim\psp\STOP`.
- **Long runs:** keep the PC on mains and set sleep to **Never** (Settings → System → Power). The
  queue asks Windows to stay awake, but closing a laptop lid or a Windows Update restart still stops a run;
  pause updates during multi-hour runs.

## 5. Moving to a new computer

1. **On the old computer:** commit and push everything (`git status` clean, `git push`).
2. **On the new computer:** install as in section 2 and clone to `C:\GitHub\ultrasonic-aesa` (the same path).
3. **Copy what git does not carry** (USB drive or network share), from the old computer to the same place:

   | What | Size | Why |
   |---|---|---|
   | `C:\GitHub\ultrasonic-aesa\sim\psp\*.npz` | about 230 MB | the power-simulation waveforms. Without them `sim\run.py` re-runs every PSpice bench before writing a report: about 26 hours |
   | `C:\GitHub\tools\` (whole folder) | about 520 MB | the built MCP server, Freerouting and Java 25: replaces steps 5 and 11 (step 6 is still needed) |
   | `%USERPROFILE%\.claude\projects\c--GitHub-ultrasonic-aesa\memory\` | under 1 MB | Claude Code's notes about this project (decisions, tool quirks) |
   | `C:\GitHub\ultrasonic-aesa\.claude\settings.local.json` | small | your local Claude Code permission choices (not in git) |
   | `%APPDATA%\freerouting\freerouting.json` | small | Freerouting with fanout off (only if you use it) |

   `build\` need not be copied: the scripts regenerate it.
4. Nothing in the repository names a Windows user: the scripts, `.mcp.json` and the agent files find KiCad
   through `%LOCALAPPDATA%`, so a different user name needs no change.
5. Run the checks of section 3.
