# Verification record

## Stageshow demo and Windows copy

The [demo rehearsal](demo/stageshow/REHEARSAL.md) records how to reproduce the animation, its playback checks and the remaining Stageshow layout and timing warnings. The [Windows screenshots](docs/UI_REFERENCES.md) use real WPF controls. The demo reconstructs the contrast fixture using synthetic values and does not invoke the checker.

- The WPF checks first caught ambiguous JSON drop instructions, then a wrapped SHA-256 suffix. The updated workspace passed with CLI-generated demo reports and a public example pin. The local x64 build used cached .NET Desktop 10.0.15. Its window opened and closed normally. The bundled CLI exported 30 records for PASS and refused export for the NULL spike.
- Media checks first failed on missing artifacts, links, contract switch instructions and player. The renderer caught cropped labels on the first storyboard. The revised sources passed TypeScript and Biome checks. The Python regression tests verify the guide pins, local links, media headers and offline player defaults. FFprobe and Chrome verify decoding and playback separately.

## v2 Windows inspection and PII breakdown

See the [before and after screens](docs/UI_REFERENCES.md), [review workflow](docs/windows-app.md) and [counting rules](docs/PII_BREAKDOWN.md). These checks used synthetic data. The application code is at [bdaa147](https://github.com/KIMJINWOO0548/InsureDataGate/commit/bdaa1478d7e7f3ac16f7b1f30ee7b3c5356a4875).

| Check | Evidence |
|---|---|
| Failing tests first | The original reports could not distinguish equal totals when the detected PII type changed. New tests also reproduced missing type details beyond 200 locations, unsupported JSON shapes, stale PASS headings, clipped coverage at 150%, hidden NULL counts and a wrapped action and type name at 320 pixels. |
| Windows | The .NET parser and WPF control tests passed. The latter used CLI-generated PASS, incorrect pin and NULL spike reports. At 1120 × 700 the NULL comparison shows both counts and the suggested action without scrolling. At 630 × 365 with large text the coverage summary wraps. The tests exercise control events and rendered content, not an end-to-end screen reader or native dialog session. |
| Browser | Chrome 158.0.8127.108 passed 24 synthetic page and viewport checks, including keyboard disclosure, no external requests and 320, 375 and 1280 pixel widths. The [smallest comparison](docs/images/gate-types-mobile.png) keeps the action and phone label on one line. |
| Python | Local Windows ran `python -m unittest discover -s tests -v` in 504.487 s. 295 passed and 15 real-link checks skipped because this account cannot create symlinks. |
| Static checks | Ruff lint passed on the 14 changed Python files. Four existing files still need broader formatting changes (`check_distribution.py`, `cli.py`, `reporting.py` and `validator.py`). The repository-wide Ruff check still has outstanding findings. Actionlint and Git whitespace checks passed. |
| Lighthouse | A single Lighthouse 13.6.0 run on the synthetic PII change page served on loopback scored 100 for accessibility and 83 for performance. LCP 1.07 s, CLS 0, total blocking time 691 ms. Other local checks ran concurrently. These are observations of one HTML page, not a desktop accessibility audit. |
| GitHub Actions | [Verify #48](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49115834972) passed all seven jobs on this code. Windows Python 3.12 ran all 310 tests without skips and passed both .NET checks. Ubuntu covered Python 3.11–3.14, the isolated package and the Chromium tests. |

## v2 rechecks and comparison

The [recheck guide](docs/GATE_RECHECK.md) covers the Windows session and the two-manifest CLI. The code checkpoint on `main` is [b682398](https://github.com/KIMJINWOO0548/InsureDataGate/commit/b682398ee8736a742bb4af60bdfca36b6134a20f). Only synthetic fixtures were used.

| Verification | Observed result |
| --- | --- |
| Incremental checks | [Verify #42](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49004155704) covered the previous release review on main. [#43](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49004398290) covered streaming PII detection and [#44](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49006075479) covered the labeled controls and Windows rechecks. All three succeeded. |
| Full verification | [Verify #45](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49006671412) passed seven jobs. Ubuntu covered Python 3.11–3.14, the isolated package check and Chromium. Windows Python 3.12 ran all 287 tests with no skips and passed the .NET parser and WPF smoke. Local Windows Python 3.12 ran 287 tests in 265.331 seconds, with 272 passing and 15 missing symlink privileges. |
| First failures and follow-up | Regression tests first failed for the missing command, missing Windows comparison tab and absent browser comparison. A second review reproduced false clearance after an invalid manifest or unreadable source, stale observations when a pin failed, legacy rendering of damaged comparisons and numeric coercion in comparison rows. All 41 targeted gate, CLI and HTML tests passed after the corrections. |
| Rule quality | [133 independent input and declaration pairs](tests/test_pii_quality.py) yielded all 98 expected occurrences, zero unexpected occurrences and zero missed labels. Counts include 55 unmasked failures, 40 invalid masks and three account warnings. The 45 controls without findings include deliberately unsupported formats. An empty detector missed 98 labels. These are policy regression checks with known answers. |
| Streaming | On CPython 3.12.10 a single synthetic source line of 1,048,572 bytes produced 87,381 email events, with 200 retained and 87,181 omitted. Switching the scanner from the `76bbaff` implementation to the streaming iterator left the complete report equal. In a warmed fixture, peak Python allocations recorded by `tracemalloc` during verification fell from 28,688,615 to 12,978,858 bytes. This single stress case does not measure process RSS or typical throughput. |
| WPF | [Control capture](docs/images/gate-recheck.png) shows a turnover between two blocking rules while the total stays at 203. Tests drove inspection start and completion, cancellation, saved reports, changed contract settings, partial coverage and 150% text reflow. The smoke exercises real WPF controls, without physical key input or native file dialogs. |
| Browser | Chrome 158.0.8127.108 passed 18 local checks at 320, 375 and 1280 pixels. Each page requested only its local HTML file. The [turnover case](docs/images/gate-comparison.png) included keyboard navigation to the new blocker, expansion and overflow checks. A wrong pin produced no delta rows. |
| Accessibility and timing | The first local Lighthouse attempt timed out. Two completed Lighthouse 13.6.0 audits of a loopback-only copy of the comparison page scored 100/100 for automated accessibility, with performance 97 and 90, largest contentful paint 0.70 and 1.10 seconds, zero layout shift and total blocking time 193 and 406 ms. These measurements vary with the host and do not establish accessibility conformance. |
| Code checks | Ruff lint and format checks passed on the new comparison modules, tests, PII controls and browser script. Repository-wide F/E9, `actionlint` and `git diff --check` passed. Full Ruff lint still reports 83 findings, the same total as the previous review. |
| Portable Windows x64 | Used cached .NET Desktop 10.0.15 locally. The builder default remains 10.0.12. A first ZIP contained two unavailable guide links. The revised guide is self-contained and its PowerShell comparison worked after extraction. The final archive passed CRC, demo and Python module comparisons. Its app opened to an idle review window and closed normally. The bundled CLI compared both demo contracts, exported 30 three-field records for PASS and refused export on the NULL spike. |

The local ZIP `InsureDataGate-v2-b682398-Windows-x64.zip` is 75,554,163 bytes with SHA-256 `d7e78ee2af5d64545f581e22d2027122522fa2fe3459a092dcc76c04e490f96a`. It contains the code checkpoint and revised Windows guide. No binary was published.

## v2 release review

Code checkpoint [87b09bd](https://github.com/KIMJINWOO0548/InsureDataGate/commit/87b09bd81aefa07d707f2c5f9182dcb2f795e410) on `codex/v2-release-review`. See the [design, review iterations and replay instructions](docs/V2_RELEASE_REVIEW.md). The first failing tests exposed lost PII locations at the detail limit, missing demo files, incomplete recovery information, misleading PASS output, and a Windows selection that hid omitted failures. The second review reproduced an unreadable grid, stale and archived controls, the legacy missing-gold location, corrupt report dispatch and contradictory NULL metrics. Regression tests now exercise each correction.

| Verification | Result |
| --- | --- |
| Local Windows, Python 3.12 | `python -m unittest discover -s tests -v` ran 261 tests in 309.664 seconds with exit 0. 246 passed and 15 skipped for missing symlink privileges. |
| Remote checks | [Verify #40](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/49002624027) succeeded on this exact code checkpoint. Seven jobs passed, covering Ubuntu Python 3.11–3.14, Windows Python 3.12, package validation and Chromium. The Windows job ran 261 tests and passed the parser and WPF workspace checks with three CLI-generated reports. |
| Code checks | `actionlint`, `git diff --check`, Ruff F/E9 across the repository and Ruff lint/format for eight targeted new or revised Python files passed. Full Ruff lint still reports 83 findings versus 86 for a snapshot of `76bbaff` on this toolchain. No additional file/rule counts appeared. Five older Python files touched here still fail whole-file format checks. |
| Local browser | Chrome 158.0.8127.108 passed 12 offline scenarios. Each of 320, 375 and 1280 pixels covered clean PASS, a compatible column addition, a NULL spike and a late PII blocker among 201 warnings. Assertions cover keyboard navigation, collapse/expand, no external requests and no horizontal overflow. [Full-width capture](docs/images/gate-review.png) and [mobile capture](docs/images/gate-review-mobile.png) are direct captures of the fictional contrast case. |
| Accessibility and speed | Lighthouse 13.6.0 on a temporary loopback-only copy of that page scored 100/100 for automated accessibility in both runs. Performance scores were 82 and 79, with total blocking time of 730 and 950 ms. Largest contentful paint was 1.1 and 0.9 seconds, respectively. Both had zero layout shift. These runs do not establish a speed advantage, assistive-technology compatibility or WCAG conformance. Normal reports need no server. |
| Windows presentation | [WPF content capture](docs/images/gate-windows.png) from the actual contrast JSON. The component smoke verified gate, severity and text filtering, archive restrictions, stale verdict invalidation, row widths and reflow at 150% text size. The parser rejected invalid metric bounds and impossible changes. |
| Local Windows x64 package | Built with the locally cached .NET Desktop Runtime 10.0.15 instead of the builder default 10.0.12. ZIP size 75,522,492 bytes, SHA-256 `70ad77664be4d43a4b0d5e19ab761816531b9427f18f2898907e323d16691868`. Verified the extracted demo bytes and checker modules against the checkout. The extracted app reached an idle main window and closed. The bundled CLI exported 30 three-field records on PASS and created no export on the NULL spike. The full interactive Windows workflow was tested at the control level for this checkpoint, with startup separately verified in the ZIP. |

These results apply to the supplied synthetic fixtures and local checks. The comparative design references do not establish superiority over other products. No real customer data, user-study results, authenticated approvals or legal certifications are implied.

## v2 offline security and data contract gates — 2026-12-07 KST

Implementation commit `9ae381bd83d2c50fe05c98acf049e703bb58d608` on `codex/insuredatagate-v2`. The implementation followed [the v2 plan](docs/superpowers/plans/2026-12-07-insuredatagate-v2-implementation.md). The new dispatch, data contract, PII, CLI and Windows parser tests each failed before their corresponding implementation. Additional tests reproduced and verified the fixes for incomplete profiles, source coordinates, grouped PAN boundaries, and nonlocal report and export destinations.

| Check | Observed result |
| --- | --- |
| Windows/Python 3.12.10 `python -m unittest discover -s tests -v` | 239 tests ran, 224 passed, 15 skipped, exit 0. The existing v1 demo check and comparison independently returned PASS. |
| Static checks | `actionlint`, `git diff --check`, and repository Ruff `F,E9` passed. Ruff lint and formatting passed for the new v2 Python files. The full Ruff lint comparison against `d13944e` found 67 remaining diagnostics versus 69 at baseline and no new file/rule occurrences. |
| Windows v2 report parser | `dotnet run --project tests/windows/ReportParserSmoke` passed. The parser also round-tripped four actual CLI reports from temporary synthetic fixtures. |
| Local Windows x64 ZIP | Built and extracted with the cached .NET Desktop Runtime 10.0.15 and bundled Python 3.12.10. The runtime override was local to verification. The ZIP was 75,497,301 bytes, SHA-256 `c2771b0bcf19cf7564e5e3bdc094f498f17a935d289bf695226cb3fce97a0ace`. |
| Bundled CLI | For the Unicode-path and CRLF fixture, `check` and `export-inputs` both exited 0. For the PII, malformed-input and NULL-cap fixtures both commands exited 1. Export used the three allowlisted keys. An existing output survived exit 2 with identical bytes. |
| Native WPF from the extracted ZIP | The reviewed contract and its pin enabled a live PASS and a new export identical to the bundled CLI export, with exactly the three allowlisted keys. Reopening the saved report displayed archived PASS and disabled export. Both saved SHA-256 fields were null. The PII fixture showed BLOCK, the masking token and a generated source line, with export disabled and the synthetic canary absent from the UI tree. Esc cancelled an active scan of a 13-source synthetic fixture and left export disabled. A fresh retry passed, then clearing the selected contract required rechecking and disabled export. |
| GitHub Actions | [Verify #38](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/47767921582) completed successfully at the implementation commit. All five Python matrix legs, browser and package jobs passed. The Windows log records 239 passing tests with zero skips and a passing .NET parser step. |

## Checked-report context integrity — 2026-11-09 UTC

Independent change on accessible remote `improve/competitive-depth-20261106`,
base `04697076f4cd5f7a019ea27f13daa5d2ca14950a`, branch
`improve/check-context-integrity-20261109`. Previously inaccessible preservation
files were not read or restored. Package version 0.3.0, existing JSON schemas,
fact-review policy profile, renderer/UI and example inputs are unchanged.

The programming API previously accepted mismatched report schema/dataset/version,
counts and duplicate inventory metadata when the manifest/file hashes matched.
This is an API/cache integration boundary; no normal-CLI PASS bypass was
reproduced. The checked reread now requires its known v1 PASS report shape,
empty issues, matching manifest identity/version, unique complete inventory,
observed byte sizes and exact integer record/split counts. Errors remain generic;
downstream metrics are withheld and no export is created for rejected context.

| Check | Actual local result |
| --- | --- |
| Baseline Linux/Python 3.12.14 | 151 run, 150 passed, one Windows-only directory-junction skip; exit 0 |
| Independent context RED | Initial eight methods, 18 failures including subtests; exit 1. Expanded tests against an isolated exact-base source copy: eight methods, 21 failures including subtests; exit 1. A missing inventory item was already rejected; JSON roundtrip/reordered inventory already passed |
| Context GREEN | Eight methods passed; exit 0. Includes BLOCK/withheld comparison metrics, export refusal and UNAVAILABLE fact review with no raw metadata disclosure |
| Full regression | 159 run, 158 passed, the same one Windows-only skip; exit 0 |
| Actual CLI compatibility | 14 byte-for-byte comparisons against the exact base: four check, four allowlisted export, two compare, two review and two disclosure-fact review outputs. All expected PASS/SUPPORTED statuses observed; four existing exports preserved on overwrite refusal |
| Distribution | Preinstalled setuptools 84.2.1, wheel/sdist build and isolated offline no-index/no-deps wheel install passed; installed entrypoints, existing HTML bytes, gold-free export/output preservation and disclosure fact-review checks passed. No tool download or package publication |
| Input preservation | All 19 tracked example files remain byte-identical; rejection tests also preserve their temporary inputs and report objects |
| Read-only code review | Two internal agents reviewed the patch/callers; no blocking issue reported. This is not external human acceptance |

Sanitized evidence is in [check-context.json](docs/evidence/2026-11-09/check-context.json).
Raw local command logs are ignored under
`reports/runs/20261109T160017Z-d32a9ac6-check-context/`. Tests use temporary
synthetic datasets. No source URLs were fetched. Windows, other Python versions,
new browser execution, real data and authenticated policy execution were not
tested. The existing schemas identify the checked contract; this change does not
add a policy-version registry, sign reports, prove their authenticity, rerun every
validation rule or make checked rereads atomic against concurrent replacement.
Remote SHA and CI observations are recorded separately after the commit.

## Local opt-in disclosure fact review — 2026-11-02 UTC

Base `b33b29de80a83cf81e76cec90b305695a987ab10`; local branch
`feature/disclosure-fact-review`. Adds the finite standard-library
`disclosure-facts.v1` profile and `review-facts` CLI; package version remains
0.3.0. Existing manifest/report/comparison/review and export contracts remain.

- Independent initial RED: 14 methods, 48 failures/subtest failures, exit 1 for
  the missing API/CLI; design-ruling RED: 18 methods, 63 failures, exit 1.
  Separate schema fixture RED: one failure. Review-context RED: two methods,
  six failures for currency-prefix contradiction and embedded label poisoning.
- Focused GREEN: 22 methods passed, exit 0. Includes both preserved disclosure
  releases (14 asserted fields each), input-derived wrong-year conflict despite
  wrong expected period, complete-token adversarial formats, field-local
  abstention, explicit null, dependency-span Unicode replay, deterministic
  redaction, every checked-role mutation/deletion and exclusive/symlink output.
- Full local Linux/Python 3.12.14 unittest: 139 run, 138 passed, one Windows-only
  directory-junction skip; exit 0. Existing tests were not removed or weakened.
- Declared distribution self-check: wheel/sdist build with preinstalled pinned
  setuptools 84.2.1, no runtime dependencies, isolated no-index/no-deps wheel
  install and old check/compare/review/export checks passed. New installed API
  path and both disclosure text/JSON/report flows and overwrite refusal passed.
- All 19 tracked example files are byte-identical to base. Actual check,
  compare, review JSON and export bytes for both insurance and disclosure
  domains match a temporary base source snapshot (eight comparisons). Existing
  HTML bytes and comparison digest tests also pass.

Exact commands, RED/GREEN/full/build logs, hashes and sample redacted fact reports
are recorded outside source in the task delivery's `InsureDataGate/` folder.
Independent task review is recorded by the controller, separately from these
implementer checks. No browser, network, new dependency, remote CI, push, merge,
package publication, deployment or authenticated/real-model review occurred.
Finite-grammar annotation support does not establish issuer truth, extraction
accuracy, financial/legal certification, rights or release approval. Other
Python versions/Windows were not executed, and checked rereads are not atomic
against hostile filesystem replacement. See [FACT_REVIEW.md](docs/FACT_REVIEW.md).

## Local disclosure example increment — 2026-11-01 UTC

Base: `85ca41899d06bf6c791e069ed5fa81823b525ee2`; local branch `improve/synthetic-disclosure-flow`. This is a data/example and regression-test increment; runtime source, package version/dependencies, manifest/report contracts, original insurance datasets and historical HTML/images/evidence are byte-unchanged.

| Check | Observed local result |
| --- | --- |
| Linux/Python 3.12.14 baseline | 112 tests run, 111 passed, one Windows-only directory-junction skip; insurance demo check and comparison exit 0 |
| New acceptance tests before fixtures existed | Five methods run; three failures and three subtest/errors, exit 1. Missing disclosure fixtures were the expected RED; no runtime defect is claimed |
| New acceptance tests with fixtures | Five passed, exit 0: existing manifest/report schemas; both-domain PASS; exact changed fields and unchanged validation/test records; CLI check→compare→allowlisted export; output preservation; tampered gold refusal; cross-dataset comparison refusal |
| Full regression | 117 run, 116 passed, one Windows-only junction skip; exit 0. Existing tests were not removed or weakened |
| Actual CLI workflow | Both disclosure releases PASS with six cases/two per split; comparison PASS with review required; offline review HTML generated; export contains exactly case_id/input/source_ids |
| Distribution | Hash-pinned setuptools 84.2.1 in an isolated project venv; wheel/sdist build, zero runtime dependencies, isolated no-index/no-deps install and existing insurance/package checks passed. Additional isolated wheel commands passed the disclosure check/compare/export; sdist contains byte-identical new fixture files and guide |
| Preservation | 212 tracked runtime/package/lock, insurance fixture and historical UI/evidence files compared byte-for-byte with main; all unchanged |
| New original UI capture | **Unverified/blocked.** Browser navigation to the copied local baseline HTML via file:// returned ERR_BLOCKED_BY_ADMINISTRATOR. Subsequent set_content renders are excluded from deliverables by coordinator instruction; no new browser UI verification is claimed. Original HTML and historical source captures remain unchanged |

Exact baseline/RED/GREEN/final commands, exit codes, generated reports and attempted-browser logs are in the ignored `reports/runs/20261101T144200Z-disclosure-first-increment/` and external restoration evidence package. Browser/runtime configuration was not changed. No remote push, PR, CI execution, merge, package publication or deployment occurred in this increment; older CI records below remain historical. Windows, other Python versions, full browser regression, extraction accuracy, semantic leakage detection, real issuer applicability, authenticated review and regulatory/investment claims were not verified.

## 0.3.0 — grouped review and recovery workspace

2026-11-01 KST. This resumes the user's additional UI/function request after 0.2 completion. The implementation scope is fixed; no new feature or redesign round is planned.

| Check | Observed result |
| --- | --- |
| Final local unit suite | 112 run, 109 passed, three local symlink permission skips; exit 0. Includes unchanged comparison.v1 golden digest/schema and redacted review.v1 contracts |
| Independent code review | One selected-filter/stale-anchor defect identified; independent RED then native single-fragment state implemented. Earlier focused review: 23 passed. Actual linked-target → new filter sequence passed in Chrome |
| Actual Chrome review flow | 8 states × 4 viewports = 32 PASS, 132 additional interaction captures. Native Tab/Enter, source↔case links, selected rail/filter, empty filter groups, full hash disclosure, first useful mobile content, no overflow/external resources/raw bodies; sampled contrast minimum 5.2879:1 |
| Actual capture review | Fresh 0.3 desktop, 375px, source-only, partial, version reuse, malicious metadata and source-linked captures inspected; no blocking visual/flow issue found. Internal AI-assisted assessment, not external expert/user acceptance |
| Latest verifier disclosure | File fingerprints start in closed details. Independent RED, final local unit suite and final exact-source Chromium artifact PASS; actual current verifier captures inspected without browser control |
| Packaging | Local 0.3 wheel/sdist, all seven runtime modules match source, zero runtime dependencies, no-index/no-deps fresh installation outside checkout, old commands and new review JSON/HTML passed |
| Core checkpoint 88d0bbc | [Actual run 41229903162](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41229903162): seven jobs succeeded. This checkpoint contains the relationship API; it is not proof of the later UI |
| Complete 0.3 source CI, 358f720 | [Actual run 41230803157](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41230803157): all seven jobs succeeded. Original safe log view: Windows 112 passed/no skips; Linux 3.12 111 passed/one Windows-only skip, all three real symlink tests PASS. Extracted Chromium artifact: 32 base observations and 132 interactions PASS, source hashes match this checkout |
| Optional ECC static evidence checker | SKIPPED: the combined checker/document shell command was rejected before execution with `blocked by policy`. No alternate executable/path or policy override was used. Browser/CI results above were actually inspected separately |

Local final unit log: `reports/runs/20261031T183727Z-v030-unit-final-f1c668/unittest.txt`. Local package: `reports/runs/20261031T184033Z-v030-package-9b5073/build.txt`. Latest full Chrome run before the verifier-only disclosure: `reports/runs/20261031T183359Z-browser-c7960b81/evidence.json`. Its review HTML equals the current generated review HTML after platform newline normalization; original source hashes remain frozen in that record. README screenshots are actual first-viewport PNGs from that run.

Environment failures are separate: three attempts failed before any browser observation with Windows socketpair error 10014 (`20261031T182744Z-browser-de0e3c1a`, `20261031T183727Z-browser-4bd1ca34`, `20261031T183814Z-browser-ea55a1e8`). An intervening ordinary standalone attempt succeeded. The final complete renderer was verified in remote CI; no further local browser was launched after the reservation resumed. No test assertions were retried inside a run, no socket helper was executed, and no global/runtime/security configuration changed. Prior REDs, a temporary CLI name collision and the old version assertion failure are retained in local records; they are not counted as passes.

Public source-checkpoint metadata/log summaries are in `docs/evidence/0.3.0/ci-source-checkpoint.json`. Browser JSON plus all 64 base/first-viewport PNGs and eight selected interaction captures are in `docs/evidence/0.3.0/browser-ci`. The public JSON explicitly identifies that selection; original JSON and all 196 PNGs remain in the local download and 14-day CI artifact. Final documentation-tip SHA/CI and final distribution hashes are recorded separately after the evidence commit.

The original demo and v2 data are byte-unchanged. Case/source relationships are declared references from the same checked snapshots, not causal proof, authenticated approval or insurance accuracy. Accessibility checks do not establish full WCAG certification, screen-reader coverage or external user preference. No local server was launched; completed temporary headless sessions were closed by the runner.


## 0.2.0 — release comparison and offline review

2026-11-01 KST. Implementation, local validation and the actual seven-job source checkpoint CI are complete. Final documentation-tip CI and local/remote SHA agreement are recorded separately after the evidence commit.

| Check | Observed result |
| --- | --- |
| Final core/CLI regression | 84 run, 81 passed, three local symlink permission skips; no failures. The initial reference-UX checkpoint was 83 run/80 passed/three skips and is preserved separately |
| New comparison/reporting/CLI/safety subset | Initial 22 passed; fresh independent Astra review reran that subset successfully before the reference UX addition. Refined HTML/review subset: nine passed |
| JSONL diagnostic regression | One new test method with cases/gold subcases reproduced wrong line 1 after malformed line 1; both now identify original line 2. RED retained; final 84-test suite passes |
| Failure flow | Seven ordinary write/close/interrupt and source/gold modification/deletion scenarios failed before the stronger behavior; now pass |
| Review usability | Missing baseline version and missing-side counts shown as zero reproduced, then fixed with tests |
| Actual native keyboard | First rendered run failed Enter-to-main focus; focusable main fix passed the same browser regression |
| Actual Chrome 156, final reference UX | Six states × 375x812/390x844/844x390/1440x900 = 24 passed observations; no horizontal overflow or page external requests/resources, escaped metadata, native skip and issue-link navigation, 44px issue targets, captions/scopes; sampled text contrast minimum 5.4896:1 |
| Rendered inspection | Actual final desktop/mobile and partial/long-metadata captures inspected; balanced desktop grid and long values wrap. Skill evidence checker passed |
| 0.2 wheel/sdist | Local and actual CI isolated installations passed compare, HTML, export and module/console commands. The documentation source bundle also passed the local build/install self-check; the completion record holds final artifact hashes |
| Optional development supply chain | Four exact browser release versions plus separate setuptools 84.2.1 build lock, upstream wheel SHA-256 values, actual require-hashes download/install; all environments are under this project; CLI wheel has zero runtime Requires-Dist |
| Initial 0.2 CI, ba58892 | [Actual run 41223148709](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41223148709): all seven jobs succeeded. Windows: 83 passed/no skips; Linux 3.12: 82 passed/one Windows-only junction skip; Chromium: 24 observations passed |
| Final source CI, f26ecf7 | [Actual run 41224689759](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41224689759): all seven jobs succeeded. Original logs: Windows 84 passed/no skips; Linux 3.12 83 passed/one Windows-only junction skip, all three symlink checks passed; package PASS; actual Chromium artifact 24 passed observations |

Rendered records: failed `reports/runs/20261031T162109Z-browser-fa89cf66/evidence.json`; final local pass `reports/runs/20261031T164901Z-browser-59646818/evidence.json`. Portable copies are in `docs/evidence/0.2.0/browser-red` and `browser-pass`, with the actual captures; the evidence checker passes the successful copy. Initial CI captures/JSON are preserved in `browser-ci`; final source CI captures/JSON are in `browser-ci-final`. Original downloaded final captures also remain in `reports/runs/20261031T173611Z-v020-source-ci-artifact`; GitHub retains the run artifact for 14 days. `verification-final.json`, `full-unittest-final.txt`, `diagnostics-red.txt`, `distribution-final.txt` and `ci-source-final.json` record the final 84-test checkpoint separately from the initial 83-test records. Original 0.1 data and evidence are preserved. Screenshots in docs/images and deterministic HTML in docs/examples are generated from the real synthetic data. The Chrome MCP profile lock was a tool failure; official Playwright in a separate environment performed the successful render checks.

UI/UX Pro Max's Web-specific search and official GX Data Docs/DVC diff/GitHub Actions references, code-license headers and adaptation decisions are recorded in [UI_REFERENCES.md](docs/UI_REFERENCES.md). No external assets were copied. The initial raw safety test fixture cleanup issue was corrected; an isolated honest replay of the final independent test against preserved c09025e source confirms seven failures with no fixture errors (`reports/runs/20261031T163445Z-v020-red-replay-84d14e`). Current implementation passes those cases.

0.2 adds the scoped quality gates in docs/QUALITY_UPGRADE.md. No overall superiority score, external review, authenticated approval, semantic leakage discovery, real insurance accuracy or operational certification is claimed. Failed-write cleanup cannot make process kills, hardlinks or filesystem deletion denial atomic.

## 0.1.0 — preserved baseline evidence

The post-0.1 safety checkpoint `96b0ffd` is distinct from the initial 58-test release below: 60 local tests ran, 57 passed and three symlink checks were skipped. Two new test methods cover seven output/snapshot failure situations. Its [actual CI](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41218195507) completed successfully; the coordinating chat independently confirmed all six jobs. This checkpoint did not claim the later 0.2 comparison/HTML features.

2026-11-01 KST. Candidate 0.1.0. This file records observed checks; it is not a certification.

| Check | Observed result |
| --- | --- |
| Independent verifier red | exit 1 before validator implementation; missing module |
| CLI red | 11 tests, failures/errors before CLI implementation |
| Windows / Python 3.12.10 full suite after review fixes | 58 run, 55 passed, 3 symlink tests skipped: account cannot create symlinks |
| CLI subset before review | 11 passed, exit 0; two subsequent review regressions failed first, then passed |
| Windows directory junction | Real junction created without admin; validator returned BLOCK |
| Distribution build + isolated install | exit 0: wheel/sdist, matching wheel/source bytes, zero runtime Requires-Dist, contents checks, fresh venv with no-index/no-deps install, console/module commands outside checkout |
| Demo and safe export | PASS: six cases, two per split; export has exactly case_id/input/source_ids; existing output unchanged |
| GitHub Actions on ac01d9c | [Actual run](https://github.com/KIMJINWOO0548/InsureDataGate/actions/runs/41215644275): six jobs succeeded (Linux 3.11/3.12/3.13/3.14, Windows 3.12, package) |
| Remote Linux 3.12 logs | 58 run, 57 passed; one Windows-only junction skip; all three real symlink tests passed |
| Remote Windows 3.12 logs | 58 passed, no skips; real junction and all symlinks passed |
| Independent internal code review | Two reproduced CLI findings fixed with independent red-to-green regressions; no external human review |

Commands actually run: `py -3.12 -m unittest discover -s tests -v`, `py -3.12 -m unittest tests.test_cli -v`. Tests use temporary synthetic datasets. No CaseProof socket workaround was needed: this standalone CLI opens no HTTP server or database.

The filesystem tests that cannot run on this Windows account are explicitly skipped. The actual Linux and GitHub-hosted Windows logs were read through GitHub MCP and confirm real symlink execution. No source distribution or package has been published to a package registry. The build emits two harmless messages that no excluded `*.py[cod]` files were found; those are not suppressed or reported as failures.

Public source hashes, command exits and red/green evidence are in [docs/evidence/0.1.0](https://github.com/KIMJINWOO0548/InsureDataGate/tree/main/docs/evidence/0.1.0). Full local final execution: `reports/runs/20261031T154134Z-b96173/`. Later final Git HEAD, remote and CI metadata are recorded in a separate ignored completion report, avoiding a self-referential commit hash inside its own source.

SPECIFIED: requirements/contract/plan. IMPLEMENTED: CLI 0.1.0 and examples. VERIFIED: the checks above; final-tip CI is checked separately after the evidence commit. PRESENTABLE: Korean-first README, install instructions, fictional demo, tests, license, review and limitations. Repository is public at [KIMJINWOO0548/InsureDataGate](https://github.com/KIMJINWOO0548/InsureDataGate), branch `main`.

The source manifest's declared demo license was aligned with the repository's Apache-2.0 license; it remains a declaration checked for presence, not legal verification. Failed implementation/red runs, the first Git credential-helper wait and the one-shot retry with existing GitHub CLI authentication are retained in local execution history. No global credential configuration changed.

Declared rights and reviewer IDs are not authenticated; semantic leakage, personal-data discovery, legal accuracy and hostile concurrent filesystem replacement are outside this version's checks. The public demo is not a blind benchmark. PASS describes only the checks in [CONTRACT.md](docs/CONTRACT.md).

The coordinating chat also reported a separate read-only check: 58 tests, 54 passed and four environment skips, six-case demo PASS, plus independent confirmation of all six CI jobs and three Linux symlink passes. Its evidence remains in the coordinating project's `reports/runs/20261031T153844Z-insure-readonly-1d3cca96`; those reported results are separate from this chat's local 55-pass/three-skip run and are not external human review.
