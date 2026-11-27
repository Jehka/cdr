"""Gen2 fixes: (a) SS needs more loop gain (lowest K_VCO); (b) TT/FF dither runs too long."""
import json, sys
from multiprocessing import Pool
import loop, analyse
CASES = {"ss_i5": dict(corner="ss", itrk=5.0, r1=6.25, c1=52.0, c2=0.1),
         "ss_i25": dict(corner="ss", itrk=2.5, r1=6.25, c1=52.0, c2=0.1),
         "tt_c02": dict(corner="tt", itrk=1.25, r1=6.25, c1=52.0, c2=0.02),
         "tt_r3": dict(corner="tt", itrk=1.25, r1=3.0, c1=52.0, c2=0.1)}
def one(tag):
    kw = dict(CASES[tag]); name = f"g2_{tag}"
    loop.run(name, T="25u", gen2=1, ppm=300.0, **kw)
    r = analyse.analyse(name, 200e-12 / 1.0003); r.update(kw); r["tag"] = tag
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    tags = sys.argv[1].split(",")
    with Pool(2) as p: res = p.map(one, tags)
    json.dump(res, open(f"g2fix_{'_'.join(tags)}.json", "w"), indent=1)
