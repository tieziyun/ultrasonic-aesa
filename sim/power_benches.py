"""Testbenches for the two power sheets: the supply, the loads and the directives drawn into the LTspice schematics
written by sim/kicad2asc.py. Three per sheet, all on the same schematic:

  <sheet>_cold    from power-on at the design (worst-case) load: start-up overshoot and switch currents
  <sheet>_ripple  steady state at the design load, exact waveforms (no compression): voltages and ripple
  <sheet>_load    steady state, stepped at 100 % and 120 % of the design load: stress on every part and IC

Loads are the power budget's worst case (docs/power_budget.md) as resistors at the nominal rail voltage; HR scales
them (HR = 1.2: every load 20 % higher). "Steady state" runs start from the operating point (.ic), because the
LDO soft starts take 0.1-0.3 s and TI's TPS7A3301 model settles slowly through its feed-forward capacitor; the
TPS54302 uses its model's own STEADY_STATE option for the same reason.
"""

ANALOG_INC = [".include ../models/vendor/TPS61085_TRANS.LIB", ".include ../models/vendor/LMR33630B_TRANS.LIB",
              ".include ../models/lmr33630b_wrap.lib", ".include ../models/vendor/LP38798.LIB",
              ".include ../models/vendor/TPS7A3301.lib", ".include ../models/vendor/TPS7A84_TRANS.LIB",
              ".include ../models/power_parts.lib"]
MAIN_INC = [".include ../models/vendor/TLV75733P_TRANS.lib", ".include ../models/vendor/TPS54302_TRANS.LIB",
            ".include ../models/vendor/LM2731X_TRANS.LIB", ".include ../models/power_parts.lib"]

# design (worst-case) loads, ohms at the nominal rail voltage
ANALOG_LOADS = [("RLOAD_P5VA", "P5VA", "0", 15.6),     # +5VA 0.32 A (64 OPA1678 at 5 mA)
                ("RLOAD_N5VA", "N5VA", "0", 15.6),     # -5VA 0.32 A
                ("RLOAD_P3V3A", "P3V3A", "0", 4.125)]  # +3V3A 0.8 A (16 ADC AVDD, twice the 192 kSPS estimate)
MAIN_LOADS = [("RLOAD_P5V", "P5V", "0", 2.76),        # rest of +5V: 1.84 A (1.99 A less this sheet's +3V3 LDO)
              ("RLOAD_VDRV", "VDRV", "0", 64.2),      # VDRV 0.24 A (all 64 elements in CW)
              ("RLOAD_P3V3", "P3V3", "0", 22.0),      # +3V3 0.15 A
              ("RLOAD_MIC", "3V3_MIC", "0", 412.0)]   # 3V3_MIC 8 mA (8 mics)

ANALOG_OP = [".ic V(6V5_REG)=6.47 V(P6V5)=6.47 V(FB_6V5)=1.238",
             ".ic V(N6V5_REG)=-6.47 V(N6V5_F)=-6.47 V(N6V5)=-6.47 V(FB_M6V5)=-5.47",
             ".ic V(5VA_REG)=5.0 V(P5VA)=5.0 V(N5VA_REG)=-5.03 V(N5VA)=-5.03 V(FB_M5VA)=-1.184",
             ".ic V(3V3A_REG)=3.3 V(P3V3A)=3.3 V(Net-_U9507-NR_SS_)=0.8"]
MAIN_OP = [".ic V(VIN_JACK)=12 V(VIN_PROT)=12 V(VIN_F)=12 V(VIN)=12 V(EN_5V)=1.97 V(EN_VDRV)=12",
           ".ic V(5V_REG)=5.07 V(P5V)=5.07 V(FB_5V)=0.596 V(VDRV_REG)=15.4 V(VDRV)=15.4 V(FB_VDRV)=1.23",
           ".ic V(3V3_REG)=3.3 V(P3V3)=3.3 V(3V3_MIC)=3.3"]


def loads(table, scaled):
    return [(n, a, b, f"{{{r}/HR}}" if scaled else f"{r}") for n, a, b, r in table]


