"""Settled transistor-VCO frequency near an operating point (120 ns run, last 20 ns),
used to preset VCTRL for the near-lock full-transistor loop runs."""
import os, sys, json, numpy as np
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vco2"))
import vco_quad as V
def one(a):
    c, b, vc = a; name = f"vc0_{c}_b{b:02d}_{vc:.3f}"
    d = V.run(name, V.netlist(c, vc, b), f"save v(oi)\ntran 4p 120n 0 4p\nwrite {name}.raw v(oi)")
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]; w = t > 100e-9
    r = V.crossings(t[w], x["v(oi)"][w], V.CORNERS[c][0] / 2, True)
    return dict(corner=c, band=b, vctrl=vc, f_MHz=1e-6 / np.diff(r).mean())
if __name__ == "__main__":
    pts = json.loads(sys.argv[1])
    with Pool(int(os.environ.get("NP", "1"))) as p: res = p.map(one, [tuple(x) for x in pts])
    for r in res: print(json.dumps(r))
