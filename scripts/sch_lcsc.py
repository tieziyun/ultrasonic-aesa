"""Give every placed symbol an LCSC field (CLAUDE.md: every part needs an LCSC number or
a hand-solder/consigned mark).

Missing LCSC fields are filled from scripts/parts.json (written by scripts/bom.py, keyed by
"value|footprint"), else from KNOWN by value, else "TBD". With --force, existing fields are
overwritten from parts.json too (run after bom.py). Power symbols and PWR_FLAGs are skipped.

Every part with a known maker's part number also gets a hidden MPN field, kept in step with its LCSC
field: scripts/mpn.json (written by scripts/bom.py) maps the LCSC number, or for a part bought
elsewhere its value, to the MPN and maker. Copper-only parts (test points, solder jumpers) have none.

  python scripts/sch_lcsc.py [--force] kicad/*.kicad_sch
"""

import json
import os
import re
import sys
from common import block_end

_PJ = os.path.join(os.path.dirname(__file__), "parts.json")
PARTS = json.load(open(_PJ)) if os.path.exists(_PJ) else {}
_MJ = os.path.join(os.path.dirname(__file__), "mpn.json")
MPNS = json.load(open(_MJ, encoding="utf-8")) if os.path.exists(_MJ) else {}
FORCE = "--force" in sys.argv

# Checked part numbers (value -> LCSC). Keep in sync with skidl/channel.py and the brief.
KNOWN = {
    "UCC27524DR": "C465729",
    "OPA1678IDR": "C192421",
    "BAV99": "C2500",
    "74HCT595D": "C282339",
    "SPH0641LU4H-1": "C2879853",
    "TMP1075DGKR": "C2864807",
    "CUSP-TR80-15-2500-TH": "hand-solder",
}


def set_prop(blk, name, val):
    """Write a hidden property into a symbol block (lines), replacing its value if it is there.
    Returns (lines, changed)."""
    text = "\n".join(blk)
    if f'(property "{name}"' in text:
        new = re.sub(rf'\(property "{name}" "[^"]*"', f'(property "{name}" "{val}"', text, count=1)
        return new.split("\n"), new != text
    x, y = re.search(r"\(at ([\d.\-]+) ([\d.\-]+)", text).groups()
    prop = [f'\t\t(property "{name}" "{val}"', f"\t\t\t(at {x} {y} 0)",
            "\t\t\t(effects", "\t\t\t\t(font", "\t\t\t\t\t(size 1.27 1.27)", "\t\t\t\t)",
            "\t\t\t\t(hide yes)", "\t\t\t)", "\t\t)"]
    k = next(n for n, l in enumerate(blk) if l.startswith("\t\t(pin ") or l.startswith("\t\t(instances"))
    return blk[:k] + prop + blk[k:], True


def add_fields(path):
    lines = open(path, encoding="utf-8").read().split("\n")
    out, i, added, mpns = [], 0, 0, 0
    while i < len(lines):
        out.append(lines[i])
        if lines[i] == "\t(symbol":
            j = block_end(lines, i)
            blk = lines[i + 1:j + 1]
            text = "\n".join(blk)
            lib_id = re.search(r'\(lib_id "([^"]+)"\)', text).group(1)
            value = re.search(r'\(property "Value" "([^"]*)"', text).group(1)
            fpm = re.search(r'\(property "Footprint" "([^"]*)"', text)
            fp = fpm.group(1) if fpm else ""
            code = PARTS.get(f"{value}|{fp}") or KNOWN.get(value) or \
                ("none (copper)" if fp.startswith(("TestPoint:", "Jumper:SolderJumper")) else "TBD")
            if lib_id.startswith("power:"):
                pass
            elif '(property "LCSC"' in text:
                new = re.sub(r'\(property "LCSC" "[^"]*"', f'(property "LCSC" "{code}"', text, count=1)
                if FORCE and new != text and code != "TBD":  # never replace a real number with TBD
                    blk = new.split("\n")
                    added += 1
            else:
                blk, _ = set_prop(blk, "LCSC", code)
                added += 1
            if not lib_id.startswith("power:"):   # MPN from the part's LCSC field as it now stands
                lcsc = re.search(r'\(property "LCSC" "([^"]*)"', "\n".join(blk)).group(1)
                m = MPNS.get(lcsc.split(" ")[0]) or MPNS.get(value)
                if m:
                    blk, changed = set_prop(blk, "MPN", m["mpn"])
                    mpns += changed
            out += blk
            i = j + 1
            continue
        i += 1
    open(path, "w", encoding="utf-8").write("\n".join(out))
    return added, mpns


if __name__ == "__main__":
    for p in [a for a in sys.argv[1:] if not a.startswith("--")]:
        n, m = add_fields(p)
        print(p, n, "LCSC fields added or changed,", m, "MPN fields")
