# Phase 2 progress: closed loop (2 Nov 2026)

**Update, 2 Nov afternoon:** the full-transistor loop now locks and holds at Gen1 TT/FF and Gen2 SS, error-free. This needed a dual-path VCO and a per-rate slip threshold, on top of the morning's changes (faster phase detector, band-scaled tracking current), which already made the macromodel loop lock at Gen1 and Gen2, all corners. The final architecture and its results come first; the findings that led there follow.

## Final Phase 2 architecture

- **Phase detector:** half-rate bang-bang, sampling on the rising edges of four VCO phases. Decisions are combinational, so the pump hears each vote one clock earlier.
- **Integral path:** charge pump into C1 = 52 pF. The pump runs at 5 µA during acquisition and 1.25 µA × (4 + band)/4 while tracking. R1 is gone.
- **Proportional path (dual-path VCO):** each pump pulse also switches small PMOS legs beside every VCO current source, so the ring frequency steps immediately and bypasses VCTRL and the slow bias mirrors. The VCO's control path takes 4.7 ns to reach 50 % of a VCTRL step; the legs act within the next cycle. All legs share one channel length (LP = 8 µm) and scale with their group's unit count, so they follow the band switching.
- **Lock detector:** slip detector plus the reference-clock frequency check. The run threshold is 8 decisions at Gen1 and 16 at Gen2. The loop's own dither runs are set by its latency, which is fixed in nanoseconds and so spans twice the decisions at Gen2.

## Full-transistor loop, final architecture

Conditions: transistor VCO with dual-path legs, transistor pump, C1/C2, and the phase-detector and lock-detector RTL. 6 µs from a near-lock start, data +300 ppm.

| Case | Lock flag | Phase error | VCO + pump power | Efficiency |
|---|---|---|---|---|
| Gen1 TT (band 0) | 1.64 µs, held | 23.2 ps rms (0.058 UI) | 466 µW | 0.19 mW/Gbps |
| Gen1 SS (band 0) | 1.64 µs, held | 19.4 ps rms | 500 µW | 0.20 mW/Gbps |
| Gen1 FF (band 0) | 1.64 µs, held | 24.7 ps rms | 554 µW | 0.22 mW/Gbps |
| Gen2 TT (band 4) | 0.82 µs, held | 16.8 ps rms (0.084 UI) | 944 µW* | 0.19 mW/Gbps |
| Gen2 SS (band 13) | 1.64 µs, held | 6.4 ps rms | 910 µW (10 µA pump tail) | 0.18 mW/Gbps |
| Gen2 FF (band 3) | 0.82 µs, held | 13.7 ps rms | 922 µW* | 0.18 mW/Gbps |

\* with the old pump bias. The 10 µA amplifier tail cut Gen2 SS from 1071 to 910 µW; TT/FF Gen2 should drop by a similar 100–150 µW.

- **Bit errors:** only while pulling in from the rough near-lock preset, within the first 0.34 µs. On chip the FLL hands over much closer.
- **Power:** VCO and pump only; digital logic and samplers aren't included. The pump takes 241 µW at Gen2 SS, because its bias follows the band-scaled current; that's a trim item.
- **Trade-off:** against the single-path loop (R1 6.25 kΩ), dither is about twice as large (Gen1 TT 23 ps vs 12 ps), but the lock flag works.
- **Proportional step spread:** measured at LP = 4 µm as ±0.13 % (SS band 13) to ±1.3 % (FF band 0); LP = 8 µm halves the leg current, so about ±0.07 % to ±0.7 % (estimated, not yet re-measured). At SS's high bands frequency barely follows current, the same effect that makes VCO gain low there.

## Full-transistor loop with rev E and RZ = 20 kΩ (Gen1 TT)

| Run | Lock | Phase error rms | VCO + pump power |
|---|---|---|---|
| Rev D, RZ 10 kΩ (earlier) | 1.64 µs, held | 23.2 ps | 466 µW |
| Rev D, RZ 20 kΩ | 1.64 µs, held | 23.2 ps | 451 µW |
| **Rev E (bias generator), RZ 20 kΩ** | **1.64 µs, held** | **23.3 ps** | **479 µW** (pump 58 µW) |
| Rev E, Gen1 SS | 1.64 µs, held | 19.5 ps | 507 µW |
| Rev E, Gen1 FF | 1.64 µs, held | 24.7 ps | 576 µW |
| Rev E, Gen2 TT (band 4) | 0.82 µs, held | 16.5 ps | 852 µW (pump 67 µW) |
| Rev E, Gen2 SS (band 12) | 0.82 µs, held | 5.9 ps | 952 µW (pump 79 µW) |
| Rev E, Gen2 FF (band 5) | 0.82 µs, held | 13.2 ps | 839 µW (pump 67 µW) |

