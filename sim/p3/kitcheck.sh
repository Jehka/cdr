#!/bin/bash
# Phase 3 kit check: does each kit load and simulate, and how fast is it?
# Runs on the lab server. Usage:  bash kitcheck.sh      (results in ~/oshio/cdr/kitcheck)
# For each kit and corner: an 11-stage inverter ring (fan-out of 1).
# Prints frequency, delay per stage and power. Never touches the shared cds.lib or dotfiles.
F=/home/install/FOUNDRY
OUT=~/oshio/cdr/kitcheck; mkdir -p $OUT; cd $OUT
which spectre >/dev/null 2>&1 || { echo "spectre not on PATH: start with ~/oshio/cds.sh first"; exit 1; }

# kit | corner | include lines | supply | n-device line | p-device line
ring() { # name vdd incl nmos pmos
  local name=$1 vdd=$2 incl=$3 nm=$4 pm=$5 topt=$6 flat=$7 cl=$8
  {
    echo "simulator lang=spectre"
    echo "global 0"
    echo "opts options redefinedparams=warning"
    printf '%b\n' "$incl"
    if [ "$flat" = 1 ]; then   # inverters written out at top level, no subcircuit
      for i in $(seq 0 10); do o=n$(( (i+1) % 11 ))
        echo "mp$i ($o n$i vdd vdd) $pm"; echo "mn$i ($o n$i 0 0) $nm"; done
    else
      echo "subckt cdrinv in out vdd"
      echo "  mp (out in vdd vdd) $pm"
      echo "  mn (out in 0 0) $nm"
      echo "ends cdrinv"
      for i in $(seq 0 10); do echo "x$i (n$i n$(( (i+1) % 11 )) vdd) cdrinv"; done
    fi
    [ -n "$cl" ] && for i in $(seq 0 10); do echo "c$i (n$i 0) capacitor c=$cl"; done
    echo "vdd (vdd 0) vsource dc=$vdd"
    # kick: a 50 ps current pulse into n0 (an ic on n0 left the 180 nm ring stuck)
    echo "ikick (n0 0) isource type=pulse val0=0 val1=1m delay=100p rise=10p fall=10p width=50p period=1"
    echo "tr tran stop=40n maxstep=2p $topt"
    echo "save n0 n1 n2 n5 vdd:p"
  } > $name.scs
  spectre -64 +escchars -format psfascii -raw $name.raw $name.scs > $name.log 2>&1
  python3 - "$name" "$vdd" <<'PY'
import sys, os, glob
name, vdd = sys.argv[1], float(sys.argv[2])
f = glob.glob(f"{name}.raw/tr.tran*")
if not f:
    err = [l.strip() for l in open(f"{name}.log") if "ERROR" in l or "Error" in l][:2]
    print(f"{name:22s} FAILED  {' | '.join(err)}"); sys.exit()
t, v, i = [], [], []; cur = None; vals = False
for line in open(f[0]):
    if line.startswith("VALUE"): vals = True; continue
    if not vals or line.startswith("END"): continue
    p = line.split()
    if len(p) != 2: continue
    k, x = p[0].strip('"'), float(p[1])
    if k == "time": t.append(x)
    elif k == "n0": v.append(x)
    elif "vdd" in k: i.append(x)
n = min(len(t), len(v), len(i)); t, v, i = t[:n], v[:n], i[:n]
th = vdd / 2; up = [t[k] + (th - v[k]) * (t[k+1] - t[k]) / (v[k+1] - v[k]) for k in range(n - 1) if v[k] < th <= v[k+1] and t[k] > 10e-9]
if len(up) < 3:
    last = {}; vals = False
    for line in open(f[0]):
        if line.startswith("VALUE"): vals = True; continue
        p = line.split()
        if vals and len(p) == 2 and p[0].strip('"') in ("n0", "n1", "n2", "n5"): last[p[0].strip('"')] = float(p[1])
    print(f"{name:22s} no oscillation; node voltages at the end:", {k: round(x, 3) for k, x in last.items()}); sys.exit()
T = (up[-1] - up[0]) / (len(up) - 1)
a, b = up[0], up[-1]; e = 0.0
for k in range(n - 1):
    if a <= t[k] < b: e += abs(i[k]) * (t[k+1] - t[k])
P = e * vdd / (b - a)
print(f"{name:22s} f {1e-9/T:7.2f} GHz   t_stage {T/22*1e12:6.1f} ps   P {P*1e6:7.1f} uW  ({P/(1/T)*1e15:6.1f} fJ/cycle)")
PY
}

