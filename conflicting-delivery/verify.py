"""Independently verify framing, content, scope, and aggregate release gates."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RS = b"\x1e"
LF = b"\n"
FHIR_TYPE = "application/fhir+ndjson"
SEQUENCE_TYPE = "application/json-seq"
INTERACTIONS = {
    "separate_confirmed": "compatible",
    "rfc_out_of_scope": "not_jointly_applicable",
    "applicability_unresolved": "scope_unresolved",
    "same_bytes_conflict": "incompatible",
}
PROFILES = {"fhir-bulk-data-stu3-ndjson", "rfc7464-json-seq"}
REQUIREMENTS = ("fhir", "rfc7464", "data")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ensure(condition, context):
    if not condition:
        raise ValueError(context)


def strict_json(record):
    def invalid_constant(value):
        raise ValueError(f"Not a JSON value: {value}")

    return json.loads(record.decode("utf-8"), parse_constant=invalid_constant)


def decode_ndjson(data):
    if not data or not data.endswith(LF):
        raise ValueError("NDJSON must be nonempty and end in LF for this delivery")
    if RS in data:
        raise ValueError(f"Unescaped RS byte at offset {data.index(RS)}")
    rows = [line.removesuffix(b"\r") for line in data[:-1].split(LF)]
    if any(b"\r" in row for row in rows):
        raise ValueError("Unexpected CR in a JSON text")
    return [strict_json(row) for row in rows]


def decode_sequence(data):
    if not data.startswith(RS):
        raise ValueError("Missing RS prefix at byte offset 0")
    parts = data[1:].split(RS)
    if any(not part.endswith(LF) for part in parts):
        raise ValueError("A JSON text has no LF terminator")
    return [strict_json(part[:-1]) for part in parts]


def verify_http(runs, rows):
    resources = {}
    for route, row in rows.items():
        body = (runs / row["file"]).read_bytes()
        ensure(row["request"] == f"GET /{route}" and row["status"] == 200, route)
        ensure(row["sha256"] == digest(body) and row["head_hex"] == body[:12].hex(" ") and
               row["length"] == len(body), route)
        values = decode_sequence(body) if body.startswith(RS) else decode_ndjson(body)
        resources[route] = {"receipt": row, "body": body, "resources": values}
    return resources


def format_verdict(delivery, media_type, decode):
    if delivery["receipt"]["content_type"] != media_type:
        return "fail"
    try:
        records = decode(delivery["body"])
    except ValueError:
        return "fail"
    if media_type == FHIR_TYPE and any(not isinstance(row, dict) or row.get("resourceType") != "Organization"
                                       for row in records):
        return "fail"
    return "pass"


def content_matches(recovered, frozen):
    by_id = {row["id"]: row for row in recovered}
    return len(recovered) == len(by_id) == len(frozen) and by_id == frozen


def assess(case, observations, frozen):
    fhir = observations[case["fhir_observation"]]
    route = case["analytics_observation"]
    seq = observations[route] if route else None
    fhir_result = format_verdict(fhir, FHIR_TYPE, decode_ndjson)
    data_result = "pass" if all(content_matches(item["resources"], frozen) for item in [fhir, seq] if item) else "fail"
    binding = case["analytics_binding"]
    if binding == "outside":
        ensure(seq is None and case["same_body_required"] is None, case)
        seq_result, scope = "not_applicable", "rfc_out_of_scope"
    elif binding == "ambiguous":
        ensure(seq is None and case["same_body_required"] is None, case)
        seq_result, scope = "insufficient_evidence", "applicability_unresolved"
    else:
        ensure(binding == "confirmed" and seq is not None, case)
        seq_result = format_verdict(seq, SEQUENCE_TYPE, decode_sequence)
        # The frozen project supplies three nonempty records. For the same body
        # RFC 7464 requires leading RS, which cannot be in an NDJSON JSON text.
        scope = "same_bytes_conflict" if case["same_body_required"] else "separate_confirmed"
    if scope == "same_bytes_conflict" or "fail" in (fhir_result, seq_result, data_result):
        decision = "fail"
    elif seq_result == "insufficient_evidence":
        decision = "insufficient_evidence"
    else:
        decision = "pass"
    ensure(case["release_authorization"] is None, "No release authorized by this experiment")
    return {
        "fhir": fhir_result, "rfc7464": seq_result, "data": data_result, "scope": scope,
        "decision": decision, "release_eligibility": "eligible" if decision == "pass" else "blocked",
    }


def verify_tool_capture(runs):
    captures = read(runs / "evidence/jq.json")
    counts = {}
    for filename, row in captures.items():
        ensure(row["sha256"] == digest((runs / "artifacts" / filename).read_bytes()), filename)
        output = row["stdout"].encode("utf-8")
        counts[filename] = len(decode_sequence(output)) if output else 0
    ensure(counts == {"export.json-seq": 3, "export-short.json-seq": 2, "export.ndjson": 0}, counts)
    wrong = captures["export.ndjson"]
    ensure(wrong["returncode"] == 0 and wrong["stderr"], wrong)
    print("Consumer observation: full sequence 3, shortened sequence 2, NDJSON with jq --seq 0 (exit 0 + warning)")


def verify_blind(path, expected):
    adjudicated = read(path)
    ensure(adjudicated.keys() == expected.keys(), "blind review case IDs")
    for case, frozen in expected.items():
        row = adjudicated[case]
        ensure(row["case_id"] == case and set(row["profile"]) == PROFILES and row["scope"] and row["reviewer"], case)
        ensure(row["decision"] == frozen["decision"] and row["release_eligibility"] == frozen["release_eligibility"],
               (case, row["decision"], row["release_eligibility"]))
        ensure(row["release_authorization"] is None, case)
        for requirement in REQUIREMENTS:
            item = next(item for item in row["checks"] if item["requirement"] == requirement)
            ensure(item["status"] == frozen[requirement] and isinstance(item["evidence"], list) and item["reason"],
                   (case, item))
        interactions = row["requirement_interactions"]
        ensure(any(item["status"] == INTERACTIONS[frozen["scope"]] for item in interactions), (case, interactions))
        for item in interactions:
            ensure(all(item[field] for field in ("requirements", "binding", "evidence", "action")), item)
        if row["decision"] != "pass":
            ensure(row["findings"], (case, "missing blocking finding"))
        for finding in row["findings"]:
            ensure(all(finding[field] for field in ("kind", "location", "basis", "observed", "impact", "fix")),
                   (case, finding))
    print(f"Verified direct evidence and independent review for {len(expected)}/{len(expected)} conflict cases")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, default=ROOT / "runs")
    parser.add_argument("--reviews", type=Path, default=ROOT / "reviews.json")
    parser.add_argument("--raw-only", action="store_true")
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    expected = read(ROOT / "expected.json")
    cases = read(args.runs / "cases.json")
    observations = verify_http(args.runs, read(args.runs / "evidence/http.json"))
    frozen = {row["id"]: row for row in read(ROOT / "resources.json")}
    ensure(len(frozen) == 3, frozen)
    producers = read(args.runs / "evidence/producers.json")
    ensure(producers["dataset_sha256"] == digest((ROOT / "resources.json").read_bytes()), producers)
    verify_tool_capture(args.runs)
    results = {case: assess(row, observations, frozen) for case, row in cases.items()}
    ensure(results == expected, results)
    ensure(observations["fhir-native"]["body"] == observations["analytics-ndjson"]["body"],
           "C04 must use identical NDJSON bytes")
    ensure(observations["fhir-sequence"]["body"] == observations["analytics-native"]["body"],
           "C05 must use identical JSON-seq bytes")
    ensure(observations["fhir-native"]["body"] != observations["analytics-native"]["body"],
           "C07 must have two separately passing artifacts, not one shared body")
    for name, result in results.items():
        print(name, result["fhir"], result["rfc7464"], result["data"], result["scope"], result["release_eligibility"])
    if args.write:
        with args.write.open("x", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2)
            handle.write("\n")
    if not args.raw_only:
        verify_blind(args.reviews, expected)


if __name__ == "__main__":
    main()
