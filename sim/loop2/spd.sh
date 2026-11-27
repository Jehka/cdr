#!/bin/bash
cd "$(dirname "$0")"
for v in fast reg; do
  ( s=$(date +%s); python3 trloop.py spd_$v corner=tt band=0 vc0=0.862 T=0.5u itrk=1.25 r1=6.25 c1=52 c2=0.1 so=$PWD/cdr_track_cosim_$v.so >/dev/null; echo "$v $(( $(date +%s) - s )) s" ) &
done
wait
