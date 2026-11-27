"""Phase 1, items 2 + 5: band-switched, quadrature VCO (ngspice).

Why a new topology
  - The 3-stage single-ended ring tops out at 1.79 GHz at the slow corner, so
    Gen2 (2.5 GHz) fails there. A 3-stage ring also gives 60-degree phases, not
    the 0/90/180/270 the half-rate phase detector needs.
  - A 2-stage pseudo-differential ring gives exactly 90 degrees per stage, so
    I and Q come straight out of the ring, and its period is 4 stage delays
    instead of 6, so it is faster.

Circuit (per stage k = 1, 2)
  - two main inverters: outp = NOT(inp), outn = NOT(inn), sharing one header node
    (PMOS current sources) and one footer node (NMOS current sources);
  - a pair of weak cross-coupled inverters between outp and outn that keeps the
    two halves complementary (without it a 2-stage ring would not oscillate);
    they share the starved header/footer, so they never overpower the stage;
  - ring closure: stage 1 inputs = stage 2 outputs crossed (odd inversion).
Frequency control
  - fine:   VCTRL on the always-on unit current source (NMOS) and VBP (PMOS);
  - coarse: 4 binary-weighted extra source legs (1, 2, 4, 8 units) switched in by
    band bits b3..b0. Stage current, and so frequency, scales with 1 + code.
Bias: VCTRL -> MB1 -> diode MB2 makes VBP, scaled 1:4 (phase-1 item 4), with a
100 fF decap on VBP.
Outputs: I = stage-1 outp, Q = stage-2 outp, Ib/Qb the complements; each drives an
equal inverter buffer so the four phases see the same load.

Measured per run: frequency, I/Q phase (90 deg ideal), duty cycle, power.
"""
import csv, json, os, re, subprocess, sys
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SIM, "vco_char"))
from vco_char import read_raw, crossings          # same raw reader / crossing helper

LIB = os.path.join(SIM, "mini_lib.spice")
RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
CORNERS = {"tt": (1.8, 27), "ss": (1.62, 85), "ff": (1.98, -40)}

# ---- sizing (W in um, L = 0.15 um unless noted) ----
P = dict(
    # sized in phase 1: 2x the first prototype, latch 0.5x the main inverter.
    # (1x reached only 2.1 GHz at the slow corner; latch 1.0x slowed the ring;
    #  latch below ~0.5x lets the ring fall into a common-mode latch-up.)
    WN_INV=2.0, WP_INV=4.0,        # main inverters
    WN_LAT=1.0, WP_LAT=2.0,        # cross-coupled latch inverters (0.5x main)
    WN_U=2.0, WP_U=4.0,            # one unit of starving current source
    WN_SW=4.0, WP_SW=8.0,          # band switch per unit (scaled with the leg)
    WN_MB1=1.0, WP_MB2=2.0,        # bias branch, 1:4 against a 2-unit leg
    CW=3.0,                        # fF wiring estimate per ring node
    CVBP=100.0,                    # fF decap on VBP
)


# rev B: V-to-I bias, 4 always-on units + 1/2/4/8 switched units (band b -> 4 + b units)
# Unit sources sized wide (2.5 / 6 um at L = 0.5) for headroom: at the slow corner
# (1.62 V) narrower sources dropped out of saturation and the top bands stopped
# speeding up (2.2 GHz max). IFIX / RDEG set the unit current to ~19-24 uA.
PB = dict(P, VI=True, N0=4, LU=0.5, WN_U=2.5, WP_U=6.0, WN_SW=5.0, WP_SW=10.0,
          WN_V=4.0, RDEG=58.0, IFIX=19.0)
# rev C: rev B plus a band-scaled common-mode anchor (60 kohm per node at band 0,
# scaled down as 4/(4+code); a 2 x 200 kohm divider makes the mid-rail node)
PC = dict(PB, RCM=60.0, RMID=100.0)
# rev D: rev C with less fixed bias and more VCTRL-controlled current, so the fine
# range per band is wider. Rev C missed Gen1 at FF (band 0 bottomed out at 1.30 GHz:
# below VCTRL ~0.6 V only IFIX flows) and left a 6 MHz gap between bands 0 and 1 at SS.
PD = dict(PC, IFIX=16.5, RDEG=46.0)
# rev E: rev D with the constant-gm bias generator (sim/bias/biasgen.py) instead of the ideal
# I_FIX source: 16.5 uA at TT, ~+21 % at SS, ~-23 % at FF, 23-29 uW
PE = dict(PD, BIASGEN=dict(RS=2.0, K=4, RATIO=2.06))
REV = os.environ.get("VCO_REV", "D")
if REV == "B":
    P = PB