**All six corners lock and hold with rev E and RZ = 20 kΩ.** Efficiency (VCO + pump + bias generator, analog only; the digital phase/lock detector is not included): Gen1 0.19 / 0.20 / 0.23 mW/Gbps (TT/SS/FF at 2.5 Gb/s), Gen2 0.17 / 0.19 / 0.17 mW/Gbps (at 5 Gb/s); **0.17–0.23 mW/Gbps overall.**

Bit errors end before lock in every case (Gen1 SS 0.01 µs, FF 0.51 µs; Gen2 TT 0.04 µs, SS 0.005 µs, FF 0.03 µs); none after. Rev D gave 19.4 ps (Gen1 SS), 24.7 ps (Gen1 FF), 16.8 ps (Gen2 TT, old pump bias) and 6.4 ps (Gen2 SS). Gen2 TT power drops from 944 µW (rev D, old pump bias) to 852 µW with the 10 µA amplifier tail, even with the bias generator added.

Rev E's power includes the bias generator. All bit errors (13) are in the first 27 ns, while the checker synchronises; none after. Note: an earlier "rev E" run that lost lock was a script bug (`trloop.py` always built rev D; that run was rev D started 2.4 % fast, outside pull-in range), fixed in commit 22b9359.

## Charge-pump amplifier bias (`sim/cp2/cptail.py`)

The pump's two amplifiers had their tails mirrored from the 8 µm-long reference diode, about 25× the pump current (the code comment said 2×). That's ~128 µA each at 5 µA, and it grew with the band-scaled tracking current. A fixed 10 µA tail:

| Pump current | Power, old bias | Power, 10 µA tail | Replica-loop phase margin |
|---|---|---|---|
| 5.25 µA (Gen2 SS, band 13) | 173–278 µW | 72–88 µW | 51–55° → 49–51° |
| 1.25 µA (tracking, band 0) | 69–82 µW | 53–64 µW | 36–39° → 35–37° |

Worst DC mismatch is unchanged except SS at 5.25 µA (1.33 → 1.49 %, still under 2 %). New finding: at the 1.25 µA tracking current the replica loop has only 35–39° of phase margin, with either bias; Phase 1 checked 5 µA only. The loop simulations now use the 10 µA tail.

**Fixed (`sim/cp2/pmtune.py`, `pmfine.py`):** raising the replica-loop zero resistor RZ from 10 to 20 kΩ (CPB 40 pF, CVR 2 pF unchanged) gives a worst-case margin over SS/TT/FF and VCTRL 0.6/1.2 V of **60° at 1.25 µA and 63° at 5.25 µA**. It stays ≥ 50° from 15 to 25 kΩ, which covers resistor spread. No area cost. Cutting CVR below 1 pF also helps on paper but sits next to a cliff (12° at RZ 30 kΩ, CVR 0.5 pF). `trloop.py` uses RZ = 20 kΩ; the `cp2` default is unchanged, so Phase 1 numbers still reproduce.

## Rail-to-rail pump amplifiers: not needed (`sim/cp2/r2rcheck.py`, `r2rbase.py`)

Phase 1 listed rail-to-rail amplifiers because the NMOS-input amplifiers leave their input range on a fast 0.6 V step. The closed loop never makes one: the fastest real VCTRL change is the FLL's ~0.1 V/µs, and the operating points sit at 0.87–1.14 V. With the final settings (10 µA tail, RZ 20 kΩ):

- **DC matching** stays within 1.7 % from 0.4 to 1.2 V at every corner and at both 1.25 and 5.25 µA. The only degradation is SS above 1.3 V at 5.25 µA (−7 % at 1.3 V, −25 % at 1.4 V): the PMOS source running out of headroom, which rail-to-rail inputs would not fix.
- **Replica tracking during the 0.1 V/µs ramp** (SS, 1.25 µA, by VCTRL band): 21 mV at 0.6–0.7 V, 2–6 mV mid-range, 42 mV at 1.15–1.2 V. The low end, the only place rail-to-rail inputs would help, is fine. The ±0.2 µA swing of pump current during the ramp is the ramp charging ~2 pF on the output node, not a pump error.

