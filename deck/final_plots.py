"""One clean plot per slide for the end-term deck. Read from the raw result files.
The Phase 1-2 process is not named; the 45 nm kit is."""
import csv, json, os, re
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "final"); os.makedirs(OUT, exist_ok=True)
for f in ("Carlito-Regular", "Carlito-Bold"):
    fm.fontManager.addfont(f"/usr/share/fonts/truetype/crosextra/{f}.ttf")
NAVY, INK, ORANGE, TEAL, RED, GREY, PURPLE = "#1B2A4A", "#2E3A52", "#E07A1F", "#0E7C86", "#B03A2E", "#9AA5B1", "#8E6BB0"
plt.rcParams.update({"font.family": "Carlito", "font.size": 14, "axes.edgecolor": "#C9CFD9",
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.grid": True,
                     "grid.color": "#E4E8EF", "grid.linewidth": 0.9, "legend.frameon": False,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.labelsize": 15,
                     "xtick.labelsize": 13, "ytick.labelsize": 13, "legend.fontsize": 13})
SIZE = (8.4, 4.35)
COL = {"tt": NAVY, "ss": RED, "ff": TEAL}; NAME = {"tt": "Typical", "ss": "Slow corner", "ff": "Fast corner"}
def save(fig, name): fig.tight_layout(pad=0.5); fig.savefig(os.path.join(OUT, name), dpi=220); plt.close(fig)
def target_lines(ax, horiz=True):
    for f0, lab in ((1250, "Gen1 1.25 GHz"), (2500, "Gen2 2.5 GHz")):
        (ax.axhline if horiz else ax.axvline)(f0, color=ORANGE, ls="--", lw=1.4)

# 1. VCO band coverage (Phase 1-2 VCO, final revision)
R = list(csv.DictReader(open(os.path.join(ROOT, "sim/vco2/vco_quadE_sweep.csv"))))
fig, ax = plt.subplots(figsize=SIZE)
for k, c in enumerate(("ss", "tt", "ff")):
    for b in range(16):
        f = [float(r["f_MHz"]) for r in R if r["corner"] == c and int(r["band"]) == b and r["osc"] == "True"]
        if f: ax.plot([b + (k - 1) * 0.25] * 2, [min(f), max(f)], color=COL[c], lw=4.2, solid_capstyle="round", label=NAME[c] if b == 0 else None)
target_lines(ax)
ax.text(15.6, 1290, "Gen1", color=ORANGE, ha="right", fontsize=13, weight="bold"); ax.text(15.6, 2540, "Gen2", color=ORANGE, ha="right", fontsize=13, weight="bold")
ax.set_xlabel("Band (coarse tuning code)"); ax.set_ylabel("Frequency range (MHz)"); ax.set_xticks(range(0, 16, 3))
ax.legend(loc="upper left"); save(fig, "01_bands.png")

# 2. Charge pump before/after (Phase 1 table)
fig, ax = plt.subplots(figsize=SIZE)
lab = ["Built-in mismatch,\nworst corner", "Random mismatch\n(1 σ, Monte Carlo)", "Extra charge per\nUP pulse"]
before = [24.7, 2.35, (10.2 / 1.89 - 1) * 100]; after = [1.16, 0.76, abs(1.828 / 1.89 - 1) * 100]
x = np.arange(3); w = 0.36
b1 = ax.bar(x - w / 2, before, w, color=GREY, label="Mid-term pump"); b2 = ax.bar(x + w / 2, after, w, color=TEAL, label="New pump")
ax.set_yscale("log"); ax.set_ylim(0.3, 3000); ax.plot([-0.45, 1.45], [2, 2], color=ORANGE, ls="--", lw=1.4); ax.text(1.45, 1.75, "mismatch target 2 %", color=ORANGE, ha="right", va="top", fontsize=12.5)
for bars in (b1, b2):
    for r in bars: ax.text(r.get_x() + r.get_width() / 2, r.get_height() * 1.12, f"{r.get_height():.1f} %" if r.get_height() < 100 else f"{r.get_height():.0f} %", ha="center", fontsize=12.5, color=INK)
ax.set_xticks(x); ax.set_xticklabels(lab); ax.set_ylabel("Error (%), log scale"); ax.legend(loc="upper left", ncol=2); save(fig, "02_pump.png")

