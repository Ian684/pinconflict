# Synthetic sample; not a real board pinout.
set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS33 } [get_ports LED0]
set_property PACKAGE_PIN a1 [get_ports LED1]
set_property PACKAGE_PIN B2 [get_ports LED0]
set_property IOSTANDARD LVCMOS18 [get_ports LED0]
set_property PACKAGE_PIN A1 [get_ports LED1]
set_property -dict { IOSTANDARD LVCMOS33 PACKAGE_PIN C3 } [get_ports {sw[0]}]; # bus
set_property PACKAGE_PIN D4 [get_ports {sw[1]}]
set_property IOSTANDARD LVCMOS18 [get_ports {sw[1]}]
create_clock -period 10 [get_ports clk]
# End of sample.
