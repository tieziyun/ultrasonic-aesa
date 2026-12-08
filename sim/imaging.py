"""End-to-end synthetic imaging: point targets -> the panel's ADC samples -> delay-and-sum images.

A reference model for the FPGA design (DESIGN_BRIEF open item 8) and a testbed for calibration. Everything is
in one plane (elevation 0) to keep it fast; the array is the full 8 x 8 at the waveguide face.

Signal per receive channel i (V at the element):
  sum over targets of  A * D_tx * D_rx * err_i * p(t - (path_tx + path_i) / c)  + leakage + noise, then the ADC.
  p: an 8-cycle 40 kHz ping through the transducer's resonance twice (transmit, receive; Q 30) and the receiver's
     band-pass (Q 2, sim/reports/rx_chain.md), unit peak.
  A: ECHO_1M (0.12 V for one element pair, reference reflector at 1 m, sim/run.py) x waveguide loss (3 dB each way,
     sim/reports/wg_ducts.md) x target level and fall-off (sim/waveguide.py TARGETS) x air absorption (1.3 dB/m).
  D: the outlet's square-piston directivity; err: calibrated element errors (+-5 %, +-8 deg).
  noise: 2.7 uV rms at the element in 30-50 kHz (93 dB under the 1 m echo, sim/reports/rx_noise.md).
Imaging modes:
  one ping (MLA): one corner element transmits, the 55 elements >= 3 pitches from it listen (sim/reports/
     leak_budget.md); every pixel is a delay-and-sum of all listeners. One ping per frame.
  line by line (SLA): all 64 transmit a beam steered to each direction in turn, all 64 listen and are summed toward
     the same direction. One ping per direction.
Used by sim/run.py (imaging).
"""

import math

import numpy as np

C = 343.0
F0 = 40e3
FS = 192e3
PITCH = 4.1e-3
OUTLET = 3.3e-3
N = 8
K = 2 * math.pi * F0 / C
ECHO_1M = 0.12
WG_DB = -6.0
AIR_DB_M = 1.3
NOISE_RMS = 2.7e-6
ADC_FS_EL = 1.414 / (0.80 / 0.12)       # ADC full scale referred to the element
Q_T = 30.0
CYCLES = 8

_ix = (np.arange(N) - (N - 1) / 2) * PITCH
EX, EY = [a.ravel() for a in np.meshgrid(_ix, _ix)]      # element positions (x across, y up), z = 0
TX_CORNER = 0                                             # element index of the corner transmitter (row 0, col 0)


def _rows_cols():
    return np.arange(N * N) // N, np.arange(N * N) % N


def listeners(guard=3.0):
    r, c = _rows_cols()
    d = np.hypot(r - r[TX_CORNER], c - c[TX_CORNER])
    return np.where(d >= guard)[0]


def directivity(sin_az):
    a = K * OUTLET / 2
    return np.abs(np.sinc(a * sin_az / math.pi))


def template(fs_hi=4e6):
    """Complex (analytic) ping as received, unit peak, on a fine time grid; and its group delay (s)."""
    n = int(4e-3 * fs_hi)
    t = np.arange(n) / fs_hi
    burst = np.where(t < CYCLES / F0, np.sin(2 * math.pi * F0 * t), 0.0)
    f = np.fft.rfftfreq(n, 1 / fs_hi)
    fz = np.where(f == 0, 1e-9, f)
    h_t = 1 / (1 + 1j * Q_T * (fz / F0 - F0 / fz))
    h_bp = 1 / (1 + 1j * 2.0 * (fz / F0 - F0 / fz))
    X = np.fft.rfft(burst) * h_t * h_t * h_bp
    Xa = np.zeros(n, complex)
    Xa[:len(X)] = 2 * X
    Xa[0] = X[0]
    pa = np.fft.ifft(Xa)
    pa = pa / np.abs(pa).max()
    t_pk = t[np.argmax(np.abs(pa))]
    return t, pa, t_pk


def target_amp(level_db, slope, r):
    return ECHO_1M * 10 ** ((WG_DB + level_db - slope * math.log10(max(r, 0.1)) - 2 * AIR_DB_M * (r - 1)) / 20)


def element_errors(rng, amp=0.05, ph_deg=8.0, n=N * N):
    return (1 + rng.uniform(-amp, amp, n)) * np.exp(1j * np.radians(rng.uniform(-ph_deg, ph_deg, n)))


def adc(x, rng):
    """Noise (band-limited to 30-50 kHz), then 24-bit quantisation at the ADC's full scale."""
    n = x.shape[-1]
    w = rng.standard_normal(x.shape)
    W = np.fft.rfft(w, axis=-1)
    fr = np.fft.rfftfreq(n, 1 / FS)
    W[..., (fr < 30e3) | (fr > 50e3)] = 0
    w = np.fft.irfft(W, n, axis=-1)
    w *= NOISE_RMS / w.std()
    y = np.clip(x + w, -ADC_FS_EL, ADC_FS_EL)
    lsb = ADC_FS_EL / 2 ** 23
    return np.round(y / lsb) * lsb


def lowpass_taps(fc=10e3, n=129):
    """Windowed-sinc FIR low-pass at FS (Blackman), unit DC gain, symmetric (zero phase when centred)."""
    k = np.arange(n) - (n - 1) / 2
    h = np.sinc(2 * fc / FS * k) * np.blackman(n)
    return h / h.sum()


