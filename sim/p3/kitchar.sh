#!/bin/bash
# Phase 3 (45 nm): transistor characterisation, to decide which devices the VCO goes on.
#  - Vth (constant current, 100 nA x W/L at |Vds| = 50 mV) and saturation current per um
#    (|Vgs| = |Vds| = supply), for the 1.1 V core and 1.8 V thick-oxide devices, tt/ss/ff
#  - 11-stage ring on the 1.8 V devices at their real minimum length (280 nm; the first
#    kit check used 150 nm, below the 1.8 V device minimum)
# Usage (Cadence shell or any shell with spectre on PATH):  bash kitchar.sh
F=/home/install/FOUNDRY; M45=$F/analog/45nm/models/spectre/gpdk045.scs
OUT=~/oshio/cdr/kitchar; mkdir -p $OUT; cd $OUT
which spectre >/dev/null 2>&1 || { echo "spectre not on PATH: start with ~/oshio/cds.sh first"; exit 1; }

dev() { # name corner model type(n/p) W L vdd
  local name=$1 c=$2 m=$3 t=$4 w=$5 l=$6 vdd=$7
  local s=1; [ $t = p ] && s=-1
  # spectre dc sweeps one parameter per analysis: do the linear-region sweep, then a point at saturation
  cat > $name.scs <<EOS
simulator lang=spectre
global 0
opts options redefinedparams=warning
include "$M45" section=$c
parameters vg=0 vd=$(awk "BEGIN{print $s*0.05}")
m1 (d g 0 0) $m w=$w l=$l
vgs (g 0) vsource dc=vg
vds (d 0) vsource dc=vd
lin dc param=vg start=0 stop=$(awk "BEGIN{print $s*$vdd}") step=$(awk "BEGIN{print $s*0.005}")
alt1 alter param=vd value=$(awk "BEGIN{print $s*$vdd}")
alt2 alter param=vg value=$(awk "BEGIN{print $s*$vdd}")
sat dc
save vds:p
EOS
  spectre -64 -format psfascii -raw $name.raw $name.scs > $name.log 2>&1
  python3 - "$name" "$w" "$l" "$t" <<'PY'
import sys, glob
name = sys.argv[1]
def num(x): return float(x[:-1]) * {"u": 1e-6, "n": 1e-9}[x[-1]] if x[-1] in "un" else float(x)
W, L = num(sys.argv[2]), num(sys.argv[3])
def vals(f, key):
    out, xs, on = [], [], False
    for line in open(f):
        if line.startswith("VALUE"): on = True; continue
        p = line.split()
        if on and len(p) == 2:
            k = p[0].strip('"')
            if k == "vg": xs.append(float(p[1]))
            elif k == key: out.append(float(p[1]))
    return xs, out
fl = glob.glob(f"{name}.raw/lin.dc*"); fs = glob.glob(f"{name}.raw/sat.dc*") or glob.glob(f"{name}.raw/sat*")
if not fl:
    print(f"{name:20s} FAILED:", [x.strip() for x in open(f"{name}.log") if "ERROR" in x][:1]); sys.exit()
vg, i = vals(fl[0], "vds:p"); i = [abs(x) for x in i]
it = 100e-9 * W / L
vth = next((abs(vg[k]) for k in range(len(i)) if i[k] >= it), float("nan"))
isat = float("nan")
if fs:
    _, s = vals(fs[0], "vds:p")
    if s: isat = abs(s[-1])
print(f"{name:20s} Vth {vth:6.3f} V   Idsat {isat / (W * 1e6) * 1e6:7.1f} uA/um")
PY
}

echo "=== devices: W = 1 um, minimum L, tt / ss / ff ==="
for c in tt ss ff; do
  dev n1v_$c $c g45n1svt n 1u 45n 1.1
  dev p1v_$c $c g45p1svt p 1u 45n 1.1
  dev n2v_$c $c g45n2svt n 1u 280n 1.8
  dev p2v_$c $c g45p2svt p 1u 280n 1.8
done

echo; echo "=== 11-stage ring, 1.8 V devices at L = 280 nm (fan-out 1) ==="
for c in tt ss ff; do
  cat > ring2v_$c.scs <<EOS
simulator lang=spectre
global 0
opts options redefinedparams=warning
include "$M45" section=$c
$(for i in $(seq 0 10); do o=n$(( (i+1) % 11 )); echo "mp$i ($o n$i vdd vdd) g45p2svt w=2u l=280n"; echo "mn$i ($o n$i 0 0) g45n2svt w=1u l=280n"; done)
ikick (n0 0) isource type=pulse val0=0 val1=1m delay=100p rise=10p fall=10p width=50p period=1
vdd (vdd 0) vsource dc=1.8
tr tran stop=40n maxstep=2p
save n0 vdd:p
EOS
  spectre -64 -format psfascii -raw ring2v_$c.raw ring2v_$c.scs > ring2v_$c.log 2>&1
  python3 - ring2v_$c 1.8 <<'PY'
import sys, glob
name, vdd = sys.argv[1], float(sys.argv[2])
f = glob.glob(f"{name}.raw/tr.tran*")
if not f: print(name, "FAILED"); sys.exit()
t, v, i, on = [], [], [], False
for line in open(f[0]):
    if line.startswith("VALUE"): on = True; continue
    p = line.split()
    if not on or len(p) != 2: continue
    k, x = p[0].strip('"'), float(p[1])
    if k == "time": t.append(x)
    elif k == "n0": v.append(x)
    elif "vdd" in k: i.append(x)
n = min(len(t), len(v), len(i)); th = vdd / 2
up = [t[k] for k in range(n - 1) if v[k] < th <= v[k + 1] and t[k] > 10e-9]
if len(up) < 3: print(f"{name:20s} no oscillation"); sys.exit()
T = (up[-1] - up[0]) / (len(up) - 1)
e = sum(abs(i[k]) * (t[k + 1] - t[k]) for k in range(n - 1) if up[0] <= t[k] < up[-1])
P = e * vdd / (up[-1] - up[0])
print(f"{name:20s} f {1e-9 / T:6.2f} GHz   t_stage {T / 22 * 1e12:6.1f} ps   P {P * 1e6:7.1f} uW")
PY
done
echo "files: $OUT"
