"""Plots for the phase-1 charge pump: DC mismatch vs VCTRL, MC histogram."""
import csv, json, os
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "runs")
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for c, col in zip(("tt", "ss", "ff", "sf", "fs"), ("#222", "#c0392b", "#2e86c1", "#8e44ad", "#27ae60")):
    v, iu, idn, m = np.loadtxt(os.path.join(R, f"dc_{c}.dat")).T
    ax[0].plot(v, m, color=col, label=c.upper())
ax[0].axhspan(-2, 2, color="#2ecc71", alpha=0.12, label="±2 % target")
ax[0].axvspan(0.6, 1.2, color="#999", alpha=0.10)
ax[0].set_ylim(-6, 6); ax[0].set_xlabel("VCTRL (V)"); ax[0].set_ylabel("I_UP vs I_DN mismatch (%)")
ax[0].set_title("Systematic mismatch, 5 corners (grey: VCTRL window)", fontsize=10); ax[0].grid(alpha=0.3); ax[0].legend(fontsize=8)
m = np.array([float(r["mis_pct"]) for r in csv.DictReader(open(os.path.join(HERE, "cp2_mc.csv")))])
ax[1].hist(m, bins=25, color="#3b6fb6", edgecolor="white")
for x in (-2, 2): ax[1].axvline(x, color="#c0392b", ls="--")
ax[1].set_xlabel("I_UP vs I_DN mismatch (%)"); ax[1].set_ylabel("runs")
ax[1].set_title(f"Monte Carlo, {len(m)} runs: σ = {m.std(ddof=1):.2f} %, {100*(np.abs(m)<=2).mean():.0f} % within ±2 %", fontsize=10)
ax[1].grid(alpha=0.3)
fig.tight_layout(); fig.savefig(os.path.join(HERE, "cp2_results.png"), dpi=150)
