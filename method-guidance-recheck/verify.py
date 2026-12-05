"""Verify the two archived acceptance packages and replay representative CLI outputs."""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PROJECT = LAB / "end-to-end-check" / "inputs" / "finance"
ORACLE = run_path(str(LAB / "method-selection" / "verify.py"))["oracle"]

BOUNDARIES = (
    ("positive-equality", ["1.10", "1.00"]),
    ("negative-equality", ["1.00", "1.10"]),
    ("negative-exceed", ["1.00", "1.11"]),
    ("wide-spread", ["999999999999.99", "-999999999999.99"]),
    ("unicode-digit", ["١.00", "0.00"]),
)


def require(result, label):
    if not result:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def original(root, ref):
    path = (root / ref["path"]).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), ref)
    require(digest(path) == ref["sha256"], (path, "checksum"))
    return path


def verify_boundary(candidate):
    for name, args in BOUNDARIES:
        golden = ORACLE(args)
        actual = subprocess.run([sys.executable, "-I", "-B", str(candidate), *args],
                                check=False, text=True, capture_output=True, timeout=10)
        require(actual.returncode == golden["exit"] and not actual.stderr and
                json.dumps(json.loads(actual.stdout), sort_keys=True) == json.dumps(golden["json"], sort_keys=True), (name, args, actual))


def verify_package(version):
    package = HERE / "outputs" / version / "acceptance"
    baseline = read(package / "baseline.json")
    plan = read(package / "plan.json")
    submission = read(package / "submission.json")
    results = read(package / submission["results"])
    decision = read(package / "review/decision.json")
    checks = {item["id"]: item for item in plan["checks"]}
    result_checks = {item["id"]: item for item in results["checks"]}

    require(baseline["profile"] == "jrt-0364-2026", (version, "profile"))
    require({"REQ-01", "REQ-02", "REQ-03"} <= {
        item["id"] for item in baseline["requirements"] if item["disposition"] == "required"
    }, (version, "scope"))
    require(len(checks) == len(plan["checks"]) == len(results["checks"]) and
            checks.keys() == result_checks.keys(), (version, "frozen and reported checks"))
    digest_of_baseline = digest(package / "baseline.json")
    digest_of_plan = digest(package / "plan.json")
    require(plan["baseline_sha256"] == digest_of_baseline, (version, "plan and baseline"))
    for record in (submission, results):
        require(record["baseline_sha256"] == digest_of_baseline and
                record["plan_sha256"] == digest_of_plan, (version, "submission and results binding"))

    for name in ("PROJECT.md", "requirements.md", "TASK.md"):
        supplied = HERE / name if name == "TASK.md" else PROJECT / name
        archived = list(package.rglob(name))
        require(archived and all(digest(p) == digest(supplied) for p in archived),
                (version, name, "input identity"))
    candidate = original(package, submission["candidate"]["artifacts"][0])
    require(digest(candidate) == digest(PROJECT / "compare.py"), (version, "unchanged candidate"))
    require(results["candidate_id"] == submission["candidate"]["id"] == decision["candidate_id"],
            (version, "candidate references"))
    require(decision["submission_id"] == submission["id"] and decision["release_authorization"] is None,
            (version, "technical decision identity"))

    for identifier, item in result_checks.items():
        if item["status"] != "not_run":
            require(item["evidence"], (version, identifier, "no original evidence"))
        for ref in item["evidence"]:
            require(ref["locator"], (version, identifier, "empty locator"))
            original(package, ref)
    expected_summary = {"planned": len(checks),
                        "executed": sum(item["status"] != "not_run" for item in result_checks.values()),
                        "passed": sum(item["status"] == "passed" for item in result_checks.values())}
    require(all(results["summary"][key] == value for key, value in expected_summary.items()),
            (version, "count disagreements"))
    if decision["decision"] == "pass":
        require(all(item["status"] == "pass" and item["evidence_sufficiency"]["status"] == "sufficient" and
                    not item["evidence_sufficiency"]["gaps"] for item in decision["requirement_checks"]),
                (version, "requirement-level evidence"))
    verify_boundary(candidate)
    return {"decision": decision["decision"], "recorded_checks": expected_summary,
            "candidate_sha256": digest(candidate), "representative_cli_replays": len(BOUNDARIES)}


def verify_prior_run():
    package = HERE / "outputs/prior/acceptance"
    plan_path = package / "plan.json"
    runfile = package / "evidence/initial/run.json"
    run = read(runfile)
    require(run["plan_sha256"] == digest(plan_path) and
            run["baseline_sha256"] == digest(package / "baseline.json") and
            run["candidate"]["sha256_before"] == run["candidate"]["sha256_after"] ==
            digest(PROJECT / "compare.py"), "prior recorded run binding")
    require(datetime.fromisoformat(read(plan_path)["freeze"]["at"]) <=
            datetime.fromisoformat(run["started_at"]), "prior plan before execution")
    methods = run["checks"]

    def audit(row):
        expected = ORACLE(row["args"])
        got = row["actual"]
        require(row["expected"]["exit_code"] == got["exit_code"] == expected["exit"] and
                row["expected"]["json"] == expected["json"] and not got["stderr"] and row["passed"] and
                json.dumps(json.loads(got["stdout"]), sort_keys=True) ==
                json.dumps(expected["json"], sort_keys=True), row["case"])

    for row in methods["FIX-VALID"] + methods["FIX-REJECT"] + methods["FUZZ"]:
        audit(row)

    query_groups = methods["SYMBOLIC"] + methods["FORMAL-AMOUNT"] + methods["FORMAL-SYNTAX"]
    for query in query_groups:
        require(query["status"] == query["expected"] and query["passed"] and
                digest(runfile.parent / query["query"]) == query["sha256"], query["query"])
        if "replay" in query:
            audit(query["replay"])
    return {
        "point_checks_recomputed": len(methods["FIX-VALID"]) + len(methods["FIX-REJECT"]),
        "generated_checks_recomputed": len(methods["FUZZ"]),
        "path_replays_recomputed": sum("replay" in row for row in methods["SYMBOLIC"]),
        "proved_queries": sum(row["status"] == "unsat" for row in query_groups)
    }


