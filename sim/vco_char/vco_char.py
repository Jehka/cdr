"""VCO characterisation suite requested at the mid-term (ngspice).

Analyses, one folder per simulation under runs/<name>/ with <name>.sp, .log and an
ASCII .raw file:
  1. Operating point (.op) at several VCTRL values: VBP, node DC levels, and for
     every device Id, Vgs, Vds, Vdsat, Vth, gm, gds and operating region.
     Plus a .dc sweep of VCTRL 0 -> VDD for the bias curve (VBP, branch currents).
  2. Transient at each VCTRL (0 -> VDD, 0.05 V steps, TT/SS/FF):
     f_osc, period, VHIGH/VLOW, amplitude and duty cycle at the ring and the buffer.
  3. VCTRL sweep: tuning curve f_osc vs VCTRL                       (from 2)
  4. VCO gain K_VCO = df/dVCTRL in MHz/V                             (from 3)
  5. Power at each VCTRL: average I_DD and P = VDD * I_DD, split into
     bias / ring / buffer branches                                   (from 2)
  6. Start-up: supply ramped from 0 V, startup time vs VCTRL, minimum VCTRL for
     reliable oscillation.
  7. Stage delay: tPHL, tPLH and average tpd for N1->N2, N2->N3, N3->N1 (from 2),
     checked against f = 1 / (2 N tpd).
  8. Load sweep: frequency vs added capacitance per ring node, at the Gen1 VCTRL.

Ring: stage 1 drives N1 (node a) from N3, stage 2 drives N2 (b), stage 3 drives N3 (c);
OUT is the inverter buffer on N3. Branch currents come from 0 V ammeters:
  Vmb -> bias branch (XMB1/XMB2), Vmr -> the three ring stages, Vmo -> output buffer.

    python3 vco_char.py            # everything (~15 min on 2 cores)
    python3 vco_char.py op tran start load    # selected sections
"""
import csv, json, os, re, subprocess, sys
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
LIB = os.path.join(SIM, "mini_lib.spice")
RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
CSV = os.path.join(HERE, "csv"); os.makedirs(CSV, exist_ok=True)
SUMMARY = os.path.join(HERE, "vco_char_summary.json")
CORNERS = {"tt": (1.8, 27), "ss": (1.62, 85), "ff": (1.98, -40)}
VC_GEN1 = {"tt": 0.928, "ss": 1.048, "ff": 0.860}      # VCTRL for 1.25 GHz, from run_vco.py
CW_DEFAULT = 3.0                                        # fF per ring node, wiring estimate
# Width scale of the bias branch (MB1, MB2). 1 = mid-term design; 0.25 = phase-1 power fix.
# Read from the environment so worker processes see it too.
BIAS_SCALE = float(os.environ.get("VCO_BIAS_SCALE", "1"))
VBP_CAP_FF = float(os.environ.get("VCO_VBP_CAP_FF", "0"))   # optional decoupling cap on VBP
PARAMS = ["id", "vgs", "vds", "vdsat", "vth", "gm", "gds"]
DEVICES = [("XMB1", "nfet", "bias: VCTRL -> current"), ("XMB2", "pfet", "bias: diode, makes VBP"),
           ("XMPS0", "pfet", "stage 1 top current source"), ("XMP0", "pfet", "stage 1 inverter PMOS"),
           ("XMN0", "nfet", "stage 1 inverter NMOS"), ("XMNS0", "nfet", "stage 1 bottom current source"),
           ("XB1", "pfet", "output buffer PMOS"), ("XB2", "nfet", "output buffer NMOS")]


# ------------------------------------------------------------------ netlist
def geo(W):
    a, p, n = round(W * 0.29, 4), round(2 * (W + 0.29), 4), round(0.29 / W, 4)
    return f"ad={a} as={a} pd={p} ps={p} nrd={n} nrs={n}"


def fet(name, d, g, s, b, kind, W, L=0.15):
    return f"{name} {d} {g} {s} {b} sky130_fd_pr__{kind}_01v8 W={W} L={L} {geo(W)}"


