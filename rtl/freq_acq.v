`timescale 1ps/1fs
// Reference-clock frequency acquisition: VCO band select + frequency-locked loop.
//
// Why it exists (mid-term findings): the bang-bang loop alone pulls in only
// about ±1 %, the VCO frequency spreads ~3x across corners, and the old lock
// detector could report "locked" while the loop was slipping at a 2 % offset.
// This block brings the VCO to the right frequency using the 100 MHz PCIe
// reference clock first, then hands over to the phase detector, and keeps
// checking the frequency so the lock flag can be qualified by it.
//
// Clock domains
//   clk_vco : the half-rate VCO clock (clk_i). Only a free-running Gray counter
//             lives here.
//   refclk  : 100 MHz reference. Everything else, including the state machine,
//             runs here, so the block works even while the VCO is far off.
//   The Gray count crosses into refclk through a 2-flop synchroniser; a Gray
//   code changes one bit per step, so a sample is never off by more than one.
//
// Measurement: count VCO cycles over WIN reference cycles.
//   expected count = RATIO2/2 * WIN, RATIO2 = 2 * f_vco / f_ref
//   Gen1: f_vco = 1.25 GHz -> RATIO2 = 25.   Gen2: 2.5 GHz -> RATIO2 = 50.
//
// States
//   S_BAND : VCTRL held at mid-rail (vctrl_hold = 1). Successive approximation
//            on the band code, MSB first, one short window per bit: keep a bit
//            if the VCO is still too slow with it set. Ends on the fastest band
//            that is not faster than the target, so the fine loop pulls up.
//   S_FLL  : VCTRL released. Each window the count error drives the charge
//            pump through fll_up / fll_dn for |error| * FLL_GAIN reference
//            cycles (proportional frequency correction; half gain right after
//            an overshoot, which damps the loop at the fast corner). The window during
//            which the correction is applied is not measured, so every
//            measurement sees a settled frequency. If the correction keeps
//            pushing the same way for SAT_WINS windows, the fine range is used
//            up, so step the band by one and continue.
//            FLL_GOOD windows in a row within TOL_FLL -> S_TRACK.
//   S_TRACK: phase detector drives the loop (track = 1). Frequency is still
//            measured every window: freq_ok while within TOL_LOCK, back to
//            S_FLL after two windows outside TOL_RELOCK.
module freq_acq #(
    parameter BW        = 4,     // band code width (2^BW bands, higher = faster)
    parameter CW        = 13,    // VCO counter width (must exceed the largest count, 6400 at Gen2)
    parameter WIN_BAND  = 32,    // reference cycles per window during band search
    parameter WIN_FLL   = 64,    // reference cycles per window in S_FLL (Gen1: 1 count = 1250 ppm)
    parameter WIN       = 128,   // reference cycles per window in S_TRACK (Gen1: 1 count = 625 ppm)
    parameter TOL_FLL   = 3,     // |error| counts (WIN_FLL window) to leave S_FLL (0.375 % at Gen1)
    parameter TOL_LOCK  = 10,    // |error| counts for freq_ok (Gen1: 6250 ppm, covers SSC + 300 ppm)
    parameter TOL_RELOCK= 16,    // |error| counts that send S_TRACK back to S_FLL
    parameter FLL_GAIN  = 2,     // charge-pump reference cycles per count of error
    parameter FLL_MAX   = 60,    // cap on pulse length (must stay below WIN_FLL)
    parameter SAT_WINS  = 6,     // same-direction FLL windows before a band step
    parameter FLL_GOOD  = 1      // windows within TOL_FLL needed to leave S_FLL
) (
    input  wire          refclk,
    input  wire          clk_vco,
    input  wire          rst_n,
    input  wire          gen2,        // 0: 2.5 GT/s (VCO 1.25 GHz), 1: 5 GT/s (VCO 2.5 GHz)
    output reg  [BW-1:0] band,
    output reg           vctrl_hold,  // force VCTRL to mid-rail (band search)
    output reg           fll_up,      // charge pump: raise VCTRL (VCO too slow)
    output reg           fll_dn,      // charge pump: lower VCTRL (VCO too fast)
    output reg           track,       // phase detector owns the loop
    output reg           freq_ok,     // measured frequency within TOL_LOCK
    output reg  [1:0]    state,
    output reg  signed [CW-1:0] last_err   // last measured count error (for test/debug)
);
    localparam S_BAND = 2'd0, S_FLL = 2'd1, S_TRACK = 2'd2;

    // ---------------- VCO domain: free-running Gray counter ----------------
    reg [CW-1:0] vbin, vgray;
    always @(posedge clk_vco or negedge rst_n)
        if (!rst_n) begin
            vbin <= {CW{1'b0}}; vgray <= {CW{1'b0}};
        end else begin
            vbin  <= vbin + 1'b1;
            vgray <= (vbin + 1'b1) ^ ((vbin + 1'b1) >> 1);
        end

    // ---------------- reference domain ----------------
    reg [CW-1:0] g_s1, g_s2;
    always @(posedge refclk or negedge rst_n)
        if (!rst_n) begin g_s1 <= {CW{1'b0}}; g_s2 <= {CW{1'b0}}; end
        else        begin g_s1 <= vgray;      g_s2 <= g_s1;      end

    // Gray -> binary: bit i is the XOR of all Gray bits from i upward
    function [CW-1:0] gray2bin;
        input [CW-1:0] g;
        integer j;
        begin
            for (j = 0; j < CW; j = j + 1)
                gray2bin[j] = ^(g >> j);
        end
    endfunction
    wire [CW-1:0] g_bin = gray2bin(g_s2);

    // window timing
    reg  [7:0]   wcnt;                         // counts reference cycles in a window
    wire [7:0]   wlen = (state == S_BAND) ? WIN_BAND[7:0] : (state == S_FLL) ? WIN_FLL[7:0] : WIN[7:0];
    wire         wend = (wcnt == wlen - 8'd1);
    reg  [CW-1:0] prev;
    reg          first;                        // first window after reset/band change: discard
    wire [CW-1:0] count = g_bin - prev;        // VCO cycles in the window (mod 2^CW)

    // expected count and error
    // expected counts are constants per window length: no multiplier in hardware
    localparam [CW-1:0] T1_BAND = 25 * WIN_BAND / 2, T1_FLL = 25 * WIN_FLL / 2, T1_TRK = 25 * WIN / 2;
    wire [CW-1:0] target1 = (state == S_BAND) ? T1_BAND : (state == S_FLL) ? T1_FLL : T1_TRK;
    wire [CW-1:0] target  = gen2 ? (target1 << 1) : target1;   // Gen2 VCO runs twice as fast
    wire signed [CW-1:0] err = $signed(count) - $signed(target);
    wire [CW-1:0] aerr = err[CW-1] ? -err : err;
    // tolerances scale with the count (Gen2 counts twice as fast)
    wire [CW-1:0] tol_fll    = gen2 ? TOL_FLL * 2    : TOL_FLL;
    wire [CW-1:0] tol_lock   = gen2 ? TOL_LOCK * 2   : TOL_LOCK;
    wire [CW-1:0] tol_relock = gen2 ? TOL_RELOCK * 2 : TOL_RELOCK;

    // band search bookkeeping
    reg [BW-1:0] bit_sel;                      // one-hot: band bit under test
    // FLL bookkeeping
    reg [7:0]  pulse_left;
    reg        pulse_dir;                      // 1 = up
    reg [3:0]  same_dir;
    reg        last_dir;
    reg [1:0]  good, bad;

    // pulse length for this window's correction
    // after an overshoot (error changed sign) use half the gain: damps the loop at fast corners
    wire          flip = (same_dir != 4'd0) && (err[CW-1] != last_dir);
    wire [CW-1:0] want = flip ? ((aerr * FLL_GAIN) >> 1) : (aerr * FLL_GAIN);
    wire [7:0]    plen = (want > FLL_MAX) ? FLL_MAX[7:0] : want[7:0];

    always @(posedge refclk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_BAND; band <= {1'b1, {(BW-1){1'b0}}}; bit_sel <= {1'b1, {(BW-1){1'b0}}};
            vctrl_hold <= 1'b1; fll_up <= 1'b0; fll_dn <= 1'b0; track <= 1'b0; freq_ok <= 1'b0;
            wcnt <= 8'd0; prev <= {CW{1'b0}}; first <= 1'b1;
            pulse_left <= 8'd0; pulse_dir <= 1'b0; same_dir <= 4'd0; last_dir <= 1'b0;
            good <= 2'd0; bad <= 2'd0; last_err <= {CW{1'b0}};
        end else begin
            // ---- charge-pump pulse generator (runs every reference cycle) ----
            if (pulse_left != 8'd0) begin
                pulse_left <= pulse_left - 8'd1;
                fll_up <= pulse_dir; fll_dn <= ~pulse_dir;
            end else begin
                fll_up <= 1'b0; fll_dn <= 1'b0;
            end

            // ---- window ----
            if (!wend) begin
                wcnt <= wcnt + 8'd1;
            end else begin
                wcnt <= 8'd0;
                prev <= g_bin;
                first <= 1'b0;
                // a discarded window in S_FLL follows a band step: release VCTRL now
                if (first && state == S_FLL) vctrl_hold <= 1'b0;
                if (!first) begin
                    last_err <= err;
                    case (state)
                    // ---------------- band search (SAR) ----------------
                    S_BAND: begin
                        // VCO too fast with this bit set -> clear it
                        if (!err[CW-1] && err != 0) band <= band & ~bit_sel;
                        if (bit_sel[0]) begin
                            state <= S_FLL; first <= 1'b1;
                            same_dir <= 4'd0; good <= 2'd0;
                        end else begin
                            // set the next bit for the next window
                            band <= ((!err[CW-1] && err != 0) ? (band & ~bit_sel) : band) | (bit_sel >> 1);
                            bit_sel <= bit_sel >> 1;
                        end
                    end
                    // ---------------- frequency-locked loop ----------------
                    S_FLL: begin
                        if (aerr <= tol_fll) begin
                            same_dir <= 4'd0;
                            if (good == FLL_GOOD[1:0] - 2'd1) begin
                                state <= S_TRACK; track <= 1'b1; good <= 2'd0; bad <= 2'd0;
                            end else good <= good + 2'd1;
                        end else begin
                            good <= 2'd0;
                            pulse_left <= plen; pulse_dir <= err[CW-1];   // count low -> up
                            first <= 1'b1;   // the next window sees the correction happening: skip it
                            if (err[CW-1] == last_dir) same_dir <= same_dir + 4'd1;
                            else                       same_dir <= 4'd1;
                            last_dir <= err[CW-1];
                            // fine range exhausted: move one band in the needed direction
                            if (same_dir >= SAT_WINS[3:0] - 4'd1) begin
                                if (err[CW-1] && band != {BW{1'b1}}) band <= band + 1'b1;
                                if (!err[CW-1] && band != {BW{1'b0}}) band <= band - 1'b1;
                                same_dir <= 4'd0; vctrl_hold <= 1'b1; pulse_left <= 8'd0;
                                first <= 1'b1;
                            end
                        end
                        freq_ok <= 1'b0;
                    end
                    // ---------------- phase tracking ----------------
                    default: begin
                        freq_ok <= (aerr <= tol_lock);
                        if (aerr > tol_relock) begin
                            if (bad == 2'd1) begin
                                state <= S_FLL; track <= 1'b0; freq_ok <= 1'b0; bad <= 2'd0;
                                same_dir <= 4'd0; good <= 2'd0;
                            end else bad <= bad + 2'd1;
                        end else bad <= 2'd0;
                    end
                    endcase
                end
            end
        end
    end
endmodule
