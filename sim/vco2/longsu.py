"""Long (300 ns) start-up runs for the slowest cases, recording the mid-rail node."""
import os, json
from multiprocessing import Pool
import numpy as np
import vco_quad as V

def one(test):
    corner, vc, code = "ss", 0.6, 0
    vdd = V.CORNERS[corner][0]
    name = f"sulong_{test}_{corner}_b{code:02d}"
    body = V.netlist(corner, vc, code, ic=False)
    if test == "pwrup":
        body = body.replace(f"Vdd vdd 0 {vdd}", f"Vdd vdd 0 pwl(0 0 1n {vdd})") + "\nCmm a1p 0 1f"; ctl = "tran 4p 300n"
    else:
        body += f"\n.ic v(a1p)={vdd} v(a1n)={vdd - 0.05} v(a2p)=0 v(a2n)=0"; ctl = "tran 4p 300n 0 4p uic"
    d = V.run(name, body, ctl + f"\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(vmid)", timeout=5400)
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]; out = dict(test=test, windows=[])
    for a in (50e-9, 100e-9, 150e-9, 200e-9, 250e-9, 290e-9):
        w = (t >= a) & (t <= a + 10e-9)
        ri = V.crossings(t[w], x["v(oi)"][w], vdd / 2, True); rq = V.crossings(t[w], x["v(oq)"][w], vdd / 2, True)
        T = np.diff(ri).mean(); ph = float(np.mean([((rq[rq > a0][0] - a0) / T * 360) % 360 for a0 in ri[:-1] if np.any(rq > a0)]))
        out["windows"].append(dict(t_ns=a * 1e9, f_MHz=round(1e-6 / T, 1), phase=round(ph, 1), vmid=round(float(x["v(vmid)"][w].mean()), 3)))
    print(json.dumps(out), flush=True); return out

if __name__ == "__main__":
    with Pool(2) as p: res = p.map(one, ["pwrup", "cmlock"])
    json.dump(res, open("startup_long.json", "w"), indent=1)
