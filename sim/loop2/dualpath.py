"""Dual-path loop (macromodel): proportional path = UP/DN switch +/-kp of the VCO current
directly; integral path = pump into C1 (R1 ~ 0). Compare dither runs and lock."""
import json, os, sys
import numpy as np
import loop, analyse
HERE = os.path.dirname(os.path.abspath(__file__))
def runs(name, ui, t0):
    a = np.loadtxt(os.path.join(HERE, "runs", name, f"{name}_a.txt")); t, vc, th = a.T
    k = np.arange(np.ceil(t0 / ui), np.floor(t[-1] / ui)); thk = np.interp(k * ui, t, th)
    e = 2 * ((thk % 0.5) - 0.25); e -= e.mean(); r = np.diff(np.where(np.diff(np.sign(e)) != 0)[0])
    return float(r.mean()), float(np.percentile(r, 90))
def one(tag, corner, gen2, kp, itrk, r1=0.01):
    name = f"dp_{tag}_{corner}_g{2 if gen2 else 1}"
    ui = (200e-12 if gen2 else 400e-12) / 1.0003
    loop.run(name, T="25u", corner=corner, gen2=gen2, ppm=300.0, itrk=itrk, r1=r1, c1=52.0, c2=0.1, iband=1, kp=kp)
    r = analyse.analyse(name, ui); r.update(tag=tag, kp=kp, itrk=itrk)
    r["run_bits_mean"], r["run_bits_p90"] = runs(name, ui, 14e-6)
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    tag, kp, itrk = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    cases = [c.split(":") for c in sys.argv[4].split(",")]
    res = [one(tag, c, int(g), kp, itrk) for c, g in cases]
    json.dump(res, open(f"dualpath_{tag}.json", "w"), indent=1)
