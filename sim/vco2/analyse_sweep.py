"""Band coverage, K_VCO per band and I/Q quality from vco_quad_sweep.csv.

Coverage rule: with VCTRL kept in 0.6 .. 1.2 V (the window the charge pump is
linear in and the FLL aims for), every frequency the CDR needs must fall inside
at least one band, and neighbouring bands must overlap (otherwise there is a gap
the loop cannot tune into).
"""
import csv, json, os
from collections import defaultdict
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, "vco_quad_sweep.csv"))))
TARGETS = {"Gen1": 1250.0, "Gen2": 2500.0}
D = defaultdict(dict)
bad = []
for r in rows:
    key = (r["corner"], int(r["band"]))
    if r["osc"] == "True":
        D[key][float(r["vctrl"])] = r
    else:
        bad.append((r["corner"], int(r["band"]), float(r["vctrl"])))

S = dict(not_oscillating=bad, corners={})
fig, axs = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
for ax, c in zip(axs, ("ss", "tt", "ff")):
    bands, lo, hi, kv = [], [], [], []
    for b in range(16):
        pts = D.get((c, b), {})
        if 0.6 in pts and 1.2 in pts:
            f6, f9, f12 = (float(pts[v]["f_MHz"]) if v in pts else np.nan for v in (0.6, 0.9, 1.2))
            bands.append(b); lo.append(f6); hi.append(f12); kv.append((f12 - f6) / 0.6)
    lo, hi = np.array(lo), np.array(hi)
    gaps = [int(bands[i]) for i in range(len(bands) - 1) if lo[i + 1] > hi[i]]
    reach = {g: [int(b) for b, l, h in zip(bands, lo, hi) if l <= f <= h] for g, f in TARGETS.items()}
    ph = [float(r["phase_Q_deg"]) for pts in (D.get((c, b), {}) for b in range(16)) for r in pts.values()]
    du = [float(r["duty_I_pct"]) for pts in (D.get((c, b), {}) for b in range(16)) for r in pts.values()]
    pw = {g: None for g in TARGETS}
    for g, f in TARGETS.items():
        if reach[g]:
            b = reach[g][0]; pts = D[(c, b)]
            vs = sorted(pts); fs = [float(pts[v]["f_MHz"]) for v in vs]; ps = [float(pts[v]["P_uW"]) for v in vs]
            pw[g] = dict(band=b, vctrl=float(np.interp(f, fs, vs)), P_uW=float(np.interp(f, fs, ps)))
    S["corners"][c] = dict(f_min_MHz=float(lo.min()), f_max_MHz=float(hi.max()), gaps_after_band=gaps,
                           bands_reaching=reach, kvco_MHz_per_V=dict(min=float(min(kv)), max=float(max(kv))),
                           q_phase_deg=dict(min=min(ph), max=max(ph)), duty_pct=dict(min=min(du), max=max(du)),
                           operating_point=pw)
    for b, l, h in zip(bands, lo, hi):
        ax.plot([b, b], [l / 1e3, h / 1e3], lw=5, color="#3b6fb6", solid_capstyle="butt")
    for g, f in TARGETS.items():
        ax.axhline(f / 1e3, color="#c0392b" if g == "Gen2" else "#27ae60", ls="--", lw=1)
        ax.text(15.6, f / 1e3, g, va="bottom", ha="right", fontsize=8)
    ax.set_title({"ss": "Slow (SS, 1.62 V, 85 °C)", "tt": "Typical (TT, 1.8 V, 27 °C)", "ff": "Fast (FF, 1.98 V, −40 °C)"}[c], fontsize=10)
    ax.set_xlabel("band code"); ax.set_xticks(range(0, 16, 3)); ax.grid(alpha=0.3)
axs[0].set_ylabel("frequency (GHz), VCTRL 0.6 to 1.2 V")
fig.tight_layout(); fig.savefig(os.path.join(HERE, "band_coverage.png"), dpi=150)
json.dump(S, open(os.path.join(HERE, "band_summary.json"), "w"), indent=1)
print(json.dumps(S, indent=1))
