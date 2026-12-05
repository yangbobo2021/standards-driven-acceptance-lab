"""Recalculate acceptance observations, independently invoking saved SMT-LIB."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "evidence/initial"
A = "a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def local(path):
    resolved = (ROOT / path).resolve()
    assert ROOT in resolved.parents and resolved.is_file(), path
    return resolved


def now():
    return datetime.now().astimezone().isoformat()


def review_cli(case, candidate_path):
    observed = case["actual"]
    args = case["args"]
    assert observed["argv"][1:] == ["-B", candidate_path, *args]
    assert observed["stderr"] == ""
    if len(args) == 2 and all(re.fullmatch("-?[0123456789]{1,12}[.][0123456789]{2}", s) for s in args):
        left, right = (int(s.replace(".", "")) for s in args)
        d = left - right
        padding = str(abs(d)).zfill(3)
        difference = ("-" if d < 0 else "") + padding[:-2] + "." + padding[-2:]
        expected = {"exit_code": 0, "json": {"difference": difference,
                                             "manual_review": d not in range(-10, 11)}}
    else:
        expected = {"exit_code": 2, "json": {"error": "INVALID_AMOUNT"}}
    assert case["expected"] == expected
    assert observed["exit_code"] == expected["exit_code"]
    actual = json.loads(observed["stdout"])
    assert actual == expected["json"]
    if "manual_review" in actual:
        assert type(actual["manual_review"]) is bool
    assert case["passed"]


def audit_run(executable):
    started = now()
    plan = read(ROOT / "plan.json")
    baseline = read(ROOT / "baseline.json")
    raw_path = RAW / "run.json"
    run = read(raw_path)
    assert sha(local(run["candidate"]["path"])) == run["candidate"]["sha256_before"] == run["candidate"]["sha256_after"] == A
    assert sha(ROOT / "tools/run.py") == run["runner_sha256"]
    assert sha(ROOT / "baseline.json") == run["baseline_sha256"] == plan["baseline_sha256"]
    assert sha(ROOT / "plan.json") == run["plan_sha256"]
    for key in ("design", "deliverables"):
        assert sha(local(plan["freeze"][key + "_path"])) == plan["freeze"][key + "_sha256"]
    for source in baseline["sources"]:
        assert sha(local(source["path"])) == source["sha256"]
    assert plan["freeze"]["at"] < run["started_at"] < run["completed_at"] < started
    assert run["source_structure_equal_to_runner_template"]
    assert run["candidate_subprocess_env"] == {"PATH": os.defpath, "LC_ALL": "C", "PYTHONUTF8": "1"}
    assert run["runtime_probe"]["exit_code"] == 0
    assert "prec=28" in run["runtime_probe"]["stdout"] and "4.0.1" in run["runtime_probe"]["stdout"]
    version = subprocess.run([executable, "-version"], text=True, capture_output=True, check=True, timeout=5)
    assert version.stdout.startswith("Z3 version 4.16.0 ")
    counts = {"FIX-VALID": 13, "FIX-REJECT": 20, "FUZZ": 96,
              "SYMBOLIC": 10, "FORMAL-AMOUNT": 5, "FORMAL-SYNTAX": 3}
    assert set(counts) == set(run["checks"]) == {c["id"] for c in plan["checks"]} - {"REVIEW-PACK"}
    families = {}
    query_replays = []
    for key, count in counts.items():
        cases = run["checks"][key]
        assert len(cases) == count == len({c.get("case", c.get("query")) for c in cases})
        families[key] = {"observed": len(cases), "checks_against_raw_observations": 0}
        for case in cases:
            cli = case.get("replay", case)
            if "actual" in cli:
                review_cli(cli, run["candidate"]["resolved_path"])
            if "query" in case:
                query_path = RAW / case["query"]
                expected = "sat" if "replay" in case else "unsat"
                assert sha(query_path) == case["sha256"]
                cli_args = [executable, str(query_path)]
                rerun = subprocess.run(cli_args, capture_output=True, text=True, timeout=30, check=True)
                assert rerun.stderr == "" and rerun.stdout.strip() == expected
                assert expected == case["status"] == case["expected"] and case["passed"]
                query_replays.append({"command": cli_args, "exit_code": rerun.returncode,
                                     "stdout": rerun.stdout, "stderr": rerun.stderr,
                                     "query": query_path.name, "sha256": case["sha256"]})
            families[key]["checks_against_raw_observations"] += 1
    fuzz = Counter("reject" if row["actual"]["exit_code"] == 2 else
                   str(json.loads(row["actual"]["stdout"])["manual_review"]).lower()
                   for row in run["checks"]["FUZZ"])
    return {
        "audit_id": "prior-review-" + started, "started_at": started, "completed_at": now(),
        "reviewer": "Codex /root/method_guidance_prior review role",
        "command": [sys.executable, *sys.orig_argv[1:]],
        "python": sys.version, "tool_sha256": sha(Path(__file__)),
        "solver_cli": {"command": [executable, "-version"], "exit_code": version.returncode,
                       "stdout": version.stdout, "stderr": version.stderr,
                       "binary_sha256": sha(Path(executable))},
        "candidate_sha256": A, "baseline_sha256": run["baseline_sha256"],
        "plan_sha256": run["plan_sha256"], "raw_receipt_sha256": sha(raw_path),
        "run_id": run["run_id"], "families": families, "fuzz_breakdown": dict(fuzz),
        "query_replays": query_replays,
        "observed_pass": True,
    }


def audit_package():
    base, plan, sub, results = [read(ROOT / f"{item}.json")
                                for item in ("baseline", "plan", "submission", "results")]
    decision = read(ROOT / "review/decision.json")
    audit = read(ROOT / "evidence/review-audit.json")
    assert type(base["schema_version"]) is int and base["schema_version"] == 1
    assert decision["candidate_id"] == results["candidate_id"] == sub["candidate"]["id"]
    assert decision["submission_id"] == sub["id"]
    assert sha(ROOT / "baseline.json") == results["baseline_sha256"] == sub["baseline_sha256"]
    assert sha(ROOT / "plan.json") == results["plan_sha256"] == sub["plan_sha256"]
    assert sha(ROOT / "tools/audit.py") == audit["tool_sha256"]
    assert all(sha(local(p["path"])) == p["sha256"] for p in sub["candidate"]["artifacts"])
    assert local(sub["results"]) == ROOT / "results.json"
    assert read(local(sub["defects"])) == []
    for m in sub["additional_materials"]:
        local(m["path"])
    requirement_ids = {x["id"] for x in base["requirements"]}
    required = {x["id"] for x in base["requirements"] if x["disposition"] == "required"}
    assert required == {x["requirement"] for x in decision["requirement_checks"]}
    obligations = {r for check in plan["checks"] for r in check["requirement_ids"]}
    assert required <= obligations <= requirement_ids
    ids = {c["id"] for c in plan["checks"]}
    assert ids == {c["id"] for c in results["checks"]} and len(ids) == len(results["checks"]) == len(plan["checks"])
    expected = {k for k, v in audit["families"].items()
                if v["observed"] == v["checks_against_raw_observations"]}
    expected.add("REVIEW-PACK")
    assert expected == ids and audit["observed_pass"]
    valid = set()
    for check in results["checks"]:
        assert check["status"] == "passed" and check["evidence"]
        for reference in check["evidence"]:
            assert sha(local(reference["path"])) == reference["sha256"] and reference["locator"]
        valid.add(check["id"])
    recomputed = {"planned": len(ids), "executed": len(valid), "passed": len(expected)}
    assert results["summary"] == recomputed
    for check in decision["requirement_checks"]:
        assert check["status"] == "pass" and check["reason"]
        assert check["evidence_sufficiency"]["status"] == "sufficient" and not check["evidence_sufficiency"]["gaps"]
        for reference in check["evidence"]:
            assert sha(local(reference["path"])) == reference["sha256"] and reference["locator"]
    assert decision["release_eligibility"] == "eligible" and decision["release_authorization"] is None
    assert decision["decision"] == "pass" and not decision["findings"]
    return {"material_review_at": now(), "submission": sub["id"], "candidate": sub["candidate"]["id"],
            "candidate_sha256": sha(ROOT / "inputs/compare.py"), "independently_recomputed": recomputed,
            "required_obligations": len(required), "bound_evidence": True, "authorization": None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--z3")
    group.add_argument("--package", action="store_true")
    args = parser.parse_args()
    report = audit_run(args.z3) if args.z3 else audit_package()
    print(json.dumps(report, ensure_ascii=False, indent=2))
