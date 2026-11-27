"""Phase 2: constant-gm (beta-multiplier) bias generator to replace the ideal I_FIX source.
NMOS M1 (W/L) diode, M2 (K x W/L) with source resistor RS (precision poly, xhigh_po), PMOS
1:1 mirror on top, plus a start-up branch. I ~ 2/(un Cox (W/L) RS^2) (1 - 1/sqrt K)^2, so
it rises at the slow corner (lower mobility, hotter) and falls at the fast one, which is
the direction the VCO needs. Output: an NMOS copy sinking I_FIX from a node held at ~1.1 V
(the VCO's VBP diode sits there). Resistor corners: SS -> res_high, FF -> res_low.

usage: python3 biasgen.py RS_um K [ratio]   (RS given as xhigh_po length in um, 0.35 um wide)"""
import os, sys, re, subprocess, json
HERE = os.path.dirname(os.path.abspath(__file__)); SIM = os.path.dirname(HERE)
PDK = "/home/claude/cdr/pdk/fd_pr/models"
LIB = os.path.join(SIM, "mini_lib.spice")
CORNERS = {"tt": (1.8, 27, "typical"), "ss": (1.62, 85, "high"), "ff": (1.98, -40, "low")}
RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)

def fet(n, d, g, s, b, kind, W, L):
    return f"{n} {d} {g} {s} {b} sky130_fd_pr__{kind}_01v8 W={W:g} L={L:g}"

def bias_lines(rs_len, k=4, w=4.0, l=2.0, ratio=1.0, out="vbp", vdd_node="vdd"):
    """Bias generator; sinks ratio * I_ref from node `out`. Reusable inside the VCO netlist."""
    return [fet("XBG1", "bg1", "bg1", "0", "0", "nfet", w, l),
            fet("XBG2", "bg2", "bg1", "bgs", "0", "nfet", w * k, l),
            f"XBGR bgs 0 0 sky130_fd_pr__res_xhigh_po_0p35 L={rs_len:g} mult=1 m=1",
            fet("XBG3", "bg1", "bg2", vdd_node, vdd_node, "pfet", 2 * w, l),
            fet("XBG4", "bg2", "bg2", vdd_node, vdd_node, "pfet", 2 * w, l),
            # start-up: pulls bg2 down when bg1 is near ground; turns off once running
            fet("XBS1", "bsu", "bg1", "0", "0", "nfet", 1, 4), fet("XBS2", "bsu", "bsu", vdd_node, vdd_node, "pfet", 0.42, 8),
            fet("XBS3", "bg2", "bsu", "bg1", "0", "nfet", 0.42, 1),
            # output copy
            fet("XBGO", out, "bg1", "0", "0", "nfet", w * ratio, l), "Cbg bg1 0 200f"]

def header(corner):
    vdd, temp, rc = CORNERS[corner]
    return [f'.lib "{LIB}" {corner}', f".temp {temp}",
            f'.include "{PDK}/rc_tt_params.spice"', f'.include "{PDK}/rc_model_noinc.spice"',
            f'.include "{PDK}/r+c/res_{rc}__cap_{rc}__lin.spice"', f'.include "{PDK}/sky130_fd_pr__model__linear.model.spice"',
            f"Vdd vdd 0 {vdd}"], vdd

def run(corner, rs_len, k, ratio):
    H, vdd = header(corner)
    name = f"bg_{corner}_r{rs_len:g}_k{k}"
    net = "\n".join(H + bias_lines(rs_len, k, ratio=ratio) + ["Vo vbp 0 1.1"])
    ctl = ("op\nprint -i(vo)\nprint v(bg1)\nprint v(bg2)\nprint v(bsu)\nprint -i(vdd)\n"
           f"dc Vdd {vdd - 0.1:.2f} {vdd + 0.1:.2f} 0.1\nprint -i(vo)")
    d = os.path.join(RUNS, name); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, name + ".sp"), "w").write(f"* {name}\n{net}\n.control\n{ctl}\n.endc\n.end\n")
    r = subprocess.run(["ngspice", "-b", name + ".sp"], cwd=d, capture_output=True, text=True); log = r.stdout + r.stderr
    g = lambda k: [float(x) for x in re.findall(rf"^{re.escape(k)}\s*=\s*([-\d.eE+]+)", log, re.M)]
    io = g("-i(vo)"); idd = g("-i(vdd)")
    if not io: return dict(corner=corner, error=log[-600:])
    return dict(corner=corner, I_fix_uA=round(io[0] * 1e6, 3), P_uW=round(idd[0] * vdd * 1e6, 1) if idd else None,
                v_bg1=g("v(bg1)")[0], v_bsu=g("v(bsu)")[0])

if __name__ == "__main__":
    rs, k = float(sys.argv[1]), int(sys.argv[2]); ratio = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
    for c in ("tt", "ss", "ff"): print(json.dumps(run(c, rs, k, ratio)))
