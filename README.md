# CDR capstone — open-source flow (mid-term + phase 1)

Low-power clock and data recovery for PCIe Gen1/Gen2, built on the SkyWater
**sky130** PDK with **Xschem**, **ngspice**, **Icarus Verilog** and **Yosys**.

```
./setup_pdk.sh       # once: fetches sky130 models (~60 MB), writes sim/mini_lib.spice, sim/lf/rc_tt.spice
./run_all.sh         # ~1 min: reruns every simulation and regenerates results/
./xschem/verify.sh   # netlists the schematics and checks they reproduce the results
```
Needs: `git ngspice iverilog yosys xschem python3` (+ numpy, matplotlib). GTKWave to view `run/cdr.vcd`.

## Phase 1 (30 Oct): mid-term findings fixed

Full write-up: [`docs/phase1_results.md`](docs/phase1_results.md).

| Item | Where | Result |
|---|---|---|
| Frequency acquisition + slip-qualified lock detect | `rtl/freq_acq.v`, `rtl/slip_detect.v`, `rtl/lock_detect.v`; `tb/run_cases.sh` | 24-case regression (Icarus = Verilator): lock with 0 errors at all corners, Gen1 and Gen2; no false lock at 1.2–3 % data offset; lock held under 0.5 UI SJ |
| Current-steering charge pump, replica bias, 5 µA | `sim/cp2/` | Mismatch ≤ 1.16 % over 0.6–1.2 V, 5 corners (was 24.7 %); MC σ 0.76 %; replica-loop PM ≥ 51° |
| VCO bias branch 1:4 | (commit d2c1cb0) | VCO power −33 to −60 % at the Gen1 point |
| Quadrature VCO, 16 bands, rev D | `sim/vco2/vco_quad.py`, `sweepC.py`, `startup.py`, `analyse_sweepB.py` | 105/105 points oscillate, I/Q 270.0 ± 0.1°; Gen1 and Gen2 reached at SS/TT/FF with no band gaps; starts from power-up and from a forced common-mode latch |

Rerun the VCO: `cd sim/vco2 && python3 sweepC.py && python3 startup.py && python3 analyse_sweepB.py vco_quadD_sweep.csv`
(about 2 h on 2 cores). Charge pump: `cd sim/cp2 && CP_NMC=200 python3 cp2.py dc tran settle mc`.

The tables below are the **mid-term** results, kept for reference.

## Results (all reproduced from a clean checkout)

| Block | What was run | Result |
|---|---|---|
| VCO | 3-stage current-starved ring, sky130 1.8 V, ngspice, 4 corners, +3 fF/node wiring estimate | Gen1 (1.25 GHz half-rate) reached at **every** corner. Gen2 (2.5 GHz) reached at TT/FF but **not at SS** (max 1.76 GHz at 1.62 V, 85 °C). |
| VCO gain | slope of the tuning curve at 1.25 GHz | K_VCO = 6.6 GHz/V TT, 3.2 SS, 10.4 FF — a 3.3× spread |
| Charge pump | basic current-steering, 50 µA, 5 PVT corners | Mismatch over the VCO's 0.8–1.2 V control range: **7.3 % TT, 24.7 % worst (SS, 1.62 V, 85 °C)**. Target 2 % not met. Cause found by DC analysis: mirror copies sit at different Vds from their references; at SS the PMOS bias leg (XMN1) leaves saturation. |
| DC analysis | operating point of every transistor, VCO bias transfer, ring-stage transfer, 3 corners | All current sources saturated at TT/FF. Ring stage gain 11–16 at all corners (needs > 2 to oscillate). VCO bias current at the Gen1 point: 95 µA TT, 121 µA SS, 98 µA FF. |
| Loop filter | s-domain model using the measured K_VCO, sized for ≤ 1 dB peaking at all corners | Spec as proposed (50 µA, full-range VCO) needs **C1 = 3.8 nF = 1.9 mm²** of MIM — not buildable. Icp 5 µA + band-switched VCO, as drawn in sky130 parts: **R = 6.33 kΩ (xhigh_po), C1 = 58.2 pF (32 MIM cells, 0.029 mm²), C2 = 0.47 pF**; fc 2.5 / 5.0 / 7.8 MHz at SS/TT/FF, PM ≥ 77°, peaking ≤ 0.98 dB. |
| Closed loop | RTL digital half + behavioural analog half, PRBS7 at 2.5 GT/s, −2000 ppm start, 0.1 UI SJ, 2 ps RJ | Lock at 2.25 µs, **0 errors in 27,412 bits**, residual 5.2 ps rms. Held through a 64-bit CID run (peak error 0.029 UI). Pull-in clean to ±1 %. |
| Synthesis | Yosys generic | 681 cells, 136 flops, 0 warnings |