# 3. Transistor-level loop at six corners: phase error + lock time
rows = []
for g in ("g1", "g2"):
    for c in ("tt", "ss", "ff"):
        d = json.load(open(os.path.join(ROOT, f"sim/loop2/trbatch_{g}{c}_revE_rz20.json")))[0]
        lk = next((t for t, v in d["locked_events"] if v == "1"), None)
        rows.append((g, c, d["phase_err_rms_ps"], lk, d["P_total_uW"]))
fig, ax = plt.subplots(figsize=SIZE)
x = np.arange(6); cols = [COL[c] for g, c, *_ in rows]
bars = ax.bar(x, [r[2] for r in rows], 0.6, color=cols)
for i, r in enumerate(rows): ax.text(i, r[2] + 0.6, f"{r[2]:.1f} ps\nlock {r[3]:.2f} µs", ha="center", fontsize=12, color=INK)
ax.set_xticks(x); ax.set_xticklabels([f"{'Gen1' if g == 'g1' else 'Gen2'}\n{NAME[c]}" for g, c, *_ in rows], fontsize=12)
ax.set_ylabel("Phase error after lock (ps rms)"); ax.set_ylim(0, 32); save(fig, "03_loop.png")
json.dump(rows, open(os.path.join(OUT, "loop_rows.json"), "w"))

# 4. Lock detector comparison
L = list(csv.DictReader(open(os.path.join(ROOT, "run3/ld_compare.csv"))))
def rate(group, k, bad):
    r = [x for x in L if x["group"] == group]; s = lambda q: sum(int(x[q]) for x in r)
    d = s("bad") if bad else s("windows") - s("bad"); return 100 * s(k) / d if d else 0
cats = [("False lock\nwhile slipping, Gen1", "offset", "fl", True), ("Missed lock\nunder jitter, Gen1", "jitter", "ml", False),
        ("Missed lock\nunder jitter, Gen2", "g2jitter", "ml", False)]
fig, ax = plt.subplots(figsize=SIZE); x = np.arange(3); w = 0.36
ours = [rate(g, "new_" + k, b) for _, g, k, b in cats]; old = [rate(g, "vb_" + k, b) for _, g, k, b in cats]
b1 = ax.bar(x - w / 2, old, w, color=GREY, label="Mid-term detector"); b2 = ax.bar(x + w / 2, ours, w, color=TEAL, label="New detector")
for bars in (b1, b2):
    for r in bars: ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 1.5, f"{r.get_height():.0f} %", ha="center", fontsize=13)
ax.set_xticks(x); ax.set_xticklabels([c[0] for c in cats]); ax.set_ylabel("Wrong decisions (% of windows)"); ax.set_ylim(0, 112)
ax.legend(loc="upper left", ncol=2); save(fig, "04_lockdet.png")
print("lockdet old/new:", [round(v) for v in old], [round(v) for v in ours])

# 5. Jitter tolerance
P = json.load(open(os.path.join(ROOT, "sim/loop2/jtol_summary.json")))
fig, ax = plt.subplots(figsize=SIZE)
for g, c, m in (("gen1", NAVY, "o"), ("gen2", TEAL, "s")):
    pts = sorted((float(k.split("_")[1][:-3]), v["pass_max"]) for k, v in P.items() if k.startswith(g))
    ax.plot([p[0] for p in pts], [p[1] for p in pts], marker=m, color=c, lw=2.2, ms=8, label=f"Gen{g[3]}: largest jitter passed")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("Jitter frequency (MHz)"); ax.set_ylabel("Sinusoidal jitter tolerated (UI pp)")
ax.set_xticks([0.3, 1, 3, 10, 30]); ax.set_xticklabels(["0.3", "1", "3", "10", "30"]); ax.set_yticks([0.3, 0.5, 1, 3]); ax.set_yticklabels(["0.3", "0.5", "1", "3"])
ax.minorticks_off()
ax.legend(loc="upper right"); save(fig, "05_jtol.png")

