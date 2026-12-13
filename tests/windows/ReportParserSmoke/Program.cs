using System.Text.Json;
using System.Text.Json.Nodes;
using InsureDataGate.Desktop;

const string ManifestHash = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const string ContractHash = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
const string SyntheticMarker = "fixture@example.invalid";

var pass = JsonNode.Parse($$"""
    {
      "schema_version":"insuredatagate.report.v2", "status":"PASS",
      "checks":{
        "integrity":{"status":"PASS","coverage_complete":true},
        "pii":{"status":"PASS","coverage_complete":true},
        "contract":{"status":"PASS","coverage_complete":true}
      },
      "events":[], "counts":{}, "omitted_events":0,
      "manifest_sha256":"{{ManifestHash}}", "contract_sha256":"{{ContractHash}}",
      "policy_version":"insuredatagate.policy.v1"
    }
    """)!.AsObject();
var block = Copy(pass);
block["status"] = "BLOCK";
block["checks"]!["pii"]!["status"] = "FAIL";
block["manifest_sha256"] = null;
block["contract_sha256"] = null;
block["counts"]!["PII_UNMASKED"] = 1;
block["events"]!.AsArray().Add(JsonNode.Parse("""
    {"gate":"PII","code":"PII_UNMASKED","severity":"FAIL","kind":"EMAIL",
     "location":"cases[7].attributes[2]","summary":"[REDACTED:EMAIL]"}
    """));

var livePass = InspectionReportV2.Parse(pass.ToJsonString(), live: true);
Check(livePass.CanExport(0, ContractHash), "live PASS enables the pinned export");
Check(!livePass.CanExport(1, ContractHash), "nonzero process exit cannot certify PASS");
Check(!livePass.CanExport(0, ManifestHash), "a different contract cannot certify PASS");
var savedPass = InspectionReportV2.Parse(pass.ToJsonString(), live: false);
Check(!savedPass.CanExport(0, ContractHash), "saved PASS cannot certify export");
var saved = JsonNode.Parse(savedPass.ToArchiveJson())!;
Check(saved["manifest_sha256"] is null && saved["contract_sha256"] is null,
    "archiving removes both live hashes");
Check(InspectionReportV2.Parse(saved.ToJsonString(), live: false).Status == "PASS",
    "archived PASS retains its review status");
Reject(saved.ToJsonString(), live: true);
var liveBlock = InspectionReportV2.Parse(block.ToJsonString(), live: true);
Check(!liveBlock.CanExport(0, ContractHash) && liveBlock.Events[0].Summary == "[REDACTED:EMAIL]",
    "BLOCK preserves only the approved summary");

Reject(pass.ToJsonString().Replace("\"status\":\"PASS\",", "\"status\":\"PASS\",\"status\":\"PASS\",",
    StringComparison.Ordinal));
var untrusted = Copy(block);
untrusted["events"]![0]!["summary"] = SyntheticMarker;
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["events"]![0]!["extra"] = SyntheticMarker;
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["unexpected"] = SyntheticMarker;
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["events"]![0]!["location"] = "cases[10001].attributes[1]";
Reject(untrusted.ToJsonString());
untrusted["events"]![0]!["location"] = "cases[1].attributes[65]";
Reject(untrusted.ToJsonString());
untrusted["events"]![0]!["location"] = $"cases[1].{SyntheticMarker}";
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["counts"]!["PII_UNMASKED"] = 2;
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["checks"]!["pii"]!["status"] = "PASS";
Reject(untrusted.ToJsonString());
untrusted = Copy(pass);
untrusted["checks"]!["contract"]!["coverage_complete"] = false;
Reject(untrusted.ToJsonString());
untrusted = Copy(block);
untrusted["omitted_events"] = 1_000_000_000;
untrusted["counts"]!["PII_UNMASKED"] = 1_000_000_001;
Reject(untrusted.ToJsonString());
Reject(pass.ToJsonString() + new string(' ', 1024 * 1024));

