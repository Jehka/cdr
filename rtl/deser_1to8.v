`timescale 1ps/1fs
// Deserializer stub: collects the 2 recovered bits per clk_i cycle into an
// 8-bit word, asserting word_valid once every 4 cycles. Bit order: the oldest
// bit lands in word[7].
module deser_1to8 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [1:0] din,        // {older, newer}
    output reg  [7:0] word,
    output reg        word_valid
);
    reg [5:0] sh;
    reg [1:0] cnt;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sh <= 0; cnt <= 0; word <= 0; word_valid <= 1'b0;
        end else begin
            cnt        <= cnt + 1'b1;
            word_valid <= (cnt == 2'd3);
            if (cnt == 2'd3) begin
                word <= {sh, din};
                sh   <= 0;
            end else begin
                sh   <= {sh[3:0], din};
            end
        end
    end
endmodule
