`timescale 1ps/1fs
// Cycle-slip detector for the bang-bang phase detector.
//
// When the loop is locked, the recovered clock dithers around the data edges,
// so the early/late decisions keep changing sign: runs of the same decision are
// short, even while the loop is following large jitter. When the clock runs at a
// different frequency from the data, the sampling point drifts steadily through
// the bit: the decisions come in long runs of the same sign (half a slip period
// each), even though early and late still balance over a window. That balance
// is what fooled the old lock detector.
//
// Each clk cycle the net decision is +1 (late), -1 (early) or 0 (no transition).
// Zeros are skipped. Every decision that extends a run beyond RUN_TH - 1 counts
// as a long-run decision. A slip window has LONG_TH or more of them while the
// window's net vote |late - early| stays within BAL_TH. Counting decisions, not
// runs, catches slow slips too (one run that lasts the whole window). The
// balance condition separates slipping from slewing: when the loop follows a
// large jitter it also makes long runs, but they all lean the same way.
// Limitation: a very fast slip (data more than about 2.5 % away from the clock)
// makes runs too short to see; freq_acq keeps the VCO near the reference, so
// that only happens when the incoming data itself is far outside the PCIe
// +/-300 ppm limit.
module slip_detect #(
    parameter WIN     = 256,
    parameter CW      = 10,
    parameter RUN_TH  = 8,
    parameter LONG_TH = 2,
    parameter BAL_TH  = 64
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    input  wire [5:0] run_th,      // long-run threshold in decisions (lock_detect picks it per rate)
    input  wire [1:0] early,
    input  wire [1:0] late,
    output reg        slip,        // last window was a slip window
    output reg        wdone,       // one-cycle strobe at each window end
    output reg [7:0]  long_runs,   // long-run decisions in the last window (debug)
    output reg [CW-1:0] win_votes, // decisions (early + late) in the last window
    output reg [CW-1:0] win_imbal  // |late - early| in the last window
);
    wire [1:0] ne = {1'b0, early[0]} + {1'b0, early[1]};
    wire [1:0] nl = {1'b0, late[0]}  + {1'b0, late[1]};
    wire       d_late  = nl > ne;
    wire       d_early = ne > nl;
    wire       d_any   = d_late | d_early;

    reg        last;               // 1 = last decision was late
    reg [5:0]  run;
    reg [7:0]  nlong;
    reg [CW-1:0] cyc, nvotes;
    reg signed [CW:0] net;
    wire signed [CW:0] dnet = $signed({{(CW-1){1'b0}}, nl}) - $signed({{(CW-1){1'b0}}, ne});
    wire signed [CW:0] net_end = net + dnet;
    wire [CW:0] anet = net_end[CW] ? -net_end : net_end;
    wire [CW-1:0] v_inc = {{(CW-3){1'b0}}, {1'b0, ne} + {1'b0, nl}};
    wire       wend = (cyc == WIN[CW-1:0] - 1'b1);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            last <= 1'b0; run <= 6'd0; nlong <= 8'd0; cyc <= {CW{1'b0}};
            slip <= 1'b0; wdone <= 1'b0; long_runs <= 8'd0; nvotes <= {CW{1'b0}}; win_votes <= {CW{1'b0}};
            net <= 0; win_imbal <= {CW{1'b0}};
        end else if (!en) begin
            run <= 6'd0; nlong <= 8'd0; cyc <= {CW{1'b0}}; slip <= 1'b0; wdone <= 1'b0; nvotes <= {CW{1'b0}}; net <= 0;
        end else begin
            wdone <= wend;
            cyc   <= wend ? {CW{1'b0}} : cyc + 1'b1;
            if (d_any) begin
                if (d_late == last && run != 6'd0) begin
                    if (run != 6'd63) run <= run + 6'd1;
                    // count every decision from the RUN_TH-th onward: a slow slip
                    // gives one very long run, a fast slip many medium ones
                    if (run >= run_th - 6'd1 && !wend && nlong != 8'hFF) nlong <= nlong + 8'd1;
                end else begin
                    run <= 6'd1; last <= d_late;
                end
            end
            if (wend) begin
                slip <= (nlong >= LONG_TH[7:0]) && (anet <= BAL_TH[CW:0]);
                win_imbal <= anet[CW] ? {CW{1'b1}} : anet[CW-1:0];   // saturate for the debug output
                net <= 0;
                long_runs <= nlong;
                nlong <= 8'd0;
                win_votes <= nvotes + v_inc;
                nvotes <= {CW{1'b0}};
            end else begin
                nvotes <= nvotes + v_inc;
                net <= net_end;
            end
        end
    end
endmodule
