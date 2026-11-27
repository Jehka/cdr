"""Start-up and common-mode latch-up checks for the 2-stage quadrature ring.

A 2-stage ring has an even number of inversions around its common-mode loop, so
besides oscillating it can sit in a latched state where both halves of a stage
agree (a1p = a1n). The cross-coupled latch is what pulls it out. Two tests:

  pwrup : supply ramps 0 -> VDD in 1 ns, no initial condition. 1 fF extra on a1p
          stands in for the mismatch a real circuit always has (a perfectly
          symmetric netlist never breaks symmetry in a simulator).
  cmlock: start forced into the latched state, a1p = a1n = VDD, a2p = a2n = 0,
          supply already up. Pass = it escapes and oscillates differentially.
Run at the slowest and fastest settings of each corner.
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
from vco_quad import netlist, run, analyse, CORNERS, P, read_raw

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = [(c, vc, b) for c in CORNERS for (vc, b) in ((0.6, 0), (0.9, 7), (1.2, 15))]


def one(args):
    test, (corner, vc, code) = args
    vdd = CORNERS[corner][0]
    body = netlist(corner, vc, code, ic=False)
    name = f"su{'_r%g' % P['RCM'] if P.get('RCM') else ''}_{test}_{corner}_b{code:02d}_vc{vc:.2f}"
    if test == "pwrup":
        body = body.replace(f"Vdd vdd 0 {vdd}", f"Vdd vdd 0 pwl(0 0 1n {vdd})") + "\nCmm a1p 0 1f"
        ctl = "tran 2p 60n"
    else:
        # latched-CM state with a 50 mV differential kick (a symmetric start never breaks
        # symmetry in a simulator; on silicon noise and mismatch do this)
        body += f"\n.ic v(a1p)={vdd} v(a1n)={vdd - 0.05} v(a2p)=0 v(a2n)=0"
        ctl = "tran 2p 60n 0 2p uic"
    d = run(name, body, ctl + f"\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(oib) v(oqb) v(vbp) i(vdd) i(vmb) i(vmr) i(vmo)")
    r = analyse(d, name, vdd)
    # differential check: in the latched state a1p - a1n stays near 0
    x = read_raw(os.path.join(d, f"{name}.raw"))
    t = x["time"]; w = t > 40e-9
    dif = np.ptp((x["v(a1p)"] - x["v(a1n)"])[w])
    # settled: from here on the stage-1 / stage-2 CM difference stays under 50 mV
    # (50-cycle moving average), i.e. the CM latch is gone and quadrature holds
    cm1 = (x["v(a1p)"] + x["v(a1n)"]) / 2; cm2 = (x["v(a2p)"] + x["v(a2n)"]) / 2
    n = max(1, int(len(t) / 60)); dcm = np.abs(np.convolve(cm1 - cm2, np.ones(n) / n, "same"))
    bad_i = np.where(dcm > 0.05)[0]
    t0 = float(t[bad_i[-1]] * 1e9) if len(bad_i) else 0.0
    return dict(test=test, corner=corner, vctrl=vc, band=code, osc=bool(r.get("osc")),
                f_MHz=r.get("f_MHz"), phase_Q_deg=r.get("phase_Q_deg"), diff_swing_V=float(dif), t_settle_ns=t0, cm_diff_V=float(np.mean((cm1 - cm2)[w])))


if __name__ == "__main__":
    jobs = [(t, c) for t in ("pwrup", "cmlock") for c in CASES]
    with Pool(2) as p:
        res = p.map(one, jobs, chunksize=1)
    for r in res:
        print(r)
    json.dump(res, open(os.path.join(HERE, "startup.json"), "w"), indent=1)
