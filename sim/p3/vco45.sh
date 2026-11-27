#!/bin/bash
# Phase 3, step 1: the quadrature VCO ring on 45 nm 1.1 V core devices.
# Same topology as the Phase 1-2 VCO (2-stage pseudo-differential ring, cross-coupled latch,
# current-starved: always-on N0 = 4 units + band legs of 1/2/4/8 units, band-scaled common-mode
# anchor, buffered I/Q/Ib/Qb outputs). The VCTRL-to-current converter will sit in the 1.8 V
# domain; here the ring is fed an ideal unit current IU, swept, to find what current each band
# needs for Gen1 (1.25 GHz) and Gen2 (2.5 GHz) at each corner.
# Usage: bash ~/cdr_pdk_docs/go.sh vco45.sh     (output: ~/cdr_pdk_docs/out/vco45.log)
OUT=~/oshio/cdr/vco45; mkdir -p $OUT; cd $OUT
which spectre >/dev/null 2>&1 || { echo "spectre not on PATH"; exit 1; }
cat > vco45.py <<'PY'
import os, sys, glob, subprocess, json
M45 = "/home/install/FOUNDRY/analog/45nm/models/spectre/gpdk045.scs"
CORNERS = {"tt": (1.10, 27), "ss": (0.99, 85), "ff": (1.21, -40)}   # +/-10 % supply, as in Phases 1-2
P = dict(WN_INV=0.6, WP_INV=1.2, L=0.045,          # main inverters (um)
         WN_LAT=0.3, WP_LAT=0.6,                   # latch, 0.5x main
         WN_U=0.6, WP_U=1.5, LU=0.2,               # one unit current source
         WN_SW=1.2, WP_SW=2.4,                     # band switch per unit
         N0=4, CW=1.0, RCM=60.0, RMID=100.0, CB=50.0, WBN=0.3, WBP=0.6)

