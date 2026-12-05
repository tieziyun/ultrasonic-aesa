"""Duct acoustics for the front waveguide (docs/waveguide.md): textbook plane-wave models, no SPICE.

sim/run.py calls this for the reports wg_ducts (transducer ducts: shape, loss, pitch) and wg_mic (a duct in
front of a MEMS mic). Everything here is an estimate from standard duct acoustics; a test print checks it.

Models (Kinsler et al., Fundamentals of Acoustics; Pierce, Acoustics):
- Wall loss: Kirchhoff's wide-duct attenuation, alpha = sqrt(pi f nu) (1 + (gamma-1)/sqrt(Pr)) / (a c), with
  a = 2 x area / perimeter (the radius for a round duct, half the side for a square one). Smooth walls.
- Plane waves only: a duct narrower than the first cross-mode cut-off carries one mode, so a bend only delays it.
  Bends are therefore placed where the duct is single-mode, and the model treats the bent path as straight.
- Ducts as lossy transmission lines (pressure, volume velocity), cascaded in short steps through tapers.
- Outlet: one duct alone radiates into a flanged-piston radiation impedance; all 64 driven together (a beam)
  see the impedance of a plane wave leaving the face, rho c / (cell area x cos(steer angle)).
- Directivity of a baffled piston: Q = (ka)^2 / (1 - J1(2ka)/ka).
"""

import math

import numpy as np

C20 = 343.2          # m/s, 20 °C
RHO = 1.204          # kg/m^3
NU = 1.516e-5        # m^2/s, kinematic viscosity
PR = 0.71            # Prandtl number
GAMMA = 1.4
F0 = 40e3
PITCH_BOARD = 20.0   # mm, transducer pitch on the board
N_SIDE = 8
WALL = 0.8           # mm between ducts (two FDM perimeters)
D_IN = 9.8           # mm, inlet = the transducer can
KA_ELEMENT = 3.45    # CUSP-TR80: 80° beam (-6 dB full angle) <=> a piston with ka = 2.215 / sin(40°)
AIR_DB_M = 1.3       # dB/m air absorption at 40 kHz, 20 °C, 50 % RH (ISO 9613-1)
S_MAX = 4.0          # mm, largest single-mode side of a rectangular duct at 41 kHz, 0 °C (c / 2f = 4.04 mm)

_trap = getattr(np, "trapezoid", None) or np.trapz
_T = np.linspace(0.0, math.pi, 1201)
_U = np.linspace(0.0, 1.0, 2401)


def c_air(t_c):
    return 331.3 * math.sqrt(1.0 + t_c / 273.15)


def j1(x):
    x = np.atleast_1d(np.asarray(x, float))
    return _trap(np.cos(_T[None, :] - x[:, None] * np.sin(_T[None, :])), _T, axis=1) / math.pi


def h1(x):
    """Struve function H1."""
    x = np.atleast_1d(np.asarray(x, float))
    return 2 * x / math.pi * _trap(np.sqrt(1 - _U ** 2)[None, :] * np.sin(x[:, None] * _U[None, :]), _U, axis=1)


def z_piston(ka):
    """Radiation impedance of a flanged piston, normalised to rho c / S."""
    ka = np.atleast_1d(np.asarray(ka, float))
    return 1 - j1(2 * ka) / ka + 1j * h1(2 * ka) / ka


def q_piston(ka):
    ka = np.atleast_1d(np.asarray(ka, float))
    return ka ** 2 / (1 - j1(2 * ka) / ka)


def alpha_wall(f, a_m):
    """Wall (visco-thermal) attenuation in Np/m for equivalent radius a_m (m)."""
    return np.sqrt(math.pi * np.asarray(f) * NU) * (1 + (GAMMA - 1) / math.sqrt(PR)) / (a_m * C20)


def db_per_m(f, d_mm, square=False):
    return 8.686 * alpha_wall(f, d_mm / 2e3)