| Check (worst over the run) | Phase 1 bias (25× mirror, RZ 10 kΩ) | Final (10 µA tail, RZ 20 kΩ) |
|---|---|---|
| Up/down charge per 400 ps pulse, 1.25 µA, SS / TT | −9.7 % / −6.7 % | −7.7 % / −5.1 % (FF −2.2 %) |
| Same, 5.25 µA, SS / TT | −3.0 % / −1.2 % | −1.7 % / −0.5 % (FF +0.2 %) |
| Ramp tracking error, 5.25 µA, SS / TT | 196 / 34 mV | 300 / 104 mV |
| Ramp tracking error, 1.25 µA, SS / TT | 34 / 20 mV | 49 / 29 mV |

**Known limits, not caused by the amplifiers:**
- **Up pulses are short at low current.** At 1.25 µA each up pulse delivers 92–97 % of the ideal charge while down pulses are within 1 % (static matching < 0.2 %), so it is a switching effect on the PMOS side. It was there before (Phase 1 measured pulse charge at 5 µA only) and the final bias reduces it. In a bang-bang loop it appears as a small static phase offset; the full-transistor loops lock and hold at all six corners with it.
- **Ramp tracking at SS 5.25 µA** is worse with the 10 µA tail (300 vs 196 mV, at the top of the range). It applies only to acquisition ramps at the top of the range; the FLL closes around it.

## Bias generator (`sim/bias/biasgen.py`, VCO rev E)

A constant-gm (beta-multiplier) reference replaces the ideal 16.5 µA I_FIX source: NMOS 4/2 µm and 16/2 µm, precision poly resistor (L = 2 µm), PMOS mirror, start-up branch, output copy ×2.06. It draws 23–29 µW. Its current rises about 21 % at SS and falls about 23 % at FF, the direction the VCO needs:

| Point (16 ns method) | Rev D (ideal I_FIX) | Rev E (bias generator) | Needed |
|---|---|---|---|
| FF band 0, lowest frequency | 1154 MHz | 889 MHz | ≤ 1250 MHz |
| SS band 15, highest frequency | 2610 MHz | 2645 MHz | ≥ 2500 MHz |
| SS band 0 top / band 1 bottom | 1296 / 1225 MHz | 1373 / 1349 MHz | overlap |
| TT band 0 at 0.6 V / band 15 at 1.2 V | 1122 / 4141 MHz | 1095 / 4120 MHz | — |

**Full rev E sweep (adopted, `sim/vco2/vco_quadE_sweep.csv`):** 105 of 105 points oscillate; quadrature 269.8–270.0°; no band gaps.

| | SS rev D → E | TT rev D → E | FF rev D → E |
|---|---|---|---|
| Range (MHz) | 1022–2610 → 1138–2645 | 1122–4141 → 1095–4120 | 1154–5452 → 889–4889 |
| Smallest band overlap | 26 % → 10 % | 35 % → 37 % | 36 % → 49 % |
| Gen1 operating point (band, VCTRL) | 0, 1.10 V → 0, 0.87 V | 0, 0.81 → 0, 0.85 V | 0, 0.74 → 0, 1.05 V |
| Gen2 operating point | 14, 0.86 V → 12, 0.95 V | 5, 0.86 → 5, 0.90 V | 4, 0.84 → 5, 0.96 V |
| VCO power at Gen1 / Gen2 (µW) | 374 / 736 → 403 / 786 | 388 / 743 → 415 / 770 | 534 / 830 → 557 / 840 |

Rev E power includes the bias generator. The worst Gen1 distance from mid-rail improves from 0.20 V (SS) to 0.15 V (FF). The RTL table (`tb/gen_vco_table.py`) and the macromodel loop now use rev E. RTL regression with rev E: all lock cases 0 errors, locks 1–5 µs sooner (Gen1 TT/SS/FF 7.1/5.8/8.4 µs, Gen2 9.3/5.4/5.4 µs). The +3 % data-offset case false-locks again (the documented fast-slip limit, runs too short to see).

## RTL testbench VCO model

