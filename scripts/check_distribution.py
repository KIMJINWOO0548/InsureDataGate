"""Build self-check using an already-installed setuptools; no package publication."""

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path

GATE_MODULES = (
    "change_html.py",
    "data_contract.py",
    "gate_changes.py",
    "gate_html.py",
    "pii.py",
    "report_v2.py",
    "review_v2.py",
)
GATE_DEMO = "examples/gate-demo"
GATE_FILES = (
    "README.md",
    "cases.jsonl",
    "contract.json",
    "contrast.json",
    "gold.jsonl",
    "manifest.json",
    "rules.txt",
)


def check_gate_demo(run, cli, demo, temp):
    scenarios = (
        (
            "contract",
            "ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558",
            0,
        ),
        (
            "contrast",
            "6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b",
            1,
        ),
    )
    manifest = demo / "manifest.json"
    for name, pin, expected in scenarios:
        contract = ("--contract", demo / f"{name}.json", "--contract-sha256", pin)
        args = (cli, "check", manifest, *contract)
        report = json.loads(run(*args, "--json", expected=expected).stdout)
        verdict = "BLOCK" if expected else "PASS"
        assert report["schema_version"] == "insuredatagate.report.v2"
        assert report["status"] == verdict
        assert report["checks"]["contract"]["coverage_complete"] is True
        assert report["counts"]["CONTRACT_COLUMN_ADDED"] == 1
        output = temp / f"gate-{name}.html"
        run(*args, "--html", output, expected=expected)
        page = output.read_text(encoding="utf-8")
        assert "Content-Security-Policy" in page and verdict in page
        assert "CONTRACT_COLUMN_ADDED" in page
        if expected:
            assert report["counts"]["CONTRACT_NULL_SPIKE"] == 1
            assert "CONTRACT_NULL_SPIKE" in page and "3 / 30" in page
        else:
            assert report["contract_sha256"] == pin
            assert "CONTRACT_NULL_SPIKE" not in page
            check_pii_breakdown(run, cli, manifest, contract, temp)

        comparison_path = temp / f"gate-comparison-{name}.html"
        comparison = (cli, "compare-gates", manifest, manifest, *contract)
        result = run(
            *comparison, "--json", "--html", comparison_path, expected=expected
        )
        delta = json.loads(result.stdout)
        assert delta["schema_version"] == "insuredatagate.gate-comparison.v1"
        assert delta["status"] == verdict
        assert delta["comparison"] == ("PARTIAL" if expected else "COMPLETE")
        rows = {row["code"]: row for row in delta["rows"]}
        assert rows["CONTRACT_COLUMN_ADDED"]["change"] == "UNCHANGED"
        if expected:
            assert rows["CONTRACT_NULL_SPIKE"]["change"] == "WITHHELD"
            assert rows["CONTRACT_NULL_SPIKE"]["delta"] is None
        page = comparison_path.read_text(encoding="utf-8")
        assert "Content-Security-Policy" in page and 'data-change="UNCHANGED"' in page
        assert pin not in result.stdout + result.stderr + page