**Controls (proving the tests can fail):** loop gains zeroed → never locks, 244 errors. One bit
deliberately flipped → both checkers report it (3 counts, expected for a self-synchronising PRBS checker).

**Known bugs found by the tests** (both in `rtl/lock_detect.v`, same root cause — it only looks at
early/late vote balance):
- **False lock:** at a 2 % initial offset the loop slips cycles, votes balance out, and it declares lock with 1,479 errors.
- **False unlock:** under 0.4 UI sinusoidal jitter the loop tracks perfectly (0 errors) but the detector never declares lock.

**Correction (28 Oct, afternoon):** the first version of these results omitted source/drain junction
geometry on the transistors, so diffusion capacitance was missing. With standard sky130 values the VCO
is 2–9 % slower; the numbers above include it. No conclusion changed.

**Correction (28 Oct, evening):** the first charge-pump corner sweep varied process only, at nominal
1.8 V and 27 °C, while the VCO sweep also varied supply and temperature. With full PVT corners the
worst charge-pump mismatch is 24.7 % (SS, 1.62 V, 85 °C), not 10.8 %. The DC analysis found why.

## DC analysis (`sim/dc/`)

| Check | Result |
|---|---|
| Charge-pump operating point, every transistor, Vout = 0.9 V | Current sources saturated at TT and FF. At SS 1.62 V 85 °C, XMN1 (NMOS→PMOS bias leg) is in triode by 38 mV — the headroom problem behind the 24.7 % mismatch. Switches are in triode, which is correct for a switch. |
| Root cause of the −5 % offset at TT | XMN0 sits at Vds 0.90 V but its copy XMN1 at 0.42 V, so it delivers 47.8 µA instead of 50 µA (channel-length modulation). Fix: match the drain voltages (cascode, or replica bias). |
| VCO bias network at the Gen1 point | Both devices saturated at all corners; bias current 95 / 121 / 98 µA at TT / SS / FF. |
| Ring stage DC transfer | Trip point 0.82–0.89 V, small-signal gain 11–16 at every corner. A 3-stage ring needs > 2 to oscillate, so start-up is guaranteed with large margin. |

## Schematics (`xschem/`)

Real Xschem schematics on the sky130 symbol library — open them in Xschem and press Netlist/Simulate.
`verify.sh` netlists each one and checks it against the published numbers (all pass: VCO to 0.1 MHz,
charge pump to 0.01 %, loop filter within 0.17 dB of ideal).

| Schematic | Contents |
|---|---|
| `vco_cs.sch` | 3-stage current-starved ring, bias mirror, output buffer, wiring-cap estimates |
| `cp.sch` | Current-steering charge pump: reference mirror, PMOS bias leg, switched output stack |
| `lf.sch` | Loop filter in real sky130 parts: xhigh_po resistor, MIM capacitors |
| `tb_vco.sch`, `tb_cp.sch`, `tb_lf.sch` | Testbenches with the ngspice control code shown on the sheet |

`img/` has SVG (for slides) and PNG renders of every sheet, plus `system.png`, the block-status diagram.
`gen_schematics.py` regenerates all sheets; `system_diagram.py` regenerates the diagram.

## Full ngspice analysis suite (`sim/an/`)

`python3 sim/an/run_analyses.py` (part of `run_all.sh`; `QUICK=1` skips it, ~5 min). Every run keeps its
netlist, log and `.raw` waveform file in `sim/an/runs/<name>/`; numbers in `sim/an/summary.json`.

