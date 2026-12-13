"""Offline visual comparison of two projected aggregate gate reports."""

from .gate_changes import project_comparison
from .gate_html import _KIND_LABELS, _LABELS, _SEVERITIES, _STYLE, _icon
from .review_v2 import GUIDANCE

_TEXT = {
    "NEW": "신규",
    "ABSENT": "미검출",
    "INCREASED": "증가",
    "DECREASED": "감소",
    "UNCHANGED": "동일",
    "MIX_CHANGED": "유형 변동",
    "WITHHELD": "보류",
}
_REASONS = {
    "INVALID_REPORT": "보고서 검증 실패. 두 매니페스트를 같은 기준으로 다시 검사하세요.",
    "SNAPSHOT_CHANGED": "비교하는 동안 파일이 변경됐습니다. 편집을 마친 뒤 다시 검사하세요.",
    "CONTRACT_UNVERIFIED": "같은 기준 계약을 확인할 수 없습니다. 두 매니페스트의 계약과 별도로 확인한 해시를 대조하세요.",
    "INCOMPLETE_COVERAGE": "완료하지 못한 검사가 있어 해당 범위의 건수 비교를 보류했습니다.",
    "PROFILE_CHANGED": "표본이 부족하거나 열 구성이 달라 NULL 비율 규칙의 비교를 보류했습니다.",
}
_STYLE_CHANGES = """
.matrix{border-collapse:collapse;width:100%;text-align:right;font-size:.91rem}
.matrix :is(td,th){padding:5px 0 5px 6px;vertical-align:top}
.matrix tr+tr{border-top:1px solid var(--rule)}
.matrix th:first-child{text-align:left;padding-left:0}
.matrix thead th{color:var(--sub);font-weight:500}
.matrix .total{font-weight:700;background:var(--muted)}
.total :is(td,th):is(:first-child,:last-child){padding-inline:8px}
.matrix td{font-weight:700}
.matrix small{display:block}
.note{padding:14px 22px;background:#fff7e4;color:#704409;margin:14px 0;border-color:#efd9ad}
.entries{padding:10px 36px 24px}
.columns,.entry summary{display:grid;align-items:center;grid-template-columns:1fr 16% 16% 21%;gap:12px;
padding:15px 8px;text-align:right}
.columns{font-weight:600;color:var(--sub);font-size:.88rem}
.columns span:first-child,.entry .name{text-align:left}
.entry{border-top:1px solid var(--rule);scroll-margin-top:18px}
.entry summary{color:var(--ink);list-style:none;outline-offset:-2px}
.entry:target summary,.entry[open] summary{background:#f0f5ff;border-radius:9px}
.entry summary:hover{background:#e8effd}
.entry .name{display:flex;align-items:center;gap:10px}
.name svg{color:var(--blue);width:16px}
.entry[open] .name svg{transform:rotate(90deg)}
.name code{display:block;font-weight:400;font-size:.81rem;color:var(--sub);margin-top:3px}
.entry .num{font-weight:500}
.count-label{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.entry .movement{display:flex;justify-content:flex-end;align-items:baseline;gap:10px;flex-wrap:wrap}
.movement b{font-weight:700}
.explain{padding:19px 34px 26px}
.explain b{color:var(--blue);font-size:.92rem}
.explain p{margin-top:5px;color:var(--sub);max-width:74ch}
.composition{margin:17px 0 2px}
.composition th:first-child{width:40%}
.composition td{font-variant-numeric:tabular-nums}
.FAIL,.BLOCK{color:var(--red)}
.muted{color:var(--sub)}
.observations{padding:22px 36px}
.observations h2{font-size:1.2rem}
.observations p{margin-top:8px}
@media(max-width:800px){
.entries{padding:8px 14px 18px}
.note,.observations{padding:15px 20px}
.columns,.entry summary{grid-template-columns:1fr 16% 16% 19%;gap:8px}
.explain{padding:12px 16px 20px}
}
@media(max-width:620px){
.matrix{font-size:.86rem}
.matrix th:first-child{width:38%}
.entries{padding:0 16px 12px}
.columns{display:none}
.entry{border-top:none;border-bottom:1px solid var(--rule)}
.entry summary{grid-template-columns:1fr 1fr 1.35fr;text-align:left;padding:14px 4px 15px}
.entry .name{grid-column:1/-1}
.entry .name svg{width:13px}
.count-label{display:block;position:static;width:auto;height:auto;clip-path:none;
font:normal .8rem/1.6 "Malgun Gothic",sans-serif;color:var(--sub)}
.entry .movement{gap:4px;align-self:end;font-size:.9rem}
.composition th:first-child{width:31%}
.explain{padding:8px 4px 16px}
}
@media(max-width:360px){
.first{padding-inline:8px}
.composition th:first-child{width:36%}
}
@media print{
.entries{padding-inline:0}
.entry{break-inside:avoid}
.entry summary{background:white}
}
"""


def _matrix(sides):
    if None in sides:
        return ""
    rows = []
    for gate, label in _LABELS.items():
        cells = []
        for side in sides:
            check = side["checks"][gate]
            status = check["status"]
            note = "" if check["coverage_complete"] else "<small>미완료</small>"
            cells.append(f'<td class="{status}">{status}{note}</td>')
        rows.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    verdicts = "".join(
        f'<td class="{side["status"]}">{side["status"]}</td>' for side in sides
    )
    return (
        '<table class="matrix" aria-label="검사별 판정"><thead><tr>'
        '<th scope="col">검사</th><th scope="col">이전</th><th scope="col">후보</th></tr></thead>'
        f'<tbody>{"".join(rows)}<tr class="total"><th scope="row">종합 판정</th>{verdicts}</tr></tbody></table>'
    )


