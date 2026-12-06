"""Run a single approved, frozen group of targeted observations."""
import json
import subprocess
import sys
import time

from artifacts import digest, write


def skill_json(skill, script, *args):
    return json.loads(subprocess.run([sys.executable, "-B", str(skill / "scripts" / script), *map(str, args)],
                                     check=True, capture_output=True, text=True, timeout=16).stdout)


def execute(skill, work, candidate, tool, checks, source, observe):
    root = work / "submission"
    root.mkdir(parents=True)
    environment = "scope-retest-offline-lab"
    scope = {"candidate": digest(candidate), "environment": environment}
    conditions = {key: {"expected": True} for key in checks}
    action = {"tool": tool, "parameters": {"checks": checks, "source_sha256": digest(source)},
              "destination": "evidence/run.json", "assertion": {"conditions": conditions}}
    instruction = {"schema_version": 1, "kind": "formal_retest", "scope": scope, "action": action}
    write(root / "instruction.json", instruction)
    write(root / "plan.json", {"conditions": conditions})
    preflight = skill_json(skill, "validate_retest_instruction.py", root, "instruction.json", "--plan", "plan.json")
    write(root / "preflight.json", preflight)
    approved_at = time.time_ns()
    approval = {"approved_by": "lab-independent-verifier", "submitted_by": "lab-submit-agent", "at_ns": approved_at}
    event = {"approval": approval, "instruction_sha256": digest(root / "instruction.json"),
             "plan_sha256": digest(root / "plan.json")}
    write(work / "approval-event.json", event)
    frozen_at = time.time_ns()
    write(root / "frozen-plan.json", {"scope": scope, "conditions": conditions, "frozen_at_ns": frozen_at,
                                    "approval_event_sha256": digest(work / "approval-event.json")})
    permit = work / "execution-approval.json"
    write(permit, {"schema_version": 1, "kind": "formal_retest", "scope": scope,
                   "instruction_sha256": event["instruction_sha256"], "approval": approval,
                   "freeze": {"file": "frozen-plan.json", "at_ns": frozen_at, "sha256": digest(root / "frozen-plan.json")},
                   "window": {"not_before_ns": frozen_at + 1, "expires_ns": frozen_at + 90_000_000_000}})
    options = ["--execution-approval", permit, "--execution-approval-sha256", digest(permit),
               "--candidate", scope["candidate"], "--environment", environment]
    authorized = skill_json(skill, "validate_execution_gate.py", root, "instruction.json", *options,
                            "--candidate-file", candidate)
    assert authorized["request"] == instruction
    parameters = authorized["request"]["action"]["parameters"]
    assert parameters["source_sha256"] == digest(source) and parameters["checks"] == checks
    started_at = time.time_ns()
    executed, actual = observe()
    assert set(executed) == set(checks) and digest(candidate) == scope["candidate"]
    assert parameters["source_sha256"] == digest(source)
    write(root / action["destination"], {**scope, "action": action, "started_at_ns": started_at,
                                        "execution_gate": authorized["execution_gate"],
                                        "observations": actual, "checks": executed})
    checked = skill_json(skill, "verify_review_evidence.py", "execution", root, "instruction.json",
                         action["destination"], *options)
    assert checked["files"]["approval"]["sha256"] == digest(permit)
    checked["files"]["approval"]["path"] = "../execution-approval.json"
    write(root / "evidence-index.json", checked)
    return executed