def cutoff_mm(f, t_c=0.0, square=False):
    """Largest single-mode size (round diameter or square side) at frequency f and temperature t_c."""
    c = c_air(t_c)
    return 1e3 * (c / (2 * f) if square else 1.8412 * c / (math.pi * f))


# ---- ducts as transmission lines ----------------------------------------------------------------------
class Seg:
    """One short duct step: area (mm^2), equivalent radius (mm), length (mm)."""
    def __init__(self, area, a_eq, length):
        self.area, self.a_eq, self.length = area, a_eq, length


def abcd(f, segs):
    """Cascade matrix [[A, B], [C, D]] (pressure, volume velocity) for every frequency in f."""
    f = np.atleast_1d(np.asarray(f, float))
    A = np.ones_like(f, complex); B = np.zeros_like(f, complex)
    C = np.zeros_like(f, complex); D = np.ones_like(f, complex)
    k = 2 * math.pi * f / C20
    for s in segs:
        if s.length <= 0:
            continue
        al = alpha_wall(f, s.a_eq / 1e3)
        g = al + 1j * (k + al)
        zc = RHO * C20 / (s.area * 1e-6)
        ch, sh = np.cosh(g * s.length / 1e3), np.sinh(g * s.length / 1e3)
        A, B, C, D = (A * ch + B * sh / zc, A * zc * sh + B * ch, C * ch + D * sh / zc, C * zc * sh + D * ch)
    return A, B, C, D


def transmission(f, segs, z_load):
    """Power delivered to z_load / power available from a source matched to the inlet (rho c / S_in)."""
    A, B, C, D = abcd(f, segs)
    zs = RHO * C20 / (segs[0].area * 1e-6)
    return 4 * zs * np.real(z_load) / np.abs(A * z_load + B + zs * (C * z_load + D)) ** 2


def radiated_vs_free(f, segs, z_load):
    """Velocity-driven transducer (its mechanics dominate its impedance): power radiated through the duct
    divided by the power it radiates from its own face in free air."""
    A, B, C, D = abcd(f, segs)
    u_out = 1 / (C * z_load + D)                       # outlet volume velocity per unit inlet volume velocity
    s_in = segs[0].area * 1e-6
    a_in = math.sqrt(segs[0].area / math.pi) / 1e3
    zf = RHO * C20 / s_in * z_piston(2 * math.pi * np.atleast_1d(f) * a_in / C20)
    return np.abs(u_out) ** 2 * np.real(z_load) / np.real(zf)


def load_single(f, area_mm2):
    a = math.sqrt(area_mm2 / math.pi) / 1e3
    return RHO * C20 / (area_mm2 * 1e-6) * z_piston(2 * math.pi * np.atleast_1d(f) * a / C20)


def load_array(cell_mm2, steer_deg=0.0):
    return RHO * C20 / (cell_mm2 * 1e-6 * math.cos(math.radians(steer_deg)))


# ---- geometry ---------------------------------------------------------------------------------------
def corner_lateral(p_out):
    """Sideways travel of the corner duct (mm, diagonal)."""
    return math.sqrt(2) * (N_SIDE - 1) / 2 * (PITCH_BOARD - p_out)


def lean_curve(delta, theta_deg, r_mm, n=600):
    """Corner duct centre line: arc (radius r) - straight at theta from the face normal - arc, perpendicular
    at both ends. Returns z (mm, height of the bending part), x (mm, sideways), lean (rad), or None when
    theta and r do not fit the travel."""
    th = math.radians(theta_deg)
    xa = r_mm * (1 - math.cos(th))
    if 2 * xa > delta:
        return None
    ls = (delta - 2 * xa) / math.sin(th)
    phi = np.linspace(0, th, n)
    z1, x1 = r_mm * np.sin(phi), r_mm * (1 - np.cos(phi))
    u = np.linspace(0, ls, n)[1:]
    z2, x2 = r_mm * math.sin(th) + u * math.cos(th), xa + u * math.sin(th)
    hc = 2 * r_mm * math.sin(th) + ls * math.cos(th)
    phi2 = np.linspace(th, 0, n)[1:]
    z3, x3 = hc - r_mm * np.sin(phi2), delta - r_mm * (1 - np.cos(phi2))
    z = np.concatenate([z1, z2, z3]); x = np.concatenate([x1, x2, x3])
    lean = np.concatenate([phi, np.full(len(u), th), phi2])
    return z, x, lean


