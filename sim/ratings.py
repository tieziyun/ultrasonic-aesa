"""Ratings of the power-sheet parts, for the stress checks in sim/run.py.

Each entry: (what is stressed, the measurement it is compared with, rating, unit, source). Sources are the
datasheets in docs/datasheets/ or the LCSC listing of the part actually ordered (scripts/parts.json).
The ICs' own limits (switch current limits, output ratings, thermal) are checked separately in run.py.
"""

import re

DERATE = 0.8   # at the design load a part should use at most 80 % of its rating
HEADROOM = 1.2  # the second load case: every load 20 % above the design worst case; must stay within 100 %


def rating(lib, value):
    """Ratings for one part: list of (quantity, measurement kind, limit, unit, source)."""
    v = value
    if lib == "Device:R":
        return [("power", "P", 0.1, "W", "0603 thick film, 1/10 W (UNI-ROYAL 0603WAF datasheet, code WA)")]
    if lib in ("Device:C", "Device:C_Polarized"):
        m = re.search(r"(\d+)V", v)
        return [("voltage", "V", float(m.group(1)), "V", f"rated {m.group(1)} V (value field)")] if m else []
    if lib == "Device:L":
        table = {"10u Isat>=5A": (4.6, 5.0, "Bourns SRN8040TA-100M: 4.6 A rated, 5 A saturation"),
                 "10u Isat>=2A": (2.45, 3.5, "Sunlord SWPA6045S100MT: 2.45 A rated, 3.5 A saturation"),
                 "1u Isat>=4A": (4.15, 5.7, "Sunlord SWPA4030S1R0NT: 4.15 A rated, 5.7 A saturation"),
                 "4.7u Isat>=5A": (3.3, 5.5, "Sunlord SWPA6045S4R7MT: 3.3 A rated, 5.5 A saturation (LCSC listing)")}
        if v in table:
            irms, isat, src = table[v]
            return [("peak current (saturation)", "IP", isat, "A", src), ("RMS current (heating)", "IR", irms, "A", src)]
        return []
    if lib == "Device:D_Schottky":
        return [("average current", "IA", 1.0, "A", "SS14: 1 A average (datasheet)"),
                ("reverse voltage", "VR", 40.0, "V", "SS14: 40 V (datasheet)")]
    if lib == "Device:LED":
        return [("current", "IA", 0.030, "A", "KT-0603G: 30 mA DC (datasheet)")]
    if lib == "Device:L_Ferrite":
        return [("current", "IR", 0.200, "A", "GZ1608D601TF: 200 mA rated (Sunlord table)")]
    if lib == "Device:Polyfuse":
        return [("current", "IR", 2.0, "A", "SMD1812P200TF16: 2 A hold (LCSC listing)")]
    if lib == "Connector_Generic:Conn_01x02":
        return [("current", "IR", 3.0, "A", "PZ254V-11-02P header: 3 A (datasheet)")]
    return []
