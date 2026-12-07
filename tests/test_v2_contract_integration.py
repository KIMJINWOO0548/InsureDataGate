import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate.validator import verify
from tests.helpers import DatasetFixture, encode_json


class V2Fixture(DatasetFixture):
    def __init__(self, root: Path):
        super().__init__(root)
        self.columns = {"cases": {}, "gold": {}}
        self.manifest.update(
            schema_version="insuredatagate.manifest.v2", columns=self.columns
        )
        for row in self.cases + self.gold:
            row["attributes"] = {}
        self.contract_path = root / "baseline.json"
        self.contract = {
            "schema_version": "insuredatagate.contract.v1",
            "policy_version": "insuredatagate.policy.v1",
            "dataset_id": self.manifest["dataset_id"],
            "baseline_release_version": "baseline-1",
            "tables": {
                "cases": {"row_count": 3, "columns": {}},
                "gold": {"row_count": 3, "columns": {}},
            },
        }
        self.save()
        self.save_contract()

    def save_contract(self):
        raw = encode_json(self.contract)
        self.contract_path.write_bytes(raw)
        self.pin = sha256(raw).hexdigest()

    def verify(self):
        return verify(
            self.path,
            contract_path=self.contract_path,
            expected_contract_sha256=self.pin,
        )


class V2ContractIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = V2Fixture(Path(temporary.name))

    def test_pinned_baseline_and_core_gate(self):
        report = self.fixture.verify()
        self.assertEqual(report["checks"]["integrity"]["status"], "PASS")
        self.assertEqual(report["checks"]["contract"]["status"], "PASS")
        self.fixture.contract_path.write_bytes(b"{}")
        report = self.fixture.verify()
        self.assertEqual(report["checks"]["contract"]["status"], "FAIL")
        self.assertIn("CONTRACT_PIN_MISMATCH", report["counts"])

    def test_addition_is_reported_alongside_missing_row_attribute(self):
        self.fixture.columns["cases"]["risk_band"] = {
            "type": "string",
            "nullable": True,
            "pii_kind": None,
        }
        self.fixture.save()
        report = self.fixture.verify()
        self.assertIn("CONTRACT_COLUMN_ADDED", report["counts"])
        self.assertIn("CONTRACT_ROW_SHAPE", report["counts"])
        self.assertFalse(report["checks"]["contract"]["coverage_complete"])

    def test_invalid_core_row_invalidates_the_table_profile(self):
        definition = {"type": "string", "nullable": True, "pii_kind": None}
        self.fixture.columns["cases"]["risk_band"] = definition
        self.fixture.contract["tables"]["cases"]["columns"]["risk_band"] = {
            **definition,
            "null_count": 0,
            "max_null_bps": 0,
        }
        for row in self.fixture.cases:
            row["attributes"]["risk_band"] = None
        self.fixture.cases[0]["input"] = 1
        self.fixture.save()
        self.fixture.save_contract()
        report = self.fixture.verify()
        self.assertEqual(report["checks"]["contract"]["status"], "NOT_RUN")
        self.assertNotIn("CONTRACT_NULL_CAP", report["counts"])
