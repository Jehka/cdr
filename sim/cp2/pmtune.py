"""Phase 2: replica-loop phase margin at the 1.25 uA tracking current (was 35-39 deg).
Sweep the compensation (CPB, RZ, CVR) with the fixed 10 uA amplifier tail; check the 5.25 uA
case keeps its margin. usage: python3 pmtune.py -> pmtune.json"""
import json, os, itertools
import cp2, loopgain
cp2.SZ["TAIL"] = 10
res = []
for cpb, rz, cvr in itertools.product((40, 80), (10, 30, 60), (2, 0.5)):
    cp2.SZ.update(CPB=cpb, RZ=rz, CVR=cvr)
    r = dict(CPB=cpb, RZ=rz, CVR=cvr)
    for icp in (1.25, 5.25):
        cp2.ICP = icp * 1e-6
        pms = [loopgain.lg((c, vc)) for c in ("ss", "ff") for vc in (0.6, 1.2)]
        r[f"pm_{icp}"] = round(min(p["pm_deg"] or 0 for p in pms), 1)
        r[f"fc_{icp}"] = round(min(p["fc_MHz"] or 0 for p in pms), 2)
    print(json.dumps(r), flush=True); res.append(r)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pmtune.json"), "w"), indent=1)
