"""Phase 1, item 3: current-steering charge pump with replica bias (ngspice).

Mid-term charge pump (switches in the drains, 50 µA baseline):
  - mismatch 7.3 % typical, 24.7 % worst corner, target +/-2 %;
  - UP 10.2 fC, DN 6.9 fC per 400 ps pulse at 5 µA, against 1.9 fC ideal.

What this version changes
  1. Current steering. Each source is always on; a pair of switches sends its
     current either to OUT or to a dummy node VD. The source's drain node never
     floats, so there is no stored charge to dump when a pulse starts.
  2. VD follows OUT through a unity-gain buffer (OTA A1), so the source drains
     sit at the same voltage in both switch positions.
  3. Replica bias. A copy of the UP and DN paths, switches on, meets at node VR.
     OTA A2 compares VR with OUT and trims the PMOS source gate PB until VR = OUT.
     At that point the replica PMOS and NMOS currents are equal at the same
     drain voltages as the real pump, so I_UP = I_DN whatever VCTRL is.
Icp = 5 µA (loop design option D). Sources L = 8 µm (PMOS 8/8, NMOS 2.5/8): area sets the random mismatch.

Analyses (runs/<name>/ with .sp, .log, .raw)
  dc    : I_UP, I_DN and mismatch vs OUT, 5 PVT corners
  tran  : 10 UP then 10 DN pulses of 400 ps into the real loop filter; charge per
          pulse from the integrated output current
  mc    : per-transistor mismatch, 100 runs, mismatch at OUT = 0.9 V
"""
import csv, json, os, re, subprocess, sys
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SIM, "vco_char"))
from vco_char import read_raw

LIB = os.path.join(SIM, "mini_lib.spice")
MCLIB = os.path.join(SIM, "an", "mc_lib.spice")
RC = os.path.join(SIM, "lf", "rc_tt.spice")
RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
CORNERS = {"tt": (1.8, 27), "ss": (1.62, 85), "ff": (1.98, -40), "sf": (1.8, 27), "fs": (1.8, 27)}
ICP = 5e-6
SZ = dict(PW=8, PL=8, NW=2.5, NL=8, CPB=40, RZ=10, CVR=2)   # sizes; CPB/CVR in pF, RZ in kohm   # source sizes (main, replica and reference share them)
OUT_WIN = (0.6, 1.2)          # VCTRL window the loop uses (band select keeps it near mid-rail)


def geo(W):
    a, p, n = round(W * 0.29, 4), round(2 * (W + 0.29), 4), round(0.29 / W, 4)
    return f"ad={a} as={a} pd={p} ps={p} nrd={n} nrs={n}"


def fet(name, d, g, s, b, kind, W, L=0.15, mm=""):
    return f"{name} {d} {g} {s} {b} sky130_fd_pr__{kind}_01v8 W={W:g} L={L:g} {geo(W)} {mm}".rstrip()


def ota(tag, inp, inn, out, nb, mm):
    """5-transistor NMOS-input OTA. Tail = mirror of the bias node (W/L 8/1): with nb that is
    ~25x ICP (the old comment said 2x); with SZ['TAIL'] a fixed current."""
    f = lambda n, *a, **k: fet(n, *a, **k, mm=mm.get(n, ""))
    return [f(f"XA{tag}1", f"x{tag}", inp, f"t{tag}", "0", "nfet", 4, 0.5),
            f(f"XA{tag}2", out, inn, f"t{tag}", "0", "nfet", 4, 0.5),
            f(f"XA{tag}3", f"x{tag}", f"x{tag}", "vdd", "vdd", "pfet", 4, 0.5),
            f(f"XA{tag}4", out, f"x{tag}", "vdd", "vdd", "pfet", 4, 0.5),
            f(f"XA{tag}5", f"t{tag}", nb, "0", "0", "nfet", 8, 1.0)]