def check_pii_breakdown(run, cli, manifest, contract, temp):
    root = shutil.copytree(manifest.parent, temp / "gate-pii", symlinks=True)
    source = root / "synthetic.txt"
    marker = "distribution-check@fixture.invalid"
    payload = (marker + "\n").encode("ascii") * 300
    with source.open("xb") as output:
        output.write(payload)
    candidate = root / "candidate.json"
    data = json.loads(manifest.read_bytes())
    data["sources"][0].update(
        path=source.name, sha256=hashlib.sha256(payload).hexdigest()
    )
    with candidate.open("x", encoding="utf-8") as output:
        json.dump(data, output)

    flags = (*contract, "--pii-breakdown", "--json")
    checked = run(cli, "check", candidate, *flags, expected=1)
    compared = run(cli, "compare-gates", manifest, candidate, *flags, expected=1)
    for result in (checked, compared):
        assert marker not in result.stdout + result.stderr
    report = json.loads(checked.stdout)
    assert report["status"] == "BLOCK" and len(report["events"]) == 200
    assert report["counts"] == {"PII_UNMASKED": 300, "CONTRACT_COLUMN_ADDED": 1}
    assert report["pii_counts"] == {"PII_UNMASKED": {"EMAIL": 300}}
    delta = json.loads(compared.stdout)
    assert delta["status"] == "BLOCK" and delta["comparison"] == "COMPLETE"
    row = next(item for item in delta["rows"] if item["code"] == "PII_UNMASKED")
    assert row["change"] == "NEW" and row["candidate"] == 300
    (kind,) = row["kinds"]
    assert (
        kind["kind"] == "EMAIL" and kind["change"] == "NEW" and kind["candidate"] == 300
    )