# 6. Power per corner (transistor loop: VCO + pump + bias)
fig, ax = plt.subplots(figsize=SIZE)
eff = [r[4] / (2.5 if r[0] == "g1" else 5.0) / 1000 for r in rows]
bars = ax.bar(np.arange(6), [r[4] for r in rows], 0.6, color=[COL[r[1]] for r in rows])
for i, r in enumerate(rows): ax.text(i, r[4] + 15, f"{r[4]:.0f} µW\n{eff[i]:.2f} mW/Gbps", ha="center", fontsize=12)
ax.set_xticks(np.arange(6)); ax.set_xticklabels([f"{'Gen1' if g == 'g1' else 'Gen2'}\n{NAME[c]}" for g, c, *_ in rows], fontsize=12)
ax.set_ylabel("VCO + pump + bias power (µW)"); ax.set_ylim(0, 1200); save(fig, "06_power.png")

# 7. Kit choice: delay per stage vs energy per cycle (11-stage ring, fan-out 1)
K = [("45 nm core 1.1 V", 8.5, 10.0, 7.3, 25.5, NAVY), ("45 nm 1.8 V devices", 35.0, 40.7, 31.0, 512.5 / 1.30, PURPLE),
     ("FinFET 0.8 V", 17.2, 21.6, 14.2, 11.5, TEAL), ("Phase 1–2 process, 1.8 V", 23.6, 33.6, 17.7, None, GREY)]
fig, ax = plt.subplots(figsize=SIZE)
y = np.arange(len(K))[::-1]
for yi, (n, tt, ss, ff, e, c) in zip(y, K):
    ax.plot([ff, ss], [yi, yi], color=c, lw=6, solid_capstyle="round"); ax.plot(tt, yi, "o", color="white", mec=c, mew=2.5, ms=11)
    ax.text(ss + 1.5, yi, f"{tt:.1f} ps typ" + (f"  ·  {e:.0f} fJ/cycle" if e else ""), va="center", fontsize=12.5, color=INK)
ax.set_yticks(y); ax.set_yticklabels([k[0] for k in K]); ax.set_xlim(0, 62)
ax.set_xlabel("Inverter delay per stage, fast → slow corner (ps)"); ax.grid(axis="y", visible=False); save(fig, "07_kits.png")

# 8 & 9. 45 nm VCO
def jl(p): return [json.loads(l) for l in open(p) if l.startswith("{")]
V2 = jl(os.path.join(ROOT, "sim/p3/vco45vi_round2.log"))
log = open(os.path.join(ROOT, "sim/p3/vco45vi_round2.log")).read()
fig, ax = plt.subplots(figsize=SIZE)
pat = re.compile(r"^(1250|2500) (tt|ss|ff) b\s*(\d+)\s+(.*?)->", re.M)
VCs = [0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2]
for m in pat.finditer(log):
    f0, c, b = int(m.group(1)), m.group(2), int(m.group(3)); fs = [float(x.rstrip("*")) for x in m.group(4).split()]
    ax.plot(VCs, fs, color=COL[c], lw=2.4, marker="o", ms=5, ls="-" if f0 == 1250 else "-", label=NAME[c] if f0 == 1250 else None)
    off = {("tt", 2500): 60, ("ff", 2500): -60, ("tt", 1250): -40, ("ss", 1250): 0, ("ff", 1250): 40, ("ss", 2500): 0}[(c, f0)]
    ax.text(1.215, fs[-1] + off, f"band {b}", color=COL[c], fontsize=11.5, va="center")
target_lines(ax); ax.set_xlim(0.58, 1.3)
ax.set_xlabel("Control voltage VCTRL (V)"); ax.set_ylabel("VCO frequency (MHz)"); ax.legend(loc="upper left"); save(fig, "09_vco45_vctrl.png")
# power: old VCO (Phase 1-2, includes its bias) vs 45 nm (ring + converter)
pw = {}
for m in re.finditer(r"^(1250|2500) (tt|ss|ff) b\s*\d+.*ring ([\d.]+) uW \+ converter ([\d.]+) uW", log, re.M):
    pw[(int(m.group(1)), m.group(2))] = float(m.group(3)) + float(m.group(4))