def bench(sheet, kind):
    analog = sheet == "power_analog"
    inc = ANALOG_INC if analog else MAIN_INC
    table = ANALOG_LOADS if analog else MAIN_LOADS
    name = f"{sheet}_{kind}"
    src = ("VSUP_P5V", "P5V", "0") if analog else ("VSUP_JACK", "VIN_JACK", "0")
    params = {} if analog else {"U9501": "STEADY_STATE=1"}
    if kind == "cold":
        ramp = "PWL(0 0 100u 5.07)" if analog else "PWL(0 0 1m 12)"
        ic = [".ic V(Net-_U9507-NR_SS_)=0.8 V(NR_M5VA)=-1.176"] if analog else []
        save = (".save V(P5V) V(P6V5) V(N6V5) V(P5VA) V(N5VA) V(P3V3A) I(L9502) I(L9503) I(L9506)" if analog else
                ".save V(VIN) V(P5V) V(VDRV) V(P3V3) V(3V3_MIC) I(L9501) I(L9504) I(VSUP_JACK)")
        tran = ".tran 0 8m 0 50n" if analog else ".tran 0 10m 0 50n"
        return dict(name=name, sources=[src + (ramp,)], loads=loads(table, False), params={},
                    directives=inc + ic + [tran, ".options plotwinsize=0", save, f".include {name}.meas"])
    supply = "5.07" if analog else "12"
    op = ANALOG_OP if analog else MAIN_OP
    # the main sheet's operating point does not converge from these initial voltages with the switching models
    # ("source stepping failed"): start the transient straight from them (uic), as TI's STEADY_STATE option intends
    tran = ".tran 0 6m 0 50n" if analog else ".tran 0 3m 0 50n uic"
    if kind == "ripple":
        save = (".save V(P5V) V(P6V5) V(N6V5) V(P5VA) V(N5VA) V(P3V3A) I(L9502) I(L9503) I(L9506) I(VSUP_P5V)"
                if analog else ".save V(VIN) V(P5V) V(VDRV) V(P3V3) V(3V3_MIC) I(L9501) I(L9504) I(VSUP_JACK)")
        return dict(name=name, sources=[src + (supply,)], loads=loads(table, False), params=params,
                    directives=inc + op + [tran, ".options plotwinsize=0", save, f".include {name}.meas"])
    return dict(name=name, sources=[src + (supply,)], loads=loads(table, True), params=params,
                directives=inc + op + [".param HR=1", ".step param HR list 1 1.2", tran, f".include {name}.meas"])


def window(sheet):
    """Steady-state measurement window (s) for the ripple and load benches."""
    return ("4m", "6m") if sheet == "power_analog" else ("2m", "3m")


