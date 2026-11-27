"""Rev B sweep (V-to-I bias): bands 0,3,7,11,15 x VCTRL 0.6/0.9/1.2 x 3 corners."""
import csv, os
from multiprocessing import Pool
from vco_quad import point, CORNERS
HERE = os.path.dirname(os.path.abspath(__file__))
if __name__ == "__main__":
    jobs = [(c, vc, b) for c in CORNERS for b in (0, 3, 7, 11, 15) for vc in (0.6, 0.9, 1.2)]
    with Pool(2) as p:
        res = p.map(point, jobs, chunksize=1)
    keys = ["corner", "band", "vctrl", "osc", "f_MHz", "phase_Q_deg", "duty_I_pct", "swing_V", "P_uW", "I_bias_uA", "I_ring_uA", "I_buf_uA"]
    with open(os.path.join(HERE, "vco_quadB_sweep.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader()
        for r in sorted(res, key=lambda r: (r["corner"], r["band"], r["vctrl"])):
            w.writerow({k: (round(float(v), 3) if isinstance(v, float) else v) for k, v in r.items()})
        for r in sorted(res, key=lambda r: (r["corner"], r["band"], r["vctrl"])):
            print(r["corner"], r["band"], r["vctrl"], r.get("osc"), round(float(r.get("f_MHz", 0) or 0)), round(float(r.get("phase_Q_deg", 0) or 0), 1), round(float(r.get("duty_I_pct", 0) or 0), 1), round(float(r.get("P_uW", 0) or 0)))
