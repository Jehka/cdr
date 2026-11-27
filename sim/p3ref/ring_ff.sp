* ring_ff
.lib "/home/claude/cdr/sim/mini_lib.spice" ff
Vdd vdd 0 1.8
XP0 n1 n0 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN0 n1 n0 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP1 n2 n1 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN1 n2 n1 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP2 n3 n2 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN2 n3 n2 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP3 n4 n3 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN3 n4 n3 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP4 n5 n4 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN4 n5 n4 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP5 n6 n5 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN5 n6 n5 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP6 n7 n6 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN6 n7 n6 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP7 n8 n7 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN7 n8 n7 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP8 n9 n8 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN8 n9 n8 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP9 n10 n9 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN9 n10 n9 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
XP10 n0 n10 vdd vdd sky130_fd_pr__pfet_01v8 W=2.0 L=0.15 ad=0.58 as=0.58 pd=4.58 ps=4.58
XN10 n0 n10 0 0 sky130_fd_pr__nfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
.ic v(n0)=0
.control
set filetype=ascii
tran 2p 40n uic
wrdata ring_ff.txt v(n0) i(Vdd)
.endc
.end
