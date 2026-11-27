"""Recompute vc0find results from the raw files already written (runs/vc0_*)."""
import os, sys, glob, json, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vco2"))
import vco_quad as V
for d in sorted(glob.glob(os.path.join(V.RUNS, "vc0_*"))):
    n = os.path.basename(d); f = os.path.join(d, n + ".raw")
    if not os.path.exists(f) or os.path.getsize(f) == 0: continue
    _, c, b, vc = n.split("_"); b = int(b[1:]); vc = float(vc)
    try:
        x = V.read_raw(f); t = x["time"]; w = t > 100e-9
        r = V.crossings(t[w], x["v(oi)"][w], V.CORNERS[c][0] / 2, True)
        print(json.dumps(dict(corner=c, band=b, vctrl=vc, f_MHz=1e-6 / np.diff(r).mean(), mtime=os.path.getmtime(f))))
    except Exception as e: print("#", n, e)