def pump(mm=None):
    """Charge pump core. Ports: vdd, out, up, upb, dn, dnb. mm: mismatch strings per instance."""
    mm = mm or {}
    f = lambda n, *a, **k: fet(n, *a, **k, mm=mm.get(n, ""))
    L = [f"Iref vdd nb {ICP}",
         f("XMN0", "nb", "nb", "0", "0", "nfet", SZ["NW"], SZ["NL"]),            # reference diode
         # main UP path: PMOS source (gate PB from A2) + steering pair
         f("XMPS", "ps", "pb", "vdd", "vdd", "pfet", SZ["PW"], SZ["PL"]),
         f("XMPW", "out", "upb", "ps", "vdd", "pfet", 2),          # on when UPB low -> current to OUT
         f("XMPD", "vd", "up", "ps", "vdd", "pfet", 2),            # on when UP low  -> current to VD
         # main DN path: NMOS source + steering pair
         f("XMNS", "ns", "nb", "0", "0", "nfet", SZ["NW"], SZ["NL"]),
         f("XMNW", "out", "dn", "ns", "0", "nfet", 1),            # on when DN high -> pulls from OUT
         f("XMND", "vd", "dnb", "ns", "0", "nfet", 1),            # on when DNB high -> pulls from VD
         # replica: both paths on, meeting at VR
         f("XRPS", "rps", "pb", "vdd", "vdd", "pfet", SZ["PW"], SZ["PL"]),
         f("XRPW", "vr", "0", "rps", "vdd", "pfet", 2),
         f("XRNW", "vr", "vdd", "rns", "0", "nfet", 1),
         f("XRNS", "rns", "nb", "0", "0", "nfet", SZ["NW"], SZ["NL"]),
         # replica-loop compensation: VR and PB are both high-impedance nodes, so the
         # loop has two integrator-like poles and rings. A large PB cap makes PB the
         # dominant pole; the series resistor Rz puts a zero below crossover
         # (values from an AC loop-gain sweep, loopgain.py + comp_sweep.py: phase margin >= 51 deg over 3 corners x VCTRL 0.6-1.2 V). Putting the zero on VR instead left a
         # slow doublet tail of several hundred ns.
         f"Cvr vr 0 {SZ['CVR']}p",
         f"Cpb pb pbz {SZ['CPB']}p", f"Rz pbz vdd {SZ['RZ']}k",
         "Cvd vd 0 200f"]
    if SZ.get("TAIL"):
        # Phase 2: the amplifiers get their own fixed bias. Mirrored from the 8 um-long
        # reference diode, each tail ran at ~25x ICP (W/L 8/1 vs 2.5/8): ~128 uA at 5 uA,
        # and it grew with the band-scaled tracking current (pump 241 uW at Gen2 SS).
        L += [f"Itail vdd nbt {SZ['TAIL']}u", fet("XMT0", "nbt", "nbt", "0", "0", "nfet", 8, 1.0)]
        tb = "nbt"
    else:
        tb = "nb"
    L += ota("1", "out", "vd", "vd", tb, mm)                  # A1: VD follows OUT
    L += ota("2", "vr", "out", "pb", tb, mm)                  # A2: trims PB until VR = OUT
    return L


def header(corner, lib=LIB):
    vdd, temp = CORNERS[corner]
    return [f'.lib "{lib}" {corner}', f".temp {temp}", f"Vdd vdd 0 {vdd}"], vdd


def run(name, body, ctl, timeout=900):
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    net = f"* {name}\n{body}\n.control\nset filetype=ascii\n{ctl}\n.endc\n.end\n"
    open(os.path.join(d, f"{name}.sp"), "w").write(net)
    r = subprocess.run(["ngspice", "-b", f"{name}.sp"], cwd=d, capture_output=True, text=True, timeout=timeout)
    open(os.path.join(d, f"{name}.log"), "w").write(r.stdout + r.stderr)
    return d, r.stdout + r.stderr


# ---------------------------------------------------------------- DC mismatch
def dc_corner(corner):
    H, vdd = header(corner)
    res = {}
    for mode, (up, dn) in {"up": (1, 0), "dn": (0, 1)}.items():
        name = f"dc_{corner}_{mode}"
        L = H + pump() + [
            f"Vup up 0 {vdd if up else 0}", f"Vupb upb 0 {0 if up else vdd}",   # UP active: upb low, up high
            f"Vdn dn 0 {vdd if dn else 0}", f"Vdnb dnb 0 {0 if dn else vdd}",
            "Vam out o2 0", "Vout o2 0 0.9"]
        d, log = run(name, "\n".join(L), f"dc Vout 0.2 {vdd - 0.2:.2f} 0.01\nwrite {name}.raw v(o2) i(vam) v(pb) v(vr) v(vd) v(ps) v(ns)")
        x = read_raw(os.path.join(d, f"{name}.raw"))
        res[mode] = x
    v = res["up"]["v(o2)"]
    iup = res["up"]["i(vam)"]           # current delivered into OUT (flows out -> o2)
    idn = -res["dn"]["i(vam)"]          # current pulled out of OUT
    mis = 100 * (iup - idn) / ((iup + idn) / 2)
    w = (v >= OUT_WIN[0]) & (v <= OUT_WIN[1])
    out = dict(corner=corner, iup_uA_mid=float(np.interp(0.9, v, iup) * 1e6), idn_uA_mid=float(np.interp(0.9, v, idn) * 1e6),
               mis_mid_pct=float(np.interp(0.9, v, mis)), mis_min_pct=float(mis[w].min()), mis_max_pct=float(mis[w].max()),
               mis_worst_pct=float(np.abs(mis[w]).max()))
    np.savetxt(os.path.join(RUNS, f"dc_{corner}.dat"), np.c_[v, iup, idn, mis], header="vout iup idn mismatch_pct")
    return out


