"""Rev D candidates: less fixed bias current, more VCTRL-controlled current (wider fine range)."""
import sys, json
from multiprocessing import Pool
import vco_quad as V
CAND = {"d1": dict(IFIX=15.5, RDEG=42.0), "d2": dict(IFIX=16.5, RDEG=46.0)}
PTS = [("ff", 0.6, 0), ("ss", 1.2, 15), ("ss", 1.2, 0), ("ss", 0.6, 1), ("tt", 0.6, 0), ("ff", 1.2, 15)]
def one(a):
    tag, (c, vc, b) = a
    V.P = dict(V.PC, **CAND[tag]); V.REV = "C" + tag
    r = V.point((c, vc, b)); r["tag"] = tag
    print(tag, c, b, vc, r.get("osc"), round(r.get("f_MHz", 0)), round(r.get("phase_Q_deg", 0), 1), round(r.get("P_uW", 0)), flush=True)
    return r
if __name__ == "__main__":
    tags = sys.argv[1].split(",")
    with Pool(2) as p: p.map(one, [(t, x) for t in tags for x in PTS], chunksize=1)