old = {(1250, "tt"): 415, (1250, "ss"): 403, (1250, "ff"): 557, (2500, "tt"): 770, (2500, "ss"): 786, (2500, "ff"): 840}
fig, ax = plt.subplots(figsize=SIZE); keys = [(f, c) for f in (1250, 2500) for c in ("tt", "ss", "ff")]; x = np.arange(6); w = 0.36
b1 = ax.bar(x - w / 2, [old[k] for k in keys], w, color=GREY, label="Phase 1–2 VCO (with bias)")
b2 = ax.bar(x + w / 2, [pw[k] for k in keys], w, color=TEAL, label="45 nm VCO + converter")
for bars in (b1, b2):
    for r in bars: ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 12, f"{r.get_height():.0f}", ha="center", fontsize=12)
ax.set_xticks(x); ax.set_xticklabels([f"{'Gen1' if f == 1250 else 'Gen2'}\n{NAME[c]}" for f, c in keys], fontsize=12)
ax.set_ylabel("VCO power (µW)"); ax.set_ylim(0, 1000); ax.legend(loc="upper left"); save(fig, "08_vco45_power.png")
print({k: round(v) for k, v in pw.items()})

# 0. Concept: what a CDR does (data in, clock recovered, sampled mid-bit)
rng = np.random.default_rng(3); bits = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1]
fig, ax = plt.subplots(figsize=(8.4, 3.6)); ax.grid(False)
t = np.linspace(0, len(bits), 2000); d = np.array([bits[min(int(x), len(bits) - 1)] for x in t])
ax.plot(t, d * 0.8 + 2.0, color=NAVY, lw=2.6); ax.text(-0.15, 2.4, "Data in\n(no clock sent)", ha="right", va="center", fontsize=13, color=NAVY)
clk = (np.sin(2 * np.pi * (t - 0.5)) > 0).astype(float)
ax.plot(t, clk * 0.6 + 0.6, color=TEAL, lw=2.4); ax.text(-0.15, 0.9, "Recovered\nclock", ha="right", va="center", fontsize=13, color=TEAL)
for k, b in enumerate(bits):
    ax.axvline(k + 0.5, color=ORANGE, lw=1.0, ls=":", ymin=0.12, ymax=0.95)
    ax.plot(k + 0.5, b * 0.8 + 2.0, "o", color=ORANGE, ms=8); ax.text(k + 0.5, 3.05, str(b), ha="center", fontsize=14, color=ORANGE, weight="bold")
ax.text(len(bits) / 2, 3.45, "sampled in the middle of each bit → clean bits out", ha="center", fontsize=13, color=ORANGE)
ax.set_xlim(-2.2, len(bits) + 0.1); ax.set_ylim(0.3, 3.7); ax.axis("off"); save(fig, "00_concept.png")

# JTF: measured jitter transfer (|output jitter / input jitter|) at two amplitudes
import glob as _g
J = []
for f in _g.glob(os.path.join(ROOT, "sim/loop2/jtf_g*.json")):
    for r in json.load(open(f)):
        r.setdefault("sj_UI", 0.1); J.append(r)
fig, ax = plt.subplots(figsize=SIZE)
for g, c in ((1, NAVY), (2, TEAL)):
    for a, ls, m in ((0.1, "-", "o"), (0.3, "--", "s")):
        p = sorted((r["f_MHz"], r["H_plus"]) for r in J if r["gen"] == g and abs(r["sj_UI"] - a) < 1e-6)
        if len(p) > 1:
            ax.plot([x for x, _ in p], [20 * np.log10(h) for _, h in p], color=c, ls=ls, marker=m, lw=2.2, ms=7, label=f"Gen{g}, {a:g} UI jitter")
ax.axhline(0, color=GREY, lw=1); ax.axhline(-3, color=ORANGE, lw=1.4, ls="--"); ax.text(0.32, -2.7, "−3 dB: half the jitter power passes", color=ORANGE, fontsize=12)
ax.set_xscale("log"); ax.set_xlabel("Jitter frequency (MHz)"); ax.set_ylabel("Jitter passed to the clock (dB)")
ax.set_xticks([0.3, 1, 3, 10, 30, 100]); ax.set_xticklabels(["0.3", "1", "3", "10", "30", "100"]); ax.minorticks_off()
ax.legend(loc="lower left"); save(fig, "10_jtf.png")
