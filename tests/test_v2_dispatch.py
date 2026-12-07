import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate.comparison import compare
from insuredatagate.validator import verify
from tests.helpers import DatasetFixture


class V2DispatchTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = DatasetFixture(self.root)

    def assert_v2_block(self, report, code):
        self.assertEqual(report["schema_version"], "insuredatagate.report.v2")
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual({*report["checks"]}, {"integrity", "pii", "contract"})
        self.assertIn(code, report["counts"])
        self.assertIsNone(report["manifest_sha256"])
        self.assertIsNone(report["contract_sha256"])

    def test_explicit_v2_never_falls_back(self):
        arguments = {
            "contract_path": self.root / "reference.json",
            "expected_contract_sha256": "1" * 64,
        }
        self.assert_v2_block(
            verify(self.fixture.path, **arguments), "V2_MANIFEST_REQUIRED"
        )
        self.fixture.path.write_bytes(b'{"unreadable":')
        self.assert_v2_block(verify(self.fixture.path, **arguments), "INVALID_JSON")

    def test_missing_pin_is_a_v2_block(self):
        self.fixture.manifest.update(
            schema_version="insuredatagate.manifest.v2",
            columns={"cases": {}, "gold": {}},
        )
        self.fixture.write_manifest()
        for arguments in (
            {},
            {"contract_path": self.root / "reference.json"},
            {"expected_contract_sha256": "bad"},
        ):
            with self.subTest(arguments=tuple(arguments)):
                self.assert_v2_block(
                    verify(self.fixture.path, **arguments), "CONTRACT_REQUIRED"
                )
        self.assert_v2_block(
            verify(
                self.fixture.path,
                contract_path=self.root / "reference.json",
                expected_contract_sha256="bad",
            ),
            "CONTRACT_PIN_INVALID",
        )

    def test_existing_v1_report_contract(self):
        report = verify(self.fixture.path)
        self.assertEqual(report["schema_version"], "insuredatagate.report.v1")
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(
            set(report),
            {
                "schema_version",
                "status",
                "dataset_id",
                "version",
                "manifest_sha256",
                "files",
                "counts",
                "issues",
            },
        )
        self.assertEqual(
            compare(self.fixture.path, self.fixture.path)["status"], "PASS"
        )
