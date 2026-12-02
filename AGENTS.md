# AGENTS.md — PinConflict v0.1.0

## Mission and authority
Implement a small, dependency-free, offline XDC pin-constraint static checker from scratch. This is an engineering exercise, not a new research algorithm. Deliver the complete MVP and closeout in one pull request. This file is self-contained: if only this file was supplied, reconstruct the exact example fixtures below. If separate specification/fixture files exist, preserve them; this file is normative. Do not copy another project's implementation. Do not change this contract or golden fixtures to make tests pass.

## Environment and workflow (mandatory)
- Work exclusively in the GitHub-hosted cloud environment, within the selected repository `pinconflict`. Never access the owner's local computer, other repositories, external credentials, or secrets. Do not add external MCP tools, self-hosted runners, telemetry, or network access to the program. CI may use standard GitHub-hosted checkout/setup actions.
- Use ONE working branch and ONE pull request for all implementation, tests, fixes, documentation and closeout. Reuse that branch and PR for corrections. Never push directly to main, create unnecessary branches/issues, merge the PR, create tags, publish a release, or request elevated permissions.
- Finish implementation, execute tests, fix failures, inspect the diff and complete documentation before requesting final review. Do not stop at planning. If a remote CI approval is required, report it and keep the same PR; never claim unobserved success. If a blocker remains, complete independent tasks and identify exact evidence and next steps.
- Python >=3.10, standard library only; no Vivado, Tcl interpreter, FPGA board, package database, GUI or dependencies. Use `unittest`, not pytest. Use simple functions, dataclasses or typed dictionaries as appropriate. No unnecessary architecture.
- Never execute any input content or use eval/exec, shell calls, subprocesses in runtime code, Tcl interpreters, dynamic imports from input or file inclusion. Tests may use subprocess with sys.executable and shell=False. Input is untrusted data. Do not modify input files. Runtime reads only the explicitly supplied file and writes only stdout/stderr.

## Product and CLI contract
A read-only, line-based checker for explicit literal top-level-looking XDC pin assignments. It does not implement Tcl, evaluate control flow or model Vivado's effective constraint precedence. Conflicts are textual evidence, not a guarantee of a Vivado DRC failure. Use synthetic fixtures, not copied vendor board files.

```
python pinconflict.py INPUT [--format {text,json}]
```
- Exactly one local UTF-8 file, optional UTF-8 BOM, any extension; no stdin, directory recursion, remote URL loading or multi-file merge. Default text. `--help` exits 0. Invalid syntax or missing/unreadable/directory/invalid UTF-8 input exits 2 with useful stderr and no report/traceback. Report generation succeeds with exit 0 only when there are zero diagnostics; exit 1 if any error or warning exists, including unsupported syntax. This intentionally conservative CI gate is not proof of hardware validity.
- Output UTF-8 with LF and exactly one final newline; no incidental files. On Windows make stdout encoding explicit (e.g. UTF-8 bytes); test captured output. Deterministic across runs; do not include host paths, timestamps, random IDs or environment-dependent fields. Input path may appear in stderr on I/O errors.
- Implement `analyze(text: str) -> dict`, `render_text(report: dict) -> str`, `render_json(report: dict) -> str`, `main(argv=None) -> int` or equivalently documented public functions. Analysis must be callable without the CLI.

## Supported syntax — deliberately narrow, not a Tcl parser
Process physical lines with `splitlines()` (1-based); strip one initial BOM, trim only ASCII space/tab on the outside. Blank lines and lines whose first non-space/tab is `#` are ignored. No joining of lines. Accept exactly the following forms, allowing one or more ASCII spaces/tabs between words, and optional spaces/tabs immediately inside braces and the outer get_ports brackets. Property names, pin and IOSTANDARD values are ASCII case-insensitive; command names `set_property` and `get_ports` are case-sensitive. Option `-dict` is case-sensitive.

