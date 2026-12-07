import unittest

from insuredatagate.data_contract import (
    ContractError,
    JsonNumber,
    check_contract,
    parse_columns,
    parse_contract,
    pii_kind_for_column,
)
from insuredatagate.report_v2 import EventCollector


def column(value_type="string", *, nullable=True, pii_kind=None):
    return {"type": value_type, "nullable": nullable, "pii_kind": pii_kind}


def baseline_column(*, null_count=0, max_null_bps=10000, **kwargs):
    return {**column(**kwargs), "null_count": null_count, "max_null_bps": max_null_bps}


def baseline_doc(columns, *, row_count=30):
    return {
        "schema_version": "insuredatagate.contract.v1",
        "policy_version": "insuredatagate.policy.v1",
        "dataset_id": "fictional-risk-demo",
        "baseline_release_version": "0.1.0",
        "tables": {
            "cases": {"row_count": row_count, "columns": columns},
            "gold": {"row_count": row_count, "columns": {}},
        },
    }


def inspect(baseline, columns, cases):
    events = EventCollector()
    rows = {
        "cases": None if cases is None else list(enumerate(cases, start=1)),
        "gold": [(1, {"attributes": {}})],
    }
    complete = check_contract(
        baseline, parse_columns({"cases": columns, "gold": {}}), rows, events=events
    )
    return complete, events.report()


