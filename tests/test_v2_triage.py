import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from insuredatagate import cli
from insuredatagate.report_v2 import CODES, DETAIL_LIMIT, KINDS, EventCollector
from tests.test_v2_contract_integration import V2Fixture


class TriageTests(unittest.TestCase):
    def test_missing_gold_refers_to_the_actual_case_without_an_identifier(self):
        with TemporaryDirectory() as temp:
            fixture = V2Fixture(Path(temp))
            fixture.gold = fixture.gold[1:]
            fixture.save()
            report = fixture.verify()
            self.assertEqual(report["status"], "BLOCK")
            self.assertEqual(
                [
                    e["location"]
                    for e in report["events"]
                    if e["code"] == "MISSING_GOLD"
                ],
                ["cases[1]"],
            )

    def test_every_rule_and_kind_can_fit_before_filling_details(self):
        groups = sum(
            len(KINDS) if code.startswith("PII_") else 1
            for codes in CODES.values()
            for code in codes
        )
        self.assertLess(groups, DETAIL_LIMIT)

    def test_distinct_reasons_survive_a_flood_in_either_order(self):
        def collect(reverse):
            collector = EventCollector()
            items = [
                (
                    "contract",
                    "CONTRACT_NULL_REQUIRED",
                    f"cases[{i}].attributes[1]",
                    None,
                )
                for i in range(1, 251)
            ]
            items.extend(
                [
                    ("integrity", "SELF_REVIEW", "gold[1].reviewed_by", None),
                    ("pii", "PII_UNMASKED", "gold[30].expected", "EMAIL"),
                    ("pii", "PII_UNMASKED", "gold[2].expected", "EMAIL"),
                    ("pii", "PII_UNMASKED", "gold[21].expected", "PAN"),
                ]
            )
            for gate, code, location, kind in reversed(items) if reverse else items:
                collector.add(gate, code, location, kind=kind)
            return collector.report()

        report = collect(False)
        self.assertEqual(report, collect(True))
        self.assertEqual(len(report["events"]), 200)
        self.assertEqual(report["omitted_events"], 54)
        self.assertEqual(report["counts"]["PII_UNMASKED"], 3)
        self.assertEqual(
            [(e["code"], e["location"]) for e in report["events"][-3:]],
            [
                ("SELF_REVIEW", "gold[1].reviewed_by"),
                ("PII_UNMASKED", "gold[2].expected"),
                ("PII_UNMASKED", "gold[21].expected"),
            ],
        )

    def test_duplicate_locations_keep_multiplicity_and_failure_priority(self):
        collector = EventCollector()
        for _ in range(205):
            collector.add(
                "contract",
                "CONTRACT_LOW_SAMPLE",
                "candidate.gold.columns[1]",
                severity="INFO",
            )
            collector.add("pii", "PII_UNMASKED", "cases[2].input", kind="EMAIL")
        report = collector.report()
        self.assertEqual(report["omitted_events"], 210)
        self.assertEqual(report["events"][0]["code"], "CONTRACT_LOW_SAMPLE")
        self.assertEqual(
            sum(e.get("kind") == "EMAIL" for e in report["events"][1:]), 199
        )

    def test_human_cli_exposes_the_late_block_first_and_not_the_value(self):
        with TemporaryDirectory() as temp:
            fixture = V2Fixture(Path(temp))
            marker = "late-marker@fixture.invalid"
            fixture.source.write_text(
                "synthetic grouping 98-76-54-32\n" * 201 + marker + "\n",
                encoding="utf-8",
            )
            fixture.repin()
            captured = StringIO()
            with redirect_stdout(captured):
                result = cli.main(
                    [
                        "check",
                        str(fixture.path),
                        "--contract",
                        str(fixture.contract_path),
                        "--contract-sha256",
                        fixture.pin,
                    ]
                )
            self.assertEqual(result, 1)
            output = captured.getvalue()
            self.assertFalse(marker in output)
            self.assertTrue("2 omitted" in output)
            self.assertIn("sources[1].lines[202]", output)
            self.assertLess(output.index("PII_UNMASKED"), output.index("PII_SUSPECTED"))
            self.assertIn("PII_SUSPECTED (201)", output)
