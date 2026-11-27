"""Band coverage, K_VCO per band and I/Q quality from a rev B sweep CSV.

Coverage rule: with VCTRL kept in 0.6 .. 1.2 V (the window the charge pump is
linear in and the FLL aims for), every frequency the CDR needs must fall inside
at least one band, and consecutive band codes must overlap (otherwise there is a
gap the loop cannot tune into).

usage: python3 analyse_sweepB.py [csv]   (default vco_quadC_sweep.csv)
"""
import csv, json, os, sys
from collections import defaultdict
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else "vco_quadC_sweep.csv"
tag = os.path.splitext(os.path.basename(src))[0]
rows = list(csv.DictReader(open(os.path.join(HERE, src))))
TARGETS = {"Gen1": 1250.0, "Gen2": 2500.0}
D, bad = defaultdict(dict), []
for r in rows:
    key = (r["corner"], int(r["band"]))
    (D[key].__setitem__(float(r["vctrl"]), r) if r["osc"] == "True"
     else bad.append((r["corner"], int(r["band"]), float(r["vctrl"]))))

S = dict(source=src, not_oscillating=bad, corners={})
fig, axs = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
for ax, c in zip(axs, ("ss", "tt", "ff")):
    bands = sorted(b for (cc, b) in D if cc == c and 0.6 in D[(cc, b)] and 1.2 in D[(cc, b)])
    if not bands:
        ax.set_title(f"{c.upper()}: no data"); continue
    lo = np.array([float(D[(c, b)][0.6]["f_MHz"]) for b in bands])
    hi = np.array([float(D[(c, b)][1.2]["f_MHz"]) for b in bands])
    kv = (hi - lo) / 0.6
    # gaps only between consecutive codes that were both simulated
    gaps = [bands[i] for i in range(len(bands) - 1) if bands[i + 1] == bands[i] + 1 and lo[i + 1] > hi[i]]
    overlap = [float(100 * (hi[i] - lo[i + 1]) / (hi[i] - lo[i])) for i in range(len(bands) - 1) if bands[i + 1] == bands[i] + 1]
    reach = {g: [b for b, l, h in zip(bands, lo, hi) if l <= f <= h] for g, f in TARGETS.items()}
    allr = [r for (cc, b), pts in D.items() if cc == c for r in pts.values()]
    ph = [float(r["phase_Q_deg"]) for r in allr]; du = [float(r["duty_I_pct"]) for r in allr]
    op = {}
    for g, f in TARGETS.items():
        if reach[g]:
            # pick the band whose centre is closest to the target (most tuning room each side)
            b = min(reach[g], key=lambda b: abs(np.interp(f, [lo[bands.index(b)], hi[bands.index(b)]], [0.6, 1.2]) - 0.9))
            pts = D[(c, b)]; vs = sorted(pts); fs = [float(pts[v]["f_MHz"]) for v in vs]; ps = [float(pts[v]["P_uW"]) for v in vs]
            op[g] = dict(band=b, vctrl=round(float(np.interp(f, fs, vs)), 3), P_uW=round(float(np.interp(f, fs, ps))),
                         kvco_MHz_per_V=round(float(kv[bands.index(b)])))
    S["corners"][c] = dict(f_min_MHz=round(float(lo.min())), f_max_MHz=round(float(hi.max())), bands=bands,
                           gaps_after_band=gaps, min_overlap_pct=round(min(overlap), 1) if overlap else None,
                           bands_reaching=reach, kvco_MHz_per_V=dict(min=round(float(kv.min())), max=round(float(kv.max()))),
                           q_phase_deg=dict(min=round(min(ph), 1), max=round(max(ph), 1)),
                           duty_I_pct=dict(min=round(min(du), 1), max=round(max(du), 1)), operating_point=op)
    for b, l, h in zip(bands, lo, hi):
        ax.plot([b, b], [l / 1e3, h / 1e3], lw=6, color="#3b6fb6", solid_capstyle="butt")
    for g, f in TARGETS.items():
        ax.axhline(f / 1e3, color="#c0392b" if g == "Gen2" else "#27ae60", ls="--", lw=1)
        ax.text(15.6, f / 1e3, g, va="bottom", ha="right", fontsize=8)
    for g, o in op.items():
        ax.plot(o["band"], TARGETS[g] / 1e3, "o", ms=6, mfc="white", mec="k")
    ax.set_title({"ss": "Slow (SS, 1.62 V, 85 °C)", "tt": "Typical (TT, 1.8 V, 27 °C)", "ff": "Fast (FF, 1.98 V, −40 °C)"}[c], fontsize=10)
    ax.set_xlabel("band code"); ax.set_xticks(range(0, 16, 3)); ax.grid(alpha=0.3)
axs[0].set_ylabel("frequency (GHz), VCTRL 0.6 to 1.2 V")
fig.suptitle("VCO band coverage: each bar is one band over the VCTRL window; circles = chosen band for each target", fontsize=10)
fig.tight_layout(); fig.savefig(os.path.join(HERE, f"band_coverage_{tag}.png"), dpi=150)
json.dump(S, open(os.path.join(HERE, f"band_summary_{tag}.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in S.items() if k != "corners"}, indent=1))
for c, v in S["corners"].items(): print(c, json.dumps(v))