def vco(corner="tt", vc=0.928, cw=CW_DEFAULT, supply=None, ic=True):
    """Same circuit as sim/run_vco.py, sim/an/run_analyses.py and xschem/vco_cs.sch,
    with ammeters on each supply branch."""
    vdd, temp = CORNERS[corner]
    L = [f'.lib "{LIB}" {corner}', f".temp {temp}",
         supply or f"Vdd vdd 0 {vdd}", f"Vctl vbn 0 {vc}",
         "Vmb vdd vdd_b 0", "Vmr vdd vdd_r 0", "Vmo vdd vdd_o 0",
         fet("XMB1", "vbp", "vbn", "0", "0", "nfet", 2 * BIAS_SCALE),
         fet("XMB2", "vbp", "vbp", "vdd_b", "vdd", "pfet", 4 * BIAS_SCALE)]
    nodes = ["a", "b", "c"]
    for i in range(3):
        nin, nout = nodes[i - 1], nodes[i]
        L += [fet(f"XMPS{i}", f"p{i}", "vbp", "vdd_r", "vdd", "pfet", 4),
              fet(f"XMP{i}", nout, nin, f"p{i}", "vdd", "pfet", 2),
              fet(f"XMN{i}", nout, nin, f"n{i}", "0", "nfet", 1),
              fet(f"XMNS{i}", f"n{i}", "vbn", "0", "0", "nfet", 2)]
        if cw > 0:
            L.append(f"Cw{i} {nout} 0 {cw}f")
    L += [fet("XB1", "o", "c", "vdd_o", "vdd", "pfet", 2), fet("XB2", "o", "c", "0", "0", "nfet", 1)]
    if VBP_CAP_FF > 0:
        L.append(f"Cvbp vbp vdd {VBP_CAP_FF}f")     # decoupling on the bias node (to VDD: holds Vgs of the PMOS sources)
    if ic:
        L.append(f".ic v(a)=0 v(b)={vdd} v(c)=0")
    return "\n".join(L)


