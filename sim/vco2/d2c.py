"""Phase 2: differential-to-CMOS converter on the rev D VCO. Measures duty, I/Q phase,
frequency and power at the Gen1 / Gen2 operating points of each corner (band and VCTRL
from band_summary_vco_quadD_sweep.json), against the plain-inverter buffers."""
import json, os, sys
from multiprocessing import Pool
import vco_quad as V

HERE = os.path.dirname(os.path.abspath(__file__))
OP = json.load(open(os.path.join(HERE, "band_summary_vco_quadD_sweep.json")))["corners"]
D2C = dict(CC=10.0, RF=40.0, WP1=0.84, WN1=0.42, WP2=1.68, WN2=0.84, WPK=0.42, WNK=0.42, CL=5.0)

def one(a):
    tag, cfg, corner, gen = a
    o = OP[corner]["operating_point"][gen]
    V.P = dict(V.PD, D2C=cfg) if cfg else dict(V.PD); V.REV = f"D2c{tag}" if cfg else "Dref"
    r = V.point((corner, round(o["vctrl"], 2), o["band"]))
    r.update(tag=tag, gen=gen)
    print(tag, corner, gen, o["band"], round(o["vctrl"], 2), r.get("osc"), round(r.get("f_MHz", 0)),
          "ph", round(r.get("phase_Q_deg", 0), 1), "phIb", round(r.get("phase_Ib_deg", 0), 1),
          "duty", round(r.get("duty_I_pct", 0), 1), "P", round(r.get("P_uW", 0)), "Ibuf", round(r.get("I_buf_uA", 0)), flush=True)
    return r

if __name__ == "__main__":
    XC = lambda k: dict(MODE="xc", WP2=4.0, WN2=2.0, WPK=2.0 * k, WNK=1.0 * k, CL=5.0)
    cfgs = {"ref": None, "a": D2C, "b05": XC(0.5), "b1": XC(1.0), "b2": XC(2.0)}
    tags = sys.argv[1].split(",") if len(sys.argv) > 1 else ["ref", "a"]
    jobs = [(t, cfgs[t], c, g) for t in tags for c in ("ss", "tt", "ff") for g in ("Gen1", "Gen2")]
    with Pool(int(os.environ.get('NP', '1'))) as p: res = p.map(one, jobs, chunksize=1)
    json.dump(res, open(os.path.join(HERE, f"d2c_{'_'.join(tags)}.json"), "w"), indent=1, default=float)
