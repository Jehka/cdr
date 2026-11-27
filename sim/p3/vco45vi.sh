#!/bin/bash
# Phase 3, step 2: the 45 nm VCO (round-5 sizing) with its VCTRL-to-current converter in the 1.8 V domain.
# Same topology as the Phase 1-2 VCO (2-stage pseudo-differential ring, cross-coupled latch,
# current-starved: always-on N0 = 4 units + band legs of 1/2/4/8 units, band-scaled common-mode
# anchor, buffered I/Q/Ib/Qb outputs). The VCTRL-to-current converter will sit in the 1.8 V
# domain; here the ring is fed an ideal unit current IU, swept, to find what current each band
# needs for Gen1 (1.25 GHz) and Gen2 (2.5 GHz) at each corner.
# Usage: bash ~/cdr_pdk_docs/go.sh vco45vi.sh   (output: ~/cdr_pdk_docs/out/vco45vi.log)
OUT=~/oshio/cdr/vco45; mkdir -p $OUT; cd $OUT
which spectre >/dev/null 2>&1 || { echo "spectre not on PATH"; exit 1; }
cat > vco45.py <<'PY'
import os, sys, glob, subprocess, json
M45 = "/home/install/FOUNDRY/analog/45nm/models/spectre/gpdk045.scs"
CORNERS = {"tt": (1.10, 27), "ss": (0.99, 85), "ff": (1.21, -40)}   # +/-10 % supply, as in Phases 1-2
V18 = {"tt": 1.80, "ss": 1.62, "ff": 1.98}                           # 1.8 V domain, same +/-10 %
# VCTRL-to-current converter, 1.8 V devices (L >= 0.28 um): IU = IFIX + (VCTRL - VGS)/RDEG, through a
# 1.8 V PMOS mirror that pushes IU into the core NMOS diode (vbn) of the 1.1 V VCO.
VI = dict(WN=4.0, LN=1.0, RDEG=60.0, IFIX=3.0, WP=4.0, LP=1.0)
# round 2 of the converter: run 1 (RDEG 60k, IFIX 3u) gave IU 6-14 uA over 0.6-1.2 V, KVCO 1.5-4 GHz/V,
# far steeper than the Phase 1-2 VCO. Halve the slope and raise the offset, and let the band
# search pick the band: IU = IFIX + (VCTRL - VGS)/RDEG with RDEG 120k, IFIX 6u.
VI.update(RDEG=120.0, IFIX=6.0)
P = dict(WN_INV=2.4, WP_INV=4.8, L=0.045,          # main inverters (um): round-5 choice, 4x first guess
         WN_LAT=1.2, WP_LAT=2.4,                   # latch, 0.5x main
         WN_U=0.6, WP_U=1.5, LU=0.2,               # one unit current source
         WN_SW=1.2, WP_SW=2.4,                     # band switch per unit
         N0=4, CW=3.0, RCM=120.0, RMID=100.0, CB=50.0, WBN=0.3, WBP=0.6)