elif REV == "C":
    P = PC
elif REV == "D":
    P = PD
elif REV == "E":
    P = PE


def geo(W):
    a, p, n = round(W * 0.29, 4), round(2 * (W + 0.29), 4), round(0.29 / W, 4)
    return f"ad={a} as={a} pd={p} ps={p} nrd={n} nrs={n}"


def fet(name, d, g, s, b, kind, W, L=0.15):
    return f"{name} {d} {g} {s} {b} sky130_fd_pr__{kind}_01v8 W={W:g} L={L:g} {geo(W)}"


def netlist(corner, vc, code, p=None, ic=True):
    p = P if p is None else p      # looked up at call time, so P can be swapped
    vdd, temp = CORNERS[corner]
    L = [f'.lib "{LIB}" {corner}', f".temp {temp}", f"Vdd vdd 0 {vdd}", f"Vctl vctrl 0 {vc}",
         "Vmb vdd vdd_b 0", "Vmr vdd vdd_r 0", "Vmo vdd vdd_o 0"]
    # band bits as DC levels (bN high = leg on)
    for b in range(4):
        on = (code >> b) & 1
        L.append(f"Vb{b} b{b} 0 {vdd if on else 0}")
        L.append(f"Vbb{b} bb{b} 0 {0 if on else vdd}")
    vi = p.get("VI", False)
    if vi:
        # V-to-I bias (phase-1 rev B): unit current = IFIX + (VCTRL - Vgs)/RDEG.
        # The degeneration resistor makes the current, and so the frequency, close to
        # linear in VCTRL; IFIX (from the chip bias generator) sets the centre so the
        # fine range is about +/-20 % around it. Both PMOS (VBP) and NMOS (VBN)
        # sources mirror this one current, so every band scales by the same factor.
        LU = p["LU"]
        bg = p.get("BIASGEN")
        if bg:
            # phase 2: constant-gm bias generator (sim/bias/biasgen.py) instead of the ideal
            # I_FIX source; output ratio set for 16.5 uA at TT, rises at SS, falls at FF
            sys.path.insert(0, os.path.join(SIM, "bias")); import biasgen
            vdd_c, temp_c, rc = biasgen.CORNERS[corner]
            L[0:0] = [f'.include "{biasgen.PDK}/rc_tt_params.spice"', f'.include "{biasgen.PDK}/rc_model_noinc.spice"',
                      f'.include "{biasgen.PDK}/r+c/res_{rc}__cap_{rc}__lin.spice"',
                      f'.include "{biasgen.PDK}/sky130_fd_pr__model__linear.model.spice"']
            L += biasgen.bias_lines(bg["RS"], bg.get("K", 4), ratio=bg["RATIO"], out="vbp", vdd_node="vdd_b")
            ifix = []
        else:
            ifix = [f"Ifix vbp 0 {p['IFIX']}u"]
        L += ifix + [
              fet("XMV", "vbp", "vctrl", "sv", "0", "nfet", p["WN_V"], 1.0),
              f"Rdeg sv 0 {p['RDEG']}k",
              fet("XMB2", "vbp", "vbp", "vdd_b", "vdd", "pfet", p["WP_U"], LU),
              fet("XMB3", "vbn", "vbp", "vdd_b", "vdd", "pfet", p["WP_U"], LU),
              fet("XMB4", "vbn", "vbn", "0", "0", "nfet", p["WN_U"], LU),
              f"Cvbp vbp vdd {p['CVBP']}f", f"Cvbn vbn 0 {p['CVBP']}f"]
        ngate, n0 = "vbn", p["N0"]
    else:
        LU, ngate, n0 = 0.15, "vctrl", 1
        L += [fet("XMB1", "vbp", "vctrl", "0", "0", "nfet", p["WN_MB1"]),
              fet("XMB2", "vbp", "vbp", "vdd_b", "vdd", "pfet", p["WP_MB2"]),
              f"Cvbp vbp vdd {p['CVBP']}f"]
    stages = {1: ("a2n", "a2p", "a1p", "a1n"), 2: ("a1p", "a1n", "a2p", "a2n")}
    for k, (inp, inn, outp, outn) in stages.items():
        hp, fn = f"h{k}", f"f{k}"            # header (PMOS sources) and footer (NMOS sources) nodes
        # always-on unit sources
        L += [fet(f"XPS{k}", hp, "vbp", "vdd_r", "vdd", "pfet", p["WP_U"] * n0, LU),
              fet(f"XNS{k}", fn, ngate, "0", "0", "nfet", p["WN_U"] * n0, LU)]
        # switched legs: 1, 2, 4, 8 units
        for b in range(4):
            m = 1 << b
            L += [fet(f"XPL{k}{b}", f"hp{k}{b}", "vbp", "vdd_r", "vdd", "pfet", p["WP_U"] * m, LU),
                  fet(f"XPW{k}{b}", hp, f"bb{b}", f"hp{k}{b}", "vdd", "pfet", p["WP_SW"] * m),
                  fet(f"XNL{k}{b}", f"fn{k}{b}", ngate, "0", "0", "nfet", p["WN_U"] * m, LU),
                  fet(f"XNW{k}{b}", fn, f"b{b}", f"fn{k}{b}", "0", "nfet", p["WN_SW"] * m)]
        prop = p.get("PROP")
        if prop and vi:
            # Dual-path proportional legs (phase 2). Next to every PMOS source group (the
            # always-on N0 units and each band leg) sit two small copies, all with the SAME
            # long channel LP and width 0.42 um x (units in the group), so every group gets
            # the same fraction of its current: leg A is on unless DN, leg B is on during UP.
            # The ring's top-side current, and its frequency, step by about +/-K the moment
            # the pump pulses arrive, bypassing VCTRL and the slow bias mirrors (4.7 ns to
            # 50 %). Band-leg copies sit behind the same band switch, so K is relative at
            # every band. (A first version gave each group its own L; its step ranged
            # 0.15-1.9 % across corners/bands because long-L mirrors do not scale as W/L.)
            LP = prop["LP"]
            groups = [("n", n0, None)] + [(f"{b}", 1 << b, b) for b in range(4)]
            for g, m, b in groups:
                for leg, sp in (("A", "pdn"), ("B", "pupb")):
                    tp = f"pp{k}{g}{leg}"
                    L.append(fet(f"XPP{k}{g}{leg}", tp, "vbp", "vdd_r", "vdd", "pfet", 0.42 * m, LP))
                    if b is None:
                        L.append(fet(f"XPS{k}{g}{leg}", hp, sp, tp, "vdd", "pfet", 0.84))
                    else:
                        L += [fet(f"XPB{k}{g}{leg}", f"{tp}b", f"bb{b}", tp, "vdd", "pfet", 0.84),
                              fet(f"XPS{k}{g}{leg}", hp, sp, f"{tp}b", "vdd", "pfet", 0.84)]
        # main inverters
        L += [fet(f"XMPp{k}", outp, inp, hp, "vdd", "pfet", p["WP_INV"]),
              fet(f"XMNp{k}", outp, inp, fn, "0", "nfet", p["WN_INV"]),
              fet(f"XMPn{k}", outn, inn, hp, "vdd", "pfet", p["WP_INV"]),
              fet(f"XMNn{k}", outn, inn, fn, "0", "nfet", p["WN_INV"])]
        # cross-coupled latch, on the same starved header/footer so its strength
        # tracks the main inverters at every band and VCTRL
        L += [fet(f"XLPp{k}", outp, outn, hp, "vdd", "pfet", p["WP_LAT"]),
              fet(f"XLNp{k}", outp, outn, fn, "0", "nfet", p["WN_LAT"]),
              fet(f"XLPn{k}", outn, outp, hp, "vdd", "pfet", p["WP_LAT"]),
              fet(f"XLNn{k}", outn, outp, fn, "0", "nfet", p["WN_LAT"])]
        L += [f"Cw{k}p {outp} 0 {p['CW']}f", f"Cw{k}n {outn} 0 {p['CW']}f"]
        if p.get("RCM"):
            # common-mode anchor: with current sources both above and below, a stage has no
            # defined CM level, and the 2-stage CM loop (two inversions) latches. A large
            # resistor from each node to mid-rail sets the CM; the differential signal sees
            # it only as a light extra load.
            # Scaled with the band: the stage current goes as (N0 + code) units, so the
            # anchor conductance does too (on chip: a binary-weighted resistor bank switched
            # by the same band bits). RCM is the value at code 0.
            rcm = p['RCM'] * n0 / (n0 + code) if vi else p['RCM']
            L += [f"Rcm{k}p {outp} vmid {rcm:.3f}k", f"Rcm{k}n {outn} vmid {rcm:.3f}k"]
    if p.get("RCM"):
        # mid-rail node: a high-value divider, decoupled. Only the small header/footer
        # current imbalance flows into it, since the signals are symmetric about it.
        L += [f"Rmt vdd vmid {2 * p['RMID']}k", f"Rmb vmid 0 {2 * p['RMID']}k", "Cmid vmid 0 1p"]
    d2c = p.get("D2C")
    if d2c and d2c.get("MODE") == "xc":
        # Differential-to-CMOS, design B (phase 2): the ring sees exactly the same load as
        # before (the 2/1 um inverters), so its tuning table is unchanged. Each inverter
        # alone slices at its own trip point, not at the ring's common mode, which skews
        # duty to 55-70 %. A cross-coupled inverter pair between the true and complement
        # inverter outputs makes both switch where the two cross: the ring's differential
        # signal, whose duty is 50 %. Then an output inverter drives the sampler load.
        for nd, o in (("a1p", "oi"), ("a1n", "oib"), ("a2p", "oq"), ("a2n", "oqb")):
            y = f"y{o}"
            L += [fet(f"XBP{o}", y, nd, "vdd_o", "vdd", "pfet", 2.0), fet(f"XBN{o}", y, nd, "0", "0", "nfet", 1.0),
                  fet(f"XD2P{o}", o, y, "vdd_o", "vdd", "pfet", d2c["WP2"]), fet(f"XD2N{o}", o, y, "0", "0", "nfet", d2c["WN2"])]
        for a, b in (("oi", "oib"), ("oq", "oqb")):
            ya, yb = f"y{a}", f"y{b}"
            L += [fet(f"XKP{a}", ya, yb, "vdd_o", "vdd", "pfet", d2c["WPK"]), fet(f"XKN{a}", ya, yb, "0", "0", "nfet", d2c["WNK"]),
                  fet(f"XKP{b}", yb, ya, "vdd_o", "vdd", "pfet", d2c["WPK"]), fet(f"XKN{b}", yb, ya, "0", "0", "nfet", d2c["WNK"])]
        L += [f"Cl{o} {o} 0 {d2c['CL']}f" for o in ("oi", "oib", "oq", "oqb")]
    elif d2c:
        # Differential-to-CMOS (phase 2). The ring's common mode (~0.75 V) is not the
        # inverter trip point, which is what skewed the duty cycle with plain inverters.
        # Per phase: AC coupling cap CC into an inverter self-biased at its own trip
        # point by RF (so it slices each waveform at its own midpoint), then a weak
        # cross-coupled inverter pair between the complementary first-stage outputs
        # (keeps I/Ib and Q/Qb opposite), then an output inverter.
        for nd, o in (("a1p", "oi"), ("a1n", "oib"), ("a2p", "oq"), ("a2n", "oqb")):
            x, y = f"x{o}", f"y{o}"
            L += [f"Cc{o} {nd} {x} {d2c['CC']}f", f"Rf{o} {x} {y} {d2c['RF']}k",
                  fet(f"XD1P{o}", y, x, "vdd_o", "vdd", "pfet", d2c["WP1"]), fet(f"XD1N{o}", y, x, "0", "0", "nfet", d2c["WN1"]),
                  fet(f"XD2P{o}", o, y, "vdd_o", "vdd", "pfet", d2c["WP2"]), fet(f"XD2N{o}", o, y, "0", "0", "nfet", d2c["WN2"])]
        for a, b in (("oi", "oib"), ("oq", "oqb")):
            ya, yb = f"y{a}", f"y{b}"
            L += [fet(f"XKP{a}", ya, yb, "vdd_o", "vdd", "pfet", d2c["WPK"]), fet(f"XKN{a}", ya, yb, "0", "0", "nfet", d2c["WNK"]),
                  fet(f"XKP{b}", yb, ya, "vdd_o", "vdd", "pfet", d2c["WPK"]), fet(f"XKN{b}", yb, ya, "0", "0", "nfet", d2c["WNK"])]
        # load on the outputs: the sampler clock inputs (estimate)
        L += [f"Cl{o} {o} 0 {d2c['CL']}f" for o in ("oi", "oib", "oq", "oqb")]
    else:
        # output buffers on all four phases (equal load)
        for nd, o in (("a1p", "oi"), ("a1n", "oib"), ("a2p", "oq"), ("a2n", "oqb")):
            L += [fet(f"XBP{o}", o, nd, "vdd_o", "vdd", "pfet", 2.0), fet(f"XBN{o}", o, nd, "0", "0", "nfet", 1.0)]
    if ic:
        L.append(f".ic v(a1p)={vdd} v(a1n)=0 v(a2p)={vdd} v(a2n)=0")   # differential start
    return "\n".join(L)


