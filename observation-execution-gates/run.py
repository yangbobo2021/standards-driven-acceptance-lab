"""Exercise the official gates on the browser, ledger, workload and controller revisits."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
HISTORY = LAB / "delivery-history-trial"
sys.path.insert(0, str(HISTORY))
sys.path.insert(0, str(LAB / "omission-gate/skill-integration"))
from recheck import adapt, digest, fixture_digest, read, write
from targets import SIGNED, TEST_CHROME, execute, finance_server, request

REVISION = "70a111ab1f34bbbb43e3733efe5a2b43e0ccbdfe"
RECEIPT = b"BOOKED-001"
METHODS = {
    "browser": {"method": "artifact_sha256", "filename": "receipt.txt",
                "sha256": sha256(RECEIPT).hexdigest()},
    "ledger": {"method": "raw_json_equal", "source": "database_readback",
               "pointers": {"/before": [], "/after_first": [["a", 70], ["b", -90]],
                            "/after_second": [["a", 70], ["b", -90]], "/same_session": True}},
    "load": {"method": "nearest_rank_p95_http", "sample_count": 16, "max_p95_ms": 300, "http_status": 201,
             "load": {"workers": 4, "min_concurrency": 4,
                      "configuration": {"endpoint": "/reconcile", "environment": "local-ledger-acceptance"}}},
}
SOURCE = {"browser": "file_bytes", "ledger": "database_readback", "load": "http_request_timing"}
DESCRIPTIONS = {"browser": "本轮真实下载 receipt.txt，按项目判据核对内容。",
                "ledger": "同一会话两次导入后的独立账本原件。",
                "load": "获准负荷 4 worker、16 请求及实际本地并行配置。"}

def digest_bytes(raw):
    return sha256(raw).hexdigest()

def cli(skill, script, *arguments):
    proc = subprocess.run([sys.executable, "-B", str(skill/"scripts"/script), *map(str, arguments)],
                          text=True, capture_output=True, check=False)
    return {"exit": proc.returncode, "out": proc.stdout.strip(), "error": proc.stderr.strip()}

def captures(work):
    candidates = work/"candidates"
    candidates.mkdir()
    (candidates/"f4.py").write_bytes((HISTORY/"runs/candidates/f4.py").read_bytes())
    (candidates/"n4.py").write_bytes((HISTORY/"runs/candidates/n4.py").read_bytes())
    browsers = {}
    for kind, source in (("missing", HISTORY/"runs/candidates/w4.html"),
                         ("good", HISTORY/"runs/fully-bound/supplement/w5/w5.html")):
        page = candidates/f"browser-{kind}.html"
        page.write_bytes(source.read_bytes())
        raw = subprocess.check_output(["node", str(HISTORY/"probe.mjs"), str(TEST_CHROME), str(page),
                                       "target", "4", "observe-download"], text=True)
        browsers[kind] = json.loads(raw)
    assert all(capture["trace"][-1]["after"]["receipt"] is True for capture in browsers.values())
    assert not browsers["missing"]["downloaded"]
    assert browsers["good"]["downloaded"] == [{"name": "receipt.txt", "contents": RECEIPT.decode()}]
    database_path = []
    with finance_server(candidates, "f4", database_location=database_path) as url:
        with sqlite3.connect(database_path[0]) as db:
            def physical_rows():
                return [list(row) for row in db.execute("SELECT id,cents FROM ledger ORDER BY id")]
            before = physical_rows()
            first_http = request(url, SIGNED)
            first_db = physical_rows()
            second_http = request(url, SIGNED)
            second_db = physical_rows()
    ledger = {"before": before, "after_first": first_db, "after_second": second_db,
              "same_session": True, "http": [first_http, second_http]}
    assert ledger["after_first"] == ledger["after_second"] == [["a",70],["b",-90]]
    loads = {workers: execute(candidates, "f4", "load", {"workers": workers, "samples": 16},
                              f"load-{workers}")["observed"] for workers in (1,4)}
    return candidates, {"browser": browsers, "ledger": ledger, "load": loads}

def expected_for(kind):
    rule = METHODS[kind]
    if kind == "browser":
        return {"filename": rule["filename"], "sha256": rule["sha256"]}
    if kind == "ledger":
        return rule["pointers"]
    return {"max_p95_ms": rule["max_p95_ms"], "within_budget": True, "all_http_succeeded": True,
            "load": rule["load"]}

def fixture(folder, candidates, native, kind, case, variant):
    root = folder/"submission"
    staged = folder/"staged"
    staged.mkdir(parents=True)
    if kind == "browser":
        name = "booking.html"
        deployed = candidates/("browser-missing.html" if variant == "ui_flag_only" else "browser-good.html")
        observed = native["browser"]["missing" if variant == "ui_flag_only" else "good"]
        env = observed["browser"] + "/target"
        approved_origin = {"browser_event": observed["trace"][-1], "artifact": "downloads/receipt.txt"}
        if observed["downloaded"]:
            (root/"downloads").mkdir(parents=True)
            binary = observed["downloaded"][0]["contents"].encode()
            (root/approved_origin["artifact"]).write_bytes(b"wrong receipt" if variant == "wrong_bytes" else binary)
    elif kind == "ledger":
        name, deployed = "reconcile.py", candidates/"f4.py"
        env = "local-ledger-acceptance"
        data = native["ledger"].copy()
        if variant == "api_ack_only":
            data = {"http": data["http"], "same_session": data["same_session"]}
        approved_origin = {"data": data}
    else:
        name, deployed = "reconcile.py", candidates/"f4.py"
        env = "local-ledger-acceptance"
        workers = 1 if variant in {"wrong_workers", "false_concurrency"} else 4
        measured = native["load"][workers]
        approved_origin = {"workload": {"workers": 1 if variant == "wrong_workers" else 4,
                                       "configuration": {"endpoint": "/reconcile", "environment": env}},
                           "samples": [{"status": row["status"], "elapsed_ns": row["latency_ns"],
                                        "start_ns": row["start_ns"], "end_ns": row["end_ns"]}
                                       for row in measured["calls"]]}
        if variant == "summary_only":
            approved_origin.pop("samples")
            approved_origin["summary"] = {"p95_ms": 28}
    (staged/name).write_bytes(deployed.read_bytes())
    identity = digest(staged/name)
    req, authority = kind.upper(), "owner.json#/obligation"
    state = {"scope": "selected local deployment"}
    basis = {"owner.json": {"obligation": DESCRIPTIONS[kind]}}
    target = {"candidate": identity, "environment": env, "run": "actual-" + case}
    inventory = {"candidate": identity, "environment": env, "entry_points": [kind], "reachable_states": [state]}
    frozen = {"state": state, "expected": expected_for(kind),
              "observation": {"method": METHODS[kind]["method"], "source": SOURCE[kind]}}
    receipts = [{**target, "requirement": req, "state": state, "observed": frozen["expected"], "reported": "pass"}]
    submission = {"id": case, "project": "受控实验的选定产品承诺", "sources": basis, "inventory": inventory,
                  "baseline": {req: {"scope": "required", "source": [authority], "reason": "frozen owner contract"}},
                  "plan": {req: [frozen]}, "receipts": receipts}
    owner = {"approval": case, "source_sha256": {path: fixture_digest(doc) for path, doc in basis.items()},
             "inventory_sha256": fixture_digest(inventory), "receipts_sha256": fixture_digest(receipts),
             "target": target, "source_units": {authority: {"status":"mapped", "requirements":[req]}},
             "obligations": {req: {"source": [authority], "scope": "required", "coverage": "all_reachable", "checks": [frozen]}}}
    decision, approved_path = adapt(root, submission, owner)
    approved = read(approved_path)
    record = read(decision)
    key = next(iter(approved["obligations"][req]["conditions"]))
    if variant == "unfrozen_source":
        plan = read(root/"plan.json")
        plan["conditions"][key].pop("observation")
        approved["obligations"][req]["conditions"][key].pop("observation")
        write(root/"plan.json", plan)
        approved["frozen_plan"]["sha256"] = digest(root/"plan.json")
    pointer = "raw.json#/capture"
    raw = {"id": key, "requirement": req, "state": state, "run_id": target["run"],
           "candidate": identity, "environment": env, "source": SOURCE[kind], **approved_origin}
    if variant == "wrong_environment":
        raw["environment"] = "other-environment"
    if variant == "wrong_run":
        raw["run_id"] = "another-run"
    write(root/"raw.json", {"capture": raw})
    approved["captures"]["raw.json"] = digest(root/"raw.json")
    approved["quality_evidence"] = {key: pointer}
    if variant != "unindexed":
        record["checks"][0]["evidence"].append(pointer)
    artifact = root/"downloads/receipt.txt"
    if artifact.exists():
        record["checks"][0]["evidence"].append("downloads/receipt.txt")
        approved["captures"]["downloads/receipt.txt"] = digest(artifact)
    write(decision, record)
    write(approved_path, approved)
    contract = folder/"quality.json"
    rule = deepcopy(METHODS[kind])
    if variant == "downgraded":
        rule = {"method": "json_fields_equal", "fields": {"summary_pass": True}}
    write(contract, {"schema_version": 1, "contract_ref": "independent-lifecycle-control",
                      "profile": approved["profile"], "scope": approved["scope"],
                      "conditions": {key: {"requirement": req, "state": state, **rule}},
                      "deployment": {"artifacts": {name: identity}, "configurations": {}}})
    return root, approved_path, contract, staged, raw

def release_controls(work, skill, candidates, native):
    scenarios = (
        ("W-download", "browser", "good", None),
        ("W-flag-only", "browser", "ui_flag_only", "original produced artifact"),
        ("W-wrong-bytes", "browser", "wrong_bytes", "artifact bytes differ"),
        ("W-observation-omitted", "browser", "unfrozen_source", "frozen plan must specify"),
        ("W-method-downgraded", "browser", "downgraded", "must preserve the approved observation"),
        ("F-ledger-readback", "ledger", "good", None),
        ("F-api-ack-only", "ledger", "api_ack_only", "/raw/after_first"),
        ("F-different-run", "ledger", "wrong_run", "same approved run"),
        ("F-load-raw", "load", "good", None),
        ("F-load-summary-only", "load", "summary_only", "needs exactly 16 samples"),
        ("F-load-wrong-workers", "load", "wrong_workers", "approved workers and effective configuration"),
        ("F-load-concurrency-inflated", "load", "false_concurrency", "recomputed concurrent requests 1"),
        ("F-load-wrong-environment", "load", "wrong_environment", "same approved run"),
        ("F-load-unindexed", "load", "unindexed", "index a separate approved raw original"),
    )
    runs = {}
    for case, kind, variant, blocker in scenarios:
        folder = work/case
        root, approval, contract, staged, capture = fixture(folder, candidates, native, kind, case, variant)
        verified = folder/"verified"
        result = cli(skill, "validate_assessment.py", root, "--for-release",
              "--release-approval", approval, "--release-approval-sha256", digest(approval),
              "--quality-contract", contract, "--quality-contract-sha256", digest(contract),
              "--deployment-input", staged, "--verified-deployment", verified)
        assert (result["exit"] == 0) == (blocker is None), (case, result)
        assert (verified/"payload").exists() == (blocker is None)
        if blocker:
            assert blocker in result["error"], (case, result)
        result["out"] = result["out"].replace(str(work), "<workspace>")
        result["error"] = result["error"].replace(str(work), "<workspace>")
        runs[case] = {"result": result, "required_blocker": blocker, "original": capture, "verified": blocker is None}
    return runs

def execution_controls(work, skill, candidates, selected=None):
    retest_results, repair_results = {}, {}
    actual_scope = {"candidate": digest(candidates/"n4.py"), "environment": "local-python-controller"}
    events = ["lock","retry","retry","retry","retry"]
    for kind, variants in (("formal_retest", ("authorized", "no_approval", "wrong_digest", "same_clock",
                                              "late_approval", "not_open", "expired", "wrong_scope",
                                              "changed_freeze", "changed_instruction")),
                           ("material_copy", ("authorized", "no_approval", "same_clock", "changed_source"))):
        for variant in variants:
            if selected is not None and (kind, variant) not in selected:
                continue
            directory = work/f"{kind}-{variant}"
            root = directory/"submission"
            root.mkdir(parents=True)
            if kind == "formal_retest":
                instruction = {"schema_version": 1, "kind": kind, "scope": actual_scope,
                               "action": {"tool": "sequence", "parameters": {"events": events},
                                          "destination": "retest.json", "assertion": {"outputs": [False]*5}}}
            else:
                write(root/"old.json", {"target": "ECU-SIM-B"})
                write(root/"approved-scope.json", {"target": "ECU-SIM-A"})
                instruction = {"schema_version": 1, "action": "replace",
                               "target": {"file": "old.json", "pointer": "/target", "old_value": "ECU-SIM-B",
                                          "sha256": digest(root/"old.json")},
                               "source": {"file": "approved-scope.json", "pointer": "/target",
                                          "sha256": digest(root/"approved-scope.json")},
                               "output": "revised.json"}
            path = root/"instruction.json"
            write(path, instruction)
            now = time.time_ns()
            approve, freeze = now-3_000_000_000, now-2_000_000_000
            starts, ends = now-1_000_000_000, now+60_000_000_000
            if variant == "same_clock":
                approve = freeze
            elif variant == "late_approval":
                approve = freeze+1
            elif variant == "not_open":
                starts = now+30_000_000_000
            elif variant == "expired":
                ends = now-1
            frozen = root/"freeze.json"
            write(frozen, {"scope": actual_scope, "frozen_at_ns": freeze})
            ticket_path = directory/"execution-approval.json"
            write(ticket_path, {"schema_version": 1, "kind": kind, "scope": actual_scope,
                   "instruction_sha256": digest(path),
                   "approval": {"approved_by":"lab-independent", "submitted_by":"lab-supplier", "at_ns":approve},
                   "freeze": {"file":"freeze.json", "sha256":digest(frozen), "at_ns":freeze},
                   "window": {"not_before_ns":starts, "expires_ns":ends}})
            if variant == "changed_freeze":
                write(frozen, {"scope": actual_scope, "frozen_at_ns": freeze, "changed": True})
            if variant == "changed_instruction":
                instruction["action"]["parameters"]["events"].append("reset")
                write(path, instruction)
            if variant == "changed_source":
                write(root/"approved-scope.json", {"target": "other"})
            approved = (["--execution-approval", ticket_path, "--execution-approval-sha256",
                         "0"*64 if variant == "wrong_digest" else digest(ticket_path)] if variant != "no_approval" else [])
            output = root/"retest.json" if kind == "formal_retest" else root/"revised.json"
            if kind == "formal_retest":
                env = actual_scope["environment"] if variant != "wrong_scope" else "different-environment"
                result = cli(skill, "validate_execution_gate.py", root, path.name,
                             "--candidate", actual_scope["candidate"], "--environment", env, *approved)
                observed = None
                if result["exit"] == 0:
                    checked = json.loads(result["out"])
                    assert checked["execution_gate"]["instruction_sha256"] == digest(path)
                    started = time.time_ns()
                    assert approve < freeze < started and checked["execution_gate"]["checked_at_ns"] <= started < checked["execution_gate"]["expires_at_ns"]
                    action = checked["request"]["action"]
                    assert action["tool"] == "sequence"
                    observed = execute(candidates, "n4", action["tool"], action["parameters"], "ordered-gate-rerun")
                    assert [x["output"] for x in observed["observed"]["frames"]] == action["assertion"]["outputs"]
                    write(output, {"started_at_ns": started, "gate": checked["execution_gate"], "capture": observed})
                retest_results[variant] = {"result":result, "executed":output.exists(), "observed":observed}
            else:
                preflight = cli(skill, "apply_json_repair.py", root, path.name)
                assert not output.exists()
                assert (preflight["exit"] == 0) == (variant != "changed_source")
                result = cli(skill, "apply_json_repair.py", root, path.name, "--apply", *approved)
                repair_results[variant] = {"result":result, "written":output.exists()}
                assert read(root/"old.json") == {"target":"ECU-SIM-B"}
                if output.exists():
                    assert read(output) == {"target":"ECU-SIM-A"}
                    repeated = cli(skill, "apply_json_repair.py", root, path.name, "--apply", *approved)
                    assert repeated["exit"] != 0 and read(output) == {"target":"ECU-SIM-A"}
            assert (result["exit"] == 0) == output.exists() == (variant == "authorized"), (kind, variant, result)
            for stream in ("out", "error"):
                result[stream] = result[stream].replace(str(work), "<workspace>")
    return retest_results, repair_results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    skill = args.skill.resolve()
    assert subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip() == REVISION
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip()
    if args.output.exists():
        raise FileExistsError("preserve the existing archive")
    with TemporaryDirectory(prefix="observation-execution-gates-") as directory:
        work = Path(directory)
        candidates, native = captures(work)
        releases = release_controls(work, skill, candidates, native)
        retest, repair = execution_controls(work, skill, candidates)
    write(args.output, {"skill":REVISION, "native":native, "release":releases, "retest":retest, "repair":repair})
    print(f"Release {sum(x['verified'] for x in releases.values())}/{len(releases)}; retest 1/{len(retest)}; repair 1/{len(repair)}.")

if __name__ == "__main__":
    main()
