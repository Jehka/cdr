* dev_p_ss
.lib "/home/claude/cdr/sim/mini_lib.spice" ss
X1 d g 0 0 sky130_fd_pr__pfet_01v8 W=1.0 L=0.15 ad=0.29 as=0.29 pd=2.58 ps=2.58
Vg g 0 0
Vd d 0 -0.05
.control
set filetype=ascii
dc Vg 0 -1.8 -0.005
wrdata dev_p_ss.txt i(Vd)
alter Vd -1.8
alter Vg -1.8
op
print i(Vd)
.endc
.end
