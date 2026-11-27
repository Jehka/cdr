#!/usr/bin/env bash
# Closed-loop RTL regression: frequency acquisition + lock detect, Icarus Verilog.
# Writes run2/results.csv and keeps each case's log as run2/log_<case>.csv
#   tb/run_cases.sh                 Icarus Verilog (reference)
#   SIM=verilator tb/run_cases.sh   Verilator 5 (--timing), results in run2/results_verilator.csv
set -e
cd "$(dirname "$0")/.." && mkdir -p run2 && cd run2
SIM=${SIM:-icarus}
if [ "$SIM" = verilator ]; then
  verilator --binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style --top-module tb_cdr -I../tb \
            ../tb/tb_cdr.v ../tb/lock_detect_vb.v ../rtl/*.v -o tb_cdr > verilator_build.log 2>&1
  SIMCMD="./obj_dir/tb_cdr"; RES=results_verilator.csv
else
  iverilog -g2012 -I ../tb -o tb.vvp ../tb/tb_cdr.v ../tb/lock_detect_vb.v ../rtl/*.v
  SIMCMD="vvp -n tb.vvp"; RES=results.csv
fi
echo "case,args,track_us,lock_us,final_locked,unlocks,tb_bits,tb_errors,band,vco_ghz,expect" > $RES
run() {   # name, expectation, args...
  local name=$1 expect=$2; shift 2
  out=$($SIMCMD "$@" | grep -vE "VCD|Info")
  trk=$(echo "$out" | sed -n 's/TRACK (frequency acquired) at \([0-9.]*\) us.*/\1/p')
  lk=$(echo "$out"  | sed -n 's/LOCK acquired at \([0-9.]*\) us.*/\1/p')
  fl=$(echo "$out"  | sed -n 's/^locked=\([0-9x]*\) .*/\1/p')
  un=$(echo "$out"  | sed -n 's/.*unlock events after first lock=\([0-9]*\).*/\1/p')
  tb=$(echo "$out"  | sed -n 's/.*bits=\([0-9]*\) errors=\([0-9]*\)$/\1,\2/p' | tail -1)
  bd=$(echo "$out"  | sed -n 's/^final: band \([0-9]*\) .*VCO \([0-9.]*\) GHz.*/\1,\2/p')
  [ "$SIM" = icarus ] && cp cdr_log.csv log_$name.csv
  echo "$name,\"$*\",${trk:-none},${lk:-none},$fl,$un,$tb,$bd,$expect" | tee -a $RES
}
# --- frequency acquisition across corners and VCO offsets (Gen1) ---
run tt            "lock, 0 errors"   +PROC=1.0
run ss            "lock, 0 errors"   +PROC=0.7
run ff            "lock, 0 errors"   +PROC=1.4
run tt_plus5pct   "lock, 0 errors"   +PROC=1.0 +VCO_PPM=50000
run ss_minus5pct  "lock, 0 errors"   +PROC=0.7 +VCO_PPM=-50000
run ff_plus5pct   "lock, 0 errors"   +PROC=1.4 +VCO_PPM=50000
# --- mid-term bug 1: VCO 2 % off used to give a false lock with 1,479 errors ---
run vco_off_2pct  "lock, 0 errors"   +VCO_PPM=-20000
# --- data really 2 % away from the reference: must NOT report lock ---
run data_off_2pct "no lock"          +DATA_PPM=20000
run data_off_m2pct "no lock"         +DATA_PPM=-20000
run data_off_1p2pct "no lock"        +DATA_PPM=-12000
run data_off_3pct "no lock (known limit)" +DATA_PPM=30000
# --- PCIe +/-300 ppm between data and reference ---
run ppm_p300      "lock, 0 errors"   +DATA_PPM=300 +REF_PPM=-300
run ppm_m300      "lock, 0 errors"   +DATA_PPM=-300 +REF_PPM=300
run ppm_m5600     "lock, 0 errors"   +DATA_PPM=-5600
# --- mid-term bug 2: 0.4 UI SJ used to drop the lock flag while data was fine ---
run sj_0p4        "lock held"        +SJ_UI=0.4
run sj_0p4_100k   "lock held"        +SJ_UI=0.4 +SJ_F=1e5
run sj_0p5        "lock held"        +SJ_UI=0.5
run sj_0p4_ss     "lock held"        +SJ_UI=0.4 +PROC=0.7
run sj_0p5_ff     "lock held"        +SJ_UI=0.5 +PROC=1.4
# --- controls: the checks are not passing blindly ---
run no_loop       "errors"           +KP=0 +PUMP=0 +DV_BB=0
run bit_flip      "errors > 0"       +FLIP_AT=40000
# --- Gen2 (5 GT/s) ---
run gen2_tt       "lock, 0 errors"   +GEN2=1 +PROC=1.0
run gen2_ss       "lock, 0 errors"   +GEN2=1 +PROC=0.7
run gen2_ff       "lock, 0 errors"   +GEN2=1 +PROC=1.4