var capped = Copy(block);
for (int index = 1; index < 200; index++)
    capped["events"]!.AsArray().Add(block["events"]![0]!.DeepClone());
capped["counts"]!["PII_UNMASKED"] = 201;
capped["omitted_events"] = 1;
Check(InspectionReportV2.Parse(capped.ToJsonString(), live: false).OmittedEvents == 1,
    "matching omitted count is accepted");
Check(!JsonNode.Parse(liveBlock.ToArchiveJson())!.AsObject().ContainsKey("pii_counts"),
    "A legacy report never fabricates a breakdown.");
var detailed = Copy(capped);
detailed["pii_counts"] = JsonNode.Parse("""{"PII_UNMASKED":{"EMAIL":200,"KR_MOBILE":1}}""");
var typed = InspectionReportV2.Parse(detailed.ToJsonString(), live: true);
var typedArchive = JsonNode.Parse(typed.ToArchiveJson())!;
Check(JsonNode.DeepEquals(typedArchive["pii_counts"], detailed["pii_counts"]),
    "Kind counts survive archiving even when every coordinate for one kind was omitted.");
Check(!InspectionReportV2.Parse(typedArchive.ToJsonString(), false).CanExport(0, ContractHash),
    "A breakdown cannot enable archive export.");
var empty = Copy(pass);
empty["pii_counts"] = new JsonObject();
var emptyArchive = JsonNode.Parse(InspectionReportV2.Parse(empty.ToJsonString(), true).ToArchiveJson())!;
Check(emptyArchive["pii_counts"] is JsonObject { Count: 0 } && emptyArchive["manifest_sha256"] is null &&
      emptyArchive["contract_sha256"] is null, "Explicit empty counts and redacted hashes survive archiving.");
foreach (string malformed in new[]
{
    "null", "[]", "{}", """{"PII_UNMASKED":null}""", """{"PII_UNMASKED":{}}""",
    """{"PII_UNMASKED":{"EMAIL":199,"KR_MOBILE":2}}""",
    """{"PII_UNMASKED":{"EMAIL":201,"PAN":1}}""",
    """{"PII_UNMASKED":{"EMAIL":200,"EXTRA":1}}""",
    """{"PII_UNMASKED":{"EMAIL":201},"PII_MASK_INVALID":{"PAN":1}}""",
    """{"PII_UNMASKED":{"EMAIL":201},"OTHER":{"PAN":1}}""",
    """{"PII_UNMASKED":{"EMAIL":201,"PAN":0}}""",
    """{"PII_UNMASKED":{"EMAIL":202,"PAN":-1}}""",
    """{"PII_UNMASKED":{"EMAIL":200,"PAN":true}}""",
    """{"PII_UNMASKED":{"EMAIL":200,"PAN":1.0}}""",
    """{"PII_UNMASKED":{"EMAIL":1000000001}}""",
    """{"PII_UNMASKED":{"EMAIL":200,"EMAIL":1}}""",
    """{"PII_UNMASKED":{"EMAIL":201},"PII_UNMASKED":{"EMAIL":201}}""",
    """{"PII_UNMASKED":{"EMAIL":201},"PII_SUSPECTED":{"EMAIL":1}}"""
})
    Reject(capped.ToJsonString().Insert(1, $"\"pii_counts\":{malformed},"));
Reject(detailed.ToJsonString().Insert(1, "\"pii_counts\":{},"));
var suspect = Copy(detailed);
suspect["counts"]!["PII_SUSPECTED"] = 1;
suspect["omitted_events"] = 2;
suspect["pii_counts"]!["PII_SUSPECTED"] = new JsonObject { ["EMAIL"] = 1 };
Reject(suspect.ToJsonString(), live: true);
suspect["pii_counts"]!["PII_SUSPECTED"] = new JsonObject { ["KR_ACCOUNT"] = 1 };
Check(InspectionReportV2.Parse(suspect.ToJsonString(), false).OmittedEvents == 2,
    "A valid account warning may have no retained location.");
