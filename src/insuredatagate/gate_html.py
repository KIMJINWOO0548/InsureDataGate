"""Single-file, script-free v2 release review. Only render projected evidence."""

from html import escape

from .report_v2 import review_order, severity_for
from .review_v2 import GUIDANCE, project

_LABELS = {
    "integrity": "데이터 무결성",
    "pii": "개인정보 보호",
    "contract": "데이터 계약",
}
_SEVERITIES = {"FAIL": "차단", "WARN": "주의", "INFO": "정보"}
_ICONS = {
    "PASS": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "FAIL": '<path d="M8 3h8l5 5v8l-5 5H8l-5-5V8zM12 8v5m0 3v.1"/>',
    "NOT_RUN": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    "up": '<path d="M5 10 12 3l7 7m-7-7v17"/>',
    "logo": '<path d="M20 8V3H3v16h5M3 8h11M8 3v10M3 13h5"/><circle cx="15" cy="15" r="5"/><path d="m19 19 3 3"/>',
}
_STYLE = """
*{box-sizing:border-box}
:root{--ink:#12333d;--sub:#465e66;--muted:#f2f6f5;--rule:#cbdad9;--teal:#00675e;--red:#a22d39;
--amber:#84500c;scrollbar-color:#73908f #e6eeed}
::selection{background:#b4ebe1;color:#0a292c}
body{margin:0;color:var(--ink);background:#f4f7f6;font:16px/1.6 "Segoe UI","Malgun Gothic",sans-serif;
font-variant-numeric:tabular-nums;word-break:keep-all;overflow-wrap:anywhere}
main,.brand,footer{width:min(1136px,92%);margin:auto}
h1,h2,p,ul{margin:0}ul{list-style:none;padding:0}
h1,h2{line-height:1.35;letter-spacing:-.03em;text-wrap:balance}
svg{width:1.25em;height:1.25em;flex:none;vertical-align:middle}
a,summary{color:var(--teal);text-underline-offset:4px;cursor:pointer}
a:focus-visible,summary:focus-visible,article:focus-visible{outline:3px solid #08776d;outline-offset:3px}
code,.num{font-family:Consolas,"Liberation Mono",monospace;word-break:break-word}
.brand,.identity,.verdict,.gate,.article-head,.balance,.rank,.back,.metric,.row,.rule-name{display:flex;align-items:center;gap:12px}
.brand,.balance,.article-head,.row{justify-content:space-between}
.brand{padding:17px 0;color:#d5e8e7;font-size:.88rem}
.identity{font-weight:700;letter-spacing:-.03em;color:white;font-size:1.14rem;gap:9px}
.identity svg{color:#7ee5cd;font-size:1.3rem}
.mast{background:var(--ink)}
.sheet{background:white;border:1px solid var(--rule);border-top:none}
header{display:grid;grid-template-columns:1.25fr 1fr;align-items:center;gap:5%;padding:30px 36px;border-bottom:1px solid var(--rule)}
.verdict{flex-wrap:wrap;margin-bottom:10px}
h1{font-size:clamp(1.9rem,3vw,2.45rem);font-weight:700}
strong{font-size:.97rem;letter-spacing:.04em;padding:2px 10px;background:var(--teal);color:white;border-radius:4px}
.block strong{background:var(--red)}
.why{color:var(--sub);max-width:36em;text-wrap:pretty}
.first{display:inline-block;margin-top:8px;font-weight:600}
.first:hover{color:var(--ink)}
.gate{font-size:.96rem;padding:7px 0}
.gate+.gate{border-top:1px solid #dde7e6}
.gate span{margin-left:auto;font-size:.85rem;color:var(--sub)}
.gate b{min-width:4.4em;text-align:right;font-size:.88rem}
.PASS,.INFO,.PASS svg{color:var(--teal)}
.FAIL{color:var(--red)}
.NOT_RUN,.WARN{color:var(--amber)}
.gate div{color:var(--ink);font-weight:600}
.balance{background:#e7f0ef;border-bottom:1px solid var(--rule);padding:13px 36px;flex-wrap:wrap;font-size:.93rem}
.balance p{color:var(--sub);font-size:.9rem}
.workspace{display:grid;grid-template-columns:31% minmax(0,1fr)}
nav{padding:22px 0;border-right:1px solid var(--rule);background:#f9fbfb}
nav h2{font-size:1rem;padding:0 24px 15px}
nav a{display:block;padding:16px 24px;text-decoration:none;color:var(--ink);border-top:1px solid #dae4e3}
nav a:hover,summary:hover,.back:hover{background:#def2ed}
nav:focus-visible{outline:2px solid var(--teal);outline-offset:-2px}
nav a:focus-visible{outline-offset:-4px}
.rank{justify-content:space-between;font-size:.84rem;margin-bottom:3px}
.rank span{font-weight:600;color:var(--sub)}
.rule-name{line-height:1.5;font-weight:600}
article{padding:28px 36px;scroll-margin-top:8px}
article+article{border-top:1px solid var(--rule)}
article:target{background:#f1fcf9;outline:2px solid var(--teal);outline-offset:-2px}
.article-head{gap:8px;flex-wrap:wrap;margin-bottom:12px}
.article-head h2{font-size:1.35rem}
.article-head code{font-size:.84rem;color:var(--sub)}
.action{font-size:.98rem;color:var(--sub);max-width:68ch}
.action b{color:var(--ink);margin-right:.6em}
.locations{margin-top:20px}
.row{flex-wrap:wrap;gap:5px;padding:10px 12px;background:var(--muted);font-size:.9rem;border-bottom:1px solid #dde6e5}
.row span{color:var(--sub)}
.row code{font-weight:600}
small,.back,.numbers{font-size:.86rem;color:var(--sub)}
.back{font-weight:600;color:var(--teal);gap:4px;text-decoration:none;padding:6px}
.back svg{width:1em}
.numbers{margin-top:8px;display:flex;justify-content:space-between;align-items:center;gap:8px}
summary{padding:10px 8px;font-weight:600}
.profile{width:100%;display:grid;gap:6px;margin:6px 0}
.metric{gap:10px;display:grid;grid-template-columns:2.5em 1fr minmax(6em,auto) 5em}
.metric .num{text-align:right}
meter{width:100%;height:18px;accent-color:var(--teal)}
meter::-webkit-meter-bar{background:#dce8e7;border:0}
meter::-webkit-meter-optimum-value{background:var(--teal)}
.delta{justify-self:end;font-size:.92rem;color:var(--ink);padding-top:4px}
.clean{padding:32px 36px}.clean h2{margin-bottom:8px;font-size:1.28rem}
footer{padding:20px 0 36px;color:var(--sub);font-size:.86rem}
@media(max-width:800px){
header{grid-template-columns:1fr;gap:14px;padding:22px}
.balance{padding:12px 22px;gap:3px}
.workspace{grid-template-columns:100%}
nav{border-right:none;border-bottom:1px solid var(--rule);padding:16px 0 0}
nav h2{padding:0 20px 12px}
nav a{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;padding:12px 20px}
.rank{margin:0;order:2}
article,.clean{padding:22px}
}
@media(max-width:520px){
body{font-size:15px}
main,.brand,footer{width:100%}.brand,footer{padding:14px 16px}
.brand{font-size:.8rem;gap:8px;flex-wrap:wrap}
.identity{font-size:1rem}.sheet{border-inline:0}
header,article,.clean{padding:18px 16px}
.gate{gap:6px;font-size:.87rem}.gate span,.gate b{font-size:.78rem}
.balance,nav a{padding:12px 16px}
nav h2{padding-inline:16px}.rank{font-size:.79rem;gap:6px}
.rule-name{font-size:.92rem}.metric{gap:6px;font-size:.84rem;grid-template-columns:2.3em 1fr auto 4.7em}
.numbers{flex-wrap:wrap}.article-head code,.row{font-size:.82rem}
}
@media print{
body,.mast,.sheet,nav{background:white;color:black}
.identity,.brand,.identity svg,strong,.block strong{background:white;color:black}
main,footer,.brand{width:100%}
.workspace{display:block}nav,.back{display:none}article,.row{break-inside:avoid}
article:target{outline:none}details::details-content{content-visibility:visible}
}
"""


