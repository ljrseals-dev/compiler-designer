// Simple 3-state traffic-light FSM (educational)
// States: GREEN -> YELLOW -> RED -> GREEN ...

module traffic_fsm (
    input  wire clk,
    input  wire rst_n,
    output reg  [1:0] light   // 00=RED, 01=GREEN, 10=YELLOW
);

    localparam S_RED    = 2'b00;
    localparam S_GREEN  = 2'b01;
    localparam S_YELLOW = 2'b10;

    reg [1:0] state, next_state;

    // State register
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            state <= S_RED;
        else
            state <= next_state;
    end

    // Next-state logic
    always @(*) begin
        case (state)
            S_RED:    next_state = S_GREEN;
            S_GREEN:  next_state = S_YELLOW;
            S_YELLOW: next_state = S_RED;
            default:  next_state = S_RED;
        endcase
    end

    // Output logic (Moore)
    always @(*) begin
        light = state;
    end

endmodule
