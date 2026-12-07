# Power 1: the whole sheet from plug-in

**Question:** Plugging in a 12.6 V adapter with the whole board at its worst-case load: does the eFuse stay on, and does every rail come up without overshooting a downstream part's rating?

**Answer: the simulation did not run.**

```
Traceback (most recent call last):
  File "C:\GitHub\ultrasonic-aesa\sim\run.py", line 1445, in main
    checks, fig, answer = spec["fn"]()
                          ^^^^^^^^^^^^
  File "C:\GitHub\ultrasonic-aesa\sim\run.py", line 1337, in <lambda>
    fn=lambda: psp_block("power_main"), part="Power", tool="PSpice for TI",
               ^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\GitHub\ultrasonic-aesa\sim\run.py", line 665, in psp_block
    psp_queue.run_one(psp_benches.BY_NAME[n])
  File "C:\GitHub\ultrasonic-aesa\sim\psp_queue.py", line 113, in run_one
    r = psprun.run(cir, timeout=b["timeout"])
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\GitHub\ultrasonic-aesa\sim\psprun.py", line 139, in run
    return wait(start(cir), cir, timeout)
                ^^^^^^^^^^
  File "C:\GitHub\ultrasonic-aesa\sim\psprun.py", line 46, in start
    cir.with_suffix(ext).unlink(missing_ok=True)
  File "C:\Users\Tiezi\AppData\Local\Programs\Python\Python311\Lib\pathlib.py", line 1147, in unlink
    os.unlink(self)
PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: 'C:\\GitHub\\ultrasonic-aesa\\sim\\psp\\main_plug.out'

```

## Assumptions

- Every power IC is TI's own transient model, loaded unedited from PSpice for TI's signed library (`C:\cds_spb_home\cdssetup\pspTILibDir`); PSpice for TI's run report confirms each one (table below).
- Resistors, capacitors and inductors are ideal with their schematic values, except: the aluminium electrolytics carry their datasheet ESR (0.34 Ω, VZH101M1HTR-0810); the worst-case corner runs scale the ceramics of 1 µF and up to 60 % (tolerance and DC-bias loss) and the inductors to 80 %. No inductor saturation is modelled: in normal running and overload the peak currents are checked against the guaranteed saturation ratings instead; in output shorts the inductors go past them (see the plan, section 6).
- SS14 Schottky: onsemi MBRS140 parameters (1 A / 40 V class). SS54 Schottky (the rail clamps D9506, D9512, D9513): fitted to the MDD datasheet, 0.17 V at 0.1 A and 0.30 V at 1 A typical, 0.55 V at 5 A maximum. LEDs: KT-0603G green (2.55 V at 1 mA) and KT-0603R red (1.75 V at 1 mA); BZT52C16 Zener 16 V at 5 mA, soft knee. All as inline .MODEL lines, which PSpice for TI accepts (isAllowed in its run report).
- Solder jumpers (simulated soldered closed) and the fitted J9502 shunt are 1 mΩ, the polyfuse 0.1 Ω (no trip), the ferrite its 0.45 Ω DC resistance.
- Loads are the power budget's worst case (docs/power_budget.md) as resistors; load steps are current sources with a 1 A/µs edge; the adapter is an ideal source behind a 1 µH, 50 mΩ cable (about 1.5 m).
- Runs that start in steady state set initial voltages (.IC) on the rails and feedback nodes and use the TPS54302 model's own STEADY_STATE option; PSpice solves the rest of the operating point from them.
- Thermal behaviour (junction temperatures) is not simulated here: see docs/power_budget.md.

Run 2026-12-07 11:36 with PSpice for TI by `sim/run.py power_main`. Testbench: `sim/psp_benches.py`, `sim/pspnet.py`, `sim/psp_checks.py`, `sim/psp_queue.py`.
