"""Tracking-mode loop gains: pump current once tracking (itrk) vs loop filter R1/C1. Gen1 TT, 25 us."""
import json, sys
from multiprocessing import Pool
import loop, analyse
CASES = {"A": dict(itrk=5.0, r1=6.25, c1=52.0), "B": dict(itrk=1.25, r1=12.5, c1=52.0),
         "C": dict(itrk=1.25, r1=6.25, c1=52.0), "D": dict(itrk=1.25, r1=25.0, c1=52.0),
         "E": dict(itrk=2.5, r1=12.5, c1=52.0), "F": dict(itrk=1.25, r1=12.5, c1=104.0),
         "G": dict(itrk=0.625, r1=12.5, c1=52.0), "H": dict(itrk=0.625, r1=25.0, c1=52.0),
         # C2 = 0.47 pF (the phase-1 loop-filter design value; 5.6 pF above came from the
         # charge-pump test bench). R1*C2 sets the bang-bang limit cycle: 35 ns -> 15 MHz dither.
         "A2": dict(itrk=5.0, r1=6.25, c1=52.0, c2=0.47), "C2": dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.47),
         "C3": dict(itrk=1.25, r1=6.25, c1=52.0, c2=1.0), "G2": dict(itrk=0.625, r1=12.5, c1=52.0, c2=0.47),
         "C4": dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.1), "C5": dict(itrk=1.25, r1=6.25, c1=52.0, c2=0.02)}
UI = 400e-12 / 1.0003
def one(tag):
    name = f"gs_{tag}"
    loop.run(name, T="25u", corner="tt", gen2=0, ppm=300.0, **CASES[tag])
    r = analyse.analyse(name, UI); r.update(CASES[tag]); r["tag"] = tag
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
    return r
if __name__ == "__main__":
    tags = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CASES)
    with Pool(2) as p: res = p.map(one, tags)
    json.dump(res, open(f"gainsweep_{'_'.join(tags)}.json", "w"), indent=1)
