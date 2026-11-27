`timescale 1ps/1fs
// Self-synchronising PRBS7 checker (x^7 + x^6 + 1), 2 bits per clock.
// Recurrence: b[n] = b[n-7] ^ b[n-6]. The history is loaded from the received
// stream, so the checker resynchronises on its own after any disturbance.
// One wrong received bit is counted up to three times (once as itself, then
// twice as it propagates through the history) — normal for this checker style.
module prbs7_checker_2b (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        en,          // count only when asserted (e.g. after lock)
    input  wire [1:0]  din,         // {older, newer}
    output reg  [31:0] err_cnt,
    output reg  [31:0] bit_cnt
);
    reg [6:0] h;                    // h[0] = most recent bit, h[6] = oldest
    wire p_old = h[6] ^ h[5];       // prediction for din[1]
    wire p_new = h[5] ^ h[4];       // prediction for din[0]
    wire [1:0] e = {din[1] ^ p_old, din[0] ^ p_new};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            h <= 0; err_cnt <= 0; bit_cnt <= 0;
        end else begin
            h <= {h[4:0], din};
            if (en) begin
                err_cnt <= err_cnt + {31'd0, e[1]} + {31'd0, e[0]};
                bit_cnt <= bit_cnt + 2;
            end
        end
    end
endmodule