def baseband(x, t):
    """Complex baseband of each channel, as the FPGA would make it: mix with the 40 kHz carrier, then a 129-tap FIR
    low-pass (10 kHz), times 2 so that a carrier of peak A gives |baseband| = A. Not circular (an FFT-based analytic
    signal wraps the large transmit leakage at t = 0 around to the end of the record)."""
    m = x * np.exp(-2j * math.pi * F0 * t)[None, :]
    h = lowpass_taps()
    return 2 * np.array([np.convolve(row, h, mode="same") for row in m])


def record_mla(targets, t_max, rng, err_rx, leak_db=None):
    """ADC samples of every element for one ping from the corner element (real, V at the element)."""
    t = np.arange(int(t_max * FS)) / FS
    tt, pa, t_pk = template()
    tx = np.array([EX[TX_CORNER], EY[TX_CORNER], 0.0])
    s = np.zeros((N * N, len(t)))
    for (r, az_deg, level, slope) in targets:
        az = math.radians(az_deg)
        P = np.array([r * math.sin(az), 0.0, r * math.cos(az)])
        d_tx = np.linalg.norm(P - tx)
        d_rx = np.sqrt((P[0] - EX) ** 2 + (P[1] - EY) ** 2 + P[2] ** 2)
        a = target_amp(level, slope, r) * directivity(math.sin(az)) ** 2
        for i in range(N * N):
            tau = (d_tx + d_rx[i]) / C
            z = np.interp(t - tau, tt, pa.real, left=0, right=0) + 1j * np.interp(t - tau, tt, pa.imag, left=0, right=0)
            s[i] += (a * err_rx[i] * z).real
    if leak_db is not None:          # transmit leakage into each listener, decaying with the transmitter's ring-down
        r_, c_ = _rows_cols()
        d = np.maximum(np.hypot(r_ - r_[TX_CORNER], c_ - c_[TX_CORNER]), 1.0)
        amp = 4 / math.pi * 7.5 * 10 ** (leak_db(d) / 20)
        env = np.where(t < CYCLES / F0, 1.0, np.exp(-(t - CYCLES / F0) * math.pi * F0 / Q_T))
        s += amp[:, None] * env[None, :] * np.sin(2 * math.pi * F0 * t)[None, :]
    return t, adc(s, rng), t_pk


def image_mla(t, x, t_pk, rx, az_deg, ranges):
    """Delay-and-sum image (len(ranges) x len(az)) from the listeners rx."""
    xb = baseband(x, t)               # interpolate the envelope, not the carrier
    tx = np.array([EX[TX_CORNER], EY[TX_CORNER], 0.0])
    AZ, R = np.meshgrid(np.radians(az_deg), ranges)
    PX, PZ = R * np.sin(AZ), R * np.cos(AZ)
    d_tx = np.sqrt((PX - tx[0]) ** 2 + tx[1] ** 2 + PZ ** 2)
    img = np.zeros(PX.shape, complex)
    for i in rx:
        tau = (d_tx + np.sqrt((PX - EX[i]) ** 2 + EY[i] ** 2 + PZ ** 2)) / C + t_pk
        v = (np.interp(tau, t, xb[i].real) + 1j * np.interp(tau, t, xb[i].imag)) * np.exp(2j * math.pi * F0 * tau)
        img += v                      # at the right pixel every channel lands on its echo's peak with the same phase
    return np.abs(img) / len(rx)


def record_sla(targets, t_max, rng, err_tx, err_rx, steer_deg):
    """One ping per direction: all 64 transmit a beam steered to steer_deg (far field: the transmit beam's complex
    gain at each target scales its echo). Returns ADC samples of all 64 elements."""
    t = np.arange(int(t_max * FS)) / FS
    tt, pa, t_pk = template()
    st = math.sin(math.radians(steer_deg))
    s = np.zeros((N * N, len(t)))
    for (r, az_deg, level, slope) in targets:
        az = math.radians(az_deg)
        sa = math.sin(az)
        af = np.sum(err_tx * np.exp(1j * K * EX * (sa - st))) / (N * N)     # transmit beam, normalised
        gain = N * N                                                          # 64 elements coherent
        P = np.array([r * sa, 0.0, r * math.cos(az)])
        d_rx = np.sqrt((P[0] - EX) ** 2 + (P[1] - EY) ** 2 + P[2] ** 2)
        a = target_amp(level, slope, r) * directivity(sa) ** 2 * gain * af
        for i in range(N * N):
            tau = (r + d_rx[i]) / C
            z = np.interp(t - tau, tt, pa.real, left=0, right=0) + 1j * np.interp(t - tau, tt, pa.imag, left=0, right=0)
            s[i] += (a * err_rx[i] * z).real
    return t, adc(s, rng), t_pk


def column_sla(t, x, t_pk, steer_deg, ranges):
    """Receive beam toward steer_deg along range, from one SLA ping."""
    xb = baseband(x, t)
    az = math.radians(steer_deg)
    PX, PZ = ranges * math.sin(az), ranges * math.cos(az)
    col = np.zeros(len(ranges), complex)
    for i in range(N * N):
        tau = (ranges + np.sqrt((PX - EX[i]) ** 2 + EY[i] ** 2 + PZ ** 2)) / C + t_pk
        v = (np.interp(tau, t, xb[i].real) + 1j * np.interp(tau, t, xb[i].imag)) * np.exp(2j * math.pi * F0 * tau)
        col += v
    return np.abs(col) / (N * N * N * N)
