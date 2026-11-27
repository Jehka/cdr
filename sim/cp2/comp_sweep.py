import itertools, json, sys
from multiprocessing import Pool
import cp2, loopgain
def job(a):
    cpb, rz, cvr, corner, vc = a
    cp2.SZ.update(CPB=cpb, RZ=rz, CVR=cvr)
    r = loopgain.lg((corner, vc)); r.update(CPB=cpb, RZ=rz, CVR=cvr); return r
G = [(cpb, rz, cvr) for cpb in (40, 60) for rz in (7.5, 10, 15) for cvr in (2, 3)]
jobs = [g + (c, v) for g in G for c in ("tt", "ss", "ff") for v in (0.6, 0.9, 1.2)]
with Pool(2) as p: R = p.map(job, jobs)
json.dump(R, open("comp_sweep2.json", "w"), indent=1)
for g in G:
    rr = [r for r in R if (r["CPB"], r["RZ"], r["CVR"]) == g]
    pms = [r["pm_deg"] if r["pm_deg"] is not None else -99 for r in rr]
    fcs = [r["fc_MHz"] or 0 for r in rr]
    print(g, "PM min %.0f" % min(pms), "fc %.2f-%.1f MHz" % (min(fcs), max(fcs)))
