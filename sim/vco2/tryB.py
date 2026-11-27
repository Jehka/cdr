"""Quick sizing check for rev B: critical points only."""
import json, os, sys
from multiprocessing import Pool
import vco_quad as vq
OVR = json.loads(os.environ.get("OVR", "{}"))
TAG = os.environ.get("TAG", "t")
def pt(a):
    c, vc, b = a
    p = dict(vq.P, **OVR)
    vdd = vq.CORNERS[c][0]
    name = f"try{TAG}_{c}_b{b:02d}_vc{vc:.2f}"
    d = vq.run(name, vq.netlist(c, vc, b, p=p), f"tran 2p 16n 0 2p\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(oib) v(oqb) v(vbp) i(vdd) i(vmb) i(vmr) i(vmo)")
    r = vq.analyse(d, name, vdd); r.update(corner=c, vctrl=vc, band=b); return r
if __name__ == "__main__":
    jobs = [("ss", 0.6, 15), ("ss", 1.2, 15), ("ss", 0.6, 11), ("ff", 0.6, 0), ("ff", 1.2, 0), ("ff", 1.2, 1), ("tt", 0.6, 0), ("tt", 1.2, 15)]
    with Pool(2) as p:
        for r in p.map(pt, jobs):
            print(r["corner"], r["band"], r["vctrl"], r.get("osc"), round(float(r.get("f_MHz") or 0)), round(float(r.get("P_uW") or 0)))
