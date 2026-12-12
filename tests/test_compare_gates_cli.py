import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from insuredatagate import cli
from tests.test_gate_demo import DEMO, PIN
from tests.test_v2_contract_integration import V2Fixture


class ComparisonCliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.demo = [
            "compare-gates",
            str(DEMO / "manifest.json"),
            str(DEMO / "manifest.json"),
            "--contract",
            str(DEMO / "contract.json"),
            "--contract-sha256",
            PIN,
        ]

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "insuredatagate", *map(str, args)],
            capture_output=True,
            encoding="utf-8",
            timeout=45,
            check=False,
        )

    def test_pass_json_is_identical_to_written_report_and_exclusive(self):
        path = self.root / "delta.json"
        result = self.invoke(*self.demo, "--report", path, "--json")
        self.assertEqual(result.returncode, 0)
        previous = path.read_bytes()
        self.assertEqual(json.loads(result.stdout), json.loads(previous))
        self.assertEqual(json.loads(previous)["rows"][0]["change"], "UNCHANGED")
        self.assertEqual(self.invoke(*self.demo, "--report", path).returncode, 2)
        self.assertEqual(path.read_bytes(), previous)

    def test_incomplete_or_export_flags_never_write_or_echo(self):
        target = self.root / "private@fixture.invalid"
        for args in (
            self.demo[:-2],
            [*self.demo, "--output", target],
            [*self.demo, "--html", target, "--report", target],
        ):
            result = self.invoke(*args)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(target.exists())
            self.assertFalse(target.name in result.stderr + result.stdout)

    def test_candidate_block_is_safe_and_actionable(self):
        marker = "secret-marker@fixture.invalid"
        one, two = self.root / "first", self.root / "second"
        one.mkdir()
        two.mkdir()
        before, after = V2Fixture(one), V2Fixture(two)
        after.source.write_text(marker, encoding="utf-8")
        after.repin()
        args = [
            "compare-gates",
            before.path,
            after.path,
            "--contract",
            before.contract_path,
            "--contract-sha256",
            before.pin,
        ]
        page = self.root / "review.html"
        result = self.invoke(*args, "--html", page)
        self.assertEqual(result.returncode, 1)
        self.assertTrue("PII_UNMASKED" in result.stdout and "NEW" in result.stdout)
        data = page.read_text(encoding="utf-8")
        for token in (
            marker,
            "<script",
            "sources[1]",
            before.pin,
            "fictional-document-window",
            str(one),
        ):
            self.assertFalse(token in result.stdout + result.stderr + data)
        self.assertTrue(
            "검사 결과 비교" in data and 'href="#change-PII_UNMASKED"' in data
        )
        self.assertTrue(
            'data-change="NEW"' in data and "마스킹되지 않은 개인정보" in data
        )
        self.assertTrue("default-src 'none'" in data)
        self.assertTrue("조치 보기</a>" in data)
        for label in ("이전", "후보"):
            self.assertTrue(f'<span class="count-label">{label} </span>' in data)
        self.assertEqual(self.invoke(*args, "--html", page).returncode, 2)
        self.assertEqual(page.read_text(encoding="utf-8"), data)

    def test_invalid_anchor_renders_only_a_hold_message_and_gate_states(self):
        target = self.root / "hold.html"
        result = self.invoke(*self.demo[:-1], "0" * 64, "--html", target, "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["comparison"], "UNAVAILABLE")
        page = target.read_text(encoding="utf-8")
        self.assertTrue("비교 보류" in page)
        self.assertTrue("별도로 확인한 해시" in page)
        self.assertFalse("발생 건수를 비교합니다" in page)
        self.assertFalse('data-change="' in page)
        self.assertFalse("0" * 64 in page)

    @unittest.skipUnless(os.name == "nt", "Windows path syntax")
    def test_unc_output_is_rejected_before_open(self):
        with (
            patch.object(cli, "_write_new") as create,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            self.assertEqual(
                cli.main([*self.demo, "--html", r"\\fixture.invalid\share\out"]), 2
            )
            create.assert_not_called()
