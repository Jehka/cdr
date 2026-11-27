"""Low-latency phase detector (BBPD_FAST) and band-scaled tracking current: macromodel loop."""
import json, os, sys
from multiprocessing import Pool
import numpy as np
import loop, analyse
HERE = os.path.dirname(os.path.abspath(__file__))
FAST = os.path.join(HERE, "cdr_cosim_fast.so")
G = dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.1)
CASES = {"g1tt": dict(corner="tt", gen2=0), "g1ss": dict(corner="ss", gen2=0), "g1ff": dict(corner="ff", gen2=0),
         "g2tt": dict(corner="tt", gen2=1), "g2ss": dict(corner="ss", gen2=1), "g2ff": dict(corner="ff", gen2=1)}
def runs(name, ui, t0):
    a = np.loadtxt(os.path.join(HERE, "runs", name, f"{name}_a.txt")); t, vc, th = a.T
    k = np.arange(np.ceil(t0 / ui), np.floor(t[-1] / ui)); thk = np.interp(k * ui, t, th)
    e = 2 * ((thk % 0.5) - 0.25); e -= e.mean(); r = np.diff(np.where(np.diff(np.sign(e)) != 0)[0])
    return float(r.mean()), float(np.percentile(r, 90))
def one(a):
    tag, variant = a
    kw = dict(CASES[tag]); kw.update(G)
    if "fast" in variant: kw["so"] = FAST
    if "ib" in variant: kw["iband"] = 1
    name = f"lf_{variant}_{tag}"; ui = (200e-12 if kw["gen2"] else 400e-12) / 1.0003
    loop.run(name, T="25u", ppm=300.0, **kw)
    r = analyse.analyse(name, ui); r.update(tag=tag, variant=variant)
    r["run_bits_mean"], r["run_bits_p90"] = runs(name, ui, 14e-6)
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    variant = sys.argv[1]; tags = sys.argv[2].split(",")
    with Pool(2) as p: res = p.map(one, [(t, variant) for t in tags])
    json.dump(res, open(f"latfix_{variant}.json", "w"), indent=1)