def run(name, body, control, timeout=900):
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    net = f"* {name}\n{body.strip()}\n.control\nset filetype=ascii\n{control.strip()}\n.endc\n.end\n"
    open(os.path.join(d, f"{name}.sp"), "w").write(net)
    try:
        r = subprocess.run(["ngspice", "-b", f"{name}.sp"], cwd=d, capture_output=True, text=True, timeout=timeout)
        log = r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        log = (e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")) + "\n*** time limit ***\n"
    open(os.path.join(d, f"{name}.log"), "w").write(log)
    return log


def read_raw(path):
    """Minimal reader for ngspice ASCII raw files (real data)."""
    with open(path) as fh:
        lines = fh.read().split("\n")
    nvar = int(next(l for l in lines if l.startswith("No. Variables")).split(":")[1])
    npts = int(next(l for l in lines if l.startswith("No. Points")).split(":")[1])
    i = lines.index("Variables:")
    names = [lines[i + 1 + k].split()[1] for k in range(nvar)]
    j = lines.index("Values:") + 1
    vals = []
    for l in lines[j:]:
        l = l.strip()
        if not l: continue
        parts = l.split()
        vals.append(float(parts[-1]))
    data = np.array(vals[: nvar * npts]).reshape(npts, nvar)
    return {n: data[:, k] for k, n in enumerate(names)}


def crossings(t, v, level, rising=True):
    s = v - level
    idx = np.where((s[:-1] < 0) & (s[1:] >= 0))[0] if rising else np.where((s[:-1] > 0) & (s[1:] <= 0))[0]
    return t[idx] - s[idx] * (t[idx + 1] - t[idx]) / (s[idx + 1] - s[idx])


# ------------------------------------------------------------------ 1. operating point
def region(r):
    vgs, vds, vdsat, vth = abs(r["vgs"]), abs(r["vds"]), abs(r["vdsat"]), abs(r["vth"])
    if vgs < vth:
        return "subthreshold"
    return "saturation" if vds >= vdsat else "triode"


def sec_op():
    print("== 1. OPERATING POINT")
    rows, nodes_rows = [], []
    cases = [("tt", v) for v in (0.4, 0.6, 0.8, VC_GEN1["tt"], 1.0, 1.2, 1.4, 1.6, 1.8)] + \
            [("ss", VC_GEN1["ss"]), ("ff", VC_GEN1["ff"])]
    for corner, vc in cases:
        vdd = CORNERS[corner][0]
        name = f"op_{corner}_vc{vc:.3f}"
        prints = []
        for inst, kind, _ in DEVICES:
            m = f"m.{inst.lower()}.msky130_fd_pr__{kind}_01v8"
            prints += [f"print @{m}[{p}]" for p in PARAMS]
        ctl = ("op\nprint v(vbp) v(a) v(b) v(c) v(o) v(p0) v(n0) i(vmb) i(vmr) i(vmo) i(vdd)\n"
               + "\n".join(prints) + f"\nwrite {name}.raw all")
        log = run(name, vco(corner, vc, ic=False), ctl)
        vals = {}
        for path, p, v in re.findall(r"@m\.([\w.]+)\[(\w+)\]\s*=\s*([-\d.eE+]+)", log):
            vals.setdefault(path.split(".")[0].upper(), {})[p] = float(v)
        nv = {k: float(v) for k, v in re.findall(r"^(v\(\w+\)|i\(\w+\))\s*=\s*([-\d.eE+]+)", log, re.M)}
        nodes_rows.append(dict(corner=corner, vdd=vdd, vctrl=vc, VBP=nv["v(vbp)"], N1=nv["v(a)"], N2=nv["v(b)"],
                               N3=nv["v(c)"], OUT=nv["v(o)"], P1_src=nv["v(p0)"], N1_src=nv["v(n0)"],
                               I_bias_uA=nv["i(vmb)"] * 1e6, I_ring_uA=nv["i(vmr)"] * 1e6,
                               I_buf_uA=nv["i(vmo)"] * 1e6, I_total_uA=-nv["i(vdd)"] * 1e6))
        for inst, kind, role in DEVICES:
            r = vals[inst]
            rows.append(dict(corner=corner, vctrl=vc, device=inst, role=role, type=kind,
                             Id_uA=round(abs(r["id"]) * 1e6, 3), Vgs=round(abs(r["vgs"]), 4),
                             Vds=round(abs(r["vds"]), 4), Vdsat=round(abs(r["vdsat"]), 4),
                             Vth=round(abs(r["vth"]), 4), gm_uS=round(r["gm"] * 1e6, 2),
                             gds_uS=round(r["gds"] * 1e6, 3),
                             gm_over_gds=round(r["gm"] / r["gds"], 1) if r["gds"] > 0 else None,
                             region=region(r)))
    write_csv("op_devices.csv", rows); write_csv("op_nodes.csv", nodes_rows)
    # bias curve: .dc sweep of VCTRL
    for corner, (vdd, _) in CORNERS.items():
        run(f"dc_vctrl_{corner}", vco(corner, 0, ic=False),
            f"dc Vctl 0 {vdd} 0.01\nwrite dc_vctrl_{corner}.raw v(vbn) v(vbp) v(a) v(b) v(c) v(o) i(vmb) i(vmr) i(vmo) i(vdd)")
    for r in nodes_rows:
        print(f"  {r['corner']} Vctrl {r['vctrl']:.3f}: VBP {r['VBP']:.3f}  N1..N3 {r['N1']:.3f}  OUT {r['OUT']:.3f}  "
              f"Ibias {r['I_bias_uA']:.1f} uA  Iring {r['I_ring_uA']:.1f} uA")
    return rows, nodes_rows


# ------------------------------------------------------------------ 2-5, 7. transient at each VCTRL
def analyse_tran(d, vdd, t_from):
    t = d["time"]; w = t >= t_from
    t, a, b, c, o = t[w], d["v(a)"][w], d["v(b)"][w], d["v(c)"][w], d["v(o)"][w]
    res = dict(osc=False)
    half = vdd / 2
    ro = crossings(t, o, half, True)
    if len(ro) < 6 or (a.max() - a.min()) < 0.2 * vdd:
        return res
    T = np.diff(ro)
    per = T.mean()
    fo = crossings(t, o, half, False)
    # duty of OUT: high time / period
    highs = []
    for r0 in ro[:-1]:
        f_after = fo[fo > r0]
        if len(f_after): highs.append(f_after[0] - r0)
    duty = np.mean(highs[: len(T)]) / per
    # per-cycle VHIGH / VLOW
    def hl(v):
        hi, lo = [], []
        for k in range(len(ro) - 1):
            m = (t >= ro[k]) & (t < ro[k + 1])
            hi.append(v[m].max()); lo.append(v[m].min())
        return float(np.mean(hi)), float(np.mean(lo))
    vh_o, vl_o = hl(o); vh_a, vl_a = hl(a)
    # stage delays at VDD/2: stage k input -> output (inverting)
    stages = {"N3->N1": (c, a), "N1->N2": (a, b), "N2->N3": (b, c), "N3->OUT": (c, o)}
    delay = {}
    for nm, (vi, vo) in stages.items():
        ri, fi = crossings(t, vi, half, True), crossings(t, vi, half, False)
        ro_, fo_ = crossings(t, vo, half, True), crossings(t, vo, half, False)
        tphl = [fo_[fo_ > x][0] - x for x in ri[:-1] if np.any(fo_ > x)]   # input rises -> output falls
        tplh = [ro_[ro_ > x][0] - x for x in fi[:-1] if np.any(ro_ > x)]   # input falls -> output rises
        delay[nm] = (float(np.mean(tphl)), float(np.mean(tplh)))
    # supply current averaged over whole cycles
    m = (t >= ro[0]) & (t < ro[-1])
    cur = {k: float(np.mean(d[k][w][m])) for k in ("i(vmb)", "i(vmr)", "i(vmo)", "i(vdd)")}
    res.update(osc=True, f_Hz=1 / per, period_s=per, period_jitter_s=float(T.std()), cycles=len(T),
               VHIGH_out=vh_o, VLOW_out=vl_o, amp_out=vh_o - vl_o,
               VHIGH_N1=vh_a, VLOW_N1=vl_a, amp_N1=vh_a - vl_a, duty_out=duty,
               I_bias=cur["i(vmb)"], I_ring=cur["i(vmr)"], I_buf=cur["i(vmo)"], I_total=-cur["i(vdd)"],
               delay=delay)
    return res


def tran_point(args):
    corner, vc, cw, tag = args
    vdd = CORNERS[corner][0]
    name = f"{tag}_{corner}_vc{vc:.3f}" + (f"_cw{cw:g}f" if tag == "load" else "")
    Tg = 1 / max(est_f(corner, vc), 5e6)
    for attempt in range(2):
        tstop = min(max(40e-9, 45 * Tg), 6e-6)
        tstep = max(Tg / 120, 1e-12)
        ctl = (f"option interp\ntran {tstep:.4g} {tstop:.4g} 0 {tstep:.4g} uic\n"
               f"write {name}.raw v(a) v(b) v(c) v(o) v(vbp) i(vdd) i(vmb) i(vmr) i(vmo)")
        run(name, vco(corner, vc, cw), ctl)
        d = read_raw(os.path.join(RUNS, name, f"{name}.raw"))
        res = analyse_tran(d, vdd, 0.4 * tstop)
        if res["osc"] or attempt == 1 or tstop >= 6e-6:
            break
        Tg *= 4
    res.update(corner=corner, vctrl=vc, cw_fF=cw, vdd=vdd, name=name, tstop=tstop)
    return res


_EST = None
def est_f(corner, vc):
    """Initial period guess from the earlier coarse tuning sweep (sim/vco_results.csv)."""
    global _EST
    if _EST is None:
        _EST = {}
        for r in csv.DictReader(open(os.path.join(SIM, "vco_results.csv"))):
            if r["cpar_fF"] == "3" and r["freq_hz"]:
                _EST.setdefault(r["corner"], []).append((float(r["vctrl"]), float(r["freq_hz"])))
    pts = sorted(_EST[corner])
    v = np.array([p[0] for p in pts]); f = np.array([p[1] for p in pts])
    if vc <= v[0]:   # extrapolate downwards on a log scale (current falls off exponentially)
        return f[0] * np.exp((vc - v[0]) / 0.06)
    return float(np.interp(vc, v, f))


def flat(r):
    out = {k: r.get(k) for k in ("corner", "vdd", "vctrl", "cw_fF", "osc")}
    if not r["osc"]:
        return out
    out.update(f_MHz=round(r["f_Hz"] / 1e6, 3), period_ps=round(r["period_s"] * 1e12, 2),
               period_std_ps=round(r["period_jitter_s"] * 1e12, 3), cycles=r["cycles"],
               VHIGH_out_V=round(r["VHIGH_out"], 4), VLOW_out_V=round(r["VLOW_out"], 4), amp_out_V=round(r["amp_out"], 4),
               VHIGH_N1_V=round(r["VHIGH_N1"], 4), VLOW_N1_V=round(r["VLOW_N1"], 4), amp_N1_V=round(r["amp_N1"], 4),
               duty_out_pct=round(r["duty_out"] * 100, 2),
               I_bias_uA=round(r["I_bias"] * 1e6, 2), I_ring_uA=round(r["I_ring"] * 1e6, 2),
               I_buf_uA=round(r["I_buf"] * 1e6, 2), I_DD_uA=round(r["I_total"] * 1e6, 2),
               P_avg_uW=round(r["I_total"] * r["vdd"] * 1e6, 2),
               energy_per_cycle_fJ=round(r["I_total"] * r["vdd"] / r["f_Hz"] * 1e15, 2))
    for nm, (phl, plh) in r["delay"].items():
        k = nm.replace("->", "_to_")
        out[f"tPHL_{k}_ps"] = round(phl * 1e12, 2); out[f"tPLH_{k}_ps"] = round(plh * 1e12, 2)
    ring = [x for nm, x in r["delay"].items() if nm != "N3->OUT"]
    out["tpd_avg_ps"] = round(np.mean([np.mean(x) for x in ring]) * 1e12, 2)
    out["f_from_tpd_MHz"] = round(1 / (2 * 3 * np.mean([np.mean(x) for x in ring])) / 1e6, 3)
    return out


def sec_tran():
    print("== 2-5, 7. TRANSIENT SWEEP OF VCTRL")
    jobs = []
    for corner, (vdd, _) in CORNERS.items():
        for vc in np.round(np.arange(0.30, vdd + 1e-6, 0.05), 3):
            jobs.append((corner, float(vc), CW_DEFAULT, "tran"))
        for vc in (0.425, 0.475, 0.525, 0.575):           # finer grid near the oscillation threshold
            jobs.append((corner, vc, CW_DEFAULT, "tran"))
        jobs.append((corner, VC_GEN1[corner], CW_DEFAULT, "tran"))
    with Pool(2) as p:
        res = p.map(tran_point, jobs, chunksize=1)
    rows = sorted([flat(r) for r in res], key=lambda r: (r["corner"], r["vctrl"]))
    # K_VCO from the tuning curve (central differences on the 0.05 V grid)
    for corner in CORNERS:
        rr = [r for r in rows if r["corner"] == corner and r.get("osc") and abs(r["vctrl"] * 20 - round(r["vctrl"] * 20)) < 1e-6]
        v = np.array([r["vctrl"] for r in rr]); f = np.array([r["f_MHz"] for r in rr])
        k = np.gradient(f, v)
        for r, kk in zip(rr, k):
            r["Kvco_MHz_per_V"] = round(float(kk), 1)
        g = [r for r in rows if r["corner"] == corner and abs(r["vctrl"] - VC_GEN1[corner]) < 1e-9][0]
        g["Kvco_MHz_per_V"] = round(float(np.interp(g["vctrl"], v, k)), 1)
    write_csv("tran_vctrl_sweep.csv", rows)
    for r in rows:
        if r.get("osc"):
            print(f"  {r['corner']} {r['vctrl']:.3f} V: {r['f_MHz']:8.2f} MHz  amp(N1) {r['amp_N1_V']:.3f} V  "
                  f"duty {r['duty_out_pct']:.1f} %  P {r['P_avg_uW']:.1f} uW  tpd {r['tpd_avg_ps']:.1f} ps  K {r.get('Kvco_MHz_per_V')}")
        else:
            print(f"  {r['corner']} {r['vctrl']:.3f} V: no oscillation")
    return rows


# ------------------------------------------------------------------ 6. start-up
def start_point(args):
    corner, vc = args
    vdd = CORNERS[corner][0]
    name = f"start_{corner}_vc{vc:.3f}"
    Tg = 1 / max(est_f(corner, vc), 5e6)
    tstop = min(max(60e-9, 60 * Tg), 6e-6)
    tstep = max(Tg / 80, 1e-12)
    # supply ramps 0 -> VDD in 1 ns starting at 1 ns; every node starts at 0 V (no kick)
    sup = f"Vdd vdd 0 PWL(0 0 1n 0 2n {vdd})"
    ctl = (f"option interp\ntran {tstep:.4g} {tstop:.4g} 0 {tstep:.4g} uic\n"
           f"write {name}.raw v(vdd) v(a) v(b) v(c) v(o) v(vbp) i(vdd)")
    body = vco(corner, vc, supply=sup, ic=False) + "\n.ic v(a)=0 v(b)=0 v(c)=0 v(o)=0 v(vbp)=0"
    run(name, body, ctl)
    d = read_raw(os.path.join(RUNS, name, f"{name}.raw"))
    t, o, a = d["time"], d["v(o)"], d["v(a)"]
    t90 = 1.9e-9                       # supply reaches 90 % of VDD
    ro = crossings(t, o, vdd / 2, True)
    out = dict(corner=corner, vdd=vdd, vctrl=vc, started=False)
    if len(ro) < 8:
        return out
    T = np.diff(ro); Tss = np.median(T[-5:])
    # settled: from this edge on every period within 2 % of steady state and full buffer swing
    ok = np.abs(T / Tss - 1) < 0.02
    k = len(ok) - 1
    while k > 0 and ok[k - 1]:
        k -= 1
    first_edge = ro[0]
    # swing check over the last cycles
    w = t > ro[-4]
    full = (o[w].max() - o[w].min()) > 0.9 * vdd
    out.update(started=True, full_swing=bool(full), first_edge_ns=round((first_edge - t90) * 1e9, 3),
               settled_ns=round((ro[k] - t90) * 1e9, 3), settled_cycles=int(k), f_MHz=round(1 / Tss / 1e6, 3),
               name=name)
    return out


def sec_start():
    print("== 6. START-UP")
    jobs = []
    for corner, (vdd, _) in CORNERS.items():
        for vc in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70, 0.80, VC_GEN1[corner], 1.2, 1.5):
            if vc <= vdd: jobs.append((corner, vc))
    with Pool(2) as p:
        rows = p.map(start_point, jobs, chunksize=1)
    rows.sort(key=lambda r: (r["corner"], r["vctrl"]))
    write_csv("startup.csv", rows)
    for r in rows:
        print("  ", {k: v for k, v in r.items() if k != "name"})
    return rows


