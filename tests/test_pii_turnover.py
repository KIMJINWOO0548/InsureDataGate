"""A constant aggregate must not hide a change in the types of exposed data."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate import cli
from insuredatagate.gate_changes import compare_gates, project_comparison
from insuredatagate.reporting import render_html
from tests.test_v2_contract_integration import V2Fixture

EMAIL = "fixture-sentinel@example.invalid"
MOBILE = "010-" + "0000-" + "0000"
CODE = "PII_UNMASKED"


class TurnoverTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, text in (("before", EMAIL), ("after", MOBILE)):
            path = self.root / name
            path.mkdir()
            data = V2Fixture(path)
            data.source.write_text((text + "\n") * 300, encoding="utf-8")
            data.repin()
            setattr(self, name, data)

    def compare(self, rich=True, pin=None):
        return compare_gates(
            self.before.path,
            self.after.path,
            contract_path=self.before.contract_path,
            expected_contract_sha256=pin or self.before.pin,
            include_pii_counts=rich,
        )

    def run_cli(self, *args):
        output = StringIO()
        errors = StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                status = cli.main(
                    [
                        "compare-gates",
                        str(self.before.path),
                        str(self.after.path),
                        "--contract",
                        str(self.before.contract_path),
                        "--contract-sha256",
                        self.before.pin,
                        *args,
                    ]
                )
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, 1)
        self.assert_private(output.getvalue() + errors.getvalue())
        return output.getvalue()

    def assert_private(self, text):
        for token in (EMAIL, MOBILE, self.before.pin, str(self.root), "sources[1]"):
            self.assertFalse(token in text, "Comparison exposed private details")

    def test_unchanged_rule_has_new_and_absent_types(self):
        report = self.compare()
        self.assertEqual(report, project_comparison(report))
        self.assert_private(json.dumps(report))
        self.assertEqual(report["baseline"]["pii_counts"], {CODE: {"EMAIL": 300}})
        self.assertEqual(report["candidate"]["pii_counts"], {CODE: {"KR_MOBILE": 300}})
        (row,) = report["rows"]
        self.assertEqual((row["change"], row["delta"]), ("MIX_CHANGED", 0))
        self.assertEqual(
            row["kinds"],
            [
                {
                    "kind": "KR_MOBILE",
                    "baseline": 0,
                    "candidate": 300,
                    "delta": 300,
                    "change": "NEW",
                },
                {
                    "kind": "EMAIL",
                    "baseline": 300,
                    "candidate": 0,
                    "delta": -300,
                    "change": "ABSENT",
                },
            ],
        )
        old = self.compare(False)
        self.assertEqual(old["rows"][0]["change"], "UNCHANGED")
        self.assertNotIn("kinds", old["rows"][0])
        self.assertNotIn("pii_counts", old["candidate"])

    def test_increase_in_one_type_can_coexist_with_decrease_in_the_other(self):
        self.after.source.write_text(
            (EMAIL + "\n") * 299 + (MOBILE + "\n") * 8, encoding="utf-8"
        )
        self.after.repin()
        (row,) = self.compare()["rows"]
        self.assertEqual((row["change"], row["delta"]), ("INCREASED", 7))
        self.assertEqual([r["change"] for r in row["kinds"]], ["NEW", "DECREASED"])
        self.assertEqual(sum(k["delta"] for k in row["kinds"]), 7)
        self.before, self.after = self.after, self.before
        (reverse,) = self.compare()["rows"]
        self.assertEqual(reverse["delta"], -7)
        self.assertEqual(
            [r["change"] for r in reverse["kinds"]], ["INCREASED", "ABSENT"]
        )

    def test_incomplete_pii_or_changed_contract_never_reports_a_cleared_type(self):
        self.after.source.write_text("changed", encoding="utf-8")
        report = self.compare()
        self.assertEqual(report["comparison"], "PARTIAL")
        row = next(r for r in report["rows"] if r["code"] == CODE)
        self.assertEqual(row["change"], "WITHHELD")
        self.assertEqual(
            row["kinds"],
            [
                {
                    "kind": "EMAIL",
                    "change": "WITHHELD",
                    "baseline": None,
                    "candidate": None,
                    "delta": None,
                }
            ],
        )
        rejected = self.compare(pin="0" * 64)
        self.assertEqual(rejected["comparison"], "UNAVAILABLE")
        self.assertEqual(rejected["rows"], [])

    def test_forged_rows_and_mixed_versions_cannot_produce_public_evidence(self):
        for damage in (
            "inconsistent",
            "missing",
            "marker",
            "float",
            "extra",
            "invalid",
        ):
            report = self.compare()
            items = report["rows"][0]["kinds"]
            if damage == "inconsistent":
                report["baseline"]["pii_counts"][CODE]["EMAIL"] = 1
            elif damage == "missing":
                del report["candidate"]["pii_counts"]
            elif damage == "marker":
                items[0]["kind"] = EMAIL
            elif damage == "float":
                items[0]["candidate"] = 300.0
            elif damage == "extra":
                items.append(False)
            else:
                report["candidate"]["pii_counts"] = {CODE: {EMAIL: 300}}
            self.assertEqual(project_comparison(report)["reason"], "INVALID_REPORT")
            page = render_html(report)
            self.assertTrue("보고서 검증 실패" in page)
            self.assert_private(page)

    def test_cli_breakdown_is_opt_in_for_json_and_automatic_in_html_and_text(self):
        target = self.root / "comparison.html"
        original = json.loads(self.run_cli("--html", str(target), "--json"))
        self.assertEqual(original, self.compare(False))
        page = target.read_text(encoding="utf-8")
        self.assert_private(page)
        for visible in (
            'data-change="MIX_CHANGED"',
            "유형 변동",
            "휴대전화",
            "이메일",
            "변동 1개",
        ):
            self.assertTrue(visible in page, visible)
        text = self.run_cli()
        self.assertTrue("KR_MOBILE  NEW" in text and "EMAIL  ABSENT" in text)
        output = self.root / "comparison.json"
        rich = json.loads(
            self.run_cli("--pii-breakdown", "--report", str(output), "--json")
        )
        self.assertEqual(json.loads(output.read_bytes()), rich)
        self.assertEqual(rich, self.compare())
