"""Labeled synthetic account controls. Only counts and ordinals reach diagnostics."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate.pii import iter_findings
from tests.test_v2_contract_integration import V2Fixture

ACCOUNT = ("PII_UNMASKED", "KR_ACCOUNT", "FAIL")
EMAIL = ("PII_UNMASKED", "EMAIL", "FAIL")


def _labels(value):
    return [(hit.code, hit.kind, hit.severity) for hit in iter_findings(value)]


class AccountContextTests(unittest.TestCase):
    def test_all_explicit_aliases_and_supported_spaces(self):
        for label in ("계좌번호", "account_no", "ACCOUNT_NUM", "bank_account"):
            for assignment in (":", "="):
                for space in (" ", "\u00a0", "\u202f", "\u3000"):
                    value = f"{label} {assignment} 0000{space}0000"
                    self.assertEqual(_labels(value), [ACCOUNT])

    def test_group_limits_normalization_and_label_precedence(self):
        for index, value in enumerate(
            (
                "계좌번호： ００ ００００ ００",
                "account_no=000000 000000 000000 00",
                "bank_account: 00 00 00 00 00",
                "account_num=4242 4242 4242 4242",
                "계좌번호: 0000 0000, 금액 12,000원",
                "account_no=0000 0000; 2024-02-29",
            )
        ):
            with self.subTest(index=index):
                self.assertEqual(_labels(value), [ACCOUNT])

    def test_no_inference_from_nearby_amounts_dates_or_partial_tokens(self):
        for index, value in enumerate(
            (
                "0000 0000",
                "금액: 1000 2000",
                "not_account_num=0000 0000",
                "계좌번호: 0000 000",
                "계좌번호: 0000 0000 0000 0000 00000",
                "계좌번호: 00 00 00 00 00 00",
                "계좌번호: 0000 0000\u0660",
                "계좌번호: 0000\t0000",
                "계좌번호: 0000\r\n0000",
                "계좌번호: 0000  0000",
                "계좌번호: 0000, 0000",
                "계좌번호: 0000 1200원",
                "계좌번호: 0000 1200 만원",
                "bank_account: 0000 1200 KRW",
                "account_num: 0000 1200.00",
                "account_no: 0000 1200,000",
                "계좌번호: 0000 2024-02-29",
                "계좌번호: 0000 2024.02.29",
                "계좌번호: 0000 2024/02/29",
            )
        ):
            with self.subTest(index=index):
                self.assertEqual(_labels(value), [])

    def test_does_not_swallow_independent_hits_or_an_existing_complete_account(self):
        self.assertEqual(
            _labels(
                "account_no=0000 0000; test@unit.invalid; 계좌번호: 00000000 1200원"
            ),
            [ACCOUNT, EMAIL, ACCOUNT],
        )

    def test_complete_spaced_account_survives_a_separate_amount_or_date(self):
        for index, suffix in enumerate(
            ("1200원", "1500 KRW", "2000.50", "10,000원", "2024-02-29", "2024/02/29")
        ):
            with self.subTest(index=index):
                self.assertEqual(_labels("계좌번호: 0000 0000 " + suffix), [ACCOUNT])

    def test_labeled_source_value_blocks_without_exposing_it(self):
        with TemporaryDirectory() as root:
            fixture = V2Fixture(Path(root))
            value = "0000 0000"
            fixture.source.write_text("계좌번호: " + value, encoding="utf-8")
            fixture.repin()
            report = fixture.verify()
            self.assertEqual(report["status"], "BLOCK")
            self.assertEqual(report["checks"]["pii"]["status"], "FAIL")
            self.assertEqual(report["counts"], {"PII_UNMASKED": 1})
            self.assertEqual(report["events"][0]["kind"], "KR_ACCOUNT")
            self.assertFalse(value in json.dumps(report))
