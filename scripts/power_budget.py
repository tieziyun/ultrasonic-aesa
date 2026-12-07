"""Power budget of the whole board: what every converter and LDO delivers, what it draws from the 12 V
adapter, and how hot its junction runs. Prints the tables; docs/power_budget.md explains them.

    python scripts/power_budget.py

Currents are per rail (A). "typ" = expected use, "worst" = design case (all 64 elements in CW, ADCs at
twice the 192 kSPS estimate). Ratings and thermal resistances are from docs/datasheets/ (the part named
in each line). Efficiencies, inductor ripple and the chip share of the loss are assumptions, not datasheet
numbers, and are marked as such below.
"""

AMBIENT = (25, 40)  # °C: lab, and inside the enclosure
ADAPTER_V = 12.0
ADAPTER_LOW = 0.95  # adapter 5 % low
ADAPTER_RATED_A = 2.0  # 12 V 2 A regulated adapter (user, 2026-11-29; barrel jack, 5.5 x 2.1 mm)
EFUSE_ILIM_A = 1.76  # TPS26600, R_ILIM 6.8 k: I_OL = 12 kOhm.A / R (12 k -> 1.0 A, 8 k -> 1.5 A); circuit breaker 1.74 A (1.58-1.89)
EFUSE_TOL = 0.05  # I(OL) accuracy at 1.5 A: 1.425-1.575 A (+-5 %)

# ---- loads on each rail: (rail, name, typ A, worst A, note)
LOADS = [
    ("+3V3A", "16 x TLV320ADC5140 AVDD", 0.45, 0.80,
     "datasheet 23.6 mA per ADC at 48 kSPS (DRE on); 192 kSPS not in the table, so worst = 2x estimate"),
    ("+3V3", "16 x ADC IOVDD, 10 x 74LVC2G34, pull-ups", 0.05, 0.15, "estimate; 0.15 A is the design allowance"),
    ("3V3_MIC", "8 x SPH0641LU4H-1", 0.008, 0.008, "datasheet IDD 0.85-1.0 mA each"),
    ("+5V", "16 x 74HCT595 + 4 x 74AHCT1G125 + LEDs", 0.01, 0.02, "static current only, small"),
    ("+5VA", "64 x OPA1678 (2 mA per amp typ, 2 amps per package)", 0.256, 0.32,
     "4 mA per package typ, 5 mA worst; the -5VA rail carries the same current"),
    ("-5VA", "same 64 OPA1678 (return current)", 0.256, 0.32, "as +5VA"),
    ("VDRV", "32 x UCC27524 (64 drivers), CW worst", 0.02, 0.24,
     "worst = all 64 elements in CW, 0.24 A (sim/reports/tx_cw.md); typ = quiescent only (pulse-echo "
     "average is below CW)"),
]

# ---- assumptions (not datasheet numbers)
EFF_BUCK, EFF_BOOST = 0.88, 0.85
EFF_6V5P = 0.85  # TPS61085: datasheet Figures 3-4 show 80-90 % at 0.1-0.5 A
EFF_6V5N = 0.85  # LMR33630B as an inverting buck-boost: TI SNVA856 4.3 estimates about 85 %
CHIP_SHARE = 0.8  # share of a switcher's loss dissipated in its own package (rest: inductor, caps, diode)
F_LM2731, L_LM2731 = 1.6e6, 10e-6  # datasheet 1.56 MHz at 5 V; brief inductor 10 µH
F_TPS61085, L_TPS61085 = 650e3, 10e-6  # FREQ = GND: 650 kHz (datasheet); L9502 10 µH (schematic)
F_LMR33630, L_LMR33630 = 1.4e6, 4.7e-6  # LMR33630B: 1.4 MHz (datasheet); L9503 4.7 µH (schematic)
ILIM_TPS61085 = 2.0  # A, switch current limit minimum (datasheet 7.5)
ISC_LMR33630 = 3.85  # A, high-side (peak) current limit minimum (datasheet 7.5)

V_5V = 5.07  # TPS54302 output: 75k/10k + 100 pF (brief)
V_6V5P = 1.238 * (1 + 63.4 / 15)  # TPS61085, VFB 1.238 V: 63.4k/15k
V_6V5N = 1.0 * (1 + 82 / 15)  # LMR33630B, VFB 1.0 V above its ground (-6V5_REG): 82k/15k
V_VDRV = 15.4  # LM2731 output (150k/13k)
V_3V3A, V_3V3, V_5VA, V_5VA_N = 3.3, 3.3, 5.0, 5.0

