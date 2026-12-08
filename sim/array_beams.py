"""Beam patterns of the 8 x 8 array at the waveguide face, with per-element errors and transmit timing steps.

Far field, 40 kHz. Each element is the waveguide outlet: a square piston (side OUTLET) on a 4.1 mm pitch. A beam
is the sum of the 64 elements with steering phases; transmit delays can be rounded to the FPGA's step (0.4 us at a
10 MHz shift clock, 0.2 us at 20 MHz). Errors are drawn per element, independently for transmit and receive:
amplitude uniform within +-a, phase uniform within +-p. Allevato (thesis 2023, section 4.5) measured +-15 % /
+-62 deg on an uncalibrated 8 x 8 waveguide array and +-5 % / +-8 deg after calibration.
Used by sim/run.py (array_mc).
"""

import math

import numpy as np

C = 343.0
F0 = 40e3
K = 2 * math.pi * F0 / C
PITCH = 4.1e-3        # outlet pitch at the waveguide face (DESIGN_BRIEF, docs/waveguide.md)
OUTLET = 3.3e-3       # outlet side: pitch minus a 0.8 mm wall
N = 8

_ix = (np.arange(N) - (N - 1) / 2) * PITCH
X, Y = [a.ravel() for a in np.meshgrid(_ix, _ix)]


def grid(n=161):
    """u-v grid over the visible region (u^2 + v^2 <= 1)."""
    u = np.linspace(-1, 1, n)
    U, V = np.meshgrid(u, u)
    vis = U ** 2 + V ** 2 <= 1.0
    return U, V, vis


def element(U, V):
    """Square-piston directivity of one outlet (sin(theta)cos(phi) = u, sin(theta)sin(phi) = v)."""
    a = K * OUTLET / 2
    return np.sinc(a * U / math.pi) * np.sinc(a * V / math.pi)


def weights(rng, amp, ph_deg, n=N * N):
    """Complex per-element error factors: amplitude uniform +-amp, phase uniform +-ph_deg."""
    a = 1 + rng.uniform(-amp, amp, n) if amp else np.ones(n)
    p = np.radians(rng.uniform(-ph_deg, ph_deg, n)) if ph_deg else np.zeros(n)
    return a * np.exp(1j * p)


def steer_phase(u0, v0, step=None):
    """Phases that steer to (u0, v0); with step (s), the delays are rounded to that grid first."""
    tau = (X * u0 + Y * v0) / C
    tau = tau - tau.min()
    if step:
        tau = np.round(tau / step) * step
    return -2 * math.pi * F0 * tau


def pattern(U, V, w, phase):
    """|sum w * exp(j(k(x u + y v) + phase))| x element, on the grid."""
    arg = K * (np.multiply.outer(U, X) + np.multiply.outer(V, Y)) + phase
    return np.abs(np.sum(w * np.exp(1j * arg), axis=-1)) * np.abs(element(U, V))


def metrics(P, U, V, vis, u0, v0):
    """Max side lobe (dB re peak, outside the main lobe), -3 dB width along u (deg), pointing error (deg)."""
    P = np.where(vis, P, 0.0)
    pk = np.unravel_index(np.argmax(P), P.shape)
    up, vp = U[pk], V[pk]
    wp, w0 = math.sqrt(max(0.0, 1 - up ** 2 - vp ** 2)), math.sqrt(max(0.0, 1 - u0 ** 2 - v0 ** 2))
    point_err = math.degrees(math.acos(max(-1.0, min(1.0, up * u0 + vp * v0 + wp * w0))))
    # main lobe: the region around the peak down to the first minimum along rays (approx: 0.9 of the null radius
    # of a uniform 8-element line, sin = lambda / (N d) from the peak)
    r_null = (C / F0) / (N * PITCH)
    main = (U - up) ** 2 + (V - vp) ** 2 <= (1.05 * r_null) ** 2
    side = np.where(vis & ~main, P, 0.0)
    msll = 20 * math.log10(side.max() / P[pk]) if side.max() > 0 else -99.0
    row = P[pk[0], :]
    half = row >= P[pk] / math.sqrt(2)
    cols = np.where(half)[0]
    us = U[pk[0], cols]
    us = us[np.abs(us - up) < 2 * r_null]
    width = math.degrees(math.asin(min(1, us.max())) - math.asin(max(-1, us.min()))) if len(us) else float("nan")
    return msll, width, point_err


