"""VCO coverage at the critical points with the constant-gm bias generator (rev E) vs the
ideal I_FIX (rev D table). Same 16 ns method as the rev D sweep."""
import json, csv
import vco_quad as V
BG = dict(RS=2.0, K=4, RATIO=2.06)
PTS = [("ff", 0.6, 0), ("ff", 1.2, 0), ("ss", 1.2, 15), ("ss", 0.6, 15), ("ss", 1.2, 0), ("ss", 0.6, 1), ("tt", 0.6, 0), ("tt", 1.2, 15)]
ref = {(r["corner"], int(r["band"]), float(r["vctrl"])): float(r["f_MHz"]) for r in csv.DictReader(open("vco_quadD_sweep.csv"))}
V.P = dict(V.PD, BIASGEN=BG); V.REV = "E"
for c, vc, b in PTS:
    r = V.point((c, vc, b))
    print(json.dumps(dict(corner=c, band=b, vctrl=vc, f_revE=round(r.get("f_MHz", 0)), f_revD=round(ref[(c, b, vc)]),
                          osc=r.get("osc"), phase=round(r.get("phase_Q_deg", 0), 1), P_uW=round(r.get("P_uW", 0)))), flush=True)
