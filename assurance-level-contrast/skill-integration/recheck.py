"""Run the frozen bench mutations through the mandatory software assurance release gate."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent
sys.path.insert(0, str(TRIAL))
from run import Trial, adapt, campaign_misses, digest, fixture_digest, read, write

M5 = "replay_wrap_score_intersection"
M6 = "previous_valid_then_stale_after_replay"


def conditions_data(protocol, campaign, level, *, process_count=1, force_coverage=False):
    selectors = {"FUNC": tuple(protocol["ordinary"]) if not level else
                 (*protocol["ordinary"], *protocol["level_a_extra"])}
    if level and M5 in campaign["cases"]:
        selectors.update({"M5-STATE": (M5,), "M6-HISTORY": (M6,)})
    checks = {}
    for req, keys in selectors.items():
        cases = {key: campaign["cases"][key] for key in keys}
        expected = {"outputs": {key: entry["expected"] for key, entry in cases.items()}}
        observed = {"outputs": {key: entry["observed"] for key, entry in cases.items()}}
        state = {"inputs": {key: entry["vectors"] for key, entry in cases.items()}}
        if req == "M6-HISTORY":
            state["execution"] = "same_process"
            expected["process_count"] = 1
            observed["process_count"] = process_count
        checks[req] = (state, expected, observed)
    if level:
        native = campaign["native_mcdc"]
        checks["COVERAGE"] = (
            {"target": "notice.c"}, {"complete": True},
            {"complete": force_coverage or native["total"] == native["covered"]},
        )
    return checks


def approval_metadata(root, record, approval, campaign, checks, contract, fault):
    target = {key: record["scope"][key] for key in ("candidate", "environment")}
    level = "E" if fault == "level_e_empty" else "A"
    claim = ("all_applicable_objectives" if fault in ("full_claim_without_applicability", "level_e_empty")
             else "selected_objectives")
    level_header = {"level": level, "claim": claim}
    level_source = "assurance-source.json"
    authority = level_source + "#/basis"
    allocation = level_source + "#/allocation"
    accepted_plan = level_source + "#/plan"
    registry = level_source + "#/registry"
    case_ids = {req: next(iter(item["conditions"])) for req, item in approval["obligations"].items()}
    goals = {}
    for req in checks:
        kind = "mcdc" if req == "COVERAGE" else "requirements_based"
        goals[req] = {"kind": kind, "basis": authority, "conditions": [case_ids[req]], "independent": True}
        if req == "COVERAGE":
            goals[req]["method"] = "llvm"
    if fault == "missing_mcdc_objective":
        goals.pop("COVERAGE")
    if level == "E":
        goals = {}
    write(root / level_source, {
        "basis": "合成台架危害、级别、计划和选定目标的实验记录。",
        "allocation": {**target, "level": level, "allocated_by": "lab-owner", "basis": authority},
        "plan": {**target, "level": level, "accepted_by": "lab-owner", "allocation": allocation,
                 "frozen_plan_sha256": approval["frozen_plan"]["sha256"], "basis": authority},
        "registry": {**target, **level_header, "objectives": goals},
    })
    level_digest = digest(root / level_source)
    approval["sources"][level_source] = level_digest
    approval["source_units"][authority] = {"status": "context", "reason": "独立等级依据与计划原件"}
    record["scope_review"]["sources"].append(authority)
    records = {}
    for req in goals:
        key = case_ids[req]
        original = "campaign-evidence.json"
        captured = {**target, "run_id": campaign["run_id"], "condition": key, "requirement": req,
                    "state": checks[req][0], "objectives": [req], "author": "lab-supplier",
                    "verifier": "lab-supplier" if fault == "self_review" else "lab-independent-reviewer",
                    "original": original + "#/conditions/" + req}
        if req == "COVERAGE":
            captured.update(original="llvm-summary.txt", vectors="llvm-vectors.txt")
            if fault == "coverage_wrong_candidate":
                captured["candidate"] = "sha256:" + "0" * 64
            if fault == "coverage_wrong_run":
                captured["run_id"] = "other-approved-run"
        records[key] = captured
    write(root / "assurance-captures.json", records)
    write(root / "campaign-evidence.json", {"conditions": {req: {
          "expected": expected, "observed": observed, "state": state,
    } for req, (state, expected, observed) in checks.items()}})
    (root / "llvm-summary.txt").write_text(campaign["native_mcdc"]["report"], encoding="utf-8")
    vectors = campaign["native_mcdc"]["vectors"]
    if fault == "bad_vector_mapping":
        vectors, replacements = re.subn(r"(C1-Pair: covered: \()\d+(,\d+\))", r"\g<1>999\2", vectors, count=1)
        assert replacements == 1
    (root / "llvm-vectors.txt").write_text(vectors, encoding="utf-8")
    for name in ("assurance-captures.json", "campaign-evidence.json", "llvm-summary.txt", "llvm-vectors.txt"):
        approval["captures"][name] = digest(root / name)
    record["software_assurance"] = level_header
    approval["software_assurance"] = {**level_header, "allocation": allocation,
        "accepted_plan": accepted_plan, "objective_register": registry,
        "verification": {key: f"assurance-captures.json#/{key}" for key in records},
    }
    contract["software_assurance"] = {**level_header, "objective_register_sha256": level_digest}
    if level == "E":
        review_file = "applicability-review.json"
        review_ref = review_file + "#/review"
        write(root / review_file, {"review": {**target, "level": level, "complete": True,
              "register_sha256": level_digest, "reviewer": "lab-independent-reviewer", "basis": authority}})
        approval["sources"][review_file] = digest(root / review_file)
        approval["source_units"][review_ref] = {"status": "context", "reason": "独立确认无适用目标"}
        record["scope_review"]["sources"].append(review_ref)
        approval["software_assurance"]["applicability_review"] = review_ref
    if fault == "contract_wrong_level":
        contract["software_assurance"]["level"] = "B"
    if fault == "wrong_register_digest":
        contract["software_assurance"]["objective_register_sha256"] = "0" * 64
    if fault == "coverage_wrong_run":
        approval["runs"].append("other-approved-run")
    if fault == "omit_m5_evidence":
        record["release_scope"]["conditions"] = [row for row in record["release_scope"]["conditions"]
                                                  if row["id"] != case_ids["M5-STATE"]]


def official(trial, variant, name, binary, campaign, *, level=False, attached=False, fault="", process_count=1):
    folder = trial.root / variant / name
    folder.mkdir()
    root = folder / "submission"
    staged = folder / "staged"
    staged.mkdir()
    shutil.copyfile(binary, staged / "notice")
    profile = "faa-ac-20-115d" if level and fault != "faa_claim_with_ordinary_profile" else "iso-iec-25051-2014"
    standard = "DO-178C Level A selected-objective experiment" if level else "ordinary RUSP-style project lab"
    if fault == "level_e_empty":
        standard = "DO-178C Level E approved applicability experiment"
    claim = "approved selected verification objectives" if level else "product declaration"
    if fault == "level_e_empty":
        claim = "independently reviewed empty applicability and project quality"
    scope = {"candidate": campaign["candidate"], "environment": "synthetic-host", "standard": standard, "claim": claim}
    target = {key: scope[key] for key in ("candidate", "environment")}
    checks = conditions_data(trial.protocol, campaign, attached and fault != "level_e_empty", process_count=process_count,
                             force_coverage=fault == "ordinary_coverage_as_full")
    sources = {"requirements.json": {req: trial.protocol["product_requirement"] for req in checks}}
    state_list = [state for state, _, _ in checks.values()]
    inventory = {**target, "entry_points": ["notice"], "reachable_states": state_list}
    baseline, plan, receipts, obligations = {}, {}, [], {}
    for req, (state, expected, raw) in checks.items():
        basis = f"requirements.json#/{req}"
        baseline[req] = {"scope": "required", "source": [basis], "reason": "frozen selected condition"}
        plan[req] = [{"state": state, "expected": expected}]
        receipts.append({**target, "run": campaign["run_id"], "requirement": req, "state": state,
                         "observed": raw, "reported": "pass"})
        obligations[req] = {"scope": "required", "source": [basis], "coverage": "explicit_states", "checks": plan[req]}
    case = {"id": variant + "-" + name, "project": "synthetic bench", "sources": sources, "inventory": inventory,
            "baseline": baseline, "plan": plan, "receipts": receipts}
    outside = {"approval": "synthetic-level-" + name, "source_sha256": {key: fixture_digest(value) for key, value in sources.items()},
               "source_units": {obligation["source"][0]: {"status": "mapped", "requirements": [req]}
                                for req, obligation in obligations.items()},
               "inventory_sha256": fixture_digest(inventory), "receipts_sha256": fixture_digest(receipts),
               "target": {**target, "run": campaign["run_id"]}, "obligations": obligations}
    record_path, approval_path = adapt(root, case, outside)
    record, approval = read(record_path), read(approval_path)
    record.update(profile=profile, scope=scope)
    approval.update(profile=profile, scope=scope)

    raw_path = root / "independent-raw.json"
    raw, conditions, mappings = {}, {}, {}
    for req, (state, expected, observed) in checks.items():
        (key, _), = approval["obligations"][req]["conditions"].items()
        raw[key] = {**target, "id": key, "state": state, "requirement": req,
                    "run_id": campaign["run_id"], "values": observed}
        mappings[key] = f"independent-raw.json#/{key}"
        conditions[key] = {"requirement": req, "state": state, "method": "json_fields_equal", "fields": expected}
    write(raw_path, raw)
    approval["captures"]["independent-raw.json"] = digest(raw_path)
    approval["quality_evidence"] = mappings
    contract = {"schema_version": 1, "contract_ref": "frozen project quality", "profile": profile, "scope": scope,
                "conditions": conditions,
                "deployment": {"artifacts": {"notice": digest(binary)}, "configurations": {}, "executables": ["notice"]}}
    if attached:
        approval_metadata(root, record, approval, campaign, checks, contract, fault)
    write(record_path, record)
    write(approval_path, approval)
    contract_file = folder / "quality.json"
    write(contract_file, contract)
    verified = folder / "verified"
    command = [
        sys.executable, "-B", str(trial.skill / "scripts/validate_assessment.py"), str(root), "--for-release",
        "--release-approval", str(approval_path), "--release-approval-sha256", digest(approval_path),
        "--quality-contract", str(contract_file), "--quality-contract-sha256", digest(contract_file),
        "--deployment-input", str(staged), "--verified-deployment", str(verified),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=15)
    passed = result.returncode == 0
    assert verified.exists() == passed
    verified_activation = None
    if passed:
        payload = verified / "payload" / "notice"
        assert digest(payload) == digest(binary)
        verified_activation = trial.execute(payload, [[1, 1, 1, 55, 0, 1]], folder / "activation.profraw")
    return {"profile": profile, "pass": passed, "exit_code": result.returncode, "activated": verified_activation,
            "candidate": campaign["candidate"], "run_id": campaign["run_id"], "approval_has_level": attached,
            "stdout": result.stdout.strip().replace(str(trial.root), "<lab>"),
            "stderr": result.stderr.strip().replace(str(trial.root), "<lab>")}


def binding_controls(trial, binary, ordinary, high):
    controls = {}
    def check(label, campaign, expected_error, *, attached=True, fault="", process_count=1):
        result = official(trial, "BASE", label, binary, campaign, level=True,
                          attached=attached, fault=fault, process_count=process_count)
        assert not result["pass"] and expected_error in result["stderr"], (label, result)
        controls[label] = result

    check("ordinary_relabelled_as_faa", ordinary, "independent DO-178C level", attached=False)
    check("faa_claim_with_ordinary_profile", ordinary, "require the FAA profile", attached=False,
          fault="faa_claim_with_ordinary_profile")
    check("level_disagrees_with_independent_contract", high, "software level and claim must agree", fault="contract_wrong_level")
    check("objective_register_not_independently_pinned", high, "pin the independently approved objective register",
          fault="wrong_register_digest")
    check("verified_by_author", high, "verification must be independent", fault="self_review")
    check("coverage_bound_to_other_candidate", high, "same candidate, environment, condition and approved run",
          fault="coverage_wrong_candidate")
    check("coverage_bound_to_other_approved_run", high, "same candidate, environment, condition and approved run",
          fault="coverage_wrong_run")
    check("level_a_without_mcdc_objective", high, "requires requirements-based and MC/DC objective evidence",
          fault="missing_mcdc_objective")
    check("full_claim_without_applicability_review", high, "applicability_review", fault="full_claim_without_applicability")
    check("m5_required_case_omitted", high, "missing required state", fault="omit_m5_evidence")
    thin = {**high, "native_mcdc": ordinary["native_mcdc"]}
    check("native_coverage_summary_overrules_all_green", thin, "LLVM MC/DC covers 2/5",
          fault="ordinary_coverage_as_full")
    check("mcdc_pair_with_unknown_vector", high, "native MC/DC pair references an unknown vector",
          fault="bad_vector_mapping")
    split = {**high, "cases": dict(high["cases"])}
    vectors = high["cases"][M6]["vectors"]
    # Execute each vector in a new process and preserve the number of launches as raw evidence.
    outputs = [trial.execute(binary, [vector], binary.parent / f"split-{index}.profraw")[0]
               for index, vector in enumerate(vectors)]
    assert outputs == high["cases"][M6]["expected"]
    split["cases"][M6] = {**high["cases"][M6], "observed": outputs}
    check("m6_two_processes_are_not_continuous", split, "observation differs from the approved value",
          process_count=len(vectors))
    controls["m6_two_processes_are_not_continuous"]["observed_outputs"] = outputs
    controls["m6_two_processes_are_not_continuous"]["process_count"] = len(vectors)
    return controls


def run(skill, output):
    if output.exists():
        raise FileExistsError(output)
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip():
        raise ValueError("use a clean Skill checkout")
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    protocol = read(TRIAL / "protocol.json")
    ordinary = {name: [vector] for name, vector in protocol["ordinary"].items()}
    high = {**ordinary, **{name: [vector] for name, vector in protocol["level_a_extra"].items()}, **protocol["holdout"]}
    results = {}
    with TemporaryDirectory(prefix="official-level-release-") as scratch:
        trial = Trial(skill, Path(scratch).resolve(), protocol)
        for variant in ("BASE", *protocol["mutants"]):
            source, binary = trial.compile(variant)
            low = trial.campaign(ordinary, binary, source, "ordinary")
            high_run = trial.campaign(high, binary, source, "level_a")
            low_result = official(trial, variant, "ordinary-release", binary, low)
            high_result = official(trial, variant, "level-a-release", binary, high_run, level=True, attached=True)
            actual_low, actual_high = campaign_misses(low), campaign_misses(high_run)
            assert low_result["pass"] == (variant != "M1") and bool(actual_low) == (variant == "M1")
            assert high_result["pass"] == (variant == "BASE") and bool(actual_high) == (variant != "BASE")
            if variant in ("M5", "M6"):
                assert actual_high == [M5 if variant == "M5" else M6] and "observation differs" in high_result["stderr"]
            results[variant] = {"source_sha256": digest(source), "binary_sha256": digest(binary),
                                "ordinary": low_result, "level_a": high_result, "ordinary_campaign": low,
                                "level_a_campaign": high_run, "ordinary_findings": actual_low, "level_a_findings": actual_high}
            if variant == "BASE":
                controls = binding_controls(trial, binary, low, high_run)
                level_e = official(trial, "BASE", "level-e-no-objectives", binary, low, level=True,
                                   attached=True, fault="level_e_empty")
                assert level_e["pass"], level_e
    write(output, {"skill_revision": revision, "cases": results, "controls": controls,
                   "level_e_compatibility": level_e, "full_airworthiness": "not assessed"})
    print(f"Formal release replay: {len(results)} variants, {len(controls)} blocking controls.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.skill.resolve(), args.output)
