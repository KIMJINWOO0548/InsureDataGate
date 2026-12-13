import unittest
from html import unescape
from xml.etree import ElementTree

from insuredatagate.report_v2 import EventCollector
from insuredatagate.reporting import render_html


def article(page, code):
    return page.partition(f'id="rule-{code}"')[2].partition("</article>")[0]


class GatePIIHTMLTests(unittest.TestCase):
    def counts(self, markup):
        self.assertTrue("<table" in markup, "Missing PII breakdown")
        table = ElementTree.fromstring(
            "<table" + markup.split("<table", 1)[1].split("</table>", 1)[0] + "</table>"
        )
        self.assertTrue(table.findtext("caption"))
        self.assertEqual(len(table.findall("thead/tr/th[@scope='col']")), 4)
        return {
            row.findtext("th[@scope='row']"): [
                int(cell.text.replace(",", "")) for cell in row.findall("td")
            ]
            for row in table.findall("tbody/tr")
        }

    def test_complete_counts_do_not_come_from_retained_locations(self):
        events = EventCollector()
        for row in range(1, 301):
            events.add("pii", "PII_UNMASKED", f"cases[{row}].input", kind="EMAIL")
        events.add("pii", "PII_UNMASKED", "gold[4].expected", kind="KR_MOBILE")
        events.add(
            "pii", "PII_SUSPECTED", "cases[4].input", severity="WARN", kind="KR_ACCOUNT"
        )
        report = events.report()
        report["pii_counts"] = {
            "PII_UNMASKED": {"KR_MOBILE": 1, "EMAIL": 300},
            "PII_SUSPECTED": {"KR_ACCOUNT": 1},
        }
        page = render_html(report)
        unmasked = article(page, "PII_UNMASKED")
        self.assertEqual(
            self.counts(unmasked),
            {"이메일": [300, 198, 102], "휴대전화번호": [1, 1, 0]},
        )
        self.assertEqual(
            self.counts(article(page, "PII_SUSPECTED")), {"계좌번호": [1, 1, 0]}
        )
        self.assertEqual(unmasked.count("<details"), 2)
        self.assertEqual(unmasked.count("gold[4].expected"), 1)
        self.assertEqual(unmasked.count("[REDACTED:EMAIL]"), 198)
        self.assertFalse("cases[199].input" in page)
        report["pii_counts"]["PII_UNMASKED"] = {"EMAIL": 300, "KR_MOBILE": 1}
        self.assertTrue(render_html(report) == page)

    def test_counts_are_limited_to_observed_scope_when_scan_is_incomplete(self):
        events = EventCollector()
        events.add("pii", "PII_MASK_INVALID", "cases[1].input", kind="KR_RRN")
        events.add("pii", "PII_MASK_INVALID", "cases[1].input", kind="PAN")
        events.incomplete("pii", "checks.pii")
        report = events.report()
        report["pii_counts"] = {"PII_MASK_INVALID": {"PAN": 1, "KR_RRN": 1}}
        section = article(render_html(report), "PII_MASK_INVALID")
        self.assertEqual(
            self.counts(section), {"주민등록번호": [1, 1, 0], "카드번호": [1, 1, 0]}
        )
        self.assertTrue("검사한 범위" in section)
        self.assertFalse("전체" in section)

    def test_legacy_reports_do_not_imply_totals_by_kind(self):
        events = EventCollector()
        events.add("pii", "PII_UNMASKED", "gold[1].expected", kind="EMAIL")
        report = events.report()
        report.pop("pii_counts", None)
        page = render_html(report)
        self.assertFalse("<table" in page or "보고서 검증 실패" in page)
        self.assertTrue("gold[1].expected" in page and "[REDACTED:EMAIL]" in page)

    def test_unverified_breakdowns_never_reach_the_page(self):
        events = EventCollector()
        events.add("pii", "PII_UNMASKED", "gold[1].expected", kind="EMAIL")
        marker = "private@fixture.invalid"
        for kinds in ({marker: 1}, {"EMAIL": True}, {"EMAIL": 4}):
            report = events.report()
            report["pii_counts"] = {"PII_UNMASKED": kinds}
            page = render_html(report)
            self.assertTrue("보고서 검증 실패" in page)
            self.assertFalse(marker in unescape(page) or "<table" in page)
