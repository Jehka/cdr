"""Phase 1, item 4: scale the VCO bias branch (MB1, MB2) by 1/4.

MB1/MB2 set the VBP voltage that the ring's PMOS current sources copy. Making both
4x narrower keeps the same current density, so VBP and every stage current stay the
same, but the bias branch itself draws 4x less. Checks, at TT/SS/FF:
  - frequency at several VCTRL values (tuning curve must not move)
  - total and per-branch supply current at the Gen1 point
  - VBP ripple coupled from the switching ring (a weaker bias node is noisier)
Writes csv/bias_scale.csv and runs under runs/bias<scale>_*.
"""
import csv, os, subprocess, sys, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VCS = [0.8, 0.9, 1.0, 1.1, 1.2, 1.4]
GEN1 = {"tt": 0.928, "ss": 1.048, "ff": 0.860}

def run_scale(scale):
    env = dict(os.environ, VCO_BIAS_SCALE=str(scale))
    code = f"""
import json, numpy as np, vco_char as V
from multiprocessing import Pool
jobs = []
for c in ('tt', 'ss', 'ff'):
    for vc in {VCS} + [V.VC_GEN1[c]]:
        jobs.append((c, float(vc), V.CW_DEFAULT, 'bias{scale:g}'))
with Pool(2) as p:
    res = p.map(V.tran_point, jobs, chunksize=1)
out = []
for r in res:
    f = V.flat(r)
    d = V.read_raw(V.os.path.join(V.RUNS, r['name'], r['name'] + '.raw'))
    t = d['time']; w = t > 0.5 * t[-1]
    f['vbp_ripple_mV'] = round(float(np.ptp(d['v(vbp)'][w]) * 1e3), 2)
    f['vbp_mean_V'] = round(float(np.mean(d['v(vbp)'][w])), 4)
    out.append(f)
print('JSON' + json.dumps(out))
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
    line = [l for l in r.stdout.splitlines() if l.startswith("JSON")]
    if not line:
        print(r.stdout[-2000:], r.stderr[-2000:]); raise SystemExit(1)
    return json.loads(line[0][4:])

rows = []
for scale in (1.0, 0.25):
    for f in run_scale(scale):
        f["bias_scale"] = scale
        rows.append(f)
keys = ["bias_scale", "corner", "vctrl", "f_MHz", "P_avg_uW", "I_bias_uA", "I_ring_uA", "I_buf_uA",
        "vbp_mean_V", "vbp_ripple_mV", "duty_out_pct", "amp_N1_V"]
with open(os.path.join(HERE, "csv", "bias_scale.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def get(s, c, vc):
    return [r for r in rows if r["bias_scale"] == s and r["corner"] == c and abs(r["vctrl"] - vc) < 1e-9][0]
print(f"{'corner':6s} {'VCTRL':>6s} | {'f full':>9s} {'f 1/4':>9s} {'df %':>6s} | {'P full':>7s} {'P 1/4':>7s} {'save %':>6s} | {'VBP rip full/quarter (mV)':>26s}")
summ = {}
for c in ("tt", "ss", "ff"):
    for vc in VCS + [GEN1[c]]:
        a, b = get(1.0, c, vc), get(0.25, c, vc)
        if not (a.get("f_MHz") and b.get("f_MHz")):
            continue
        df = (b["f_MHz"] / a["f_MHz"] - 1) * 100
        sv = (1 - b["P_avg_uW"] / a["P_avg_uW"]) * 100
        tag = " <- Gen1" if abs(vc - GEN1[c]) < 1e-9 else ""
        print(f"{c:6s} {vc:6.3f} | {a['f_MHz']:9.1f} {b['f_MHz']:9.1f} {df:6.2f} | {a['P_avg_uW']:7.1f} {b['P_avg_uW']:7.1f} {sv:6.1f} | {a['vbp_ripple_mV']:10.1f} / {b['vbp_ripple_mV']:6.1f}{tag}")
        if tag:
            summ[c] = dict(f_full=a["f_MHz"], f_quarter=b["f_MHz"], df_pct=round(df, 2), P_full=a["P_avg_uW"], P_quarter=b["P_avg_uW"],
                           saving_pct=round(sv, 1), I_bias_full=a["I_bias_uA"], I_bias_quarter=b["I_bias_uA"],
                           vbp_ripple_full_mV=a["vbp_ripple_mV"], vbp_ripple_quarter_mV=b["vbp_ripple_mV"])
json.dump(summ, open(os.path.join(HERE, "bias_scale_summary.json"), "w"), indent=1)
