# Simple SDC for the educational counter example
# Target: 200 MHz (5 ns period)

create_clock -name clk -period 5.0 [get_ports clk]

set_input_delay  -clock clk -max 1.0 [get_ports {rst en}]
set_output_delay -clock clk -max 1.0 [get_ports count]

# No false paths or multicycle paths in this tiny design
