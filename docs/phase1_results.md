# Phase 1 results: fixing the mid-term findings

Low-power CDR for PCIe Gen1/Gen2. Team: Devansh Sharma, Jehkaran Singh, Sambridhi Sinha. Supervisor: Dr. Prashant Kumar.
All work was done collectively. Simulators: ngspice (transistor level, 1.8 V process models, 5 PVT corners),
Icarus Verilog and Verilator (RTL), Yosys (synthesis).

Corners used throughout: TT 1.8 V 27 °C, SS 1.62 V 85 °C, FF 1.98 V −40 °C (plus SF/FS for the charge pump).

## What phase 1 had to fix

The mid-term review left five problems:

| # | Mid-term finding | Phase 1 change | Status |
|---|---|---|---|
| 1 | Lock detector declared lock while the loop slipped cycles (1,479 errors at a 2 % offset) and never declared lock under 0.4 UI jitter. Bang-bang loop pulls in only ±1 %. | Reference-clock frequency acquisition (band search + FLL) and a slip-qualified lock detector, in RTL | Done |
| 2 | VCO reached only 1.76 GHz at SS; Gen2 needs 2.5 GHz | Band-switched VCO with a linear V-to-I bias | Done; full 105-point sweep passes |
| 3 | Charge pump mismatch 7.3 % TT, 24.7 % worst corner (target 2 %) | Current-steering pump with replica bias, 5 µA | Done |
| 4 | VCO bias branch drew as much as the ring | Bias branch scaled 1:4 | Done |
| 5 | Half-rate bang-bang PD needs I and Q clocks; the 3-stage ring has no quadrature | 2-stage quadrature ring | Done |

## 1. Frequency acquisition and lock detection (RTL)

**What changed.**
- `freq_acq.v` (new) uses the 100 MHz PCIe reference clock. It counts VCO cycles over a window of reference cycles. It first picks the VCO band by successive approximation, with VCTRL held at mid-rail. Then a frequency-locked loop drives the charge pump until the count is right. Only after that does it hand the loop to the phase detector. It keeps measuring frequency while tracking.
- `slip_detect.v` (new) separates *slipping* from *tracking*. A slip produces long runs of same-sign early/late decisions that still balance over the window, and that balance is what fooled the old detector. Tracking large jitter also gives long runs, but they all lean one way.
- `lock_detect.v` now requires frequency OK and no slips. The early/late vote balance is no longer used.

**Results.** These come from a 24-case regression with a behavioural analog model: a banded VCO with the process spread, plus the charge pump and loop filter. The same results come out of Icarus and Verilator, and Verilator is about 6× faster. The RTL is clean under `-Wall`.

| Case | Lock time | Errors after lock |
|---|---|---|
| Gen1 TT / SS / FF | 7.08 / 7.08 / 7.08 µs | 0 |
| Gen1, VCO ±5 % extra spread (TT+, SS−, FF+) | 8.36 / 9.64 / 5.80 µs | 0 |
| Gen2 TT / SS / FF | 4.16 / 10.56 / 8.00 µs | 0 |
| Data ±300 ppm vs reference | 7.08 µs | 0 |
| 0.4–0.5 UI sinusoidal jitter (incl. SS, FF) | lock held | 0 |

The two mid-term bugs are fixed.
- **False lock.** Data 1.2–3 % off frequency, which is far outside PCIe's ±300 ppm, now ends *unlocked*. At 2 % and −2 % it never declares lock. At −1.2 % and +3 % it declares lock briefly, then the slip detector drops it. The mid-term detector held a false lock in this situation.
- **False unlock.** Under 0.4 and 0.5 UI jitter the loop now declares and holds lock.

The controls still fail as they should. With the loop gains zeroed it never locks. A deliberately flipped bit is caught by the checkers.

**Synthesis.** Yosys gives 1,664 generic cells, of which 315 are flops. The acquisition and slip logic add about 1,000 cells to the mid-term 681.

**Limits.** Gen2 at SS locks in 10.6 µs, slightly over the 10 µs aim. Data more than about 2.5 % off frequency slips too fast for the slip detector to see, but the frequency check catches that case.

## 2 & 5. Quadrature VCO with band switching

**Why a new ring.**
- The half-rate bang-bang PD samples data edges and centres, so it needs four clock phases 90° apart (I, Q and their inverses). The mid-term 3-stage ring cannot give 90°.
- That ring also topped out at 1.76 GHz at SS, and Gen2 needs 2.5 GHz.

**Circuit.**
- **Ring:** a 2-stage pseudo-differential ring of current-starved inverters, with a cross-coupled latch in each stage (half the inverter strength). The two stages' outputs are I and Q.
- **Bands:** 4 always-on bias units, plus switched units of 1, 2, 4 and 8, so band code *b* gives 4 + *b* units. Header and footer sources switch together.
- **Fine tuning:** a degenerated V-to-I converter sets the unit current as I_FIX + (VCTRL − V_GS)/R_DEG. Every source mirrors this one current, so the fine range is close to linear in VCTRL and has the same relative size in every band.
- **Common-mode anchor:** a resistor from every ring node to a mid-rail node, scaled with the band (60 kΩ at band 0, falling as 4/(4+*b*)). On chip this is a binary-weighted resistor bank on the same band bits.

