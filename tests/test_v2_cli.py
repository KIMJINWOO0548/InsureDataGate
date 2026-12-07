import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html import unescape
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from insuredatagate import cli, comparison
from insuredatagate.reporting import render_html
from insuredatagate.validator import UnsupportedV2Error, verify
from tests.helpers import DatasetFixture
from tests.test_v2_contract_integration import V2Fixture


class V2CliTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = V2Fixture(self.root)
        self.pin = (
            "--contract",
            str(self.fixture.contract_path),
            "--contract-sha256",
            self.fixture.pin,
        )

    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, "-m", "insuredatagate", *map(str, arguments)],
            capture_output=True,
            encoding="utf-8",
            timeout=45,
            check=False,
        )

    def assert_redacted(self, marker, *outputs):
        for output in outputs:
            self.assertFalse(
                marker in unescape(output), "Input canary appeared in output"
            )

    def test_check_redacts_all_sinks_even_for_malformed_inputs(self):
        marker = "audit-canary@fixture.invalid"
        self.fixture.manifest["version"] = marker
        self.fixture.write_manifest()
        target = self.root / "report.json"
        result = self.run_cli(
            "check", "--json", "--report", target, *self.pin, self.fixture.path
        )
        self.assertEqual(result.returncode, 1)
        stored = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(stored, json.loads(result.stdout))
        self.assertEqual(stored["counts"]["PII_UNMASKED"], 1)
        self.assert_redacted(
            marker, result.stdout, result.stderr, json.dumps(stored, ensure_ascii=False)
        )
        html = self.root / "report.html"
        result = self.run_cli("check", "--html", html, *self.pin, self.fixture.path)
        self.assertEqual(result.returncode, 1)
        page = html.read_text(encoding="utf-8")
        self.assertIn("PII_UNMASKED", page)
        self.assert_redacted(marker, result.stdout, result.stderr, page)
        self.fixture.path.write_bytes(f'{{"{marker}":'.encode())
        result = self.run_cli("check", "--json", *self.pin, self.fixture.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("INVALID_JSON", json.loads(result.stdout)["counts"])
        self.assert_redacted(marker, result.stdout, result.stderr)
        result = self.run_cli("check", self.fixture.path, "--unknown-parameter", marker)
        self.assertEqual(result.returncode, 2)
        self.assert_redacted(marker, result.stdout, result.stderr)

    def test_late_failure_blocks_after_two_hundred_details(self):
        source = (
            "synthetic grouping 98-76-54-32\n" * 201
        ) + "late-marker@fixture.invalid\n"
        self.fixture.source.write_text(source, encoding="utf-8")
        self.fixture.repin()
        result = self.run_cli("check", "--json", *self.pin, self.fixture.path)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(len(report["events"]), 200)
        self.assertEqual(report["counts"]["PII_UNMASKED"], 1)
        self.assertEqual(report["omitted_events"], 2)
        self.assertEqual(report["checks"]["pii"]["status"], "FAIL")

    def test_export_reuses_the_same_pinned_snapshot(self):
        target = self.root / "export.jsonl"
        args = [
            "export-inputs",
            "--output",
            str(target),
            *self.pin,
            str(self.fixture.path),
        ]
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0)
        expected = target.read_bytes()
        self.assertEqual(
            set(json.loads(expected.splitlines()[0])),
            {"case_id", "input", "source_ids"},
        )
        self.assertEqual(self.run_cli(*args).returncode, 2)
        self.assertEqual(target.read_bytes(), expected)
        target.unlink()
        read_snapshot = cli.read_v2_snapshot
        for path in (
            self.fixture.path,
            self.fixture.contract_path,
            self.fixture.source,
            self.root / "cases.jsonl",
            self.root / "gold.jsonl",
        ):
            with self.subTest(role=path.suffix):
                raw = path.read_bytes()

                def tamper(context, path=path, raw=raw):
                    path.write_bytes(raw + b" ")
                    return read_snapshot(context)

                try:
                    with (
                        patch.object(cli, "read_v2_snapshot", side_effect=tamper),
                        redirect_stderr(StringIO()),
                    ):
                        self.assertEqual(cli.main(args), 1)
                    self.assertFalse(target.exists())
                finally:
                    path.write_bytes(raw)

    def test_legacy_artifact_commands_refuse_v2(self):
        target = self.root / "unsafe-export.json"
        commands = (
            ("compare", self.fixture.path, self.fixture.path, "--report", target),
            ("review", self.fixture.path, self.fixture.path, "--html", target),
            ("review-duplicates", self.fixture.path, "--report", target),
            ("release-index", self.fixture.path, "--output", target),
            ("verify-index", self.fixture.path, target),
        )
        for command in commands:
            with self.subTest(command=command[0]):
                result = self.run_cli(*command)
                self.assertEqual(result.returncode, 1)
                self.assertIn("V2_COMMAND_UNSUPPORTED", result.stderr)
                self.assertFalse(target.exists())

    def test_gate_runs_with_network_functions_disabled(self):
        with (
            patch(
                "socket.socket.connect",
                side_effect=AssertionError("Unexpected network connection"),
            ),
            patch(
                "socket.getaddrinfo",
                side_effect=AssertionError("Unexpected name lookup"),
            ),
        ):
            report = verify(
                self.fixture.path,
                contract_path=self.fixture.contract_path,
                expected_contract_sha256=self.fixture.pin,
            )
        self.assertEqual(report["status"], "PASS")

    def test_export_binds_the_manifest_pin(self):
        target = self.root / "export.jsonl"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            result = cli.main(
                [
                    "export-inputs",
                    "--output",
                    str(target),
                    *self.pin,
                    "--expected-manifest-sha256",
                    "0" * 64,
                    str(self.fixture.path),
                ]
            )
        self.assertEqual(result, 1)
        self.assertFalse(target.exists())

    @unittest.skipUnless(os.name == "nt", "Windows path syntax required")
    def test_v2_never_opens_a_network_output_path(self):
        remote = r"\\fixture.invalid\synthetic\result.json"
        for command, option in (
            ("check", "--report"),
            ("check", "--html"),
            ("export-inputs", "--output"),
        ):
            with (
                self.subTest(option=option),
                patch.object(cli, "_write_new") as write,
                redirect_stderr(StringIO()),
            ):
                result = cli.main(
                    [command, option, remote, *self.pin, str(self.fixture.path)]
                )
                self.assertEqual(result, 2)
                write.assert_not_called()

    def test_html_does_not_use_impossible_locations_or_unverified_pass(self):
        marker = "html-canary@fixture.invalid"

        class ForgedStatus(str):
            def __format__(self, spec):
                return marker

        report = self.fixture.verify()
        report["checks"]["pii"]["status"] = ForgedStatus("PASS")
        report["checks"]["pii"]["coverage_complete"] = False
        report["events"] = [
            {
                "gate": "PII",
                "severity": "FAIL",
                "code": "PII_UNMASKED",
                "kind": "EMAIL",
                "location": location,
                "summary": marker,
            }
            for location in (
                "sources[101].lines[1]",
                "cases[10001].input",
                "cases[10000].input",
            )
        ]
        page = render_html(report)
        self.assertIn("<strong>BLOCK</strong>", page)
        self.assert_redacted(marker, page)
        self.assertNotIn("sources[101]", page)
        self.assertNotIn("cases[10001]", page)
        self.assertIn("cases[10000].input", page)

    def test_malformed_source_container_keeps_a_valid_html_location(self):
        marker = "source-canary@fixture.invalid"
        self.fixture.manifest["sources"] = {"path": marker}
        self.fixture.write_manifest()
        report = self.fixture.verify()
        self.assertEqual(report["counts"]["PII_UNMASKED"], 1)
        event = next(
            item for item in report["events"] if item["code"] == "PII_UNMASKED"
        )
        self.assertEqual(event["location"], "manifest.sources")
        self.assertIn("[REDACTED:EMAIL]", render_html(report))
        self.assert_redacted(marker, json.dumps(report), render_html(report))

    def test_comparison_checks_both_versions_before_projecting_snapshots(self):
        v1_root = self.root / "v1"
        v1_root.mkdir()
        baseline = DatasetFixture(v1_root)
        with patch.object(
            comparison, "read_snapshot", wraps=comparison.read_snapshot
        ) as reread:
            with self.assertRaises(UnsupportedV2Error):
                comparison.compare(baseline.path, self.fixture.path)
            reread.assert_not_called()
