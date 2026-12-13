"""Exercise v2 offline gate reports in installed Chrome or CI Chromium."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from check_report_browser import ROOT, keyboard_activate, require

sys.path.insert(0, str(ROOT))
FITS = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"


def comparison_pages(temp):
    from tests.test_v2_contract_integration import V2Fixture

    for side in ("base", "candidate"):
        (temp / side).mkdir()
    base, candidate = V2Fixture(temp / "base"), V2Fixture(temp / "candidate")
    marker = "browser-comparison@example.invalid"
    mobile = "010-" + "0000-" + "0000"
    private = [
        marker,
        mobile,
        mobile.replace("-", ""),
        *(row["input"] for row in base.cases),
        *(row["expected"] for row in base.gold),
    ]
    base.source.write_text(marker, encoding="utf-8")
    base.save()
    candidate.gold[0]["reviewed_by"] = candidate.cases[0]["created_by"]
    candidate.manifest["version"] = "next"
    candidate.save()
    require(base.verify()["counts"] == {"PII_UNMASKED": 1}, "Unexpected base gate")
    require(
        candidate.verify()["counts"] == {"SELF_REVIEW": 1}, "Unexpected candidate gate"
    )

    for name, pin in (
        ("turnover", base.pin),
        ("invalid-pin", "0" * 64),
        ("pii-turnover", base.pin),
    ):
        if name == "pii-turnover":
            candidate.gold[0]["reviewed_by"] = base.gold[0]["reviewed_by"]
            for fixture, value in ((base, marker), (candidate, mobile)):
                fixture.source.write_text((value + "\n") * 300, encoding="utf-8")
                fixture.save()
                require(
                    fixture.verify()["counts"] == {"PII_UNMASKED": 300},
                    "Unexpected comparison type totals",
                )
        path = temp / f"{name}.html"
        run = subprocess.run(
            [
                sys.executable,
                "-m",
                "insuredatagate",
                "compare-gates",
                base.path,
                candidate.path,
                "--contract",
                base.contract_path,
                "--contract-sha256",
                pin,
                "--html",
                path,
            ],
            env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=90,
        )
        require(
            run.returncode == 1 and path.is_file(), f"{name} CLI must write BLOCK HTML"
        )
        require(
            all(
                value.encode() not in body
                for body in (run.stdout, run.stderr, path.read_bytes())
                for value in private
            ),
            "Comparison exposed source text",
        )
        yield name, None, path


def reports():
    from insuredatagate.report_v2 import EventCollector
    from insuredatagate.validator import verify

    demo = ROOT / "examples/gate-demo"
    for name, pin, verdict in (
        (
            "contract",
            "ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558",
            "PASS",
        ),
        (
            "contrast",
            "6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b",
            "BLOCK",
        ),
    ):
        report = verify(
            demo / "manifest.json",
            contract_path=demo / f"{name}.json",
            expected_contract_sha256=pin,
        )
        require(report["status"] == verdict, f"Unexpected demo verdict for {name}")
        yield name, report

    events = EventCollector()
    yield "clean", events.report("a" * 64, "b" * 64)
    for row in range(1, 202):
        events.add(
            "pii",
            "PII_SUSPECTED",
            f"cases[{row}].input",
            severity="WARN",
            kind="KR_ACCOUNT",
        )
    events.add("pii", "PII_UNMASKED", "gold[1].expected", kind="EMAIL")
    legacy = events.report()
    legacy.pop("pii_counts", None)
    yield "noisy", legacy

    kinds = EventCollector()
    for row in range(1, 301):
        kinds.add("pii", "PII_UNMASKED", f"cases[{row}].input", kind="EMAIL")
    for row, kind in enumerate(("PAN", "KR_RRN", "KR_MOBILE", "KR_ACCOUNT"), 1):
        kinds.add("pii", "PII_UNMASKED", f"gold[{row}].expected", kind=kind)
    yield "pii-kinds", kinds.report(include_pii_counts=True)


def check_kinds(page, selector):
    article = page.locator(selector)
    require(
        article.locator("tbody tr").count() == 5
        and article.locator("tbody tr").first.locator("td").all_inner_texts()
        == ["300", "196", "104"],
        "Incorrect PII count breakdown",
    )
    for kind, location in (
        ("EMAIL", "cases[196].input"),
        ("KR_MOBILE", "gold[3].expected"),
    ):
        group = f'{selector} details[data-kind="{kind}"]'
        details = page.locator(group)
        require(
            details.count() == 1 and not details.evaluate("el => el.open"),
            "Expected collapsed type",
        )
        keyboard_activate(page, group + " > summary")
        require(
            details.evaluate("el => el.open")
            and location in details.inner_text()
            and article.locator("details[open]").count() == 1,
            "Wrong PII locations expanded",
        )
        require(page.evaluate(FITS), "Expanded type overflow")
        if kind == "EMAIL":
            page.keyboard.press("Enter")
            require(not details.evaluate("el => el.open"), "Could not collapse type")


def check_comparison(page, name):
    held = name == "invalid-pin"
    title = "비교 보류" if held else "검사 결과 비교"
    require(
        page.locator("header h1").all_inner_texts() == [title], "Wrong comparison title"
    )
    if held:
        require(
            not page.locator("[data-change]").count(), "Invalid pin produced changes"
        )
        return

    mix = name == "pii-turnover"
    target = "#change-PII_UNMASKED" if mix else "#change-SELF_REVIEW"
    if mix:
        require(
            page.locator(f'details{target}[data-change="MIX_CHANGED"][open]').count()
            == 1,
            "Equal PII totals concealed a change of type",
        )
        table = page.locator(f'{target} table[aria-label="개인정보 유형별 변화"]')
        require(
            table.is_visible() and table.locator("tbody tr").count() == 2,
            "Missing type rows",
        )
        for label in ("휴대전화", "이메일"):
            row = table.locator("tbody tr").filter(has_text=label)
            require(
                row.count() == 1 and "300" in row.inner_text(), "Type totals truncated"
            )
        # A text range measures the actual lines, excluding cell padding and
        # the button's touch target. Font fallback can split a line into runs.
        wrapped = page.locator(f"header a.first, {target} tbody th").evaluate_all(
            """elements => elements.filter(el => {
                const range = document.createRange();
                range.selectNodeContents(el);
                const text = range.getBoundingClientRect();
                const line = parseFloat(getComputedStyle(el).lineHeight);
                return !text.height || text.height > line + 1 || el.scrollWidth > el.clientWidth;
            }).map(el => el.localName === 'a' ? 'action' : 'type')"""
        )
        require(
            not wrapped, "Wrapped or clipped comparison labels: " + ", ".join(wrapped)
        )
    else:
        require(
            page.locator(f'details{target}[data-change="NEW"]').count() == 1
            and page.locator(
                'details#change-PII_UNMASKED[data-change="ABSENT"]'
            ).count()
            == 1,
            "Equal totals concealed blocker turnover",
        )
    require(
        page.locator("header a").first.get_attribute("href") == target,
        "First action must lead to the new blocker",
    )
    keyboard_activate(page, f'header a[href="{target}"]')
    require(page.locator(f"{target}:target").count() == 1, "Missing rule destination")
    summary = page.locator(f"{target} > summary:focus")
    if not summary.count():
        page.keyboard.press("Tab")
    require(summary.count() == 1, "Rule summary not keyboard reachable")
    page.keyboard.press("Enter")
    if mix:
        require(
            page.locator(f"{target}[open]").count() == 0, "PII change did not collapse"
        )
        page.keyboard.press("Enter")
    require(page.locator(f"{target}[open]").count() == 1, "New rule did not expand")
    require(page.evaluate(FITS), "Expanded comparison overflow")


def check_page(page, name, report):
    require(page.locator("html").get_attribute("lang") == "ko", "Wrong report language")
    require(
        page.locator('meta[http-equiv="Content-Security-Policy"]').get_attribute(
            "content"
        )
        == "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
        "Missing offline policy",
    )
    require(
        not page.locator('script,iframe,object,embed,a:not([href^="#"])').count(),
        "Active or external content",
    )
    require(
        not page.evaluate("performance.getEntriesByType('resource').length"),
        "External resources",
    )
    require(page.evaluate(FITS), "Horizontal overflow")
    if report is None:
        check_comparison(page, name)
        return
    require(
        report["status"] in page.locator("header strong").all_inner_texts(),
        "Missing verdict",
    )
    require(
        page.locator('article[id^="rule-"]').count() == len(report["counts"]),
        "Rule count mismatch",
    )
    if name == "clean":
        require(not page.locator('nav a[href^="#rule-"]').count(), "Empty rule target")
        return

    code = {
        "contract": "CONTRACT_COLUMN_ADDED",
        "contrast": "CONTRACT_NULL_SPIKE",
        "noisy": "PII_SUSPECTED",
        "pii-kinds": "PII_UNMASKED",
    }[name]
    selector = f"article#rule-{code}"
    keyboard_activate(page, f'nav a[href="#rule-{code}"]')
    require(
        page.locator(selector + '[tabindex="-1"]:focus:target').count() == 1,
        "Rule did not receive focus",
    )
    if name == "contrast":
        text = page.locator(selector).inner_text()
        require("0 / 30" in text and "3 / 30" in text, "Missing null counts")
    if name == "pii-kinds":
        check_kinds(page, selector)
    if name == "noisy":
        require(
            "gold[1].expected" in page.locator("#rule-PII_UNMASKED").inner_text(),
            "Late blocker hidden",
        )
        extra = page.locator(selector + " details")
        require(
            extra.count() == 1 and not extra.evaluate("el => el.open"),
            "Expected collapsed locations",
        )
        keyboard_activate(page, selector + " details > summary")
        require(
            extra.evaluate("el => el.open")
            and "cases[199].input" in extra.inner_text(),
            "Missing retained locations",
        )
        require(page.evaluate(FITS), "Expanded locations overflow")
        page.keyboard.press("Enter")
        require(not extra.evaluate("el => el.open"), "Could not collapse locations")


def run(channel, output, evidence):
    from playwright.sync_api import sync_playwright

    from insuredatagate.reporting import render_html

    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        documents = list(comparison_pages(Path(temp)))
        for name, report in reports():
            path = Path(temp) / f"{name}.html"
            path.write_text(render_html(report), encoding="utf-8")
            documents.append((name, report, path))
        browser = playwright.chromium.launch(channel=channel, headless=True)
        evidence["browser"] = browser.version
        for name, report, path in documents:
            for width, height in ((320, 640), (375, 812), (1280, 900)):
                artifact = f"{name}-{width}x{height}.png"
                step = {
                    "artifact": artifact,
                    "verdict": "BLOCK" if report is None else report["status"],
                    "passed": False,
                }
                evidence["observations"].append(step)
                page = browser.new_page(
                    viewport={"width": width, "height": height}, offline=True
                )
                requests = []
                page.on("request", lambda req, seen=requests: seen.append(req.url))
                page.goto(path.as_uri())
                page.screenshot(path=output / artifact, full_page=True)
                check_page(page, name, report)
                if name == "pii-kinds":
                    step["expanded"] = f"{name}-{width}x{height}-expanded.png"
                    page.screenshot(path=output / step["expanded"], full_page=True)
                require(
                    requests == [path.as_uri()],
                    "Unexpected request",
                )
                step["passed"] = True
                page.close()
        browser.close()


def main():
    from playwright.sync_api import Error

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=("chrome", "chromium"), default="chrome")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = (
        args.output or ROOT / "reports/runs" / f"gate-browser-{uuid.uuid4().hex[:12]}"
    )
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error("Choose a new directory")
    evidence = {"status": "fail", "channel": args.channel, "observations": []}
    try:
        run(args.channel, output, evidence)
        evidence["status"] = "pass"
    except (AssertionError, Error, OSError, subprocess.TimeoutExpired) as exc:
        evidence["failure"] = (
            str(exc) if isinstance(exc, AssertionError) else type(exc).__name__
        )
        print(evidence["failure"], file=sys.stderr)
    path = output / "evidence.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"{evidence['status'].upper()} {path}")
    return int(evidence["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
