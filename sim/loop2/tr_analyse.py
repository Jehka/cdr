"""Analyse a full-transistor tracking-loop run (trloop.py)."""
import sys, json, numpy as np, analyse
def run(n, ui, t_skip=1e-6):
    ev = analyse.read_vcd(f"runs/{n}/{n}.vcd")
    a = np.loadtxt(f"runs/{n}/{n}_a.txt"); t, vc, oi, oqb, idd, icp = a.T
    tend = t[-1]
    cnt = lambda pre, nb: sum(analyse.value_at(ev[f"{pre}{i}"], tend) << i for i in range(nb))
    # oqb rising edges belong on the data transitions (k * ui)
    c = np.where((oqb[:-1] < 0.9) & (oqb[1:] >= 0.9))[0]
    te = t[c] + (0.9 - oqb[c]) / (oqb[c + 1] - oqb[c]) * (t[c + 1] - t[c])
    rows = []
    for t1 in np.arange(0, tend - 1e-9, 0.5e-6):
        w = (te >= t1) & (te < t1 + 0.5e-6); x = te[w] / ui; e = x - np.round(x)
        rows.append(dict(t_us=round(t1 * 1e6, 2), f_MHz=round(1e-6 / np.diff(te[w]).mean(), 3),
                         vctrl=round(float(vc[(t >= t1) & (t < t1 + 0.5e-6)].mean()), 4),
                         err_mean_UI=round(float(e.mean()), 4), err_rms_UI=round(float(e.std()), 4)))
    w = te > t_skip; x = te[w] / ui; e = x - np.round(x); wt = t > t_skip
    r = dict(name=n, locked_events=[(round(x * 1e6, 3), v) for x, v in ev["locked"]], errors=cnt("err", 8),
             bits=cnt("bit", 14), phase_err_rms_UI=float(e.std()), phase_err_rms_ps=float(e.std() * ui * 1e12),
             phase_err_pp_UI=float(np.ptp(e)), P_total_uW=float(-idd[wt].mean() * 1.8e6),
             P_pump_uW=float(abs(icp[wt].mean()) * 1.8e6), windows=rows)
    return r
if __name__ == "__main__":
    r = run(sys.argv[1], float(sys.argv[2]))
    for w in r.pop("windows"): print(w)
    print(json.dumps(r, indent=1))
