import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from insuredatagate import validator
from insuredatagate.reporting import render_html
from tests.test_v2_contract_integration import V2Fixture


class GateChangeTests(unittest.TestCase):
    def test_comparison_renderer_never_reuses_untrusted_rows_or_metadata(self):
        self.after.source.write_text("marker@fixture.invalid", encoding="utf-8")
        self.after.repin()
        original = self.compare()
        self.assertTrue("검사 결과 비교" in render_html(original))
        marker = "bad@fixture.invalid"
        for target in ("counts", "status", "metadata", "row", "claim", "check"):
            report = self.compare()
            if target == "counts":
                report["candidate"]["counts"][marker] = 1
            elif target == "status":
                report["status"] = "PASS"
            elif target == "metadata":
                report.update(dataset_id=marker, schema_version="unknown")
            elif target == "row":
                report["rows"][0]["code"] = marker
            elif target == "check":
                report["candidate"]["checks"]["pii"]["status"] = "PASS"
            else:
                report["candidate"]["status"] = "PASS"
            page = render_html(report)
            self.assertFalse(marker in page)
            self.assertTrue("비교 보류" in page and "보고서 검증 실패" in page)
            self.assertFalse('data-change="' in page)

    def test_damaged_comparison_does_not_enter_legacy_html(self):
        marker = "bad@fixture.invalid"
        for keys in (["rows"], ["comparison"], ["rows", "comparison"]):
            report = self.compare()
            report.update(dataset_id=marker, schema_version="unknown")
            for key in keys:
                del report[key]
            page = render_html(report)
            self.assertFalse(marker in page)
            self.assertTrue("보고서 검증 실패" in page)

    def test_html_does_not_accept_bool_or_float_counts(self):
        self.after.source.write_text("marker@fixture.invalid", encoding="utf-8")
        self.after.repin()
        for value in (True, 1.0):
            report = self.compare()
            report["rows"][0]["candidate"] = value
            self.assertTrue("보고서 검증 실패" in render_html(report))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("before", "after"):
            path = self.root / name
            path.mkdir()
            setattr(self, name, V2Fixture(path))

    def compare(self, **options):
        from insuredatagate.gate_changes import compare_gates

        params = {
            "contract_path": self.before.contract_path,
            "expected_contract_sha256": self.before.pin,
        }
        with patch("socket.getaddrinfo", side_effect=AssertionError("Network access")):
            return compare_gates(
                self.before.path, self.after.path, **(params | options)
            )

    def test_two_passes_produce_only_an_aggregate_review(self):
        review = self.compare()
        self.assertEqual(review["schema_version"], "insuredatagate.gate-comparison.v1")
        self.assertEqual((review["status"], review["comparison"]), ("PASS", "COMPLETE"))
        self.assertEqual(review["rows"], [])
        self.assertEqual(self.compare(), review)
        self.assertEqual(set(review["candidate"]), {"status", "checks", "counts"})
        self.assertNotIn(self.before.pin, json.dumps(review))

    def test_equal_total_different_causes_and_safe_output(self):
        marker = "change-canary@fixture.invalid"
        self.before.source.write_text(marker, encoding="utf-8")
        self.before.repin()
        self.after.gold[0]["reviewed_by"] = self.after.cases[0]["created_by"]
        self.after.save()
        review = self.compare()
        self.assertEqual(review["status"], "BLOCK")
        self.assertEqual(review["comparison"], "COMPLETE")
        self.assertEqual(
            [(r["code"], r["delta"], r["change"]) for r in review["rows"]],
            [("SELF_REVIEW", 1, "NEW"), ("PII_UNMASKED", -1, "ABSENT")],
        )
        raw = json.dumps(review)
        for token in (
            marker,
            "location",
            "sha256",
            "dataset_id",
            "case_id",
            "expected",
            self.before.pin,
        ):
            self.assertFalse(token in raw, "Unexpected comparison data")

    def test_full_counts_and_both_directions(self):
        for side, total in ((self.before, 221), (self.after, 205)):
            side.source.write_text("marker@fixture.invalid\n" * total, encoding="utf-8")
            side.repin()
        for delta, change in ((-16, "DECREASED"), (16, "INCREASED")):
            review = self.compare()
            (row,) = review["rows"]
            self.assertEqual((row["delta"], row["change"]), (delta, change))
            self.assertEqual(row["baseline"], 221 if delta < 0 else 205)
            self.before, self.after = self.after, self.before

    def test_previous_block_cannot_authorize_release(self):
        self.before.source.write_text("marker@fixture.invalid", encoding="utf-8")
        self.before.repin()
        review = self.compare()
        self.assertEqual(review["baseline"]["status"], "BLOCK")
        self.assertEqual(review["candidate"]["status"], "PASS")
        self.assertEqual(review["status"], "BLOCK")

    def test_partial_inspection_cannot_turn_into_pii_clearance(self):
        self.before.source.write_text("marker@fixture.invalid", encoding="utf-8")
        self.before.repin()
        self.after.source.write_text("edited", encoding="utf-8")
        review = self.compare()
        self.assertEqual(review["comparison"], "PARTIAL")
        rows = {r["code"]: r for r in review["rows"]}
        for code in ("PII_UNMASKED", "CHECK_NOT_RUN"):
            self.assertEqual(rows[code]["change"], "WITHHELD")
            self.assertIsNone(rows[code]["delta"])
            self.assertIsNone(rows[code]["candidate"])
        self.assertIn("HASH_MISMATCH", review["candidate"]["counts"])
        self.assertEqual(rows["HASH_MISMATCH"]["change"], "WITHHELD")

    def test_skipped_source_checks_cannot_clear_an_encoding_or_digest_failure(self):
        self.before.source.write_bytes(b"\xff")
        self.before.repin()
        self.after.source.write_bytes(b"\xff")
        report = self.compare()
        self.assertIn("INVALID_UTF8", report["baseline"]["counts"])
        self.assertIn("HASH_MISMATCH", report["candidate"]["counts"])
        rows = {row["code"]: row for row in report["rows"]}
        self.assertEqual(rows["INVALID_UTF8"]["change"], "WITHHELD")
        self.before, self.after = self.after, self.before
        self.after.source.unlink()
        report = self.compare()
        self.assertIn("FILE_READ", report["candidate"]["counts"])
        rows = {row["code"]: row for row in report["rows"]}
        self.assertEqual(rows["HASH_MISMATCH"]["change"], "WITHHELD")

    def test_rejected_manifest_cannot_clear_an_unchecked_integrity_rule(self):
        self.before.gold[0]["reviewed_by"] = self.before.cases[0]["created_by"]
        self.before.save()
        self.after.manifest["unexpected"] = True
        self.after.write_manifest()
        report = self.compare()
        self.assertEqual(report["comparison"], "PARTIAL")
        self.assertIn("SCHEMA", report["candidate"]["counts"])
        rows = {row["code"]: row for row in report["rows"]}
        self.assertEqual(rows["SELF_REVIEW"]["change"], "WITHHELD")
        self.assertIsNone(rows["SELF_REVIEW"]["delta"])
        self.assertFalse(
            report["candidate"]["checks"]["integrity"]["coverage_complete"]
        )

    def test_different_identity_or_bad_pin_never_compares(self):
        for options in (
            {"expected_contract_sha256": "1" * 64},
            {"expected_contract_sha256": "wrong"},
            {"contract_path": self.root / "gone"},
        ):
            review = self.compare(**options)
            self.assertEqual(
                (review["status"], review["comparison"]), ("BLOCK", "UNAVAILABLE")
            )
            self.assertTrue(all(row["delta"] is None for row in review["rows"]))
        self.after.manifest["dataset_id"] = "another_set"
        self.after.write_manifest()
        review = self.compare()
        self.assertIn("CONTRACT_DATASET_MISMATCH", review["candidate"]["counts"])
        self.assertEqual(review["comparison"], "UNAVAILABLE")

    def test_verify_both_sides_but_never_fall_back_to_v1(self):
        self.before.manifest["schema_version"] = "insuredatagate.manifest.v1"
        self.before.write_manifest()
        self.after.source.write_text("marker@fixture.invalid", encoding="utf-8")
        self.after.repin()
        review = self.compare()
        self.assertEqual(review["comparison"], "UNAVAILABLE")
        self.assertIn("V2_MANIFEST_REQUIRED", review["baseline"]["counts"])
        self.assertIn("PII_UNMASKED", review["candidate"]["counts"])

    def test_reread_uses_private_inventory_even_for_a_blocked_side(self):
        read = validator.safe_read
        for subject in ("path", "source", "contract_path", "gold.jsonl", "cases.jsonl"):
            for blocked in (False, True):
                self.before.source.write_text(
                    "marker@fixture.invalid" if blocked else "demo", encoding="utf-8"
                )
                self.before.repin()
                path = getattr(self.before, subject, self.before.root / subject)
                original = path.read_bytes()
                with self.subTest(subject=subject, blocked=blocked):

                    def change_before_candidate(
                        file, limit, *, target=path, data=original
                    ):
                        if file == self.after.path:
                            target.write_bytes(data + b" ")
                        return read(file, limit)

                    try:
                        with patch.object(
                            validator, "safe_read", side_effect=change_before_candidate
                        ):
                            review = self.compare()
                        self.assertEqual(
                            (review["status"], review["reason"]),
                            ("BLOCK", "SNAPSHOT_CHANGED"),
                        )
                        self.assertIsNone(review["baseline"])
                        self.assertIsNone(review["candidate"])
                        self.assertEqual(review["rows"], [])
                    finally:
                        path.write_bytes(original)

    def test_failed_pin_does_not_allow_stale_observations(self):
        read = validator.safe_read
        for path in (self.before.path, self.before.source, self.before.contract_path):
            original = path.read_bytes()

            def change_before_candidate(file, limit, *, target=path, data=original):
                if file == self.after.path:
                    target.write_bytes(data + b" ")
                return read(file, limit)

            try:
                with patch.object(
                    validator, "safe_read", side_effect=change_before_candidate
                ):
                    review = self.compare(expected_contract_sha256="0" * 64)
                self.assertEqual(review["reason"], "SNAPSHOT_CHANGED")
                self.assertIsNone(review["baseline"])
                self.assertIsNone(review["candidate"])
            finally:
                path.write_bytes(original)

    def test_null_rates_withheld_when_profile_scope_changes(self):
        col = {"type": "string", "nullable": True, "pii_kind": None}
        self.before.contract["tables"]["cases"]["columns"]["route"] = {
            **col,
            "null_count": 0,
            "max_null_bps": 0,
        }
        self.before.save_contract()
        self.before.columns["cases"]["route"] = col
        for case in self.before.cases:
            case["attributes"]["route"] = None
        self.before.save()
        report = self.compare()
        rows = {row["code"]: row for row in report["rows"]}
        self.assertEqual(rows["CONTRACT_NULL_CAP"]["change"], "WITHHELD")
        self.assertEqual(rows["CONTRACT_COLUMN_REMOVED"]["change"], "NEW")
        self.assertEqual(report["comparison"], "PARTIAL")
