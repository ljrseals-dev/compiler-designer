// Simple educational FPGA audio synthesizer core
// 8-bit phase accumulator + square-wave output
// Clock assumed ~50 MHz; tune PHASE_INC for desired frequency
// Educational only – not production audio silicon
module top (
    input  wire        clk,      // system clock
    input  wire        rst_n,    // active-low reset
    input  wire [7:0]  phase_inc,// frequency control (phase increment)
    input  wire        enable,   // gate / note on
    output reg         audio_out // 1-bit square-wave audio
);
    reg [7:0] phase;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            phase     <= 8'd0;
            audio_out <= 1'b0;
        end else if (enable) begin
            phase     <= phase + phase_inc;
            audio_out <= phase[7];   // MSB = square wave
        end else begin
            audio_out <= 1'b0;
        end
    end
endmodule