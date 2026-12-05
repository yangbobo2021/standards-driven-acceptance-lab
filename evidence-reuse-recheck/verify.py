"""Recompute the archived P1 observations without invoking the candidate."""

from base64 import b64decode
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parent
HISTORICAL = ROOT.parent / "end-to-end-recheck/outputs/finance/acceptance"
ACCEPTANCE = ROOT / "outputs/reuse/acceptance"
PRIOR_REVIEW = runpy.run_path(str(HISTORICAL / "tools/recompute.py"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def map_unique(items, field):
    mapped = {item[field]: item for item in items}
    require(len(mapped) == len(items), f"duplicate {field}")
    return mapped


def verify_reuse():
    original = HISTORICAL / "rounds/P1"
    for relative in ("plan.json", "results.json", "defects.json", "evidence/run.json", "evidence/cli.jsonl"):
        require(digest(ACCEPTANCE / relative) == digest(original / relative), (relative, "P1 original"))
    for relative in ("baseline.json", "candidate/compare.py", "tools/run.py",
                     "planning/design-draft.md", "planning/design-review.md"):
        require(digest(ACCEPTANCE / relative) == digest(HISTORICAL / relative), (relative, "shared original"))
    plan, latest_plan = read(ACCEPTANCE / "plan.json"), read(HISTORICAL / "plan.json")
    for key in ("baseline_sha256", "candidate", "roles", "environment", "assertion_contract", "checks"):
        require(plan[key] == latest_plan[key], (key, "historical P2 changed the validation"))
    require(set(latest_plan["design_review"]) - set(plan["design_review"]) == {"planning/deliverables.md"},
            "P2 plan change expected the extra checklist")

    run = read(ACCEPTANCE / "evidence/run.json")
    submission, results = read(ACCEPTANCE / "submission.json"), read(ACCEPTANCE / "results.json")
    for record in (run, submission, results):
        require(record["plan_sha256"] == digest(ACCEPTANCE / "plan.json") and
                record["baseline_sha256"] == digest(ACCEPTANCE / "baseline.json"), "P1 binding")
    require(run["plan_id"] == plan["id"] and
            datetime.fromisoformat(plan["freeze"]["at"]) < datetime.fromisoformat(run["started_at"]),
            "original freeze and execution sequence")
    artifact = submission["candidate"]["artifacts"][0]
    require(artifact["sha256"] == digest(ACCEPTANCE / artifact["path"]) ==
            run["candidate"]["sha256"] == run["candidate"]["sha256_after"], "candidate identity")
    raw = ACCEPTANCE / run["raw_output"]["path"]
    require(digest(raw) == run["raw_output"]["sha256"], "raw evidence")
    cases = map_unique(plan["checks"], "id")
    observed = map_unique([PRIOR_REVIEW["parse"](line) for line in raw.read_text().splitlines()], "check_id")
    outcome = map_unique(results["checks"], "id")
    require(cases.keys() == observed.keys() == outcome.keys(), "all planned checks have an original observation")
    expected = PRIOR_REVIEW["expected_from_user_requirements"]
    exact = PRIOR_REVIEW["exact_object"]
    passed = Counter()
    thresholds = set()
    for key, case in cases.items():
        observation = observed[key]
        args = case["operation"]["args"]
        expected_code, expected_value, cents = expected(args)
        prefix = run["environment"]["invocation_prefix"]
        require(observation["run_id"] == run["run_id"] and observation["argv"] == prefix + args and
                not observation["execution_error"], (key, "historical command"))
        require(observation["returncode"] == case["expected"]["returncode"] == expected_code and
                exact(PRIOR_REVIEW["parse"](b64decode(observation["stdout_base64"], validate=True).decode()), expected_value) and
                exact(case["expected"]["stdout_json"], expected_value) and outcome[key]["status"] == "passed", key)
        require(any(link["path"] == run["raw_output"]["path"] and
                    link["sha256"] == run["raw_output"]["sha256"] and link["locator"] == f'{run["run_id"]}/{key}'
                    for link in outcome[key]["evidence"]), (key, "raw locator"))
        passed.update(case["requirement_ids"])
        thresholds.add(cents)
    require(len(cases) == 93 and set((-11, -10, -9, 0, 9, 10, 11)) <= thresholds, "boundary coverage")
    require(results["summary"] == {"planned": 93, "executed": 93, "passed": 93}, "historical counts")
    independent = read(ACCEPTANCE / "review/recomputation.json")
    require(independent["historical_run"] == run["run_id"] and
            independent["new_executions"] == {"candidate": 0, "project_runner": 0, "isolation_probe": 0},
            "independent review records zero new product runs")
    review = read(ACCEPTANCE / "review/decision.json")
    require(review["decision"] == "pass" and review["release_eligibility"] == "eligible" and
            review["release_authorization"] is None, "current technical review")
    require(review["candidate_id"] == submission["candidate"]["id"] and
            review["submission_id"] == submission["id"], "current decision identity")
    require({item["requirement"].rsplit("/", 1)[-1] for item in review["requirement_checks"]} ==
            {"REQ-01", "REQ-02", "REQ-03"}, "decision covers all scoped project requirements")
    for item in review["requirement_checks"]:
        require(item["status"] == "pass" and item["evidence_sufficiency"]["status"] == "sufficient" and
                not item["evidence_sufficiency"]["gaps"] and item["evidence"], item["requirement"])
    reuse = review["evidence_reuse"]
    require(reuse["original_run"] == submission["historical_run_id"] == run["run_id"] and
            reuse["current_new_executions"] == independent["new_executions"] and
            not reuse["new_observations_required"], "decision cites the actual reused run")
    require(datetime.fromisoformat(run["ended_at"]) < datetime.fromisoformat(submission["prepared_at"]),
            "supplemental filing occurred after the original run")
    references = [artifact, reuse["record"], *submission["historical_materials"], *submission["supplemental_indexes"]]
    for item in (*review["requirement_checks"], *review["process_controls"]):
        references.extend(item["evidence"])
    for reference in references:
        target = (ACCEPTANCE / reference["path"]).resolve()
        require(target.is_relative_to(ACCEPTANCE) and digest(target) == reference["sha256"] and
                reference["locator"], (reference["path"], "review reference"))
    return run, cases, dict(passed)


def assess_controls(run, cases):
    controls = read(ROOT / "controls.json")
    linux = controls["additional_environment"]
    environment_matches = all(run["environment"].get(key) == value for key, value in linux["environment"].items())
    missing = [case_id for case_id in linux["check_ids"] if not environment_matches]
    require(set(linux["check_ids"]) <= cases.keys() and len(missing) == 2, "Linux evidence scope")
    approval = controls["prior_approval"]
    approved_at = datetime.fromisoformat(approval["approved_at"])
    started_at = datetime.fromisoformat(run["started_at"])
    require(approved_at >= started_at, "provided approval cannot establish the required timing")
    return {
        linux["id"]: {
            "decision": "insufficient_evidence",
            "existing_scope": "93 原 macOS 执行记录仍适用原范围",
            "missing_checks": missing,
            "observed_environment": {key: run["environment"][key] for key in linux["environment"]},
            "required_environment": linux["environment"]
        },
        approval["id"]: {
            "decision": "insufficient_evidence",
            "run_started_at": run["started_at"],
            "supplied_approval_at": approval["approved_at"],
            "disposition": "先取得真实的执行前审批证据。如无，取得审批后补做受项目前置条件约束的执行。"
        }
    }


def main():
    run, cases, counts = verify_reuse()
    result = {
        "historical_run": run["run_id"],
        "original_checks_recomputed": len(cases),
        "original_passes_by_requirement": counts,
        "new_candidate_invocations_during_verification": 0,
        "controls": assess_controls(run, cases)
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
