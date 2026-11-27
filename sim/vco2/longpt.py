"""Settled frequency of a sweep point: the sweep's 16 ns run vs 200 ns (mid-rail node tau ~100 ns)."""
import os, sys, json
from multiprocessing import Pool
import numpy as np
import vco_quad as V
def one(a):
    corner, vc, code = a; vdd = V.CORNERS[corner][0]
    name = f"long_{corner}_b{code:02d}_vc{vc:.2f}"
    d = V.run(name, V.netlist(corner, vc, code), f"tran 4p 200n 0 4p\nwrite {name}.raw v(oi) v(oq) v(vmid)", timeout=5400)
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]; out = dict(corner=corner, band=code, vctrl=vc, windows=[])
    for a0 in (6e-9, 50e-9, 100e-9, 180e-9):
        w = (t >= a0) & (t <= a0 + 10e-9)
        ri = V.crossings(t[w], x["v(oi)"][w], vdd / 2, True); T = np.diff(ri).mean()
        out["windows"].append(dict(t_ns=a0 * 1e9, f_MHz=round(1e-6 / T, 1), vmid=round(float(x["v(vmid)"][w].mean()), 3)))
    print(json.dumps(out), flush=True); return out
if __name__ == "__main__":
    pts = [("ss", 1.2, 15), ("ff", 0.6, 0)]
    with Pool(2) as p: res = p.map(one, pts)
    json.dump(res, open("settled_points.json", "w"), indent=1)