def fet(n, d, g, s, b, t, W, L):
    # a single device may be at most a few um wide in this kit: split wide ones into m equal
    # parallel devices (electrically the same; also how the layout would be drawn)
    m = max(1, -(-W // 4.0)) if W > 4.0 else 1
    m = int(m)
    return f"{n} ({d} {g} {s} {b}) g45{t}1svt w={W / m:g}u l={L:g}u" + (f" m={m}" if m > 1 else "")

def netlist(c, code, iu, p=None):
    p = p or P
    vdd, temp = CORNERS[c]; L = p["L"]; LU = p["LU"]; n0 = p["N0"]
    s = ["simulator lang=spectre", "global 0", "opts options redefinedparams=warning temp=%g" % temp,
         f'include "{M45}" section={c}', f"vdd (vdd 0) vsource dc={vdd}"]
    for b in range(4):
        on = (code >> b) & 1
        s += [f"vb{b} (b{b} 0) vsource dc={vdd if on else 0}", f"vbb{b} (bb{b} 0) vsource dc={0 if on else vdd}"]
    # bias: ideal unit current into a PMOS diode (vbp), copied to an NMOS diode (vbn)
    s += [f"iu (vbp 0) isource dc={iu}u", fet("mb2", "vbp", "vbp", "vdd", "vdd", "p", p["WP_U"], LU),
          fet("mb3", "vbn", "vbp", "vdd", "vdd", "p", p["WP_U"], LU), fet("mb4", "vbn", "vbn", "0", "0", "n", p["WN_U"], LU),
          f"cbp (vbp vdd) capacitor c={p['CB']}f", f"cbn (vbn 0) capacitor c={p['CB']}f"]
    st = {1: ("a2n", "a2p", "a1p", "a1n"), 2: ("a1p", "a1n", "a2p", "a2n")}
    for k, (ip, inn, op, on_) in st.items():
        h, f = f"h{k}", f"f{k}"
        s += [fet(f"mps{k}", h, "vbp", "vdd", "vdd", "p", p["WP_U"] * n0, LU), fet(f"mns{k}", f, "vbn", "0", "0", "n", p["WN_U"] * n0, LU)]
        for b in range(4):
            m = 1 << b
            s += [fet(f"mpl{k}{b}", f"hp{k}{b}", "vbp", "vdd", "vdd", "p", p["WP_U"] * m, LU),
                  fet(f"mpw{k}{b}", h, f"bb{b}", f"hp{k}{b}", "vdd", "p", p["WP_SW"] * m, L),
                  fet(f"mnl{k}{b}", f"fn{k}{b}", "vbn", "0", "0", "n", p["WN_U"] * m, LU),
                  fet(f"mnw{k}{b}", f, f"b{b}", f"fn{k}{b}", "0", "n", p["WN_SW"] * m, L)]
        s += [fet(f"mip{k}", op, ip, h, "vdd", "p", p["WP_INV"], L), fet(f"min{k}", op, ip, f, "0", "n", p["WN_INV"], L),
              fet(f"mjp{k}", on_, inn, h, "vdd", "p", p["WP_INV"], L), fet(f"mjn{k}", on_, inn, f, "0", "n", p["WN_INV"], L),
              fet(f"mlp{k}", op, on_, h, "vdd", "p", p["WP_LAT"], L), fet(f"mln{k}", op, on_, f, "0", "n", p["WN_LAT"], L),
              fet(f"mkp{k}", on_, op, h, "vdd", "p", p["WP_LAT"], L), fet(f"mkn{k}", on_, op, f, "0", "n", p["WN_LAT"], L),
              f"cw{k}p ({op} 0) capacitor c={p['CW']}f", f"cw{k}n ({on_} 0) capacitor c={p['CW']}f"]
        r = p["RCM"] * n0 / (n0 + code)
        s += [f"rc{k}p ({op} vmid) resistor r={r:.3f}k", f"rc{k}n ({on_} vmid) resistor r={r:.3f}k"]
    s += [f"rmt (vdd vmid) resistor r={2 * p['RMID']}k", f"rmb (vmid 0) resistor r={2 * p['RMID']}k", "cmid (vmid 0) capacitor c=1p"]
    for nd, o in (("a1p", "oi"), ("a1n", "oib"), ("a2p", "oq"), ("a2n", "oqb")):
        s += [fet(f"mbp{o}", o, nd, "vdd", "vdd", "p", p["WBP"], L), fet(f"mbn{o}", o, nd, "0", "0", "n", p["WBN"], L)]
    s += [f"ic a1p={vdd} a1n=0 a2p={vdd} a2n=0",
          "tr tran stop=25n maxstep=1p", "save oi oq oib vdd:p"]
    return "\n".join(s) + "\n"

def read(f):
    d, on = {}, False
    for line in open(f):
        if line.startswith("VALUE"): on = True; continue
        x = line.split()
        if on and len(x) == 2:
            d.setdefault(x[0].strip('"'), []).append(float(x[1]))
    return d

def cross(t, v, th):
    return [t[k] + (th - v[k]) * (t[k + 1] - t[k]) / (v[k + 1] - v[k]) for k in range(len(t) - 1) if v[k] < th <= v[k + 1]]

def run(c, code, iu):
    name = f"q_{c}_b{code}_i{iu:g}"
    open(name + ".scs", "w").write(netlist(c, code, iu))
    subprocess.run(["spectre", "-64", "-format", "psfascii", "-raw", name + ".raw", name + ".scs"],
                   stdout=open(name + ".log", "w"), stderr=subprocess.STDOUT)
    f = glob.glob(name + ".raw/tr.tran*")
    r = dict(corner=c, band=code, iu_uA=iu)
    if not f:
        err = [x.strip() for x in open(name + ".log") if "ERROR" in x or "rror" in x][:2]
        r["error"] = "sim failed: " + " | ".join(err); return r
    d = read(f[0]); t = d["time"]; vdd = CORNERS[c][0]
    w = [k for k in range(len(t)) if t[k] > 10e-9]; t = [t[k] for k in w]
    ci, cq, cb = (cross(t, [d[s][k] for k in w], vdd / 2) for s in ("oi", "oq", "oib"))
    if len(ci) < 4: r["osc"] = False; return r
    T = (ci[-1] - ci[0]) / (len(ci) - 1)
    ph = ((cq[1] - ci[1]) / T * 360) % 360 if len(cq) > 2 else None
    fall = [t[k] for k in range(len(t) - 1) if d["oi"][w[k]] >= vdd / 2 > d["oi"][w[k + 1]]]
    duty = ((min(x for x in fall if x > ci[1]) - ci[1]) / T * 100) if any(x > ci[1] for x in fall) else None
    i = [abs(d["vdd:p"][k]) for k in w]
    pw = sum(i[k] * (t[k + 1] - t[k]) for k in range(len(t) - 1)) / (t[-1] - t[0]) * vdd
    r.update(osc=True, f_MHz=round(1e-6 / T, 1), iq_deg=round(ph, 1) if ph is not None else None,
             duty=round(duty, 1) if duty else None, P_uW=round(pw * 1e6, 1))
    return r

# Round 5: full coverage with the round-4 choice: 4x inverters (latch 0.5x), CW 3 fF, RCM 120 kohm.
# For each corner: which band reaches Gen1 (1250 MHz) and Gen2 (2500 MHz) with clean quadrature
# (I/Q within 5 deg of 90), and at what unit current -> the range the VCTRL-to-current converter
# must deliver.
P.update(CW=3.0, RCM=120.0, WP_INV=4.8, WN_INV=2.4, WP_LAT=2.4, WN_LAT=1.2)
IUS = (2, 4, 6, 8, 10, 12, 14, 16); BANDS = (0, 2, 4, 6, 8, 10, 12, 15)
res = []
for c in ("tt", "ss", "ff"):
    for code in BANDS:
        for iu in IUS:
            r = run(c, code, iu); res.append(r); print(json.dumps(r), flush=True)
json.dump(res, open("vco45_sweep5.json", "w"), indent=1)
ok = lambda r: r.get("osc") and r.get("iq_deg") is not None and abs(r["iq_deg"] - 270) <= 5
print("== f (MHz) by band and unit current; * = no clean quadrature, -- = no oscillation ==")
for c in ("tt", "ss", "ff"):
    print(c, "  IU(uA):", "  ".join(f"{x:>6g}" for x in IUS))
    for code in BANDS:
        row = [next(r for r in res if r["corner"] == c and r["band"] == code and r["iu_uA"] == x) for x in IUS]
        print(f"   band {code:2d}     ", "  ".join((f"{r['f_MHz']:.0f}" + (" " if ok(r) else "*") if r.get("osc") else "--").rjust(6) for r in row))
def at(c, code, f0):
    pts = [(r["iu_uA"], r["f_MHz"]) for r in res if r["corner"] == c and r["band"] == code and ok(r)]
    pts.sort()
    for (i1, f1), (i2, f2) in zip(pts, pts[1:]):
        if f1 <= f0 <= f2: return i1 + (f0 - f1) * (i2 - i1) / (f2 - f1)
    return None
print("== unit current (uA) needed to hit the target, per band (clean quadrature only) ==")
for f0, nm in ((1250, "Gen1"), (2500, "Gen2")):
    for c in ("tt", "ss", "ff"):
        cells = []
        for code in BANDS:
            x = at(c, code, f0); cells.append(f"b{code}:{x:.1f}" if x else f"b{code}: -")
        print(f"{nm} {c}: ", "  ".join(cells))
PY
python3 vco45.py