def refine_point(U, V, P, steer_uv, beams):
    """Pointing error (deg) with the peak refined on a fine local grid (the coarse grid's step is ~1.4 deg at 60 deg).
    beams: list of (weights, phase) multiplied together."""
    pk = np.unravel_index(np.argmax(P), P.shape)
    du = U[0, 1] - U[0, 0]
    fu = np.linspace(U[pk] - 1.5 * du, U[pk] + 1.5 * du, 31)
    fv = np.linspace(V[pk] - 1.5 * du, V[pk] + 1.5 * du, 31)
    FU, FV = np.meshgrid(fu, fv)
    ok = FU ** 2 + FV ** 2 <= 1.0
    FP = np.ones_like(FU)
    for w, ph in beams:
        FP = FP * pattern(FU, FV, w, ph)
    FP = np.where(ok, FP, 0.0)
    k = np.unravel_index(np.argmax(FP), FP.shape)
    up, vp = FU[k], FV[k]
    u0, v0 = steer_uv
    wp, w0 = math.sqrt(max(0.0, 1 - up ** 2 - vp ** 2)), math.sqrt(max(0.0, 1 - u0 ** 2 - v0 ** 2))
    return math.degrees(math.acos(max(-1.0, min(1.0, up * u0 + vp * v0 + wp * w0))))


def monte_carlo(steer_deg, amp, ph_deg, step=None, trials=200, two_way=True, seed=1, n=161):
    """Statistics over random arrays: one-way receive and two-way (transmit x receive) beams steered in azimuth."""
    rng = np.random.default_rng(seed)
    U, V, vis = grid(n)
    u0, v0 = math.sin(math.radians(steer_deg)), 0.0
    rx_ph = steer_phase(u0, v0)            # receive: digital delays, exact
    tx_ph = steer_phase(u0, v0, step)      # transmit: on the FPGA's step grid
    out = {"rx": [], "pe": []}
    for _ in range(trials):
        wr = weights(rng, amp, ph_deg)
        prx = pattern(U, V, wr, rx_ph)
        m = list(metrics(prx, U, V, vis, u0, v0))
        m[2] = refine_point(U, V, np.where(vis, prx, 0), (u0, v0), [(wr, rx_ph)])
        out["rx"].append(m)
        if two_way:
            wt = weights(rng, amp, ph_deg)
            ptx = pattern(U, V, wt, tx_ph)
            m = list(metrics(ptx * prx, U, V, vis, u0, v0))
            m[2] = refine_point(U, V, np.where(vis, ptx * prx, 0), (u0, v0), [(wr, rx_ph), (wt, tx_ph)])
            out["pe"].append(m)
    return {k: np.asarray(v) for k, v in out.items()}


def cut(steer_deg, amp=0.0, ph_deg=0.0, step=None, seed=1, n=721, two_way=False):
    """Azimuth cut (v = 0) of one beam: angles (deg) and level (dB re peak)."""
    rng = np.random.default_rng(seed)
    u = np.linspace(-1, 1, n)
    U, V = u[None, :], np.zeros((1, n))
    u0 = math.sin(math.radians(steer_deg))
    p = pattern(U, V, weights(rng, amp, ph_deg), steer_phase(u0, 0.0))[0]
    if two_way:
        p = p * pattern(U, V, weights(rng, amp, ph_deg), steer_phase(u0, 0.0, step))[0]
    return np.degrees(np.arcsin(u)), 20 * np.log10(p / p.max() + 1e-9)