The behavioural VCO in `tb/tb_cdr.v` now uses the measured rev D band table (`tb/vco_table.vh`, 16 bands × 3 corners, linear in VCTRL, interpolated between corners by PROC) instead of geometric 10 % bands. `+GEOM=1` restores the old model. Full regression: every lock case locks with 0 errors (Gen1 TT/SS/FF 8.4/10.9/9.6 µs, Gen2 9.3/9.3/8.0 µs, bands 4/13/3 at Gen2 as in co-simulation). Out-of-spec data offsets all end unlocked; +3 % no longer false-locks. At −5600 ppm the independent monitor first counted 11 errors (0 before). **Cause and fix:** the FLL locks the VCO to the reference, not the data, so the last 0.56 % is pulled in by the bang-bang integral path alone. The testbench's fixed integral step (6.25 µV per vote) was about 3× weaker than the real pump at band 0 (1.25 µA × 0.8 ns / 52 pF ≈ 19 µV per cycle), and band 0 has the lowest VCO gain in the measured table, so pull-in took ~2 µs with cycle slips. The testbench now models the integral path as the circuit has it (up = |late, dn = |early for one clock cycle at ITRK·(4 + band)/4 into C1; `+PUMP=0` restores the old step). −5600 ppm: 0 errors; all 24 regression cases meet their expectations, and the 2 % data-offset case no longer locks at all. Known limit: during a slow pull-in like this the slip detector can declare lock while cycles are still slipping, because the integrator's ramp makes the windows look like slewing (imbalanced), not slipping.

## Jitter tolerance (macromodel loop, final architecture, TT)

A point passes if the recovered clock stays within ±0.45 UI of the jittered data edges over the last 4 µs, with 0 bit errors. Each run locks clean, then sinusoidal jitter starts at 12 µs.

| SJ frequency | Gen1 passes / fails | Gen2 passes / fails |
|---|---|---|
| 0.3 MHz | ≥ 3.0 UI (5 UI not run) | — |
| 1 MHz | 1.2 / 2.0 UI | 3.0 / 5.0 UI |
| 3 MHz | 0.5 / 0.8 UI | 0.8 / 1.2 UI |
| 10 MHz | 0.3 / 0.5 UI | 0.3 / 0.5 UI (0.5 marginal: 0.46 UI residual) |
| 30 MHz | — | 0.3 / 0.5 UI |

![Jitter tolerance](jtol.png)

Two findings for the lock detector:
- **False unlock at high jitter frequency:** at 3–30 MHz, passing points sometimes drop the lock flag (slip detector).
- **False lock under jitter overload:** at failing points beyond the tolerance (e.g. Gen1 1 MHz 2 UI, Gen2 1 MHz 5 UI), the flag stays up while bits are wrong.

Limits: macromodel VCO (no phase noise), ideal-rise bit clock, TT only. The PCIe masks haven't been overlaid yet.

## Lock-detector comparison at Gen2 (threshold 16)

| Scenario | Slip detector | Vote-balance |
|---|---|---|
| 0.3–0.7 UI jitter at 1–3 MHz, data clean | never drops lock (0 of 6 cases) | drops lock (4 of 6 cases) |
| Hard slipping, 1.5–2.5 % off | false-locks about as often as vote-balance | false-locks |

At Gen2 the higher threshold costs hard-slip detection. The frequency check still covers gross frequency errors of the VCO against the reference.

## Earlier stages

## Set-up

- **Co-simulation:** ngspice runs the real RTL through Verilator (`d_cosim`), so the analog loop is driven by the actual phase detector, frequency acquisition and lock detector.
- **Macromodel loop** (`sim/loop2/loop.py`), used for full acquisition:
    - the real RTL;
    - a charge pump carrying the Phase 1 transistor results (5 µA, measured mismatch per corner, 0.7 nA leakage);
    - the loop filter;
    - a VCO model built from the rev D transistor sweep tables.
- **Full-transistor loop** (`sim/loop2/trloop.py`): transistor VCO, transistor charge pump and loop filter, with the phase-detector and lock-detector RTL. It starts near lock, because a transistor acquisition run would take hours.

## Design changes found by closing the loop

