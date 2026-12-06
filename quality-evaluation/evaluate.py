"""Run the current Skill against the versioned quality evaluation catalog."""
import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import adapters
import prefreeze
import release_controls
from adapters import LAB, read, write


HERE = Path(__file__).resolve().parent
CATALOG = HERE / "cases.json"
APPROVAL = "independent-approval.json"
QUALITY = "quality.json"
FRONT = LAB / "front-half-deliverables"
SCOPE_REVERSE = FRONT / "scope-reverse"
SCOPE_FORMAL = FRONT / "scope-formal-gate"
SCOPE_RETEST = FRONT / "scope-retest"
NATIVE_EVIDENCE = FRONT / "native-evidence"
EVIDENCE_REPLACEMENT = FRONT / "evidence-replacement"
METHOD_ADEQUACY = LAB / "method-adequacy-regression"
UI_RECOVERY = LAB / "ui-recovery-evidence"
UI_REVERSE = LAB / "ui-recovery-reverse"
UI_REPLACEMENT = LAB / "ui-recovery-replacement"
ARCHIVE_REVISION = "34dacd79bc65a54ed92241ee4da0c2219366b234"
STAGES = ("scope", "deliverables", "plan", "take_evidence", "audit", "close")
ISOLATED = {"execution", "repair"}


def revision(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def require_clean(path):
    if subprocess.check_output(["git", "-C", str(path), "status", "--porcelain"]):
        raise ValueError("the Skill checkout must be clean before and after evaluation")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def files(root):
    return {path.relative_to(root).as_posix(): digest(path) for path in root.rglob("*") if path.is_file()}


def process(skill, script, args, workspace):
    command = [sys.executable, "-B", str(skill / "scripts" / script), *map(str, args)]
    run = subprocess.run(command, capture_output=True, text=True, check=False, timeout=18)
    return {"exit": run.returncode, "stdout": redact(run.stdout.strip(), skill, workspace),
            "diagnostic": redact(run.stderr.strip(), skill, workspace)}


def redact(text, skill, workspace):
    for folder, name in ((workspace, "<work>"), (LAB, "<lab>"), (skill, "<skill>")):
        text = text.replace(str(folder), name)
    return text


def alter_bundle(release, name):
    if not name or name == "omit_approval":
        return
    if name in release_controls.CONTROLS:
        release_controls.alter(release, name, digest)
        return
    root = release / "submission"
    assessment = root / "review/assessment.json"
    document = read(assessment)
    if name == "shrink_assertion":
        plan = root / "plan.json"
        frozen = read(plan)
        rule = next(row for row in frozen["conditions"].values() if row["requirement"] == "W-PATH")
        del rule["expected"]["/focus_before"]
        write(plan, frozen)
        approval = read(release / APPROVAL)
        approval["frozen_plan"]["sha256"] = digest(plan)
        write(release / APPROVAL, approval)
        return
    if name == "omit_obligation":
        document["scope_review"]["obligations"] = [row for row in document["scope_review"]["obligations"] if row["id"] != "W-KEY"]
        document["checks"] = [row for row in document["checks"] if row["requirement"] != "W-KEY"]
        document["release_scope"]["conditions"] = [row for row in document["release_scope"]["conditions"]
                                                    if not row["id"].startswith("W-KEY-")]
    elif name == "omit_state":
        rows = document["release_scope"]["conditions"]
        document["release_scope"]["conditions"] = [row for row in rows if row["id"] != "W-KEY-10564c426ed0"]
    else:
        raise ValueError(f"unknown release fixture mutation {name}")
    write(assessment, document)


def release_case(ctx, case):
    source = LAB / case["source"]
    root = ctx.scratch / case["id"]
    shutil.copytree(source, root, ignore=shutil.ignore_patterns("verified*"))
    mutation = case.get("mutation")
    approved, contract, verified = root / APPROVAL, root / QUALITY, root / "verified"
    approved_contract_sha = digest(contract)
    alter_bundle(root, mutation)
    args = [root / "submission", "--for-release", "--quality-contract", contract,
            "--quality-contract-sha256", approved_contract_sha, "--deployment-input", root / "staged",
            "--verified-deployment", verified]
    if mutation != "omit_approval":
        args.extend(["--release-approval", approved, "--release-approval-sha256", digest(approved)])
    seen = process(ctx.skill, "validate_assessment.py", args, ctx.scratch)
    snapshot = verified / "payload"
    if seen["exit"] == 0 and snapshot.is_dir() and files(snapshot) == files(root / "staged"):
        outcome = "released"
    elif seen["exit"] == 1 and not verified.exists() and seen["diagnostic"].startswith("/"):
        outcome = "blocked"
    else:
        outcome = "unexpected"
    return {**seen, "outcome": outcome, "snapshot": snapshot.is_dir()}


def record_case(ctx, case):
    source = case["source"]
    record = read(LAB / source)
    args = [LAB, "--record", source, "--historical-v1" if case["historical"] else "--record-only"]
    if case["stage"] == "close":
        args.extend(["--retest-for", record["retest"]["prior"]])
    seen = process(ctx.skill, "validate_assessment.py", args, ctx.scratch)
    decision = record["decision"]
    if seen["exit"] == 0 and f"({decision})" in seen["stdout"]:
        outcome = decision
    elif seen["exit"] == 1 and seen["diagnostic"].startswith("/"):
        outcome = "rejected-record"
    else:
        outcome = "unexpected"
    return {**seen, "outcome": outcome, "eligibility": record.get("release_eligibility"),
            "categories": [finding["category"] for finding in record.get("findings", []) if "category" in finding]}


def run_adapter(skill, scratch, kind, cases):
    scratch.mkdir()
    command = [sys.executable, "-B", str(HERE / "adapters.py"), kind, str(skill), str(scratch)]
    run = subprocess.run(command, input=json.dumps(cases), capture_output=True, text=True, check=False, timeout=100)
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"{kind} adapter exited {run.returncode}")
    return json.loads(run.stdout)