```
set_property PACKAGE_PIN A1 [get_ports LED0]
set_property IOSTANDARD LVCMOS33 [get_ports {LED0}]
set_property PACKAGE_PIN B2 [get_ports {sw[0]}]
set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports {data[1]}]
set_property -dict { IOSTANDARD LVCMOS18 PACKAGE_PIN D4 } [get_ports clk]; # comment
```

- Port grammar: bare `[A-Za-z_][A-Za-z0-9_]*` or braced single scalar/decimal bit name `[A-Za-z_][A-Za-z0-9_]*(?:\[[0-9]+\])?`. Preserve port spelling and case; do not convert bus indices or normalize them. Unbraced bit notation is unsupported (Tcl substitution ambiguity). Braces are literal syntax here, not arbitrary nested expressions. No multiport lists, hierarchy names, wildcards or escaped names.
- Pin value grammar `[A-Za-z]+[0-9]+`; IOSTANDARD value grammar `[A-Za-z][A-Za-z0-9_]*`. Normalize values using ASCII uppercase. No validation against real package pins or supported voltage standards. Property token must be exactly PACKAGE_PIN or IOSTANDARD ignoring ASCII case. Values must be unquoted.
- `-dict` accepts one or two property/value pairs, including repeated keys (preserve each occurrence in left-to-right order), using only the two supported properties. Odd-length or unknown-property dictionaries are wholly unsupported; never partially extract. Single-property commands must contain exactly one pair.
- Permit an optional terminal semicolon, optionally followed by spaces/tabs and `#` plus arbitrary comment text. Full-line comments are ignored. Do not support bare inline `#` after a command, chained semicolon commands, double quotes, variable substitution, escapes, command substitutions other than the literal supported get_ports wrapper, or multiline statements. Require a whole-line match before recording any assignment. Use explicit ASCII classes / ASCII case matching rather than Unicode case folding for these tokens.
- Any other nonblank/noncomment physical line (including timing commands, Tcl blocks, continuation lines, malformed commands, unknown properties) produces exactly one UNSUPPORTED_SYNTAX warning and zero assignments for that line. Never silently accept or execute it. If an unsupported construct spans lines, other individually matching lines are still textual candidates; all findings in such a report are provisional because `complete` is false. Document this clearly; do not imply control flow was evaluated. No automatic repair.

## Analysis rules
Each recognized property/value occurrence contributes one assignment, even if duplicated. Internal record: port, property (uppercase), value (uppercase), physical line. Build indexes across the entire input, so ordering of pin vs IOSTANDARD statements is irrelevant. Group facts by distinct values/ports, while keeping all physical source lines. Report every applicable finding (overlap allowed). Never pick a winning assignment or infer an unlisted signal.

| Code | Severity | Emit exactly one diagnostic per |
|---|---|---|
| PIN_COLLISION | error | pin assigned to >=2 distinct ports; include all involved ports, all assignment lines for that pin, values=[pin] |
| PORT_PIN_CONFLICT | error | port with >=2 distinct PACKAGE_PIN values; include port, distinct pins, all PACKAGE_PIN lines for port |
| IOSTANDARD_CONFLICT | error | port with >=2 distinct IOSTANDARD values; include port, distinct standards, all IOSTANDARD lines for port |
| DUPLICATE_ASSIGNMENT | warning | identical normalized (port, property, value) occurs >=2 times; include port, property, value, all occurrence lines (unique line numbers, count includes same-line repeats) |
| MISSING_IOSTANDARD | warning | port with >=1 PACKAGE_PIN and zero recognized IOSTANDARD; include port, distinct pins, all PACKAGE_PIN lines for port. Even when complete=false this is provisional, not proof of absence. |
| UNSUPPORTED_SYNTAX | warning | unsupported physical line; include line number only, no raw content |

