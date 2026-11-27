`timescale 1ps/1fs
// Mid-term (vote-balance) lock detector, kept as a passive reference for the
// phase-2 head-to-head comparison (tb/compare_ld.sh). Not used in the design.
// Lock detector driven by the bang-bang phase detector votes.
//
// When the loop is locked, early and late votes dither around zero. When it is
// not, a residual frequency offset makes the phase slip and the votes are
// biased. The detector counts votes over a window of WIN clk_i cycles:
//   |early - late| <= LOCK_TH    in a window  -> one good window
//   LOCK_WINS good windows in a row          -> locked = 1
//   |early - late| >  UNLOCK_TH  in a window  -> locked = 0 immediately
// Windows with fewer than MIN_VOTES votes (long CID runs) are ignored: the
// detector holds its state rather than declaring lock or loss on no data.
// It also produces clk_en, used to clock-gate calibration logic when locked.
module lock_detect_vb #(
    parameter WIN       = 256,
    parameter CW        = 10,      // counter width, must hold 2*WIN
    parameter LOCK_TH   = 24,
    parameter UNLOCK_TH = 64,
    parameter LOCK_WINS = 4,
    parameter MIN_VOTES = 32
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire [1:0]    early,
    input  wire [1:0]    late,
    output reg           locked,
    output wire          cal_clk_en
);
    reg [CW-1:0] n_early, n_late;
    reg [CW-1:0] cyc;
    reg [2:0]    good;

    wire [1:0] e_inc = early[0] + early[1];
    wire [1:0] l_inc = late[0]  + late[1];
    wire       wend  = (cyc == WIN - 1);

    wire [CW-1:0] diff  = (n_early > n_late) ? n_early - n_late : n_late - n_early;
    wire [CW:0]   votes = n_early + n_late;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            n_early <= 0; n_late <= 0; cyc <= 0; good <= 0; locked <= 1'b0;
        end else if (wend) begin
            cyc <= 0; n_early <= 0; n_late <= 0;
            if (votes >= MIN_VOTES) begin
                if (diff > UNLOCK_TH) begin
                    good <= 0; locked <= 1'b0;
                end else if (diff <= LOCK_TH) begin
                    if (good == LOCK_WINS - 1) locked <= 1'b1;
                    else                       good   <= good + 1'b1;
                end else begin
                    good <= 0;
                end
            end
        end else begin
            cyc     <= cyc + 1'b1;
            n_early <= n_early + e_inc;
            n_late  <= n_late  + l_inc;
        end
    end

    assign cal_clk_en = ~locked;
endmodule
