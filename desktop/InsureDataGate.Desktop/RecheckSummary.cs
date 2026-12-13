namespace InsureDataGate.Desktop;

// Keep only the previous CLI verdict and bounded aggregate dictionaries in memory.
// In particular, no per-event evidence, pins or paths are copied into this projection.
internal sealed record RecheckSummary(string Status,
    IReadOnlyDictionary<string, InspectionReportV2.GateCheck> Checks, IReadOnlyDictionary<string, int> Counts,
    IReadOnlyDictionary<string, IReadOnlyDictionary<string, int>>? PiiCounts)
{
    public static RecheckSummary? Capture(InspectionReportV2 report)
    {
        // A blocked report intentionally has no hashes. These codes (including omitted
        // events) mean the checker could not establish a valid pinned baseline.
        if (report.Checks.Values.All(check => !check.CoverageComplete) ||
            report.Counts.Keys.Any(code => code is "V2_MANIFEST_REQUIRED" or "CONTRACT_REQUIRED" or
                "CONTRACT_PIN_INVALID" or "CONTRACT_PIN_MISMATCH" or "CONTRACT_ROLE_CONFLICT" or
                "CONTRACT_READ" or "CONTRACT_INVALID" or "CONTRACT_DATASET_MISMATCH"))
            return null;
        return new(report.Status, report.Checks, report.Counts, report.PiiCounts);
    }

    public Comparison Compare(RecheckSummary previous)
    {
        bool Complete(string gate) => Checks[gate].CoverageComplete && previous.Checks[gate].CoverageComplete;
        string Gate(string key, string label)
        {
            if (Complete(key)) return $"{label} {previous.Checks[key].Status} → {Checks[key].Status}";
            string side = Checks[key].CoverageComplete ? "직전" : previous.Checks[key].CoverageComplete ? "이번" : "양쪽";
            return $"{label} 비교 보류 ({side} 미완료)";
        }

        var codes = Counts.Keys.Union(previous.Counts.Keys, StringComparer.Ordinal)
            .Where(code => code != "CHECK_NOT_RUN").Order(StringComparer.Ordinal).ToArray();
        // Counts do not identify the affected columns, even when some locations exist.
        bool uncertainProfile = codes.Any(code => code is "CONTRACT_LOW_SAMPLE" or "CONTRACT_REQUIRED_ADDED" ||
            code.StartsWith("CONTRACT_COLUMN_", StringComparison.Ordinal));
        bool hasPii = codes.Any(code => code.StartsWith("PII_", StringComparison.Ordinal));
        bool missingKinds = hasPii && (PiiCounts is null || previous.PiiCounts is null);
        var rows = codes.SelectMany(CompareRule).OrderBy(row => row.Priority).ToArray();

        IEnumerable<RuleChange> CompareRule(string code)
        {
            string gate = InspectionReportV2.GateOf(code).ToLowerInvariant();
            if (!Complete(gate))
            {
                yield return new RuleChange(code, null, null, "이전 또는 현재 검사가 미완료여서 이 영역의 건수를 비교할 수 없습니다.");
                yield break;
            }
            if (uncertainProfile && code is "CONTRACT_NULL_CAP" or "CONTRACT_NULL_SPIKE")
            {
                yield return new RuleChange(code, null, null, "표본 부족 또는 열 변경으로 NULL 규칙의 비교 대상이 달라질 수 있습니다.");
                yield break;
            }
            int left = previous.Counts.GetValueOrDefault(code);
            int right = Counts.GetValueOrDefault(code);
            if (gate == "pii" && PiiCounts is not null && previous.PiiCounts is not null)
            {
                // Replace the parent with its disjoint kind rows. The total is still
                // calculated from the original rule counts, never by summing both.
                var prior = previous.PiiCounts.GetValueOrDefault(code);
                var current = PiiCounts.GetValueOrDefault(code);
                var kinds = (prior?.Keys ?? []).Union(current?.Keys ?? [], StringComparer.Ordinal);
                foreach (var kind in kinds.Order(StringComparer.Ordinal))
                    yield return new RuleChange(code, prior?.GetValueOrDefault(kind) ?? 0,
                        current?.GetValueOrDefault(kind) ?? 0, PiiKind: kind, RuleBefore: left, RuleAfter: right);
            }
            else yield return new RuleChange(code, left, right);
        }
        int changed = rows.Count(row => row.Before != row.After);
        int before = previous.Counts.Values.Sum();
        int after = Counts.Values.Sum();
        bool partial = !Checks.Keys.All(Complete) || uncertainProfile;
        string total = partial ? "총계 비교 보류"
            : before == after ? $"총 {after:N0}건 유지" : $"총 {before:N0}건 → {after:N0}건";
        string gates = string.Join("   ·   ", Gate("integrity", "무결성"), Gate("pii", "개인정보"), Gate("contract", "계약"));
        if (uncertainProfile) gates += "\nNULL 규칙 비교 보류 (표본·열 구성)";
        if (missingKinds) gates += "\n개인정보 유형 비교 보류 (유형 집계 없음)";
        string scope = partial ? "비교 범위 내 변동" : hasPii && !missingKinds ? "유형 포함 변동" : "변동 규칙";
        return new($"{previous.Status} → {Status}    {total}   ·   {scope} {changed:N0}개", gates, rows);
    }

    public sealed record Comparison(string Summary, string Gates, RuleChange[] Rows);
}

internal sealed record RuleChange(string Code, int? Before, int? After, string? Limitation = null,
    string? PiiKind = null, int? RuleBefore = null, int? RuleAfter = null)
{
    public string DisplayName => PiiKind is null ? Code : $"{PiiTally.KindName(PiiKind)}\n{Code}";
    public string Label => Limitation is not null ? "보류" : Before == After ? "동일" :
        Before == 0 ? "신규" : After == 0 ? "미검출" : After > Before ? "증가" : "감소";
    public string? Emphasis => Label is "신규" or "증가" ? InspectionReportV2.Severity(Code) : null;
    public int Priority => Emphasis switch
    {
        "FAIL" => 0,
        "WARN" => 1,
        "INFO" => 2,
        _ when Label == "보류" => 3,
        _ when Label == "동일" => 5,
        _ => 4
    };

    public string Evidence()
    {
        string counts = Limitation ?? $"직전 {Before:N0}건  →  이번 {After:N0}건";
        if (PiiKind is not null) counts += $"\n규칙 전체 {RuleBefore:N0}건 → {RuleAfter:N0}건";
        string subject = PiiKind is null ? "이 규칙" : "이 유형";
        string note = Label switch
        {
            "미검출" => $"이번 검사에서 {subject}의 보고 건수가 0입니다. 이전 행의 수정 여부는 따로 확인하세요.",
            "신규" => $"직전 검사에서는 {subject}이 보고되지 않았습니다. 이번 검사에서 발견한 위치를 검토하세요.",
            "동일" => "보고 건수가 같아도 해당하는 행이 달라질 수 있습니다.",
            "증가" or "감소" => $"현재 검사 항목에서 {subject}이 보고된 위치와 조치를 확인하세요.",
            _ => "두 검사의 범위와 기준을 확인한 뒤 같은 조건으로 다시 검사하세요."
        };
        return $"{DisplayName}   ·   {Label}\n\n{counts}\n\n{note}";
    }
}
