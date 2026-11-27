`timescale 1ps/1fs
// Co-simulation wrapper: the real digital half (cdr_digital_top) inside ngspice,
// through the d_cosim XSPICE model (Verilator). The analog half (VCO, charge
// pump, loop filter) is a SPICE netlist; clocks come in through ADC bridges and
// the charge-pump / band controls go out through DAC bridges.
//
// Also here, because they are stimulus, not design:
//   - PRBS7 data source (x^7 + x^6 + 1, as the checker expects), one bit per
//     rising edge of bclk. bclk is an analog source in the netlist, so its
//     frequency offset and jitter are set there.
//
// Charge-pump drive (design decision for the transistor loop):
//   UP = any late vote | fll_up,  DN = any early vote | fll_dn.
// Votes are registered in the clk_i domain, so each pulse lasts one clk_i
// period. A lane that votes early while the other votes late drives UP and DN
// together, which cancels in the pump.
// All ports are scalar so the d_cosim port order is unambiguous; the counters
// are exported as scalar bits too (cnt_*), LSB first.
module cdr_cosim (
    input  wire clk_i,
    input  wire clk_q,
    input  wire clk_ib,
    input  wire clk_qb,
    input  wire refclk,
    input  wire bclk,
    input  wire rst_n,
    input  wire gen2,
    output wire up,
    output wire upb,
    output wire dn,
    output wire dnb,
    output wire hold,
    output wire band0,
    output wire band1,
    output wire band2,
    output wire band3,
    output wire track,
    output wire freq_ok,
    output wire locked,
    output wire data_o,
    output wire err0, output wire err1, output wire err2, output wire err3,
    output wire err4, output wire err5, output wire err6, output wire err7,
    output wire err8, output wire err9, output wire err10, output wire err11,
    output wire bit0, output wire bit1, output wire bit2, output wire bit3,
    output wire bit4, output wire bit5, output wire bit6, output wire bit7,
    output wire bit8, output wire bit9, output wire bit10, output wire bit11,
    output wire bit12, output wire bit13, output wire bit14, output wire bit15,
    output wire bit16, output wire bit17
);
    // ---------------- PRBS7 source ----------------
    reg [6:0] h;
    reg data;
    always @(posedge bclk or negedge rst_n)
        if (!rst_n) begin h <= 7'h5a; data <= 1'b0; end
        else begin data <= h[6] ^ h[5]; h <= {h[5:0], h[6] ^ h[5]}; end
    assign data_o = data;

    // ---------------- DUT ----------------
    wire [1:0] cp_early, cp_late, acq_state;
    wire [3:0] band;
    wire fll_up, fll_dn, vctrl_hold;
    wire [31:0] err_cnt, bit_cnt;
    /* verilator lint_off PINCONNECTEMPTY */
    cdr_digital_top #(.BW(4)) u (
        .clk_i(clk_i), .clk_q(clk_q), .clk_ib(clk_ib), .clk_qb(clk_qb), .refclk(refclk), .rst_n(rst_n), .gen2(gen2),
        .data(data), .chk_en(1'b1),
        .cp_early(cp_early), .cp_late(cp_late), .fll_up(fll_up), .fll_dn(fll_dn),
        .vctrl_hold(vctrl_hold), .band(band), .track(track), .freq_ok(freq_ok),
        .acq_state(acq_state), .acq_err(), .locked(locked), .long_runs(), .slip_imbal(),
        .cal_clk_en(), .clk_word(), .word(), .word_valid(),
        .err_cnt(err_cnt), .bit_cnt(bit_cnt));
    /* verilator lint_on PINCONNECTEMPTY */

    assign up   = (|cp_late)  | fll_up;
    assign dn   = (|cp_early) | fll_dn;
    assign upb  = ~up;
    assign dnb  = ~dn;
    assign hold = vctrl_hold;
    assign {band3, band2, band1, band0} = band;
    // counters saturate at the exported width
    wire [11:0] e = (err_cnt > 32'd4095) ? 12'hfff : err_cnt[11:0];
    wire [17:0] b = (bit_cnt > 32'd262143) ? 18'h3ffff : bit_cnt[17:0];
    assign {err11, err10, err9, err8, err7, err6, err5, err4, err3, err2, err1, err0} = e;
    assign {bit17, bit16, bit15, bit14, bit13, bit12, bit11, bit10, bit9, bit8,
            bit7, bit6, bit5, bit4, bit3, bit2, bit1, bit0} = b;
endmodule