# ------------------------------------------------------------------ 8. load sweep
def sec_load():
    print("== 8. LOAD SWEEP")
    jobs = [("tt", VC_GEN1["tt"], cw, "load") for cw in (0, 1, 2, 3, 5, 7.5, 10, 15, 20)]
    jobs += [("tt", 1.5, cw, "load") for cw in (0, 3, 10, 20)]
    with Pool(2) as p:
        res = p.map(tran_point, jobs, chunksize=1)
    rows = [flat(r) for r in res]
    write_csv("load_sweep.csv", rows)
    # 1/f = 2*3*tpd is linear in C: 1/f = a + b*C  ->  intrinsic node cap = a/b
    rr = [r for r in rows if abs(r["vctrl"] - VC_GEN1["tt"]) < 1e-9]
    c = np.array([r["cw_fF"] for r in rr]); p_ = np.array([r["period_ps"] for r in rr])
    b, a = np.polyfit(c, p_, 1)
    fit = dict(period_ps_at_0fF=round(a, 2), dperiod_ps_per_fF=round(b, 3), intrinsic_node_cap_fF=round(a / b, 2),
               df_pct_per_fF_at_3fF=round(-b / np.interp(3, c, p_) * 100, 2))
    for r in rows:
        print(f"  Vctrl {r['vctrl']:.3f}  C {r['cw_fF']:5.1f} fF: {r['f_MHz']:8.2f} MHz  tpd {r['tpd_avg_ps']:.1f} ps  P {r['P_avg_uW']:.1f} uW")
    print("  fit:", fit)
    return rows, fit


def write_csv(fn, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys and k != "name": keys.append(k)
    with open(os.path.join(CSV, fn), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    want = sys.argv[1:] or ["op", "tran", "start", "load"]
    S = json.load(open(SUMMARY)) if os.path.exists(SUMMARY) else {}
    if "op" in want:
        dev, nodes = sec_op(); S["op_nodes"] = nodes
    if "tran" in want:
        S["tran"] = sec_tran()
    if "start" in want:
        S["startup"] = sec_start()
    if "load" in want:
        rows, fit = sec_load(); S["load"] = rows; S["load_fit"] = fit
    json.dump(S, open(SUMMARY, "w"), indent=1, default=float)
    print("wrote", SUMMARY)