**Three revisions, and why.**

| Rev | Change | What the simulation showed |
|---|---|---|
| A | VCTRL straight onto the NMOS source gates | K_VCO 5–6 GHz/V, dead below VCTRL ≈ 0.8 V, top bands bunched together |
| B | Linear V-to-I bias, binary bands | Tuning linear, Gen2 reached at SS (2.52–2.61 GHz in band 15). **But** the start-up test found *common-mode latch-up*: no oscillation at FF in the top bands, and power-up into a wrong-phase mode. |
| C | Band-scaled common-mode anchor | Latch-up gone (details below). Full sweep: misses Gen1 at FF (band 0 bottoms out at 1.30 GHz) and leaves a 6 MHz gap between bands 0 and 1 at SS. |
| D (final) | I_FIX 19 → 16.5 µA, R_DEG 58 → 46 kΩ (wider fine range per band) | Full sweep: all targets covered at all corners, band overlap ≥ 26 %. |

**The latch-up problem, and the fix.**
- Each stage has current sources both above and below it, so nothing defines its common-mode (CM) voltage.
- In a 2-stage ring the CM path goes through two inversions, which is positive feedback. Stage 1 can sit high and stage 2 low indefinitely, with the outputs "oscillating" around the wrong levels or not at all.
- The resistors to mid-rail give the CM a defined level, while the differential signal only sees a light extra load.
- A fixed resistor didn't work. 20 kΩ stopped the slowest band oscillating at FF, and 60 kΩ wasn't strong enough for the fastest band. Scaling it with the band current fixed both.
- **Start-up test, rev D.** 18 cases: power-up from 0 V and a start forced into the latched state (50 mV kick), at 3 corners × bands 0/7/15. All 18 oscillate differentially. Forced-latch starts settle to 270.0° within 100 ns; SS band 0 is the slowest.

**Final sweep, rev D (16 bands × 3 corners, 105 points).**

| | SS (1.62 V, 85 °C) | TT (1.8 V, 27 °C) | FF (1.98 V, −40 °C) |
|---|---|---|---|
| Range, all bands, VCTRL 0.6–1.2 V | 1.02–2.61 GHz | 1.12–4.14 GHz | 1.15–5.45 GHz |
| Gen1 (1.25 GHz): band, VCTRL | band 0, 1.10 V | band 0, 0.81 V | band 0, 0.74 V |
| Gen2 (2.5 GHz): band, VCTRL | band 14, 0.86 V | band 5, 0.86 V | band 4, 0.84 V |
| Smallest overlap between neighbouring bands | 26 % | 35 % | 36 % |
| K_VCO per band | 0.23–0.47 GHz/V | 0.66–1.12 GHz/V | 0.80–1.94 GHz/V |
| VCO power at Gen1 / Gen2 | 374 / 736 µW | 388 / 743 µW | 534 / 830 µW |
| Duty cycle after single-ended buffer | 55–59 % | 54–63 % | 57–70 % |

Every point oscillates, with I/Q at 270.0 ± 0.1°. Every corner reaches both targets with VCTRL between 0.74 and 1.10 V, leaving room to track.

Rev C's full sweep is kept for comparison in `sim/vco2/vco_quadC_sweep.csv`. It missed Gen1 at FF, where its minimum was 1.30 GHz; rev D's minimum there is 1.15 GHz. Below VCTRL ≈ 0.6 V the V-to-I device turns off and only I_FIX flows (FF band 0 is still 1.28 GHz at 0.45 V). That is why widening the fine range was the fix, not extending the VCTRL window.

![Rev D band coverage](band_coverage_vco_quadD_sweep.png)

**Settling and matching checks.**
- **Mid-rail settling.** The mid-rail node settles with a time constant of about 100 ns (1 pF × 100 kΩ), so the 16 ns sweep slightly overstates frequency in the low bands. Settled values (`settled_points.json`):
    - SS band 15 at 1.2 V: 2.605 GHz, −0.2 %. The Gen2 margin is intact.
    - FF band 0 at 0.6 V: 1.110 GHz, −3.7 %. This adds Gen1 margin.
- **Mismatch sensitivity.** The power-up test adds 1 fF to one ring node to break symmetry. That alone leaves a steady 3.8° I/Q error at SS band 0 (273.8° at 300 ns; `startup_long.json`). Ring nodes need matched layout, and quadrature error is a Phase 2 / layout item.

