#!/bin/bash
# Run one of the Phase 3 scripts on the Cadence server in a single step:
#   ~/cdr_pdk_docs/go.sh kitchar.sh
# It copies ~/cdr_pdk_docs/*.sh to the server (~/oshio/), runs the script there with the
# Cadence environment loaded, and saves everything it prints to ~/cdr_pdk_docs/out/<script>.log
# (Claude reads that file directly, so there is nothing to paste).
# Needs: VPN up, and the "cadence" entry in ~/.ssh/config (key login, no password prompt).
set -e
s=${1:?usage: go.sh <script.sh>}
D=~/cdr_pdk_docs; mkdir -p $D/out
scp -q $D/*.sh cadence:oshio/
ssh cadence "csh -c 'source /home/install/cshrc >& /dev/null; bash ~/oshio/$s'" 2>&1 | tee $D/out/${s%.sh}.log
echo "saved: $D/out/${s%.sh}.log"
