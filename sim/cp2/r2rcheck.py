"""Phase 2: do the pump amplifiers need rail-to-rail inputs? With the final settings
(10 uA tail, RZ 20 kohm) check the replica tracking during the fastest real VCTRL ramp
(0.1 V/us, FLL acquisition) and small steps, and the pulse charge, per corner and current.
usage: python3 r2rcheck.py -> r2rcheck.json"""
import json, os
import cp2
cp2.SZ.update(TAIL=10, RZ=20)
res = []
for icp in (1.25, 5.25):
    cp2.ICP = icp * 1e-6
    for c in ("ss", "tt", "ff"):
        s = cp2.settle(c); q = cp2.tran_charge(c)
        r = dict(icp_uA=icp, settle=s, charge={k: q[k] for k in ("up_over_ideal", "dn_over_ideal", "up_dn_mismatch_pct", "leak_nA")})
        print(json.dumps(r), flush=True); res.append(r)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "r2rcheck.json"), "w"), indent=1)
