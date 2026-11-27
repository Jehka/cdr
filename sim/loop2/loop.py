"""Phase 2 closed loop: real RTL (co-simulated) + transistor charge pump + loop filter
+ VCO macromodel built from the rev D transistor sweep.

Why a macromodel VCO here: a transistor VCO needs ~2 ps steps on ~100 devices,
so a 10 us acquisition is >10 h per run. The macromodel keeps the pump, filter
and RTL exact and replaces only the ring with its measured tuning table
(vco_quadD_sweep.csv: frequency per band at VCTRL 0.6 / (0.9) / 1.2 V per corner).
The full-transistor loop is run separately from a near-lock start.

VCO model: a phase integrator, d(theta)/dt = f(band, VCTRL) [cycles], with
clk_i = sign(sin 2*pi*theta) and clk_q a quarter cycle later (the RTL wants Q
to lag I; the transistor VCO's Q leads, so the real loop takes its Qb output).
Known simplifications: no VCO phase noise; frequency from the 16 ns sweep, which
reads up to ~4 % fast in the lowest bands (settled values are lower; see
docs/phase1_results.md); below VCTRL 0.5 V / above 1.3 V the curve is clamped.

usage: python3 loop.py <name> corner=tt gen2=0 T=12u ppm=300 [jit=...]
"""
import csv, os, re, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SIM, "cp2"))
import cp2                                         # transistor charge pump (phase 1 final)

RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
SO = os.path.join(HERE, os.environ.get("COSIM_SO", "cdr_cosim.so"))
CORNERS = {"tt": (1.8, 27), "ss": (1.62, 85), "ff": (1.98, -40)}
LF = dict(R1=6.25, C1=52.0, C2=5.6)               # kohm, pF, pF (phase-1 loop filter)
TABLE = os.path.join(SIM, "vco2", "vco_quad%s_sweep.csv" % os.environ.get("VCO_TABLE", "E"))  # phase 2: rev E (bias generator) by default
# phase-1 charge pump, charge per 400 ps pulse (UP vs DN, ideal 1.89 fC): relative UP-DN mismatch
CP_MIS = {"tt": (1.876 - 1.900) / 1.888, "ss": (1.828 - 1.886) / 1.857, "ff": (1.890 - 1.897) / 1.8935}
VLO, VHI = 0.5, 1.3                                # VCTRL clamp for the model


def tuning(corner):
    """Per band: list of (vctrl, f_Hz) incl. extrapolated end points at VLO/VHI."""
    pts = {}
    for r in csv.DictReader(open(TABLE)):
        if r["corner"] == corner and r["osc"] == "True":
            pts.setdefault(int(r["band"]), []).append((float(r["vctrl"]), float(r["f_MHz"]) * 1e6))
    out = {}
    for b, p in pts.items():
        p.sort()
        (v0, f0), (v1, f1) = p[0], p[1]
        (va, fa), (vb, fb) = p[-2], p[-1]
        lo = f0 + (f1 - f0) / (v1 - v0) * (VLO - v0)
        hi = fb + (fb - fa) / (vb - va) * (VHI - vb)
        out[b] = [(VLO, lo)] + p + [(VHI, hi)]
    return out


def vco_model(corner, kp=0.0, vdd=1.8):
    T = tuning(corner)
    code = "((v(aband0)>VDDV/2)+2*(v(aband1)>VDDV/2)+4*(v(aband2)>VDDV/2)+8*(v(aband3)>VDDV/2))"
    vc = f"min(max(v(vctrl),{VLO}),{VHI})"
    def pw(b):
        args = ",".join(f"{v:g},{f / 1e9:.6g}" for v, f in T[b])
        return f"pwl({vc},{args})"
    expr = pw(15)
    for b in range(14, -1, -1):
        expr = f"({code}<{b + 0.5} ? {pw(b)} : {expr})"
    # dual-path option: the pump's UP/DN pulses also switch small current legs inside the
    # VCO itself, changing its frequency by +/-kp (relative) with no filter in the way
    prop = f"*(1+{kp:g}*(v(aup)-v(adn))/{vdd})" if kp else ""
    return [f"* VCO macromodel, corner {corner}: theta in cycles (1 V = 1 cycle), f in GHz",
            f"Bth 0 th I=1e9*{expr}{prop}", "Cth th 0 1", "Rth th 0 1e15",
            "Bci aclk_i 0 V=VDDV/2*(1+tanh(40*sin(6.283185307*v(th))))",
            "Bcq aclk_q 0 V=VDDV/2*(1+tanh(40*sin(6.283185307*(v(th)-0.25))))",
            "Bcib aclk_ib 0 V=VDDV/2*(1+tanh(40*sin(6.283185307*(v(th)-0.5))))",
            "Bcqb aclk_qb 0 V=VDDV/2*(1+tanh(40*sin(6.283185307*(v(th)-0.75))))"]