class Design:
    """One waveguide: outlet pitch, largest lean of the corner duct and its bend radius, duct size in the bends.
    Every duct follows the corner duct's curve scaled to its own sideways travel, so the bundle converges
    without any duct crossing another, and the local pitch shrinks evenly from 20 mm to the outlet pitch."""

    def __init__(self, p_out=4.1, theta=55.0, r_bend=15.0, d_bend=4.5, l_socket=3.0, l_taper=15.0, l_exit=6.0,
                 wall=WALL):
        self.p_out, self.theta, self.r_bend, self.d_bend = p_out, theta, r_bend, d_bend
        self.l_socket, self.l_taper, self.l_exit, self.wall = l_socket, l_taper, l_exit, wall
        self.delta = corner_lateral(p_out)
        cur = lean_curve(self.delta, theta, r_bend)
        self.ok = cur is not None
        if not self.ok:
            return
        self.zc, self.xc, self.lean = cur
        self.s = self.xc / self.delta                     # 0 .. 1, common to all ducts
        self.h_bend = float(self.zc[-1])
        self.height = l_socket + l_taper + self.h_bend + l_exit
        self.s_out = p_out - wall                          # square outlet side

    def area_at(self, i):
        """Duct cross-section (area mm^2, equivalent radius mm, square?) at point i of the bending part."""
        p = PITCH_BOARD - (PITCH_BOARD - self.p_out) * self.s[i]
        w1 = p * math.cos(self.lean[i]) - self.wall        # room between neighbours across the lean
        w2 = p - self.wall                                 # and along it
        if min(w1, w2) >= self.d_bend:
            return math.pi * self.d_bend ** 2 / 4, self.d_bend / 2, False
        w1, w2 = min(w1, S_MAX), min(w2, S_MAX)            # rectangular where crowded, still single-mode
        return w1 * w2, w1 * w2 / (w1 + w2), True

    def segments(self, travel):
        """Duct steps for a duct whose sideways travel is `travel` mm (corner = self.delta)."""
        segs = [Seg(math.pi * D_IN ** 2 / 4, D_IN / 2, self.l_socket)]
        n = 30
        for k in range(n):                                 # straight taper: inlet -> bend size
            d = D_IN + (self.d_bend - D_IN) * (k + 0.5) / n
            segs.append(Seg(math.pi * d ** 2 / 4, d / 2, self.l_taper / n))
        step = 8
        for i in range(0, len(self.zc) - step, step):
            dz = self.zc[i + step] - self.zc[i]
            dx = travel * (self.s[i + step] - self.s[i])
            area, a_eq, _ = self.area_at(i + step // 2)
            segs.append(Seg(area, a_eq, math.hypot(dz, dx)))
        last = segs[-1]
        n = 6                                              # straight exit: settle on the square outlet
        for k in range(n):
            a = last.area + (self.s_out ** 2 - last.area) * (k + 1) / n
            segs.append(Seg(a, math.sqrt(a) / 2, self.l_exit / n))
        return segs

    def travels(self):
        """Sideways travel of all 64 ducts (mm)."""
        c = (N_SIDE - 1) / 2
        out = []
        for i in range(N_SIDE):
            for j in range(N_SIDE):
                dx, dy = (i - c) * (PITCH_BOARD - self.p_out), (j - c) * (PITCH_BOARD - self.p_out)
                out.append(math.hypot(dx, dy))
        return np.array(out)

    def length(self, travel):
        return sum(s.length for s in self.segments(travel))

    def max_bend_size(self):
        """Largest duct size anywhere in the bending part (round diameter or square side, mm) and its kind."""
        worst = (0.0, False)
        for i in range(len(self.zc)):
            rect = self.area_at(i)[2]
            p = PITCH_BOARD - (PITCH_BOARD - self.p_out) * self.s[i]
            size = min(p - self.wall, S_MAX) if rect else self.d_bend   # round diameter or longer side
            if size > worst[0]:
                worst = (size, rect)
        return worst

    def min_bend_size(self):
        """Narrowest duct dimension anywhere in the bending part (mm)."""
        out = 99.0
        for i in range(len(self.zc)):
            p = PITCH_BOARD - (PITCH_BOARD - self.p_out) * self.s[i]
            out = min(out, p * math.cos(self.lean[i]) - self.wall, self.d_bend)
        return out

    def wall_loss_db(self, travel, f=F0):
        return float(sum(8.686 * alpha_wall(f, s.a_eq / 1e3) * s.length / 1e3 for s in self.segments(travel)))


def gain_db_waveguide(p_out, f=F0):
    lam = C20 / f * 1e3
    return 10 * math.log10(4 * math.pi * (N_SIDE * p_out) ** 2 / lam ** 2)


def gain_db_bare(f=F0):
    return 10 * math.log10(N_SIDE ** 2 * float(q_piston(KA_ELEMENT)[0]))


def ghost_free_deg(p_out, f=41e3, t_c=10.0):
    lam = c_air(t_c) / f * 1e3
    s = lam / p_out - 1
    return 90.0 if s >= 1 else math.degrees(math.asin(max(s, 0.0)))


def hpbw_deg(aperture_mm, f=F0):
    return math.degrees(0.886 * C20 / f * 1e3 / aperture_mm)


def reach(r0, delta_db):
    """Range at which a target seen at r0 (m) gives the same echo after delta_db (negative = weaker):
    40 log r spreading plus two-way air absorption."""
    lo, hi = 0.01, r0 * 3
    for _ in range(80):
        r = (lo + hi) / 2
        gain = -40 * math.log10(r / r0) - 2 * AIR_DB_M * (r - r0)   # echo at r relative to the echo at r0
        lo, hi = (r, hi) if gain > -delta_db else (lo, r)
    return (lo + hi) / 2


def rutsch_like(f=F0):
    """The published 40 kHz duct (Rutsch 2021): 80 mm, 10 mm inlet tapering to a 3.4 mm outlet, alone.
    Returns its one-way loss on axis against the bare transducer (dB): duct transmission plus the change of
    directivity from a 10 mm face to a 3.4 mm outlet."""
    n = 40
    segs = [Seg(math.pi * (10 + (3.4 - 10) * (k + 0.5) / n) ** 2 / 4, (10 + (3.4 - 10) * (k + 0.5) / n) / 2, 80 / n)
            for k in range(n)]
    t = float(transmission(np.array([f]), segs, load_single(np.array([f]), math.pi * 3.4 ** 2 / 4))[0])
    k = 2 * math.pi * f / C20
    q_in, q_out = float(q_piston(k * 5e-3)[0]), float(q_piston(k * 1.7e-3)[0])
    return -10 * math.log10(t) + 10 * math.log10(q_in / q_out)


CAN_H = 7.0          # mm, transducer can height above the board
SOCKET_WALL = 1.5    # mm, socket wall around a can


def mic_shadow_deg(d, x_mic=8.45, x_col=26.0):
    """Without a duct: the angle from straight ahead at which the waveguide's outer column of ducts starts to
    hide the view of a mic in the board at x_mic (toward the array). Heights from the board."""
    pts = [(x_col - D_IN / 2 - 0.25 - SOCKET_WALL, CAN_H + d.l_socket)]
    for k in range(31):                                    # taper
        z = d.l_socket + d.l_taper * k / 30
        dd = D_IN + (d.d_bend - D_IN) * k / 30
        pts.append((x_col - dd / 2 - d.wall, CAN_H + z))
    trav = (N_SIDE - 1) / 2 * (PITCH_BOARD - d.p_out)      # the outer column moves this far inward
    for i in range(0, len(d.zc), 10):
        z = d.l_socket + d.l_taper + d.zc[i]
        pts.append((x_col + trav * d.s[i] - 2.25 - d.wall, CAN_H + z))
    pts.append((x_col + trav - d.s_out / 2 - d.wall, CAN_H + d.height))
    return min(math.degrees(math.atan2(x - x_mic, z)) for x, z in pts)


def mouth_half_angle_deg(d_mm, f):
    """-6 dB half-angle of a flanged round mouth (90 when it radiates/receives nearly evenly)."""
    ka = 2 * math.pi * f / C20 * d_mm / 2e3
    if ka <= 2.215:
        return 90.0
    return math.degrees(math.asin(2.215 / ka))


# ---- range (noise-limited estimate) -----------------------------------------------------------------
SNR_1M = 93.0        # dB: one bare element pair, echo at 1 m above the receiver's noise (sim/reports/rx_noise.md);
                     # the reference echo (0.12 V) is a datasheet figure, taken here as a large flat reflector
TARGETS = {          # level at 1 m against that reflector (dB) and fall-off (20: flat wall, 40: object)
    "wall": (0.0, 20),
    "person (target strength about −12 dB)": (-6.0, 40),
    "hand or 5 cm ball (about −38 dB)": (-32.0, 40),
}


def reach_m(snr_1m, target, threshold=15.0):
    """Range (m) at which the echo falls to `threshold` dB above the noise, with air absorption."""
    lvl, slope = TARGETS[target]
    lo, hi = 0.05, 300.0
    for _ in range(100):
        r = (lo + hi) / 2
        s = snr_1m + lvl - slope * math.log10(r) - 2 * AIR_DB_M * (r - 1)
        lo, hi = (r, hi) if s > threshold else (lo, r)
    return (lo + hi) / 2


def echo_budgets(echo_change_db):
    """SNR at 1 m against the reference reflector for each way of imaging. Arrays: 64 coherent on transmit
    (+36 dB), 64 summed on receive (+18 dB signal-to-noise); a wide unfocused ping spreads 64 elements' power
    (+18 dB)."""
    bare_scan = SNR_1M + 36 + 18
    wg_scan = bare_scan + echo_change_db
    return {"waveguide, steered scan (one direction per ping)": wg_scan,
            "waveguide, wide ping (all 64, whole field per ping)": wg_scan - 18,
            "waveguide, single-element ping (whole field per ping)": wg_scan - 36,
            "bare panel, steered scan (with ghosts)": bare_scan}


# ---- MEMS mic behind a duct -------------------------------------------------------------------------
def mic_duct(f, segs, mouth_area, screen=0.0):
    """Pressure at the closed (mic) end over the pressure the mic would get in the board without the duct.
    Both see the blocked pressure of their baffle; the duct's mouth radiates into a flanged-piston impedance.
    screen: an acoustic resistance at the mouth, in units of the mouth's rho c / S."""
    A, B, C, D = abcd(f, segs)               # segs run from the mouth to the mic
    zr = load_single(f, mouth_area) + screen * RHO * C20 / (mouth_area * 1e-6)
    return 1 / (A + zr * C)


def uniform(d_mm, length_mm, n=40):
    return [Seg(math.pi * d_mm ** 2 / 4, d_mm / 2, length_mm / n) for _ in range(n)]


def flared(d_mm, length_mm, d_mouth, l_flare, n=40):
    """Uniform duct with a conical flare at the mouth; listed from the mouth to the mic."""
    segs = []
    for k in range(n):
        d = d_mouth + (d_mm - d_mouth) * (k + 0.5) / n
        segs.append(Seg(math.pi * d ** 2 / 4, d / 2, l_flare / n))
    return segs + uniform(d_mm, length_mm - l_flare, n)