def run(name, body, ctl, timeout=900):
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    net = f"* {name}\n{body}\n.control\nset filetype=ascii\noption interp\n{ctl}\n.endc\n.end\n"
    open(os.path.join(d, f"{name}.sp"), "w").write(net)
    try:
        r = subprocess.run(["ngspice", "-b", f"{name}.sp"], cwd=d, capture_output=True, text=True, timeout=timeout)
        log = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        log = "*** time limit ***"
    open(os.path.join(d, f"{name}.log"), "w").write(log)
    return d


def analyse(d, name, vdd):
    path = os.path.join(d, f"{name}.raw")
    if not os.path.exists(path):
        return dict(osc=False)
    x = read_raw(path)
    t = x["time"]; w = t >= 0.4 * t[-1]
    t, I, Q, Ib, Qb = t[w], x["v(oi)"][w], x["v(oq)"][w], x["v(oib)"][w], x["v(oqb)"][w]
    a1p = x["v(a1p)"][w]
    h = vdd / 2
    ri, fi = crossings(t, I, h, True), crossings(t, I, h, False)
    rq = crossings(t, Q, h, True)
    rib = crossings(t, Ib, h, True)
    if len(ri) < 6 or np.ptp(a1p) < 0.5 * vdd:
        return dict(osc=False)
    T = np.diff(ri).mean()
    # phase of each output's rising edge relative to I, in degrees (0..360)
    def ph(r):
        out = []
        for x0 in ri[:-1]:
            nxt = r[r > x0]
            if len(nxt): out.append(((nxt[0] - x0) / T * 360.0) % 360.0)
        return float(np.mean(out))
    hi = [fi[fi > x0][0] - x0 for x0 in ri[:-1] if np.any(fi > x0)]
    cur = {k: float(np.mean(x[k][w][(t >= ri[0]) & (t < ri[-1])])) for k in ("i(vmb)", "i(vmr)", "i(vmo)", "i(vdd)")}
    return dict(osc=True, f_MHz=1e-6 / T, phase_Q_deg=ph(rq), phase_Ib_deg=ph(rib),
                duty_I_pct=100 * np.mean(hi) / T, swing_V=float(np.ptp(a1p)),
                P_uW=-cur["i(vdd)"] * vdd * 1e6, I_bias_uA=cur["i(vmb)"] * 1e6, I_ring_uA=cur["i(vmr)"] * 1e6,
                I_buf_uA=cur["i(vmo)"] * 1e6)