# ---------------------------------------------------------------- transient charge per pulse
def tran_charge(corner="tt"):
    H, vdd = header(corner)
    name = f"tran_{corner}"
    # 10 UP pulses (2 ns + k*8 ns), then 10 DN pulses (90 ns + k*8 ns), 400 ps each incl. edges
    L = H + pump() + [
        f"Vupb upb 0 pulse({vdd} 0 2n 20p 20p 360p 8n 10)",
        f"Vup  up  0 pulse(0 {vdd} 2n 20p 20p 360p 8n 10)",
        f"Vdn  dn  0 pulse(0 {vdd} 90n 20p 20p 360p 8n 10)",
        f"Vdnb dnb 0 pulse({vdd} 0 90n 20p 20p 360p 8n 10)",
        "Vam out vctrl 0",
        "R1 vctrl nz 6.25k", "C1 nz 0 52p", "C2 vctrl 0 5.6p",   # loop filter, ideal RC equivalent (57.6 pF total)
        f".ic v(vctrl)=0.9 v(nz)=0.9"]
    # settle the replica loop before the first pulse: start pulses at 2 ns after a 300 ns DC op
    d, log = run(name, "\n".join(L), f"tran 2p 175n\nwrite {name}.raw v(vctrl) v(nz) v(ps) v(ns) v(vd) v(pb) v(nb) v(vr) v(rps) v(rns) i(vam)")
    x = read_raw(os.path.join(d, f"{name}.raw"))
    t, i = x["time"], x["i(vam)"]
    def Q(a, b):
        m = (t >= a) & (t < b); return float(np.trapezoid(i[m], t[m]))
    qu = [Q(2e-9 + 8e-9 * k - 0.5e-9, 2e-9 + 8e-9 * k + 7.5e-9) for k in range(10)]
    qd = [-Q(90e-9 + 8e-9 * k - 0.5e-9, 90e-9 + 8e-9 * k + 7.5e-9) for k in range(10)]
    q_ideal = ICP * 378e-12
    quiet = (t > 80e-9) & (t < 88e-9)
    return dict(corner=corner, ideal_fC=q_ideal * 1e15, up_fC=np.mean(qu) * 1e15, dn_fC=np.mean(qd) * 1e15,
                up_over_ideal=np.mean(qu) / q_ideal, dn_over_ideal=np.mean(qd) / q_ideal,
                up_dn_mismatch_pct=100 * (np.mean(qu) - np.mean(qd)) / ((np.mean(qu) + np.mean(qd)) / 2),
                leak_nA=float(np.mean(i[quiet]) * 1e9),
                ps_swing_mV=float(np.ptp(x["v(ps)"][t > 2e-9]) * 1e3), ns_swing_mV=float(np.ptp(x["v(ns)"][t > 2e-9]) * 1e3))


# ---------------------------------------------------------------- replica-loop settling
def settle(corner="tt"):
    """Replica loop dynamics.
    step : VCTRL steps +50 mV for 300 ns at 0.6, 0.9 and 1.2 V (small-signal ringing / settling).
    ramp : VCTRL ramps 0.6 -> 1.2 -> 0.6 V at 0.1 V/us, about the fastest the 5 uA pump can move
           the 57.6 pF filter (0.087 V/us); reports the worst |VR - OUT| tracking error.
    A 0.6 V step in 10 ns is not tested on purpose: the NMOS-input OTAs leave their input
    range during such a jump (see notes)."""
    H, vdd = header(corner)
    out = dict(corner=corner)
    pw = []
    t0 = 100e-9
    for vc in (1.2, 0.9, 0.6):
        pw += [f"{t0:.3e} {vc}", f"{t0 + 1e-9:.3e} {vc + 0.05}", f"{t0 + 300e-9:.3e} {vc + 0.05}", f"{t0 + 301e-9:.3e} {vc}"]
        t0 += 2e-6          # 1.7 us between blocks: moves at <= 0.2 V/us, like the real loop
    t_ramp = t0 + 100e-9
    pw += [f"{t_ramp:.3e} 0.6", f"{t_ramp + 6e-6:.3e} 1.2", f"{t_ramp + 12e-6:.3e} 0.6"]
    name = f"settle_{corner}"
    L = H + pump() + [f"Vup up 0 {vdd}", "Vupb upb 0 0", "Vdn dn 0 0", f"Vdnb dnb 0 {vdd}",
                      "Vam out o2 0", "Vout o2 0 pwl(0 0.6 " + " ".join(pw) + ")"]
    tend = t_ramp + 12.2e-6
    d, log = run(name, "\n".join(L), f"tran 0.5n {tend:.3e}\nwrite {name}.raw v(o2) v(pb) v(vr) i(vam)")
    x = read_raw(os.path.join(d, f"{name}.raw"))
    t, pb = x["time"], x["v(pb)"]
    t0 = 100e-9
    for vc in (1.2, 0.9, 0.6):
        for tag, ts in (("up", t0 + 1e-9), ("dn", t0 + 301e-9)):
            m = (t >= ts) & (t <= ts + 298e-9); tt, p = t[m], pb[m]
            final, step = p[-1], abs(p[-1] - p[0]) + 1e-12
            sg = np.sign(final - p[0])
            outside = np.where(np.abs(p - final) > 0.02 * step)[0]
            out[f"{vc}_{tag}_settle2pct_ns"] = float((tt[outside[-1]] - ts) * 1e9) if len(outside) else 0.0
            out[f"{vc}_{tag}_overshoot_pct"] = float(100 * max(0.0, (sg * (p - final)).max()) / step)
        t0 += 2e-6
    m = t >= t_ramp
    o = x["v(o2)"]; i = x["i(vam)"]
    w = m & (o > 0.62) & (o < 1.18)
    out["ramp_track_err_mV"] = float(np.abs(x["v(vr)"][w] - o[w]).max() * 1e3)
    up = w & (t < t_ramp + 6e-6); dn = w & (t > t_ramp + 6e-6)
    out["ramp_I_rising_uA"] = [float(i[up].min() * 1e6), float(i[up].max() * 1e6)]
    out["ramp_I_falling_uA"] = [float(i[dn].min() * 1e6), float(i[dn].max() * 1e6)]
    return out


