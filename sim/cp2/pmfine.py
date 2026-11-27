"""Finer look around the pmtune optimum (CPB 40 pF): RZ x CVR, worst PM over ss/ff x 0.6/1.2 V."""
import json, os
import cp2, loopgain
cp2.SZ["TAIL"] = 10; cp2.SZ["CPB"] = 40
res = []
for rz, cvr in [(15,2),(20,2),(25,2),(35,2),(40,2),(10,1),(20,1),(10,0.75),(15,0.5),(5,0.5)]:
    cp2.SZ.update(RZ=rz, CVR=cvr); r = dict(RZ=rz, CVR=cvr)
    for icp in (1.25, 5.25):
        cp2.ICP = icp * 1e-6
        pms = [loopgain.lg((c, vc)) for c in ("ss", "ff", "tt") for vc in (0.6, 1.2)]
        r[f"pm_{icp}"] = round(min(p["pm_deg"] or 0 for p in pms), 1)
    print(json.dumps(r), flush=True); res.append(r)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pmfine.json"), "w"), indent=1)
