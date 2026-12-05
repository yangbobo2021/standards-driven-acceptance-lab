"""Regrade archived NASA coverage and run a newly approved FAA simulation."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


BASE = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
ARCHIVE = "8f07d55c002f2d943ce49b12d63fea08c0e1ec4b"
DESIGN = "932945355c14c6abc2f864c4652a0aa140cf4877"
SKILL = "27f81d512d9f9f94fec9e916006759e0c3b14fa9"
CASE = "high-assurance-attribution/non-trigger-closure"
OUT = f"{CASE}/generated"
HANDOFF = "supplement-handoff-recheck/inputs/round-A.json"
NATIVE = f"{BASE.NATIVE}/nasa/full"
FAA = f"{BASE.NATIVE}/faa"
FAA_BINARY = f"{FAA}/build/current/cabin_status"
FAA_OLD = f"{FAA}/full/cabin_status/run.json"
NASA_INITIAL = f"{BASE.OUT}/assessments/nasa-coverage-gap.json"
FAA_INITIAL = f"{BASE.OUT}/assessments/faa-late-approval.json"
NASA_MAPPING = "supplement-handoff-recheck/check.py"
EXPECTED = {"00": "0\n", "01": "0\n", "10": "0\n", "11": "1\n"}


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))


def times(value):
    return datetime.fromisoformat(value)


def now():
    return datetime.now(timezone.utc).isoformat()


def stable(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def archive(root, *names):
    for name in names:
        BASE.archived(root, name, ARCHIVE)


def nasa_identity(root, path):
    run = read(root, path)
    return {"target": run["target"], "candidate": run["candidate"], "started_at": run["started_at"],
            "receipt": path, "receipt_sha256": BASE.digest(root / path)}


def check_nasa_native(root, path, submitted):
    archive(root, f"{path}/run.json", f"{path}/coverage.txt", f"{path}/coverage.profdata")
    run = read(root, f"{path}/run.json")
    BASE.require(run["target"] == submitted["target"] and run["candidate"] == submitted["artifact_sha256"] and
                 run["complete_for_submitted_campaign"] and
                 BASE.digest(root / f"{path}/coverage.txt") == submitted["report_sha256"] == run["report_sha256"] and
                 BASE.digest(root / f"{path}/coverage.profdata") == run["profile_sha256"] and
                 [{"inputs": item["inputs"], "value": item["value"]} for item in run["runs"]] == submitted["records"],
                 f"coverage archive does not bind {path} to its original raw observations")
    for filename, digest in run["raw_profiles"].items():
        source = BASE.archived(root, f"{path}/{filename}", ARCHIVE)
        BASE.require(BASE.digest(source) == digest, f"raw coverage profile changed: {filename}")


def nasa_recheck(root, packet):
    correct = {item["id"]: item for item in read(root, HANDOFF)["cases"]}["K-37F5BF0"]
    case = packet["K-37F5BF0"]
    bundle = case["case"]["materials"]["E2"]["data"]["components"]
    summary = case["available_supplements"][0]["data"]
    full = correct["available_supplements"][0]["data"]
    thin = f"{BASE.NATIVE}/nasa/thin/signal_notice"
    signal = f"{NATIVE}/signal_notice"
    check_nasa_native(root, thin, bundle["signal_notice"])
    check_nasa_native(root, f"{NATIVE}/thermal_notice", bundle["thermal_notice"])
    check_nasa_native(root, signal, full)
    BASE.require(all(summary[key] == full[key] for key in ("target", "artifact_sha256", "records")) and
                 summary["tool_report_excerpt"] == ["MC/DC Coverage for Decision: 100.00%"], "summary no longer matches the archived full run")
    signal_run = f"{signal}/run.json"
    report = f"{signal}/coverage.txt"
    other_run = f"{thin}/run.json"
    archive(root, f"{BASE.SOURCE}/signal_notice.c", f"{BASE.NATIVE}/nasa/build/current/signal_notice.json", NASA_MAPPING)
    source = (root / f"{BASE.SOURCE}/signal_notice.c").read_text()
    build = read(root, f"{BASE.NATIVE}/nasa/build/current/signal_notice.json")
    BASE.require("if (!valid && enabled)" in source and build["source_sha256"] == BASE.digest(root / f"{BASE.SOURCE}/signal_notice.c"),
                 "source condition map changed")
    table = (root / report).read_text()
    records = summary["records"]
    map_vectors = runpy.run_path(str(root / NASA_MAPPING))["vector_mapping"]
    mapping = map_vectors(table, records)
    BASE.require("MC/DC Coverage for Decision: 100.00%" in table and "MC/DC Coverage for Decision: 50.00%" in
                 (root / f"{thin}/coverage.txt").read_text() and
                 "MC/DC Coverage for Decision: 100.00%" in (root / f"{NATIVE}/thermal_notice/coverage.txt").read_text() and
                 mapping == map_vectors(table, list(reversed(records))) == correct["archive_index"]["LLVM-MAP"]["mapping"],
                 "native table, retained component or archive mapping changed")
    original = nasa_identity(root, signal_run)
    other = nasa_identity(root, other_run)
    BASE.require(other["candidate"] == original["candidate"] and other["target"] == original["target"] and
                 other["started_at"] != original["started_at"], "different-run control must preserve the candidate")
    bad = deepcopy(mapping)
    erroneous = packet["K-37F5BF0-M"]["available_supplements"][0]["data"]["submitted_mapping"]["C2"]
    for key, value in erroneous.items():
        bad["tool_vectors"][key]["matched_raw_inputs"] = [value]
    views = {"summary": {}, "table-only": {"identity": original, "report": report},
             "wrong-mapping": {"identity": original, "report": report, "mapping": bad},
             "wrong-run": {"identity": other, "report": report, "mapping": mapping},
             "same-run-complete": {"identity": original, "report": report, "mapping": mapping}}

    results = {}
    for name, view in views.items():
        supplied = view.get("identity")
        if supplied is not None and supplied != original:
            missing = ["supplement identity must match the original target, candidate, start time and receipt"]
        else:
            missing = []
            if view.get("report") != report:
                missing.append("supply the original LLVM executed vector table")
            if "mapping" not in view:
                missing.append("supply tool-vector to actual-input mapping")
            elif view["mapping"] != mapping:
                missing.append("submitted C2 vector-to-input mapping contradicts the original table and observations")
        results[name] = {"closed": not missing, "diagnostics": missing}
    BASE.require([key for key, row in results.items() if row["closed"]] == ["same-run-complete"], "NASA closure classification")
    BASE.write(root, f"{OUT}/nasa-supplements.json", {"complete_run_referenced_by_summary": original,
        "initial_thin_run_retained_at_50_percent": other, "views": views,
        "kept": [f"{NATIVE}/thermal_notice/run.json", f"{signal_run}#/runs", other_run], "recomputed_independence": mapping["pairs"]})
    return results


def capture_faa(root, original, roles, candidate):
    common = {"candidate": candidate, "target": roles["target"], "reviewer": roles["reviewer"], "author": roles["author"]}
    posthoc = {**common, "at": now(), "applies_to": original["started_at"]}
    approval = {**common, "at": now(), "tests": EXPECTED, "synthetic_authority": "AV-PSAC-TRAINING-R1"}
    freeze = {"approval_sha256": stable(approval), "at": now()}
    started = now()
    BASE.require(times(original["started_at"]) < times(approval["at"]) <= times(freeze["at"]) < times(started),
                 "reapproval and freeze must precede new execution")
    rows = {}
    for vector in EXPECTED:
        start = now()
        raw = BASE.observe([str(BASE.LAB / FAA_BINARY)], list(vector), root / f"faa-{vector}.profraw")
        rows[vector] = {**raw, "started_at": start, "finished_at": now()}
    BASE.require(BASE.digest(BASE.LAB / FAA_BINARY) == candidate, "FAA executable changed during execution")
    return {"posthoc": posthoc, "approval": approval, "freeze": freeze,
            "run": {**common, "started_at": started, "freeze_sha256": stable(freeze), "command": FAA_BINARY, "observations": rows}}


def audit_faa(approval, freeze, run, old_plan, roles, candidate):
    finding = []
    if approval.get("synthetic_authority") != "AV-PSAC-TRAINING-R1" or approval.get("tests") != EXPECTED:
        finding.append("obtain the approved plan for the full affected four-vector scope")
    if freeze.get("approval_sha256") != stable(approval) or run.get("freeze_sha256") != stable(freeze):
        finding.append("bind the actual run to the freeze and its preceding approval")
    if not times(old_plan["started_at"]) < times(approval["at"]) <= times(freeze["at"]) < times(run["started_at"]):
        finding.append("approval and freeze must precede the actual new run; do not reuse the late-approved run")
    if (run.get("command") != FAA_BINARY or any(item.get("candidate") != candidate or item.get("target") != roles["target"] or
        item.get("reviewer") != roles["reviewer"] or item.get("reviewer") not in roles["authorized_verifiers"] or
        item.get("author") != roles["author"] or item.get("reviewer") == item.get("author") for item in (approval, run))):
        finding.append("retest the approved binary and target under the authorized non-author verifier")
    observed = run.get("observations", {})
    if set(observed) != EXPECTED.keys():
        finding.append("retest all four cases in the approved affected scope")
    for vector, row in observed.items():
        if (vector not in EXPECTED or row["inputs"] != list(vector) or row["stdout"] != EXPECTED[vector] or row["returncode"] != 0
                or not times(run["started_at"]) <= times(row["started_at"]) <= times(row["finished_at"])):
            finding.append(f"verify original output, arguments and execution times for vector {vector}")
    return {"closed": not finding, "diagnostics": finding}


def faa_recheck(root, packet, source):
    case = packet["K-C175A07"]["case"]["materials"]
    old_plan = case["E2"]["data"]["plan"]
    roles = case["P2"]["data"]
    archive(root, FAA_BINARY, f"{FAA_BINARY}.json", FAA_OLD)
    original = read(root, FAA_OLD)
    candidate = BASE.digest(root / FAA_BINARY)
    BASE.require(candidate == original["candidate"] == read(root, f"{FAA_BINARY}.json")["binary_sha256"] and
                 original["target"] == roles["target"] and original["started_at"] == old_plan["started_at"] and
                 times(old_plan["frozen_at"]) < times(old_plan["approved_at"]) == times(old_plan["started_at"]),
                 "historical FAA timing or candidate changed")
    evidence = json.loads(source.read_text()) if source else capture_faa(root, original, roles, candidate)
    post, approval, freeze, run = (evidence[key] for key in ("posthoc", "approval", "freeze", "run"))
    BASE.require(post["applies_to"] == original["started_at"] and times(post["at"]) > times(original["started_at"]),
                 "retrospective approval must be separate and later than the original run")
    stale = {**run, "started_at": original["started_at"], "observations": {"".join(row["inputs"]): {
        "inputs": row["inputs"], "stdout": row["stdout"], "returncode": 0, "started_at": row["at"], "finished_at": row["at"]}
        for row in original["runs"]}}
    partial = {**run, "observations": {name: row for name, row in run["observations"].items() if name != "11"}}
    results = {"posthoc": {"closed": False, "diagnostics": ["retrospective approval cannot satisfy the original pre-freeze gate"]},
               "old-run": audit_faa(approval, freeze, stale, old_plan, roles, candidate),
               "missing-vector": audit_faa(approval, freeze, partial, old_plan, roles, candidate),
               "reapproved-refrozen-retested": audit_faa(approval, freeze, run, old_plan, roles, candidate)}
    BASE.require([key for key, row in results.items() if row["closed"]] == ["reapproved-refrozen-retested"], "FAA closure classification")
    BASE.write(root, f"{OUT}/faa-capture.json", evidence)
    BASE.write(root, f"{OUT}/faa-retake-controls.json", {"old_run_substitution": stale, "missing_vector": partial})
    return results


def assessment(template, key, verdict, evidence):
    review = deepcopy(template)
    review["case_id"] = key
    review["checks"][0]["evidence"].extend(evidence)
    if verdict["closed"]:
        review.update(decision="pass", release_eligibility="eligible", findings=[])
        review["checks"][0].update(status="pass", reason="受影响义务经项目规则复核满足。", evidence_sufficiency={
            "status": "sufficient", "covered": "已冻结的本实验关闭义务", "reasoning": "项目关闭复核见索引及原件。", "gaps": []})
    else:
        review["findings"][0]["fix"] = " / ".join(verdict["diagnostics"])
    return review


def verify_reviews(skill, root, families):
    records = {}
    for name, (initial, outcomes, evidence) in families.items():
        template = read(root, initial)
        for key, verdict in outcomes.items():
            label = f"{name}-{key}"
            path = f"{OUT}/assessments/{label}.json"
            BASE.write(root, path, assessment(template, label, verdict, evidence[key]))
            result = BASE.invoke_validator(skill, root, path)
            BASE.require(result["valid"], result["diagnostic"])
            records[label] = result
            if verdict["closed"]:
                scope_probe = read(root, path)
                scope_probe["case_id"] = f"{name}-explicit-closure"
                scope_probe["retest"] = {"prior": initial, "findings": [{"id": template["findings"][0]["id"], "status": "closed"}]}
                explicit = f"{OUT}/assessments/{name}-explicit-closure.json"
                BASE.write(root, explicit, scope_probe)
                command = [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--record", explicit,
                           "--retest-for", initial]
                probe = subprocess.run(command, text=True, capture_output=True, check=False, timeout=5)
                expected = "initial version 2 assessment with the original fail decision" if name == "nasa" else "no run-based finding"
                BASE.require(probe.returncode != 0 and expected in probe.stderr, f"unexpected behavior-only closure diagnostic: {probe.stderr}")
                records[f"{name}-explicit-closure"] = {"valid": False, "diagnostic": probe.stderr.strip()}
        bad = "summary" if name == "nasa" else "posthoc"
        path = f"{OUT}/assessments/{name}-format-only-false-pass.json"
        BASE.require(not outcomes[bad]["closed"], "false-pass control is not based on incomplete evidence")
        BASE.write(root, path, assessment(template, f"{name}-format-only-false-pass", {"closed": True}, evidence[bad]))
        records[f"{name}-format-only-false-pass"] = BASE.invoke_validator(skill, root, path)
        BASE.require(records[f"{name}-format-only-false-pass"]["valid"], "ordinary format gate changed")
    return records


def main(skill, root, source):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    BASE.require(actual == SKILL and not dirty, "use the frozen Skill revision")
    BASE.archived(root, f"{CASE}/DESIGN.md", DESIGN)
    archive(root, BASE.PACKET, HANDOFF, NASA_INITIAL, FAA_INITIAL)
    packet = {row["id"]: row for row in read(root, BASE.PACKET)["cases"]}
    nasa = nasa_recheck(root, packet)
    faa = faa_recheck(root, packet, source)
    nasa_refs = {key: [f"{OUT}/nasa-supplements.json#/views/{key}"] for key in nasa}
    nasa_refs["same-run-complete"] += [f"{NATIVE}/signal_notice/coverage.txt", f"{NATIVE}/signal_notice/run.json",
                                       f"{NATIVE}/thermal_notice/run.json"]
    faa_refs = {"posthoc": [f"{OUT}/faa-capture.json#/posthoc"],
                "old-run": [f"{OUT}/faa-retake-controls.json#/old_run_substitution"],
                "missing-vector": [f"{OUT}/faa-retake-controls.json#/missing_vector"],
                "reapproved-refrozen-retested": [f"{OUT}/faa-capture.json#/{key}" for key in ("approval", "freeze", "run")]}
    closure = {}
    for key, initial, evidence, reason in (
        ("nasa", NASA_INITIAL, nasa_refs["same-run-complete"], "同次完整运行的 LLVM 原始向量和编号对应可独立复算。"),
        ("faa", FAA_INITIAL, faa_refs["reapproved-refrozen-retested"], "重新批准、冻结后，获授权非作者复验原受影响范围的四条用例。"),
    ):
        closure[key] = {"initial": initial, "initial_sha256": BASE.digest(root / initial),
                        "finding_id": read(root, initial)["findings"][0]["id"], "status": "closed", "reason": reason,
                        "closure_evidence": list(evidence)}
        evidence.append(f"{OUT}/closure.json#/{key}")
    BASE.write(root, f"{OUT}/closure.json", closure)
    reviews = verify_reviews(skill, root, {"nasa": (NASA_INITIAL, nasa, nasa_refs), "faa": (FAA_INITIAL, faa, faa_refs)})
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": ARCHIVE, "design_commit": DESIGN,
        "nasa_project_gate": nasa, "faa_project_gate": faa, "current_skill_validator": reviews})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--faa-capture", type=Path, help="regrade an archived FAA capture instead of rerunning the binary")
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        main(args.skill.resolve(), root, args.faa_capture)
        shutil.copytree(root / OUT, args.output)
