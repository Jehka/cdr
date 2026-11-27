"""Phase 2: charge-pump amplifier bias. The OTA tails were a 25x mirror of ICP; give them a
fixed tail current instead and re-check DC matching, replica-loop phase margin and power,
at the tracking (1.25 uA) and acquisition (5 uA) pump currents, and at 5.25 uA (Gen2 SS band 13).

usage: python3 cptail.py   -> cptail.json"""
import json, os, re
import numpy as np
import cp2, loopgain

HERE = os.path.dirname(os.path.abspath(__file__))

def idle_power(corner):
    H, vdd = cp2.header(corner)
    L = H + cp2.pump() + [f"Vup up 0 0", f"Vupb upb 0 {vdd}", "Vdn dn 0 0", f"Vdnb dnb 0 {vdd}", "Vout out 0 0.9"]
    d, log = cp2.run(f"pw_{corner}", "\n".join(L), "op\nprint -i(vdd)")
    m = re.search(r"-i\(vdd\)\s*=\s*([-\d.eE+]+)", log)
    return float(m.group(1)) * vdd * 1e6 if m else None

def case(tail, icp):
    cp2.ICP = icp * 1e-6
    if tail: cp2.SZ["TAIL"] = tail
    else: cp2.SZ.pop("TAIL", None)
    out = dict(tail_uA=tail, icp_uA=icp, corners={})
    for c in ("tt", "ss", "ff"):
        dc = cp2.dc_corner(c)
        pms = [loopgain.lg((c, vc)) for vc in (0.6, 0.9, 1.2)]
        out["corners"][c] = dict(mis_worst_pct=round(dc["mis_worst_pct"], 3), i_mid_uA=round(dc["iup_uA_mid"], 3),
                                 pm_min_deg=round(min(p["pm_deg"] for p in pms if p["pm_deg"] is not None), 1),
                                 fc_MHz=[round(p["fc_MHz"], 2) if p["fc_MHz"] else None for p in pms],
                                 P_idle_uW=round(idle_power(c), 1))
    print(json.dumps(out), flush=True)
    return out

if __name__ == "__main__":
    res = [case(t, i) for i in (1.25, 5.25) for t in (None, 10, 20, 40)]
    json.dump(res, open(os.path.join(HERE, "cptail.json"), "w"), indent=1)