capped["events"]!.AsArray().Add(block["events"]![0]!.DeepClone());
capped["omitted_events"] = 0;
Reject(capped.ToJsonString());

var missing = Copy(block);
missing["checks"]!["pii"]!["status"] = "PASS";
missing["checks"]!["integrity"]!["status"] = "FAIL";
missing["counts"] = new JsonObject { ["MISSING_GOLD"] = 1 };
missing["events"]![0] = JsonNode.Parse("""
    {"gate":"INTEGRITY","code":"MISSING_GOLD","severity":"FAIL","location":"gold","summary":"MISSING_GOLD"}
    """);
Check(InspectionReportV2.Parse(missing.ToJsonString(), live: false).Events[0].Location == "gold",
    "An old archived MISSING_GOLD can point at the whole table.");
untrusted = Copy(block);
untrusted["events"]![0]!["location"] = "gold";
Reject(untrusted.ToJsonString());

var spike = Copy(missing);
spike["checks"]!["integrity"]!["status"] = "PASS";
spike["checks"]!["contract"]!["status"] = "FAIL";
spike["counts"] = new JsonObject { ["CONTRACT_NULL_SPIKE"] = 1 };
spike["events"]![0] = JsonNode.Parse("""
    {"gate":"CONTRACT","code":"CONTRACT_NULL_SPIKE","severity":"FAIL",
     "location":"candidate.cases.columns[1]","summary":"CONTRACT_NULL_SPIKE",
     "metrics":{"baseline_rows":30,"baseline_nulls":0,"candidate_rows":30,"candidate_nulls":3}}
    """);
Check(InspectionReportV2.Parse(spike.ToJsonString(), live: false).Events[0].Metrics?.CandidateNulls == 3,
    "The exact 10 percentage point boundary is a spike.");
var metrics = spike["events"]![0]!["metrics"]!;
metrics["baseline_rows"] = 29;
Reject(spike.ToJsonString());
metrics["baseline_rows"] = 30;
metrics["candidate_rows"] = 29;
Reject(spike.ToJsonString());
metrics["candidate_rows"] = 31;
Reject(spike.ToJsonString());
metrics["candidate_rows"] = 30;
metrics["baseline_nulls"] = 1;
Reject(spike.ToJsonString());

var cap = Copy(spike);
cap["counts"] = new JsonObject { ["CONTRACT_NULL_CAP"] = 1 };
cap["events"]![0]!["code"] = "CONTRACT_NULL_CAP";
cap["events"]![0]!["summary"] = "CONTRACT_NULL_CAP";
var capMetrics = cap["events"]![0]!["metrics"]!;
capMetrics["candidate_rows"] = 29;
Check(InspectionReportV2.Parse(cap.ToJsonString(), live: false).Events[0].Metrics?.CandidateRows == 29,
    "The absolute cap applies even with small samples.");
capMetrics["baseline_rows"] = 10;
capMetrics["candidate_rows"] = 30;
Reject(cap.ToJsonString());
capMetrics["candidate_rows"] = 31;
Reject(cap.ToJsonString());

foreach (string path in args)
{
    var live = InspectionReportV2.Parse(File.ReadAllText(path), live: true);
    var archive = InspectionReportV2.Parse(live.ToArchiveJson(), live: false);
    Check(archive.Status == live.Status && !archive.CanExport(0, live.ContractSha256),
        "checker output survives archive round-trip without eligibility");
}

Console.WriteLine("Report parser smoke passed.");

static JsonObject Copy(JsonObject source) => source.DeepClone().AsObject();

static void Check(bool condition, string name)
{
    if (!condition) throw new InvalidOperationException(name);
}

static void Reject(string json, bool live = false)
{
    try { InspectionReportV2.Parse(json, live); }
    catch (InvalidDataException) { return; }
    catch (JsonException) { return; }
    throw new InvalidOperationException("An invalid report was accepted.");
}
