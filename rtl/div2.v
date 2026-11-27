`timescale 1ps/1fs
// Divide-by-2. Produces the word-rate clock for the deserializer from the
// half-rate VCO clock.
module div2 (
    input  wire clk,
    input  wire rst_n,
    output reg  clk_div
);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) clk_div <= 1'b0;
        else        clk_div <= ~clk_div;
endmodule
