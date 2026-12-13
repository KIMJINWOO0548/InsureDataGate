import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate import cli, validator
from insuredatagate.report_v2 import EventCollector
from insuredatagate.reporting import render_html
from insuredatagate.review_v2 import project
from tests.test_v2_contract_integration import V2Fixture

RAW = "PII_UNMASKED"
MASK = "PII_MASK_INVALID"
WARN = "PII_SUSPECTED"
MARKER = "synthetic-inbox@fixture.invalid"


class BreakdownTests(unittest.TestCase):
    def test_all_occurrences_not_only_first_two_hundred(self):
        def collect(reverse):
            events = EventCollector()
            items = [
                (RAW, "EMAIL", 401),
                (RAW, "PAN", 202),
                (MASK, "PAN", 1),
                (WARN, "KR_ACCOUNT", 3),
            ]
            for code, kind, n in reversed(items) if reverse else items:
                for _ in range(n):
                    events.add(
                        "pii",
                        code,
                        "cases[1].input",
                        severity="WARN" if code == WARN else "FAIL",
                        kind=kind,
                    )
            return events

        events = collect(False)
        report = events.report(include_pii_counts=True)
        self.assertEqual(report, collect(True).report(include_pii_counts=True))
        self.assertEqual(
            report["pii_counts"],
            {
                RAW: {"EMAIL": 401, "PAN": 202},
                MASK: {"PAN": 1},
                WARN: {"KR_ACCOUNT": 3},
            },
        )
        self.assertEqual(len(report["events"]), 200)
        self.assertEqual(report["omitted_events"], 407)
        self.assertTrue(project(report)[0])
        legacy = events.report()
        self.assertNotIn("pii_counts", legacy)
        self.assertTrue(project(legacy)[0])
        report.pop("pii_counts")
        self.assertEqual(report, legacy)

    def test_malformed_groups_do_not_render_or_validate(self):
        events = EventCollector()
        events.add("pii", RAW, "cases[1].input", kind="PAN")
        report = events.report()
        report["pii_counts"] = {RAW: {"PAN": 1}}
        self.assertTrue(project(report)[0])
        for forged in (
            None,
            [],
            {},
            {RAW: {}},
            {RAW: {"EMAIL": 1}},
            {RAW: {MARKER: 1}},
            {MARKER: {"PAN": 1}},
            {RAW: {"PAN": 0}},
            {RAW: {"PAN": True}},
            {RAW: {"PAN": 1.0}},
            {RAW: {"PAN": 2}},
            {RAW: {"PAN": -1, "EMAIL": 2}},
            {RAW: {"PAN": 1}, MASK: {"PAN": 1}},
        ):
            rejected = {**report, "pii_counts": forged}
            self.assertFalse(project(rejected)[0])
            page = render_html(rejected)
            self.assertTrue("보고서 검증 실패" in page)
            self.assertFalse(MARKER in page)

    def test_forged_warning_cannot_attach_a_different_pii_kind_to_pass(self):
        events = EventCollector()
        events.add("pii", WARN, "gold[1].expected", kind="KR_ACCOUNT", severity="WARN")
        good = events.report("1" * 64, "2" * 64)
        good["pii_counts"] = {WARN: {"KR_ACCOUNT": 1}}
        self.assertTrue(project(good)[0])
        fake = deepcopy(good)
        fake["events"][0].update(kind="EMAIL", summary="[REDACTED:EMAIL]")
        fake["pii_counts"] = {WARN: {"EMAIL": 1}}
        self.assertFalse(project(fake)[0])
        self.assertTrue("<strong>BLOCK</strong>" in render_html(fake))

    def test_zero_findings_survive_opt_in_without_guessing_checks(self):
        events = EventCollector()
        events.incomplete("pii", "checks.pii")
        report = events.report(include_pii_counts=True)
        self.assertEqual(report["pii_counts"], {})
        self.assertEqual(report["checks"]["pii"]["status"], "NOT_RUN")
        self.assertTrue(project(report)[0])


class BreakdownCliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = V2Fixture(self.root)
        self.data.source.write_text(
            (MARKER + " ") * 300 + "010-0000-0000", encoding="utf-8"
        )
        self.data.repin()
        self.base = [
            "check",
            str(self.data.path),
            "--contract",
            str(self.data.contract_path),
            "--contract-sha256",
            self.data.pin,
        ]

    def invoke(self, *args):
        output = StringIO()
        errors = StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                status = cli.main(self.base + list(args))
            except SystemExit as exc:
                status = exc.code
        self.assertFalse(MARKER in output.getvalue() + errors.getvalue())
        self.assertEqual(status, 1)
        return output.getvalue()

    def test_json_opt_in_and_legacy_are_consistent(self):
        old = self.data.verify()
        self.assertEqual(json.loads(self.invoke("--json")), old)
        new = self.root / "extended.json"
        rich = json.loads(
            self.invoke("--pii-breakdown", "--json", "--report", str(new))
        )
        self.assertEqual(json.loads(new.read_bytes()), rich)
        self.assertEqual(
            validator.verify(
                self.data.path,
                contract_path=self.data.contract_path,
                expected_contract_sha256=self.data.pin,
                include_pii_counts=True,
            ),
            rich,
        )
        self.assertEqual(rich.pop("pii_counts"), {RAW: {"EMAIL": 300, "KR_MOBILE": 1}})
        self.assertEqual(rich, old)

    def test_cli_distinguishes_total_from_retained(self):
        text = self.invoke()
        self.assertTrue("EMAIL: 300 total, 199 shown, 101 omitted" in text)
        self.assertTrue("KR_MOBILE: 1 total, 1 shown, 0 omitted" in text)

    def test_forced_breakdown_does_not_fall_back_to_v1(self):
        self.data.manifest["schema_version"] = "insuredatagate.manifest.v1"
        self.data.write_manifest()
        self.base = self.base[:2]
        report = json.loads(self.invoke("--pii-breakdown", "--json"))
        self.assertEqual(report["schema_version"], "insuredatagate.report.v2")
        self.assertNotIn("dataset_id", report)
        self.assertIn("V2_MANIFEST_REQUIRED", report["counts"])
