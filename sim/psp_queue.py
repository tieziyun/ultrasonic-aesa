"""Write and run the PSpice-for-TI power benches (sim/psp_benches.py), one after another.

  python sim/psp_queue.py              every bench, in psp_benches.ORDER
  python sim/psp_queue.py b5_start ... only these

PSpice for TI runs one simulation at a time (a second pspice.exe started while one runs does nothing), so the
queue is sequential. A bench whose netlist is unchanged since its last finished run is not run again. For each
bench, in sim/psp/: <name>.cir (the netlist), <name>.npz (its waveforms), <name>.json (PSpice for TI's run report:
every model used, whether it is a signed TI library and allowed), <name>.meta.json (proof, run time, errors).
sim/run.py reads these and writes the reports.
"""

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import psp_benches as PB  # noqa: E402
import psp_xcheck  # noqa: E402
import pspnet  # noqa: E402
import psprun  # noqa: E402

OUT = HERE / "psp"
# KiCad 10 per-user install (as scripts/common.py): follows the Windows user, not one machine
KICAD_CLI = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\Tiezi\AppData\Local")) / "Programs" / "KiCad" / "10.0" / "bin" / "kicad-cli.exe"
SWITCHERS = {"TPS54302_TRANS", "LM2731X_TRANS", "TPS61085", "LMR33630B_TRANS"}
NO_GMIN = {"LMR33630B_TRANS"}
TIGHT = {"TPS54302_TRANS", "LMR33630B_TRANS"}


def netlist(b):
    """(text, proof) of one bench."""
    parts, left, errs, libs, models, lines, subs = {}, [], [], [], [], [], set()
    for sheet, secs, refs in PB.BLOCKS[b["block"]]:
        if refs == "NOT_BOOST":
            refs = pspnet.section_refs(sheet, KICAD_CLI, secs) - PB.BOOST
        n = pspnet.build(sheet, KICAD_CLI, sections=secs, corner=b["corner"], refs=refs, params=b["params"])
        errs += [f"{sheet}: {e}" for e in pspnet.verify(n)]
        parts.update({r: (sheet, *v[1:]) for r, v in n.parts.items()})
        left += [(sheet, *x) for x in n.left_out]
        for m in n.models:
            (libs if m.startswith(".LIB") else models).append(m)
        lines += [f"* ---- kicad/{sheet}.kicad_sch, sections {''.join(sorted(secs))}"] + n.lines
        subs |= {v[3] for v in n.parts.values() if v[1] == "X"}
    for a, rep in b.get("edits", {}).items():  # what-if: a part not (yet) on the schematic
        k = lines.index(a)
        lines[k:k + 1] = ["* ---- what-if, not on the schematic:"] + list(rep) + ["* ---- end of what-if"]
    tb_models = [x for x in b["src"] + b["load"] if x.startswith(".MODEL")]
    tb = [x for x in b["src"] + b["load"] if not x.startswith(".MODEL")]
    tmax = "100n" if subs & SWITCHERS else "10u"
    stop = b["tran"].split()[1]
    text = [f"* {b['name']}: {b['what'][:200]}",
            "* written by sim/psp_queue.py from the KiCad sheets (sim/pspnet.py) and sim/psp_benches.py: do not edit",
            *sorted(set(libs)), *sorted(set(models + tb_models))]
    if b["corner"]:
        text.append(".PARAM " + " ".join(f"{k}={v}" for k, v in b["corner"].items()))
    text += lines + ["* ---- testbench (sources, loads, fault switch)"] + tb
    if b["ic"]:
        text.append(".IC " + " ".join(b["ic"]))
    opts = PB.OPTIONS
    if subs & NO_GMIN:  # its switches have ROFF above 1/GMIN (ORPSIM-15159): keep PSpice's default GMIN
        opts = [re.sub(r" GMIN=\S+", "", o) for o in opts]
    if subs & TIGHT:  # AutoConverge's relaxed RELTOL (0.05) made the TPS54302 switch chaotically (+5V ±0.3 V,
        # inductor peaks at 4.7 A at a 0.5 A load); at RELTOL 0.001 without it, it switches cleanly
        opts = [o.replace("RELTOL=0.003", "RELTOL=0.001") for o in opts if not o.startswith(".AUTOCONVERGE")]
    text += opts + b.get("extra_opts", []) + [f".TRAN 0 {stop} 0 {tmax}",
                          ".PROBE/CSDF " + " ".join(b["probes"]), ".END"]
    proof = {"parts": len(parts), "left_out": left, "errors": errs, "testbench": tb,
             "elements": {r: list(v) for r, v in parts.items()}}
    return "\n".join(text) + "\n", proof


