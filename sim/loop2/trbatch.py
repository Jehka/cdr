"""Full-transistor tracking loop, final phase-2 settings (fast PD, band-scaled tracking
current 1.25 uA x (4+band)/4, R1 6.25k, C1 52p, C2 0.1p), near-lock starts.
VCTRL presets from vc0find.py (settled transistor-VCO frequency)."""
import json, sys
from multiprocessing import Pool
import trloop, tr_analyse
import os
G = dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.1, iband=1)
if os.environ.get("LP"):    # dual path: proportional legs in the VCO, no proportional resistor
    G.update(lp=float(os.environ["LP"]), r1=0.01)
# VCTRL presets with the dual-path legs at LP = 4 um (idle leg adds ~0.3-2 % frequency;
# propcal.py idle frequencies and the per-band K_VCO)
VC0_DP = {"g1tt": 0.840, "g1ff": 0.775, "g2ss": 0.987}
if os.environ.get("LP") == "8":     # half the leg current: halfway back to the single-path presets
    VC0_DP = {"g1tt": 0.851, "g1ff": 0.791, "g2ss": 1.003, "g1ss": 1.096, "g2tt": 1.105, "g2ff": 1.074}
CASES = {"g1tt": dict(corner="tt", band=0, vc0=0.862, gen2=0), "g1ss": dict(corner="ss", band=0, vc0=1.103, gen2=0),
         "g1ff": dict(corner="ff", band=0, vc0=0.807, gen2=0), "g2tt": dict(corner="tt", band=4, vc0=1.111, gen2=1),
         "g2ss": dict(corner="ss", band=13, vc0=1.02, gen2=1),
         "g2ff": dict(corner="ff", band=3, vc0=1.083, gen2=1)}
# rev E (bias generator) with LP = 8 um legs: settled single-path VCTRL for the data rate
# (vc0find_revE.jsonl, interpolated) minus 0.011 V for the idle legs; Gen2 bands as the
# RTL regression picks them with the rev E table (SS 12, FF 5)
VC0_E = {"g1tt": (0, 0.888), "g1ss": (0, 0.887), "g1ff": (0, 1.083),
         "g2tt": (4, 1.139), "g2ss": (12, 0.941), "g2ff": (5, 1.008)}
def one(tag):
    kw = dict(CASES[tag]); kw.update(G)
    if "lp" in G and tag in VC0_DP: kw["vc0"] = VC0_DP[tag]
    if os.environ.get("VCO_REV") == "E" and "lp" in G: kw["band"], kw["vc0"] = VC0_E[tag]
    if os.environ.get("VC0"): kw["vc0"] = float(os.environ["VC0"])   # explicit preset (e.g. rev E)
    if os.environ.get("RZ"): kw["rz"] = float(os.environ["RZ"])     # pump replica-loop zero resistor (kohm)
    rev = os.environ.get("VCO_REV", "D")
    name = f"trf_{tag}" + (f"_dp{G['lp']:g}" if "lp" in G else "") + ("" if rev == "D" else f"_rev{rev}") + (f"_rz{kw['rz']:g}" if "rz" in kw else "")
    trloop.run(name, T="6u", **kw)
    r = tr_analyse.run(name, (200e-12 if kw["gen2"] else 400e-12) / 1.0003, t_skip=1e-6); r.update(kw, tag=tag)
    w = r.pop("windows")
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    tags = sys.argv[1].split(",")
    # one at a time: two co-simulated transistor loops in parallel run ~15x slower
    # (300 ns: 39 s alone, >9 min as a pair) on this 2-core machine
    res = [one(t) for t in tags]
    json.dump(res, open(f"trbatch_{'_'.join(tags)}{os.environ.get('TAG', '')}.json", "w"), indent=1)
