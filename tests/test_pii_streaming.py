import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from insuredatagate import validator
from tests.test_v2_contract_integration import V2Fixture


class SourceScanTests(unittest.TestCase):
    def test_validator_streams_high_density_source_findings(self):
        with TemporaryDirectory() as tmp:
            sample = V2Fixture(Path(tmp))
            sample.source.write_text("x@y.invalid " * 1000, encoding="utf-8")
            sample.repin()
            with patch.object(
                validator,
                "scan_scalar",
                create=True,
                side_effect=AssertionError("Eager scan"),
            ):
                result = sample.verify()
            self.assertEqual(result["counts"]["PII_UNMASKED"], 1000)
            self.assertEqual(result["omitted_events"], 800)
