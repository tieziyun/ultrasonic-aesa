"""Rebuild the KiCad groups of the board in place: one per block instance (CH01..CH64, ADC01..ADC16, TXG01..TXG16,
TXEN1..4, CLKB1..10, MIC1..8, TEMP1..4, ISO1..6, I2CB1..3, Headers) and one per power section, named after its number on the power sheets
(PWR1 12 V input .. PWR8 +3V3A, PWR_GND the ground test points). Nothing is moved, added or deleted, so hand
placement and routing stay as they are. Close the board in KiCad first.

  python3 scripts/regroup.py [board.kicad_pcb]      (default kicad/aesa.kicad_pcb)
"""

import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import board_open  # noqa: E402
from place import PCB, regroup  # noqa: E402


def main(path):
    if board_open(path):
        raise SystemExit(f"{Path(path).name} is open in KiCad: close it first (this script rewrites the file)")
    board = pcbnew.LoadBoard(str(path))
    before = len(list(board.Groups()))
    n = regroup(board)
    board.Save(str(path))
    print(f"{Path(path).name}: {before} groups replaced by {n}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else PCB)
