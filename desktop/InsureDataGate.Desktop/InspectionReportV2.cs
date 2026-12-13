using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace InsureDataGate.Desktop;

internal sealed class InspectionReportV2
{
    public const string SchemaVersion = "insuredatagate.report.v2";
    private const string PolicyVersion = "insuredatagate.policy.v1";
    private const int ReportByteLimit = 1024 * 1024;
    private const int DetailLimit = 200;
    private const int CountLimit = 1_000_000_000;
    private const int RowLimit = 10_000;
    private const string NotRunCode = "CHECK_NOT_RUN";
    private static readonly string[] GateNames = ["integrity", "pii", "contract"];
    private static readonly HashSet<string> Kinds = new(StringComparer.Ordinal)
        { "KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL" };

    // The public report is a separate trust boundary from the checker process.
    private static readonly Dictionary<string, HashSet<string>> Codes = new(StringComparer.Ordinal)
    {
        ["integrity"] = CodeSet("""
            CHECK_NOT_RUN DUPLICATE_CASE DUPLICATE_GOLD DUPLICATE_ROLE DUPLICATE_SOURCE
            EMPTY_SPLIT FILE_READ GOLD_APPROVAL GROUP_LEAKAGE HASH_MISMATCH INPUT_LEAKAGE INVALID_JSON
            INVALID_JSONL INVALID_UTF8 MISSING_GOLD RECORD_COUNT SCHEMA SELF_REVIEW SOURCE_APPROVAL
            SOURCE_REFERENCE UNMATCHED_GOLD UNSAFE_PATH V2_MANIFEST_REQUIRED
            """),
        ["contract"] = CodeSet("""
            CHECK_NOT_RUN CONTRACT_COLUMN_ADDED CONTRACT_COLUMN_CHANGED CONTRACT_COLUMN_REMOVED
            CONTRACT_COLUMNS_INVALID CONTRACT_DATASET_MISMATCH CONTRACT_INVALID CONTRACT_LOW_SAMPLE
            CONTRACT_NULL_CAP CONTRACT_NULL_REQUIRED CONTRACT_NULL_SPIKE CONTRACT_PIN_INVALID CONTRACT_PIN_MISMATCH
            CONTRACT_READ CONTRACT_REQUIRED CONTRACT_REQUIRED_ADDED CONTRACT_ROLE_CONFLICT CONTRACT_ROW_SHAPE
            CONTRACT_VALUE_TYPE
            """),
        ["pii"] = CodeSet("CHECK_NOT_RUN PII_MASK_INVALID PII_SUSPECTED PII_UNMASKED"),
    };
    private static readonly HashSet<string> AllCodes = new(Codes.Values.SelectMany(codes => codes), StringComparer.Ordinal);

