import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_v2_contract_integration import V2Fixture


class V2PiiIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = V2Fixture(Path(temporary.name))

    def test_metadata_keys_and_referenced_source_are_scanned_and_never_echoed(self):
        marker = "synthetic-canary@fixture.invalid"
        self.fixture.manifest["version"] = marker
        self.fixture.source.write_text(marker, encoding="utf-8")
        self.fixture.cases[0]["attributes"][marker] = "synthetic-note"
        self.fixture.save()
        report = self.fixture.verify()
        self.assertEqual(
            report["checks"]["pii"], {"status": "FAIL", "coverage_complete": True}
        )
        findings = [
            event["location"]
            for event in report["events"]
            if event["code"] == "PII_UNMASKED"
        ]
        self.assertEqual(
            set(findings),
            {"manifest.version", "sources[1].lines[1]", "cases[1].keys[1]"},
        )
        self.assertFalse(
            marker in json.dumps(report), "Input canary appeared in a report"
        )

    def test_exact_mask_is_required_and_permits_pass(self):
        self.fixture.columns["cases"]["email"] = {
            "type": "string",
            "nullable": True,
            "pii_kind": "EMAIL",
        }
        for row in self.fixture.cases:
            row["attributes"]["email"] = "[REDACTED:EMAIL]"
        self.fixture.save()
        self.assertEqual(self.fixture.verify()["status"], "PASS")
        self.fixture.cases[-1]["attributes"]["email"] += " "
        self.fixture.save()
        report = self.fixture.verify()
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(report["counts"]["PII_MASK_INVALID"], 1)

    def test_independent_pii_failure_survives_incomplete_gold(self):
        marker = "public-vector@fixture.invalid"
        self.fixture.cases[0]["input"] = marker
        self.fixture.save()
        (self.fixture.root / "gold.jsonl").write_bytes(b"{")
        self.fixture.repin()
        report = self.fixture.verify()
        self.assertEqual(
            report["checks"]["pii"], {"status": "FAIL", "coverage_complete": False}
        )
        self.assertEqual(report["counts"]["PII_UNMASKED"], 1)
        self.assertFalse(
            marker in json.dumps(report), "Input canary appeared in a report"
        )

    def test_parseable_non_object_manifest_retains_pii_finding(self):
        marker = "non-object@fixture.invalid"
        self.fixture.path.write_text(json.dumps([marker]), encoding="utf-8")
        report = self.fixture.verify()
        self.assertEqual(
            report["checks"]["pii"], {"status": "FAIL", "coverage_complete": False}
        )
        self.assertEqual(report["counts"]["PII_UNMASKED"], 1)
        self.assertFalse(
            marker in json.dumps(report), "Input canary appeared in a report"
        )
