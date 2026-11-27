`timescale 1ps/1fs
// Co-simulation wrapper for the FULL-TRANSISTOR loop (transistor VCO + transistor
// charge pump + loop filter). A transistor VCO costs ~2 ps steps on ~100 devices,
// so acquisition (band search + FLL, ~7 us) is too slow to simulate this way. The
// run starts with band and VCTRL preset near lock and only the tracking loop
// active: the real phase detector (bbpd_halfrate) and the real lock detector
// (slip detector; frequency check assumed passed, as it would be after the FLL).
// PRBS7 source and pump drive as in cdr_cosim.v (track-mode pump drive only).
module cdr_track_cosim (
    input  wire clk_i,
    input  wire clk_q,
    input  wire clk_ib,
    input  wire clk_qb,
    input  wire bclk,
    input  wire rst_n,
    input  wire gen2,
    output wire up,
    output wire upb,
    output wire dn,
    output wire dnb,
    output wire locked,
    output wire data_o,
    output wire err0, output wire err1, output wire err2, output wire err3,
    output wire err4, output wire err5, output wire err6, output wire err7,
    output wire bit0, output wire bit1, output wire bit2, output wire bit3,
    output wire bit4, output wire bit5, output wire bit6, output wire bit7,
    output wire bit8, output wire bit9, output wire bit10, output wire bit11,
    output wire bit12, output wire bit13
);
    reg [6:0] h;
    reg data;
    always @(posedge bclk or negedge rst_n)
        if (!rst_n) begin h <= 7'h5a; data <= 1'b0; end
        else begin data <= h[6] ^ h[5]; h <= {h[5:0], h[6] ^ h[5]}; end
    assign data_o = data;

    wire [1:0] early, late, rdata;
    bbpd_halfrate u_pd (.clk_i(clk_i), .clk_q(clk_q), .clk_ib(clk_ib), .clk_qb(clk_qb),
                        .rst_n(rst_n), .data(data), .early(early), .late(late), .rdata(rdata));
    assign up  = |late;
    assign dn  = |early;
    assign upb = ~up;
    assign dnb = ~dn;

    /* verilator lint_off PINCONNECTEMPTY */
    lock_detect u_ld (.clk(clk_i), .rst_n(rst_n), .early(early), .late(late), .gen2(gen2),
                      .track_ref(1'b1), .freq_ok_ref(1'b1), .locked(locked),
                      .cal_clk_en(), .long_runs(), .win_imbal());
    wire [31:0] err_cnt, bit_cnt;
    // checker runs from the start here (no lock gating): it self-synchronises
    prbs7_checker_2b u_chk (.clk(clk_i), .rst_n(rst_n), .en(1'b1), .din(rdata),
                            .err_cnt(err_cnt), .bit_cnt(bit_cnt));
    /* verilator lint_on PINCONNECTEMPTY */
    wire [7:0] e = (err_cnt > 32'd255) ? 8'hff : err_cnt[7:0];
    wire [13:0] b = (bit_cnt > 32'd16383) ? 14'h3fff : bit_cnt[13:0];
    assign {err7, err6, err5, err4, err3, err2, err1, err0} = e;
    assign {bit13, bit12, bit11, bit10, bit9, bit8, bit7, bit6, bit5, bit4, bit3, bit2, bit1, bit0} = b;
endmodule