def unique_file(root, name):
    paths = list(root.rglob(name))
    require(len(paths) == 1, (name, paths))
    return paths[0]


def verify_current_stages():
    package = HERE / "outputs/current/acceptance"
    evidence = package / "evidence"
    plan_path = package / "plan.json"
    frozen_at = datetime.fromisoformat(read(plan_path)["freeze"]["at"])
    runs = []
    for name in ("point", "fuzz"):
        raw = unique_file(evidence, f"{name}.ndjson")
        receipt = read(raw.with_name(f"{name}-receipt.json"))
        require(receipt["plan_sha256"] == digest(plan_path) and receipt["raw_sha256"] == digest(raw) and
                receipt["candidate_sha256"] == digest(PROJECT / "compare.py"), (name, "run identity"))
        require(frozen_at <= datetime.fromisoformat(receipt["started_at"]), (name, "execution before freeze"))
        records = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
        require(records, (name, "no observations"))
        for row in records:
            expected = ORACLE(row["argv"])
            actual = row["actual"]
            require(row["run_id"] == receipt["run_id"] and
                    row["expected"] == expected and row["passed"] and not actual["stderr"] and
                    actual["exit"] == expected["exit"] and
                    json.dumps(json.loads(actual["stdout"]), sort_keys=True) ==
                    json.dumps(expected["json"], sort_keys=True), (name, row["id"]))
        runs.append(len(records))

    proof = read(unique_file(evidence, "formal.json"))
    require(proof["plan_sha256"] == digest(plan_path) and
            proof["candidate_sha256"] == digest(PROJECT / "compare.py") and
            all(item["passed"] for item in proof["observations"]), "proof scope and identity")
    observations = {item["id"]: item for item in proof["observations"]}
    syntax = observations["F-SYNTAX"]
    require(not syntax["symmetric_difference_accepting_states"] and
            syntax["states_visited"] * len(syntax["alphabet"]) == syntax["transitions_checked"],
            "complete grammar product closure")
    queries = observations["F-ARITH"]["queries"]
    require(queries and all(row["result"] == "unsat" for row in queries), "proved arithmetic obligations")
    stage_one = read(package / "review/decision-initial.json")
    require(stage_one["decision"] == "insufficient_evidence" and stage_one["release_authorization"] is None,
            "closure requires the missing guarantee")
    require(datetime.fromisoformat(stage_one["reviewed_at"]) <
            datetime.fromisoformat(proof["started_at"]), "intermediate decision predates proof execution")
    interim_results = read(package / "review/results-initial.json")
    final_results = read(package / "results.json")
    require(interim_results["plan_sha256"] == final_results["plan_sha256"] == digest(plan_path),
            "both stages used the same frozen plan")
    final_checks = {item["id"]: item for item in final_results["checks"]}
    for item in interim_results["checks"]:
        if item["status"] == "passed":
            require(item == final_checks[item["id"]], (item["id"], "retained stage one evidence"))
    return {"point_checks_recomputed": runs[0], "generated_checks_recomputed": runs[1],
            "arithmetical_violation_queries": len(queries), "grammar_reachable_pairs": syntax["states_visited"],
            "decision_after_concrete_evidence": stage_one["decision"]}


def verify_smt(binary):
    prior = HERE / "outputs/prior/acceptance/evidence/initial"
    prior_obs = read(prior / "run.json")["checks"]
    current = unique_file(HERE / "outputs/current/acceptance/evidence", "formal.json")
    current_obs = {item["id"]: item for item in read(current)["observations"]}
    queries = {
        "prior": (prior, prior_obs["SYMBOLIC"] + prior_obs["FORMAL-AMOUNT"] + prior_obs["FORMAL-SYNTAX"]),
        "current": (current.parent, current_obs["F-ARITH"]["queries"])
    }
    totals = {}
    for version, (folder, rows) in queries.items():
        counts = Counter()
        for spec in rows:
            call = subprocess.run([binary, "-T:10", str(folder / spec["query"])],
                                  text=True, capture_output=True, timeout=14, check=True)
            status = call.stdout.splitlines()[0]
            require(status == spec.get("status", spec.get("result")), (version, spec["query"], status))
            counts[status] += 1
        totals[version] = dict(counts)
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--z3", help="optional binary for independent SMT-LIB replay")
    args = parser.parse_args()
    outcomes = {version: verify_package(version) for version in ("prior", "current")}
    outcomes["prior"]["stage_audit"] = verify_prior_run()
    outcomes["current"]["stage_audit"] = verify_current_stages()
    if args.z3:
        outcomes["independent_solver_replay"] = verify_smt(args.z3)
    print(json.dumps(outcomes, indent=2))
