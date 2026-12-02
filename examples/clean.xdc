# Synthetic example, not a certified pinout.
set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS33 } [get_ports {led[0]}]
set_property PACKAGE_PIN B2 [get_ports clk]
set_property IOSTANDARD LVCMOS33 [get_ports clk]
