"""Rev C sweep (rev B + band-scaled CM anchor): all 16 bands at VCTRL 0.6 and 1.2 V,
plus 0.9 V on bands 0, 7, 15, at 3 corners. Writes vco_quad{REV}_sweep.csv; CORNERS env (e.g. "ss,tt") runs a subset into a part file."""
import csv, os
from multiprocessing import Pool
from vco_quad import point, CORNERS, REV
HERE = os.path.dirname(os.path.abspath(__file__))
if __name__ == "__main__":
    jobs = [(c, vc, b) for c in (os.environ['CORNERS'].split(',') if os.environ.get('CORNERS') else CORNERS) for b in range(16) for vc in ((0.6, 0.9, 1.2) if b in (0, 7, 15) else (0.6, 1.2))]
    with Pool(2) as p:
        res = p.map(point, jobs, chunksize=1)
    keys = ["corner", "band", "vctrl", "osc", "f_MHz", "phase_Q_deg", "duty_I_pct", "swing_V", "P_uW", "I_bias_uA", "I_ring_uA", "I_buf_uA"]
    res = sorted(res, key=lambda r: (r["corner"], r["band"], r["vctrl"]))
    with open(os.path.join(HERE, f"vco_quad{REV}_sweep" + (f"_{os.environ['CORNERS'].replace(',', '')}" if os.environ.get("CORNERS") else "") + ".csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader()
        for r in res:
            w.writerow({k: (round(float(v), 3) if isinstance(v, float) else v) for k, v in r.items()})
    for r in res:
        print(r["corner"], r["band"], r["vctrl"], r.get("osc"), round(float(r.get("f_MHz", 0) or 0)), round(float(r.get("phase_Q_deg", 0) or 0), 1), round(float(r.get("duty_I_pct", 0) or 0), 1), round(float(r.get("P_uW", 0) or 0)))
