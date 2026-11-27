"""Full-transistor tracking loop: transistor VCO (rev D) + transistor charge pump
(phase-1 design, current set to the tracking value) + loop filter, with the real
phase detector and lock detector RTL co-simulated (cdr_track_cosim.v).

Starts near lock: band and VCTRL preset (from the macromodel loop's settled values),
loop filter capacitors pre-charged, VCO started differentially. Measures whether
the transistor loop holds lock, its phase error, bit errors and total power.

Clock mapping: the transistor VCO's rising edges come in the order
oi (0), oqb (90), oib (180), oq (270) degrees, so clk_q = oqb and clk_qb = oq.

usage: python3 trloop.py <name> corner=tt band=0 vc0=0.81 T=1.5u itrk=1.25 r1=12.5 c1=52
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SIM, "cp2")); sys.path.insert(0, os.path.join(SIM, "vco2"))
import cp2, vco_quad as V

RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
SO = os.path.join(HERE, "cdr_track_cosim.so")


def netlist(corner="tt", band=0, vc0=0.81, gen2=0, ppm=300.0, itrk=1.25, r1=12.5, c1=52.0, c2=5.6, iband=0, so=None, lp=0.0, tail=10.0, rz=20):
    vdd = V.CORNERS[corner][0]
    ui = (200e-12 if gen2 else 400e-12) / (1 + ppm * 1e-6)
    # lp > 0: dual-path VCO, proportional legs of channel length lp driven by the pump pulses
    # V.P follows VCO_REV (the dual-path legs used to be added to rev D unconditionally)
    pv = dict(V.P, PROP=dict(LP=lp)) if lp else None
    vco = V.netlist(corner, vc0, band, p=pv, ic=True).split("\n")
    vco = [l for l in vco if not l.startswith("Vctl ")]          # VCTRL now comes from the loop filter
    L = vco + [f"Bbc abclk 0 V={vdd}/2*(1+tanh(40*sin(6.283185307*time/{ui:.6e})))",
               f"Vrst arst 0 pwl(0 0 2n 0 2.1n {vdd})", f"Vg2 agen2 0 {vdd if gen2 else 0}"]
    L += ["aadc [oi oqb oib oq abclk arst agen2] [clk_i clk_q clk_ib clk_qb bclk rst gen2] adcb",
          f".model adcb adc_bridge(in_low={vdd / 2} in_high={vdd / 2} rise_delay=1e-13 fall_delay=1e-13)",
          "adut [clk_i clk_q clk_ib clk_qb bclk rst gen2] [up upb dn dnb locked data_o "
          + " ".join(f"err{i}" for i in range(8)) + " " + " ".join(f"bit{i}" for i in range(14)) + "] null dut",
          f'.model dut d_cosim simulation="{so or SO}"',
          "adac [up upb dn dnb] [aup aupb adn adnb] dacb",
          "Epu pup 0 aup 0 1", "Epub pupb 0 aupb 0 1", "Epd pdn 0 adn 0 1", "Epdb pdnb 0 adnb 0 1",
          f".model dacb dac_bridge(out_low=0 out_high={vdd} t_rise=30p t_fall=30p)"]
    old = cp2.ICP
    # iband=1: tracking current scaled with the band, (4+band)/4, as in the macromodel loop
    cp2.ICP = itrk * 1e-6 * ((4 + band) / 4 if iband else 1)
    # phase 2: pump amplifiers on a fixed 10 uA tail (cptail.py), not the 25x ICP mirror
    if tail: cp2.SZ["TAIL"] = tail
    # phase 2: replica-loop zero resistor 10 -> 20 kohm (pmfine.py): worst PM 35 -> 60 deg at 1.25 uA
    rz_old = cp2.SZ["RZ"]; cp2.SZ["RZ"] = rz
    L += [".subckt cp vdd out up upb dn dnb"] + cp2.pump() + [".ends cp",
          "Vmcp vdd vdd_cp 0", "Xcp vdd_cp vctrl aup aupb adn adnb cp"]
    cp2.ICP = old
    cp2.SZ.pop("TAIL", None); cp2.SZ["RZ"] = rz_old
    L += [f"R1 vctrl n1 {r1}k", f"C1 n1 0 {c1}p", f"C2 vctrl 0 {c2}p",
          f".ic v(vctrl)={vc0} v(n1)={vc0}"]
    return "\n".join(L)


def run(name, T="1.5u", step="2p", **kw):
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    dig = "locked " + " ".join(f"err{i}" for i in range(8)) + " " + " ".join(f"bit{i}" for i in range(14))
    ctl = (f"save v(vctrl) v(oi) v(oqb) i(vdd) i(vmcp)\n"
           f"tran {step} {T} 0 {step}\n"
           f"wrdata {name}_a.txt v(vctrl) v(oi) v(oqb) i(vdd) i(vmcp)\n"
           f"eprvcd {dig} > {name}.vcd\n")
    net = f"* {name}\n{netlist(**kw)}\n.control\noption interp\nset wr_singlescale\n{ctl}.endc\n.end\n"
    open(os.path.join(d, f"{name}.sp"), "w").write(net)
    r = subprocess.run(["ngspice", "-b", f"{name}.sp"], cwd=d, capture_output=True, text=True)
    open(os.path.join(d, f"{name}.log"), "w").write(r.stdout + r.stderr)
    return d


if __name__ == "__main__":
    name = sys.argv[1]; kw = {}
    for a in sys.argv[2:]:
        k, v = a.split("=")
        kw[k] = v if k in ("corner", "T", "step", "so") else float(v)
    for k in ("band", "gen2", "iband"):
        if k in kw: kw[k] = int(kw[k])
    print(run(name, **kw))
