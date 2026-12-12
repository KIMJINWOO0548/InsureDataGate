"""Hand-labeled synthetic controls for policy v1, not estimates on real data."""

import unittest
from collections import Counter

from insuredatagate import pii

# Future-date placeholders, all-zero number groups and reserved .invalid labels.
# Payment controls use Stripe's public test cards (https://docs.stripe.com/testing).
RRN = "960229-" + "3" + "0" * 6
ACCOUNT = "00-0000-00"
PAN = "4242" * 4
AMEX = "378282" + "246310005"
MOBILE = "010-" + "0000-" + "0000"
EMAIL = "test+unit@audit.invalid"

# Expected labels are fixed here, independent of the production recognizers.
POSITIVES = {
    "KR_RRN": (
        RRN,
        RRN.replace("-", ""),
        RRN.replace("-", "\u2011"),
        RRN.replace("-", "\u2212"),
        RRN.replace("-", "\uff0d"),
        "생년월일 확인 (" + RRN + ")",
        "９６０２２９－４" + "０" * 6,
        "991231-4" + "0" * 6,
    ),
    "KR_ACCOUNT": (
        "계좌번호: " + ACCOUNT,
        "계좌번호＝" + "０" * 8,
        "account_no=" + "0" * 20,
        "ACCOUNT_NUM: " + "0" * 9,
        "bank_account =" + ACCOUNT,
        "account_no:\u00a0" + ACCOUNT.replace("-", "\u2010"),
        "계좌번호: 2000-02-29",
        "bank_account=" + PAN,
    ),
    "PAN": (
        PAN,
        AMEX,
        "4242 4242 4242 4242",
        "4242-4242-4242-4242",
        "４２４２\u3000" * 3 + "４２４２",
        "\u202f".join((AMEX[:4], AMEX[4:10], AMEX[10:])),
        "카드번호: " + PAN[:-1] + "3",
        "CARD_NUMBER＝" + PAN[:-1] + "3",
    ),
    "KR_MOBILE": (
        MOBILE,
        MOBILE.replace("-", ""),
        MOBILE.replace("-", " "),
        MOBILE.replace("-", "\u2010"),
        MOBILE.replace("-", "\u202f"),
        "＋８２ １０－" + "０" * 8,
        "+82 10 " + "0000 0000",
        "+82-10-" + "0000-0000",
    ),
    "EMAIL": (
        EMAIL,
        "test.one@audit.invalid.",
        "문의 <" + EMAIL + ">",
        "unit@xn--bcher-kva.invalid",
        "ｕｎｉｔ＠ａｕｄｉｔ．ｉｎｖａｌｉｄ",
        "test_name@demo-box.audit.invalid",
        "[REDACTED:EMAIL] " + EMAIL,
        MOBILE + "@audit.invalid",
    ),
}

# No raw, mask or warning finding. Includes unsupported representations.
NEUTRALS = {
    "KR_RRN": (
        "990229" + RRN[6:],
        "961332" + RRN[6:],
        "960000" + RRN[6:],
        RRN.replace("-3", "-5"),
        RRN.replace("-", " "),
        "0" + RRN,
        RRN + "\u0660",
        RRN.replace("-", "\n"),
    ),
    "KR_ACCOUNT": (
        "2000-02-29",
        "2024-04-30",
        "amount: 20000000",
        "invoice-000042",
        "account_no=" + "0" * 7,
        "account_no=" + "0" * 21,
        "not_bank_account=" + "0" * 8,
        "account_num=0000\r\n0000",
    ),
    "PAN": (
        PAN[:-1] + "3",
        PAN + "0000",
        "0000" + PAN,
        "\u0664" + PAN,
        PAN[:8] + "\r\n" + PAN[8:],
        PAN[:8] + "\u200b" + PAN[8:],
        "카드번호: " + "0" * 12,
        "4242 4242 4242 4242 000000",
    ),
    "KR_MOBILE": (
        "02 0000 0000",
        "011 0000 0000",
        "+81 10 0000 0000",
        "010 0000 000",
        "010 0000 00000",
        "010 0000\n0000",
        "0010 0000 0000",
        "010 0000 0000\u0660",
    ),
    "EMAIL": (
        "." + EMAIL,
        "a..b@audit.invalid",
        "가" + EMAIL,
        EMAIL + "한",
        "a@-audit.invalid",
        "a@audit-.invalid",
        '"a b"@audit.invalid',
        "a@localhost",
    ),
}


def _controls():
    for kind, positives in POSITIVES.items():
        raw = ("PII_UNMASKED", kind, "FAIL")
        invalid = ("PII_MASK_INVALID", kind, "FAIL")
        for value in positives:
            yield value, None, (raw,)
        for value in NEUTRALS[kind]:
            yield value, None, ()
        mask = f"[REDACTED:{kind}]"
        yield mask, kind, ()
        for other in POSITIVES:
            if other != kind:
                yield f"[REDACTED:{other}]", kind, (invalid,)
        for value in (mask.lower(), mask + " ", "***"):
            yield value, kind, (invalid,)
        yield positives[0], kind, (raw, invalid)
        yield positives[0] + "; " + positives[0], None, (raw, raw)
    for value in (ACCOUNT, "00-00-00-00", "2000-02-30"):
        yield value, None, (("PII_SUSPECTED", "KR_ACCOUNT", "WARN"),)


def _score(scan):
    """Count exact (rule, type, severity) hits per cell, including multiplicity."""
    tp, fp, fn = Counter(), Counter(), Counter()
    failures = []
    for index, (value, kind, labels) in enumerate(_controls(), 1):
        expected = Counter(labels)
        observed = Counter((f.code, f.kind, f.severity) for f in scan(value, kind=kind))
        tp.update(expected & observed)
        fp.update(observed - expected)
        fn.update(expected - observed)
        if observed != expected:
            failures.append(index)
    return tp, fp, fn, failures


class PiiQualityTests(unittest.TestCase):
    def test_control_coverage(self):
        controls = list(_controls())
        self.assertEqual(len(controls), 133)
        self.assertEqual(len({(value, kind) for value, kind, _ in controls}), 133)
        self.assertEqual(sum(not labels for _, _, labels in controls), 45)
        for kind in POSITIVES:
            self.assertEqual(len(NEUTRALS[kind]), 8)

    def test_independent_policy_labels_and_multiplicity(self):
        tp, fp, fn, failures = _score(pii.iter_findings)
        # Only ordinal positions and totals may appear in failure diagnostics.
        if failures:
            self.fail(f"Controls {failures[:10]}, FP={fp.total()}, FN={fn.total()}")
        for kind in POSITIVES:
            self.assertEqual(tp["PII_UNMASKED", kind, "FAIL"], 11)
            self.assertEqual(tp["PII_MASK_INVALID", kind, "FAIL"], 8)
        self.assertEqual(tp["PII_SUSPECTED", "KR_ACCOUNT", "WARN"], 3)
