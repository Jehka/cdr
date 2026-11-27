"""Jitter transfer, macromodel loop (VCO from the transistor-level table, real Verilog digital core),
Gen1/Gen2 TT. Lock clean, then a small sinusoidal jitter (0.1 UI) on the data from 12 us; fit the
recovered-clock phase at the SJ frequency over 12.5-22 us and compare with the input jitter.
|H| = output jitter / input jitter. A bang-bang loop is amplitude dependent: this is at 0.1 UI pp/2.
usage: python3 jtf.py <gen2 0|1> f1,f2,...   ->  jtf_g<1|2>.json"""
import json, os, sys
import numpy as np
from multiprocessing import Pool
import loop, analyse
G = dict(itrk=1.25, r1=0.01, c1=52.0, c2=0.1, iband=1, kp=0.004)
A = float(os.environ.get("SJ_A", "0.1"))
def one(f, gen2):
    name = f"jtf_g{2 if gen2 else 1}_a{A:g}_{f:g}"
    ui = (200e-12 if gen2 else 400e-12) / 1.0003
    loop.run(name, T="22u", corner="tt", gen2=gen2, ppm=300.0, sj_ui=A, sj_f=f, sj_t0=12e-6, **G)
    d = os.path.join(loop.RUNS, name); a = np.loadtxt(os.path.join(d, f"{name}_a.txt"))
    t, th = a[:, 0], a[:, 2]
    r = analyse.analyse(name, ui, A, f, 12e-6)
    t0, t1 = 12.5e-6, t[-1]
    k = np.arange(np.ceil(t0 / ui), np.floor(t1 / ui)); tk = k * ui
    x = A * np.sin(2 * np.pi * f * (tk - 12e-6))                       # input jitter, UI (edge advance)
    tk = tk - x * ui
    e = np.interp(tk, t, th); e = 2 * (((e - 0.25 + 0.25) % 0.5) - 0.25)   # clock phase vs data edge, UI
    M = np.column_stack([np.sin(2 * np.pi * f * (tk - 12e-6)), np.cos(2 * np.pi * f * (tk - 12e-6)), np.ones_like(tk)])
    c, *_ = np.linalg.lstsq(M, e, rcond=None)
    E = complex(c[0], c[1])                                            # error phasor, relative to the input sine
    H1, H2 = abs(1 + E / A), abs(1 - E / A)                            # output = input +/- error (sign convention)
    os.remove(os.path.join(d, f"{name}_a.txt"))
    out = dict(f_MHz=f / 1e6, gen=2 if gen2 else 1, sj_UI=A, err_amp_UI=abs(E), H_plus=H1, H_minus=H2,
               errors=r["errors"], locked_end=r["locked_end"], unlocks=r["unlocks"])
    print(json.dumps(out), flush=True); return out
if __name__ == "__main__":
    gen2 = int(sys.argv[1]); fs = [float(x) for x in sys.argv[2].split(",")]
    with Pool(2) as p: res = p.starmap(one, [(f, gen2) for f in fs])
    json.dump(res, open(f"jtf_g{2 if gen2 else 1}_a{A:g}.json", "w"), indent=1)