# junction-to-ambient, °C/W, JEDEC board (no extra copper), from the datasheets' thermal tables
THETA = {
    "TPS54302": 118.9,  # SOT-23 DDC; datasheet 57.2 on the official EVM (lots of copper)
    "LM2731": 209.9,  # SOT-23 DBV/MF
    "TPS61085": 189.3,  # VSSOP-8 (DGK)
    "LMR33630": 42.9,  # HSOIC-8 with pad (DDA)
    "LP38798": 35.4,  # WSON-12 4x4 (DNT)
    "TPS7A8400A": 43.4,  # VQFN-20 3.5x3.5 (RGR)
    "TPS7A3301": 40.0,  # VQFN RGW (same package family; datasheet 31-34 for its own layout)
    "TLV75733P": 180.0,  # netlist part is the SOT-23 DBV; its θJA is not legible in the datasheet text, so a
    # conservative value (the DYD package is 60.3). Loss is 0.27 W, so this is not a limit.
    "TPS26600": 38.6,  # HTSSOP PWP
}
TJ_MAX = 125.0  # °C, the recommended operating junction limit TI uses for these parts


def load(rail, kind):
    i = 1 if kind == "worst" else 0
    return sum(l[2 + i] for l in LOADS if l[0] == rail)


def totals(kind):
    """Currents and powers of the whole board for one scenario ('typ' or 'worst')."""
    d = {}
    # +6V5 boost (TPS61085) and -6V5 inverting buck-boost (LMR33630B) feed the two analog LDOs
    d["p_6v5p_out"], d["p_6v5n_out"] = V_6V5P * load("+5VA", kind), V_6V5N * load("-5VA", kind)
    d["p_6v5p_in"], d["p_6v5n_in"] = d["p_6v5p_out"] / EFF_6V5P, d["p_6v5n_out"] / EFF_6V5N
    d["p_6v5_out"] = d["p_6v5p_out"] + d["p_6v5n_out"]
    d["p_6v5_in"] = d["p_6v5p_in"] + d["p_6v5n_in"]
    d["i_6v5_in"] = d["p_6v5_in"] / V_5V
    # +5V rail: +3V3A LDO, +3V3 LDO (input current = output current) and the two +-6V5 converters
    d["i_5v"] = load("+3V3A", kind) + load("+3V3", kind) + d["i_6v5_in"] + load("+5V", kind)
    d["p_5v_out"] = V_5V * d["i_5v"]
    d["p_buck_in"] = d["p_5v_out"] / EFF_BUCK
    # VDRV boost
    d["p_vdrv_out"] = V_VDRV * load("VDRV", kind)
    d["p_vdrv_in"] = d["p_vdrv_out"] / EFF_BOOST
    d["i_vdrv_in"] = d["p_vdrv_in"] / ADAPTER_V
    # adapter
    d["p_in"] = d["p_buck_in"] + d["p_vdrv_in"]
    d["i_adapter"] = d["p_in"] / ADAPTER_V
    d["i_adapter_low"] = d["p_in"] / (ADAPTER_V * ADAPTER_LOW)
    return d


def switch_peaks(d, kind):
    """(duty, average, peak) switch current of the LM2731, the TPS61085 and the LMR33630B."""
    # LM2731 boost: D = 1 - Vin/Vout, ripple dI = Vin * D / (L f)
    dv = 1 - ADAPTER_V / V_VDRV
    ripple = ADAPTER_V * dv / (L_LM2731 * F_LM2731)
    avg = d["i_vdrv_in"]
    lm = (dv, avg, avg + ripple / 2)
    # TPS61085 boost (datasheet eqs. 1, 3, 4): D = 1 - Vin eta / Vs; switch peak = dI/2 + Io / (1 - D)
    db = 1 - V_5V * EFF_6V5P / V_6V5P
    ib = load("+5VA", kind) / (1 - db)
    rb = V_5V * db / (L_TPS61085 * F_TPS61085)
    # LMR33630B inverting buck-boost (SNVA856 eqs. 2, 4, 5): D = |Vo| / (|Vo| + eta Vin); inductor (= switch)
    # average Io (1 + |Vo| / (Vin eta)), peak = average + dI/2 with dI = Vin D / (L f)
    di = V_6V5N / (V_6V5N + EFF_6V5N * V_5V)
    ii = load("-5VA", kind) * (1 + V_6V5N / (V_5V * EFF_6V5N))
    ri = V_5V * di / (L_LMR33630 * F_LMR33630)
    return lm, (db, ib, ib + rb / 2), (di, ii, ii + ri / 2)


def tj(loss, theta, t_amb):
    return t_amb + loss * theta