dcchk() { # 180 nm: inverter transfer curve and on-current, to check the devices behave
  cat > k180_dc.scs <<EOS
simulator lang=spectre
global 0
include "$F/analog/180nm/models/spectre/gpdk.scs" section=NN
mp (out in vdd vdd) pmos1 w=2u l=180n
mn (out in 0 0) nmos1 w=1u l=180n
vdd (vdd 0) vsource dc=1.8
vin (in 0) vsource dc=0
dc1 dc dev=vin param=dc start=0 stop=1.8 step=0.3
save out vdd:p
EOS
  spectre -64 -format psfascii -raw k180_dc.raw k180_dc.scs > k180_dc.log 2>&1
  echo "180 nm inverter, vin 0..1.8 V in 0.3 V steps:"
  python3 - <<'PY'
import glob
f = glob.glob("k180_dc.raw/dc1.dc*")
if not f: print("  DC run failed:", open("k180_dc.log").read()[-400:]); raise SystemExit
vals = False; out = []; cur = []
for l in open(f[0]):
    if l.startswith("VALUE"): vals = True; continue
    p = l.split()
    if vals and len(p) == 2:
        if p[0] == '"out"': out.append(float(p[1]))
        elif "vdd" in p[0]: cur.append(float(p[1]))
print("  vout:", " ".join("%.3f" % v for v in out)); print("  I(vdd) uA:", " ".join("%.1f" % (abs(i)*1e6) for i in cur))
PY
}
echo; echo "=== 11-stage ring, fan-out 1, nominal supply, 27 C ==="
M45=$F/analog/45nm/models/spectre/gpdk045.scs
M18=$F/analog/180nm/models/spectre/gpdk.scs
MFF=$F/cds_ff_mpt_v_0.5/models/spectre/cds_ff_mpt.scs
MFFM=$F/cds_ff_mpt_v_0.5/models/spectre/cds_ff_mpt_mosfet.scs
# 180 nm: the ring stays at its mid-rail point (~0.8 V on every node) even with 5 fF per node and a
# current kick, while the device capacitances are present (capmod=2, cgso/cgdo, cj, cjsw). Something
# in the 180 nm include stops the transient from moving. Isolate it:
#  A) 180 nm transistors from nmos1.scs/pmos1.scs only (no other gpdk.scs files)
#  B) the working 45 nm ring with the full 180 nm gpdk.scs also included (devices unused)
D18=$F/analog/180nm/models/spectre
ring k180_onlymos_NN 1.8 "include \"$D18/nmos1.scs\" section=nom\ninclude \"$D18/pmos1.scs\" section=nom" "nmos1 w=1u l=180n" "pmos1 w=2u l=180n" "" 1 5f
ring k45_plus180inc_tt 1.1 "include \"$M45\" section=tt\ninclude \"$M18\" section=NN" "g45n1svt w=400n l=45n" "g45p1svt w=800n l=45n"
echo "--- 180 nm ring log, transient part:"
grep -i -E "tran|step|time =|notice|warn|error|ic |initial" k180_onlymos_NN.log | head -15
echo "--- non-model statements in the 180 nm include files:"
for f in $D18/gpdk.scs $D18/mos25gen.scs $D18/cmodel.scs $D18/rfmos.scs $D18/snacapacitor.scs; do
  echo "== $(basename $f)"; grep -v -E "^ *(\+|\*|//|$)" $f | grep -v -E "^ *(model|section|endsection|include|inline|subckt|ends|parameters|statistics|process|vary|truncate|mismatch|\}|\{)" | head -8; done
for c in tt ss ff; do
  ring k45_core_$c 1.1 "include \"$M45\" section=$c" "g45n1svt w=400n l=45n" "g45p1svt w=800n l=45n"; done
for c in tt ss ff; do
  ring k45_18v_$c 1.8 "include \"$M45\" section=$c" "g45n2svt w=1u l=150n" "g45p2svt w=2u l=150n"; done
for c in tt ss ff; do
  ring kff_core_$c 0.8 "include \"$MFF\" section=$c" "cds_ff_mpt_n1svt nfin=4 l=20n" "cds_ff_mpt_p1svt nfin=4 l=20n"; done
echo; echo "logs and netlists: $OUT"