| Change | Why |
|---|---|
| The phase detector samples on the rising edges of all four VCO outputs (I, Qb, Ib, Q) instead of both edges of I and Q | Each output's duty cycle is 54–70 %, but the four rising edges stay within 0.14° of 90° spacing at all 105 sweep points. No duty-cycle corrector is needed; the cross-coupled one tried first doubled VCO power. RTL regression: all 24 cases identical. |
| The charge pump runs at 5 µA during acquisition and 1.25 µA while tracking | At 5 µA the loop dithers at 0.08 UI rms and never declares lock. |
| C2 = 0.1 pF (the 5.6 pF used before came from the charge-pump test bench) | R1·C2 slows the bang-bang limit cycle. Slow dither produces long runs of same-sign votes, which the slip detector reads as slipping. |
| Phase-detector decisions are combinational, not registered: one clock less latency to the pump | Loop latency sets the dither run length. Gen1 runs drop from ~18 to ~12 bits, and Gen2 TT/FF can raise the lock flag (they never did with the registered version). |
| Tracking current scales with the band code: 1.25 µA × (4 + band)/4 | High bands come with low VCO gain at SS (band 13: 0.24 GHz/V). Gen2 SS needs about 4× the current to track without errors. |

## Macromodel loop results: final settings

Conditions: 25 µs runs, data +300 ppm against the reference. Loop filter: R1 6.25 kΩ, C1 52 pF, C2 0.1 pF. Combinational phase-detector decisions; tracking current 1.25 µA × (4 + band)/4.

| Case | Band | Lock time | Errors after lock | Phase error |
|---|---|---|---|---|
| Gen1 TT | 0 | 7.1 µs | 0 / 44,800 bits | 4.2 ps rms |
| Gen1 SS | 0 | 10.9 µs | 0 / 35,198 bits | 3.1 ps rms |
| Gen1 FF | 0 | 8.4 µs | 0 / 41,600 bits | 4.9 ps rms |
| Gen2 TT | 4 | 8.0 µs | 0 / 85,000 bits | 5.6 ps rms |
| Gen2 SS | 13 | 8.0 µs | 0 / 85,000 bits | 3.0 ps rms |
| Gen2 FF | 3 | 8.0 µs | 0 / 85,000 bits | 5.8 ps rms |

Ablation at Gen2:

| Change | Gen2 TT | Gen2 SS |
|---|---|---|
| Faster phase detector only | locks (2.8 ps rms) | wanders, 184 errors |
| Band-scaled current only | never locks | tracks, but drops lock |
| Both | locks | locks |

RTL regression with the faster phase detector: every lock case is unchanged (same lock times, 0 errors). Two out-of-spec cases get worse: data 3 % off now ends in a false lock, and data −2 % off raises lock briefly. In the detector comparison it moves hard-slip false lock from 5 % to 28 % and fast-slip false lock from 73 % to 58 %, and leaves the jitter cases unchanged (`run3/ld_compare_fastpd.csv`).

### Overnight results with the earlier settings (registered phase detector, flat 1.25 µA)

| Case | Band | Lock time | Errors after lock | Phase error |
|---|---|---|---|---|
| Gen1 TT | 0 | 7.1 µs | 0 / 44,800 bits | 6.1 ps rms |
| Gen1 SS | 0 | 10.9 µs | 0 / 35,198 bits | 4.5 ps rms |
| Gen1 FF | 0 | 8.4 µs | 0 / 41,600 bits | 7.2 ps rms |
| Gen2 TT | 4 | tracks, no lock flag | not checked (checker gated by lock) | 3.5 ps rms |
| Gen2 SS | 13 | locks, drops 3× | 141 errors | 0.15 UI rms wander |
| Gen2 FF | 3 | tracks, no lock flag | not checked | 4.1 ps rms |

Gen2 fixes tried:
- **SS:** with a 5 µA tracking pump the loop tracks with 0 errors. Band 13 at SS has the lowest VCO gain (0.24 GHz/V), so the loop needs more pump current there.
- **TT:** with C2 = 0.02 pF it holds lock (85,000 bits, 0 errors).

## Full-transistor loop (Gen1 TT, 6 µs)

- The recovered clock runs at 1250.37 MHz, against 1250.375 MHz for the data.
- Phase error is 14.5 ps rms (0.036 UI), 0.14 UI peak-to-peak.
- There were 0 bit errors after the checker's 10 ns start-up, about 15,000 bits.
- VCO and pump together draw 471 µW.
- The lock flag was not raised (see below).
- Started 2.4 % off frequency instead, the loop slips and the slip detector alone declares a false lock. This confirms that the reference-clock frequency check is required.

