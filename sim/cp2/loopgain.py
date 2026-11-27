"""Replica-loop gain and phase margin (AC). The loop is opened at A2's (+) input,
which is a gate, so opening it there loads nothing: A2+ connects to VR through
a 1 GH inductor (DC closed, AC open) and the AC test signal enters through a 1 F cap.
Loop gain T = -v(vr)/v(a2in)."""
import os, sys, json, itertools
from multiprocessing import Pool
import numpy as np
import cp2
from cp2 import pump, header, run, read_raw, RUNS

def lg(args):
    corner, vc = args
    H, vdd = header(corner)
    body = "\n".join(pump()).replace("ota_marker", "")
    L = H + pump() + [f"Vup up 0 {vdd}", "Vupb upb 0 0", "Vdn dn 0 0", f"Vdnb dnb 0 {vdd}", f"Vout out 0 {vc}"]
    net = "\n".join(L)
    # A2's (+) input is the gate of XA21, written as '... x2 vr t2 ...': reroute it to node a2in
    net = net.replace("XA21 x2 vr t2", "XA21 x2 a2in t2")
    net += "\nLbrk vr a2in 1G\nCinj a2in inj 1\nVinj inj 0 dc 0 ac 1"
    name = f"lg_{corner}_{vc:.2f}_c{cp2.SZ['CPB']}_r{cp2.SZ['RZ']}_v{cp2.SZ['CVR']}"
    d, log = run(name, net, "ac dec 40 1k 1G\nlet T = -v(vr)/v(a2in)\nlet Tdb = db(T)\nlet Tph = cph(T)*180/pi\n"
                 "meas ac dc0 find Tdb at=1k\nmeas ac fc when Tdb=0 fall=1\nmeas ac phc find Tph when Tdb=0 fall=1\n"
                 f"write {name}.raw Tdb Tph")
    g = lambda k: (float(m.group(1)) if (m := __import__("re").search(rf"^{k}\s*=\s*([-\d.eE+]+)", log, __import__("re").M)) else None)
    fc, phc = g("fc"), g("phc")
    return dict(corner=corner, vctrl=vc, dc_gain_dB=g("dc0"), fc_MHz=fc / 1e6 if fc else None, pm_deg=180 + phc if phc is not None else None)

if __name__ == "__main__":
    with Pool(2) as p:
        R = p.map(lg, list(itertools.product(("tt", "ss", "ff"), (0.6, 0.9, 1.2))))
    for r in R: print(r)
    json.dump(R, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "loopgain.json"), "w"), indent=1)
