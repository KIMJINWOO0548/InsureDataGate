import tracemalloc
import unittest

from insuredatagate import pii
from insuredatagate.pii import scan_scalar

# These fixtures exercise shape without using production identifiers.
# The PANs come from https://docs.stripe.com/testing#cards.
PAN = "4242" * 4
AMEX = "378282" + "246310005"
RRN = "991231-" + "3" + "0" * 6  # The suffix encodes a birth date in 2099.
MOBILE = "010-" + "0000-" + "0000"  # A middle block starting with 0 is unassigned.
ACCOUNT = "000000-000000-000000-00"  # Synthetic all-zero digits.
EMAIL = "gate+fixture@cases.invalid"


class PiiTests(unittest.TestCase):
    def assert_findings(self, value, *expected, kind=None):
        findings = scan_scalar(value, kind=kind)
        self.assertEqual(
            tuple(
                (finding.code, finding.kind, finding.severity) for finding in findings
            ),
            expected,
        )

    def test_unmasked_identifiers_by_kind_and_format(self):
        for label, kind, value in (
            ("resident hyphen", "KR_RRN", RRN),
            ("resident contiguous", "KR_RRN", RRN.replace("-", "")),
            ("account Korean label", "KR_ACCOUNT", "계좌번호: " + ACCOUNT),
            (
                "account English label",
                "KR_ACCOUNT",
                "account_num=" + ACCOUNT.replace("-", ""),
            ),
            ("payment contiguous", "PAN", PAN),
            (
                "payment spaced",
                "PAN",
                " ".join(PAN[index : index + 4] for index in range(0, 16, 4)),
            ),
            ("payment 4-6-5", "PAN", f"{AMEX[:4]}-{AMEX[4:10]}-{AMEX[10:]}"),
            ("mobile domestic", "KR_MOBILE", MOBILE),
            ("mobile international", "KR_MOBILE", "+82 10-" + MOBILE[4:]),
            ("email with punctuation", "EMAIL", f"Contact <{EMAIL}>."),
            ("email sentence dot", "EMAIL", f"Contact {EMAIL}."),
            ("email A-label", "EMAIL", "fixture@xn--bcher-kva.invalid"),
        ):
            with self.subTest(label=label):
                self.assert_findings(value, ("PII_UNMASKED", kind, "FAIL"))

    def test_ambiguous_account_stays_warning_and_real_date_is_ignored(self):
        self.assert_findings(ACCOUNT, ("PII_SUSPECTED", "KR_ACCOUNT", "WARN"))
        self.assert_findings(ACCOUNT.replace("-", ""))
        self.assert_findings("2000-02-29")
        self.assert_findings(
            "계좌번호: 2000-02-29", ("PII_UNMASKED", "KR_ACCOUNT", "FAIL")
        )
        self.assert_findings("not_account_num=" + ACCOUNT.replace("-", ""))

    def test_invalid_luhn_blocks_only_in_explicit_card_context(self):
        invalid_pan = PAN[:-1] + "3"
        self.assert_findings(invalid_pan)
        self.assert_findings(
            "카드번호: " + invalid_pan, ("PII_UNMASKED", "PAN", "FAIL")
        )

    def test_card_does_not_match_a_prefix_or_suffix_of_a_larger_grouped_number(self):
        groups = [PAN[index : index + 4] for index in range(0, len(PAN), 4)]
        extra_group = "0" * 6
        hyphenated = "-".join(groups)
        spaced = " ".join(groups)
        for label, value in (
            ("hyphen prefix", f"{hyphenated}-{extra_group}"),
            ("hyphen suffix", f"{extra_group}-{hyphenated}"),
            ("space prefix", f"{spaced} {extra_group}"),
            ("space suffix", f"{extra_group} {spaced}"),
            ("bare with hyphen prefix", f"{PAN}-{extra_group}"),
            ("bare with hyphen suffix", f"{extra_group}-{PAN}"),
            ("labeled hyphen prefix", f"카드번호: {hyphenated}-{extra_group}"),
        ):
            with self.subTest(label=label):
                self.assertFalse(
                    any(finding.kind == "PAN" for finding in scan_scalar(value)),
                    "partial card match",
                )

    def test_card_accepts_punctuation_and_separate_number_tokens(self):
        groups = [PAN[index : index + 4] for index in range(0, len(PAN), 4)]
        hyphenated = "-".join(groups)
        spaced = " ".join(groups)
        for label, value in (
            ("sentence punctuation", f"{spaced}, 500000"),
            ("spaced dash punctuation", f"{hyphenated} - 500000"),
            ("separate numeric tokens", f"2026 {hyphenated} 500000"),
        ):
            with self.subTest(label=label):
                self.assert_findings(value, ("PII_UNMASKED", "PAN", "FAIL"))

    def test_near_misses_and_value_boundaries(self):
        for label, value in (
            ("impossible date", "990230" + RRN[6:]),
            ("payment prefix of longer token", PAN + "0000"),
            ("payment contiguous Unicode neighbors", "\u0664" + PAN + "\u0664"),
            ("account prefix of longer token", "account_num: " + "0" * 21),
            ("payment pieces separated by CRLF", PAN[:8] + "\r\n" + PAN[8:]),
            ("landline", "02 0000 0000"),
            ("ordinary amount", "Order INV-042 for 24500.00"),
            ("email starts with a dot", "." + EMAIL),
            ("email has a doubled dot", EMAIL.replace("+", "..")),
            ("email label ends with a hyphen", "fixture@host-.invalid"),
            ("unsupported email integral Unicode letter", "가" + EMAIL),
        ):
            with self.subTest(label=label):
                self.assert_findings(value)

    def test_normalization_is_limited_to_explicit_character_mapping(self):
        self.assert_findings(
            "ｇａｔｅ＋ｆｉｘｔｕｒｅ＠ｃａｓｅｓ．ｉｎｖａｌｉｄ",
            ("PII_UNMASKED", "EMAIL", "FAIL"),
        )
        self.assert_findings(
            MOBILE.replace("-", "\u2011", 1).replace("-", "\u202f"),
            ("PII_UNMASKED", "KR_MOBILE", "FAIL"),
        )
        self.assert_findings(PAN[:8] + "\u200b" + PAN[8:])

    def test_classified_fields_require_exact_whole_value_mask(self):
        for kind in ("KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL"):
            with self.subTest(kind=kind):
                self.assert_findings(f"[REDACTED:{kind}]", kind=kind)
                self.assert_findings(
                    f"[REDACTED:{kind}] ", ("PII_MASK_INVALID", kind, "FAIL"), kind=kind
                )
        self.assert_findings(
            "[REDACTED:EMAIL]", ("PII_MASK_INVALID", "PAN", "FAIL"), kind="PAN"
        )
        self.assert_findings(
            "[redacted:EMAIL]", ("PII_MASK_INVALID", "EMAIL", "FAIL"), kind="EMAIL"
        )
        self.assert_findings(
            f"[REDACTED:EMAIL] {EMAIL}",
            ("PII_MASK_INVALID", "EMAIL", "FAIL"),
            ("PII_UNMASKED", "EMAIL", "FAIL"),
            kind="EMAIL",
        )

    def test_account_warning_does_not_duplicate_confirmed_matches(self):
        self.assert_findings(
            f"{MOBILE}; {MOBILE}",
            ("PII_UNMASKED", "KR_MOBILE", "FAIL"),
            ("PII_UNMASKED", "KR_MOBILE", "FAIL"),
        )
        self.assert_findings(
            "[REDACTED:EMAIL] " + EMAIL,
            ("PII_UNMASKED", "EMAIL", "FAIL"),
        )

    def test_priority_between_overlaps_preserves_separate_matches_in_source_order(self):
        # A verified email can cover a mobile, and an account label takes
        # precedence over an otherwise valid PAN. Adjacent hits must survive.
        self.assert_findings(
            f"{ACCOUNT}; {MOBILE}-00@o.invalid; bank_account={PAN}; {EMAIL}",
            ("PII_SUSPECTED", "KR_ACCOUNT", "WARN"),
            ("PII_UNMASKED", "EMAIL", "FAIL"),
            ("PII_UNMASKED", "KR_ACCOUNT", "FAIL"),
            ("PII_UNMASKED", "EMAIL", "FAIL"),
        )
        self.assert_findings(
            f"pan={PAN}@o.invalid; {RRN}\u2028{MOBILE}",
            ("PII_UNMASKED", "PAN", "FAIL"),
            ("PII_UNMASKED", "KR_RRN", "FAIL"),
            ("PII_UNMASKED", "KR_MOBILE", "FAIL"),
        )

    def test_stream_preserves_mask_failure_and_each_occurrence(self):
        value = f"{EMAIL}\r\n{MOBILE}; {ACCOUNT}; {RRN}\n{PAN}"
        stream = pii.iter_findings(value, kind="EMAIL")
        self.assertIs(iter(stream), stream)
        self.assertEqual(tuple(stream), scan_scalar(value, kind="EMAIL"))

    def test_dense_line_does_not_buffer_all_candidates(self):
        value = "x@o.invalid " * 8192
        if tracemalloc.is_tracing():
            self.skipTest("Memory tracing already active")
        tracemalloc.start()
        try:
            findings = scan_scalar(value)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(len(findings), 8192)
        self.assertTrue(all(finding.kind == "EMAIL" for finding in findings))
        # Includes the public tuple result. A list of match objects per hit
        # is much larger than the line itself.
        self.assertLess(peak, len(value) * 8)

    def test_finding_carries_no_raw_value(self):
        findings = scan_scalar(EMAIL)
        self.assertEqual(len(findings), 1)
        self.assertTrue(EMAIL not in repr(findings), "unexpected raw value in finding")

    def test_unknown_kind_cannot_enter_a_finding(self):
        with self.assertRaisesRegex(ValueError, "^Unknown PII kind$"):
            scan_scalar("sample", kind=EMAIL)