def _icon(name):
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
        + _ICONS[name]
        + "</svg>"
    )


def _profile(metrics):
    if not metrics:
        return ""
    parts = []
    for name, (nulls, rows) in zip(("기준", "후보"), metrics):
        ratio = nulls / rows
        parts.append(
            f'<div class="metric"><span>{name}</span>'
            f'<meter aria-label="{name} NULL 비율" max="{rows}" value="{nulls}"></meter>'
            f'<span class="num">{nulls} / {rows}</span><b class="num">{ratio:.2%}</b></div>'
        )
    (a, b), (c, d) = metrics
    delta = 100 * (c * b - a * d) / (b * d)
    return f'<div class="profile">{"".join(parts)}<b class="delta">NULL 비율 변화 {delta:+.2f}%p</b></div>'


def _location(item, valid):
    mask = f"<code>{escape(item.mask)}</code>" if item.mask else ""
    metrics = _profile(item.metrics) if valid else ""
    return (
        f'<li class="row"><code>{escape(item.location)}</code>{mask}'
        f"<span>{_LABELS[item.gate]}</span>{metrics}</li>"
    )


def _article(code, count, details, valid):
    title, action = GUIDANCE[code]
    entries = [_location(item, valid) for item in details if item.code == code]
    rows = "<p>표시할 위치가 없습니다. 전체 검사를 다시 실행하세요.</p>"
    if entries:
        rows = f"<ul>{''.join(entries[:3])}</ul>"
    if len(entries) > 3:
        rows += (
            f"<details><summary>나머지 위치 {len(entries) - 3:,}건 보기</summary>"
            f"<ul>{''.join(entries[3:])}</ul></details>"
        )
    shown = (
        f"전체 {count:,}건 중 위치 {len(entries):,}건 표시"
        if valid
        else f"참고 위치 {len(entries):,}건"
    )
    return (
        f'<article id="rule-{code}" tabindex="-1"><div class="article-head"><h2>{title}</h2>'
        f'<code>{code}</code></div><p class="action"><b>조치</b>{action}</p>'
        f'<div class="locations">{rows}</div><div class="numbers">'
        f"<span>{shown}</span>"
        f'<a class="back" href="#rules">{_icon("up")}규칙 목록</a></div></article>'
    )


