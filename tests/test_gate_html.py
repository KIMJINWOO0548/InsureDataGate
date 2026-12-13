import unittest
from copy import deepcopy
from html import unescape

from insuredatagate.report_v2 import CODES, EventCollector
from insuredatagate.reporting import render_html


class GateHTMLTests(unittest.TestCase):
    def test_rule_navigation_has_named_destinations_and_local_severity(self):
        events = EventCollector()
        events.add("pii", "PII_UNMASKED", "cases[1].input", kind="EMAIL")
        page = render_html(events.report())
        self.assertTrue('aria-labelledby="title-PII_UNMASKED"' in page)
        self.assertTrue('id="title-PII_UNMASKED"' in page)
        article = page.split("<article ", 1)[1].split("</article>", 1)[0]
        self.assertTrue(">차단</" in article)

    def test_unknown_schema_cannot_fall_through_to_metadata_rendering(self):
        marker = "untrusted@fixture.invalid"
        for schema in ("not-a-report", "insuredatagate.report.v1", None):
            report = EventCollector().report()
            report.update(schema_version=schema, dataset_id=marker)
            page = render_html(report)
            self.assertFalse(marker in unescape(page))
            self.assertTrue("보고서 검증 실패" in page)

    def test_zero_nulls_cannot_exceed_a_cap(self):
        events = EventCollector()
        events.add(
            "contract",
            "CONTRACT_NULL_CAP",
            "candidate.cases.columns[1]",
            metrics={
                "baseline_nulls": 0,
                "baseline_rows": 1,
                "candidate_nulls": 0,
                "candidate_rows": 1,
            },
        )
        self.assertTrue("보고서 검증 실패" in render_html(events.report()))

    def test_first_action_precedes_unchecked_coverage(self):
        events = EventCollector()
        events.incomplete("contract", "checks.contract")
        events.add("contract", "CONTRACT_PIN_MISMATCH", "contract")
        page = render_html(events.report())
        self.assertLess(
            page.index("CONTRACT_PIN_MISMATCH"), page.index("CHECK_NOT_RUN")
        )
        self.assertTrue(
            'href="#rule-CONTRACT_PIN_MISMATCH"' in page.split("</header>")[0]
        )

    def test_legacy_missing_gold_only_accepts_the_known_coordinate(self):
        for code in ("MISSING_GOLD", "INVALID_JSON"):
            events = EventCollector()
            events.add("integrity", code, "gold")
            page = render_html(events.report())
            self.assertEqual("보고서 검증 실패" in page, code != "MISSING_GOLD")

    def test_inconsistent_spike_suppresses_unverified_totals_and_graph(self):
        for rows, nulls in ((10, 5), (100, 9)):
            events = EventCollector()
            events.add(
                "contract",
                "CONTRACT_NULL_SPIKE",
                "candidate.cases.columns[1]",
                metrics={
                    "baseline_rows": 100,
                    "baseline_nulls": 0,
                    "candidate_rows": rows,
                    "candidate_nulls": nulls,
                },
            )
            page = render_html(events.report())
            self.assertTrue("보고서 검증 실패" in page)
            self.assertFalse("<meter" in page or "전체 1건" in page)

    def test_clean_pass_does_not_report_zero_omissions_as_findings(self):
        page = render_html(EventCollector().report())
        self.assertFalse("위치 0건 생략" in page)
        self.assertTrue("검사 항목 이상 없음" in page)

    def test_review_is_navigable_and_shows_metric_evidence(self):
        events = EventCollector()
        events.add(
            "contract",
            "CONTRACT_COLUMN_ADDED",
            "candidate.cases.columns[2]",
            severity="INFO",
        )
        events.add(
            "contract",
            "CONTRACT_NULL_SPIKE",
            "candidate.cases.columns[1]",
            metrics={
                "baseline_nulls": 3,
                "baseline_rows": 30,
                "candidate_nulls": 8,
                "candidate_rows": 40,
            },
        )
        page = render_html(events.report())
        self.assertTrue('<html lang="ko">' in page)
        for key in ("CONTRACT_NULL_SPIKE", "CONTRACT_COLUMN_ADDED"):
            self.assertTrue(f'href="#rule-{key}"' in page)
            self.assertEqual(page.count(f'id="rule-{key}"'), 1)
        self.assertLess(
            page.index("CONTRACT_NULL_SPIKE"), page.index("CONTRACT_COLUMN_ADDED")
        )
        for text in ("3 / 30", "8 / 40", "+10.00%p", "검사 범위", "조치"):
            self.assertTrue(text in page, text)
        self.assertTrue("default-src 'none'" in page)
        self.assertFalse(
            any(
                tag in page
                for tag in ("<script", "<iframe", "https://", "src=", "<form")
            )
        )

    def test_archive_with_only_warning_details_still_explains_failure(self):
        events = EventCollector()
        for row in range(200):
            events.add(
                "pii",
                "PII_SUSPECTED",
                f"cases[{row + 1}].input",
                kind="KR_ACCOUNT",
                severity="WARN",
            )
        old_report = events.report()
        old_report.update(status="BLOCK", omitted_events=1)
        old_report["counts"]["PII_UNMASKED"] = 1
        old_report["checks"]["pii"]["status"] = "FAIL"
        page = render_html(old_report)
        self.assertTrue("마스킹되지 않은 개인정보" in page)
        self.assertTrue("위치 1건 생략" in page)
        self.assertTrue("<details>" in page)
        self.assertTrue("표시할 위치가 없습니다" in page)
        self.assertFalse("보고서 검증 실패" in page)
        self.assertLess(page.index("PII_UNMASKED"), page.index("PII_SUSPECTED"))

    def test_contradictory_pass_is_closed_and_uses_no_untrusted_text(self):
        marker = "do-not-render@fixture.invalid"
        clean = EventCollector().report("a" * 64, "b" * 64)
        page = render_html(clean)
        self.assertTrue(
            "<strong>PASS</strong>" in page and "세 검사를 모두 통과" in page
        )
        self.assertFalse("a" * 64 in page)
        hidden = EventCollector()
        hidden.add("pii", "PII_UNMASKED", "cases[3].input", kind="EMAIL")
        fail = hidden.report()["events"]
        for changes in (
            {"events": fail},
            {"counts": {"PII_UNMASKED": 1}, "events": fail},
            {"counts": {"PII_SUSPECTED": True}},
            {"omitted_events": -1},
            {"counts": {marker: 1}},
            {"policy_version": marker},
            {"events": [dict(fail[0], location=marker, summary=marker)]},
            {"manifest_sha256": None},
            {"events": ["invalid"]},
            {"events": fail * 201},
        ):
            with self.subTest(fields=list(changes)):
                page = render_html({**deepcopy(clean), **changes})
                self.assertTrue(
                    "<strong>BLOCK</strong>" in page and "보고서 검증 실패" in page
                )
                self.assertFalse(marker in unescape(page))

    def test_invalid_numbers_cannot_create_false_evidence(self):
        events = EventCollector()
        events.add(
            "contract",
            "CONTRACT_NULL_CAP",
            "candidate.gold.columns[2]",
            metrics={
                "baseline_nulls": 2,
                "baseline_rows": 30,
                "candidate_nulls": 5,
                "candidate_rows": 30,
            },
        )
        report = events.report()
        for field, value in (
            ("candidate_rows", 0),
            ("baseline_nulls", -1),
            ("candidate_nulls", 31),
            ("baseline_rows", True),
            ("baseline_rows", 10001),
            ("candidate_rows", "marker@fixture.invalid"),
        ):
            bad = deepcopy(report)
            bad["events"][0]["metrics"][field] = value
            page = render_html(bad)
            self.assertTrue("보고서 검증 실패" in page)
            self.assertFalse("marker@fixture.invalid" in unescape(page))
            self.assertFalse("<meter" in page)

    def test_every_public_rule_has_guidance(self):
        from insuredatagate.review_v2 import GUIDANCE

        self.assertEqual(set(GUIDANCE), set.union(*CODES.values()))
        for title, action in GUIDANCE.values():
            self.assertGreater(len(title), 3)
            self.assertGreater(len(action), 10)