def libs_digest(text):
    h = hashlib.sha256(text.encode())
    for ln in text.splitlines():
        if ln.startswith(".LIB"):
            p = Path(ln.split('"')[1])
            h.update(f"{p.name}{p.stat().st_size}".encode())
    return h.hexdigest()


def run_one(b, force=False):
    keep_awake()  # also when started through sim/run.py (2026-12-07: it was only called from __main__)
    OUT.mkdir(exist_ok=True)
    text, proof = netlist(b)
    cir = OUT / f"{b['name']}.cir"
    digest = libs_digest(text)
    meta_p = OUT / f"{b['name']}.meta.json"
    if not force and meta_p.exists() and (OUT / f"{b['name']}.npz").exists():
        old = json.loads(meta_p.read_text())
        if old.get("digest") == digest and old.get("ok"):
            print(f"{b['name']}: unchanged, kept")
            return old
    for a, b_ in (("µ", "u"), ("−", "-"), ("→", "->"), ("±", "+-"), ("°", " deg"), ("≥", ">="), ("≤", "<=")):
        text = text.replace(a, b_)
    cir.write_text(text, encoding="ascii", errors="replace")
    # second, independent check of the file as written (sim/psp_xcheck.py): connectivity against KiCad's netlist of
    # the whole design, values, IC pins against the datasheets' pin tables, the block's part list
    xerr, _ = psp_xcheck.check(cir.read_text(encoding="ascii"), psp_xcheck.expected(b))
    proof["errors"] += [f"xcheck: {e}" for e in xerr]
    if proof["errors"]:
        meta = dict(name=b["name"], ok=False, error="netlist differs from the schematic: " + "; ".join(proof["errors"]),
                    digest=digest, proof=proof)
        meta_p.write_text(json.dumps(meta, indent=1))
        print(f"{b['name']}: NETLIST ERRORS {proof['errors'][:3]}")
        return meta
    t0 = time.time()
    print(f"{b['name']}: running ({time.strftime('%H:%M:%S')})", flush=True)
    r = psprun.run(cir, timeout=b["timeout"])
    meta = dict(name=b["name"], ok=r.ok, error=r.error, seconds=round(time.time() - t0, 1), digest=digest,
                proof=proof, models=psprun.models(r.report), points=len(r.data.get("time", [])))
    if r.data:
        np.savez_compressed(OUT / f"{b['name']}.npz", **{k.replace("/", "_"): v for k, v in r.data.items()})
    for ext in (".csd", ".dat"):
        try:
            cir.with_suffix(ext).unlink(missing_ok=True)
        except PermissionError:  # PSpice's simulation manager can hold the file for a moment after exit
            pass
    meta_p.write_text(json.dumps(meta, indent=1))
    print(f"{b['name']}: {'ok' if r.ok else 'FAILED ' + r.error[:300]} in {meta['seconds']:.0f} s, "
          f"{meta['points']} points", flush=True)
    return meta


def load(name):
    """(data dict, meta) of a finished bench."""
    meta = json.loads((OUT / f"{name}.meta.json").read_text())
    p = OUT / f"{name}.npz"
    data = dict(np.load(p)) if p.exists() else {}
    return data, meta


def keep_awake():
    """Ask Windows not to sleep while the queue runs (released when the process ends). In standby PSpice stops but
    the run's time-out keeps counting, so runs failed as time-outs (2026-12-01). Closing the lid or pressing the
    power button still puts the laptop to sleep, and so does a laptop on battery once its screen times out
    (Modern Standby, 2026-12-07: 42 min lost): run the queue on mains power."""
    if sys.platform == "win32":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


if __name__ == "__main__":
    keep_awake()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    names = args or PB.ORDER
    stop = OUT / "STOP"  # create this file to end the queue after the current run
    stop.unlink(missing_ok=True)
    for nm in names:
        if stop.exists():
            print("STOP file found: queue ended")
            stop.unlink()
            break
        run_one(PB.BY_NAME[nm], force="--force" in sys.argv)