# ---------------------------------------------------------------- Monte Carlo
def mc_one(k):
    rng = np.random.default_rng(2026 + k)
    names = ["XMN0", "XMPS", "XMPW", "XMPD", "XMNS", "XMNW", "XMND", "XRPS", "XRPW", "XRNW", "XRNS"] + \
            [f"XA{a}{b}" for a in "12" for b in "12345"]
    mm = {n: " ".join(f"mm_{p}={rng.standard_normal():.4f}" for p in ("vth0", "toxe", "voff", "nfactor")) for n in names}
    H = [f'.lib "{MCLIB}" tt', ".temp 27", "Vdd vdd 0 1.8"]
    res = {}
    for mode, (up, dn) in {"up": (1, 0), "dn": (0, 1)}.items():
        name = f"mc_{k:03d}_{mode}"
        L = H + pump(mm) + [f"Vup up 0 {1.8 if up else 0}", f"Vupb upb 0 {0 if up else 1.8}",
                            f"Vdn dn 0 {1.8 if dn else 0}", f"Vdnb dnb 0 {0 if dn else 1.8}",
                            "Vam out o2 0", "Vout o2 0 0.9"]
        d, log = run(name, "\n".join(L), "op\nprint i(vam)")
        m = re.search(r"i\(vam\)\s*=\s*([-\d.eE+]+)", log)
        res[mode] = float(m.group(1)) if m else float("nan")
    iup, idn = res["up"], -res["dn"]
    return dict(run=k, iup_uA=iup * 1e6, idn_uA=idn * 1e6, mis_pct=100 * (iup - idn) / ((iup + idn) / 2))


if __name__ == "__main__":
    if os.environ.get("CP_SZ"):
        SZ.update(json.loads(os.environ["CP_SZ"]))
    NMC = int(os.environ.get("CP_NMC", "100"))
    want = sys.argv[1:] or ["dc", "tran", "mc"]
    S = {}
    if "dc" in want:
        with Pool(2) as p:
            S["dc"] = p.map(dc_corner, list(CORNERS))
        for r in S["dc"]:
            print("DC", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    if "tran" in want:
        with Pool(2) as p:
            S["tran"] = p.map(tran_charge, ["tt", "ss", "ff"])
        for r in S["tran"]:
            print("TRAN", {k: (round(float(v), 3) if not isinstance(v, str) else v) for k, v in r.items()})
    if "settle" in want:
        with Pool(2) as p:
            S["settle"] = p.map(settle, ["tt", "ss", "ff"])
        for r in S["settle"]:
            print("SETTLE", r)
    if "mc" in want:
        with Pool(2) as p:
            mc = p.map(mc_one, range(NMC))
        with open(os.path.join(HERE, "cp2_mc.csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(mc[0])); w.writeheader(); w.writerows(mc)
        m = np.array([r["mis_pct"] for r in mc])
        S["mc"] = dict(runs=len(m), mean_pct=float(m.mean()), sigma_pct=float(m.std(ddof=1)),
                       frac_within_2pct=float((np.abs(m) <= 2).mean()))
        print("MC", S["mc"])
    old = json.load(open(os.path.join(HERE, "cp2_summary.json"))) if os.path.exists(os.path.join(HERE, "cp2_summary.json")) else {}
    old.update(S)
    json.dump(old, open(os.path.join(HERE, "cp2_summary.json"), "w"), indent=1, default=float)
