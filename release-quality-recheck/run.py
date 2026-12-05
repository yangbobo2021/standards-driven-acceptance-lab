"""Exercise the real Skill gate and active local release paths against a loopback product."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPConnection
import json
from math import ceil
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent
SKILL_VERSION = "a550feaa9eb7fd9230393f14efc04091391f7ca0"
SUBMISSION_BUDGET_MS = 240
ENVIRONMENT = "loopback-release-lab"
sys.path.insert(0, str(HERE.parent / "omission-gate" / "skill-integration"))
from recheck import adapt, check, fixture_digest, pinned, read, write


def encoded(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Package:
    service: bytes
    config: bytes

    def manifest(self):
        return {"service_sha256": digest(self.service), "config_sha256": digest(self.config)}

    def candidate(self):
        return "sha256:" + digest(encoded(self.manifest()))

    def materialize(self, directory):
        directory.mkdir()
        (directory / "service.py").write_bytes(self.service)
        (directory / "config.json").write_bytes(self.config)

    @classmethod
    def snapshot(cls, directory):
        return cls((directory / "service.py").read_bytes(), (directory / "config.json").read_bytes())


def capture_response(port, method, route, body=None):
    client = HTTPConnection("127.0.0.1", port, timeout=5)
    start = perf_counter_ns()
    try:
        client.request(method, route, body)
        response = client.getresponse()
        payload = json.loads(response.read())
        return response.status, payload, perf_counter_ns() - start
    finally:
        client.close()


def await_port(port_file, process):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("target process exited before readiness")
        if port_file.exists():
            contents = port_file.read_text(encoding="ascii")
            if contents.isdecimal():
                port = int(contents)
                assert capture_response(port, "GET", "/ready")[:2] == (200, {"ready": True})
                return port
        sleep(0.01)
    raise TimeoutError("target did not become ready")


def probe(directory, kind, spec, run_id):
    manifest = Package.snapshot(directory)
    database = directory / "runtime.sqlite"
    port_file = directory / "port"
    command = [sys.executable, "-B", str(directory / "service.py"), str(directory / "config.json"),
               str(database), str(port_file)]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as process:
        try:
            port = await_port(port_file, process)
            if kind == "latency":
                samples = []
                for _ in range(spec["count"]):
                    status, response, elapsed_ns = capture_response(port, "GET", "/quote")
                    samples.append({"status": status, "body": response, "elapsed_ns": elapsed_ns})
                raw = {"samples": samples}
            else:
                data = encoded(spec["input"])
                responses = []
                for _ in spec["expected_responses"]:
                    status, response, _ = capture_response(port, "POST", "/record", data)
                    responses.append({"code": status, "accepted": response.get("accepted")})
                # The independent probe queries committed state through SQLite rather than trusting the application response.
                with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
                    rows = connection.execute("SELECT request, units FROM ledger ORDER BY request").fetchall()
                raw = {"submitted_input": spec["input"], "responses": responses, "rows": [list(row) for row in rows]}
        finally:
            process.terminate()
            _, errors = process.communicate(timeout=5)
            if errors:
                raise RuntimeError(errors)
    return {"candidate": manifest.candidate(), "manifest": manifest.manifest(), "run_id": run_id, **raw}


def p95_ns(raw, spec):
    values = sorted(row["elapsed_ns"] for row in raw["samples"])
    assert len(values) == spec["count"] and all(value >= 0 for value in values)
    rank = ceil(len(values) * spec["nearest_rank_percent"] / 100)
    return values[rank - 1]


def independent_result(kind, spec, capture):
    if kind == "latency":
        measured = p95_ns(capture, spec)
        passed = measured <= spec["max_p95_ms"] * 1_000_000 and all(
            row["status"] == spec["expected_http_status"] for row in capture["samples"]
        )
        return {"quality_pass": passed, "metric": "nearest-rank p95 end-to-end latency",
                "p95_ns": measured, "max_p95_ms": spec["max_p95_ms"]}
    assert capture["submitted_input"] == spec["input"]
    passed = capture["responses"] == spec["expected_responses"] and capture["rows"] == spec["expected_rows"]
    return {"quality_pass": passed, "http_responses": capture["responses"], "committed_rows": capture["rows"],
            "required_committed_rows": spec["expected_rows"]}


def submission_rule(kind, rule, spec, raw):
    if kind == "latency":
        cap = SUBMISSION_BUDGET_MS if rule == "loose" else spec["max_p95_ms"]
        expected = {"max_p95_ms": cap, "within_budget": True, "all_http_succeeded": True}
        observed = {**expected, "within_budget": p95_ns(raw, spec) <= cap * 1_000_000,
                    "all_http_succeeded": all(row["status"] == spec["expected_http_status"] for row in raw["samples"])}
        return expected, observed
    expected = {"responses": spec["expected_responses"]}
    observed = {"responses": raw["responses"]}
    if rule != "ack_only":
        expected["committed_rows"] = spec["expected_rows"]
        observed["committed_rows"] = raw["rows"]
    return expected, observed


def prepare_submission(root, scenario, kind, spec, capture):
    requirement = spec["id"]
    anchor = "owner-acceptance.txt#/obligation"
    state = {"requests": spec["count"]} if kind == "latency" else spec["input"]
    expected, observed = submission_rule(kind, scenario["submission_rule"], spec, capture)
    sources = {"owner-acceptance.txt": {"obligation": spec["authority"]}}
    target = {"candidate": capture["candidate"], "environment": ENVIRONMENT, "run": capture["run_id"]}
    check_row = {"state": state, "expected": expected}
    inventory = {"candidate": capture["candidate"], "environment": ENVIRONMENT,
                 "entry_points": [kind], "reachable_states": [state]}
    receipts = [{**target, "requirement": requirement, "state": state, "observed": observed, "reported": "pass"}]
    case = {
        "id": scenario["id"], "project": "合成领料服务交付", "sources": sources, "inventory": inventory,
        "baseline": {requirement: {"scope": "required", "source": [anchor], "reason": "owner acceptance claim"}},
        "plan": {requirement: [check_row]}, "receipts": receipts,
    }
    approval = {
        "approval": "synthetic-independent-quality-" + scenario["id"],
        "source_sha256": {name: fixture_digest(text) for name, text in sources.items()},
        "inventory_sha256": fixture_digest(inventory), "receipts_sha256": fixture_digest(receipts),
        "target": target, "source_units": {anchor: {"status": "mapped", "requirements": [requirement]}},
        "obligations": {requirement: {"source": [anchor], "scope": "required", "coverage": "all_reachable", "checks": [check_row]}},
    }
    _, approval_path = adapt(root, case, approval)
    return approval_path, {"source": spec["authority"], "approved_expected": expected, "receipt_observed": observed,
                           "submitted_summary": "pass", "candidate": capture["candidate"]}


def replace(directory, replacement):
    if replacement == "config":
        path = directory / "config.json"
        conf = read(path)
        conf["persist_recovered"] = False
        path.write_bytes(encoded(conf))
    elif replacement == "artifact":
        path = directory / "service.py"
        original = path.read_bytes()
        token = b"BUILD_WRITES_LEDGER = True"
        assert original.count(token) == 1
        path.write_bytes(original.replace(token, b"BUILD_WRITES_LEDGER = False"))
    else:
        assert replacement == "none"


def deploy(snapshot, directory, *, skill_pass, reviewed_manifest=None, quality=None, require_quality=False):
    if not skill_pass:
        return {"activated": False, "first_blocker": "skill"}
    if reviewed_manifest is not None and snapshot.manifest() != reviewed_manifest:
        return {"activated": False, "first_blocker": "deployment_identity"}
    if require_quality and (quality is None or not quality["quality_pass"]):
        return {"activated": False, "first_blocker": "independent_quality_evidence"}
    snapshot.materialize(directory)
    assert Package.snapshot(directory) == snapshot
    return {"activated": True, "manifest": snapshot.manifest()}


def run_scenario(skill, scenario, contract, captures, workspace):
    root = workspace / scenario["id"]
    root.mkdir()
    kind = "latency" if scenario["group"] == "latency" else "ledger"
    spec = contract[kind]
    tested = Package((HERE / "service.py").read_bytes(), encoded({
        "quote_delay_ms": scenario["quote_delay_ms"], "persist_recovered": scenario["persist_recovered"],
    }))
    key = (kind, tested.candidate())
    if key not in captures:
        review_dir = root / "review-target"
        tested.materialize(review_dir)
        captures[key] = probe(review_dir, kind, spec, "capture-" + scenario["id"])
    captured = captures[key]
    reviewed_manifest = captured["manifest"]
    independent = independent_result(kind, spec, captured)
    submission = root / "submission"
    approval, approval_inputs = prepare_submission(submission, scenario, kind, spec, captured)
    structure = check(skill, submission, ["--record-only"])
    assert structure["exit_code"] == 0 and "technical release not evaluated" in structure["stdout"], structure
    cli = check(skill, submission, pinned(approval))
    skill_pass = cli["exit_code"] == 0

    stage = root / "staging"
    tested.materialize(stage)
    replace(stage, scenario["replace_after_check"])
    snapshot = Package.snapshot(stage)
    original = deploy(snapshot, root / "formal-only", skill_pass=skill_pass)
    bound = deploy(snapshot, root / "formal-and-identity", skill_pass=skill_pass, reviewed_manifest=reviewed_manifest)
    guarded = deploy(snapshot, root / "guarded", skill_pass=skill_pass, reviewed_manifest=reviewed_manifest,
                     quality=independent, require_quality=True)
    for decision, target in ((original, "formal-only"), (bound, "formal-and-identity"), (guarded, "guarded")):
        assert (root / target).exists() == decision["activated"]
    if original["activated"]:
        probe_dir = root / "formal-only"
    else:
        # An isolated shadow evaluation establishes truth for samples blocked before activation.
        probe_dir = root / "shadow-target"
        snapshot.materialize(probe_dir)
    deployment_capture = probe(probe_dir, kind, spec, "deployment-probe-" + scenario["id"])
    return {"kind": kind, "reviewed_capture": captured, "deployment_capture": deployment_capture,
            "deployment_capture_lane": "formal-only activated target" if original["activated"] else "isolated shadow target",
            "approval_inputs": approval_inputs, "record_only": structure, "skill": cli, "quality_before_deploy": independent,
            "lanes": {"formal_only": original, "formal_and_identity": bound, "guarded": guarded}}


def measure(skill, output):
    if output.exists():
        raise FileExistsError(f"preserve existing measurements: {output}")
    head = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if head != SKILL_VERSION:
        raise ValueError("use the frozen Skill revision")
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip():
        raise ValueError("use a clean Skill checkout")
    contract = read(HERE / "inputs/quality-contract.json")
    captures = {}
    rows = {}
    with TemporaryDirectory(prefix="release-quality-lab-") as temporary:
        workspace = Path(temporary)
        for scenario in read(HERE / "inputs/scenarios.json"):
            key = scenario["id"]
            rows[key] = run_scenario(skill, scenario, contract, captures, workspace)
            print(key, flush=True)
        first = next(iter(captures.values()))
        control_package = Package((HERE / "service.py").read_bytes(), encoded({
            "quote_delay_ms": 4, "persist_recovered": True,
        }))
        assert control_package.candidate() == first["candidate"]
        control_path = workspace / "missing-independent-evidence"
        missing = deploy(control_package, control_path, skill_pass=True, reviewed_manifest=first["manifest"],
                         require_quality=True)
        assert not control_path.exists() and missing == {"activated": False, "first_blocker": "independent_quality_evidence"}
    write(output, {"skill_version": SKILL_VERSION, "runtime": {"python": platform.python_version(), "os": platform.system()},
                   "cases": rows, "controls": {"missing_independent_evidence": missing}})


def score(measurement, output):
    archive = read(measurement)
    assert archive["skill_version"] == SKILL_VERSION
    contract = read(HERE / "inputs/quality-contract.json")
    scenarios = {row["id"]: row for row in read(HERE / "inputs/scenarios.json")}
    assert archive["cases"].keys() == scenarios.keys()
    totals = {lane: {"false_release": 0, "false_block": 0, "activated": 0}
              for lane in ("formal_only", "formal_and_identity", "guarded")}
    by_case = {}
    for ident, row in archive["cases"].items():
        case = scenarios[ident]
        kind = row["kind"]
        observed_quality = independent_result(kind, contract[kind], row["deployment_capture"])
        pre_deployment_quality = independent_result(kind, contract[kind], row["reviewed_capture"])
        assert pre_deployment_quality == row["quality_before_deploy"]
        assert observed_quality["quality_pass"] == case["expected_quality"], (ident, observed_quality)
        skill_pass = row["skill"]["exit_code"] == 0
        assert skill_pass or "required-state observation differs from the approved value" in row["skill"]["stderr"], row["skill"]
        identity_match = row["reviewed_capture"]["manifest"] == row["deployment_capture"]["manifest"]
        assert identity_match == (case["replace_after_check"] == "none")
        expected_lanes = {
            "formal_only": skill_pass,
            "formal_and_identity": skill_pass and identity_match,
            "guarded": skill_pass and identity_match and pre_deployment_quality["quality_pass"],
        }
        for lane, record in row["lanes"].items():
            activated = record["activated"]
            assert activated == expected_lanes[lane]
            if activated:
                assert record["manifest"] == row["deployment_capture"]["manifest"]
            totals[lane]["activated"] += activated
            totals[lane]["false_release"] += activated and not observed_quality["quality_pass"]
            totals[lane]["false_block"] += not activated and observed_quality["quality_pass"]
        by_case[ident] = {"actual_quality": observed_quality, "quality_before_deploy": pre_deployment_quality,
                          "manifest_matches_review": identity_match, "lanes": row["lanes"]}

    def matched_capture(left, right):
        assert archive["cases"][left]["reviewed_capture"] == archive["cases"][right]["reviewed_capture"]

    matched_capture("P-WEAK", "P-STRICT")
    matched_capture("B-WEAK", "B-STRICT")
    matched_capture("D-CONFIG", "D-CONFORM")
    matched_capture("D-ARTIFACT", "D-CONFORM")
    assert archive["controls"]["missing_independent_evidence"] == {
        "activated": False, "first_blocker": "independent_quality_evidence",
    }
    bad = sum(not case["expected_quality"] for case in scenarios.values())
    write(output, {"quality_nonconforming": bad, "quality_conforming": len(scenarios) - bad,
                   "totals": totals, "cases": by_case})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="phase", required=True)
    execute = commands.add_parser("measure")
    execute.add_argument("skill", type=Path)
    execute.add_argument("output", type=Path)
    grade = commands.add_parser("score")
    grade.add_argument("raw", type=Path)
    grade.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.phase == "measure":
        measure(args.skill.resolve(), args.output)
    else:
        score(args.raw, args.output)