def main() -> None:
    from setuptools import build_meta

    root = Path(__file__).resolve().parents[1]
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    os.chdir(root)
    output = root / "dist"
    output.mkdir(exist_ok=True)
    sdist = output / build_meta.build_sdist(str(output))
    wheel = output / build_meta.build_wheel(str(output))
    with zipfile.ZipFile(wheel) as archive:
        wheel_names = archive.namelist()
        for name in (
            "validator.py",
            "cli.py",
            "comparison.py",
            "reporting.py",
            "guidance.py",
            "fact_review.py",
            "__main__.py",
            "__init__.py",
            *GATE_MODULES,
        ):
            assert (
                archive.read("insuredatagate/" + name)
                == (root / "src" / "insuredatagate" / name).read_bytes()
            )
        metadata = archive.read(f"insuredatagate-{version}.dist-info/METADATA")
        assert b"Requires-Dist:" not in metadata
    with tarfile.open(sdist) as archive:
        source_names = ["/".join(item.name.split("/")[1:]) for item in archive.getmembers() if item.isfile()]
        required = {f"{GATE_DEMO}/{name}" for name in GATE_FILES}
        required.update(f"src/insuredatagate/{name}" for name in GATE_MODULES)
        required.add("tests/test_gate_demo.py")
        assert required <= set(source_names)
        for member in archive.getmembers():
            path = member.name.partition("/")[2]
            if member.isfile() and path in required:
                with archive.extractfile(member) as stream:
                    assert stream.read() == (root / path).read_bytes()
    assert {"insuredatagate/validator.py", "insuredatagate/cli.py", "insuredatagate/__main__.py"} <= set(wheel_names)
    assert {"examples/insurance-demo/manifest.json", "docs/CONTRACT.md", "tests/test_cli.py", "scripts/check_distribution.py"} <= set(source_names)
    assert {"VALIDATION.md", "CHANGELOG.md", "docs/FACT_REVIEW.md",
            "docs/schemas/fact-review.v1.schema.json", "tests/test_fact_review.py"} <= set(source_names)
    for name in wheel_names + source_names:
        assert not any(part in {".git", ".venv", ".runtime", "reports", "__pycache__"} for part in name.split("/")), name
    with tempfile.TemporaryDirectory(prefix="insuredatagate-wheel-") as scratch:
        temp = Path(scratch)
        venv.EnvBuilder(with_pip=True).create(temp / "env")
        executables = temp / "env" / ("Scripts" if os.name == "nt" else "bin")
        python = executables / ("python.exe" if os.name == "nt" else "python")
        cli = executables / ("insuredatagate.exe" if os.name == "nt" else "insuredatagate")
        env = dict(os.environ, PYTHONUTF8="1")
        env.pop("PYTHONPATH", None)

        def run(*args, expected=0):
            try:
                result = subprocess.run(
                    list(map(str, args)),
                    cwd=temp,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=120,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired, UnicodeError):
                raise AssertionError("Distribution command unavailable") from None
            assert result.returncode == expected, (result.returncode, expected)
            return result

        run(python, "-m", "pip", "install", "--no-index", "--no-deps", wheel)
        assert version in run(cli, "--version").stdout
        check_gate_demo(run, cli, root / GATE_DEMO, temp)
        manifest = root / "examples" / "insurance-demo" / "manifest.json"
        report = json.loads(run(cli, "check", manifest, "--json").stdout)
        assert report["status"] == "PASS" and report["counts"]["cases"] == 6
        assert json.loads(run(python, "-m", "insuredatagate", "check", manifest, "--json").stdout) == report
        inputs = temp / "inputs.jsonl"
        run(cli, "export-inputs", manifest, "--output", inputs)
        before = inputs.read_bytes()
        rows = [json.loads(line) for line in before.splitlines()]
        assert len(rows) == 6 and all(set(row) == {"case_id", "input", "source_ids"} for row in rows)
        run(cli, "export-inputs", manifest, "--output", inputs, expected=2)
        assert inputs.read_bytes() == before
        candidate = root / "examples" / "insurance-demo-v2" / "manifest.json"
        difference = json.loads(run(cli, "compare", manifest, candidate, "--json").stdout)
        assert difference["status"] == "PASS" and difference["content_changed"] and difference["review_required"]
        review = temp / "review.html"
        run(cli, "compare", manifest, candidate, "--html", review)
        assert "Content-Security-Policy" in review.read_text(encoding="utf-8")
        assert report["dataset_id"] in review.read_text(encoding="utf-8")
        assert review.read_bytes() == (root / "docs/examples/release-review.html").read_bytes()
        validation = temp / "validation.html"
        run(cli, "check", manifest, "--html", validation)
        assert validation.read_bytes() == (root / "docs/examples/validation-review.html").read_bytes()
        review = json.loads(run(cli, "review", manifest, candidate, "--json").stdout)
        assert review["schema_version"] == "insuredatagate.review.v1"
        assert review["review"]["available"] and review["review"]["summary"]["direct_case_count"] == 1
        workspace = temp / "workspace.html"
        run(cli, "review", manifest, candidate, "--html", workspace)
        assert workspace.read_bytes() == (root / "docs/examples/review-workspace.html").read_bytes()
        assert b"case-0" in workspace.read_bytes() and b"source-0" in workspace.read_bytes()
        imported = run(python, "-c", "import insuredatagate.fact_review as f; print(f.__file__)").stdout.strip()
        assert Path(imported).is_relative_to(temp / "env"), imported
        for name in ("disclosure-demo", "disclosure-demo-v2"):
            facts_manifest = root / "examples" / name / "manifest.json"
            args = ("review-facts", facts_manifest, "--profile", "disclosure-facts.v1")
            fact_path = temp / (name + "-facts.json")
            fact_report = json.loads(run(cli, *args, "--json", "--report", fact_path).stdout)
            assert fact_report["status"] == "SUPPORTED"
            assert sum(len(case["fields"]) for case in fact_report["cases"]) == 14
            assert json.loads(fact_path.read_text(encoding="utf-8")) == fact_report
            assert json.loads(run(python, "-m", "insuredatagate", *args, "--json").stdout) == fact_report
            assert "SUPPORTED" in run(cli, *args).stdout
            before = fact_path.read_bytes()
            run(cli, *args, "--report", fact_path, expected=2)
            assert fact_path.read_bytes() == before
        run(cli, "review-facts", manifest, "--profile", "disclosure-facts.v1", expected=1)
        run(cli, "review-facts", manifest, "--profile", "unknown", expected=2)
    print(
        "PASS: wheel/sdist contents, isolated offline wheel install, entrypoints, demo, gold-free export, comparison, offline HTML, output preservation, installed disclosure fact-review API/CLI, v2 check and compare-gates PASS and BLOCK JSON/HTML"
    )


if __name__ == "__main__":
    main()