def point(args):
    corner, vc, code = args
    vdd = CORNERS[corner][0]
    rcm = f"_r{P['RCM']:g}" if P.get("RCM") else ""
    name = f"q{REV}{rcm}_{corner}_b{code:02d}_vc{vc:.2f}"
    d0 = os.path.join(RUNS, name)
    if os.environ.get("REUSE") and os.path.exists(os.path.join(d0, f"{name}.raw")):
        r = analyse(d0, name, vdd)                   # finished earlier: reuse the saved waveform
        r.update(corner=corner, vctrl=vc, band=code)
        return r
    d = run(name, netlist(corner, vc, code),
            f"tran 2p 16n 0 2p\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(oib) v(oqb) v(vbp) i(vdd) i(vmb) i(vmr) i(vmo)")
    r = analyse(d, name, vdd)
    if r.get("osc") and r["f_MHz"] < 600:            # slow: re-run longer so enough cycles are seen
        d = run(name, netlist(corner, vc, code),
                f"tran 10p 80n 0 10p\nwrite {name}.raw v(a1p) v(a1n) v(a2p) v(a2n) v(oi) v(oq) v(oib) v(oqb) v(vbp) i(vdd) i(vmb) i(vmr) i(vmo)")
        r = analyse(d, name, vdd)
    r.update(corner=corner, vctrl=vc, band=code)
    return r


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "one":
        print(point(("tt", 1.0, 0))); print(point(("tt", 1.0, 15)))
        raise SystemExit
    vcs = [0.6, 0.9, 1.2]   # fine-tuning window the loop uses (band select keeps VCTRL here)
    codes = list(range(16))
    jobs = [(c, vc, b) for c in CORNERS for b in codes for vc in vcs if vc <= CORNERS[c][0]]
    with Pool(2) as p:
        res = p.map(point, jobs, chunksize=1)
    keys = ["corner", "band", "vctrl", "osc", "f_MHz", "phase_Q_deg", "phase_Ib_deg", "duty_I_pct", "swing_V",
            "P_uW", "I_bias_uA", "I_ring_uA", "I_buf_uA"]
    with open(os.path.join(HERE, "vco_quad_sweep.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader()
        for r in sorted(res, key=lambda r: (r["corner"], r["band"], r["vctrl"])):
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    print("wrote vco_quad_sweep.csv")
