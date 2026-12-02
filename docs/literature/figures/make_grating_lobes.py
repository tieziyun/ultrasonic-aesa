"""Figure for lambda_half_primer.md: an 8-element line array at 40 kHz, three element spacings, steered to 0 and
30 degrees. Shows why the spacing must be at most half a wavelength (4.3 mm) to avoid grating lobes.

  python docs/literature/figures/make_grating_lobes.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

C, F, N = 343.0, 40e3, 8
LAM = C / F * 1e3                      # 8.6 mm
th = np.radians(np.linspace(-90, 90, 3601))
cases = [(LAM / 2, "4.3 mm = λ/2 (waveguide outlets)"), (11.0, "11 mm ≈ 1.3 λ (transducers touching)"),
         (20.0, "20 mm ≈ 2.3 λ (this board's pitch)")]

fig, axes = plt.subplots(len(cases), 1, figsize=(9, 9), sharex=True)
for ax, (d, label) in zip(axes, cases):
    for steer, col in ((0, "tab:blue"), (30, "tab:orange")):
        psi = 2 * np.pi / LAM * d * (np.sin(th) - np.sin(np.radians(steer)))
        af = np.abs(np.exp(1j * np.outer(np.arange(N), psi)).sum(0)) / N
        ax.plot(np.degrees(th), 20 * np.log10(np.maximum(af, 1e-4)), color=col, label=f"steered to {steer}°")
        # grating lobes: sin(theta) = sin(steer) + m * lambda / d
        for m in (-3, -2, -1, 1, 2, 3):
            s = np.sin(np.radians(steer)) + m * LAM / d
            if abs(s) <= 1:
                ax.annotate("ghost", (np.degrees(np.arcsin(s)), 0), (np.degrees(np.arcsin(s)), 4), color=col,
                            ha="center", fontsize=8, arrowprops=dict(arrowstyle="-", color=col))
    ax.set_ylim(-40, 8)
    ax.set_ylabel("response (dB)")
    ax.set_title(f"element spacing {label}", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=8)
axes[-1].set_xlabel("direction (degrees from straight ahead)")
fig.suptitle("8 elements at 40 kHz (λ = 8.6 mm): a 'ghost' is a grating lobe, a full-strength copy of the beam",
             fontsize=11)
fig.tight_layout()
out = Path(__file__).with_name("lambda_half_grating_lobes.png")
fig.savefig(out, dpi=110)
print("saved", out)
