"""Calibrate the dual-path legs: transistor VCO frequency with the proportional inputs held
at UP / idle / DN (DC), at the Gen1 and Gen2 operating points. Target +/-0.4 % around idle.
usage: OMP_NUM_THREADS=1 python3 propcal.py <K>"""
import os, sys, json
import numpy as np
import vco_quad as V
def f_at(corner, band, vc, K, state):
    vdd = V.CORNERS[corner][0]
    up, dn = {"up": (1, 0), "idle": (0, 0), "dn": (0, 1)}[state]
    p = dict(V.PD, PROP=dict(LP=K))
    net = V.netlist(corner, vc, band, p=p) + "\n" + "\n".join([
        f"Vpu pup 0 {vdd * up}", f"Vpub pupb 0 {vdd * (1 - up)}", f"Vpd pdn 0 {vdd * dn}", f"Vpdb pdnb 0 {vdd * (1 - dn)}"])
    name = f"pc_{corner}_b{band:02d}_{state}_LP{K:g}"
    d = V.run(name, net, f"save v(oi)\ntran 4p 120n 0 4p\nwrite {name}.raw v(oi)")
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]; w = t > 100e-9
    r = V.crossings(t[w], x["v(oi)"][w], vdd / 2, True)
    return 1e-6 / np.diff(r).mean()
if __name__ == "__main__":
    K = float(sys.argv[1])   # here: the legs' channel length LP (um)
    for corner, band, vc in (("tt", 0, 0.86), ("tt", 4, 1.11), ("ss", 13, 1.02), ("ff", 0, 0.81)):
        f = {s: f_at(corner, band, vc, K, s) for s in ("up", "idle", "dn")}
        print(json.dumps(dict(corner=corner, band=band, K=K, f_idle=round(f["idle"], 2),
              up_pct=round(100 * (f["up"] / f["idle"] - 1), 3), dn_pct=round(100 * (f["dn"] / f["idle"] - 1), 3))), flush=True)
