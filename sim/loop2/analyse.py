"""Read one closed-loop run: lock events (VCD), VCTRL and the recovered-clock phase error.

Phase error: the PRBS source changes data on rising edges of the ideal bit clock,
at t_k = k * UI (no jitter) or with the SJ phase added. The edge samplers want
clk_q edges on those transitions, i.e. at VCO phase theta = 0.25 (mod 0.5 cycle).
Error in UI = 2 * wrap(theta(t_k) - 0.25, 0.5 cycle), positive = clock late.
"""
import json, os, re, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def read_vcd(path):
    ids, names, ev = {}, [], {}
    t = 0.0
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("$var"):
                p = line.split(); ids[p[3]] = p[4]; ev[p[4]] = []
            elif line.startswith("#"):
                t = float(line[1:]) * 1e-15
            elif line and line[0] in "01xz" and line[1:] in ids:
                ev[ids[line[1:]]].append((t, line[0]))
    return ev


def value_at(evs, t):
    v = "0"
    for tt, x in evs:
        if tt > t: break
        v = x
    return 1 if v == "1" else 0


def first_rise(evs, after=0.0):
    for tt, x in evs:
        if x == "1" and tt >= after: return tt
    return None


def analyse(name, ui, sj_ui=0.0, sj_f=1e6, sj_t0=0.0):
    d = os.path.join(HERE, "runs", name)
    ev = read_vcd(os.path.join(d, f"{name}.vcd"))
    a = np.loadtxt(os.path.join(d, f"{name}_a.txt"))
    t, vc, th = a[:, 0], a[:, 1], a[:, 2]
    tend = t[-1]
    cnt = lambda pre, n, at: sum(value_at(ev[f"{pre}{i}"], at) << i for i in range(n))
    t_track, t_lock = first_rise(ev["track"]), first_rise(ev["locked"])
    band = sum(value_at(ev[f"band{i}"], tend) << i for i in range(4))
    unlocks = sum(1 for tt, x in ev["locked"] if x == "0" and t_lock is not None and tt > t_lock)
    # errors counted after lock (checker is enabled by locked)
    r = dict(name=name, t_track_us=t_track and t_track * 1e6, t_lock_us=t_lock and t_lock * 1e6,
             locked_end=value_at(ev["locked"], tend), unlocks=unlocks, band=band,
             errors=cnt("err", 12, tend), bits=cnt("bit", 18, tend), vctrl_end=float(vc[-1]))
    # frequency over the last 1 us
    w = t > tend - 1e-6
    r["f_end_GHz"] = float((th[w][-1] - th[w][0]) / (t[w][-1] - t[w][0]) / 1e9)
    # phase error at the data transitions over the last part of the run after lock
    t_ref = t_lock if t_lock is not None else ((t_track or tend) + 1e-6)
    t0 = max(t_ref + 0.5e-6, tend - 4e-6)
    k = np.arange(np.ceil(t0 / ui), np.floor(tend / ui))
    tk = k * ui
    if sj_ui:   # the bit clock is phase modulated: edges where time/ui + sj*sin(.) is an integer
        tk = tk - sj_ui * np.sin(2 * np.pi * sj_f * np.maximum(tk - sj_t0, 0)) * ui
    thk = np.interp(tk, t, th)
    e = 2 * (((thk - 0.25 + 0.25) % 0.5) - 0.25)          # UI
    if len(e):
        r.update(phase_err_mean_UI=float(e.mean()), phase_err_rms_UI=float(e.std()), phase_err_maxabs_UI=float(np.abs(e).max()),
                 phase_err_pp_UI=float(np.ptp(e)), phase_err_rms_ps=float(e.std() * ui * 1e12))
    # VCTRL ripple after lock
    wl = t > t0
    if wl.any():
        r["vctrl_ripple_mVpp"] = float(np.ptp(vc[wl]) * 1e3)
    return r


if __name__ == "__main__":
    name, ui = sys.argv[1], float(sys.argv[2])
    print(json.dumps(analyse(name, ui, *(float(x) for x in sys.argv[3:])), indent=1))
