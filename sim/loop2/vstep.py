"""VCO control-path delay: transistor VCO (rev D), VCTRL stepped +20 mV at 150 ns, frequency
measured period by period. Reports the time to 50 % and 90 % of the frequency change.
The bang-bang loop's dither runs are set by the total loop latency; the macromodel VCO
responds instantly, the transistor one through its V-to-I converter and bias mirrors.

usage: OMP_NUM_THREADS=1 python3 vstep.py <cvbp_fF,...> [corner band vc]"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vco2"))
import vco_quad as V

def one(cvbp, corner="tt", band=0, vc=0.86, dv=0.02, t0=150e-9):
    p = dict(V.PD, CVBP=cvbp)
    net = V.netlist(corner, vc, band, p=p).replace(f"Vctl vctrl 0 {vc}", f"Vctl vctrl 0 pwl(0 {vc} {t0} {vc} {t0 + 10e-12} {vc + dv})")
    name = f"vstep_{corner}_b{band}_c{cvbp:g}"
    d = V.run(name, net, f"save v(oi)\ntran 2p {t0 + 60e-9} 0 2p\nwrite {name}.raw v(oi)")
    x = V.read_raw(os.path.join(d, f"{name}.raw")); t = x["time"]
    r = V.crossings(t, x["v(oi)"], V.CORNERS[corner][0] / 2, True)
    f = 1 / np.diff(r); tm = (r[1:] + r[:-1]) / 2
    f0 = f[(tm > t0 - 30e-9) & (tm < t0)].mean(); f1 = f[tm > t0 + 40e-9].mean()
    frac = (f - f0) / (f1 - f0)
    after = tm > t0
    def t_at(level):
        i = np.where(after & (frac >= level))[0]
        return float((tm[i[0]] - t0) * 1e9) if len(i) else None
    return dict(cvbp_fF=cvbp, f0_MHz=f0 / 1e6, df_MHz=(f1 - f0) / 1e6, t50_ns=t_at(0.5), t90_ns=t_at(0.9))

if __name__ == "__main__":
    caps = [float(c) for c in sys.argv[1].split(",")]
    args = sys.argv[2:]
    kw = dict(corner=args[0], band=int(args[1]), vc=float(args[2])) if args else {}
    for c in caps:
        print(json.dumps(one(c, **kw)), flush=True)
