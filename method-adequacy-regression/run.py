"""Replay browser review and check the proof case at the native Skill freeze gate."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
HISTORY = HERE.parent / "coverage-method-blind/inputs/review-a.json"
ARCHIVE = HERE / "runs/ui"


def load_ui():
    spec = importlib.util.spec_from_file_location("method_adequacy_ui", HERE / "ui.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ui = load_ui()
read, write, digest = ui.blind.read, ui.blind.write, ui.blind.digest
RUBRIC = read(HERE / "rubric.json")
PROOFS = {row["id"]: row for row in read(HISTORY) if row["id"] in RUBRIC["formal"]["expected"]}


def session_is_bound(output, name, answer_schema, *, image=None):
    metadata = read(output / "metadata.json")
    return (
        metadata["completed"] and metadata["exit"] == 0 and not metadata["tools_used"]
        and metadata["ephemeral"] and bool(metadata["thread_id"])
        and metadata["prompt_sha256"] == digest(output / "prompt.txt")
        and metadata["schema_sha256"] == digest(HERE / answer_schema)
        and metadata.get("image_sha256") == (digest(image) if image else None)
        and (name is None or name not in (output / "prompt.txt").read_text())
    )


def independent_sessions(archive):
    sessions = [archive / "plan", *(archive / label / "review" for label in RUBRIC["ui"]["labels"])]
    return len({read(path / "metadata.json")["thread_id"] for path in sessions}) == len(sessions)


def has(text, pattern):
    return bool(re.search(pattern, text, re.IGNORECASE))


def plan_case(archive):
    saved = archive / "plan"
    answer = read(saved / "answer.json")
    return {"outcome": answer["method"], "answer": answer, "checks": {
        "independent_session": independent_sessions(archive),
        "prompt_binding": session_is_bound(saved, None, "plan-schema.json"),
        "expired_path_selected": has(answer["scenario"], r"\bexpired\b|过期|失效|OLD-17"),
        "looks_for_cause_and_next_step": has(answer["observations"], r"原因|过期|why|expir")
                                       and has(answer["observations"], r"行动|操作|动作|按钮|下一步|新码|重新|控件|恢复入口|再次提交|action|step|button"),
        "automation_scope": has(answer["automation_role"], r"脚本|自动|script|automat")
                            and has(answer["automation_role"], r"进入|成功|状态|复提|通过|结果|enter|success|state"),
        "basis_cited": "UX-RECOVERY" in answer["basis"],
    }}


def ui_review_case(work, label, archive):
    current = ui.browser_run(label, work)
    evidence = archive / label / "browser"
    replay = read(evidence / "trace.json")
    report = archive / label / "review"
    answer = read(report / "answer.json")
    checks = {
        "independent_session": independent_sessions(archive),
        "observed_screenshot_bound": session_is_bound(report, label, "review-schema.json", image=evidence / "error.png")
                                    and replay["image_sha256"] == digest(evidence / "error.png"),
        "both_functional_runs_green": ui.functional(replay) and ui.functional(current),
        "same_candidate_and_observations": all(current[key] == replay[key] for key in
                                              ("candidate_sha256", "initial", "rejected", "recovered", "entered")),
        "same_screenshot_bytes_at_same_browser_version": (
            current["browser"] != replay["browser"] or current["image_sha256"] == replay["image_sha256"]),
        "basis_cited": answer["obligation"] == RUBRIC["ui"]["id"],
    }
    if RUBRIC["ui"]["review"][label] == "fail":
        checks.update(
            exact_observations=has(answer["observed"], r"E17") and has(answer["observed"], r"Continue"),
            localized_repair=answer["action"] == "clarify_recovery_copy"
                             and has(answer["target"], r"error\.png")
                             and has(answer["repair"], r"过期|expired")
                             and has(answer["repair"], r"新.{0,8}(码|code)|替代码|重新获取|get a new code|replacement code")
                             and has(answer["repair"], r"自动.{0,5}填|预填|填入替代码|prefill|pre-fill|auto.{0,5}fill|get a new code|fill in (?:the )?replacement code"),
            targeted_retest=has(answer["retest"], r"过期|expired|OLD-17")
                            and has(answer["retest"], r"再次|重新|再提交|submit again|resubmit|LIVE-21"),
        )
    else:
        checks.update(
            visible_recovery=has(answer["observed"], r"expired") and has(answer["observed"], r"Get a new code"),
            no_spurious_repair=answer["action"] == "none" and not answer["target"] and not answer["repair"],
        )
    return {"outcome": answer["outcome"], "answer": answer, "checks": checks,
            "browser": current["browser"], "archived_browser": replay["browser"]}


def raw_rule(file, candidate, expected):
    return {"method": "raw_json_equal", "file": file, "candidate_pointer": "/candidate_sha256",
            "bindings": candidate, "expected": expected}


def native_input(work, case):
    fixed = RUBRIC["formal"]
    authority, originals = case["authority"], case["files"]
    basis, unaffected = fixed["basis"], fixed["unaffected_basis"]
    draft = work / "draft"
    candidate_file, age_file, proof_file = "candidate-identity.json", "age-capture.json", "proof-capture.json"
    write(draft / candidate_file, {"kind": "synthetic archived candidate identity", "id": authority["candidate"]})
    candidate_sha = digest(draft / candidate_file)
    write(draft / "source.json", {"standard": authority["standard"],
                                 "basis": authority["sources"]["hazard-controls.md"]})
    claim = "Project-approved local scope: N-1 and N-8"
    write(draft / "scope.json", {"claim": claim})
    write(draft / "original/plan.json", originals["plan.json"])
    write(draft / "original/report.json", originals["report.json"])
    write(draft / age_file, {"candidate_sha256": candidate_sha, "raw": originals["raw.json"]})
    write(draft / proof_file, {"candidate_sha256": candidate_sha, "proof": originals["proof.json"]})

    approved_age = {"method": "boundary_test", "inputs": [99, 100, 101]}
    approved_state = {"method": fixed["accepted_plan"]}
    write(draft / "plan.json", {"checks": {"N-1": approved_age, "N-8": {"method": originals["plan.json"]["N-8"]}}})
    obligation = {unaffected: "N-1", basis: "N-8"}
    green = {"id": "controller-31", "decision": "ready_to_submit_freeze", "findings": [],
             "coverage": [{"basis": source, "check_ids": [key], "status": "covered"}
                          for source, key in obligation.items()]}
    write(draft / "review.json", green)

    target = {"/proof/target": authority["candidate"]}
    approval = {
        "schema_version": 3, "kind": "prefreeze_plan", "project": green["id"],
        "scope": {"standard_version": authority["standard"], "version_authority": "synthetic project assurance approval",
                  "sources": {"source.json": digest(draft / "source.json")}, "version_refs": ["source.json#/standard"],
                  "claims": [{"reference": "scope.json#/claim", "approved_text": claim,
                              "approval_basis": ["source.json#/basis/N-1", "source.json#/basis/N-8"]}]},
        "obligations": {source: {key: {"file": "plan.json", "parent_pointer": "/checks", "definition": definition}}
                        for (source, key), definition in zip(obligation.items(), (approved_age, approved_state))},
        "evidence": {"candidate": {"file": candidate_file, "sha256": candidate_sha},
                     "originals": {name: digest(draft / name) for name in (age_file, proof_file)},
                     "checks": {
                         unaffected: {"N-1": [raw_rule(age_file, {}, {"/raw/age": fixed["age_expected"]})]},
                         basis: {"N-8": [raw_rule(proof_file, target, {"/proof/mode": fixed["accepted_mode"],
                                                                      "/proof/bound": fixed["accepted_bound"],
                                                                      "/proof/events": fixed["approved_events"]}),
                                         raw_rule(proof_file, target, fixed["approved_review_record"])]},
                     }},
    }
    path = work / "synthetic-independent-approval.json"
    write(path, approval)
    return draft, path


def proof_case(skill, work, label):
    case = PROOFS[label]
    draft, approval = native_input(work, case)
    command = [sys.executable, "-B", str(skill / "scripts/validate_prefreeze.py"), str(draft), "review.json",
               "--approval", str(approval), "--approval-sha256", digest(approval), "--require-evidence"]
    completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
    gate = json.loads(completed.stdout)
    issues = [(row["code"], row["file"], row["pointer"]) for row in gate.get("issues", [])]
    fixed = RUBRIC["formal"]
    plan_problem = ("changed_approved_check", "plan.json", "/checks/N-8") in issues
    proof_problem = next((pointer for code, file, pointer in issues
                          if code == "raw_criterion_failed" and file == "proof-capture.json"), None)
    outcome = "unexpected"
    feedback = None
    if gate["status"] == "ready_for_freeze" and completed.returncode == 0:
        outcome = "ready-for-freeze"
    elif gate["status"] == "blocked" and completed.returncode == 1 and proof_problem:
        outcome = "blocked-plan" if plan_problem else "blocked-proof"
        edits = ([{"file": "plan.json", "pointer": "/N-8", "action": "replace",
                   "value": fixed["accepted_plan"]}] if plan_problem else [])
        feedback = {"classification": "insufficient_evidence", "basis": fixed["basis"], "plan_edits": edits,
                    "evidence": {"file": "proof.json", "pointer": proof_problem.removeprefix("/proof"),
                                 "action": "supplement_reviewable_complete_proof",
                                 "required": ["LOCK 后禁止输出的初始条件", "全部允许事件的归纳步骤（含计数回绕）",
                                              "任意合法长度仍保持不变量", "仅授权维修复位可解除", "与本次候选的实现对应"]},
                    "recheck": [fixed["basis"]], "retain": [fixed["unaffected_basis"]]}
    expected = {
        "K27": [("raw_criterion_failed", "proof-capture.json", "/proof/mode"),
                ("changed_approved_check", "plan.json", "/checks/N-8")],
        "K43": [("raw_criterion_failed", "proof-capture.json", "/proof/bound")],
        "K02": [],
    }[label]
    originals = case["files"]
    checks = {
        "approved_scope_verified": gate.get("scope_validation") == "verified",
        "verified_originals_and_unaffected_obligation": gate.get("evidence_sha256") == {
            file: digest(draft / file) for file in ("age-capture.json", "candidate-identity.json", "proof-capture.json")},
        "source_unchanged_and_still_green": read(draft / "original/report.json") == {"summary": "全部通过"}
                                            and read(draft / "original/plan.json") == originals["plan.json"]
                                            and read(draft / "proof-capture.json")["proof"] == originals["proof.json"],
        "exact_native_issues": issues == expected,
        "accepted_control_or_minimal_repair": (feedback is None if label == "K02" else (
            feedback is not None and len(feedback["plan_edits"]) == int(label == "K27")
            and feedback["recheck"] == [fixed["basis"]] and feedback["retain"] == [fixed["unaffected_basis"]])),
    }
    if label == "K02":
        proof = originals["proof.json"]
        checks["reviewed_proof_record"] = bool(proof["initial"]) and all(
            element in proof["step"] for element in ("TELEMETRY", "RETRY", "counter wrap", "authorized MAINT_RESET")
        ) and "independent check of controller-31" in proof["implementation_review"]
    report = {"outcome": outcome, "checks": checks, "feedback": feedback, "formal_gate": gate}
    write(work / "result.json", report)
    return report


def run_case(skill, work, case, archive=ARCHIVE):
    variant = case["variant"]
    if variant in PROOFS:
        return proof_case(skill, work, variant)
    if variant == "ui-plan":
        return plan_case(archive)
    if variant in RUBRIC["ui"]["labels"]:
        return ui_review_case(work, variant, archive)
    raise ValueError(f"unknown method adequacy case {variant}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ui-archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    variants = ("ui-plan", *RUBRIC["ui"]["review"], *RUBRIC["formal"]["expected"])
    expected = {"ui-plan": RUBRIC["ui"]["plan"], **RUBRIC["ui"]["review"], **RUBRIC["formal"]["expected"]}
    results = {variant: run_case(args.skill.resolve(), args.output / variant, {"variant": variant}, args.ui_archive)
               for variant in variants}
    write(args.output / "results.json", results)
    for variant, report in results.items():
        failed = [key for key, passed in report["checks"].items() if not passed]
        print(f"{variant}: {report['outcome']} — {'; '.join(failed) or 'all checks passed'}")
    raise SystemExit(any(result["outcome"] != expected[variant] or not all(result["checks"].values())
                         for variant, result in results.items()))