class DataContractTests(unittest.TestCase):
    def test_declared_changes_and_nullable_addition(self):
        baseline = parse_contract(
            baseline_doc(
                {
                    "c_removed": baseline_column(),
                    "b_changed": baseline_column(value_type="integer"),
                    "a_kept": baseline_column(),
                }
            )
        )
        complete, report = inspect(
            baseline,
            {
                "d_added": column(),
                "a_kept": column(),
                "b_changed": column("number"),
                "e_required": column(nullable=False),
            },
            [
                {
                    "attributes": {
                        "a_kept": "A",
                        "b_changed": 2,
                        "d_added": None,
                        "e_required": "E",
                    }
                }
            ],
        )

        self.assertTrue(complete)
        self.assertEqual(report["status"], "BLOCK")
        changes = {
            event["code"]: (event["severity"], event["location"])
            for event in report["events"]
            if event["code"].startswith(("CONTRACT_COLUMN_", "CONTRACT_REQUIRED_"))
        }
        self.assertEqual(
            changes,
            {
                "CONTRACT_COLUMN_ADDED": ("INFO", "candidate.cases.columns[3]"),
                "CONTRACT_COLUMN_CHANGED": ("FAIL", "candidate.cases.columns[2]"),
                "CONTRACT_COLUMN_REMOVED": ("FAIL", "baseline.cases.columns[3]"),
                "CONTRACT_REQUIRED_ADDED": ("FAIL", "candidate.cases.columns[4]"),
            },
        )

    def test_reordered_declarations_and_nullable_addition_allow_pass(self):
        baseline = parse_contract(
            baseline_doc(
                {
                    "first": baseline_column(),
                    "second": baseline_column(),
                }
            )
        )
        complete, report = inspect(
            baseline,
            {
                "third": column(),
                "second": column(),
                "first": column(),
            },
            [{"attributes": {"second": None, "third": "new", "first": "old"}}] * 30,
        )

        self.assertTrue(complete)
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(
            report["counts"], {"CONTRACT_COLUMN_ADDED": 1, "CONTRACT_NULL_SPIKE": 1}
        )

        complete, report = inspect(
            baseline,
            {
                "third": column(),
                "second": column(),
                "first": column(),
            },
            [{"attributes": {"second": "kept", "third": None, "first": "old"}}] * 30,
        )

        self.assertTrue(complete)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["counts"], {"CONTRACT_COLUMN_ADDED": 1})

    def test_null_rate_boundaries_and_small_tables(self):
        def check(baseline_rows, baseline_nulls, candidate_rows, candidate_nulls, cap):
            baseline = parse_contract(
                baseline_doc(
                    {
                        "risk_band": baseline_column(
                            null_count=baseline_nulls, max_null_bps=cap
                        ),
                    },
                    row_count=baseline_rows,
                )
            )
            rows = [{"attributes": {"risk_band": None}}] * candidate_nulls
            rows += [{"attributes": {"risk_band": "kept"}}] * (
                candidate_rows - candidate_nulls
            )
            return inspect(baseline, {"risk_band": column()}, rows)

        for sample, expected in (
            ((1000, 100, 1000, 199, 10000), {}),
            ((1000, 100, 1000, 200, 10000), {"CONTRACT_NULL_SPIKE": 1}),
            ((1000, 100, 1000, 201, 10000), {"CONTRACT_NULL_SPIKE": 1}),
            ((30, 3, 40, 8, 2000), {"CONTRACT_NULL_SPIKE": 1}),
            ((30, 3, 40, 8, 1999), {"CONTRACT_NULL_CAP": 1, "CONTRACT_NULL_SPIKE": 1}),
            ((29, 0, 30, 3, 10000), {"CONTRACT_LOW_SAMPLE": 1}),
            ((30, 0, 29, 3, 10000), {"CONTRACT_LOW_SAMPLE": 1}),
            ((30, 0, 30, 3, 10000), {"CONTRACT_NULL_SPIKE": 1}),
            ((10, 1, 10, 1, 1000), {"CONTRACT_LOW_SAMPLE": 1}),
            ((10, 1, 10, 2, 1000), {"CONTRACT_LOW_SAMPLE": 1, "CONTRACT_NULL_CAP": 1}),
        ):
            with self.subTest(sample=sample):
                complete, report = check(*sample)
                self.assertTrue(complete)
                self.assertEqual(report["counts"], expected)
                drift_events = [
                    event
                    for event in report["events"]
                    if event["code"] in {"CONTRACT_NULL_CAP", "CONTRACT_NULL_SPIKE"}
                ]
                for event in drift_events:
                    self.assertEqual(
                        event["metrics"],
                        {
                            "baseline_rows": sample[0],
                            "baseline_nulls": sample[1],
                            "candidate_rows": sample[2],
                            "candidate_nulls": sample[3],
                        },
                    )

    def test_invalid_values_and_incomplete_profile(self):
        baseline = parse_contract(
            baseline_doc(
                {
                    "amount": baseline_column(
                        value_type="integer", nullable=False, max_null_bps=0
                    ),
                }
            )
        )
        columns = {"amount": column("integer", nullable=False)}
        cases = [
            {"attributes": {"amount": False}},
            {"attributes": {"amount": "1"}},
            {"attributes": {"amount": JsonNumber("1.0", integer=False)}},
            {"attributes": {"amount": JsonNumber("1e0", integer=False)}},
            {"attributes": {"amount": None}},
            {"attributes": {}},
            {"attributes": {"amount": 1, "unknown_key": "dummy"}},
            {"attributes": {"amount": JsonNumber("1", integer=True)}},
        ]
        complete, report = inspect(baseline, columns, cases)
        self.assertFalse(complete)
        self.assertEqual(
            report["checks"]["contract"], {"status": "FAIL", "coverage_complete": False}
        )
        self.assertEqual(
            report["counts"],
            {
                "CONTRACT_VALUE_TYPE": 4,
                "CONTRACT_NULL_REQUIRED": 1,
                "CONTRACT_ROW_SHAPE": 2,
                "CHECK_NOT_RUN": 1,
            },
        )
        row_shape = [
            event["location"]
            for event in report["events"]
            if event["code"] == "CONTRACT_ROW_SHAPE"
        ]
        self.assertEqual(row_shape, ["cases[6].attributes[1]", "cases[7].keys[2]"])

    def test_json_null_is_distinct_from_other_scalar_values(self):
        baseline = parse_contract(
            baseline_doc(
                {
                    "label": baseline_column(max_null_bps=0),
                    "value": baseline_column(value_type="number", max_null_bps=0),
                    "active": baseline_column(value_type="boolean", max_null_bps=0),
                },
                row_count=3,
            )
        )
        columns = {
            "label": column(),
            "value": column("number"),
            "active": column("boolean"),
        }
        cases = [
            {"attributes": {"label": "", "value": 0, "active": False}},
            {
                "attributes": {
                    "label": "",
                    "value": JsonNumber("1.0", integer=False),
                    "active": False,
                }
            },
            {
                "attributes": {
                    "label": "",
                    "value": JsonNumber("1e0", integer=False),
                    "active": False,
                }
            },
        ]
        complete, report = inspect(baseline, columns, cases)

        self.assertTrue(complete)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["counts"], {"CONTRACT_LOW_SAMPLE": 3})

    def test_more_attributes_than_the_column_max_reports_the_row(self):
        baseline = parse_contract(baseline_doc({}))
        columns = {f"column_{index:02}": column() for index in range(64)}
        attributes = dict.fromkeys(columns)
        attributes["unexpected"] = None

        complete, report = inspect(baseline, columns, [{"attributes": attributes}])

        self.assertFalse(complete)
        self.assertEqual(
            [
                event["location"]
                for event in report["events"]
                if event["code"] == "CONTRACT_ROW_SHAPE"
            ],
            ["cases[1].attributes"],
        )

    def test_empty_or_unavailable_rows_never_supply_a_null_rate(self):
        baseline = parse_contract(baseline_doc({"old": baseline_column()}))
        for cases in ([], None):
            with self.subTest(available=cases is not None):
                complete, report = inspect(baseline, {"new": column()}, cases)

                self.assertFalse(complete)
                self.assertEqual(
                    report["counts"],
                    {
                        "CHECK_NOT_RUN": 1,
                        "CONTRACT_COLUMN_ADDED": 1,
                        "CONTRACT_COLUMN_REMOVED": 1,
                    },
                )

    def test_malformed_baseline_is_rejected(self):
        for bad_column in (
            {**baseline_column(), "extra": 1},
            baseline_column(null_count=True),
            baseline_column(null_count=31),
            baseline_column(null_count=3, max_null_bps=999),
            baseline_column(max_null_bps=10001),
            baseline_column(nullable=False),
        ):
            with (
                self.subTest(fields=tuple(bad_column)),
                self.assertRaises(ContractError),
            ):
                parse_contract(baseline_doc({"risk_band": bad_column}))

        invalid_versions = {
            "schema_version": "wrong",
            "policy_version": "wrong",
            "dataset_id": "not valid",
        }
        for field, value in invalid_versions.items():
            with self.subTest(field=field), self.assertRaises(ContractError):
                parse_contract({**baseline_doc({}), field: value})

        mismatched = baseline_doc({})
        mismatched["tables"]["gold"]["row_count"] = 29
        with self.assertRaises(ContractError):
            parse_contract(mismatched)
        for count in (0, True, 10001):
            with self.subTest(count=count), self.assertRaises(ContractError):
                parse_contract(baseline_doc({}, row_count=count))

    def test_reserved_keys_and_mismatched_pii_kinds_are_rejected(self):
        for name, spec in (
            ("case_id", column()),
            ("attributes", column()),
            ("not-valid", column()),
            ("email", column()),
            ("email", column(pii_kind="PAN")),
            ("email", column("integer", pii_kind="EMAIL")),
            ("valid_name", {**column(), "nullable": 1}),
        ):
            with self.subTest(name=name), self.assertRaises(ContractError):
                parse_columns({"cases": {name: spec}, "gold": {}})

        parsed = parse_columns(
            {"cases": {"email": column(pii_kind="EMAIL")}, "gold": {}}
        )
        self.assertEqual(parsed["cases"]["email"].pii_kind, "EMAIL")
        self.assertEqual(pii_kind_for_column("email", None), "EMAIL")
        self.assertEqual(pii_kind_for_column("email", "PAN"), "EMAIL")
        self.assertIsNone(pii_kind_for_column("order_number", None))


if __name__ == "__main__":
    unittest.main()
