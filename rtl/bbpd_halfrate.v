`timescale 1ps/1fs
// Half-rate Alexander (bang-bang) phase detector.
//
// Four clock phases at half the bit rate (1.25 GHz for PCIe Gen1), 90 degrees
// apart: clk_i (0), clk_q (90), clk_ib (180), clk_qb (270). Per clk_i period
// the detector takes four samples of the data, each on a RISING edge:
//   posedge clk_i  : data centre  d(n)
//   posedge clk_q  : edge between d(n) and d(n+1/2)
//   posedge clk_ib : data centre  d(n+1/2)
//   posedge clk_qb : edge between d(n+1/2) and d(n+1)
// Phase 2 change: the falling edges of clk_i / clk_q used to be the 180 / 270
// degree samples. On the transistor VCO each output's duty cycle is 54-70 %
// (its inverter buffer slices away from the ring's common mode), but the four
// rising edges stay within 0.14 deg of 90 deg spacing at every corner and band,
// because all four outputs have identical buffers. Sampling on rising edges
// only removes the need for a duty-cycle corrector (which cost about 2x VCO power).
// All samples are retimed into the clk_i domain and two early/late decisions
// are made per cycle. A decision is only made where the two neighbouring data
// bits differ, so runs of identical bits (CID) produce no votes, which is
// exactly the missing-transition behaviour a CDR must tolerate.
//
// early = clock edge came BEFORE the data transition (slow the clock down)
// late  = clock edge came AFTER  the data transition (speed the clock up)
module bbpd_halfrate (
    input  wire       clk_i,
    input  wire       clk_q,
    input  wire       clk_ib,
    input  wire       clk_qb,
    input  wire       rst_n,
    input  wire       data,
    output reg  [1:0] early,
    output reg  [1:0] late,
    output reg  [1:0] rdata      // recovered bits {older, newer}
);
    // raw samples, one flop per clock edge
    reg dr, df, er, ef;
    always @(posedge clk_i or negedge rst_n) if (!rst_n) dr <= 1'b0; else dr <= data;
    always @(posedge clk_ib or negedge rst_n) if (!rst_n) df <= 1'b0; else df <= data;
    always @(posedge clk_q or negedge rst_n) if (!rst_n) er <= 1'b0; else er <= data;
    always @(posedge clk_qb or negedge rst_n) if (!rst_n) ef <= 1'b0; else ef <= data;

    // retime the previous cycle's samples into the clk_i domain
    reg dr_q, df_q, er_q, ef_q;
    always @(posedge clk_i or negedge rst_n)
        if (!rst_n) {dr_q, df_q, er_q, ef_q} <= 4'b0;
        else        {dr_q, df_q, er_q, ef_q} <= {dr, df, er, ef};

    // edge A sits between dr_q and df_q (sampled by er_q)
    // edge B sits between df_q and the new dr (sampled by ef_q)
    wire tA = dr_q ^ df_q;
    wire tB = df_q ^ dr;

`ifndef BBPD_REGISTERED
    // Phase 2 (default): decisions combinational from the retimed samples, so the
    // charge pump hears a vote one clk_i cycle earlier. Loop latency sets the
    // bang-bang dither period, and with it the same-sign run length the slip
    // detector must tell apart from a real slip. In the closed loop this cut the
    // dither runs from ~18 to ~12 bits at Gen1 and let Gen2 lock (with the
    // registered version Gen2 TT/FF never raised the lock flag). The outputs are
    // combinational from flops in the clk_i domain; the charge pump integrates any
    // glitch at the clock edge. Define BBPD_REGISTERED for the old version.
    always @* begin
        early[1] = tA & (er_q == dr_q);
        late[1]  = tA & (er_q == df_q);
        early[0] = tB & (ef_q == df_q);
        late[0]  = tB & (ef_q == dr);
    end
    always @(posedge clk_i or negedge rst_n)
        if (!rst_n) rdata <= 2'b00;
        else        rdata <= {dr_q, df_q};
`else
    always @(posedge clk_i or negedge rst_n)
        if (!rst_n) begin
            early <= 2'b00; late <= 2'b00; rdata <= 2'b00;
        end else begin
            early[1] <= tA & (er_q == dr_q);
            late[1]  <= tA & (er_q == df_q);
            early[0] <= tB & (ef_q == df_q);
            late[0]  <= tB & (ef_q == dr);
            rdata    <= {dr_q, df_q};
        end
`endif
endmodule
