"""Run PSpice for TI headless and read its results.

run(cir, timeout) -> Result
    pspice.exe -r -e <cir> (Cadence PSpice Reference Guide, "Simulation command line options": -r runs the file,
    -e exits when done). Reads <cir>.out (errors, "JOB CONCLUDED"), <cir>.json (PSpice for TI's run report: which
    models were used and whether each is a signed TI library / allowed) and <cir>.csd (the .PROBE/CSDF waveforms).
start(cir) / wait(proc, cir, timeout)
    the same, split so several runs go in parallel.
"""

import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

PSPICE = Path(r"C:\Cadence\PSpiceTI\tools\bin\pspice.exe")


@dataclass
class Result:
    ok: bool
    out: str
    report: dict
    data: dict = field(default_factory=dict)   # trace name -> np.array; "time" for the x axis
    error: str = ""
    seconds: float = 0.0


def clear_stale():
    """PSpice for TI's simulation manager (simmgr.exe) outlives a killed pspice.exe and then makes the next run
    stop at a "a simulation is currently running" dialog. With no pspice.exe running, end the leftovers."""
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
    if '"pspice.exe"' not in out:
        for exe in ("simmgr.exe", "SimSrvr.exe"):
            if f'"{exe.lower()}"' in out:
                subprocess.run(["taskkill", "/F", "/IM", exe], capture_output=True)


def start(cir):
    cir = Path(cir)
    clear_stale()
    for ext in (".out", ".json", ".csd", ".dat"):
        cir.with_suffix(ext).unlink(missing_ok=True)
    return subprocess.Popen([str(PSPICE), "-r", "-e", cir.as_posix()], cwd=cir.parent), time.time()


def read_csd(path):
    """CSDF text waveforms: '#N' names, then '#C <x> <n>' records with 'value:index' pairs."""
    names, xs, rows = [], [], []
    cur = None
    with open(path, encoding="latin-1") as f:
        mode = None
        for line in f:
            if line.startswith("#N"):
                mode = "N"
                continue
            if line.startswith("#C"):
                mode = "C"
                t = line.split()
                if len(t) < 2:  # a file cut short in the middle of a record (killed run)
                    break
                xs.append(float(t[1]))
                cur = [np.nan] * len(names)
                rows.append(cur)
                continue
            if line.startswith("#;"):
                break
            if mode == "N":
                names += [s.strip("'") for s in line.split("' '")]
                names = [n.strip().strip("'") for n in names if n.strip()]
            elif mode == "C" and cur is not None:
                for tok in line.split():
                    if ":" not in tok:  # a file cut short (killed run): ignore the broken record
                        continue
                    v, i = tok.rsplit(":", 1)
                    cur[int(i) - 1] = float(v)
    arr = np.array(rows, dtype=float) if rows else np.zeros((0, len(names)))
    data = {"time": np.array(xs)}
    for k, n in enumerate(names):
        data[n] = arr[:, k]
    return data


def _finished(cir):
    """The run is over when the .out says JOB CONCLUDED and the .csd ends with its '#;' terminator. pspice.exe
    sometimes stays alive for hours after that (converting a large .dat), so the caller can end it."""
    out, csd = cir.with_suffix(".out"), cir.with_suffix(".csd")
    if not (out.exists() and csd.exists()) or "JOB CONCLUDED" not in out.read_text(encoding="latin-1"):
        return False
    with open(csd, "rb") as f:
        f.seek(max(0, csd.stat().st_size - 16))
        return b"#;" in f.read()


def _abandoned(cir):
    """PSpice gave up (e.g. a convergence failure: '**** Interrupt ****' in the .out) but pspice.exe stays alive,
    idle, until it is killed: on 2026-12-02 one sat for 3 h of a 10 h time-out."""
    out = cir.with_suffix(".out")
    return out.exists() and "**** Interrupt ****" in out.read_text(encoding="latin-1")


def wait(proc_t, cir, timeout=3600, grace=180):
    proc, t0 = proc_t
    cir = Path(cir)
    done_at = None
    while proc.poll() is None:
        if time.time() - t0 > timeout:
            proc.kill()
            if not _finished(cir):
                return Result(False, "", {}, error=f"timed out after {timeout} s", seconds=time.time() - t0)
            break
        if done_at is None and (_finished(cir) or _abandoned(cir)):
            done_at = time.time()
        if done_at is not None and time.time() - done_at > grace:
            proc.kill()   # results complete; pspice.exe hung after them
            break
        time.sleep(15)
    proc.wait()
    out = cir.with_suffix(".out").read_text(encoding="latin-1") if cir.with_suffix(".out").exists() else ""
    rep = {}
    if cir.with_suffix(".json").exists():
        try:
            rep = json.loads(cir.with_suffix(".json").read_text(encoding="latin-1"))
        except json.JSONDecodeError:
            rep = {}
    errs = [ln.strip() for ln in out.splitlines() if "ERROR" in ln]
    ok = "JOB CONCLUDED" in out and not errs and cir.with_suffix(".csd").exists()
    data = read_csd(cir.with_suffix(".csd")) if cir.with_suffix(".csd").exists() else {}
    if not ok and not errs:
        tail = "\n".join(out.splitlines()[-15:])
        errs = [f"no 'JOB CONCLUDED' in the output; last lines:\n{tail}"]
    return Result(ok, out, rep, data, "; ".join(errs[:5]), time.time() - t0)


def run(cir, timeout=3600):
    return wait(start(cir), cir, timeout)


def models(rep):
    """[(model, file, signed, allowed)] from the run report."""
    out = []
    for m in rep.get("Circuits", {}).get("Models", []):
        out.append((m.get("ModelName", ""), Path(m.get("FileName", "") or "(in the netlist)").name,
                    m.get("isLibSigned") == "true", m.get("isAllowed") == "true"))
    return out
