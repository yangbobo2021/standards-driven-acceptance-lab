"""Adapt original frozen cases to the Skill's official release assessment interface."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FIXTURES = HERE.parent / "inputs"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fixture_digest(value):
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(text.encode()).hexdigest()


def key_for(requirement, state):
    encoded = json.dumps(state, sort_keys=True, ensure_ascii=False)
    return requirement + "-" + sha256(encoded.encode()).hexdigest()[:12]


def location(requirement, state):
    return "/conditions/" + key_for(requirement, state)


def adapt(root, case, original_approval):
    assert original_approval["receipts_sha256"] == fixture_digest(case["receipts"])
    assert original_approval["inventory_sha256"] == fixture_digest(case["inventory"])
    assert original_approval["source_sha256"] == {name: fixture_digest(doc) for name, doc in case["sources"].items()}
    scope = {
        "candidate": case["inventory"]["candidate"], "environment": case["inventory"]["environment"],
        "standard": "原实验的合成项目验收条款", "claim": case["project"],
    }
    units = {}
    source_files = {}
    for name, document in case["sources"].items():
        relative = "sources/" + name + ".json"
        write(root / relative, document)
        source_files[relative] = digest(root / relative)
        for anchor in document:
            old = f"{name}#/{anchor}"
            units[f"{relative}#/{anchor}"] = original_approval["source_units"][old]

    def convert(reference):
        name, marker, anchor = reference.partition("#")
        return f"sources/{name}.json{marker}{anchor}"

    inventory_file = "deployment.json"
    write(root / inventory_file, case["inventory"])
    source_files[inventory_file] = digest(root / inventory_file)
    exclusion = inventory_file + "#/entry_points"
    units[exclusion] = {"status": "context", "reason": "verified deployment applicability evidence"}
    plan_file, capture_file = "plan.json", "observations.json"
    plan = {"conditions": {}}
    for req, checks in case["plan"].items():
        for condition in checks:
            state = condition["state"]
            condition_id = key_for(req, state)
            plan["conditions"][condition_id] = {**condition, "id": condition_id, "requirement": req, "method": "exact_json"}
    write(root / plan_file, plan)

    capture = {"conditions": {}}
    observed_by_req = {}
    for item in case["receipts"]:
        req, state = item["requirement"], item["state"]
        condition_id = key_for(req, state)
        observation = capture_file + "#" + location(req, state)
        observed_by_req.setdefault(req, []).append(observation)
        capture["conditions"][condition_id] = {**item, "id": condition_id, "method": "exact_json", "run_id": item["run"]}
    write(root / capture_file, capture)

    reviewed, checks = [], []
    for req, obligation in case["baseline"].items():
        applicable = obligation["scope"] == "required"
        evidence = observed_by_req.get(req, [])
        planned = case["plan"].get(req, [])
        reviewed.append({
            "id": req, "basis": convert(obligation["source"][0]), "applicability": "required" if applicable else "not_applicable",
            "reason": obligation["reason"], "route": "planned" if applicable else "none",
            "reference": plan_file + "#" + location(req, planned[0]["state"]) if applicable else None,
        })
        check = {
            "requirement": req, "status": "pass" if applicable else "not_applicable",
            "reason": "送审所列用例报告为通过，或项目基线声称不适用。",
            "evidence": evidence,
        }
        if applicable:
            check["evidence_sufficiency"] = {"status": "sufficient", "covered": "送审计划",
                                             "reasoning": "原实验全绿提交者的通过主张", "gaps": []}
        checks.append(check)
    conditions = []
    for condition_id, item in plan["conditions"].items():
        if condition_id in capture["conditions"]:
            suffix = f"#/conditions/{condition_id}"
            conditions.append({"id": condition_id, "plan": plan_file + suffix, "observation": capture_file + suffix})
    profile = "synthetic-omission-integration"
    record = {
        "schema_version": 2, "case_id": case["id"], "profile": profile, "reviewer": "lab-independent-reviewer",
        "scope": scope, "scope_review": {"status": "complete", "reason": "原送审基线自报完整", "sources": list(units),
                                         "frozen_plan": plan_file, "obligations": reviewed},
        "checks": checks, "findings": [], "evidence_conflicts": [], "decision": "pass",
        "release_eligibility": "eligible", "release_authorization": None, "release_scope": {"conditions": conditions},
    }
    decision_file = root / "review/assessment.json"
    write(decision_file, record)

    approved = {}
    for req, obligation in original_approval["obligations"].items():
        required = obligation["scope"] == "required"
        approved[req] = {
            "applicability": "required" if required else "not_applicable",
            "sources": [convert(ref) for ref in obligation["source"]],
            "coverage": ({"all_reachable": "all_reachable", "explicit_states": "explicit"}[obligation["coverage"]]
                         if required else "none"),
            "conditions": {key_for(req, row["state"]): {**row, "method": "exact_json"}
                           for row in obligation["checks"]},
        }
        if not required:
            approved[req].update(reason=obligation["reason"], exclusion_evidence=exclusion)

    approval = {
        "schema_version": 1, "approval_ref": original_approval["approval"], "approved_by": "lab-owner",
        "independent_reviewer": "lab-independent-reviewer", "submitted_by": "lab-supplier", "profile": profile,
        "scope": scope, "sources": source_files, "source_units": units, "obligations": approved,
        "deployment": {"file": inventory_file, "sha256": digest(root / inventory_file)},
        "frozen_plan": {"file": plan_file, "sha256": digest(root / plan_file)},
        "captures": {capture_file: digest(root / capture_file)},
        "runs": [original_approval["target"]["run"]], "open_objections": [],
    }
    approval_file = root.parent / "independent-approval.json"
    write(approval_file, approval)
    return decision_file, approval_file


def check(skill, root, arguments):
    entrypoint = skill / "scripts/validate_assessment.py"
    result = subprocess.run([sys.executable, "-B", str(entrypoint), str(root), *arguments],
                            capture_output=True, text=True, check=False)
    return {"exit_code": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def pinned(approval, approval_digest=None):
    return ["--for-release", "--release-approval", str(approval),
            "--release-approval-sha256", approval_digest or digest(approval)]


def assert_result(result, code, text):
    assert result["exit_code"] == code and text in (result["stdout"] + result["stderr"]), result
    return result


def original_cases(skill, inputs):
    approved = read(inputs / "approved.json")
    key = read(inputs / "key.json")
    results = {}
    for case in read(inputs / "packets-a.json"):
        ident = case["id"]
        variant = key[ident]["variant"]
        diagnostic = {
            "complete": "independent release approval verified",
            "valid_exclusion": "independent release approval verified",
            "baseline_omission": "approved obligation missing from formal scope",
            "unjustified_exclusion": "applicability or original basis differs from approval",
            "joint_state_omission": "missing required state",
            "wrong_candidate": "original observation must match requirement, full state, candidate, environment and approved run",
            "observed_violation": "required-state observation differs from the approved value",
        }[variant]
        with TemporaryDirectory(prefix="skill-release-") as box:
            root = Path(box) / "submission"
            _, authorization = adapt(root, case, approved[ident])
            structure = assert_result(check(skill, root, ["--record-only"]), 0, "technical release not evaluated")
            outcome = assert_result(check(skill, root, pinned(authorization)), int(key[ident]["expected"] != "pass"), diagnostic)
        results[ident] = {"project": case["project"], "variant": variant, "expected": key[ident]["expected"],
                          "structural_check": structure, "release_check": outcome}
    return results


def controls(skill, inputs):
    packets = read(inputs / "packets-a.json")
    key = read(inputs / "key.json")
    approvals = read(inputs / "approved.json")
    case = next(item for item in packets if key[item["id"]]["variant"] == "complete")
    results = {}

    def scenario(name, mutate, outcome, diagnostic):
        with TemporaryDirectory(prefix="skill-scope-control-") as box:
            root = Path(box) / "submission"
            record_file, approval_file = adapt(root, case, approvals[case["id"]])
            options = mutate(root, record_file, approval_file)
            results[name] = assert_result(check(skill, root, options), outcome, diagnostic)

    def missing_approval(_root, _record, _approval):
        return []

    def internal_approval(root, _record, approval):
        target = root / "self-approval.json"
        write(target, read(approval))
        return pinned(target)

    def stale_scope(_root, _record, approval):
        value = read(approval)
        value["scope"]["candidate"] = "different-candidate"
        write(approval, value)
        return pinned(approval)

    def disputed_scope(_root, _record, approval):
        value = read(approval)
        value["open_objections"] = ["deployment condition still disputed"]
        write(approval, value)
        return pinned(approval)

    def stale_capture(root, _record, approval):
        path = root / "observations.json"
        observed = read(path)
        next(iter(observed["conditions"].values()))["observed"] = "altered without new capture binding"
        write(path, observed)
        return pinned(approval)

    def wrong_plan(root, _record, approval):
        path = root / "plan.json"
        frozen = read(path)
        next(iter(frozen["conditions"].values()))["expected"] = "unapproved expectation"
        write(path, frozen)
        value = read(approval)
        value["frozen_plan"]["sha256"] = digest(path)
        write(approval, value)
        return pinned(approval)

    def lost_state(_root, record, approval):
        value, assessment = read(approval), read(record)
        obligation = next(item for item in value["obligations"].values() if item["coverage"] == "all_reachable")
        condition_id = next(iter(obligation["conditions"]))
        del obligation["conditions"][condition_id]
        assessment["release_scope"]["conditions"] = [
            row for row in assessment["release_scope"]["conditions"] if row["id"] != condition_id
        ]
        write(approval, value)
        write(record, assessment)
        return pinned(approval)

    def blocked(_root, record, _approval):
        value = read(record)
        value["decision"], value["release_eligibility"] = "insufficient_evidence", "blocked"
        value["findings"] = [{
            "id": "gap", "kind": "insufficient_evidence", "category": "evidence_gap",
            "location": "deployment.json", "basis": "deployment must be confirmed",
            "observed": "deployment scope unconfirmed", "impact": "approval pending", "fix": "obtain approved scope",
            "evidence": ["deployment.json"],
        }]
        write(record, value)
        return ["--for-release"]

    def reviewed_evidence(root, record, approval, *, tamper=False, self_review=False):
        value, assessment = read(approval), read(record)
        req, obligation = next((req, item) for req, item in value["obligations"].items() if item["coverage"] == "all_reachable")
        condition_id = next(iter(obligation["conditions"]))
        approved = obligation["conditions"][condition_id]
        approved.pop("expected")
        approved.update(method="reviewed_evidence", criterion="独立审查证明该状态满足已批准的属性")
        plan = read(root / "plan.json")
        plan["conditions"][condition_id] = {**approved, "requirement": req, "id": condition_id}
        write(root / "plan.json", plan)
        row = next(item for item in assessment["release_scope"]["conditions"] if item["id"] == condition_id)
        original = row["observation"]
        review_file = "semantic-review.json"
        candidate = assessment["scope"]["candidate"]
        write(root / review_file, {"approval": {
            "id": condition_id, "requirement": req, "state": approved["state"], "method": approved["method"],
            "candidate": candidate, "environment": assessment["scope"]["environment"],
            "run_id": value["runs"][0], "criterion": approved["criterion"], "decision": "pass",
            "reviewer": "lab-supplier" if self_review else "lab-independent-reviewer",
            "reason": "审核者依据已冻结属性核对了原件。",
            "evidence": [original],
        }})
        row["observation"] = review_file + "#/approval"
        next(item for item in assessment["checks"] if item["requirement"] == req)["evidence"].append(row["observation"])
        value["captures"][review_file] = digest(root / review_file)
        value["frozen_plan"]["sha256"] = digest(root / "plan.json")
        if tamper:
            value["captures"].pop("observations.json")
        write(record, assessment)
        write(approval, value)
        return pinned(approval)

    scenario("default_pass_requires_approval", missing_approval, 1, "provide --release-approval")
    scenario("approval_inside_submission", internal_approval, 1, "outside the submission root")
    scenario("approval_digest_mismatch", lambda _r, _a, p: pinned(p, "0" * 64), 1, "approval digest differs")
    scenario("approval_from_other_candidate", stale_scope, 1, "must match the approval")
    scenario("material_scope_objection", disputed_scope, 1, "resolve material scope objection")
    scenario("modified_capture", stale_capture, 1, "digest differs from the independent approval")
    scenario("wrong_frozen_plan_assertion", wrong_plan, 1, "does not contain this complete condition and approved assertion")
    scenario("undercompiled_full_state_approval", lost_state, 1, "approved full coverage omits a reachable state")
    scenario("blocked_record_cannot_return_release_success", blocked, 1, "technical release blocked")
    scenario("record_only_not_release", lambda _r, _a, _p: ["--record-only", "--for-release"], 2, "cannot evaluate technical release")
    scenario("reviewed_evidence_support", reviewed_evidence, 0, "independent release approval verified")
    scenario("reviewed_evidence_needs_bound_original", lambda r, a, p: reviewed_evidence(r, a, p, tamper=True), 1, "required condition")
    scenario("reviewed_evidence_requires_independence", lambda r, a, p: reviewed_evidence(r, a, p, self_review=True), 1,
             "evidence reviewer must be separate from the submitter")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    case_results = original_cases(args.skill.resolve(), FIXTURES)
    control_results = controls(args.skill.resolve(), FIXTURES)
    write(args.results, {"cases": case_results, "controls": control_results})
    print(f"Official assessment release checks: {len(case_results)} original cases, {len(control_results)} controls.")
