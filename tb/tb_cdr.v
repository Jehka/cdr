`timescale 1ps/1fs
// Closed-loop CDR testbench.
//
// Digital half (DUT): cdr_digital_top, real RTL (phase detector, frequency
// acquisition, lock detect, deserializer, PRBS checker).
// Analog half (behavioural): banded VCO, charge pump and loop filter, modelled
// on a real-valued control voltage VCTRL:
//   f_vco = PROC * (F_B0 * BSTEP^band + KF * (VCTRL - VMID)) * (1 + VCO_PPM)
//   PROC models the process/temperature corner (0.7 slow ... 1.4 fast, from the
//   ngspice tuning curves). VCTRL is moved by the FLL pulses (per refclk cycle)
//   and by the phase-detector votes (per clk_i cycle); the proportional path is
//   a direct phase step, as before.
//
// Stimulus: PRBS7 NRZ at 2.5 GT/s (or 5 GT/s with +GEN2=1) with a static
// frequency offset, sinusoidal and random jitter, and one 64-bit run of
// identical bits (CID). Reference clock: 100 MHz with its own ppm offset.
module tb_cdr;
    // ---------------- stimulus ----------------
    integer GEN2    = 0;
    real UI_NOM     = 400.0;     // ps (set to 200 for Gen2)
    real DATA_PPM   = 300.0;     // data rate vs nominal (ppm, + = faster)
    real REF_PPM    = 0.0;       // reference clock vs nominal (ppm)
    real SJ_UI      = 0.10;      // sinusoidal jitter amplitude, UI (peak)
    real SJ_F       = 1.0e6;     // SJ frequency, Hz
    real RJ_PS      = 2.0;       // random jitter, ps rms
    integer CID_AT  = 50000;     // bit index where the CID run starts
    integer CID_LEN = 64;
    real T_END      = 30.0e6;    // ps (30 us)
    integer FLIP_AT = -1;        // bit index to corrupt on purpose (-1 = none)

    // ---------------- behavioural analog ----------------
    real PROC    = 1.0;          // corner: 0.7 slow, 1.0 typical, 1.4 fast
    real VCO_PPM = 0.0;          // extra VCO offset on top of the corner
    // Band table: 16 bands, 10 % apart, 0.8 GHz to 3.34 GHz at PROC = 1. This is
    // the coarse range the band-switched VCO must provide so that Gen1 (1.25 GHz)
    // is reachable at the fast corner and Gen2 (2.5 GHz) at the slow corner.
    real F_B0    = 0.8e9;        // band 0 frequency at PROC = 1 (Hz)
    real BSTEP   = 1.10;         // ratio between neighbouring bands
    real KF      = 1.0e9;        // fine tuning gain, Hz/V, at PROC = 1
    real VMID    = 0.9, VMIN = 0.5, VMAX = 1.3;
    real DV_FLL  = 0.87e-3;      // V per refclk cycle of FLL pulse (5 uA into 57.6 pF for 10 ns)
    real DV_BB   = 6.25e-6;      // V per net phase vote (integral path; only with +PUMP=0)
    // Phase 2: +PUMP=1 (default) models the integral path as the circuit has it: the pump is
    // driven by up = |late, dn = |early for one clk_i cycle, at the tracking current
    // ITRK * (4 + band) / 4 into C1. +PUMP=0 restores the old fixed DV_BB per vote.
    integer PUMP = 1;
    real ITRK    = 1.25e-6;      // tracking pump current at band 0 (A)
    real C1      = 52.0e-12;     // integral capacitor (F)
    real KP      = 2.0;          // ps phase step per net vote (proportional path)

    initial begin
        if ($value$plusargs("GEN2=%d", GEN2)) ;
        if (GEN2) begin UI_NOM = 200.0; DV_BB = 2.0 * DV_BB; KP = 1.0; end
        if ($value$plusargs("DATA_PPM=%f", DATA_PPM)) ;
        if ($value$plusargs("REF_PPM=%f", REF_PPM)) ;
        if ($value$plusargs("SJ_UI=%f", SJ_UI)) ;
        if ($value$plusargs("SJ_F=%f", SJ_F)) ;
        if ($value$plusargs("PROC=%f", PROC)) ;
        if ($value$plusargs("VCO_PPM=%f", VCO_PPM)) ;
        if ($value$plusargs("KP=%f", KP)) ;
        if ($value$plusargs("DV_BB=%f", DV_BB)) ;
        if ($value$plusargs("PUMP=%d", PUMP)) ;
        if ($value$plusargs("ITRK=%f", ITRK)) ;
        if ($value$plusargs("FLIP_AT=%d", FLIP_AT)) ;
        if ($value$plusargs("T_END=%f", T_END)) ;
        $display("run: GEN2=%0d PROC=%0.2f VCO_PPM=%0.0f DATA_PPM=%0.0f REF_PPM=%0.0f SJ_UI=%0.2f SJ_F=%0.2e KP=%0.2f FLIP_AT=%0d",
                 GEN2, PROC, VCO_PPM, DATA_PPM, REF_PPM, SJ_UI, SJ_F, KP, FLIP_AT);
    end

    reg clk_i = 0, clk_q = 0, refclk = 0, rst_n = 1, data = 0, chk_en = 0;
    wire [1:0] cp_early, cp_late, acq_state;
    wire fll_up, fll_dn, vctrl_hold, track, freq_ok;
    wire [3:0] band;
    wire [12:0] acq_err;
    wire locked, cal_clk_en, clk_word, word_valid;
    wire [7:0] long_runs;
    wire [10:0] slip_imbal;
    wire [7:0] word;
    wire [31:0] err_cnt, bit_cnt;

    // behavioural VCO: ideal complements for the 180 / 270 degree phases
    wire clk_ib = ~clk_i, clk_qb = ~clk_q;
    cdr_digital_top dut (
        .clk_i(clk_i), .clk_q(clk_q), .clk_ib(clk_ib), .clk_qb(clk_qb), .refclk(refclk), .rst_n(rst_n), .gen2(GEN2[0]),
        .data(data), .chk_en(chk_en),
        .cp_early(cp_early), .cp_late(cp_late), .fll_up(fll_up), .fll_dn(fll_dn),
        .vctrl_hold(vctrl_hold), .band(band),
        .track(track), .freq_ok(freq_ok), .acq_state(acq_state), .acq_err(acq_err),
        .locked(locked), .long_runs(long_runs), .slip_imbal(slip_imbal), .cal_clk_en(cal_clk_en),
        .clk_word(clk_word), .word(word), .word_valid(word_valid),
        .err_cnt(err_cnt), .bit_cnt(bit_cnt));

    // ---------------- reference clock, 100 MHz ----------------
    real tref;
    initial begin
        #1;   // let the plusargs settle
        tref = 10000.0 * (1.0 - REF_PPM * 1e-6);
        forever #(tref / 2.0) refclk = ~refclk;
    end

    // ---------------- data source ----------------
    real ui_data, t_edge;
    integer k, seed;
    reg [6:0] hist;
    reg in_cid;
    initial begin
        #1;
        seed = 7;
        ui_data = UI_NOM * (1.0 - DATA_PPM * 1e-6);
        hist = 7'b1010110;
        in_cid = 0;
        for (k = 1; k > 0; k = k + 1) begin
            t_edge = k * ui_data
                   + SJ_UI * UI_NOM * $sin(2.0 * 3.14159265358979 * SJ_F * k * ui_data * 1e-12)
                   + RJ_PS * ($dist_normal(seed, 0, 1000) / 1000.0);
            if (t_edge > $realtime) #(t_edge - $realtime);
            in_cid = (k >= CID_AT) && (k < CID_AT + CID_LEN);
            if (in_cid) data = 1'b0;
            else begin
                data = hist[6] ^ hist[5];
                hist = {hist[5:0], hist[6] ^ hist[5]};
                if (k == FLIP_AT) data = ~data;
            end
        end
    end

    // mask the PRBS checker across the CID splice
    always @(posedge clk_i)
        chk_en <= !(($realtime > (CID_AT - 16) * ui_data) && ($realtime < (CID_AT + CID_LEN + 16) * ui_data));

    // ---------------- behavioural VCO (half-rate, quadrature) ----------------
    real vctrl, fvco, pstep, dly;
    // public_flat_rw: without it Verilator assumes the VCO process never sees
    // tvco change (it is written by other processes) and keeps the first value
    real tvco /* verilator public_flat_rw */;
    // Phase 2: measured band table of the rev D transistor VCO (tb/vco_table.vh), linear in
    // VCTRL between the 0.6 V and 1.2 V points, interpolated between corners by PROC
    // (0.7 = SS, 1.0 = TT, 1.4 = FF). +GEOM=1 restores the original geometric 10 % model.
    real VT06 [0:47];
    real VT12 [0:47];
    `include "vco_table.vh"
    integer GEOM = 0;
    initial if ($value$plusargs("GEOM=%d", GEOM)) ;
    function real f_tab;  // one corner's table: ci = 0 SS, 1 TT, 2 FF
        input integer ci;
        input integer b;
        input real vc;
        real v;
        begin
            v = (vc < VMIN) ? VMIN : ((vc > VMAX) ? VMAX : vc);
            f_tab = VT06[ci * 16 + b] + (VT12[ci * 16 + b] - VT06[ci * 16 + b]) * (v - 0.6) / 0.6;
        end
    endfunction
    function real f_of;   // VCO frequency for a band and control voltage
        input integer b;
        input real vc;
        begin
            if (GEOM)
                f_of = PROC * (F_B0 * (BSTEP ** b) + KF * (vc - VMID)) * (1.0 + VCO_PPM * 1e-6);
            else if (PROC <= 1.0)
                f_of = (f_tab(0, b, vc) + (f_tab(1, b, vc) - f_tab(0, b, vc)) * ((PROC < 0.7 ? 0.7 : PROC) - 0.7) / 0.3)
                       * (1.0 + VCO_PPM * 1e-6);
            else
                f_of = (f_tab(1, b, vc) + (f_tab(2, b, vc) - f_tab(1, b, vc)) * ((PROC > 1.4 ? 1.4 : PROC) - 1.0) / 0.4)
                       * (1.0 + VCO_PPM * 1e-6);
        end
    endfunction
    initial begin
        vctrl = VMID; pstep = 0.0;
        #1;
        fvco = f_of(band, vctrl); tvco = 1.0e12 / fvco;
        #(137.0);
        forever begin
            // take the proportional phase step accumulated since the last edge
            // (read and cleared here, a quarter period away from the clk_i edge
            // that produces it, so no simulator ordering race)
            dly = tvco / 4.0 + pstep; pstep = 0.0;
            #(dly) clk_i = 1'b1;
            #(tvco / 4.0) clk_q = 1'b1;
            #(tvco / 4.0) clk_i = 1'b0;
            #(tvco / 4.0) clk_q = 1'b0;
        end
    end

    // ---------------- behavioural charge pump + loop filter ----------------
    // FLL pulses: one VCTRL step per refclk cycle while fll_up / fll_dn is high
    always @(posedge refclk) begin
        if (vctrl_hold) vctrl = VMID;
        else if (fll_up) vctrl = vctrl + DV_FLL;
        else if (fll_dn) vctrl = vctrl - DV_FLL;
        if (vctrl > VMAX) vctrl = VMAX;
        if (vctrl < VMIN) vctrl = VMIN;
        fvco = f_of(band, vctrl); tvco = 1.0e12 / fvco;
    end
    // phase-detector votes (already gated by track inside the RTL)
    integer v;
    always @(posedge clk_i) begin
        v = (cp_late[0] + cp_late[1]) - (cp_early[0] + cp_early[1]);
        if (PUMP)                         // integral path: late -> raise VCTRL -> faster
            vctrl = vctrl + ITRK * (4.0 + band) / 4.0 * tvco * 1.0e-12 / C1
                            * (((cp_late != 2'b00) ? 1.0 : 0.0) - ((cp_early != 2'b00) ? 1.0 : 0.0));
        else
            vctrl = vctrl + DV_BB * v;
        if (vctrl > VMAX) vctrl = VMAX;
        if (vctrl < VMIN) vctrl = VMIN;
        fvco  = f_of(band, vctrl); tvco = 1.0e12 / fvco;
        pstep = pstep - KP * v;           // proportional path: late -> advance edge
    end

    // ---------------- logging ----------------
    integer fh, ncyc;
    real x, perr, terr;
    initial begin
        fh = $fopen("cdr_log.csv", "w");
        $fwrite(fh, "t_ps,track_err_ui,vco_freq_ghz,vctrl,band,state,track,freq_ok,locked,in_cid\n");
        ncyc = 0;
    end
    always @(posedge clk_i) begin
        ncyc = ncyc + 1;
        x    = $realtime / ui_data;
        perr = (x - $floor(x)) - 0.5;
        terr = perr - SJ_UI * $sin(2.0 * 3.14159265358979 * SJ_F * $realtime * 1e-12);
        terr = terr - $floor(terr + 0.5);
        if (ncyc % 8 == 0)
            $fwrite(fh, "%0.1f,%0.5f,%0.6f,%0.5f,%0d,%0d,%0d,%0d,%0d,%0d\n",
                    $realtime, terr, fvco / 1e9, vctrl, band, acq_state, track, freq_ok, locked, in_cid);
    end

    // ---------------- independent BER monitor (ignores the lock flag) ----------
    // Counts from 3 us after frequency acquisition hands over to the phase loop,
    // whether or not the lock flag ever rises; masked across the CID splice.
    reg  [6:0] th;
    integer tb_err = 0, tb_bits = 0;
    wire [1:0] rd = dut.u_pd.rdata;
    reg tb_win;
    real t_lock, t_unlock_last, t_track;
    integer n_unlock = 0;
    initial th = 0;
    always @(posedge clk_i) begin
        tb_win = (t_track > 0) && ($realtime > t_track + 3.0e6) &&
                 !(($realtime > (CID_AT - 16) * ui_data) && ($realtime < (CID_AT + CID_LEN + 16) * ui_data));
        if (tb_win) begin
            tb_err  = tb_err + (rd[1] ^ th[6] ^ th[5]) + (rd[0] ^ th[5] ^ th[4]);
            tb_bits = tb_bits + 2;
        end
        th = {th[4:0], rd};
    end

    // ---------------- lock-detector head-to-head (phase 2, for the paper) ----------
    // Three detectors watch the SAME phase-detector decisions; none of them affects
    // the loop (only the design's own detector gates the RTL checker):
    //   new  : the design's detector (slip detector + frequency check), dut.locked
    //   slip : the same detector with the frequency check forced true (slip only)
    //   vb   : the mid-term vote-balance detector (tb/lock_detect_vb.v)
    // Truth per 512-cycle window, from the independent BER monitor above: a window
    // is "bad" if it had any bit error. Scored inside the BER monitor's span only.
    //   false-lock window  = flag high at window end while the window was bad
    //   missed-lock window = flag low at window end while the window was clean
    wire locked_vb, locked_slip;
    lock_detect_vb u_vb (.clk(clk_i), .rst_n(rst_n), .early(dut.u_pd.early), .late(dut.u_pd.late),
                         .locked(locked_vb), .cal_clk_en());
    lock_detect u_slip_only (.clk(clk_i), .rst_n(rst_n), .early(dut.u_pd.early), .late(dut.u_pd.late), .gen2(GEN2[0]),
                             .track_ref(track), .freq_ok_ref(1'b1), .locked(locked_slip),
                             .cal_clk_en(), .long_runs(), .win_imbal());
    integer ld_cyc = 0, ld_err0 = 0, ld_win = 0, ld_bad = 0;
    integer fl_new = 0, ml_new = 0, fl_slip = 0, ml_slip = 0, fl_vb = 0, ml_vb = 0;
    always @(posedge clk_i) if (tb_win) begin
        ld_cyc = ld_cyc + 1;
        if (ld_cyc == 512) begin
            ld_cyc = 0; ld_win = ld_win + 1;
            if (tb_err != ld_err0) begin
                ld_bad = ld_bad + 1;
                fl_new = fl_new + locked; fl_slip = fl_slip + locked_slip; fl_vb = fl_vb + locked_vb;
            end else begin
                ml_new = ml_new + !locked; ml_slip = ml_slip + !locked_slip; ml_vb = ml_vb + !locked_vb;
            end
            ld_err0 = tb_err;
        end
    end

    // ---------------- run ----------------
    initial begin
        t_lock = -1; t_unlock_last = -1; t_track = -1;
        $dumpfile("cdr.vcd");
        $dumpvars(1, tb_cdr);
        $dumpvars(1, dut);
        #(0.5)    rst_n = 1'b0;   // real falling edge, so every async reset fires
        #(999.5)  rst_n = 1'b1;
        @(posedge track) begin
            t_track = $realtime;
            $display("TRACK (frequency acquired) at %0.3f us, band %0d", $realtime / 1e6, band);
        end
    end
    always @(posedge locked) begin
        if (t_lock < 0) begin
            t_lock = $realtime;
            $display("LOCK acquired at %0.3f us (from reset release at 0.001 us)", t_lock / 1e6);
        end
    end
    always @(negedge locked) if (t_lock > 0) begin
        n_unlock = n_unlock + 1; t_unlock_last = $realtime;
    end
    initial begin
        #(T_END);
        $display("final: band %0d  VCTRL %0.4f V  VCO %0.6f GHz  (data/2 = %0.6f GHz)",
                 band, vctrl, fvco / 1e9, 0.5e3 / ui_data);
        $display("locked=%0d  unlock events after first lock=%0d  RTL PRBS bits=%0d errors=%0d",
                 locked, n_unlock, bit_cnt, err_cnt);
        $display("TB monitor (lock-independent, from track+3us): bits=%0d errors=%0d", tb_bits, tb_err);
        $display("LDCMP windows=%0d bad=%0d new_fl=%0d new_ml=%0d slip_fl=%0d slip_ml=%0d vb_fl=%0d vb_ml=%0d end_new=%0d end_slip=%0d end_vb=%0d",
                 ld_win, ld_bad, fl_new, ml_new, fl_slip, ml_slip, fl_vb, ml_vb, locked, locked_slip, locked_vb);
        $fclose(fh);
        $finish;
    end
endmodule