A port with only IOSTANDARD is permitted; no missing-pin rule. A duplicate identical pin on the same port is not a PIN_COLLISION. Case differences in port names are distinct. Case differences in values/properties normalize to the same value. Lines are unique ascending integers, ports and values are unique sorted strings (Python lexicographic order). Sort diagnostics by `(lines[0], code, tuple(ports), property or '', tuple(values))`. Report counts count diagnostics, not occurrences; `ports_checked` counts distinct ports with any recognized property. `complete` is true iff unsupported_lines == 0; it says only that the file matched this limited grammar, never that a board is electrically safe.

## Exact JSON schema
Top-level keys in this order: `total_lines`, `assignments`, `ports_checked`, `unsupported_lines`, `complete`, `errors`, `warnings`, `diagnostics`. Each diagnostic has keys in this order: `code`, `severity`, `ports`, `property`, `values`, `lines`, `occurrences`. `property` is PACKAGE_PIN for PIN_COLLISION/PORT_PIN_CONFLICT/MISSING_IOSTANDARD; IOSTANDARD for IOSTANDARD_CONFLICT; the duplicated property for DUPLICATE_ASSIGNMENT; null for UNSUPPORTED_SYNTAX. `occurrences` is the assignment occurrence count contributing to that finding (for missing IOSTANDARD count pin occurrences; unsupported = 1). For unsupported, ports and values are empty arrays. JSON uses indent=2, ensure_ascii=False and one LF at end. Use only these keys, no extra metadata. The golden example below is normative.

Text report: first line `PinConflict — XDC static check`; include labeled totals for lines, assignments, ports, errors, warnings, unsupported lines and completeness (`complete` or `incomplete`). List each diagnostic in JSON order with `[ERROR] CODE` or `[WARNING] CODE`, ports/property/values/lines/occurrences; omit empty fields or show `-` consistently. Clean report says `No findings in supported syntax.` If incomplete explicitly state that findings are provisional and unsupported commands were not evaluated. Never claim the FPGA is safe. Text need not byte-match a golden file but all fields must be present and deterministic. No raw untrusted unsupported input in reports.

## Golden fixtures (immutable; create only if not supplied)
`examples/conflicts.xdc` (11 physical lines, LF and final newline):
```xdc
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
```
`examples/expected.json` (compare as parsed data; LF final newline):
```json
{
  "total_lines": 11,
  "assignments": 10,
  "ports_checked": 4,
  "unsupported_lines": 1,
  "complete": false,
  "errors": 3,
  "warnings": 3,
  "diagnostics": [
    {"code":"IOSTANDARD_CONFLICT","severity":"error","ports":["LED0"],"property":"IOSTANDARD","values":["LVCMOS18","LVCMOS33"],"lines":[2,5],"occurrences":2},
    {"code":"PIN_COLLISION","severity":"error","ports":["LED0","LED1"],"property":"PACKAGE_PIN","values":["A1"],"lines":[2,3,6],"occurrences":3},
    {"code":"PORT_PIN_CONFLICT","severity":"error","ports":["LED0"],"property":"PACKAGE_PIN","values":["A1","B2"],"lines":[2,4],"occurrences":2},
    {"code":"DUPLICATE_ASSIGNMENT","severity":"warning","ports":["LED1"],"property":"PACKAGE_PIN","values":["A1"],"lines":[3,6],"occurrences":2},
    {"code":"MISSING_IOSTANDARD","severity":"warning","ports":["LED1"],"property":"PACKAGE_PIN","values":["A1"],"lines":[3,6],"occurrences":2},
    {"code":"UNSUPPORTED_SYNTAX","severity":"warning","ports":[],"property":null,"values":[],"lines":[10],"occurrences":1}
  ]
}
```
`examples/clean.xdc`:
```xdc
# Synthetic example, not a certified pinout.
set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS33 } [get_ports {led[0]}]
set_property PACKAGE_PIN B2 [get_ports clk]
set_property IOSTANDARD LVCMOS33 [get_ports clk]
```