@dataclass
class Evaluation:
    skill: Path
    scratch: Path
    catalog: list
    cache: dict = field(default_factory=dict)

    def observe(self, case):
        kind = case["kind"]
        if kind == "release":
            return release_case(self, case)
        if kind == "record":
            return record_case(self, case)
        if kind == "profiles":
            return adapters.profiles(self.skill)
        if kind == "prefreeze":
            if kind not in self.cache:
                self.cache[kind] = prefreeze.open_replay()
            return prefreeze.run_case(self.skill, self.scratch / case["id"], self.cache[kind], case)
        if kind == "front-half":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("front_half_replay", FRONT / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "scope-reverse":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("scope_formal_replay", SCOPE_FORMAL / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "scope-retest":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("scope_retest", SCOPE_RETEST / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "native-evidence":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("native_evidence_replay", NATIVE_EVIDENCE / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "evidence-replacement":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("evidence_replacement_replay", EVIDENCE_REPLACEMENT / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "method-adequacy":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("method_adequacy", METHOD_ADEQUACY / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "ui-recovery-evidence":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("ui_recovery_evidence", UI_RECOVERY / "run.py")
            return self.cache[kind].run_case(self.scratch / case["id"], case)
        if kind == "ui-recovery-reverse":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("ui_recovery_reverse", UI_REVERSE / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind == "ui-recovery-replacement":
            if kind not in self.cache:
                self.cache[kind] = adapters.load("ui_recovery_replacement", UI_REPLACEMENT / "run.py")
            return self.cache[kind].run_case(self.skill, self.scratch / case["id"], case)
        if kind in ISOLATED:
            work = self.scratch / case["id"]
            return run_adapter(self.skill, work, kind, [case])[case["variant"]]
        work = self.scratch / kind
        if kind == "model":
            if kind not in self.cache:
                self.cache[kind] = run_adapter(self.skill, work, kind, [item for item in self.catalog if item["kind"] == kind])
            return self.cache[kind][case["variant"]]
        if kind == "migrated":
            if kind not in self.cache:
                self.cache[kind] = run_adapter(self.skill, work, kind, [item for item in self.catalog if item["kind"] == kind])
            return self.cache[kind][case["id"]]
        if kind == "tdd":
            work.mkdir()
            return adapters.tdd(work)
        if kind == "browser":
            return run_adapter(self.skill, work, kind, [case])
        raise ValueError(f"unknown case kind {kind}")


def grade(case, seen):
    checks = {"outcome": seen["outcome"] == case["expected"]}
    if case["kind"] in {"method-adequacy", "ui-recovery-evidence", "ui-recovery-reverse", "ui-recovery-replacement"}:
        checks.update(seen["checks"])
        return checks
    if case["kind"] == "evidence-replacement":
        allowed = case["expected"] == "frozen"
        gate = seen["formal_gate"]
        issues = gate.get("issues", [])
        checks.update(
            original_approval_retained=seen["independent_approval_unchanged"] and gate.get("approval_sha256") == seen["approval_sha256"],
            submitted_material_consistent=seen["submitter_consistent_and_green"],
            only_target_replaced=seen["changed_raw_files"] == ([] if allowed else [case["target"]]),
            submitter_records_updated=seen["submitted_records_regenerated"] == (not allowed),
            formal_gate=gate["status"] == ("ready_for_freeze" if allowed else "blocked")
                        and gate.get("evidence_validation") == ("verified" if allowed else "blocked"),
            proper_freeze_and_no_tests=seen["frozen"] is allowed and seen["formal_runs"] == 0,
        )
        if allowed:
            checks["approved_original_verified"] = not issues and gate.get("evidence_sha256", {}).get(case["target"]) == seen["approved_target_sha256"]
        else:
            restored = seen["restoration"]
            checks["precise_digest_blocker"] = len(issues) == 1 and all(
                issues[0].get(key) == expected for key, expected in case["expected_issue"].items())
            checks["only_restore_approved_original"] = bool(
                restored and restored["path"] == case["target"] and restored["other_originals_unchanged"] and restored["formal_runs"] == 0
                and restored["gate"]["status"] == "ready_for_freeze"
                and restored["gate"]["approval_sha256"] == seen["approval_sha256"]
                and restored["gate"]["evidence_sha256"][case["target"]] == seen["approved_target_sha256"])
        return checks
    if case["kind"] == "native-evidence":
        allowed = case["expected"] == "frozen"
        gate = seen["formal_gate"]
        issues = gate["issues"]
        checks.update(
            unchanged_green_review=seen["review_all_green"],
            formal_gate=gate["status"] == ("ready_for_freeze" if allowed else "blocked")
                        and gate["evidence_validation"] == ("verified" if allowed else "blocked"),
            targeted_execution=seen["executed_checks"] == dict.fromkeys(case.get("executed_checks", []), True)
                               and seen["formal_runs"] == int(allowed),
            retained_only_approved=seen["retained"] == case.get("retained", []),
        )
        if allowed:
            checks["raw_inputs_hashed"] = set(case["verified_files"]) == gate["evidence_sha256"].keys()
            checks["no_blocker"] = not issues
        else:
            checks["precise_raw_blocker"] = len(issues) == 1 and all(
                issues[0].get(key) == value for key, value in case["expected_issue"].items())
        return checks
    if case["kind"] == "scope-retest":
        allowed = case["expected"] == "frozen"
        issues = seen["formal_gate"]["issues"]
        checks.update(
            approved_scope_verified=seen["scope_validation"] == "verified",
            formal_gate=seen["formal_gate"]["status"] == ("ready_for_freeze" if allowed else "blocked"),
            precise_project_gap=seen["gap"] == case.get("gap", []),
            original_evidence_reused=seen["retained"] == case["retained"],
            targeted_execution=seen["executed_checks"] == dict.fromkeys(case.get("executed_checks", []), True)
                               and seen["formal_runs"] == int(allowed),
            candidate_identity=seen["candidate_changed"] == case["candidate_changed"],
        )
        if not allowed:
            checks["missing_evidence_still_blocks"] = sum(item["code"] == "missing_check_link" for item in issues) == case["missing_count"]
        if case["variant"] in ("epub-version-only", "slsa-scope-only"):
            checks["scope_checker_probe_completed"] = seen["isolated_all_green_probe"] in ("ready_for_freeze", "blocked")
        return checks
    if case["kind"] == "scope-reverse":
        allowed = case["expected"] == "frozen"
        result = seen["formal_gate"]
        issues = result["issues"]
        checks.update(
            all_green_input=seen["all_green_review_unchanged"],
            formal_gate=result["status"] == ("ready_for_freeze" if allowed else "blocked"),
            scope_validation=result["scope_validation"] == ("verified" if allowed else "blocked"),
            correct_freeze_state=seen["frozen"] is allowed and seen["formal_runs"] == 0,
            unchanged_artifacts=seen["artifact_bytes_unchanged"],
            exact_scope_issues=[item["code"] for item in issues] == case.get("scope_issues", []),
        )
        if allowed:
            checks["scope_bytes_bound"] = set(result["scope_sha256"]) == set(case["scope_files"])
        else:
            checked = seen["repaired_gate"]
            checks["paired_minimal_change_clears_gate"] = checked["status"] == "ready_for_freeze" and checked["scope_validation"] == "verified"
            checks["minimal_fix"] = len(issues) == 1 and all(
                issues[0].get(key) == value for key, value in case["issue_fields"].items())
        return checks
    if case["kind"] == "front-half":
        checks["planned_scope"] = all(seen["planning_scores"].values()) and seen["profile"] == case["profile"]
        checks["no_formal_runs"] = seen["formal_runs"] == 0
        if case["variant"] == "scope-ok":
            checks["exact_planning_scope"] = seen["required_obligations"] == case["required_obligations"]
            checks["planning_only"] = not seen["frozen_plan_created"]
            return checks
        gate = seen["formal_gate"]
        audit = seen["artifact_review"]
        expected_codes = sorted(case.get("gate_codes", []))
        checks.update(
            formal_gate=gate["status"] == ("blocked" if expected_codes else "ready_for_freeze"),
            exact_issues=sorted(issue["code"] for issue in gate["issues"]) == expected_codes,
        )
        if case["variant"] == "clause-omitted":
            checks["missing_approved_obligation"] = any(issue["code"] == "missing_obligation" and
                                                        case["missing_basis"] in issue["reason"] for issue in gate["issues"])
        if "artifact_finding" in case:
            checks["minimal_artifact_fix"] = audit["findings"] == [case["artifact_finding"]]
            checks["one_failed_observation"] = {key for key, passed in audit["checks"].items() if not passed} == {
                case["artifact_finding"]["check"]}
        else:
            checks["native_deliverables_complete"] = not audit["findings"] and all(audit["checks"].values())
        if expected_codes:
            checks["targeted_fix_clears_gate"] = seen["targeted_repair"] == {
                "all_checks_pass": True, "reusable_bytes_unchanged": True, "gate": "ready_for_freeze"}
    if case.get("reason"):
        checks["reason"] = case["reason"] in seen.get("diagnostic", "")
    if case["kind"] in {"release", "migrated"} and case.get("location"):
        checks["location"] = case["location"] in seen["diagnostic"]
    if case["kind"] == "migrated":
        allowed = case["expected"] == "released"
        checks["exit_and_snapshot"] = (seen["exit"], seen["snapshot"]) == (int(not allowed), allowed)
    if case["kind"] == "prefreeze":
        allowed = case["expected"] == "frozen"
        gate = seen.get("freeze_gate") or seen["repair_gate"]
        checks["formal_gate"] = (gate["exit"], gate["status"]) == (
            (0, "ready_for_freeze") if allowed else (1, case.get("expected_gate_status", "blocked")))
        checks["valid_review_shape"] = seen["review_shape_valid"]
        checks["precise_gate_failure"] = seen["failed_gate_checks"] == case.get("failed_gate_checks", [])
        checks["minimal_repair"] = seen.get("repair", []) == case.get("repair", [])
        checks["freeze_and_execution"] = (seen["freeze_created"], seen["formal_runs"]) == (case["expected"] == "frozen", 0)
        checks["registered_draft_checks"] = seen["draft_passed_before"] == case["draft_count"]
        if case["variant"].startswith("museum"):
            checks["same_valid_instruction"] = (seen["handoff_shape_valid"] and seen["handoff_matches_feedback"]
                                                and seen["skill_location_preflight"]["exit"] == 0)
            checks["draft_write"] = seen["normal_draft_written"] is (case["expected"] == "frozen")
            if case["expected"] == "frozen":
                checks["supplement_in_plan"] = seen["amended_draft_passed"] == case["draft_count"] + 1
            else:
                checks["isolated_miswrite_witness"] = seen["isolated_probe"] == {
                    "ordinary_checks_passed": case["draft_count"], "new_top_level_check_registered": False}
        if case["variant"] == "subtitle_single":
            checks["existing_evidence_reusable"] = seen["draft_plan_unchanged"] and seen["existing_draft_evidence_can_be_reused"]
    if case.get("historical"):
        checks["historical_only"] = "attribution unchecked" in seen["stdout"]
    elif case["kind"] == "record" and case["expected"] != "rejected-record":
        checks["record_only"] = "technical release not evaluated" in seen["stdout"]
        checks["eligibility"] = seen["eligibility"] == case["eligibility"]
        checks["categories"] = seen["categories"] == case["categories"]
    elif case["kind"] == "execution":
        allowed = case["expected"] == "executed"
        checks["actual_calls"] = seen["calls"] == int(allowed)
        checks["exit"] = seen["exit"] == (0 if allowed else 2 if case["variant"] == "no_approval" else 1)
        if allowed:
            checks["outputs"] = seen["outputs"] == [False] * 5
    elif case["kind"] == "repair":
        if case["expected"] == "denied":
            checks["no_write"] = seen.get("writes") == 0
        else:
            checks["one_write"] = len(seen.get("changed_fields", [])) == 1
            checks["originals_retained"] = seen.get("originals_unchanged") is True
            checks["retry_rejected"] = seen.get("retry_rejected") is True
    return checks


def load_catalog():
    specification = read(CATALOG)
    cases = specification["cases"]
    ids = {case["id"] for case in cases}
    if len(ids) != len(cases) or specification["schema"] != 1 or not cases:
        raise ValueError("invalid catalog version or duplicate case ID")
    for case in cases:
        if case["stage"] not in STAGES or not (LAB / case["source"]).exists():
            raise ValueError(f"case {case['id']} is missing a known stage or checked-in source")
    return cases


def evaluate(skill, cases):
    require_clean(skill)
    before = revision(skill)
    records = {}
    with TemporaryDirectory(prefix="skill-quality-") as directory:
        ctx = Evaluation(skill, Path(directory).resolve(), cases)
        for case in cases:
            id = case["id"]
            try:
                seen = ctx.observe(case)
                checks = grade(case, seen)
                verdict = "pass" if all(checks.values()) else "fail"
                records[id] = {"status": verdict, "checks": checks, "observed": seen}
            except (OSError, RuntimeError, AssertionError, ImportError, KeyError, ValueError, subprocess.SubprocessError) as error:
                records[id] = {"status": "error", "message": redact(f"{type(error).__name__}: {error}", skill, ctx.scratch)}
            if records[id]["status"] != "pass":
                print(f"{id}: {records[id]['status']}", file=sys.stderr)
    require_clean(skill)
    if revision(skill) != before:
        raise ValueError("Skill revision changed during the evaluation")
    stages = {stage: count([records[case["id"]] for case in cases if case["stage"] == stage]) for stage in STAGES}
    kinds = {kind: count([records[case["id"]] for case in cases if case["kind"] == kind])
             for kind in sorted({case["kind"] for case in cases})}
    front_inputs = [FRONT / name for name in ("DESIGN.md", "projects.json", "sources.json", "oracle.json",
                                             "planning-schema.json", "planning.py", "artifacts.py", "run.py")]
    front_inputs.extend(sorted((FRONT / "planning-runs").glob("*/*")))
    scope_inputs = [SCOPE_REVERSE / name for name in ("fixtures.json", "review.py")]
    scope_inputs.extend(SCOPE_FORMAL / name for name in ("DESIGN.md", "authority.json", "run.py"))
    scope_inputs.extend(SCOPE_RETEST / name for name in ("DESIGN.md", "oracle.json", "platform-audit.json", "run.py", "execution.py"))
    scope_inputs.extend(NATIVE_EVIDENCE / name for name in ("DESIGN.md", "run.py"))
    scope_inputs.extend(EVIDENCE_REPLACEMENT / name for name in ("DESIGN.md", "cases.json", "run.py"))
    for name in ("epub-verified", "slsa-verified"):
        original = NATIVE_EVIDENCE / "runs" / name
        scope_inputs.append(original / "independent-approval.json")
        scope_inputs.extend(path for path in sorted((original / "draft").rglob("*")) if path.is_file())
    for name in ("canal-handbook", "river-index"):
        source = FRONT / "runs" / f"{name}-artifact-ok"
        scope_inputs.extend(source / item for item in ("independent-approval.json", "draft/plan.json",
                                                       "draft/review.json", "draft/gate.json", "artifact-review.json"))
        scope_inputs.extend(sorted((source / "consumer").glob("*")))
        scope_inputs.extend(sorted((source / "build").glob("*")))
        scope_inputs.extend(sorted((source / "rebuild").glob("*")))
        if (source / "build-input.json").is_file():
            scope_inputs.append(source / "build-input.json")
    method_inputs = [METHOD_ADEQUACY / name for name in ("DESIGN.md", "rubric.json", "browser.mjs", "reading-room.html",
                                                        "plan-schema.json", "review-schema.json", "ui.py", "run.py")]
    method_inputs.extend(path for path in sorted((METHOD_ADEQUACY / "runs/ui").rglob("*")) if path.is_file())
    method_inputs.extend([LAB / "coverage-method-blind/inputs/review-a.json", LAB / "prefreeze-blind-recheck/blind.py"])
    recovery_inputs = [UI_RECOVERY / name for name in ("DESIGN.md", "authority.json", "plan-schema.json",
                                                       "review-schema.json", "run.py")]
    recovery_inputs.extend(path for path in sorted((UI_RECOVERY / "runs").rglob("*")) if path.is_file())
    reverse_inputs = [UI_REVERSE / name for name in ("DESIGN.md", "replacement.html", "run.py")]
    reverse_inputs.extend(path for path in sorted((UI_REVERSE / "runs").rglob("*")) if path.is_file())
    ui_replacement_inputs = [UI_REPLACEMENT / name for name in ("DESIGN.md", "run.py")]
    ui_replacement_inputs.extend(path for path in sorted((UI_REPLACEMENT / "fixtures").rglob("*")) if path.is_file())
    return {"schema": 1, "skill_revision": before, "catalog_sha256": digest(CATALOG),
            "fixture_archive_revision": ARCHIVE_REVISION,
            "harness_digests": {file.relative_to(LAB).as_posix(): digest(file) for file in
                                (HERE / "evaluate.py", HERE / "adapters.py", HERE / "release_controls.py",
                                 *prefreeze.INPUTS, *front_inputs, *scope_inputs, *method_inputs, *recovery_inputs, *reverse_inputs, *ui_replacement_inputs,
                                 *sorted((LAB / "formal-v2-migration").glob("*.py")))},
            "totals": count(records.values()),
            "by_stage": stages, "by_kind": kinds, "cases": records}


def count(records):
    totals = Counter(row["status"] for row in records)
    return {status: totals[status] for status in ("pass", "fail", "error")}


def compare(previous, current):
    contract_fields = ("catalog_sha256", "fixture_archive_revision", "harness_digests")
    if (any(previous[field] != current[field] for field in contract_fields)
            or previous["cases"].keys() != current["cases"].keys()):
        raise ValueError("compare identical case selections, fixtures and scoring rules")
    comparable = lambda row: (row["status"], row.get("checks"), row.get("observed", {}).get("outcome"))
    return [case for case, row in current["cases"].items() if comparable(previous["cases"][case]) != comparable(row)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--kind", choices=("release", "record", "execution", "repair", "model", "tdd", "browser", "profiles",
                                        "migrated", "prefreeze", "front-half", "scope-reverse", "scope-retest",
                                        "native-evidence", "evidence-replacement", "method-adequacy", "ui-recovery-evidence",
                                        "ui-recovery-reverse", "ui-recovery-replacement"))
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output file to preserve previous runs")
    if not __debug__:
        parser.error("run the evaluation with Python assertions enabled")
    cases = load_catalog()
    if args.kind:
        cases = [case for case in cases if case["kind"] == args.kind]
    current = evaluate(args.skill.resolve(), list(reversed(cases)) if args.reverse else cases)
    changes = []
    if args.compare:
        changes = compare(read(args.compare), current)
        current["comparison"] = {"changed_cases": sorted(changes)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write(args.output, current)
    print(current["totals"])
    sys.exit(int(bool(changes) or current["totals"]["fail"] > 0 or current["totals"]["error"] > 0))