| Analysis | What was run | Result |
|---|---|---|
| Operating point / DC sweep | see *DC analysis* above | current sources saturated except SS bias leg; ring-stage gain 11–16 |
| AC | loop-filter impedance in real sky130 parts; charge-pump output resistance, UP and DN, 3 corners | filter within 0.13 dB of ideal; Rout 1.42 MΩ (UP) / 1.23 MΩ (DN) at TT, falling to ~0.41 MΩ at SS (UP) and FF (DN) |
| Transient — VCO | steady state at Vctrl 0.928 V (TT) | 1.251 GHz, duty 51.9 %, rise/fall 47/44 ps, 298 µW |
| Transient — CP + filter | 5 µA pump (option D) into the sky130 filter, 10 UP then 10 DN pulses of 400 ps | **6.7× the expected charge per pulse** (227 µV vs 34 µV): charge sharing — with a switch off its source drives the internal node to the rail, and closing the switch dumps that charge. UP/DN per-pulse mismatch 1.3 %. |
| Noise | pump + filter noise at Vctrl, Vctrl held at its locked 0.9 V | 215 nV/√Hz at 100 kHz; referred through the closed loop: **≈ 1.6 ps rms jitter** (0.4 % UI) |
| Pole-zero | `.pz` on ideal values and on the sky130 resistor/MIM parts | sky130: zero 433.7 kHz, poles 0 and 55.3 MHz (theory 431.7 kHz, 53.9 MHz) |
| Sensitivity | `.sens` AC on the filter; VCO and pump vs supply and temperature | at 5 MHz the filter impedance tracks R (0.98) → bandwidth is set by one poly resistor; VCO 584 MHz/V and +3.4 MHz/°C; pump mismatch −13.3 % at 1.62 V vs −5.9 % at 1.8 V |
| Monte Carlo | local mismatch per transistor (PDK Pelgrom slopes), 200 pump runs, 60 VCO runs | pump σ 2.35 % on top of the −5.8 % offset, only 4.5 % of runs within ±2 %; VCO σ 40.7 MHz (3.2 %) |
| PSS | VCO at Vctrl 0.928 V | 1.255 GHz vs 1.251 GHz transient (0.4 %); ngspice PSS is experimental and did not formally converge — a cross-check only |

**Not run, deliberately:** distortion (`.disto`) — no block in the CDR amplifies a small analog signal, every
node swings rail to rail; S-parameters — no RF port or matching network in scope (that belongs to the receiver
front-end, which the proposal excludes).

**Monte Carlo method note:** the stock sky130 models express local mismatch through global parameters
(a Spectre `statistics` construct), which in ngspice give every transistor the same value. `make_mc_lib.py`
copies the TT models and turns those into per-instance parameters, so each transistor gets its own draw scaled
by the PDK's own slopes. Check: zero mismatch reproduces nominal exactly; MC means match nominal.

## Three results point at the same missing block

1. The VCO's free-running frequency at a fixed Vctrl varies 2.4× across corners (1.10 GHz SS to 2.68 GHz FF at 1.0 V).
2. The loop filter is only buildable with a low-gain, band-switched VCO.
3. The bang-bang loop can't acquire frequency beyond ±1 %, and vote-balance lock detection is unreliable.

All three are fixed by a **reference-clock frequency loop**: count VCO cycles against the 100 MHz
PCIe reference, select the VCO band, then hand over to the data-driven loop, and use the same
counter to qualify lock.

## Files
- `sim/` — ngspice netlists and drivers (`run_vco.py`, `cp_mismatch.sp`, `plot_blocks.py`)
- `sim/dc/dc_analysis.py` — DC operating points and transfer curves
- `sim/an/` — full analysis suite (`run_analyses.py`, `make_mc_lib.py`), raw outputs in `runs/`
- `loop/loop_design.py` — loop sizing and Bode/jitter plots from the measured K_VCO
- `rtl/` — `bbpd_halfrate`, `lock_detect`, `div2`, `deser_1to8`, `prbs7_checker_2b`, `cdr_digital_top`
- `tb/tb_cdr.v` — closed-loop testbench; overrides: `+KP= +KI= +VCO_PPM= +SJ_UI= +FLIP_AT=`
- `xschem/` — schematics, symbols, testbenches, renders, `verify.sh`
- `results/` — all plots

## Caveats — say these out loud at the review
- The analog half of the closed-loop sim is **behavioural**. Transistor-level blocks are simulated standalone, not yet in the loop.
- VCO numbers are **pre-layout**; 3 fF/node is an estimate, not extraction.
- The jitter-tolerance plot is a **linear model**; a bang-bang loop's true tolerance is amplitude-dependent.
- The PCIe tolerance mask is not overlaid yet.
- Single-ended ring; a half-rate CDR needs quadrature clocks, so the real VCO will be differential (4-stage) or use a quadrature generator.
