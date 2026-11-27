`timescale 1ps/1fs
// Digital half of the CDR: phase detector, frequency acquisition, lock detect,
// divider, deserializer and PRBS checker. The analog half (charge pump, loop
// filter, VCO) is behavioural in the testbench and transistor-level in ngspice.
//
// Charge-pump control: while freq_acq is acquiring (track = 0) the charge pump
// is driven by fll_up / fll_dn and the phase detector votes are blocked; once
// track = 1 the phase detector votes (cp_early / cp_late) drive it.
module cdr_digital_top #(
    parameter BW = 4
) (
    input  wire          clk_i,
    input  wire          clk_q,
    input  wire          clk_ib,       // 180 deg (phase 2: PD samples on four rising edges)
    input  wire          clk_qb,       // 270 deg
    input  wire          refclk,       // 100 MHz PCIe reference
    input  wire          rst_n,
    input  wire          gen2,
    input  wire          data,
    input  wire          chk_en,
    // to the analog half
    output wire [1:0]    cp_early,     // phase votes to the charge pump (gated by track)
    output wire [1:0]    cp_late,
    output wire          fll_up,
    output wire          fll_dn,
    output wire          vctrl_hold,
    output wire [BW-1:0] band,
    // status
    output wire          track,
    output wire          freq_ok,
    output wire [1:0]    acq_state,
    output wire [12:0]   acq_err,      // last frequency count error (debug)
    output wire          locked,
    output wire [7:0]    long_runs,    // slip detector debug
    output wire [10:0]   slip_imbal,   // slip detector debug
    output wire          cal_clk_en,
    output wire          clk_word,
    output wire [7:0]    word,
    output wire          word_valid,
    output wire [31:0]   err_cnt,
    output wire [31:0]   bit_cnt
);
    wire [1:0] early, late, rdata;

    bbpd_halfrate u_pd (
        .clk_i(clk_i), .clk_q(clk_q), .clk_ib(clk_ib), .clk_qb(clk_qb), .rst_n(rst_n), .data(data),
        .early(early), .late(late), .rdata(rdata));

    freq_acq #(.BW(BW)) u_fa (
        .refclk(refclk), .clk_vco(clk_i), .rst_n(rst_n), .gen2(gen2),
        .band(band), .vctrl_hold(vctrl_hold), .fll_up(fll_up), .fll_dn(fll_dn),
        .track(track), .freq_ok(freq_ok), .state(acq_state), .last_err(acq_err));

    // track is a refclk-domain level; bring it into clk_i before gating votes
    reg [1:0] trk_s;
    always @(posedge clk_i or negedge rst_n)
        if (!rst_n) trk_s <= 2'b00;
        else        trk_s <= {trk_s[0], track};
    assign cp_early = early & {2{trk_s[1]}};
    assign cp_late  = late  & {2{trk_s[1]}};

    lock_detect u_ld (
        .clk(clk_i), .rst_n(rst_n), .early(early), .late(late), .gen2(gen2),
        .track_ref(track), .freq_ok_ref(freq_ok),
        .locked(locked), .cal_clk_en(cal_clk_en), .long_runs(long_runs), .win_imbal(slip_imbal));

    div2 u_div (.clk(clk_i), .rst_n(rst_n), .clk_div(clk_word));

    deser_1to8 u_des (
        .clk(clk_i), .rst_n(rst_n), .din(rdata),
        .word(word), .word_valid(word_valid));

    prbs7_checker_2b u_chk (
        .clk(clk_i), .rst_n(rst_n), .en(chk_en & locked), .din(rdata),
        .err_cnt(err_cnt), .bit_cnt(bit_cnt));
endmodule