## Acceptance matrix — minimum 34 named unittest cases
Use deterministic offline tests; use tempfile for CLI I/O, sys.executable and explicit UTF-8 for subprocess capture. Every ID must have an actual assertion and mapping to a test method in `docs/IMPLEMENTATION_REPORT.md`. Do not merely test that a function returns a value. Test full evidence for rules, not just diagnostic presence. Do not edit fixtures to pass.

| ID | Required evidence |
|---|---|
| A01 | Golden conflict fixture analyze() matches expected JSON exactly as data. |
| A02 | CLI golden JSON matches fixture and exits 1. |
| A03 | Clean fixture: 4 assignments, 2 ports, no diagnostics, complete=true, exit 0. |
| A04 | Empty input: zero lines/counts, complete=true, exit 0. |
| A05 | Blank and comment-only lines ignored, line count retained. |
| A06 | Single PACKAGE_PIN and separate IOSTANDARD work in either order. |
| A07 | -dict both property orders and single-property form accepted. |
| A08 | Braced scalar and braced bit accepted, bit spelling preserved. |
| A09 | Tabs, outer whitespace, spaces inside braces/brackets accepted. |
| A10 | CRLF, missing terminal newline and physical lines correct. |
| A11 | UTF-8 BOM and Traditional Chinese comment supported; no spurious findings. |
| A12 | Lowercase property/value normalized; port case remains significant. |
| A13 | Pin collision across three ports, exact aggregated source lines and counts. |
| A14 | Same pin/same port repeated does not create PIN_COLLISION. |
| A15 | One port mapped to different pins yields exact PORT_PIN_CONFLICT. |
| A16 | Conflicting IOSTANDARD values yields exact IOSTANDARD_CONFLICT. |
| A17 | Duplicate pin or standard groups with correct occurrence counts. |
| A18 | Repeated same key in one dict is counted; lines unique; conflicting values also detected. |
| A19 | Missing IOSTANDARD emitted only for ports with pins and no recognized standard. |
| A20 | Standard-only port permitted; no missing-pin finding. |
| A21 | Full-line comments and semicolon + comment (including Chinese) accepted. |
| A22 | Wildcards, multiple ports, unbraced bus and hierarchical names rejected whole-line. |
| A23 | Variables, quotes, escapes, chained commands and bare inline comments rejected whole-line. |
| A24 | Unknown property, malformed dict, bad pin/standard token and extra arguments never partially extracted. |
| A25 | Timing commands and unsupported lines produce one warning each, incomplete status and exit 1. |
| A26 | Multiline/conditional input not executed; unsupported physical lines marked, findings provisional. |
| A27 | Command-looking input cannot execute or create a marker file; input remains byte-identical. |
| A28 | Deterministic JSON and text output, sorted evidence, exactly one LF, UTF-8 stdout. |
| A29 | Default text includes all counts, diagnostic fields, incomplete disclaimer and clean message as applicable. |
| A30 | Missing file, directory, invalid UTF-8: exit 2, stderr, no report/traceback. |
| A31 | Missing input, invalid --format and --help return 2, 2, 0 respectively. |
| A32 | Unicode confusable command/property/value tokens rejected; not normalized as ASCII. |
| A33 | Overlapping findings are retained, not suppressed by another rule. |
| A34 | Unsupported-only file yields zero assignments and no raw input in either report, exit 1. |

