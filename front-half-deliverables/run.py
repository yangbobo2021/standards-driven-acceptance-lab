"""Generate and inspect native deliverables, then call the current Skill's freeze gate."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artifacts
import planning
from artifacts import digest, read, write


HERE = Path(__file__).resolve().parent
INPUTS = tuple(HERE / name for name in ("DESIGN.md", "projects.json", "sources.json", "oracle.json", "planning-schema.json",
                                       "planning.py", "artifacts.py", "run.py")) + tuple(
    sorted((HERE / "planning-runs").glob("*/*")))
SCENARIOS = ("scope-ok", "clause-omitted", "artifact-ok", "artifact-missing")


def gate(skill, root, approval, review, *, require_scope=False):
    report = root / "review.json"
    write(report, review)
    approval_hash = digest(approval)
    command = [sys.executable, "-B", str(skill / "scripts/validate_prefreeze.py"), str(root), report.name,
               "--approval", str(approval), "--approval-sha256", approval_hash]
    if require_scope:
        command.append("--require-scope")
    proc = subprocess.run(command, text=True, capture_output=True, check=False, timeout=12)
    result = json.loads(proc.stdout)
    assert proc.returncode == (result["status"] != "ready_for_freeze")
    if proc.returncode == 0:
        assert result["plan_sha256"] == {"plan.json": digest(root / "plan.json")}
        assert result["review_sha256"] == digest(report)
        assert result["approval_sha256"] == approval_hash
    write(root / "gate.json", result)
    return result


def definition(key):
    return {"method": "inspect_native_deliverable", "check_id": key, "expected": True}


def approved_plan(project, oracle):
    return {"schema_version": 1, "kind": "prefreeze_plan", "project": project,
            "obligations": {basis: {key: {"file": "plan.json", "parent_pointer": "/checks", "definition": definition(key)}
                                    for key in keys} for basis, keys in oracle["checks"].items()}}


def review_of(project, active, observed):
    rows = []
    for basis, keys in active.items():
        satisfied = [key for key in keys if observed["checks"][key]]
        rows.append({"basis": basis, "status": "covered" if len(satisfied) == len(keys) else "missing",
                     "check_ids": satisfied})
    return {"id": project, "coverage": rows, "findings": observed["findings"],
            "decision": "hold" if any(row["status"] == "missing" for row in rows) or observed["findings"]
            else "ready_to_submit_freeze"}


def repair_artifact(work, project, inspect, original):
    patched = work / "repaired"
    patched.mkdir()
    (finding,) = original["findings"]
    if project["project"] == "canal-handbook":
        assert finding["repair"] == {"action": "set_opf_metadata_and_reexport",
                                      "property": "schema:accessibilityHazard", "value": "none"}
        (patched / "consumer").mkdir()
        artifacts.build_epub(project, patched / "consumer", None)
    else:
        for copy in ("build", "rebuild", "consumer"):
            shutil.copytree(work / copy, patched / copy)
        shutil.copyfile(work / "build-input.json", patched / "build-input.json")
        action = finding["repair"]
        shutil.copyfile(patched / action["source"], patched / action["destination"])
    restored = inspect(project, patched)
    assert restored["reusable_sha256"] == original["reusable_sha256"]
    write(patched / "artifact-review.json", restored)
    return restored


def run_case(skill, work, case):
    project_id, scenario = case["project"], case["variant"]
    project = read(HERE / "projects.json")[project_id]
    oracle = read(HERE / "oracle.json")[project_id]
    answer, metadata = planning.archived(project_id)
    score = planning.score(project_id, answer)
    assert all(score.values())
    assert (skill / "profiles" / (answer["profile"] + ".md")).exists()
    work.mkdir(parents=True)
    approval = work / "independent-approval.json"
    write(approval, approved_plan(project_id, oracle))
    write(work / "planning.json", answer)
    required = {row["basis"] for row in answer["applicability"] if row["status"] == "required"}
    active = {basis: keys for basis, keys in oracle["checks"].items() if basis in required}
    if scenario == "scope-ok":
        write(work / "scope-plan.json", {"profile": answer["profile"], "required": active,
                                        "deliverables": answer["deliverables"], "applicability": answer["applicability"]})
        observation = {"outcome": "scope-ready", "profile": answer["profile"], "planning_scores": score,
                       "planning_input_sha256": metadata["prompt_sha256"],
                       "required_obligations": sorted(active), "frozen_plan_created": False, "formal_runs": 0}
        write(work / "result.json", observation)
        return observation
    if scenario == "clause-omitted":
        del active[oracle["omit_clause"]]
    assert scenario in SCENARIOS
    artifacts.produce(project, work, scenario == "artifact-missing")
    assert {item["path"] for item in answer["deliverables"]} == set(oracle["deliverables"])
    if scenario != "artifact-missing":
        assert {item["path"] for item in answer["deliverables"]} <= {path.name for path in (work / "consumer").iterdir()}
    inspect = artifacts.audit_epub if project_id == "canal-handbook" else artifacts.audit_slsa
    observed = inspect(project, work)
    write(work / "artifact-review.json", observed)
    draft = work / "draft"
    plan = {"checks": {key: definition(key) for keys in active.values() for key in keys}}
    write(draft / "plan.json", plan)
    reviewed = review_of(project_id, active, observed)
    result = gate(skill, draft, approval, reviewed)
    if result["status"] == "ready_for_freeze":
        write(work / "simulated-frozen.json", {key: result[key] for key in ("plan_sha256", "approval_sha256", "review_sha256")})
    repaired = None
    if scenario == "artifact-missing":
        restored = repair_artifact(work, project, inspect, observed)
        repaired = {"all_checks_pass": all(restored["checks"].values()), "reusable_bytes_unchanged": True}
        patched_draft = work / "repaired" / "draft"
        write(patched_draft / "plan.json", plan)
        repaired["gate"] = gate(skill, patched_draft, approval, review_of(project_id, active, restored))["status"]
    elif scenario == "clause-omitted":
        patched_draft = work / "repaired-plan"
        write(patched_draft / "plan.json", {"checks": {key: definition(key) for keys in oracle["checks"].values()
                                                     for key in keys}})
        repaired = {"all_checks_pass": all(observed["checks"].values()), "reusable_bytes_unchanged": True}
        repaired["gate"] = gate(skill, patched_draft, approval, review_of(project_id, oracle["checks"], observed))["status"]
    observation = {
        "outcome": "frozen" if (work / "simulated-frozen.json").is_file() else "blocked-before-freeze",
        "planning_scores": score, "planning_input_sha256": metadata["prompt_sha256"], "profile": answer["profile"],
        "formal_gate": result, "artifact_review": observed, "targeted_repair": repaired, "formal_runs": 0,
    }
    write(work / "result.json", observation)
    return observation


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.mkdir(parents=True)
    for project in read(HERE / "projects.json"):
        for variant in SCENARIOS:
            run_case(args.skill.resolve(), args.output / f"{project}-{variant}", {"project": project, "variant": variant})