def netlist(corner="tt", gen2=0, ppm=300.0, sj_ui=0.0, sj_f=1e6, ref_ppm=0.0, vc0=0.9, cp="beh", itrk=5.0, r1=6.25, c1=52.0, c2=5.6, iband=0, so=None, sj_t0=0.0, kp=0.0):
    vdd, temp = CORNERS[corner]
    ui = (200e-12 if gen2 else 400e-12) / (1 + ppm * 1e-6)      # data bit period
    tref = 10e-9 / (1 + ref_ppm * 1e-6)
    L = [f'.lib "{cp2.LIB}" {corner}', f".temp {temp}", f"Vdd vdd 0 {vdd}", f".param VDDV={vdd}"]
    # bit clock for the PRBS source: optional sinusoidal jitter (phase modulation)
    if sj_ui:
        # sinusoidal jitter on the data, switched on at sj_t0 (after lock), phase-continuous
        L += [f"Bbc abclk 0 V={vdd}/2*(1+tanh(40*sin(6.283185307*(time/{ui:.6e} + {sj_ui}*sin(6.283185307*{sj_f}*max(time-{sj_t0},0))))))"]
    else:
        L += [f"Bbc abclk 0 V={vdd}/2*(1+tanh(40*sin(6.283185307*time/{ui:.6e})))"]
    L += [f"Vref arefclk 0 pulse(0 {vdd} 3n 50p 50p {tref / 2 - 50e-12:.6e} {tref:.6e})",
          f"Vrst arst 0 pwl(0 0 5n 0 5.1n {vdd})",
          f"Vg2 agen2 0 {vdd if gen2 else 0}"]
    L += vco_model(corner, kp, vdd)
    # digital half
    L += ["aadc [aclk_i aclk_q aclk_ib aclk_qb arefclk abclk arst agen2] [clk_i clk_q clk_ib clk_qb refclk bclk rst gen2] adcb",
          f".model adcb adc_bridge(in_low={vdd / 2} in_high={vdd / 2} rise_delay=1e-13 fall_delay=1e-13)",
          "adut [clk_i clk_q clk_ib clk_qb refclk bclk rst gen2] [up upb dn dnb hold band0 band1 band2 band3 track freq_ok locked data_o "
          + " ".join(f"err{i}" for i in range(12)) + " " + " ".join(f"bit{i}" for i in range(18)) + "] null dut",
          f'.model dut d_cosim simulation="{so or SO}"',
          "adac [up upb dn dnb hold band0 band1 band2 band3 track] [aup aupb adn adnb ahold aband0 aband1 aband2 aband3 atrack] dacb",
          f".model dacb dac_bridge(out_low=0 out_high={vdd} t_rise=30p t_fall=30p)"]
    # (the VCO model reads the DAC outputs aband0-3 directly; an analog node must not
    # share a name with a digital one, which earlier made the band bits read as 'x')
    if cp == "tr":
        # transistor charge pump (phase-1 final) as a subcircuit. Accurate but slow: its
        # switching forces ~fs steps through the amplifiers (1 us of loop > 10 min).
        L += [".subckt cp vdd out up upb dn dnb"] + cp2.pump() + [".ends cp",
              "Xcp vdd vctrl aup aupb adn adnb cp"]
    else:
        # behavioural pump carrying the phase-1 transistor results for this corner:
        # 5 uA, UP/DN mismatch from the measured charge per pulse, 0.7 nA leakage.
        mis = CP_MIS[corner]
        iu, idn = 5e-6 * (1 + mis / 2), 5e-6 * (1 - mis / 2)
        # pump current: 5 uA during acquisition, itrk uA once the phase detector drives it
        # (on chip: pump units switched off by the track signal)
        # iband=1: tracking current scaled with the band code as (4+band)/4 (on chip: the
        # pump's unit count follows the VCO's), since high bands come with low K_VCO at SS
        code = "((v(aband0)>VDDV/2)+2*(v(aband1)>VDDV/2)+4*(v(aband2)>VDDV/2)+8*(v(aband3)>VDDV/2))"
        it = f"({itrk / 5.0:g}*(4+{code})/4)" if iband else f"{itrk / 5.0:g}"
        sc = f"(1+({it}-1)*v(atrack)/{vdd})"
        L += [f"Bcp 0 vctrl I={sc}*({iu:.4e}*v(aup)/{vdd}-{idn:.4e}*v(adn)/{vdd})-0.7e-9"]
    # loop filter; during band search the RTL holds VCTRL at mid-rail
    L += [f"R1 vctrl n1 {r1}k", f"C1 n1 0 {c1}p", f"C2 vctrl 0 {c2}p",
          "Vmid vmidr 0 0.9", "S1 vctrl vmidr ahold 0 swh",
          f".model swh sw(vt={vdd / 2} vh=0.1 ron=200 roff=1e12)",
          f".ic v(vctrl)={vc0} v(n1)={vc0} v(th)=0"]
    return "\n".join(L)


def run(name, T="12u", step="2p", **kw):
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    dig = "track freq_ok locked hold band0 band1 band2 band3 " + " ".join(f"err{i}" for i in range(12)) + " " + " ".join(f"bit{i}" for i in range(18))
    ctl = (f"save v(vctrl) v(th)\n"
           f"tran {step} {T} 0 {step}\n"
           f"wrdata {name}_a.txt v(vctrl) v(th)\n"
           f"eprvcd {dig} > {name}.vcd\n")
    net = f"* {name}\n{netlist(**kw)}\n.control\nset num_threads=1\noption interp\nset wr_singlescale\n{ctl}.endc\n.end\n"
    open(os.path.join(d, f"{name}.sp"), "w").write(net)
    r = subprocess.run(["ngspice", "-b", f"{name}.sp"], cwd=d, capture_output=True, text=True)
    open(os.path.join(d, f"{name}.log"), "w").write(r.stdout + r.stderr)
    return d


if __name__ == "__main__":
    name = sys.argv[1]
    kw = {}
    for a in sys.argv[2:]:
        k, v = a.split("=")
        kw[k] = v if k in ("corner", "T", "step", "cp") else float(v)
    if "gen2" in kw: kw["gen2"] = int(kw["gen2"])
    print(run(name, **kw))