## Lock-detector comparison (paper)

**Rerun with the pump-matched testbench (current numbers, `run3/ld_compare.csv`)**, rates over all 512-cycle windows of each group; "bad" = the BER monitor saw errors in that window:

| Group (Gen1 unless marked) | Bad / good windows | False lock: design / slip only / vote-balance | Missed lock: design / slip only / vote-balance |
|---|---|---|---|
| Data offset ±0.5–3 % | 612 / 564 | 24 % / 31 % / 70 % | 70 %* / 6 % / 18 % |
| SJ 0.3–0.7 UI, 0.1–3 MHz; RJ | 147 / 1168 | 6 % / 6 % / 0 % | 8 % / 8 % / 50 % |
| Gen2 data offset ±0.5–2.5 % | 744 / 668 | 67 % / 83 % / 84 % | 57 %* / 5 % / 10 % |
| Gen2 SJ 0.3–0.7 UI, 1–3 MHz | 0 / 846 | — | 0 % / 0 % / 83 % |
| Clean (corners, ±300 ppm) | 0 / 424 | — | 0 % / 0 % / 0 % |

\* By design: the frequency check refuses lock when the data is more than 0.625 % (Gen1) from the reference, even while the loop tracks it error-free.

The earlier per-scenario table below used the old testbench integral step; the conclusions hold.

Three detectors see identical phase-detector decisions: the design detector, the slip detector alone, and the mid-term vote-balance detector. That's 39 cases scored per 512-cycle window against a BER monitor that's independent of the lock flag (`run3/ld_compare.csv`).

| Scenario | Slip detector | Vote-balance |
|---|---|---|
| Hard slipping, 1.5–2 % off | false lock in 5 % of bad windows | 93 % |
| 0.3–0.7 UI jitter at 1 MHz, error-free | missed lock 0 % | 100 % |
| Fast slipping, 2.5–3 % off | false lock 73 % | 100 % |
| Jitter at 3 MHz | missed lock 40 % | 100 % |
| 0.5–1 % off, rare errors | false lock in all 9 bad windows | caught all 9 |

## Resolved: slip-detector threshold vs loop dither

The slip detector calls a window "slipping" when same-sign vote runs exceed RUN_TH = 8 decisions. The real loop's dither produces runs set by its latency, which is fixed in nanoseconds:

| Loop | Typical run |
|---|---|
| Gen1 macromodel | about 9 decisions (locks) |
| Gen1 transistor | about 13 decisions |
| Gen2 | 10–12 decisions |

Raising RUN_TH to 16 makes the flag rise, but it costs hard-slip detection: false lock at 1.5–2 % offset goes from 5 % to 95 %, as bad as vote-balance. The options are:

1. Cut loop latency: smaller C2, and pump pulses sent straight from the phase-detector samples instead of after retiming.
2. Band-indexed tracking current, which evens out the VCO gain spread and with it the dither.
3. Rely on the frequency check for coarse slips and give the slip detector a rate-dependent RUN_TH (more at Gen2).
4. A different slip statistic that doesn't depend on run length.

Options 1 and 2 together worked; see the final-settings table above. For the paper, the result stands: **a run-length slip detector's threshold must be designed together with the loop's latency.** At this latency there's also a residual cost in hard-slip detection.

## Simulation notes

- **Parallel runs:** ngspice runs two threads per process here. Two co-simulated transistor loops in parallel on this 2-core machine run about 15× slower than one alone (300 ns: 39 s alone, more than 9 minutes as a pair). Full-transistor runs are done one at a time; macromodel runs set `num_threads=1`.
- **Disk:** a 25 µs macromodel waveform at 2 ps resolution is about 0.5 GB. The numbers are extracted into committed JSON and the waveforms deleted.

## Still to do in Phase 2

- Final Phase 2 write-up.
- Optional: short up pulses at 1.25 µA (switch sizing / PMOS-side charge sharing).
- Done: rail-to-rail amplifiers checked, not needed; rev E full-transistor loop at all six corners; rev E sweep and tables; replica-loop phase margin at 1.25 µA (35 → 60°); −5600 ppm RTL case (0 errors).