def run():
    res = {k: totals(k) for k in ("typ", "worst")}
    w, t = res["worst"], res["typ"]

    print("## Input from the 12 V adapter")
    print(f"{'':32s}{'typ':>9s}{'worst':>9s}")
    for label, key in [("buck input W", "p_buck_in"), ("VDRV boost input W", "p_vdrv_in"),
                       ("total input W", "p_in"), ("adapter current at 12.0 V (A)", "i_adapter"),
                       ("adapter current at 11.4 V (A)", "i_adapter_low")]:
        print(f"{label:32s}{t[key]:9.2f}{w[key]:9.2f}")
    lim_min = EFUSE_ILIM_A * (1 - EFUSE_TOL)
    print(f"adapter rating {ADAPTER_RATED_A} A: worst case uses {w['i_adapter_low'] / ADAPTER_RATED_A:.0%} "
          f"(11.4 V); margin {ADAPTER_RATED_A - w['i_adapter_low']:.2f} A")
    print(f"eFuse trip {EFUSE_ILIM_A} A nominal, {lim_min:.2f} A minimum: worst-case margin "
          f"{lim_min - w['i_adapter_low']:.2f} A ({(lim_min - w['i_adapter_low']) / lim_min:.0%})")

    print("\n## Rails (typ / worst)")
    for label, key in [("+5V load (A)", "i_5v"), ("+6V5/-6V5 output (W)", "p_6v5_out"),
                       ("+5V output (W)", "p_5v_out")]:
        print(f"{label:32s}{t[key]:9.2f}{w[key]:9.2f}")

    print("\n## Switchers (typ / worst)")
    for kind, d in (("typ", t), ("worst", w)):
        loss = d["p_buck_in"] - d["p_5v_out"]
        chip = CHIP_SHARE * loss
        row = {a: tj(chip, THETA["TPS54302"], a) for a in AMBIENT}
        print(f"TPS54302 +5V [{kind}]: load {d['i_5v']:.2f} A of 3 A rated ({d['i_5v'] / 3:.0%}); "
              f"loss {loss:.2f} W (chip {chip:.2f}); Tj {row[25]:.0f} °C at 25 °C, {row[40]:.0f} °C at 40 °C "
              f"with θJA 118.9; θJA needed for 125 °C at 40 °C: {(TJ_MAX - 40) / chip:.0f} °C/W")
    lm_t, lm_w = switch_peaks(t, "typ")[0][1:], switch_peaks(w, "worst")[0][1:]
    for kind, d, pk in (("typ", t, lm_t), ("worst", w, lm_w)):
        loss = d["p_vdrv_in"] - d["p_vdrv_out"]
        chip = CHIP_SHARE * loss
        row = {a: tj(chip, THETA["LM2731"], a) for a in AMBIENT}
        print(f"LM2731 VDRV [{kind}]: output {d['p_vdrv_out']:.2f} W, input {d['p_vdrv_in']:.2f} W, "
              f"input avg {pk[0]:.2f} A, peak {pk[1]:.2f} A of 1.4 A min ({pk[1] / 1.4:.0%}); loss {loss:.2f} W "
              f"(chip {chip:.2f}); Tj {row[25]:.0f} °C at 25 °C, {row[40]:.0f} °C at 40 °C with θJA 209.9; "
              f"θJA needed for 125 °C at 40 °C: {(TJ_MAX - 40) / chip:.0f} °C/W")
    for kind, d in (("typ", t), ("worst", w)):
        _, pb, pi = switch_peaks(d, kind)
        for name, part, pk, lim, lim_note, p_in, p_out in (
                ("TPS61085 +6V5", "TPS61085", pb, ILIM_TPS61085, "switch limit", d["p_6v5p_in"], d["p_6v5p_out"]),
                ("LMR33630B -6V5", "LMR33630", pi, ISC_LMR33630, "peak limit", d["p_6v5n_in"], d["p_6v5n_out"])):
            loss = p_in - p_out
            chip = CHIP_SHARE * loss
            th = THETA[part]
            print(f"{name} [{kind}]: input {p_in / V_5V:.2f} A at 5.07 V; D {pk[0]:.2f}, inductor avg {pk[1]:.2f} A, "
                  f"peak {pk[2]:.2f} A of {lim:.2f} A min {lim_note} ({pk[2] / lim:.0%}); loss {loss:.2f} W, chip "
                  f"{chip:.2f} W -> Tj {tj(chip, th, 25):.0f} °C at 25 °C, {tj(chip, th, 40):.0f} °C at 40 °C (θJA {th})")

    print("\n## LDOs (typ / worst; loss = (Vin - Vout) × I)")
    ldos = [
        ("TPS7A8400A +3V3A (ADCs)", V_5V, V_3V3A, "+3V3A", "TPS7A8400A", 3.0, "3 A rating"),
        ("LP38798 +5VA (op-amps)", V_6V5P, V_5VA, "+5VA", "LP38798", 0.8, "800 mA rating"),
        ("TPS7A3301 -5VA (op-amps)", V_6V5N, V_5VA_N, "-5VA", "TPS7A3301", 1.0, "1 A max"),
        ("TLV75733P +3V3 (logic)", V_5V, V_3V3, "+3V3", "TLV75733P", 1.2, "1.2 A current limit min"),
    ]
    for name, vin, vout, rail, part, cap, cap_note in ldos:
        it, iw = load(rail, "typ"), load(rail, "worst")
        lt, lw = (vin - vout) * it, (vin - vout) * iw
        th = THETA[part]
        print(f"{name}: {it:.2f} / {iw:.2f} A ({iw / cap:.0%} of {cap_note}); loss {lt:.2f} / {lw:.2f} W; "
              f"Tj worst {tj(lw, th, 25):.0f} °C at 25 °C, {tj(lw, th, 40):.0f} °C at 40 °C (θJA {th})")


if __name__ == "__main__":
    run()
