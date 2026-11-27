"""Jitter-tolerance plot from jtol_points.json (macromodel loop, final phase-2 architecture)."""
import json
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
pts = json.load(open("jtol_points.json"))
fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for ax, g in zip(axs, (1, 2)):
    P = [p for p in pts if p["gen"] == g]
    for p in P:
        drop = p["passed"] and p["unlocks"] > 0
        ax.plot(p["f_MHz"], p["sj_UI"], "o" if p["passed"] else "x", ms=7,
                mfc=("white" if drop else "#3b6fb6") if p["passed"] else "none",
                mec="#3b6fb6" if p["passed"] else "#c0392b", mew=1.5)
    fs = sorted({p["f_MHz"] for p in P})
    edge = [max([p["sj_UI"] for p in P if p["f_MHz"] == f and p["passed"]] or [0]) for f in fs]
    ax.plot(fs, edge, "-", color="#3b6fb6", lw=1, alpha=0.6)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.grid(alpha=0.3, which="both")
    ax.set_xlabel("sinusoidal jitter frequency (MHz)")
    ax.set_title(f"Gen{g} ({'2.5' if g == 1 else '5'} Gb/s), TT", fontsize=10)
axs[0].set_ylabel("SJ amplitude (UI peak)")
axs[1].plot([], [], "o", mfc="#3b6fb6", mec="#3b6fb6", label="pass")
axs[1].plot([], [], "o", mfc="white", mec="#3b6fb6", label="pass, lock flag dropped")
axs[1].plot([], [], "x", mec="#c0392b", label="fail")
axs[1].legend(fontsize=8, loc="upper right")
fig.suptitle("Jitter tolerance: recovered clock within ±0.45 UI of the jittered data, 0 errors", fontsize=10)
fig.tight_layout(); fig.savefig("jtol.png", dpi=150)
