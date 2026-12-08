"""Transmit leakage into listening elements in split and continuous-wave (CW) mode.

Acoustic and mechanical crosstalk through a printed waveguide, from Jäger's measurement (thesis 2019, figure 3.12,
p. 46: one MA40S4S driven with a 10 V sine in the corner channel, a second one moved through every other channel;
received voltage over drive voltage). Values read from the figure's colour scale (viridis, 0 to -70 dB, colour match
within 2 dB). Our ducts are longer and our transducers differ, so treat it as an estimate within about +-10 dB.
Used by sim/run.py (leak_budget).
"""

import math

import numpy as np

# JAEGER[r][c]: dB at the channel r rows and c columns from the driven corner channel (0, 0 is the driven one)
JAEGER = np.array([
    [0, -27, -35, -41, -44, -48, -50, -54],
    [-27, -33, -38, -42, -46, -50, -54, -53],
    [-36, -38, -42, -44, -47, -50, -52, -54],
    [-41, -44, -44, -46, -49, -50, -53, -53],
    [-44, -48, -49, -49, -50, -51, -54, -54],
    [-47, -50, -52, -51, -52, -54, -56, -55],
    [-49, -53, -54, -55, -54, -54, -56, -58],
    [-52, -54, -54, -55, -56, -58, -58, -65]], float)


def coupling_db(dist):
    """Crosstalk against distance in pitches: a fit to JAEGER (-27 dB next door, -31.5 dB per decade)."""
    return -27.0 - 31.5 * np.log10(np.maximum(dist, 1.0))


def fit_check():
    """RMS difference between the fit and the measured matrix (dB)."""
    r, c = np.meshgrid(range(8), range(8), indexing="ij")
    d = np.hypot(r, c)
    m = d > 0
    return float(np.sqrt(np.mean((coupling_db(d[m]) - JAEGER[m]) ** 2)))


V_TX = 4 / math.pi * 15.0 / 2       # 40 kHz part of the 0-15 V square drive, V peak (9.5 V)
V_LIN = 1.25 / (0.80 / 0.12)        # 0.19 V peak at the element where the receiver stops being linear: the op-amps
                                    # swing +-4.2 V, 1.25 V at the ADC pin (sim/reports/rx_overload.md), and the chain
                                    # gains 0.80 / 0.12 = 6.67 from the element to the ADC pin (sim/reports/rx_chain.md)


def leakage(tx, duty=0.5, coherent=True):
    """Leakage at every element (8 x 8, V peak at its terminals) from the transmitting set tx (list of (r, c)).
    duty: the drive's duty cycle (its 40 kHz part scales with sin(pi * duty)). coherent: amplitudes add (worst
    case, all in phase); else powers add."""
    amp = V_TX * math.sin(math.pi * duty)
    r, c = np.meshgrid(range(8), range(8), indexing="ij")
    out = np.zeros((8, 8))
    for (tr, tc) in tx:
        a = amp * 10 ** (coupling_db(np.hypot(r - tr, c - tc)) / 20)
        out = out + a if coherent else out + a ** 2
    out = out if coherent else np.sqrt(out)
    for (tr, tc) in tx:
        out[tr, tc] = np.nan          # transmitters do not listen
    return out


CONFIGS = {  # name: (description, transmitters)
    "corner1": ("one corner element transmits", [(0, 0)]),
    "corners4": ("the four corners transmit (Mueller 2024)", [(0, 0), (0, 7), (7, 0), (7, 7)]),
    "block2x2": ("a 2 x 2 block in one corner transmits", [(0, 0), (0, 1), (1, 0), (1, 1)]),
    "column": ("one edge column transmits", [(r, 0) for r in range(8)]),
    "half": ("the left half transmits, the right half listens", [(r, c) for r in range(8) for c in range(4)]),
}


def guard_mask(tx, guard):
    """Listening elements at least `guard` pitches from every transmitter."""
    r, c = np.meshgrid(range(8), range(8), indexing="ij")
    d = np.full((8, 8), 99.0)
    for (tr, tc) in tx:
        d = np.minimum(d, np.hypot(r - tr, c - tc))
    return d >= guard
