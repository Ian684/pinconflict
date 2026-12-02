<!-- banner:start -->
<p align="center"><img src="docs/images/banner.png" alt="pinconflict" width="100%"></p>
<!-- banner:end -->

# PinConflict

PinConflict is a dependency-free Python command-line checker for a deliberately
narrow, literal subset of FPGA XDC pin constraints. It finds textual conflicts
and unsupported lines without executing Tcl or changing the input. Its
diagnostics are evidence about the text, not a prediction of Vivado's effective
constraint behavior or proof of electrical safety.

<!-- glance:start -->
## At a glance

![pinconflict terminal demo](docs/images/demo.gif)

### Quick start

```sh
git clone https://github.com/Ian684/pinconflict.git
cd pinconflict
python pinconflict.py examples/clean.xdc
python pinconflict.py examples/conflicts.xdc --format json
```

### Architecture

![pinconflict architecture](docs/images/architecture.svg)

### Example results

![Every finding in `examples/conflicts.xdc`, with its source lines.](docs/images/results.svg)

*Every finding in `examples/conflicts.xdc`, with its source lines. Generated from the tool's own output on the bundled examples.*

<!-- glance:end -->

## Requirements and usage

Requires Python 3.10 or later; the implementation uses only the standard
library. Check one local UTF-8 input file (an optional UTF-8 BOM is supported):

```sh
python pinconflict.py examples/clean.xdc
python pinconflict.py examples/conflicts.xdc --format json
```

The default output is deterministic text. `--format json` emits the stable
report schema used by `examples/expected.json`. Exit codes are:

- `0`: no findings in the supported syntax.
- `1`: one or more warnings or errors, including unsupported syntax.
- `2`: invalid command-line arguments or an unreadable, directory, or
  non-UTF-8 input.

## Supported syntax and findings

The checker recognizes only complete, single-line `set_property` assignments
for `PACKAGE_PIN` and `IOSTANDARD`, with literal scalar/decimal-bit `get_ports`
names. Both properties can be assigned in `-dict` form. Names are case
sensitive; property names and values normalize to ASCII uppercase. A terminal
semicolon and following comment are accepted.

It reports pin collisions across ports, multiple pins or I/O standards on a
port, repeated assignments, missing I/O standards for ports with pins, and
unsupported non-comment lines. Unsupported lines are not evaluated. On an
incomplete report all findings, including missing-standard warnings, are
provisional. Control flow, Tcl substitutions, multiline commands, timing
commands, hierarchy, wildcard and multiport syntax are not interpreted.

This is a static text checker, not a Tcl parser, Vivado substitute, board
database, electrical-rule checker, or automatic repair tool. A clean report
does not establish that a design is safe or valid for a particular device.
Use synthetic examples only; do not infer real pin suitability from them.

## Development

Run the offline acceptance suite and syntax compilation:

```sh
python -m unittest discover -s tests -v
python -m compileall -q pinconflict.py tests
```

The GitHub Actions workflow runs both checks on Ubuntu, Windows, and macOS with
Python 3.10 and 3.13. See [the implementation report](docs/IMPLEMENTATION_REPORT.md)
for the A01–A34 test mapping and observed results.

## License

Copyright © 2026 Ian684. Licensed under the MIT License; see [LICENSE](LICENSE).
