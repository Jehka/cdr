"""Try CM-anchor resistor values on the worst cases (FF top band; power-up; forced latch)."""
import os, sys, json
from multiprocessing import Pool
import numpy as np
import vco_quad as V

def one(a):
    rcm, rmid, test, corner, vc, code = a
    p = dict(V.P, RCM=rcm, RMID=rmid)
    vdd = V.CORNERS[corner][0]
    name = f"cm{rcm}_{rmid}_{test}_{corner}_b{code:02d}_vc{vc:.2f}"
    body = V.netlist(corner, vc, code, p=p, ic=(test == "ic"))
    if test == "pwrup":
        body = body.replace(f"Vdd vdd 0 {vdd}", f"Vdd vdd 0 pwl(0 0 1n {vdd})") + "\nCmm a1p 0 1f"
        ctl = "tran 2p 60n"
    elif test == "cmlock":
        body += f"\n.ic v(a1p)={vdd} v(a1n)={vdd-0.05} v(a2p)=0 v(a2n)=0"   # latched CM state, 50 mV kick
        ctl = "tran 2p 60n 0 2p uic"
    else:
        ctl = "tran 2p 16n 0 2p"
    d = V.run(name, body, ctl + f"\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(oib) v(oqb) v(vbp) v(vmid) i(vdd) i(vmb) i(vmr) i(vmo)")
    r = V.analyse(d, name, vdd)
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]; w = t > 0.7 * t[-1]
    cm1 = ((x["v(a1p)"] + x["v(a1n)"]) / 2)[w].mean(); cm2 = ((x["v(a2p)"] + x["v(a2n)"]) / 2)[w].mean()
    # first time the I/Q quadrature is established: |a1p-a1n| and |a2p-a2n| both large
    d1 = np.abs(x["v(a1p)"] - x["v(a1n)"]); d2 = np.abs(x["v(a2p)"] - x["v(a2n)"])
    out = dict(rcm=rcm, test=test, corner=corner, band=code, vc=vc, osc=r.get("osc"),
               f=round(r.get("f_MHz", 0)), ph=round(r.get("phase_Q_deg", 0), 1), duty=round(r.get("duty_I_pct", 0), 1),
               P=round(r.get("P_uW", 0)), cm1=round(cm1, 2), cm2=round(cm2, 2), vmid=round(x["v(vmid)"][w].mean(), 3))
    print(out, flush=True); return out

if __name__ == "__main__":
    rcms = [int(v) for v in sys.argv[1].split(",")]
    cases = [("ic", "ff", 1.2, 15), ("ic", "ff", 0.6, 0), ("ic", "ss", 0.6, 0), ("ic", "ss", 1.2, 15),
             ("pwrup", "tt", 0.9, 7), ("pwrup", "ff", 1.2, 15), ("cmlock", "ss", 0.6, 0), ("cmlock", "ff", 1.2, 15)]
    jobs = [(r, 100, *c) for r in rcms for c in cases]
    with Pool(2) as pl: res = pl.map(one, jobs, chunksize=1)
    json.dump(res, open(f"cmfix_{sys.argv[1].replace(',','_')}.json", "w"), indent=1)
