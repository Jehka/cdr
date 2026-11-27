`timescale 1ps/1fs
// Lock detector: reference-clock frequency check + cycle-slip check.
//
// Mid-term bugs this version fixes
//   1. False lock while slipping at a 2 % frequency offset. The old detector
//      only asked whether early and late votes balanced over a window, and a
//      slipping loop balances them too. Now two independent checks must pass:
//        - freq_ok (from freq_acq): the VCO is within TOL_LOCK of the frequency
//          expected from the 100 MHz reference;
//        - no cycle slips (slip_detect): a drifting sampling point makes the
//          early/late decisions arrive in long same-sign runs that still
//          balance over the window. Long runs with a large imbalance are the
//          loop slewing to follow jitter, which is fine.
//   2. False unlock under 0.4 UI sinusoidal jitter. Vote imbalance measures how
//      hard the loop is slewing, not whether it has lost lock, so it is no
//      longer used. Lock is lost only on a frequency failure or on UNLOCK_WINS
//      slip windows in a row.
//
// locked = track & freq_ok & phase_ok
//   phase_ok sets after LOCK_WINS clean windows in a row, clears after
//   UNLOCK_WINS slip windows in a row. Windows with fewer than MIN_VOTES
//   decisions (long runs of identical bits: no information) are skipped.
// track and freq_ok come from the reference-clock domain and are synchronised here.
module lock_detect #(
    parameter WIN         = 512,
    parameter CW          = 11,
    parameter RUN_TH      = 8,     // decisions in a row that make a long run (Gen1)
    parameter RUN_TH2     = 16,    // the same at Gen2: see below
    parameter LONG_TH     = 64,    // long-run decisions per window ...
    parameter BAL_TH      = 64,    // ... while |late - early| stays this small: a slip window
    parameter LOCK_WINS   = 4,
    parameter UNLOCK_WINS = 2,
    parameter MIN_VOTES   = 32
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire [1:0]    early,
    input  wire [1:0]    late,
    input  wire          gen2,          // static rate setting
    input  wire          track_ref,     // from freq_acq (refclk domain)
    input  wire          freq_ok_ref,   // from freq_acq (refclk domain)
    output reg           locked,
    output wire          cal_clk_en,
    output wire [7:0]    long_runs,     // debug: long-run decisions in the last window
    output wire [CW-1:0] win_imbal      // debug: |late - early| in the last window
);
    // ---- synchronise the reference-domain flags ----
    reg [1:0] trk_s, fok_s;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin trk_s <= 2'b00; fok_s <= 2'b00; end
        else        begin trk_s <= {trk_s[0], track_ref}; fok_s <= {fok_s[0], freq_ok_ref}; end
    wire trk = trk_s[1];
    wire fok = fok_s[1];

    // ---- slip detector (also counts the decisions per window) ----
    wire          slip, wdone;
    wire [CW-1:0] win_votes;
    // Phase 2: the threshold must sit above the loop's own bang-bang dither runs, which
    // are set by the loop latency. That latency is fixed in nanoseconds, so at Gen2 it
    // spans twice as many decisions (full-transistor loop: ~8 decisions at Gen1 with the
    // dual-path VCO, ~12 at Gen2). Hence a threshold per rate.
    wire [5:0] run_th = gen2 ? RUN_TH2[5:0] : RUN_TH[5:0];
    slip_detect #(.WIN(WIN), .CW(CW), .LONG_TH(LONG_TH), .BAL_TH(BAL_TH)) u_slip (
        .clk(clk), .rst_n(rst_n), .en(trk), .run_th(run_th), .early(early), .late(late),
        .slip(slip), .wdone(wdone), .long_runs(long_runs), .win_votes(win_votes), .win_imbal(win_imbal));

    reg [3:0] good, bad;
    reg       phase_ok;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            good <= 0; bad <= 0; phase_ok <= 1'b0;
        end else if (!trk) begin
            good <= 0; bad <= 0; phase_ok <= 1'b0;
        end else if (wdone && win_votes >= MIN_VOTES[CW-1:0]) begin
            if (!slip) begin
                bad <= 0;
                if (good == LOCK_WINS[3:0] - 4'd1) phase_ok <= 1'b1;
                else                               good <= good + 4'd1;
            end else begin
                good <= 0;
                if (bad == UNLOCK_WINS[3:0] - 4'd1) phase_ok <= 1'b0;
                else                                bad <= bad + 4'd1;
            end
        end
    end

    always @(posedge clk or negedge rst_n)
        if (!rst_n) locked <= 1'b0;
        else        locked <= trk & fok & phase_ok;

    assign cal_clk_en = ~locked;
endmodule
