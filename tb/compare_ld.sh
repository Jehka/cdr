#!/usr/bin/env bash
# Lock-detector head-to-head (phase 2, for the paper). Same closed-loop RTL testbench
# as run_cases.sh; three detectors watch the same phase-detector decisions:
#   new  = design detector (slip detector + reference-clock frequency check)
#   slip = slip detector alone (frequency check forced true)
#   vb   = mid-term vote-balance detector
# Truth per 512-cycle window from the lock-independent BER monitor.
# Output: run3/ld_compare.csv
set -e
cd "$(dirname "$0")/.." && mkdir -p run3 && cd run3
# BIN / OUT: run a prebuilt variant (e.g. a different RUN_TH) into another csv
BIN=${BIN:-./obj_dir/tb_cdr}
OUT=${OUT:-ld_compare.csv}
if [ "$BIN" = ./obj_dir/tb_cdr ]; then
verilator --binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style --top-module tb_cdr -I../tb \
          ../tb/tb_cdr.v ../tb/lock_detect_vb.v ../rtl/*.v -o tb_cdr > verilator_build.log 2>&1
fi
T=${T_END:-40e6}
echo "case,group,args,windows,bad,new_fl,new_ml,slip_fl,slip_ml,vb_fl,vb_ml,end_new,end_slip,end_vb,tb_bits,tb_errors" > $OUT
run() {   # name, group, args...
  local name=$1 grp=$2; shift 2
  out=$($BIN +T_END=$T "$@" | grep -E "LDCMP|TB monitor")
  l=$(echo "$out" | grep LDCMP | sed 's/LDCMP //; s/[a-z_]*=//g; s/ /,/g')
  tb=$(echo "$out" | sed -n 's/.*bits=\([0-9]*\) errors=\([0-9]*\)$/\1,\2/p')
  echo "$name,$grp,\"$*\",$l,$tb" | tee -a $OUT
}
# clean locks (truth: all windows good)
run tt        clean +PROC=1.0
run ss        clean +PROC=0.7
run ff        clean +PROC=1.4
run gen2_tt   clean +GEN2=1 +PROC=1.0
run ppm_p300  clean +DATA_PPM=300 +REF_PPM=-300
# data off frequency: the loop slips cycles (truth: windows with errors)
for p in 5000 -5000 8000 -8000 10000 -10000 12000 -12000 15000 -15000 20000 -20000 25000 -25000 30000 -30000; do
  run off_$p offset +DATA_PPM=$p
done
# sinusoidal jitter at several amplitudes and frequencies
for a in 0.3 0.4 0.5 0.6 0.7; do for f in 1e5 1e6 3e6; do
  run sj_${a}_$f jitter +SJ_UI=$a +SJ_F=$f
done; done
# heavy random jitter
for r in 10 20 30; do run rj_$r jitter +RJ_PS=$r; done
# Gen2: offsets and jitter (phase 2: the slip threshold is per rate, 16 decisions at Gen2)
for p in 5000 -5000 10000 -10000 15000 -15000 20000 -20000 25000 -25000; do
  run g2_off_$p g2offset +GEN2=1 +DATA_PPM=$p
done
for a in 0.3 0.5 0.7; do for f in 1e6 3e6; do run g2_sj_${a}_$f g2jitter +GEN2=1 +SJ_UI=$a +SJ_F=$f; done; done