def _workspace(counts, details, valid):
    if not counts:
        if not valid:
            return '<section class="clean"><h2>결과를 확인할 수 없습니다</h2><p>원본 매니페스트로 다시 검사하세요.</p></section>'
        return (
            '<section class="clean"><h2>사람이 확인할 항목</h2>'
            "<p>출처 사용 권리와 정답의 정확성은 별도로 확인하세요. "
            "모델 입력을 저장할 때는 로컬 파일을 다시 검사합니다.</p></section>"
        )
    links, articles = [], []
    for code in sorted(counts, key=review_order):
        severity = severity_for(code)
        links.append(
            f'<li><a href="#rule-{code}"><span class="rank">'
            f'<b class="{severity}">{_SEVERITIES[severity]}</b><span>{counts[code]:,}건</span></span>'
            f'<span class="rule-name">{GUIDANCE[code][0]}</span></a></li>'
        )
        articles.append(_article(code, counts[code], details, valid))
    return (
        '<div class="workspace"><nav id="rules" tabindex="-1" aria-label="규칙 목록">'
        f"<h2>규칙별 검토</h2><ul>{''.join(links)}</ul></nav><div>{''.join(articles)}</div></div>"
    )


def render_gate(report):
    valid, checks, counts, details = project(report)
    passed = valid and report["status"] == "PASS"
    status = "PASS" if passed else "BLOCK"
    if not valid:
        title = "보고서 검증 실패"
        why = "판정과 근거를 검증할 수 없습니다. 아래 위치는 참고용이며 전체 검사를 다시 실행해야 합니다."
    elif passed:
        title = "로컬 검사 통과"
        why = "세 검사를 모두 통과했습니다. " + (
            "아래 주의·정보 항목도 확인하세요." if counts else "기록된 위반이 없습니다."
        )
    else:
        title = "출고 보류"
        why = "내보내기가 차단됐습니다. 원인을 수정한 뒤 다시 검사하세요."
    first = ""
    if valid and counts:
        code = min(counts, key=review_order)
        first = f'<a class="first" href="#rule-{code}">{GUIDANCE[code][0]} 확인</a>'
    gates = []
    for gate, (state, complete) in checks.items():
        coverage = "검사 완료" if complete else "검사 미완료"
        gates.append(
            f'<li class="gate {state}">{_icon(state)}<div>{_LABELS[gate]}</div>'
            f"<span>{coverage}</span><b>{state}</b></li>"
        )
    total = sum(counts.values())
    if not valid:
        balance = "집계 확인 불가"
    elif total > len(details):
        balance = f"전체 {total:,}건 · 위치 {len(details):,}건 표시 · 위치 {total - len(details):,}건 생략"
    elif total:
        balance = f"규칙 {len(counts)}개 · 전체 {total:,}건 표시"
    else:
        balance = "검사 항목 이상 없음"
    hint = "행과 열은 1부터 셉니다. 민감한 원문은 숨겼습니다." if counts else ""
    note = (
        "출처 사용 권리와 정답 정확성은 사람이 별도로 확인해야 합니다."
        if counts
        else ""
    )
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{status} · 데이터 출고 검토 | InsureDataGate</title><style>{_STYLE}</style></head>
<body><div class="mast"><div class="brand"><span class="identity">{_icon("logo")}InsureDataGate</span>
<span>출고 검토 보고서 · v2</span></div></div>
<main><div class="sheet"><header class="{status.lower()}"><div>
<div class="verdict"><h1>{title}</h1><strong>{status}</strong></div><p class="why">{why}</p>{first}</div>
<ul aria-label="검사 범위">{"".join(gates)}</ul></header>
<div class="balance"><b>{balance}</b><p>{hint}</p></div>
{_workspace(counts, details, valid)}</div></main>
<footer>합성 데이터 전용 · 오프라인 검사 기록입니다. {note}</footer>
</body></html>"""
