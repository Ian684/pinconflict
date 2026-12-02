import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pinconflict


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pinconflict.py"


def run_cli(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="strict",
        shell=False,
    )


def diagnostic(report: dict, code: str) -> dict:
    return next(item for item in report["diagnostics"] if item["code"] == code)


class PinConflictAcceptanceTests(unittest.TestCase):
    def test_A01_golden_fixture_analysis_matches_expected_data(self):
        source = (ROOT / "examples/conflicts.xdc").read_text(encoding="utf-8")
        expected = json.loads(
            (ROOT / "examples/expected.json").read_text(encoding="utf-8")
        )
        self.assertEqual(pinconflict.analyze(source), expected)

    def test_A02_cli_golden_json_matches_fixture_and_exits_one(self):
        result = run_cli("examples/conflicts.xdc", "--format", "json")
        expected = json.loads(
            (ROOT / "examples/expected.json").read_text(encoding="utf-8")
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout), expected)
        self.assertEqual(result.stderr, "")

    def test_A03_clean_fixture_has_expected_counts_and_cli_success(self):
        source = (ROOT / "examples/clean.xdc").read_text(encoding="utf-8")
        report = pinconflict.analyze(source)
        self.assertEqual(
            (
                report["assignments"],
                report["ports_checked"],
                report["diagnostics"],
                report["complete"],
            ),
            (4, 2, [], True),
        )
        self.assertEqual(run_cli("examples/clean.xdc").returncode, 0)

    def test_A04_empty_input_has_zero_counts_and_cli_success(self):
        report = pinconflict.analyze("")
        self.assertEqual(
            report,
            {
                "total_lines": 0,
                "assignments": 0,
                "ports_checked": 0,
                "unsupported_lines": 0,
                "complete": True,
                "errors": 0,
                "warnings": 0,
                "diagnostics": [],
            },
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.xdc"
            path.write_bytes(b"")
            result = run_cli(str(path))
        self.assertEqual(result.returncode, 0)
        self.assertIn("No findings in supported syntax.", result.stdout)

    def test_A05_blank_and_comment_lines_are_ignored_but_counted(self):
        report = pinconflict.analyze(
            " \t\n# comment\n\t# second\nset_property PACKAGE_PIN A1 [get_ports p]\n"
        )
        self.assertEqual(report["total_lines"], 4)
        self.assertEqual(report["assignments"], 1)
        self.assertEqual(report["unsupported_lines"], 0)
        self.assertEqual(
            diagnostic(report, "MISSING_IOSTANDARD")["lines"], [4]
        )

    def test_A06_separate_pin_and_standard_assignments_work_in_either_order(self):
        pin = "set_property PACKAGE_PIN A1 [get_ports p]"
        standard = "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        for source in (f"{pin}\n{standard}", f"{standard}\n{pin}"):
            with self.subTest(source=source):
                report = pinconflict.analyze(source)
                self.assertEqual(report["assignments"], 2)
                self.assertEqual(report["ports_checked"], 1)
                self.assertEqual(report["diagnostics"], [])

    def test_A07_both_dict_orders_and_single_property_forms_are_accepted(self):
        source = "\n".join(
            (
                "set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS33 } [get_ports p]",
                "set_property -dict { IOSTANDARD LVCMOS18 PACKAGE_PIN B2 } [get_ports q]",
                "set_property PACKAGE_PIN C3 [get_ports r]",
                "set_property IOSTANDARD LVCMOS25 [get_ports r]",
            )
        )
        report = pinconflict.analyze(source)
        self.assertEqual(report["assignments"], 6)
        self.assertEqual(report["ports_checked"], 3)
        self.assertEqual(report["unsupported_lines"], 0)
        self.assertEqual(report["diagnostics"], [])

    def test_A08_braced_scalar_and_bit_names_are_preserved(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports { LED0 }]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports { sw[01] }]"
        )
        self.assertEqual(report["assignments"], 2)
        self.assertEqual(report["ports_checked"], 2)
        self.assertEqual(
            sorted({item["ports"][0] for item in report["diagnostics"]}),
            ["LED0"],
        )
        self.assertEqual(
            diagnostic(report, "MISSING_IOSTANDARD")["ports"], ["LED0"]
        )
        self.assertEqual(report["unsupported_lines"], 0)

    def test_A09_tabs_outer_whitespace_and_inner_port_whitespace_are_accepted(self):
        report = pinconflict.analyze(
            "\t set_property\tPACKAGE_PIN\tA1\t[ \tget_ports \t{ foo[02] } \t] \t"
        )
        self.assertEqual(report["assignments"], 1)
        self.assertEqual(report["unsupported_lines"], 0)
        self.assertEqual(
            diagnostic(report, "MISSING_IOSTANDARD")["ports"], ["foo[02]"]
        )

    def test_A10_crlf_and_missing_terminal_newline_keep_physical_lines(self):
        report = pinconflict.analyze(
            "# comment\r\nset_property PACKAGE_PIN A1 [get_ports p]"
        )
        self.assertEqual(report["total_lines"], 2)
        self.assertEqual(report["unsupported_lines"], 0)
        self.assertEqual(
            diagnostic(report, "MISSING_IOSTANDARD")["lines"], [2]
        )

    def test_A11_bom_and_traditional_chinese_comment_are_supported(self):
        report = pinconflict.analyze(
            "\ufeff# 傳統中文註解\n"
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        )
        self.assertEqual(report["total_lines"], 3)
        self.assertEqual(report["assignments"], 2)
        self.assertEqual(report["diagnostics"], [])

    def test_A12_ascii_case_normalization_preserves_port_case(self):
        report = pinconflict.analyze(
            "set_property package_pin a1 [get_ports LED]\n"
            "set_property PACKAGE_PIN A1 [get_ports led]"
        )
        self.assertEqual(report["ports_checked"], 2)
        collision = diagnostic(report, "PIN_COLLISION")
        self.assertEqual(collision["ports"], ["LED", "led"])
        self.assertEqual(collision["values"], ["A1"])
        self.assertEqual(collision["lines"], [1, 2])

    def test_A13_pin_collision_aggregates_three_ports_and_all_lines(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports p1]\n"
            "set_property PACKAGE_PIN A1 [get_ports p2]\n"
            "set_property PACKAGE_PIN A1 [get_ports p3]"
        )
        self.assertEqual(
            diagnostic(report, "PIN_COLLISION"),
            {
                "code": "PIN_COLLISION",
                "severity": "error",
                "ports": ["p1", "p2", "p3"],
                "property": "PACKAGE_PIN",
                "values": ["A1"],
                "lines": [1, 2, 3],
                "occurrences": 3,
            },
        )

    def test_A14_repeating_pin_on_one_port_is_not_a_pin_collision(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property PACKAGE_PIN A1 [get_ports p]"
        )
        self.assertNotIn(
            "PIN_COLLISION", [item["code"] for item in report["diagnostics"]]
        )
        self.assertEqual(
            diagnostic(report, "DUPLICATE_ASSIGNMENT")["occurrences"], 2
        )
        self.assertEqual(
            diagnostic(report, "MISSING_IOSTANDARD")["lines"], [1, 2]
        )

    def test_A15_port_pin_conflict_has_exact_distinct_values_and_evidence(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN B2 [get_ports p]\n"
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property PACKAGE_PIN A1 [get_ports p]"
        )
        self.assertEqual(
            diagnostic(report, "PORT_PIN_CONFLICT"),
            {
                "code": "PORT_PIN_CONFLICT",
                "severity": "error",
                "ports": ["p"],
                "property": "PACKAGE_PIN",
                "values": ["A1", "B2"],
                "lines": [1, 2, 3],
                "occurrences": 3,
            },
        )

    def test_A16_iostandard_conflict_has_exact_evidence(self):
        report = pinconflict.analyze(
            "set_property IOSTANDARD lvcmos18 [get_ports p]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        )
        self.assertEqual(
            diagnostic(report, "IOSTANDARD_CONFLICT"),
            {
                "code": "IOSTANDARD_CONFLICT",
                "severity": "error",
                "ports": ["p"],
                "property": "IOSTANDARD",
                "values": ["LVCMOS18", "LVCMOS33"],
                "lines": [1, 2],
                "occurrences": 2,
            },
        )

    def test_A17_duplicate_pin_and_standard_groups_count_occurrences(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports p]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        )
        duplicates = {
            item["property"]: item
            for item in report["diagnostics"]
            if item["code"] == "DUPLICATE_ASSIGNMENT"
        }
        self.assertEqual(set(duplicates), {"PACKAGE_PIN", "IOSTANDARD"})
        self.assertEqual(duplicates["PACKAGE_PIN"]["occurrences"], 2)
        self.assertEqual(duplicates["PACKAGE_PIN"]["lines"], [1, 2])
        self.assertEqual(duplicates["IOSTANDARD"]["occurrences"], 2)
        self.assertEqual(duplicates["IOSTANDARD"]["lines"], [3, 4])

    def test_A18_repeated_dict_key_counts_same_line_and_conflicts(self):
        report = pinconflict.analyze(
            "set_property -dict { PACKAGE_PIN A1 PACKAGE_PIN A1 } [get_ports p]\n"
            "set_property PACKAGE_PIN B2 [get_ports p]"
        )
        duplicate = diagnostic(report, "DUPLICATE_ASSIGNMENT")
        self.assertEqual(duplicate["occurrences"], 2)
        self.assertEqual(duplicate["lines"], [1])
        conflict = diagnostic(report, "PORT_PIN_CONFLICT")
        self.assertEqual(conflict["occurrences"], 3)
        self.assertEqual(conflict["lines"], [1, 2])
        self.assertEqual(conflict["values"], ["A1", "B2"])

    def test_A19_missing_standard_only_applies_to_pin_ports_without_standard(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports missing]\n"
            "set_property PACKAGE_PIN B2 [get_ports supplied]\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports supplied]\n"
            "set_property IOSTANDARD LVCMOS18 [get_ports standard_only]"
        )
        missing = [
            item for item in report["diagnostics"]
            if item["code"] == "MISSING_IOSTANDARD"
        ]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["ports"], ["missing"])
        self.assertEqual(missing[0]["values"], ["A1"])
        self.assertEqual(missing[0]["lines"], [1])
        self.assertEqual(missing[0]["occurrences"], 1)

    def test_A20_standard_only_port_is_permitted(self):
        report = pinconflict.analyze(
            "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        )
        self.assertEqual(report["assignments"], 1)
        self.assertEqual(report["ports_checked"], 1)
        self.assertEqual(report["diagnostics"], [])

    def test_A21_full_comments_and_semicolon_chinese_comment_are_accepted(self):
        report = pinconflict.analyze(
            "# 完整註解\n"
            "set_property PACKAGE_PIN A1 [get_ports p]; # 設定引腳\n"
            "set_property IOSTANDARD LVCMOS33 [get_ports p]"
        )
        self.assertEqual(report["total_lines"], 3)
        self.assertEqual(report["assignments"], 2)
        self.assertEqual(report["unsupported_lines"], 0)
        self.assertTrue(report["complete"])
        self.assertEqual(report["diagnostics"], [])

    def test_A22_wildcards_multiple_ports_unbraced_bus_and_hierarchy_rejected(self):
        rejected = (
            "set_property PACKAGE_PIN A1 [get_ports *]",
            "set_property PACKAGE_PIN A1 [get_ports {p q}]",
            "set_property PACKAGE_PIN A1 [get_ports p[0]]",
            "set_property PACKAGE_PIN A1 [get_ports {top/p}]",
        )
        report = pinconflict.analyze("\n".join(rejected))
        self.assertEqual(report["assignments"], 0)
        self.assertEqual(report["unsupported_lines"], 4)
        self.assertEqual(
            [item["lines"] for item in report["diagnostics"]], [[1], [2], [3], [4]]
        )

    def test_A23_variables_quotes_escapes_chains_and_inline_comments_rejected(self):
        rejected = (
            "set_property PACKAGE_PIN $pin [get_ports p]",
            'set_property PACKAGE_PIN "A1" [get_ports p]',
            r"set_property PACKAGE_PIN A\1 [get_ports p]",
            "set_property PACKAGE_PIN A1 [get_ports p]; set_property PACKAGE_PIN B2 [get_ports q]",
            "set_property PACKAGE_PIN A1 [get_ports p] # bare comment",
        )
        report = pinconflict.analyze("\n".join(rejected))
        self.assertEqual(report["assignments"], 0)
        self.assertEqual(report["unsupported_lines"], len(rejected))
        self.assertEqual(report["total_lines"], len(rejected))

    def test_A24_unknown_malformed_and_invalid_inputs_are_never_partially_extracted(self):
        rejected = (
            "set_property DRIVE 12 [get_ports p]",
            "set_property -dict { PACKAGE_PIN A1 IOSTANDARD } [get_ports p]",
            "set_property PACKAGE_PIN A [get_ports p]",
            "set_property IOSTANDARD 33 [get_ports p]",
            "set_property PACKAGE_PIN A1 [get_ports p] extra",
            "set_property -dict { PACKAGE_PIN A1 B2 } [get_ports p]",
        )
        report = pinconflict.analyze("\n".join(rejected))
        self.assertEqual(report["assignments"], 0)
        self.assertEqual(report["unsupported_lines"], len(rejected))
        self.assertEqual(report["ports_checked"], 0)

    def test_A25_timing_and_unsupported_lines_warn_and_exit_one(self):
        source = "create_clock -period 10 [get_ports clk]\nset_false_path -from x"
        report = pinconflict.analyze(source)
        self.assertEqual(report["unsupported_lines"], 2)
        self.assertFalse(report["complete"])
        self.assertEqual(report["warnings"], 2)
        self.assertEqual(
            [item["code"] for item in report["diagnostics"]],
            ["UNSUPPORTED_SYNTAX", "UNSUPPORTED_SYNTAX"],
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "timing.xdc"
            path.write_text(source, encoding="utf-8")
            self.assertEqual(run_cli(str(path)).returncode, 1)

    def test_A26_multiline_and_conditional_lines_are_not_executed(self):
        source = (
            "if {1} {\n"
            "set_property PACKAGE_PIN A1 [get_ports p]\n"
            "}\n"
        )
        report = pinconflict.analyze(source)
        self.assertEqual(report["total_lines"], 3)
        self.assertEqual(report["assignments"], 1)
        self.assertEqual(report["unsupported_lines"], 2)
        self.assertFalse(report["complete"])
        self.assertIn(
            "provisional",
            pinconflict.render_text(report).lower(),
        )
        self.assertIn("were not evaluated", pinconflict.render_text(report))

    def test_A27_command_looking_input_cannot_execute_and_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            marker = folder / "marker"
            input_path = folder / "untrusted.xdc"
            original = (
                f"set_property PACKAGE_PIN A1 [exec touch {marker}]\n"
            ).encode("utf-8")
            input_path.write_bytes(original)
            result = run_cli(str(input_path))
            self.assertEqual(result.returncode, 1)
            self.assertFalse(marker.exists())
            self.assertEqual(input_path.read_bytes(), original)
            self.assertNotIn(original.decode("utf-8").strip(), result.stdout)

    def test_A28_json_and_text_are_deterministic_sorted_utf8_with_one_lf(self):
        source = (
            "set_property PACKAGE_PIN A1 [get_ports z]\n"
            "set_property PACKAGE_PIN A1 [get_ports a]\n"
            "create_clock -period 10 [get_ports clk]"
        )
        report = pinconflict.analyze(source)
        json_one = pinconflict.render_json(report)
        text_one = pinconflict.render_text(report)
        self.assertEqual(json_one, pinconflict.render_json(report))
        self.assertEqual(text_one, pinconflict.render_text(report))
        self.assertTrue(json_one.endswith("\n"))
        self.assertFalse(json_one.endswith("\n\n"))
        self.assertTrue(text_one.endswith("\n"))
        self.assertFalse(text_one.endswith("\n\n"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "utf8.xdc"
            path.write_text(source, encoding="utf-8")
            first = run_cli(str(path), "--format", "json")
            second = run_cli(str(path), "--format", "json")
            raw = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                cwd=ROOT,
                capture_output=True,
                shell=False,
            )
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stdout.encode("utf-8").decode("utf-8"), first.stdout)
        self.assertTrue(raw.stdout.endswith(b"\n"))
        self.assertFalse(raw.stdout.endswith(b"\n\n"))
        self.assertEqual(raw.stdout.decode("utf-8").encode("utf-8"), raw.stdout)
        lines = [item["lines"][0] for item in json.loads(first.stdout)["diagnostics"]]
        self.assertEqual(lines, sorted(lines))
        self.assertEqual(first.stdout.count("\n"), first.stdout.rstrip("\n").count("\n") + 1)

    def test_A29_default_text_has_fields_disclaimer_and_clean_message(self):
        with tempfile.TemporaryDirectory() as directory:
            incomplete = Path(directory) / "incomplete.xdc"
            incomplete.write_text(
                "set_property PACKAGE_PIN A1 [get_ports p]\ncreate_clock x",
                encoding="utf-8",
            )
            text = run_cli(str(incomplete)).stdout
            clean_path = Path(directory) / "clean.xdc"
            clean_path.write_text(
                "set_property PACKAGE_PIN A1 [get_ports p]\n"
                "set_property IOSTANDARD LVCMOS33 [get_ports p]",
                encoding="utf-8",
            )
            clean_text = run_cli(str(clean_path)).stdout
        for field in (
            "Lines:",
            "Assignments:",
            "Ports:",
            "Errors:",
            "Warnings:",
            "Unsupported lines:",
            "Completeness: incomplete",
            "MISSING_IOSTANDARD",
            "property=PACKAGE_PIN",
            "values=A1",
            "lines=1",
            "occurrences=1",
            "Findings are provisional",
            "unsupported commands were not evaluated",
        ):
            self.assertIn(field, text)
        self.assertIn("No findings in supported syntax.", clean_text)

    def test_A30_missing_directory_and_invalid_utf8_return_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            missing = run_cli(str(folder / "missing.xdc"))
            is_directory = run_cli(str(folder))
            invalid = folder / "invalid.xdc"
            invalid.write_bytes(b"\xff")
            bad_encoding = run_cli(str(invalid))
        for result in (missing, is_directory, bad_encoding):
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("pinconflict:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_A31_argument_errors_and_help_have_contract_exit_codes(self):
        missing = run_cli()
        invalid_format = run_cli("examples/clean.xdc", "--format", "xml")
        help_result = run_cli("--help")
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(invalid_format.returncode, 2)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("usage:", missing.stderr.lower())
        self.assertIn("invalid choice", invalid_format.stderr.lower())
        self.assertIn("--format", help_result.stdout)

    def test_A32_unicode_confusable_tokens_are_rejected_as_ascii(self):
        report = pinconflict.analyze(
            "ſet_property PACKAGE_PIN A1 [get_ports p]\n"
            "set_property ＰＡＣＫＡＧＥ_PIN A1 [get_ports p]\n"
            "set_property PACKAGE_PIN A１ [get_ports p]"
        )
        self.assertEqual(report["assignments"], 0)
        self.assertEqual(report["unsupported_lines"], 3)
        self.assertEqual(report["ports_checked"], 0)

    def test_A33_overlapping_rules_are_all_retained(self):
        report = pinconflict.analyze(
            "set_property PACKAGE_PIN A1 [get_ports p1]\n"
            "set_property PACKAGE_PIN A1 [get_ports p1]\n"
            "set_property PACKAGE_PIN B2 [get_ports p1]\n"
            "set_property PACKAGE_PIN A1 [get_ports p2]"
        )
        by_code = {}
        for item in report["diagnostics"]:
            by_code.setdefault(item["code"], []).append(item)
        self.assertTrue(
            {
                "PIN_COLLISION",
                "PORT_PIN_CONFLICT",
                "DUPLICATE_ASSIGNMENT",
                "MISSING_IOSTANDARD",
            }.issubset(by_code)
        )
        collision = by_code["PIN_COLLISION"][0]
        self.assertEqual(collision["ports"], ["p1", "p2"])
        self.assertEqual(collision["lines"], [1, 2, 4])
        self.assertEqual(collision["occurrences"], 3)
        port_conflict = by_code["PORT_PIN_CONFLICT"][0]
        self.assertEqual(port_conflict["values"], ["A1", "B2"])
        self.assertEqual(port_conflict["lines"], [1, 2, 3])
        self.assertEqual(port_conflict["occurrences"], 3)
        self.assertEqual(len(by_code["MISSING_IOSTANDARD"]), 2)

    def test_A34_unsupported_only_report_hides_raw_input_and_exits_one(self):
        raw = "set_property PACKAGE_PIN A1 [exec reveal-secret]"
        report = pinconflict.analyze(raw)
        rendered_json = pinconflict.render_json(report)
        rendered_text = pinconflict.render_text(report)
        self.assertEqual(report["assignments"], 0)
        self.assertEqual(report["diagnostics"][0]["code"], "UNSUPPORTED_SYNTAX")
        self.assertNotIn(raw, rendered_json)
        self.assertNotIn(raw, rendered_text)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unsupported.xdc"
            path.write_text(raw, encoding="utf-8")
            result = run_cli(str(path), "--format", "json")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(raw, result.stdout)


if __name__ == "__main__":
    unittest.main()
