import os, numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3})
d = np.genfromtxt("log_nominal.csv", delimiter=",", names=True)
t = d["t_ps"] / 1e6
ui = 400 * (1 - 300e-6)
fig, ax = plt.subplots(3, 1, figsize=(8, 6.4), sharex=True, gridspec_kw={"height_ratios": [2, 2, 1]})
ax[0].plot(t, d["track_err_ui"], lw=0.5, color="#1f4e79")
ax[0].set_ylabel("Sampling error (UI)"); ax[0].set_ylim(-0.55, 0.55)
ax[0].set_title("Closed-loop lock from PRBS7 data — 2.5 GT/s, −2000 ppm start, 0.1 UI SJ, 2 ps RJ")
ax[1].plot(t, (d["vco_period_ps"] / (2 * ui) - 1) * 1e6, color="#c0392b", lw=0.8)
ax[1].axhline(0, color="k", lw=0.8); ax[1].set_ylabel("VCO freq error (ppm)")
ax[1].set_ylim(-500, 2600)
ax[2].fill_between(t, d["locked"], step="post", color="#2e8b57", alpha=0.5, label="locked")
ax[2].fill_between(t, d["in_cid"], step="post", color="#f39c12", alpha=0.9, label="64-bit CID run")
ax[2].set_yticks([0, 1]); ax[2].set_xlabel("Time (µs)"); ax[2].legend(loc="center right", fontsize=8.5)
cid = d["in_cid"] > 0
for a in ax[:2]:
    a.axvspan(t[cid].min(), t[cid].max(), color="#f39c12", alpha=0.25)
fig.tight_layout(); os.makedirs("out", exist_ok=True); fig.savefig("out/cdr_lock.png", dpi=170)
# CID numbers
w = (t > t[cid].min() - 0.05) & (t < t[cid].max() + 0.05)
print("CID run: %.3f-%.3f us, max |sampling err| inside = %.3f UI" % (t[cid].min(), t[cid].max(), np.abs(d["track_err_ui"][w]).max()))
late = t > 4
print("post-lock sampling error: rms %.4f UI (%.1f ps), peak %.3f UI" % (d["track_err_ui"][late].std(), d["track_err_ui"][late].std()*400, np.abs(d["track_err_ui"][late]).max()))