def _kind_table(row):
    if not row.get("kinds"):
        return ""
    rows = []
    for item in row["kinds"]:
        state = item["change"]
        before, after = (
            "—" if item[key] is None else f"{item[key]:,}"
            for key in ("baseline", "candidate")
        )
        delta = item["delta"]
        tone = row["severity"] if state in ("NEW", "INCREASED") else "muted"
        difference = f" {delta:+,}" if delta else ""
        rows.append(
            f'<tr><th scope="row">{_KIND_LABELS[item["kind"]]}</th>'
            f'<td>{before}</td><td>{after}</td><td class="{tone}">{_TEXT[state]}{difference}</td></tr>'
        )
    return (
        '<table class="composition" aria-label="개인정보 유형별 변화"><thead><tr>'
        '<th scope="col">개인정보 유형</th><th scope="col">이전</th>'
        '<th scope="col">후보</th><th scope="col">변화</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _entry(row):
    code, change, severity = row["code"], row["change"], row["severity"]
    title, action = GUIDANCE[code]
    before, after = (
        "—" if row[key] is None else f"{row[key]:,}"
        for key in ("baseline", "candidate")
    )
    delta = row["delta"]
    difference = f'<span class="num">{delta:+,}</span>' if delta else ""
    tone = "muted"
    if change in ("NEW", "INCREASED", "MIX_CHANGED"):
        tone = severity
    elif change == "WITHHELD":
        tone = "WARN"
        action = "이전과 후보의 검사 범위가 충분하고 일치하는지 확인하세요. " + action
    elif change == "ABSENT":
        action = "후보에서는 이 규칙이 보고되지 않았습니다. 개별 행이 수정됐는지는 원본에서 확인하세요."
    gate = _LABELS.get(row["gate"], "검사 범위")
    opened = " open" if change == "MIX_CHANGED" else ""
    if opened:
        action = "전체 건수는 같지만 검출된 유형별 건수가 달라졌습니다. " + action
    return f"""<details class="entry" id="change-{code}" data-change="{change}"{opened}>
<summary><span class="name"><svg viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"><path d="m4 2 4 4-4 4"/></svg>
<span>{title}<code>{code}</code></span></span>
<span class="num"><span class="count-label">이전 </span>{before}</span>
<span class="num"><span class="count-label">후보 </span>{after}</span>
<span class="movement {tone}"><b>{_TEXT[change]}</b>{difference}</span></summary>
<div class="explain"><b>{gate} · {_SEVERITIES[severity]} 규칙</b><p>{action}</p>{_kind_table(row)}</div></details>"""


def _observations(sides):
    content = []
    for name, side in zip(("이전", "후보"), sides):
        if side is None:
            continue
        codes = sorted(side["counts"])
        if codes:
            titles = " · ".join(GUIDANCE[code][0] for code in codes)
            content.append(f"<p><b>{name}</b>　{titles}</p>")
    if not content:
        return ""
    return (
        '<section class="observations"><h2>각 검사에서 확인한 항목</h2>'
        + "".join(content)
        + "</section>"
    )


def render_changes(raw):
    report = project_comparison(raw)
    sides = report["baseline"], report["candidate"]
    rows = report["rows"]
    held = report["comparison"] == "UNAVAILABLE"
    title = "비교 보류" if held else "검사 결과 비교"
    note = _REASONS.get(report["reason"], "")
    first = ""
    content = ""
    if held:
        intro = note
        note = ""
        content = _observations(sides)
    else:
        intro = (
            "두 릴리스가 같은 기준의 로컬 검사를 통과했습니다."
            if report["status"] == "PASS"
            else "두 릴리스 중 차단된 결과가 있습니다. 각 판정을 확인하세요."
        )
        if rows:
            code = rows[0]["code"]
            first = f'<a class="first" href="#change-{code}">{GUIDANCE[code][0]} · 조치 보기</a>'
            changed = sum(
                row["change"] not in ("UNCHANGED", "WITHHELD") for row in rows
            )
            withheld = sum(row["change"] == "WITHHELD" for row in rows)
            headline = f"변동 {changed}개 · 동일 {len(rows) - changed - withheld}개"
            if withheld:
                headline += f" · 보류 {withheld}개"
            content = (
                f'<div class="balance"><b>{headline}</b><p>규칙을 펼치면 조치 방법을 볼 수 있습니다.</p></div>'
                '<section class="entries" aria-label="규칙별 발생 건수">'
                '<div class="columns"><span>검사 규칙</span><span>이전</span><span>후보</span><span>건수 변화</span></div>'
                + "".join(_entry(row) for row in rows)
                + "</section>"
            )
        else:
            content = '<section class="clean"><h2>보고된 규칙 없음</h2><p>양쪽 검사에서 차단·경고·정보 항목이 없었습니다.</p></section>'
    caution = f'<p class="note">{note}</p>' if note else ""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} · InsureDataGate</title><style>{_STYLE}{_STYLE_CHANGES}</style></head><body>
<div class="mast"><div class="brand"><span class="identity">{_icon("logo")}InsureDataGate</span>
<span>릴리스 비교 · v2</span></div></div><main><div class="sheet">
<header class="{report["status"].lower()}"><div><div class="verdict"><h1>{title}</h1><strong>{report["status"]}</strong></div>
<p class="why">{intro}</p>{first}</div>{_matrix(sides)}</header>{caution}{content}</div></main>
<footer>합성 데이터 전용 · 개별 행의 수정 여부는 추적하지 않습니다. 내보내기 전에는 후보를 다시 검사합니다.</footer>
</body></html>"""
