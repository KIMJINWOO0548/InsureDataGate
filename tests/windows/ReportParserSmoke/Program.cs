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
capped["events"]!.AsArray().Add(block["events"]![0]!.DeepClone());
capped["omitted_events"] = 0;
Reject(capped.ToJsonString());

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
