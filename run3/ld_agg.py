"""Aggregate a detector-comparison csv by scenario (see tb/compare_ld.sh)."""
import csv, json, sys
def agg(rows):
    bad = sum(int(r['bad']) for r in rows); good = sum(int(r['windows']) - int(r['bad']) for r in rows)
    o = {'cases': len(rows), 'bad': bad, 'good': good}
    for d in ('new', 'slip', 'vb'):
        o[d + '_fl_pct'] = round(100 * sum(int(r[d + '_fl']) for r in rows) / bad, 1) if bad else None
        o[d + '_ml_pct'] = round(100 * sum(int(r[d + '_ml']) for r in rows) / good, 1) if good else None
    return o
def groups(R):
    off = lambda r: abs(float(r['case'].split('_')[1])) if r['group'] == 'offset' else 0
    return {'clean + in-spec': [r for r in R if r['group'] == 'clean'],
            'offset 0.5-1 %': [r for r in R if r['group'] == 'offset' and off(r) <= 10000],
            'offset 1.2 %': [r for r in R if r['group'] == 'offset' and off(r) == 12000],
            'offset 1.5-2 %': [r for r in R if r['group'] == 'offset' and 15000 <= off(r) <= 20000],
            'offset 2.5-3 %': [r for r in R if r['group'] == 'offset' and off(r) >= 25000],
            'SJ 100 kHz': [r for r in R if r['case'].endswith('_1e5')],
            'SJ 1 MHz': [r for r in R if r['case'].endswith('_1e6')],
            'SJ 3 MHz': [r for r in R if r['case'].endswith('_3e6')],
            'RJ 10-30 ps': [r for r in R if r['case'].startswith('rj')]}
if __name__ == "__main__":
    out = {}
    for f in sys.argv[1:]:
        R = list(csv.DictReader(open(f)))
        out[f] = {k: agg(v) for k, v in groups(R).items()}
    for k in out[sys.argv[1]]:
        print(f"{k:16s}", " | ".join(f"{f.split('_')[-1][:-4]:>8s}: slip fl {out[f][k]['slip_fl_pct']}% ml {out[f][k]['slip_ml_pct']}%" for f in sys.argv[1:]),
              f"| vb fl {out[sys.argv[1]][k]['vb_fl_pct']}% ml {out[sys.argv[1]][k]['vb_ml_pct']}%")
    json.dump(out, open("ld_summary_runth.json", "w"), indent=1)
