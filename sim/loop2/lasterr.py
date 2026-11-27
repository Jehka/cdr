"""Time of the last bit-error counter change in a trloop VCD: python3 lasterr.py <run name>"""
import re, sys, os
n = sys.argv[1]; s = open(os.path.join("runs", n, n + ".vcd")).read().split("\n")
ids = {m.group(1) for l in s if (m := re.match(r"\$var \S+ \d+ (\S+) err\d", l))}
t = last = 0
for l in s:
    if l.startswith("#"): t = int(l[1:])
    elif len(l) > 1 and l[1:] in ids: last = t
print(n, "last error at %.3f us" % (last * 1e-9))
