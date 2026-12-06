"""Produce fresh formal v2 evidence and submit it to the unmodified Skill."""
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import sys
import time


LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "omission-gate/skill-integration"))
from recheck import adapt, digest, fixture_digest, key_for, read, write

APPROVAL = "independent-approval.json"
QUALITY = "quality.json"
RECORD = "review/assessment.json"
OBS = "observations.json"
RAW = "evidence/run.json"
INSTRUCTION = "instruction.json"
FREEZE = "frozen-plan.json"
PERMIT = "execution-approval.json"


def command(skill, script, *arguments):
    return subprocess.run([sys.executable, "-B", str(skill / "scripts" / script), *map(str, arguments)],
                          capture_output=True, text=True, check=False, timeout=24)


def require_json(process):
    if process.returncode:
        raise ValueError(process.stderr or process.stdout)
    import json
    return json.loads(process.stdout)


def tree(root):
    return {name.relative_to(root).as_posix(): digest(name) for name in root.rglob("*") if name.is_file()}


class Submission:
    def __init__(self, release, identity, environment, *, profile, standard, claim, deployment, conditions):
        self.release = release
        self.root = release / "submission"
        self.staged = release / "staged"
        self.identity = identity
        self.conditions = conditions
        self.keys = {req: key_for(req, definition["state"]) for req, definition in conditions.items()}
        self.run_id = f"{release.name}-{time.time_ns()}"
        self.target = {"candidate": digest(identity), "environment": environment}
        self.deployment = deployment
        inventory = {**self.target, "entry_points": list(deployment["artifacts"]),
                     "reachable_states": [spec["state"] for spec in conditions.values()]}
        basis = {"requirements": {req: spec["basis"] for req, spec in conditions.items()}}
        baseline, plan, receipts, obligations = {}, {}, [], {}
        for req, spec in conditions.items():
            ref = f"requirements#/{req}"
            baseline[req] = {"scope": "required", "source": [ref], "reason": "frozen project criterion"}
            plan[req] = [{field: spec[field] for field in ("state", "expected", "observation") if field in spec}]
            receipts.append({**self.target, "run": self.run_id, "requirement": req, "state": spec["state"],
                             "observed": None, "reported": "pending"})
            obligations[req] = {**baseline[req], "coverage": "explicit_states", "checks": plan[req]}
        case = {"id": release.name, "project": claim, "sources": basis, "inventory": inventory,
                "baseline": baseline, "plan": plan, "receipts": receipts}
        outside = {"approval": release.name, "source_sha256": {key: fixture_digest(value) for key, value in basis.items()},
                   "source_units": {item["source"][0]: {"status": "mapped", "requirements": [req]}
                                    for req, item in baseline.items()},
                   "inventory_sha256": fixture_digest(inventory), "receipts_sha256": fixture_digest(receipts),
                   "target": {**self.target, "run": self.run_id}, "obligations": obligations}
        assessment, approval = adapt(self.root, case, outside)
        self.record, self.approval = read(assessment), read(approval)
        self.plan = read(self.root / "plan.json")
        scope = {**self.target, "standard": standard, "claim": claim}
        self.record.update(scope=scope, profile=profile)
        self.approval.update(scope=scope, profile=profile, schema_version=2, quality_evidence={})
        self.contract = {"schema_version": 1, "contract_ref": "migrated original independent project requirements",
                         "profile": profile, "scope": scope, "deployment": deployment,
                         "conditions": {self.keys[req]: {"requirement": req, "state": spec["state"], **spec["quality"]}
                                        for req, spec in conditions.items()}}

    def check_staged(self):
        assert tree(self.staged) == {**self.deployment["artifacts"], **self.deployment["configurations"]}
        assert digest(self.identity) == self.target["candidate"]

    def execute(self, skill, tool, parameters, measure):
        self.check_staged()
        write(self.release / QUALITY, self.contract)
        self.action = {"tool": tool, "parameters": parameters, "destination": RAW, "assertion": self.plan}
        request = {"schema_version": 1, "kind": "formal_retest", "scope": self.target, "action": self.action}
        write(self.root / INSTRUCTION, request)
        require_json(command(skill, "validate_retest_instruction.py", self.root, INSTRUCTION, "--plan", "plan.json"))
        approved_at = time.time_ns()
        event = {"scope": self.target, "at_ns": approved_at, "approved_by": "lab-owner", "submitted_by": "lab-supplier",
                 "instruction_sha256": digest(self.root / INSTRUCTION), "planned_sha256": digest(self.root / "plan.json"),
                 "quality_sha256": digest(self.release / QUALITY)}
        write(self.release / "approval-event.json", event)
        frozen_at = time.time_ns()
        assert approved_at < frozen_at
        write(self.root / FREEZE, {**self.plan, "scope": self.target, "frozen_at_ns": frozen_at,
                                   "frozen_action": self.action, "approval_event_sha256": digest(self.release / "approval-event.json")})
        permit = {"schema_version": 1, "kind": "formal_retest", "scope": self.target,
                  "instruction_sha256": event["instruction_sha256"],
                  "approval": {name: event[name] for name in ("at_ns", "approved_by", "submitted_by")},
                  "freeze": {"file": FREEZE, "at_ns": frozen_at, "sha256": digest(self.root / FREEZE)},
                  "window": {"not_before_ns": frozen_at + 1, "expires_ns": frozen_at + 90_000_000_000}}
        write(self.release / PERMIT, permit)
        permit_sha = digest(self.release / PERMIT)
        allowed = require_json(command(skill, "validate_execution_gate.py", self.root, INSTRUCTION,
                              "--execution-approval", self.release / PERMIT, "--execution-approval-sha256", permit_sha,
                              "--candidate", self.target["candidate"], "--candidate-file", self.identity,
                              "--environment", self.target["environment"]))
        assert allowed["request"] == request
        self.gate_receipt = allowed["execution_gate"]
        self.started = time.time_ns()
        assert frozen_at < self.gate_receipt["checked_at_ns"] <= self.started < self.gate_receipt["expires_at_ns"]
        result = measure(allowed["request"]["action"]["parameters"])
        self.check_staged()
        return result

    def submit(self, raw_by_requirement):
        assert set(raw_by_requirement) == self.conditions.keys()
        observations = read(self.root / OBS)
        raw = {}
        checks = {row["requirement"]: row for row in self.record["checks"]}
        for req, body in raw_by_requirement.items():
            key = self.keys[req]
            observed = observations["conditions"][key]
            # Exercise the raw evidence gate with an all-green projection, even for behavioral negatives.
            observed.update(observed=self.conditions[req]["expected"], reported="pass")
            reference = f"{RAW}#/conditions/{key}"
            raw[key] = {**body, **self.target, "state": self.conditions[req]["state"], "id": key,
                        "requirement": req, "run_id": self.run_id}
            checks[req]["evidence"].append(reference)
            self.approval["quality_evidence"][key] = reference
            self.approval["obligations"][req]["conditions"][key]["run_binding"] = {
                "run_id": self.run_id, "observation": f"{OBS}#/conditions/{key}", "original": reference,
                "instruction": INSTRUCTION, "execution_approval": {"file": PERMIT, "sha256": digest(self.release / PERMIT)}}
        write(self.root / OBS, observations)
        write(self.root / RAW, {**self.target, "started_at_ns": self.started, "execution_gate": self.gate_receipt,
                               "action": self.action, "conditions": raw})
        for evidence in (RAW, OBS):
            self.approval["captures"][evidence] = digest(self.root / evidence)
        write(self.root / RECORD, self.record)
        write(self.release / APPROVAL, self.approval)
        assert digest(self.release / QUALITY) == read(self.release / "approval-event.json")["quality_sha256"]


def clone(source, target):
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("verified"))


def pin(release, path):
    approval = read(release / APPROVAL)
    approval["captures"][path] = digest(release / "submission" / path)
    write(release / APPROVAL, approval)


def decide(skill, release):
    approval, quality, verified = release / APPROVAL, release / QUALITY, release / "verified"
    check = command(skill, "validate_assessment.py", release / "submission", "--for-release",
                    "--release-approval", approval, "--release-approval-sha256", digest(approval),
                    "--quality-contract", quality, "--quality-contract-sha256", digest(quality),
                    "--deployment-input", release / "staged", "--verified-deployment", verified)
    snapshot = (verified / "payload").is_dir()
    assert snapshot == (check.returncode == 0)
    if snapshot:
        assert tree(verified / "payload") == tree(release / "staged")
    outcome = "released" if snapshot else "blocked" if check.returncode == 1 and check.stderr.startswith("/") else "unexpected"
    return {"outcome": outcome, "exit": check.returncode, "snapshot": snapshot,
            "diagnostic": check.stderr.strip().replace(str(release), "release"),
            "stdout": check.stdout.strip().replace(str(release), "release")}
