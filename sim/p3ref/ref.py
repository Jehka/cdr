"""Phase 3 reference: the same device metrics and 11-stage ring in the process Phases 1-2 used
(1.8 V devices, L = 0.15 um), to compare against the 45 nm runs on the lab server."""
import subprocess, re, numpy as np, os, sys
sys.path.insert(0, "../vco_char"); from vco_char import read_raw
LIB = "/home/claude/cdr/sim/mini_lib.spice"
C = {"tt": (1.8, 27), "ss": (1.8, 27), "ff": (1.8, 27)}   # nominal supply/temp, as on the server
def geo(W): a, p = round(W * 0.29, 4), round(2 * (W + 0.29), 4); return f"ad={a} as={a} pd={p} ps={p}"
def fet(n, d, g, s, b, k, W, L=0.15): return f"{n} {d} {g} {s} {b} sky130_fd_pr__{k}_01v8 W={W} L={L} {geo(W)}"
def sp(name, body, ctl):
    open(name + ".sp", "w").write(f"* {name}\n{body}\n.control\nset filetype=ascii\n{ctl}\n.endc\n.end\n")
    return subprocess.run(["ngspice", "-b", name + ".sp"], capture_output=True, text=True).stdout
for c in ("tt", "ss", "ff"):
    for t in ("n", "p"):
        s = 1 if t == "n" else -1
        k = "nfet" if t == "n" else "pfet"
        body = f'.lib "{LIB}" {c}\n' + fet("X1", "d", "g", "0", "0", k, 1.0) + f"\nVg g 0 0\nVd d 0 {s*0.05}"
        out = sp(f"dev_{t}_{c}", body, f"dc Vg 0 {s*1.8} {s*0.005}\nwrdata dev_{t}_{c}.txt i(Vd)\nalter Vd {s*1.8}\nalter Vg {s*1.8}\nop\nprint i(Vd)")
        d = np.loadtxt(f"dev_{t}_{c}.txt"); vg, i = np.abs(d[:, 0]), np.abs(d[:, 1])
        vth = vg[np.argmax(i >= 100e-9 * 1.0 / 0.15)]
        isat = abs(float(re.findall(r"i\(vd\)\s*=\s*([-\d.eE+]+)", out)[-1]))
        print(f"{t}_{c}: Vth {vth:.3f} V  Idsat {isat*1e6:.1f} uA/um")
    lines = [f'.lib "{LIB}" {c}', "Vdd vdd 0 1.8"]
    for j in range(11):
        o = f"n{(j+1)%11}"
        lines += [fet(f"XP{j}", o, f"n{j}", "vdd", "vdd", "pfet", 2.0), fet(f"XN{j}", o, f"n{j}", "0", "0", "nfet", 1.0)]
    lines.append(".ic v(n0)=0")
    sp(f"ring_{c}", "\n".join(lines), "tran 2p 40n uic\nwrdata ring_" + c + ".txt v(n0) i(Vdd)")
    d = np.loadtxt(f"ring_{c}.txt"); t, v, i = d[:, 0], d[:, 1], d[:, 3]
    up = [t[k] for k in range(len(t) - 1) if v[k] < 0.9 <= v[k+1] and t[k] > 10e-9]
    T = (up[-1] - up[0]) / (len(up) - 1); m = (t >= up[0]) & (t < up[-1])
    P = np.trapezoid(np.abs(i[m]), t[m]) * 1.8 / (up[-1] - up[0])
    print(f"ring_{c}: f {1e-9/T:.2f} GHz  t_stage {T/22*1e12:.1f} ps  P {P*1e6:.0f} uW")