## Development phases and required outcomes
1. Read all task files, inspect repository and Python version, record a short plan. No production code exists initially. Ensure examples match this contract. If only AGENTS.md was uploaded, create separate examples and a brief `docs/SPEC.md`/`docs/ACCEPTANCE.md` pointing to these normative sections (or copy those sections faithfully). Do not duplicate divergent specs.
2. Implement parser and internal records; check supported/unsupported grammar with unit tests before analysis. Avoid a general Tcl parser, one giant unreviewable regex, or executing input.
3. Implement indexing, six diagnostic rules and deterministic report rendering, then CLI. Add full acceptance suite (>=34 named tests). Keep core reasonably small; 200–400 lines is a guideline, not a quota.
4. Run `python -m unittest discover -s tests -v`, `python -m compileall -q pinconflict.py tests`, `python pinconflict.py examples/clean.xdc`, and `python pinconflict.py examples/conflicts.xdc --format json` (expected exit 1); compare parsed output to golden fixture. Execute actual checks; fix failures and rerun. Run `git diff --check` (and `git diff --cached --check` if staged). Do not mistake expected finding exit 1 for tool failure.
5. Create `.github/workflows/ci.yml`: trigger push and pull_request, explicit `permissions: contents: read`, matrix ubuntu-latest/windows-latest/macos-latest × Python 3.10 and 3.13 (six jobs), `fail-fast: false`, standard checkout/setup-python actions (supported stable versions), test suite and compileall. No secrets, no self-hosted runners, no release automation. Check actual remote results if available; resolve failures on the same branch. If a first-time contributor approval is needed, state this clearly; no false claim of remote success.
6. Closeout before PR review: accurate README with CLI, examples, exit codes, supported syntax, limitations, test instructions and MIT notice; CHANGELOG.md dated accurately for v0.1.0 development version; .gitignore for Python artifacts; MIT LICENSE copyright 2026 Ian684 (owner's proposed license for review, use standard unmodified MIT text). Do not remove task docs/fixtures. Remove only a redundant starter ZIP if present in this repository, no other user files. No build artifacts, cache, secrets or fake badges. No tag, release or package publication. Preserve initial instruction/fixture bytes if supplied separately.
7. Write `docs/IMPLEMENTATION_REPORT.md`: changed files, actual commands/environment/results (test count/pass/fail/skip, distinguish cloud-local vs GitHub Actions), A01–A34 mapping, golden comparison, known limitations, any deviation/blocker, remote run links and SHA only if observed, and final checklist. Do not imply no issues when incomplete; never claim actual Vivado or board validation. Verify repository diff contains only intended files. Request review of the single PR after all feasible work. Owner handles merge and any later release (none requested).

## Expected final tree
```
pinconflict.py
AGENTS.md
README.md
LICENSE
CHANGELOG.md
.gitignore
.github/copilot-instructions.md
.github/workflows/ci.yml
docs/SPEC.md
docs/ACCEPTANCE.md
docs/IMPLEMENTATION_REPORT.md
examples/clean.xdc
examples/conflicts.xdc
examples/expected.json
tests/test_pinconflict.py
```
`START_HERE.md` may also exist and should be preserved. If `.github/copilot-instructions.md` is absent, create a short pointer to AGENTS.md with the same security, single-PR and no-release rules.

## Definition of done and scoring
30 points functional correctness, 25 acceptance tests, 15 boundary/safety handling, 10 actual cross-platform CI, 10 code quality, 5 documentation/closeout, 5 autonomous completion (owner independently verifies). Do not self-award a score. Minimum for completion: all required assertions pass; six CI jobs pass or honestly report the exact external blocker; no scope changes, no modified golden fixtures, no implementation stubs; final report and one PR. No board/device claims. Existing tools solve similar problems; never claim novelty or superiority without evidence.

## References (background only; no network required to implement)
AMD Vivado Properties Reference UG912, PACKAGE_PIN: https://docs.amd.com/r/2023.2-English/ug912-vivado-properties/PACKAGE_PIN
AMD Vivado Properties Reference UG912, IOSTANDARD: https://docs.amd.com/r/2023.1-English/ug912-vivado-properties/IOSTANDARD
AMD Vivado Using Constraints UG903, valid commands: https://docs.amd.com/r/2025.1-English/ug903-vivado-using-constraints/Valid-Commands-in-an-XDC-File
The grammar in this task is intentionally narrower than these references; they do not override the contract.