# measurements beyond the per-part stress lines: (name, expression, kind) per bench kind
def ic_meas(sheet, kind):
    t1, t2 = window(sheet)
    w = f"FROM {t1} TO {t2}"
    if sheet == "power_analog":
        if kind == "cold":
            return [".meas tran max6p MAX V(P6V5) FROM 0 TO 8m", ".meas tran min6n MIN V(N6V5) FROM 0 TO 8m",
                    ".meas tran isw1_su MAX I(L9502) FROM 0 TO 8m",
                    ".meas tran isw2_su MAX abs(I(L9503)) FROM 0 TO 8m",
                    ".meas tran end5n FIND V(N5VA) AT 8m", ".meas tran end5p FIND V(P5VA) AT 8m"]
        common = [f".meas tran isw1 MAX I(L9502) {w}", f".meas tran isw2 MAX abs(I(L9503)) {w}"]
        if kind == "ripple":
            return common + [f".meas tran {n} AVG V({v}) {w}" for n, v in
                             (("v6p", "P6V5"), ("v6n", "N6V5"), ("v5p", "P5VA"), ("v5n", "N5VA"), ("v33", "P3V3A"))] + \
                [f".meas tran {n} PP V({v}) FROM 5m TO 6m" for n, v in
                 (("pp6p", "P6V5"), ("pp6n", "N6V5"), ("pp5p", "P5VA"), ("pp5n", "N5VA"), ("pp33", "P3V3A"))] + \
                [".meas tran d5n FIND V(N5VA) AT 6m", ".meas tran d5n0 FIND V(N5VA) AT 4m",
                 f".meas tran iin AVG I(VSUP_P5V) {w}"]
        return common + [
            f".meas tran i_lp38798 AVG I(RJP9502) {w}", f".meas tran i_tps7a3301 AVG -I(RJP9503) {w}",
            f".meas tran i_tps7a8400a AVG I(RJP9507) {w}",
            f".meas tran pd_lp38798 AVG (V(P6V5)-V(5VA_REG))*I(RJP9502) {w}",
            f".meas tran pd_tps7a3301 AVG (V(N5VA_REG)-V(N6V5))*(-I(RJP9503)) {w}",
            f".meas tran pd_tps7a8400a AVG (V(P5V)-V(3V3A_REG))*I(RJP9507) {w}",
            # IC dissipation: V x I into each power pin (BOOT and VCC average to zero; signal pins carry µA)
            f".meas tran pd_tps61085 AVG V(P5V)*(Ix(U9502:IN)+Ix(U9502:EN))+V(SW_P)*Ix(U9502:SW) {w}",
            f".meas tran pd_lmr33630 AVG V(P5V)*(Ix(U9509:VIN)+Ix(U9509:EN))+V(SW_N)*Ix(U9509:SW)"
            f"+V(N6V5_REG)*(Ix(U9509:PGND)+Ix(U9509:PAD)) {w}",
            f".meas tran v6p AVG V(P6V5) {w}", f".meas tran v6n AVG V(N6V5) {w}",
            f".meas tran v5p AVG V(P5VA) {w}", f".meas tran v5n AVG V(N5VA) {w}", f".meas tran v33 AVG V(P3V3A) {w}"]
    if kind == "cold":
        return [".meas tran max5 MAX V(P5V) FROM 0 TO 10m", ".meas tran maxdrv MAX V(VDRV) FROM 0 TO 10m",
                ".meas tran il5_su MAX I(L9501) FROM 0 TO 10m", ".meas tran ildrv_su MAX I(L9504) FROM 0 TO 10m",
                ".meas tran iin_su MAX -I(VSUP_JACK) FROM 0 TO 10m",
                ".meas tran end5 AVG V(P5V) FROM 9m TO 10m", ".meas tran enddrv AVG V(VDRV) FROM 9m TO 10m"]
    common = [f".meas tran il5 MAX I(L9501) {w}", f".meas tran ildrv MAX I(L9504) {w}",
              f".meas tran iin AVG -I(VSUP_JACK) {w}"]
    if kind == "ripple":
        return common + [f".meas tran {n} AVG V({v}) {w}" for n, v in
                         (("v5", "P5V"), ("vdrv", "VDRV"), ("v33", "P3V3"), ("vmic", "3V3_MIC"))] + \
            [f".meas tran {n} PP V({v}) FROM 2.5m TO 3m" for n, v in (("pp5", "P5V"), ("ppdrv", "VDRV"), ("pp33", "P3V3"))]
    return common + [
        f".meas tran i_tps54302 AVG I(L9501) {w}", f".meas tran i_tlv757 AVG I(RJP9504) {w}",
        f".meas tran pd_tps54302 AVG V(VIN)*Ix(U9501:VIN)+V(SW_5V)*Ix(U9501:PH)+V(BOOT_5V)*Ix(U9501:BOOT)"
        f"+V(EN_5V)*Ix(U9501:EN)+V(FB_5V)*Ix(U9501:VSENSE) {w}",
        f".meas tran pd_lm2731 AVG V(VIN)*Ix(U9505:VIN)+V(SW_VDRV)*Ix(U9505:SW)+V(FB_VDRV)*Ix(U9505:FB)"
        f"+V(EN_VDRV)*Ix(U9505:SHDN_N) {w}",
        f".meas tran pd_tlv757 AVG V(P5V)*Ix(U9506:VIN)+V(3V3_REG)*Ix(U9506:VOUT)+V(P5V)*Ix(U9506:EN) {w}",
        f".meas tran pd_efuse AVG (V(VIN_JACK)-V(VIN_PROT))*(-I(VSUP_JACK)) {w}",
        f".meas tran v5 AVG V(P5V) {w}", f".meas tran vdrv AVG V(VDRV) {w}", f".meas tran v33 AVG V(P3V3) {w}"]
