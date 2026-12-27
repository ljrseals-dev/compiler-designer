// Simple 8-bit up-counter with synchronous active-high reset
// Educational example for NextDC-Agent – not production signoff

module counter (
    input  wire       clk,
    input  wire       rst,
    input  wire       en,
    output reg  [7:0] count
);

    always @(posedge clk) begin
        if (rst)
            count <= 8'd0;
        else if (en)
            count <= count + 8'd1;
    end

endmodule