    private const string Source = @"\[(?<source>[1-9][0-9]{0,6})\]";
    private const string Row = @"\[(?<row>[1-9][0-9]{0,6})\]";
    private const string Column = @"\[(?<column>[1-9][0-9]{0,6})\]";
    private const string Index = @"\[(?<index>[1-9][0-9]{0,6})\]";
    private const string Keys = "keys" + Index;
    private const string FileReference = "(?:path|sha256|" + Keys + ")";
    private static readonly Regex LocationPattern = new(
        @"\A(?:manifest(?:\.(?:schema_version|dataset_id|version|synthetic|columns|" + Keys +
        @"|(?:cases|gold)(?:\." + FileReference + @")?|sources(?:" + Source + @"(?:\.(?:" + FileReference +
        @"|source_id|license|status|approved_by))?)?))?|contract|sources" + Source + @"\.lines" + Index +
        @"|(?:cases|gold)" + Row + @"(?:\.(?:case_id|group_id|split|source_ids|input|created_by|expected|review_status|" +
        @"reviewed_by|attributes(?:" + Column + ")?|" + Keys + @"))?|(?:baseline|candidate)\.(?:cases|gold)\.columns" + Column +
        @"|counts\.(?:train|validation|test)" +
        @"|checks\.(?:integrity|pii|contract(?:\.(?:cases|gold))?|source_references|split_coverage|case_gold_coverage))\z",
        RegexOptions.CultureInvariant | RegexOptions.NonBacktracking);
    private static readonly JsonSerializerOptions ArchiveOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true,
    };

    private readonly bool live;
    public string Status { get; }
    public IReadOnlyDictionary<string, GateCheck> Checks { get; }
    public IReadOnlyList<Finding> Events { get; }
    public IReadOnlyDictionary<string, int> Counts { get; }
    public IReadOnlyDictionary<string, IReadOnlyDictionary<string, int>>? PiiCounts { get; private init; }
    public int OmittedEvents { get; }
    public string? ManifestSha256 { get; }
    public string? ContractSha256 { get; }

    private InspectionReportV2(string status, Dictionary<string, GateCheck> checks, Finding[] events,
        SortedDictionary<string, int> counts, int omitted, string? manifest, string? contract, bool live)
    {
        Status = status;
        Checks = checks;
        Events = events;
        Counts = counts;
        OmittedEvents = omitted;
        ManifestSha256 = live ? manifest : null;
        ContractSha256 = live ? contract : null;
        this.live = live;
    }

    public static InspectionReportV2 Parse(string json, bool live)
    {
        if (Encoding.UTF8.GetByteCount(json) > ReportByteLimit) throw Invalid();
        using var document = JsonDocument.Parse(json, new JsonDocumentOptions { MaxDepth = 12 });
        try
        {
            string[] keys = ["schema_version", "status", "checks", "events", "counts",
                "omitted_events", "manifest_sha256", "contract_sha256", "policy_version"];
            bool hasKinds = document.RootElement.TryGetProperty("pii_counts", out var breakdown);
            var root = Object(document.RootElement, hasKinds ? [.. keys, "pii_counts"] : keys);
            if (String(root["schema_version"]) != SchemaVersion || String(root["policy_version"]) != PolicyVersion)
                throw Invalid();
            string status = String(root["status"]);
            var checks = ReadChecks(root["checks"]);
            bool passed = status == "PASS";
            if (status is not ("PASS" or "BLOCK") || passed != checks.Values.All(check => check.Status == "PASS"))
                throw Invalid();
            string? manifest = ReadHash(root["manifest_sha256"]);
            string? contract = ReadHash(root["contract_sha256"]);
            if (!passed && (manifest is not null || contract is not null) ||
                passed && ((manifest is null) != (contract is null) || live && manifest is null))
                throw Invalid();

            var counts = ReadCounts(root["counts"]);
            int omitted = Integer(root["omitted_events"], 0, CountLimit);
            if (root["events"].ValueKind != JsonValueKind.Array || root["events"].GetArrayLength() > DetailLimit)
                throw Invalid();
            var events = root["events"].EnumerateArray().Select(ReadFinding).ToArray();
            ValidateCounts(checks, counts, events, omitted);
            return new InspectionReportV2(status, checks, events, counts, omitted, manifest, contract, live)
            {
                PiiCounts = hasKinds ? ReadPiiCounts(breakdown, counts, events) : null
            };
        }
        catch (InvalidOperationException)
        {
            throw Invalid();
        }
    }

    public bool CanExport(int exitCode, string? expectedContractSha256) =>
        live && exitCode == 0 && Status == "PASS" && ManifestSha256 is not null &&
        ContractSha256 is not null && ContractSha256 == expectedContractSha256;

    public string ToArchiveJson()
    {
        var archive = JsonSerializer.SerializeToNode(new
        {
            SchemaVersion, Status, Checks, Events, Counts, OmittedEvents,
            ManifestSha256 = (string?)null, ContractSha256 = (string?)null, PolicyVersion,
        }, ArchiveOptions)!;
        if (PiiCounts is not null) archive["pii_counts"] = JsonSerializer.SerializeToNode(PiiCounts);
        return archive.ToJsonString(ArchiveOptions);
    }

    public static bool IsHash(string value) => value.Length == 64 &&
        value.All(character => character is >= '0' and <= '9' or >= 'a' and <= 'f');

    private static Dictionary<string, GateCheck> ReadChecks(JsonElement value)
    {
        var fields = Object(value, GateNames);
        return GateNames.ToDictionary(gate => gate, gate =>
        {
            var check = Object(fields[gate], "status", "coverage_complete");
            string status = String(check["status"]);
            bool complete = check["coverage_complete"].ValueKind switch
            {
                JsonValueKind.True => true,
                JsonValueKind.False => false,
                _ => throw Invalid(),
            };
            if (status is not ("PASS" or "FAIL" or "NOT_RUN") || status == "PASS" && !complete ||
                status == "NOT_RUN" && complete)
                throw Invalid();
            return new GateCheck(status, complete);
        }, StringComparer.Ordinal);
    }

    private static SortedDictionary<string, int> ReadCounts(JsonElement value)
    {
        if (value.ValueKind != JsonValueKind.Object) throw Invalid();
        var counts = new SortedDictionary<string, int>(StringComparer.Ordinal);
        foreach (var property in value.EnumerateObject())
        {
            if (!AllCodes.Contains(property.Name) || !counts.TryAdd(property.Name, Integer(property.Value, 1, CountLimit)))
                throw Invalid();
        }
        return counts;
    }

    private static IReadOnlyDictionary<string, IReadOnlyDictionary<string, int>> ReadPiiCounts(
        JsonElement value, SortedDictionary<string, int> counts, Finding[] events)
    {
        string[] required = counts.Keys.Where(code => code.StartsWith("PII_", StringComparison.Ordinal)).ToArray();
        var fields = Object(value, required);
        var result = new SortedDictionary<string, IReadOnlyDictionary<string, int>>(StringComparer.Ordinal);
        foreach (var code in required)
        {
            var kinds = new SortedDictionary<string, int>(StringComparer.Ordinal);
            foreach (var entry in fields[code].EnumerateObject())
            {
                if (!Kinds.Contains(entry.Name) || code == "PII_SUSPECTED" && entry.Name != "KR_ACCOUNT" ||
                    !kinds.TryAdd(entry.Name, Integer(entry.Value, 1, CountLimit)))
                    throw Invalid();
            }
            if (kinds.Values.Sum(count => (long)count) != counts[code]) throw Invalid();
            foreach (var retained in events.Where(item => item.Code == code).GroupBy(item => item.Kind!))
                if (retained.Count() > kinds.GetValueOrDefault(retained.Key)) throw Invalid();
            result.Add(code, kinds);
        }
        return result;
    }

    private static void ValidateCounts(Dictionary<string, GateCheck> checks, SortedDictionary<string, int> counts,
        Finding[] events, int omitted)
    {
        long total = counts.Values.Sum(count => (long)count);
        if (total > CountLimit || omitted != total - events.Length || events.Length != Math.Min(total, DetailLimit))
            throw Invalid();

        if (counts.ContainsKey(NotRunCode) != checks.Values.Any(check => !check.CoverageComplete)) throw Invalid();
        foreach (var (gate, check) in checks)
        {
            bool failed = Codes[gate].Any(code => code != NotRunCode && Severity(code) == "FAIL" && counts.ContainsKey(code));
            if (failed != (check.Status == "FAIL")) throw Invalid();
        }

        var displayed = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (var item in events)
        {
            int count = displayed.GetValueOrDefault(item.Code) + 1;
            if (count > counts.GetValueOrDefault(item.Code) || item.Code == NotRunCode &&
                checks[item.Gate.ToLowerInvariant()].CoverageComplete)
                throw Invalid();
            displayed[item.Code] = count;
        }
    }

    private static Finding ReadFinding(JsonElement value)
    {
        if (value.ValueKind != JsonValueKind.Object || !value.TryGetProperty("code", out var rawCode)) throw Invalid();
        string code = String(rawCode);
        bool pii = code.StartsWith("PII_", StringComparison.Ordinal);
        bool hasMetrics = code is "CONTRACT_NULL_CAP" or "CONTRACT_NULL_SPIKE";
        var fields = pii ? Object(value, "gate", "code", "severity", "location", "summary", "kind") :
            hasMetrics ? Object(value, "gate", "code", "severity", "location", "summary", "metrics") :
            Object(value, "gate", "code", "severity", "location", "summary");
        string gate = String(fields["gate"]);
        string severity = Severity(code);
        string? kind = pii ? String(fields["kind"]) : null;
        string summary = pii ? $"[REDACTED:{kind}]" : code;
        string location = String(fields["location"]);
        if (gate is not ("INTEGRITY" or "PII" or "CONTRACT") || !Codes[gate.ToLowerInvariant()].Contains(code) ||
            String(fields["severity"]) != severity || kind is not null && !Kinds.Contains(kind) ||
            String(fields["summary"]) != summary ||
            (!IsLocation(location) && !(code == "MISSING_GOLD" && location == "gold")))
            throw Invalid();
        var metrics = hasMetrics ? ReadMetrics(fields["metrics"]) : null;
        if (metrics is not null)
        {
            long change = metrics.CandidateNulls * metrics.BaselineRows - metrics.BaselineNulls * metrics.CandidateRows;
            // The baseline must satisfy its cap. Both published violations require an increase.
            if (change <= 0 || code == "CONTRACT_NULL_SPIKE" &&
                (metrics.BaselineRows < 30 || metrics.CandidateRows < 30 ||
                 10 * change < metrics.CandidateRows * metrics.BaselineRows))
                throw Invalid();
        }
        return new Finding(gate, code, severity, location, summary, kind, metrics);
    }

    private static NullMetrics ReadMetrics(JsonElement value)
    {
        var fields = Object(value, "baseline_rows", "baseline_nulls", "candidate_rows", "candidate_nulls");
        int baseline = Integer(fields["baseline_rows"], 1, RowLimit);
        int candidate = Integer(fields["candidate_rows"], 1, RowLimit);
        return new NullMetrics(baseline, Integer(fields["baseline_nulls"], 0, baseline),
            candidate, Integer(fields["candidate_nulls"], 0, candidate));
    }

    private static bool IsLocation(string value)
    {
        if (value.Length > 100) return false;
        var match = LocationPattern.Match(value);
        return match.Success && InRange("source", 100) && InRange("row", RowLimit) &&
            InRange("column", 64) && InRange("index", 1_048_576);

        bool InRange(string group, int maximum) => !match.Groups[group].Success ||
            int.Parse(match.Groups[group].ValueSpan, CultureInfo.InvariantCulture) <= maximum;
    }

    private static Dictionary<string, JsonElement> Object(JsonElement value, params string[] keys)
    {
        if (value.ValueKind != JsonValueKind.Object) throw Invalid();
        var result = new Dictionary<string, JsonElement>(StringComparer.Ordinal);
        foreach (var property in value.EnumerateObject())
        {
            if (!keys.Contains(property.Name, StringComparer.Ordinal) || !result.TryAdd(property.Name, property.Value))
                throw Invalid();
        }
        if (result.Count != keys.Length) throw Invalid();
        return result;
    }

    private static string String(JsonElement value) => value.ValueKind == JsonValueKind.String
        ? value.GetString()! : throw Invalid();

    private static int Integer(JsonElement value, int minimum, int maximum) =>
        value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out int result) && result >= minimum && result <= maximum
            ? result : throw Invalid();

    private static string? ReadHash(JsonElement value) => value.ValueKind == JsonValueKind.Null
        ? null : String(value) is var digest && IsHash(digest) ? digest : throw Invalid();

    private static HashSet<string> CodeSet(string text) => new(text.Split((char[]?)null,
        StringSplitOptions.RemoveEmptyEntries), StringComparer.Ordinal);

    internal static string GateOf(string code) => code == NotRunCode ? "" :
        GateNames.Single(gate => Codes[gate].Contains(code)).ToUpperInvariant();

    internal static string Severity(string code) => code switch
    {
        "CONTRACT_COLUMN_ADDED" or "CONTRACT_LOW_SAMPLE" => "INFO",
        "PII_SUSPECTED" => "WARN",
        _ => "FAIL",
    };

    private static InvalidDataException Invalid() => new("Invalid inspection report.");

    public sealed record GateCheck(string Status, bool CoverageComplete);
    public sealed record NullMetrics(int BaselineRows, int BaselineNulls, int CandidateRows, int CandidateNulls);
    public sealed record Finding(string Gate, string Code, string Severity, string Location, string Summary,
        [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] string? Kind,
        [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] NullMetrics? Metrics);
}
