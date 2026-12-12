"""Run the shipped v2 walkthrough against the CLI without printing sample data."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

DEMO = Path(__file__).resolve().parents[1] / "examples" / "gate-demo"
PIN = "ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558"
CONTRAST_PIN = "6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b"


class GateDemoTests(unittest.TestCase):
    def check_demo(self, contract, pin, expected_exit):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "insuredatagate",
                "check",
                str(DEMO / "manifest.json"),
                "--contract",
                str(DEMO / contract),
                "--contract-sha256",
                pin,
                "--json",
            ],
            capture_output=True,
            timeout=45,
            check=False,
        )
        self.assertEqual(result.returncode, expected_exit)
        report = json.loads(result.stdout)
        self.assertEqual(report["schema_version"], "insuredatagate.report.v2")
        return report

    def test_release_passes_with_an_optional_addition(self):
        report = self.check_demo("contract.json", PIN, 0)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["contract_sha256"], PIN)
        self.assertEqual(report["counts"], {"CONTRACT_COLUMN_ADDED": 1})
        for gate in ("integrity", "pii", "contract"):
            self.assertEqual(
                report["checks"][gate], {"status": "PASS", "coverage_complete": True}
            )

    def test_masked_fields_and_export_scope(self):
        manifest = json.loads((DEMO / "manifest.json").read_bytes())
        masks = {
            name: f"[REDACTED:{spec['pii_kind']}]"
            for name, spec in manifest["columns"]["cases"].items()
            if spec["pii_kind"]
        }
        self.assertEqual(
            set(masks.values()),
            {
                "[REDACTED:KR_RRN]",
                "[REDACTED:KR_ACCOUNT]",
                "[REDACTED:PAN]",
                "[REDACTED:KR_MOBILE]",
                "[REDACTED:EMAIL]",
            },
        )
        for line in (DEMO / "cases.jsonl").read_bytes().splitlines():
            fields = json.loads(line)["attributes"]
            self.assertTrue(all(fields.get(k) == mask for k, mask in masks.items()))
        with TemporaryDirectory() as folder:
            target = Path(folder) / "inputs.jsonl"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "insuredatagate",
                    "export-inputs",
                    str(DEMO / "manifest.json"),
                    "--contract",
                    str(DEMO / "contract.json"),
                    "--contract-sha256",
                    PIN,
                    "--output",
                    str(target),
                ],
                capture_output=True,
                timeout=45,
                check=False,
            )
            self.assertEqual(result.returncode, 0)
            rows = target.read_bytes().splitlines()
            self.assertEqual(len(rows), 30)
            for row in rows:
                self.assertTrue(
                    set(json.loads(row)) == {"case_id", "input", "source_ids"}
                )

    def test_same_candidate_hits_a_ten_point_increase(self):
        report = self.check_demo("contrast.json", CONTRAST_PIN, 1)
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(report["checks"]["contract"]["status"], "FAIL")
        self.assertEqual(
            report["counts"], {"CONTRACT_COLUMN_ADDED": 1, "CONTRACT_NULL_SPIKE": 1}
        )
        spike = next(
            item for item in report["events"] if item["code"] == "CONTRACT_NULL_SPIKE"
        )
        self.assertEqual(
            spike["metrics"],
            {
                "baseline_rows": 30,
                "baseline_nulls": 0,
                "candidate_rows": 30,
                "candidate_nulls": 3,
            },
        )

    def test_wrong_pin_leaves_comparison_incomplete(self):
        report = self.check_demo("contract.json", CONTRAST_PIN, 1)
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(report["counts"]["CONTRACT_PIN_MISMATCH"], 1)
        self.assertFalse(report["checks"]["contract"]["coverage_complete"])
