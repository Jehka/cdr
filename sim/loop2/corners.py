"""Phase 2 macromodel closed loop with the chosen tracking gains, Gen1/Gen2 x SS/TT/FF.
Gains: 5 uA pump during acquisition, 1.25 uA once tracking; R1 6.25k, C1 52p, C2 0.1p."""
import json, sys
from multiprocessing import Pool
import loop, analyse
G = dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.1)
def one(a):
    corner, gen2 = a
    name = f"cl_{corner}_g{2 if gen2 else 1}"
    ui = (200e-12 if gen2 else 400e-12) / 1.0003
    loop.run(name, T="25u", corner=corner, gen2=gen2, ppm=300.0, **G)
    r = analyse.analyse(name, ui); r.update(G, corner=corner, gen=2 if gen2 else 1)
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    jobs = [(c, g) for g in (0, 1) for c in ("tt", "ss", "ff")]
    with Pool(2) as p: res = p.map(one, jobs)
    json.dump(res, open("corners.json", "w"), indent=1)
