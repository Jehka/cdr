"""Baseline for r2rcheck.py: same checks with the Phase 1 pump bias (25x mirror tail, RZ 10 kohm)."""
import json, os
import cp2
res = []
for icp in (1.25, 5.25):
    cp2.ICP = icp * 1e-6
    for c in ("ss", "tt"):
        s = cp2.settle(c); q = cp2.tran_charge(c)
        r = dict(icp_uA=icp, settle=s, charge={k: q[k] for k in ("up_over_ideal", "dn_over_ideal", "up_dn_mismatch_pct", "leak_nA")})
        print(json.dumps(r), flush=True); res.append(r)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "r2rbase.json"), "w"), indent=1)
