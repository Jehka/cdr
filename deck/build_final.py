"""End-term deck: same UPES template and styling as the mid-term deck, one plot and one message
per slide. usage: python3 build_final.py <proposal.pptx> <out.pptx>"""
import copy, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pptx_helpers import *          # noqa: F401,F403
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from lxml import etree

SRC, DST = sys.argv[1], sys.argv[2]
IMG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "final") + "/"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
prs = Presentation(SRC)

def clone_to(src, pos, keep_ids):
    new = prs.slides.add_slide(src.slide_layout)
    for sh in list(new.shapes): sh._element.getparent().remove(sh._element)
    for sh in src.shapes:
        if sh.shape_id not in keep_ids: continue
        el = copy.deepcopy(sh._element)
        blip = el.find(f".//{{{A}}}blip")
        if blip is not None:
            part = src.part.related_part(blip.get(RID))
            blip.set(RID, new.part.relate_to(part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"))
        new.shapes._spTree.append(el)
    lst = prs.slides._sldIdLst; ids = list(lst)
    lst.remove(ids[-1]); lst.insert(pos, ids[-1])
    return new

def delete_slide(slide):
    lst = prs.slides._sldIdLst
    for sid in list(lst):
        if prs.part.related_part(sid.rId) is slide.part:
            prs.part.drop_rel(sid.rId); lst.remove(sid); return

orig = list(prs.slides)
TEMPLATE = orig[3]
KEEP = {149, 150, 151, 152}
TEALC, ORC, NAVC = TEAL, ORANGE, NAVY
loop = json.load(open(IMG + "loop_rows.json"))

RESULTS = [
    dict(kick="4. RESULTS · VCO · NGSPICE", title="The VCO now covers Gen1 and Gen2 at every corner",
         img="01_bands.png",
         tiles=[("16 bands", "coarse tuning steps; the control voltage fine-tunes inside a band", NAVC),
                ("105 / 105", "simulated points oscillate, all corners", TEALC),
                ("270.0 ± 0.2°", "I/Q phase (ideal 270°): clean quadrature", TEALC)],
         means="Mid-term: Gen2 failed at the slow corner. Band switching fixed it: every corner now has bands that reach both rates, with overlap between neighbours.",
         how="ngspice transients · 16 bands × 7 control voltages × 3 corners · slow = −10 % VDD, 85 °C · fast = +10 % VDD, −40 °C",
         notes="""- Each bar is one band at one corner: the frequency range the control voltage covers inside that band.
- The orange lines are what we need: 1.25 GHz for Gen1, 2.5 GHz for Gen2. Every corner has bands crossing both lines.
- At the mid-term the slow corner topped out at 1.79 GHz. Band switching is what fixed it.
- The VCO is now two stages with four outputs, a quarter cycle apart. The phase detector needs those four phases, and they sit within 0.2 degrees of ideal."""),
    dict(kick="4. RESULTS · CHARGE PUMP · NGSPICE", title="The new charge pump's UP and DN currents match within 2 %",
         img="02_pump.png",
         tiles=[("1.2 %", "built-in mismatch, worst corner (was 24.7 %)", TEALC),
                ("σ 0.8 %", "random mismatch, 200-run Monte Carlo (was 2.4 %)", TEALC),
                ("60°", "worst-case stability margin of its internal amplifier loop", TEALC)],
         means="A replica amplifier forces both current sources to see the same voltage, so UP and DN match by construction. Each pulse now delivers the charge it should.",
         how="ngspice DC sweeps at 5 corners · 200-run Monte Carlo · 400 ps pulses into the loop filter · log scale",
         notes="""- The mid-term pump was 24.7 % off at its worst corner and dumped about five times too much charge per pulse.
- The new pump uses a replica amplifier so both current sources see the same voltage. Built-in mismatch is now 1.2 % worst case, random mismatch 0.8 %.
- Each pulse now delivers within a few percent of the ideal charge. Note the log scale."""),
    dict(kick="5. RESULTS · FULL LOOP · TRANSISTOR LEVEL", title="The full transistor-level loop locks at all six corners",
         img="03_loop.png",
         tiles=[("6 / 6", "corners lock and hold, Gen1 and Gen2", TEALC),
                ("0.8–1.6 µs", "to lock from the frequency loop's hand-over", TEALC),
                ("0 errors", "after lock, every corner", TEALC)],
         means="Transistor VCO, transistor charge pump and our Verilog digital core, simulated together. The phase error left after lock is small next to the 400 ps (Gen1) or 200 ps (Gen2) bit time.",
         how="ngspice + Verilator co-simulation · PRBS7 data · VCO and pump at transistor level · started near lock (frequency loop already done)",
         notes="""- This is the whole loop at transistor level: our VCO and charge pump in ngspice, and our Verilog digital core compiled with Verilator, simulated together.
- All six cases, Gen1 and Gen2 at three corners, lock and hold with zero errors after lock.
- Each bar is the phase error left after lock. The worst is 24.7 ps, against a 400 ps bit at Gen1.
- These runs start near lock: the frequency loop's acquisition was verified separately, because it takes microseconds that are too slow to simulate at transistor level."""),
    dict(kick="5. RESULTS · LOCK DETECTOR · ICARUS", title="The new lock detector makes far fewer wrong calls",
         img="04_lockdet.png",
         tiles=[("24 %", "false lock while slipping, Gen1 (was 70 %)", TEALC),
                ("8 %", "missed lock under jitter, Gen1 (was 50 %)", TEALC),
                ("0 %", "missed lock under jitter, Gen2 (was 83 %)", TEALC)],
         means="The lock detector tells the system when the recovered data can be trusted. The new one watches for cycle slips instead of counting early and late votes.",
         how="Icarus Verilog · 55 cases (frequency offsets, sinusoidal and random jitter, corners) · judged per 512-cycle window against a bit-error checker",
         notes="""- The lock detector's job is to say when the data coming out can be trusted.
- The mid-term one balanced early and late votes. It said 'locked' while slipping 70 % of the time, and dropped lock under jitter half the time.
- The new one looks for cycle slips. False lock while slipping is down to 24 %, missed lock under jitter to 8 % at Gen1 and 0 % at Gen2.
- One honest weakness: at Gen2, slow slips are still often missed. That's in our list of limits."""),
    dict(kick="5. RESULTS · JITTER TOLERANCE · CO-SIMULATION", title="The loop tolerates 0.3 UI of jitter at any frequency",
         img="05_jtol.png",
         tiles=[("≥ 3 UI", "tolerated at low jitter frequencies", TEALC),
                ("0.3 UI", "floor at 10–30 MHz, both rates", NAVC),
                ("0 errors", "pass rule: no bit errors and phase error < 0.45 UI", NAVC)],
         means="Slow jitter is tracked, so large amounts pass. Fast jitter can't be tracked, so tolerance falls to what the eye itself can absorb.",
         how="ngspice + Verilator co-simulation · VCO from the transistor-level frequency table · sinusoidal jitter swept in amplitude at each frequency",
         notes="""- Jitter tolerance: the largest sinusoidal jitter at each frequency that still gives zero errors.
- At low frequency the loop follows the jitter, so it tolerates 3 UI and more.
- Above about 10 MHz the loop can't follow, and tolerance settles at 0.3 UI for both Gen1 and Gen2.
- These runs use the VCO's measured transistor-level behaviour as a table, with our real digital core."""),
    dict(kick="5. RESULTS · TRANSFER FUNCTION · CO-SIMULATION", title="The loop follows slow jitter and filters fast jitter",
         img="10_jtf.png",
         tiles=[("0 dB", "up to 3–10 MHz: the clock follows the data's jitter, so no bits are missed", TEALC),
                ("rolls off", "above that, fast jitter is not copied onto the clock", NAVC),
                ("amplitude-dependent", "bigger jitter → lower corner: a bang-bang loop has a slew limit", ORC)],
         means="This is the loop's transfer function, measured: how much input jitter reaches the recovered clock. Following slow jitter keeps the sampling point centred; ignoring fast jitter keeps the clock clean.",
         how="ngspice + Verilator co-simulation, typical corner · VCO from the transistor-level table · sinusoidal jitter on PRBS7 data, fitted at its frequency",
         notes="""- The transfer function answers: if the incoming data wobbles in time, how much of that wobble appears on our recovered clock?
- At low frequency the answer is all of it, 0 dB. That's what we want: the clock follows the data, so we keep sampling in the middle of each bit.
- At high frequency the loop can't follow, so the jitter is filtered out of the clock.
- Our loop is a bang-bang loop. It corrects the phase in fixed steps, so the corner depends on how big the jitter is: bigger jitter, lower corner. That's why there are two curves per rate."""),
    dict(kick="5. RESULTS · POWER · TRANSISTOR LEVEL", title="0.17–0.23 mW per Gbps for the analog core",
         img="06_power.png",
         tiles=[("479 µW", "Gen1, typical: 2.5 Gb/s", TEALC),
                ("852 µW", "Gen2, typical: 5 Gb/s, twice the bits per second", TEALC),
                ("0.19 pJ/bit", "mW per Gbps = energy per bit; lets Gen1 and Gen2 be compared fairly", TEALC)],
         means="Power (W = J/s) rises at Gen2 because the VCO switches twice as often. Dividing by the data rate gives energy per bit, which stays at 0.17–0.23 pJ/bit across all six cases.",
         how="Average supply current in the locked transistor-level loop · includes the on-chip bias generator",
         notes="""- This is the analog core's power while locked: VCO, charge pump and the on-chip bias generator.
- 479 microwatts at Gen1 typical, 852 at Gen2. Divided by the data rate that is 0.17 to 0.23 milliwatts per gigabit per second.
- The digital core isn't in this number yet; we'll add it after synthesis in the target process."""),
    dict(kick="6. PHASE 3 · CADENCE · 45 nm", title="Why the VCO moves to 45 nm core transistors",
         img="07_kits.png",
         tiles=[("10 ps", "45 nm core delay per stage, slow corner", TEALC),
                ("40.7 ps", "45 nm 1.8 V devices, slow corner: too slow", ORC),
                ("15×", "less energy per cycle on core devices", TEALC)],
         means="The 1.8 V devices are 20 % slower than the ones we designed on, too slow for Gen2. So the VCO goes on core devices; the charge pump stays at 1.8 V.",
         how="Spectre on the lab server · 11-stage inverter ring, fan-out 1 · bar = fast to slow corner, circle = typical",
         notes="""- We measured how fast each kit's transistors are with the same small ring oscillator.
- The 45 nm 1.8 volt transistors are 20 % slower than the ones our VCO was designed on, and our design had only 6 % spare at the slow corner. So a straight copy would fail Gen2.
- The 45 nm core transistors are three to four times faster and use 15 times less energy per cycle. So the VCO goes on core transistors at 1.1 volts, and the charge pump stays on 1.8 volt transistors where it has headroom."""),
    dict(kick="6. PHASE 3 · CADENCE · 45 nm", title="The 45 nm VCO uses about a third of the power",
         img="08_vco45_power.png",
         tiles=[("131–182 µW", "Gen1, all corners (was 403–557)", TEALC),
                ("209–279 µW", "Gen2, all corners (was 770–840)", TEALC),
                ("270 ± 5°", "clean quadrature up to 2.9 GHz, slow corner", TEALC)],
         means="Faster transistors need less current for the same frequency. The comparison is indicative: the new numbers don't yet include the bias generator or layout wiring.",
         how="Spectre · 1.1 V ± 10 % · VCO with its control-voltage-to-current converter · Phase 1–2 VCO numbers include its bias generator",
         notes="""- Same VCO design, now on 45 nanometre core transistors.
- At Gen1 it uses 131 to 182 microwatts against 400 to 560 before. At Gen2, 209 to 279 against 770 to 840.
- To be fair, the new numbers don't include the bias generator yet, and layout will add wiring. Even so, the saving is large.
- Getting here took five sizing rounds. What limited the slow corner was the inverters' drive strength."""),
    dict(kick="6. PHASE 3 · CADENCE · 45 nm", title="Both rates land mid-range of the control voltage",
         img="09_vco45_vctrl.png",
         tiles=[("0.75–1.03 V", "control voltage at the target, every case", TEALC),
                ("0.64–0.76", "GHz/V gain at Gen1, same as the Phase 1–2 VCO", TEALC),
                ("1.1–1.5", "GHz/V gain at Gen2", NAVC)],
         means="With the band chosen by the frequency loop, the control voltage sits near the middle of its 0.6–1.2 V range, leaving room to track drift both ways.",
         how="Spectre · control voltage drives a 1.8 V converter that feeds current into the 1.1 V VCO · band picked at 0.9 V",
         notes="""- Now the VCO is driven the way the loop will drive it: through the control voltage and a converter on the 1.8 volt side.
- In every case the target frequency is reached between 0.75 and 1.03 volts, the middle of the range.
- The gain at Gen1 matches the VCO our loop was verified with. Our first converter gave three to five times more gain, so we halved its slope."""),
]

BY = {R["img"]: R for R in RESULTS}
MAIN = ["03_loop.png", "10_jtf.png", "06_power.png", "08_vco45_power.png"]
BACKUP = ["01_bands.png", "02_pump.png", "04_lockdet.png", "05_jtol.png", "07_kits.png", "09_vco45_vctrl.png"]
BY["06_power.png"]["kick"] = "5. RESULTS · POWER · TRANSISTOR LEVEL"
BY["08_vco45_power.png"]["kick"] = "6. PHASE 3 · CADENCE · 45 nm"
for k in BACKUP: BY[k]["kick"] = "BACKUP · " + BY[k]["kick"].split("·", 1)[1].strip()
def new(): return clone_to(TEMPLATE, len(prs.slides._sldIdLst), KEEP)
PROB, ARCH, FIX = new(), new(), new()
MAIN_S = [new() for _ in MAIN]; NEXT = new(); BACK_S = [new() for _ in BACKUP]
for sl in orig[2:6]: delete_slide(sl)
def reorder(seq):
    lst = prs.slides._sldIdLst; by = {}
    for sid in list(lst): by[prs.part.related_part(sid.rId)] = sid; lst.remove(sid)
    for sl in seq: lst.append(by.pop(sl.part))
    for sid in by.values(): lst.append(sid)
slides = [FIX] + MAIN_S + [NEXT]
RESULTS_ORDER = [BY[k] for k in MAIN]
def stat(sl, x, y, w, h, big, small, color):
    box(sl, x, y, w, h, CARD, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    box(sl, x, y + 0.14, 0.07, h - 0.28, color)
    text(sl, x + 0.25, y + 0.1, w - 0.35, 0.48, [[head(big, 21, color)]], anchor=MSO_ANCHOR.MIDDLE)
    text(sl, x + 0.25, y + 0.56, w - 0.35, h - 0.6, [[body(small, 11, INK)]])

def result(sl, R):
    clear(sl, KEEP)
    set_text(by_id(sl, 151), R["kick"]); set_text(by_id(sl, 152), R["title"])
    sl.shapes.add_picture(IMG + R["img"], Inches(0.85), Inches(1.5), height=Inches(4.3))
    text(sl, 0.85, 5.86, 8.3, 0.26, [[body("How: " + R["how"], 10, MUTED, italic=True)]])
    for i, (big, small, col) in enumerate(R["tiles"]):
        stat(sl, 9.5, 1.5 + i * 1.02, 3.28, 0.92, big, small, col)
    box(sl, 9.5, 4.6, 3.28, 1.5, WARM, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(sl, 9.72, 4.72, 2.9, 1.3, [[body("What it means", 11, ORANGE, True)],
                                     {"runs": [body(R["means"], 11, INK)], "space_before": 3, "line": 1.0}])
    notes(sl, R["notes"])

# slide 3 (index 3): mid-term findings -> what we did
fx = slides[0]
clear(fx, KEEP)
set_text(by_id(fx, 151), "4. SINCE THE MID-TERM"); set_text(by_id(fx, 152), "Every mid-term finding is fixed")
rows = [("Gen2 failed at the slow corner", "16-band VCO with quadrature outputs", "Gen1 + Gen2 at all corners"),
        ("Charge pump 7–25 % mismatch, 4–5× charge", "Replica-biased current-steering pump", "1.2 % worst, σ 0.8 %"),
        ("Lock detector false-locked; pull-in only ±1 %", "Reference-clock frequency loop + slip detector", "false lock 70 → 24 %"),
        ("Bias circuit was 57 % of VCO power", "Leaner on-chip bias generator", "0.17–0.23 mW/Gbps"),
        ("Loop shown only as a model", "Full loop at transistor level", "locks at 6/6 corners, 0 errors")]
text(fx, 0.85, 1.45, 3.9, 0.35, [[head("Mid-term finding", 14, ORANGE)]])
text(fx, 4.95, 1.45, 4.3, 0.35, [[head("What we did", 14, NAVY)]])
text(fx, 9.45, 1.45, 3.3, 0.35, [[head("Result now", 14, TEAL)]])
y = 1.9
for p_, f_, r_ in rows:
    box(fx, 0.85, y, 11.93, 0.72, CARD, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(fx, 1.05, y, 3.7, 0.72, [[body(p_, 12.5, INK)]], anchor=MSO_ANCHOR.MIDDLE)
    text(fx, 4.95, y, 4.3, 0.72, [[body("→  ", 13, ORANGE, True), body(f_, 12.5, NAVY, True)]], anchor=MSO_ANCHOR.MIDDLE)
    text(fx, 9.45, y, 3.2, 0.72, [[body("✓  ", 13, TEAL, True), body(r_, 12.5, TEAL, True)]], anchor=MSO_ANCHOR.MIDDLE)
    y += 0.82
notes(fx, """- These are the five problems we reported at the mid-term, what we did about each, and where it stands now.
- Gen2 is fixed with band switching. The charge pump is redesigned and now matches within 2 %. A frequency loop and a new lock detector replace the old lock logic.
- The bias circuit is leaner, and the whole loop now runs at transistor level, not just as a model.
- The next slides show one result each.""")

for sl, R in zip(MAIN_S, RESULTS_ORDER): result(sl, R)
for sl, k in zip(BACK_S, BACKUP): result(sl, BY[k])

# next steps
nx = slides[-1]
clear(nx, KEEP)
set_text(by_id(nx, 151), "7. NEXT STEPS"); set_text(by_id(nx, 152), "Phases 1 and 2 are done; Phase 3 is under way")
text(nx, 0.85, 1.45, 5.6, 0.4, [[head("Done", 16, TEAL)]])
done = ["VCO, charge pump, bias, loop filter at transistor level", "Digital core: phase detector, frequency loop, lock detector",
        "Full loop locks at all corners, 0 errors after lock", "Process chosen: 45 nm, Cadence flow running",
        "45 nm VCO + converter cover both rates, ~⅓ power"]
y = 1.95
for d_ in done:
    box(nx, 0.85, y, 5.6, 0.62, CARD, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(nx, 1.05, y, 5.3, 0.62, [[body("✓  ", 14, TEAL, True), body(d_, 12.5, INK)]], anchor=MSO_ANCHOR.MIDDLE)
    y += 0.74
text(nx, 6.85, 1.45, 5.9, 0.4, [[head("Next (Phase 3)", 16, ORANGE)]])
nxt = [("Bias generator and charge pump in 45 nm", "1.8 V side"), ("Proportional-path legs and band switches", "1.1 V side"),
       ("Digital core synthesised in 45 nm cells", "+ level shifters"), ("Full loop again, in Spectre", "all corners"),
       ("Layout, DRC/LVS, post-layout simulation", "then write-up / paper")]
y = 1.95
for a_, b_ in nxt:
    box(nx, 6.85, y, 5.93, 0.62, WARM, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(nx, 7.05, y, 3.9, 0.62, [[body(a_, 12.5, INK)]], anchor=MSO_ANCHOR.MIDDLE)
    text(nx, 10.95, y, 1.75, 0.62, [[body(b_, 11.5, NAVY, True)]], anchor=MSO_ANCHOR.MIDDLE)
    y += 0.74
notes(nx, """- Left: what's done. The whole CDR works at transistor level, and the 45 nanometre port has started with the hardest block, the VCO.
- Right: what's next. The bias and charge pump on the 1.8 volt side, the remaining VCO pieces, the digital core in 45 nanometre cells, then the full loop again in Spectre.
- After that, layout and the sign-off checks.""")

# ------------------------------------------------------------------ title, objectives, architecture, references
S = list(prs.slides)
TITLE, OBJ, REF = S[0], S[1], next(x for x in S if any(sh.has_text_frame and sh.text_frame.text.strip().endswith("REFERENCES") for sh in x.shapes))
set_text(by_id(S[0], 87), "UPES DEHRADUN · MAJOR PROJECT · END-TERM REVIEW")
set_text(by_id(S[0], 89), "End-term review: a working transistor-level CDR, and its move to 45 nm")
notes(S[0], """- Good morning. This is our end-term review of the low-power clock recovery IC for PCIe Gen1 and Gen2.
- Since the mid-term we fixed every problem we found, ran the whole loop at transistor level, and started moving the design to the 45 nanometre process in Cadence.
- One result per slide.""")

s = S[1]
clear(s, {98, 99, 100, 101})
set_text(by_id(s, 100), "2. OBJECTIVES")
set_text(by_id(s, 101), "Three objectives: one done, one under way")
STATUS = {"DONE": (TEAL, "FFFFFF", None), "IN PROGRESS": (ORANGE, "FFFFFF", None), "UPCOMING": ("FFFFFF", MUTED, "B8C0CC")}
objs = [("Design and verify the CDR at transistor level", "Against PCIe Gen1/Gen2 targets: VCO, charge pump, digital core, full loop at every corner", "DONE"),
        ("Move the design to 45 nm in Cadence", "VCO and its control converter done; bias, charge pump, full loop next", "IN PROGRESS"),
        ("Layout and sign-off checks", "DRC/LVS-clean layout and post-layout simulation", "UPCOMING")]
y = 1.6
for i, (t_, sub, st) in enumerate(objs, 1):
    up = st == "UPCOMING"
    box(s, 0.85, y, 11.93, 1.2, "FFFFFF" if up else CARD, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True, line=RULE if up else None)
    c = box(s, 1.1, y + 0.36, 0.48, 0.48, "B8C0CC" if up else NAVY, MSO_SHAPE.OVAL)
    text(s, 0, 0, 0, 0, [[body(str(i), 17, "FFFFFF", True)]], anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, shape=c)
    text(s, 1.9, y + 0.2, 8.3, 0.45, [[head(t_, 19)]], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 1.9, y + 0.68, 8.3, 0.35, [[body(sub, 13, MUTED)]])
    f, tc, ln = STATUS[st]
    pill = box(s, 10.6, y + 0.4, 1.95, 0.4, f, MSO_SHAPE.ROUNDED_RECTANGLE, line=ln)
    text(s, 0, 0, 0, 0, [[body(st, 12, tc, True)]], anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, shape=pill)
    y += 1.4
notes(s, """- Three objectives. The first, designing and verifying the CDR at transistor level against the PCIe targets, is done. That includes fixing everything we found at the mid-term.
- The second, moving it to 45 nanometres in Cadence, is under way: the VCO is done there.
- The third, layout and sign-off, comes last.""")

# architecture: redraw the block diagram (the proposal figure predates bands, the frequency loop and the lock detector)
ar = ARCH; clear(ar, KEEP)
set_text(by_id(ar, 151), "3. HOW IT WORKS"); set_text(by_id(ar, 152), "How the CDR recovers the clock from the data")
def blk(sl, x, y, w, h, t1, t2, fill, col=NAVY):
    box(sl, x, y, w, h, fill, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(sl, x + 0.1, y + 0.06, w - 0.2, h - 0.12, [[head(t1, 13, col)], {"runs": [body(t2, 10.5, INK)], "space_before": 2}], anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
def arrow(sl, x1, y1, x2, y2, col=MUTED):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(col); c.line.width = Pt(1.8)
    ln = c.line._get_or_add_ln(); ln.append(etree.fromstring(f'<a:tailEnd xmlns:a="{A}" type="triangle" w="med" len="med"/>'))
Y = 1.75
blk(ar, 0.85, Y, 1.75, 1.0, "Serial data", "2.5 or 5 Gb/s", CARD)
blk(ar, 3.0, Y, 2.15, 1.0, "Phase detector", "samples on 4 clock phases → early / late", WARM, ORANGE)
blk(ar, 5.55, Y, 1.95, 1.0, "Charge pump", "nudges the control voltage", CARD)
blk(ar, 7.9, Y, 1.75, 1.0, "Loop filter", "holds the control voltage", CARD)
blk(ar, 10.05, Y, 2.7, 1.0, "VCO, 16 bands", "4 phases at 1.25 / 2.5 GHz", WARM, ORANGE)
for x1, x2 in ((2.6, 3.0), (5.15, 5.55), (7.5, 7.9), (9.65, 10.05)): arrow(ar, x1, Y + 0.5, x2, Y + 0.5)
# feedback
arrow(ar, 11.4, Y + 1.0, 11.4, Y + 1.35); arrow(ar, 11.4, Y + 1.35, 4.075, Y + 1.35); arrow(ar, 4.075, Y + 1.35, 4.075, Y + 1.0)
text(ar, 5.8, Y + 1.38, 4.0, 0.3, [[body("recovered clock (4 phases) back to the phase detector", 10.5, MUTED, italic=True)]], align=PP_ALIGN.CENTER)
Y2 = 3.55
blk(ar, 3.0, Y2, 3.2, 0.95, "Frequency loop + band search", "uses a reference clock to get close first", CARD, TEAL)
blk(ar, 6.6, Y2, 3.0, 0.95, "Lock detector", "watches for cycle slips → 'data is good'", CARD, TEAL)
blk(ar, 10.05, Y2, 2.7, 0.95, "Recovered data", "two bits per clock (half-rate)", CARD)
cards = [("Analog (transistor level)", "VCO, charge pump, loop filter, bias generator."),
         ("Digital (Verilog)", "Phase detector logic, frequency loop, band search, lock detector."),
         ("Why half-rate", "Two bits per clock cycle, so the VCO runs at half the bit rate and needs half the speed.")]
for i, (t_, b_) in enumerate(cards):
    x = 0.85 + i * 4.03
    box(ar, x, 4.85, 3.85, 1.3, CARD, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(ar, x + 0.22, 4.95, 3.45, 1.15, [[head(t_, 13.5)], {"runs": [body(b_, 11.5, INK)], "space_before": 4}])
notes(ar, """- This is how the CDR works. The phase detector compares data edges with four phases of our own clock and decides 'early' or 'late'.
- Each decision nudges the control voltage through the charge pump and loop filter, and that speeds the VCO up or slows it down. Repeat, and the clock lines up with the data.
- Before that, a frequency loop uses a reference clock and picks one of 16 VCO bands so we start close.
- The lock detector watches for cycle slips and says when the recovered data is good.""")

ref = REF
set_text(next(sh for sh in ref.shapes if sh.has_text_frame and sh.text_frame.text.strip().endswith("REFERENCES")), "8. REFERENCES")
for sh in ref.shapes:
    if not sh.has_text_frame: continue
    for p in list(sh.text_frame.paragraphs):
        if any(k in p.text for k in ("sky130", "SkyWater", "130 nm PDK", "avsdpll")):
            p._p.getparent().remove(p._p)
notes(ref, "- Leave this up during questions.")
pb = PROB; clear(pb, KEEP)
set_text(by_id(pb, 151), "1. THE PROBLEM")
set_text(by_id(pb, 152), "Fast links send data without a clock; the receiver must recover it")
pb.shapes.add_picture(IMG + "00_concept.png", Inches(0.85), Inches(1.45), height=Inches(3.6))
cards = [("Why no clock wire?", "At billions of bits per second a separate clock wire arrives at a slightly different time than the data. PCIe, USB and SATA send only data."),
         ("What a CDR does", "It watches the data's edges, lines up its own clock with them, and samples each bit in the middle."),
         ("Our project", "A low-power CDR for PCIe Gen1 and Gen2: 2.5 and 5 billion bits per second, working at every process corner.")]
for i, (t_, b_) in enumerate(cards):
    x = 0.85 + i * 4.03
    box(pb, x, 5.1, 3.85, 1.12, CARD if i < 2 else WARM, MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    text(pb, x + 0.2, 5.17, 3.5, 1.0, [[head(t_, 13.5, NAVY if i < 2 else ORANGE)], {"runs": [body(b_, 11, INK)], "space_before": 3}])
notes(pb, """- In a PCIe link, the transmitter sends only data, no clock.
- At these speeds a separate clock wire would arrive at a slightly different time from the data, so the receiver has to rebuild the clock from the data itself.
- That's what a clock and data recovery circuit does. It looks at where the data switches, lines its own clock up with that, and samples each bit in the middle, where it's most reliable. The orange dots in the picture.
- Our project is that circuit, for PCIe Gen1 and Gen2, using as little power as possible.""")
reorder([TITLE, PROB, OBJ, ARCH, FIX] + MAIN_S + [NEXT, REF] + BACK_S)
prs.save(DST)