**Comparison with the mid-term VCO.**
- **SS maximum:** 1.76 GHz before, 2.62 GHz now. Gen2 is reachable at every corner.
- **K_VCO spread:** before, a single curve had to cover a 3.3× process spread at 3–10 GHz/V. Now each band needs only part of the range, so K_VCO is 0.23–1.94 GHz/V. That makes the loop filter buildable (C1 = 58 pF).
- **Power:** higher than the 3-stage ring, because there are four outputs and two full stages. About 0.37–0.53 mW for Gen1 and 0.74–0.83 mW for Gen2.

**Known limits (Phase 2).**
- **Duty cycle:** the differential signals are 50 %, but the single-ended inverter buffers skew duty to 54–70 %. A differential-to-CMOS converter is needed before the sampling flip-flops.
- **K_VCO spread:** K_VCO varies about 8× across bands and corners (0.23–1.94 GHz/V). Rev D's wider fine range raised it by about 30 %. The closed-loop simulation in Phase 2 has to check loop stability at both extremes.
- **Ideal sources:** I_FIX and the mid-rail divider are ideal or simple here; a real bias generator is Phase 2.
- **Band steps:** the RTL model assumed 10 % geometric band steps, while the real bands are linear in units (larger steps at low codes). The band search still works because frequency rises monotonically with band code. The RTL model should be updated to the real table.


## 3. Charge pump: current steering with replica bias

**Circuit.**
- The UP and DN sources never switch off. Steering pairs send each current either to the output or to a dummy node, and a unity-gain buffer holds the dummy node at the output voltage. That removes charge sharing and turn-on glitches.
- A replica branch copies the pump at the actual VCTRL. A second amplifier trims the PMOS gate until the replica's UP and DN currents are equal. This makes I_UP = I_DN at whatever voltage the loop sits at, which is exactly what the mid-term DC analysis said was missing.
- Current is 5 µA, down from 50 µA. This matches the loop-filter redesign (C1 = 58 pF, not 3.8 nF).

**Results (VCTRL 0.6–1.2 V, 5 corners).**

| Metric | Mid-term pump | Phase 1 pump |
|---|---|---|
| Systematic mismatch, worst corner | 24.7 % (SS) | **1.16 %** (SS, at the window edge); < 0.1 % at TT/FF/SF/FS |
| Random mismatch, Monte Carlo (200 runs) | σ 2.35 % | **σ 0.76 %**, 98.5 % of runs within ±2 % |
| Charge per 400 ps pulse, UP / DN (ideal 1.89 fC) | 10.2 / 6.9 fC | TT 1.876 / 1.900, SS 1.828 / 1.886, FF 1.890 / 1.897 fC |
| Leakage with no pulses | n/a | ≈ 0.7 nA |
| Replica-loop phase margin | n/a | 51–84° over all corners and VCTRL (fc 0.5–8 MHz) |

**What we learned along the way.**
- The first sizing gave σ 6.8 % random mismatch. Random mismatch is set by source-transistor area, so the sources went to L = 8 µm.
- The longer sources made the replica loop oscillate (≈ 6 % charge error). That loop has two high-impedance nodes, which makes it a double integrator. It needed a zero, an Rz–Cpb pair on the PMOS gate, sized from an AC loop-gain sweep.

**Limits.**
- During fast VCTRL ramps (0.1 V/µs) the replica lags by about ±0.2 µA (≈ 4 %). This only happens during acquisition, not in lock.
- At SS the top of the VCTRL window is short of headroom: tracking error is 182 mV at 1.2 V.
- The amplifiers are NMOS-input, so they leave their input range on fast low-going steps. Rail-to-rail amplifiers are on the Phase 2 list.

![Charge pump results](cp2_results.png)

## 4. VCO bias branch scaled 1:4

The bias mirror that sets the VCO current drew as much as the ring itself. Scaling it 1:4 and adding a 100 fF decoupling cap on its gate node changed the following at the Gen1 point:

- **Power:** VCO power drops by 46 % at TT, 60 % at SS and 33 % at FF.
- **Bias ripple:** 2 mV with the decap, against 14 mV without.
- **Tuning curve:** shifts by −5.5 % at TT, −15 % at SS and +3 % at FF, from narrow-width effects. Band selection absorbs this.

This change was made on the mid-term 3-stage ring. The rev C quadrature VCO keeps the same idea: one small V-to-I branch is mirrored into every source.

## Phase 2 list

1. Transistor-level closed loop in ngspice: quadrature VCO + current-steering pump + loop filter, with the RTL acquisition logic driving the band bits.
2. Differential-to-CMOS converters on the VCO outputs to restore 50 % duty cycle.
3. Rail-to-rail amplifiers in the charge pump; more headroom at SS.
4. Bias generator to replace the ideal IFIX current, and a real mid-rail reference.
5. Loop stability check at both K_VCO extremes (about 8× apart).
6. Gen2 SS lock time just over 10 µs: tune the FLL gain/window.
7. Update the RTL VCO model to the simulated band table.
8. Rotational frequency detector as an alternative to the reference-clock FLL (optional).
9. Re-run everything in Cadence once access is available, on the process the final design will use (to confirm with Dr. Prashant).