def fet(n, d, g, s, b, t, W, L):
    # a single device may be at most a few um wide in this kit: split wide ones into m equal
    # parallel devices (electrically the same; also how the layout would be drawn)
    m = max(1, -(-W // 4.0)) if W > 4.0 else 1
    m = int(m)
    return f"{n} ({d} {g} {s} {b}) g45{t}1svt w={W / m:g}u l={L:g}u" + (f" m={m}" if m > 1 else "")

def vi_lines(c, vctrl, v=None):
    v = v or VI
    return [f"vdd18 (vdd18 0) vsource dc={V18[c]}", f"vctl (vctrl 0) vsource dc={vctrl}",
            f"mvn (vpv vctrl vs 0) g45n2svt w={v['WN']:g}u l={v['LN']:g}u",
            f"rdeg (vs 0) resistor r={v['RDEG']:g}k",
            f"ifix (vpv 0) isource dc={v['IFIX']:g}u",
            f"mvpd (vpv vpv vdd18 vdd18) g45p2svt w={v['WP']:g}u l={v['LP']:g}u",
            f"mvpo (vbn vpv vdd18 vdd18) g45p2svt w={v['WP']:g}u l={v['LP']:g}u"]

def bias_lines(c, iu, vctrl, p):
    LU = p["LU"]
    # unit current into the core NMOS diode (vbn); a core NMOS copies it into the PMOS diode (vbp)
    src = vi_lines(c, vctrl) if vctrl is not None else [f"iu (vdd vbn) isource dc={iu}u"]
    return src + [fet("mb4", "vbn", "vbn", "0", "0", "n", p["WN_U"], LU),
                  fet("mb3", "vbp", "vbn", "0", "0", "n", p["WN_U"], LU),
                  fet("mb2", "vbp", "vbp", "vdd", "vdd", "p", p["WP_U"], LU)]

def netlist(c, code, iu, p=None, vctrl=None):
    p = p or P
    vdd, temp = CORNERS[c]; L = p["L"]; LU = p["LU"]; n0 = p["N0"]
    s = ["simulator lang=spectre", "global 0", "opts options redefinedparams=warning temp=%g" % temp,
         f'include "{M45}" section={c}', f"vdd (vdd 0) vsource dc={vdd}"]
    for b in range(4):
        on = (code >> b) & 1
        s += [f"vb{b} (b{b} 0) vsource dc={vdd if on else 0}", f"vbb{b} (bb{b} 0) vsource dc={0 if on else vdd}"]
    # bias: ideal unit current into a PMOS diode (vbp), copied to an NMOS diode (vbn)
    s += bias_lines(c, iu, vctrl, p) + [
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
          "tr tran stop=25n maxstep=1p", "save oi oq oib vdd:p" + (" vdd18:p mvpo:d" if vctrl is not None else "")]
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

def run(c, code, iu, vctrl=None):
    name = f"q_{c}_b{code}_i{iu:g}" if vctrl is None else f"v_{c}_b{code}_v{vctrl:g}"
    open(name + ".scs", "w").write(netlist(c, code, iu, vctrl=vctrl))
    subprocess.run(["spectre", "-64", "-format", "psfascii", "-raw", name + ".raw", name + ".scs"],
                   stdout=open(name + ".log", "w"), stderr=subprocess.STDOUT)
    f = glob.glob(name + ".raw/tr.tran*")
    r = dict(corner=c, band=code, iu_uA=iu, vctrl=vctrl)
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
    if vctrl is not None and "vdd18:p" in d:
        i18 = [abs(d["vdd18:p"][k]) for k in w]
        r["P18_uW"] = round(sum(i18[k] * (t[k + 1] - t[k]) for k in range(len(t) - 1)) / (t[-1] - t[0]) * V18[c] * 1e6, 1)
    r.update(osc=True, f_MHz=round(1e-6 / T, 1), iq_deg=round(ph, 1) if ph is not None else None,
             duty=round(duty, 1) if duty else None, P_uW=round(pw * 1e6, 1))
    return r


# --- 1) converter alone: IU versus VCTRL, per corner (DC sweep) ---
def vi_dc(c):
    name = f"vi_{c}"
    lines = ["simulator lang=spectre", "global 0", "opts options redefinedparams=warning temp=%g" % CORNERS[c][1],
             f'include "{M45}" section={c}', f"vdd (vdd 0) vsource dc={CORNERS[c][0]}"]
    lines += [x.replace("vctl (vctrl 0) vsource dc=0.6", "vctl (vctrl 0) vsource dc=vc") for x in vi_lines(c, 0.6)]
    lines += [fet("mb4", "vbn", "vbn", "0", "0", "n", P["WN_U"], P["LU"]), "parameters vc=0.6",
              "sw dc param=vc start=0.4 stop=1.4 step=0.05", "save mb4:d vdd18:p vbn"]
    open(name + ".scs", "w").write("\n".join(lines) + "\n")
    subprocess.run(["spectre", "-64", "-format", "psfascii", "-raw", name + ".raw", name + ".scs"],
                   stdout=open(name + ".log", "w"), stderr=subprocess.STDOUT)
    f = glob.glob(name + ".raw/sw.dc*")
    if not f: return None, [x.strip() for x in open(name + ".log") if "ERROR" in x][:2]
    d = read(f[0]); key = next((k for k in d if k.startswith("mb4")), None)
    return list(zip(d["vc"], [abs(x) * 1e6 for x in d[key]], d["vbn"])), None
print("== converter: unit current IU (uA) into the VCO versus VCTRL ==")
vt = {}
for c in ("tt", "ss", "ff"):
    pts, err = vi_dc(c)
    if err: print(c, "FAILED", err); continue
    vt[c] = pts
    print(c, "  ".join(f"{v:.2f}V:{i:.1f}" for v, i, _ in pts if abs(round(v * 20) - v * 20) < 1e-6 and 0.5 <= v <= 1.3))
    print("   vbn (core NMOS diode) at 0.6/1.2 V:", " / ".join(f"{b:.3f}" for v, i, b in pts if abs(v - 0.6) < 1e-6 or abs(v - 1.2) < 1e-6))

# --- 2) band selection: at VCTRL = 0.9 V (mid-range), frequency of every band at each corner;
#        the band search would pick the band nearest each target. Then sweep VCTRL in that band.
res = []
ok = lambda r: r.get("osc") and r.get("iq_deg") is not None and abs(r["iq_deg"] - 270) <= 5
pick = {}
print("== f (MHz) at VCTRL 0.9 V, all bands ==")
for c in ("tt", "ss", "ff"):
    row = []
    for code in range(16):
        r = run(c, code, None, vctrl=0.9); res.append(r); row.append(r)
    print(c, " ".join((f"{r['f_MHz']:.0f}" + ("" if ok(r) else "*")) if r.get("osc") else "--" for r in row))
    for f0 in (1250, 2500):
        cand = [r for r in row if ok(r)]
        best = min(cand, key=lambda r: abs(r["f_MHz"] - f0))
        pick[(c, f0)] = best["band"]
VC = (0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2)
print("== in the picked band: f (MHz) versus VCTRL; * = no clean quadrature ==")
print("             VCTRL:", "  ".join(f"{v:>6g}" for v in VC))
for f0 in (1250, 2500):
    for c in ("tt", "ss", "ff"):
        code = pick[(c, f0)]; row = []
        for vc in VC:
            r = run(c, code, None, vctrl=vc); res.append(r); row.append(r)
        pts = [(r["vctrl"], r["f_MHz"]) for r in row if ok(r)]
        hit = next((v1 + (f0 - f1) * (v2 - v1) / (f2 - f1) for (v1, f1), (v2, f2) in zip(pts, pts[1:]) if f1 <= f0 <= f2), None)
        kv = (pts[-1][1] - pts[0][1]) / (pts[-1][0] - pts[0][0]) if len(pts) > 1 else 0
        r9 = next(r for r in row if r["vctrl"] == 0.9)
        print(f"{f0} {c} b{code:2d}", "  ".join(((f"{r['f_MHz']:.0f}" + (" " if ok(r) else "*")) if r.get("osc") else "--").rjust(6) for r in row),
              f" -> VCTRL {hit:.2f} V" if hit else " -> not reached", f" KVCO ~{kv:.0f} MHz/V",
              f" ring {r9.get('P_uW')} uW + converter {r9.get('P18_uW')} uW")
json.dump(res, open("vco45_vi2.json", "w"), indent=1)
PY
python3 vco45.py
