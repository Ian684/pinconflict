#!/usr/bin/env python3
"""Static checker for a deliberately narrow, literal XDC constraint subset."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys


_PORT = (
    r"(?:[A-Za-z_][A-Za-z0-9_]*|"
    r"\{[ \t]*[A-Za-z_][A-Za-z0-9_]*(?:\[[0-9]+\])?[ \t]*\})"
)
_GET_PORTS = r"\[[ \t]*get_ports[ \t]+(?P<port>" + _PORT + r")[ \t]*\]"
_ENDING = r"(?:;[ \t]*(?:\#.*)?)?"
_DICT_COMMAND = re.compile(
    r"\Aset_property[ \t]+-dict[ \t]+\{(?P<body>[^{}]*)\}[ \t]+"
    + _GET_PORTS
    + _ENDING
    + r"\Z"
)
_SINGLE_COMMAND = re.compile(
    r"\Aset_property[ \t]+(?P<property>[^ \t]+)[ \t]+"
    r"(?P<value>[^ \t]+)[ \t]+"
    + _GET_PORTS
    + _ENDING
    + r"\Z"
)
_PROPERTIES = {
    "PACKAGE_PIN": re.compile(r"\A[Pp][Aa][Cc][Kk][Aa][Gg][Ee]_[Pp][Ii][Nn]\Z"),
    "IOSTANDARD": re.compile(r"\A[Ii][Oo][Ss][Tt][Aa][Nn][Dd][Aa][Rr][Dd]\Z"),
}
_PIN_VALUE = re.compile(r"\A[A-Za-z]+[0-9]+\Z")
_STANDARD_VALUE = re.compile(r"\A[A-Za-z][A-Za-z0-9_]*\Z")
_PORT_NAME = re.compile(
    r"\A(?:([A-Za-z_][A-Za-z0-9_]*)|"
    r"\{[ \t]*([A-Za-z_][A-Za-z0-9_]*(?:\[[0-9]+\])?)[ \t]*\})\Z"
)


@dataclass(frozen=True)
class Assignment:
    port: str
    property: str
    value: str
    line: int


def _property_name(token: str) -> str | None:
    for name, pattern in _PROPERTIES.items():
        if pattern.fullmatch(token):
            return name
    return None


def _valid_value(property_name: str, value: str) -> bool:
    pattern = _PIN_VALUE if property_name == "PACKAGE_PIN" else _STANDARD_VALUE
    return pattern.fullmatch(value) is not None


def _port_name(token: str) -> str | None:
    match = _PORT_NAME.fullmatch(token)
    if match is None:
        return None
    return match.group(1) or match.group(2)


def _parse_line(line: str, line_number: int) -> list[Assignment] | None:
    stripped = line.strip(" \t")
    if not stripped or stripped.startswith("#"):
        return []

    match = _DICT_COMMAND.fullmatch(stripped)
    if match:
        port = _port_name(match.group("port"))
        tokens = re.split(r"[ \t]+", match.group("body").strip(" \t"))
        if port is None or not tokens or len(tokens) > 4 or len(tokens) % 2:
            return None
        assignments = []
        for index in range(0, len(tokens), 2):
            property_name = _property_name(tokens[index])
            value = tokens[index + 1]
            if property_name is None or not _valid_value(property_name, value):
                return None
            assignments.append(
                Assignment(port, property_name, value.upper(), line_number)
            )
        return assignments

    match = _SINGLE_COMMAND.fullmatch(stripped)
    if match is None:
        return None
    port = _port_name(match.group("port"))
    property_name = _property_name(match.group("property"))
    value = match.group("value")
    if (
        port is None
        or property_name is None
        or not _valid_value(property_name, value)
    ):
        return None
    return [Assignment(port, property_name, value.upper(), line_number)]


def _diagnostic(
    code: str,
    severity: str,
    ports: list[str],
    property_name: str | None,
    values: list[str],
    assignments: list[Assignment],
) -> dict:
    return {
        "code": code,
        "severity": severity,
        "ports": sorted(set(ports)),
        "property": property_name,
        "values": sorted(set(values)),
        "lines": sorted({assignment.line for assignment in assignments}),
        "occurrences": len(assignments),
    }


def analyze(text: str) -> dict:
    """Analyze XDC text without executing it and return a deterministic report."""
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.splitlines()
    assignments: list[Assignment] = []
    unsupported: list[int] = []
    for number, line in enumerate(lines, start=1):
        parsed = _parse_line(line, number)
        if parsed is None:
            unsupported.append(number)
        else:
            assignments.extend(parsed)

    by_port_property: dict[tuple[str, str], list[Assignment]] = defaultdict(list)
    by_pin: dict[str, list[Assignment]] = defaultdict(list)
    by_duplicate: dict[tuple[str, str, str], list[Assignment]] = defaultdict(list)
    ports = set()
    for assignment in assignments:
        ports.add(assignment.port)
        by_port_property[(assignment.port, assignment.property)].append(assignment)
        by_duplicate[
            (assignment.port, assignment.property, assignment.value)
        ].append(assignment)
        if assignment.property == "PACKAGE_PIN":
            by_pin[assignment.value].append(assignment)

    diagnostics = []
    for pin, facts in by_pin.items():
        distinct_ports = {fact.port for fact in facts}
        if len(distinct_ports) >= 2:
            diagnostics.append(
                _diagnostic(
                    "PIN_COLLISION",
                    "error",
                    list(distinct_ports),
                    "PACKAGE_PIN",
                    [pin],
                    facts,
                )
            )

    for port in ports:
        pin_facts = by_port_property.get((port, "PACKAGE_PIN"), [])
        standard_facts = by_port_property.get((port, "IOSTANDARD"), [])
        pin_values = {fact.value for fact in pin_facts}
        standard_values = {fact.value for fact in standard_facts}
        if len(pin_values) >= 2:
            diagnostics.append(
                _diagnostic(
                    "PORT_PIN_CONFLICT",
                    "error",
                    [port],
                    "PACKAGE_PIN",
                    list(pin_values),
                    pin_facts,
                )
            )
        if len(standard_values) >= 2:
            diagnostics.append(
                _diagnostic(
                    "IOSTANDARD_CONFLICT",
                    "error",
                    [port],
                    "IOSTANDARD",
                    list(standard_values),
                    standard_facts,
                )
            )
        if pin_facts and not standard_facts:
            diagnostics.append(
                _diagnostic(
                    "MISSING_IOSTANDARD",
                    "warning",
                    [port],
                    "PACKAGE_PIN",
                    list(pin_values),
                    pin_facts,
                )
            )

    for (port, property_name, value), facts in by_duplicate.items():
        if len(facts) >= 2:
            diagnostics.append(
                _diagnostic(
                    "DUPLICATE_ASSIGNMENT",
                    "warning",
                    [port],
                    property_name,
                    [value],
                    facts,
                )
            )

    for number in unsupported:
        diagnostics.append(
            {
                "code": "UNSUPPORTED_SYNTAX",
                "severity": "warning",
                "ports": [],
                "property": None,
                "values": [],
                "lines": [number],
                "occurrences": 1,
            }
        )
    diagnostics.sort(
        key=lambda item: (
            item["lines"][0],
            item["code"],
            tuple(item["ports"]),
            item["property"] or "",
            tuple(item["values"]),
        )
    )
    errors = sum(item["severity"] == "error" for item in diagnostics)
    warnings = sum(item["severity"] == "warning" for item in diagnostics)
    return {
        "total_lines": len(lines),
        "assignments": len(assignments),
        "ports_checked": len(ports),
        "unsupported_lines": len(unsupported),
        "complete": not unsupported,
        "errors": errors,
        "warnings": warnings,
        "diagnostics": diagnostics,
    }


def render_json(report: dict) -> str:
    """Render a report as stable, UTF-8-friendly JSON with one final LF."""
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def render_text(report: dict) -> str:
    """Render a deterministic human-readable report."""
    completeness = "complete" if report["complete"] else "incomplete"
    lines = [
        "PinConflict — XDC static check",
        f"Lines: {report['total_lines']}",
        f"Assignments: {report['assignments']}",
        f"Ports: {report['ports_checked']}",
        f"Errors: {report['errors']}",
        f"Warnings: {report['warnings']}",
        f"Unsupported lines: {report['unsupported_lines']}",
        f"Completeness: {completeness}",
    ]
    if not report["diagnostics"]:
        lines.append("No findings in supported syntax.")
    for item in report["diagnostics"]:
        label = "ERROR" if item["severity"] == "error" else "WARNING"
        fields = [
            f"ports={','.join(item['ports']) or '-'}",
            f"property={item['property'] or '-'}",
            f"values={','.join(item['values']) or '-'}",
            f"lines={','.join(str(line) for line in item['lines'])}",
            f"occurrences={item['occurrences']}",
        ]
        lines.append(f"[{label}] {item['code']} " + " ".join(fields))
    if not report["complete"]:
        lines.append(
            "Findings are provisional; unsupported commands were not evaluated."
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a literal subset of XDC pin constraints."
    )
    parser.add_argument("input", help="one local UTF-8 XDC file")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        path = Path(args.input)
        if not path.is_file():
            raise OSError("input is not a readable regular file")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"pinconflict: cannot read input: {error}", file=sys.stderr)
        return 2
    report = analyze(text)
    rendered = render_json(report) if args.format == "json" else render_text(report)
    sys.stdout.buffer.write(rendered.encode("utf-8"))
    return 0 if not report["diagnostics"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
