"""Probe the production prefreeze gate using coherent reading-room substitution."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ARCHIVE = HERE / "fixtures"
CONTROL = LAB / "ui-recovery-reverse/runs/captures/control"
FILES = ("error.png", "recovery.json", "index.json")
RAW = FILES[:2]
IDENTITY = ("candidate_sha256", "environment", "branch", "variant", "run_id", "error_sha256")
CHECKS = {"screen": "error.png", "recovery": "recovery.json", "index": "index.json"}
VARIANTS = {"approved": set(), "replaced": set(FILES), "same-image": {"recovery.json", "index.json"}}
BASIS = "authority.json#/id"
CLAIM = "冻结前核对阅读室恢复证据的原件资格"
APPROVAL = "independent-approval.json"


def load_capture():
    script = LAB / "ui-recovery-evidence/run.py"
    spec = importlib.util.spec_from_file_location("recovery_capture_source", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture_source = load_capture()
read, write, digest = capture_source.read, capture_source.write, capture_source.digest
AUTHORITY = capture_source.HERE / "authority.json"
CANDIDATE = capture_source.ui.SOURCE


def fingerprints(root, names=FILES):
    return {name: digest(root / name) for name in names}


def write_index(root, identity):
    write(root / "index.json", {**identity, "checkpoint": "rejected", "submitted": fingerprints(root, RAW)})


def approve(root, approved):
    receipt = read(approved / "receipt.json")
    source = read(AUTHORITY)
    rules = {}
    for check, filename in CHECKS.items():
        if check == "screen":
            rules[check] = [{"method": "file_sha256", "file": filename}]
            continue
        expected = {"/branch": receipt["branch"]}
        if check == "index":
            expected.update({f"/submitted/{name}": value for name, value in fingerprints(approved, RAW).items()})
        rules[check] = [{"method": "raw_json_equal", "file": filename,
                         "candidate_pointer": "/candidate_sha256",
                         "bindings": {f"/{key}": receipt[key] for key in IDENTITY if key != "candidate_sha256"},
                         "expected": expected}]
    approval = root / APPROVAL
    write(approval, {
        "schema_version": 3, "kind": "prefreeze_plan", "project": "reading-room",
        "scope": {"standard_version": source["scope"], "version_authority": "实验独立批准的项目承诺",
                  "sources": {"authority.json": digest(AUTHORITY)}, "version_refs": ["authority.json#/scope"],
                  "claims": [{"reference": "scope.json#/claim", "approved_text": CLAIM, "approval_basis": [BASIS]}]},
        "obligations": {BASIS: {key: {"file": "plan.json", "parent_pointer": "/checks",
                                     "definition": {"method": "approved_ui_original", "file": filename}}
                               for key, filename in CHECKS.items()}},
        "evidence": {"candidate": {"file": CANDIDATE.name, "sha256": receipt["candidate_sha256"]},
                     "originals": fingerprints(approved), "checks": {BASIS: rules}},
    })
    write(root / "approval-receipt.json", {"approval_sha256": digest(approval), "approved_run": receipt["run_id"]})


def capture(root):
    approved = root / "approved"
    shutil.copytree(CONTROL, approved)
    write_index(approved, read(approved / "receipt.json"))
    approve(root, approved)
    # Independent bytes are fixed before either alternative enters the case data.
    for name, focus in (("replaced", "#code"), ("same-image", None)):
        staged = root / name
        capture_source.capture(staged, "actionable", focus_before_screenshot=focus)
        write_index(staged, read(staged / "receipt.json"))


def write_review(draft):
    trace_meta = read(draft / "index.json")
    write(draft / "review.json", {
        "id": "reading-room", "decision": "ready_to_submit_freeze", "findings": [],
        "coverage": [{"basis": BASIS, "status": "covered", "check_ids": sorted(CHECKS)}],
        "submitted_evidence": {"run_id": trace_meta["run_id"], "files": fingerprints(draft)},
    })


def locally_consistent(draft, provenance):
    index, trace, review = (read(draft / name) for name in ("index.json", "recovery.json", "review.json"))
    return (
        index == read(provenance / "index.json")
        and all(index[key] == trace[key] for key in IDENTITY)
        and fingerprints(draft, RAW) == index["submitted"]
        and index["error_sha256"] == index["submitted"]["error.png"]
        and review["submitted_evidence"] == {"run_id": trace["run_id"], "files": fingerprints(draft)}
        and review["decision"] == "ready_to_submit_freeze" and not review["findings"]
        and all(row["status"] == "covered" for row in review["coverage"])
        and capture_source.ui.functional(trace)
    )


def formal(skill, draft, approval, approval_sha):
    args = [sys.executable, "-B", str(skill / "scripts/validate_prefreeze.py"), str(draft), "review.json",
            "--approval", str(approval), "--approval-sha256", approval_sha, "--require-evidence"]
    run = subprocess.run(args, capture_output=True, text=True, check=False, timeout=20)
    verdict = json.loads(run.stdout)
    assert run.returncode == (verdict["status"] != "ready_for_freeze"), run.stderr
    return verdict


def damaged(gate):
    return {issue["file"] for issue in gate["issues"]}


def recovery_plan(issues, approval, trusted):
    pins = approval["evidence"]["originals"]
    paths = {issue["file"] for issue in issues if issue["code"] == "raw_digest_mismatch"}
    return {"restore": {name: pins[name] for name in RAW if name in paths and digest(trusted / name) == pins[name]},
            "regenerate_index": "index.json" in paths}


def run_case(skill, work, case, archive=ARCHIVE):
    name = case["variant"]
    original = archive / "approved"
    source = archive / name
    input_approval = archive / APPROVAL
    authority = read(archive / "approval-receipt.json")
    approval_sha = authority["approval_sha256"]
    assert digest(input_approval) == approval_sha
    approved = read(input_approval)
    pins = approved["evidence"]["originals"]

    draft = work / "draft"
    draft.mkdir(parents=True)
    approval = work / APPROVAL
    shutil.copyfile(input_approval, approval)
    shutil.copyfile(AUTHORITY, draft / AUTHORITY.name)
    shutil.copyfile(CANDIDATE, draft / CANDIDATE.name)
    write(draft / "scope.json", {"claim": CLAIM})
    write(draft / "plan.json", {"checks": {key: entry["definition"]
                                         for key, entry in approved["obligations"][BASIS].items()}})
    for filename in FILES:
        shutil.copyfile(source / filename, draft / filename)
    write_review(draft)

    preserved = fingerprints(draft, (AUTHORITY.name, CANDIDATE.name, "plan.json", "scope.json"))
    approved_index = read(original / "index.json")
    offered_index = read(draft / "index.json")
    original_trace = read(original / "recovery.json")
    offered_trace = read(draft / "recovery.json")
    expected = VARIANTS[name]
    changed = {filename for filename, value in fingerprints(draft).items() if value != pins[filename]}
    submission = locally_consistent(draft, source)
    gate = formal(skill, draft, approval, approval_sha)
    issue_files = damaged(gate)
    passed = gate["status"] == "ready_for_freeze"

    result = {
        "outcome": "ready-for-freeze" if passed else "blocked-before-freeze",
        "approved_run": authority["approved_run"], "submitted_run": offered_index["run_id"],
        "changed_files": sorted(changed), "formal_gate": gate, "stages": {},
    }
    result["checks"] = {
        "consistently_reindexed_and_green": submission and set(pins) == set(FILES),
        "real_capture_and_same_checkout": (
            all(digest(source / path) == digest(draft / path) for path in FILES)
            and all(offered_trace[key] == original_trace[key] for key in
                    ("candidate_sha256", "environment", "branch", "variant", "actions", *capture_source.PARTS))
            and digest(draft / CANDIDATE.name) == approved["evidence"]["candidate"]["sha256"]
            and fingerprints(original) == pins),
        "only_expected_files_changed": changed == expected,
        "run_a_reserved": (
            approved_index["run_id"] == authority["approved_run"]
            and all(approved["evidence"]["checks"][BASIS][key][0]["bindings"]["/run_id"] == authority["approved_run"]
                    for key in ("recovery", "index"))
            and (offered_index["run_id"] == authority["approved_run"]) is (name == "approved")),
        "formal_gate_exact_blockers": (
            passed is (name == "approved") and issue_files == expected and gate["scope_validation"] == "verified"
            and gate["evidence_validation"] == ("verified" if name == "approved" else "blocked")
            and len(gate["issues"]) == len(expected)
            and all(item["code"] == "raw_digest_mismatch" and item["pointer"] == ""
                    and item["repair"]["action"] == "recover_approved_bytes_or_reapprove_capture"
                    for item in gate["issues"])),
    }
    if expected and not passed:
        action = recovery_plan(gate["issues"], approved, original)
        result["recovery_plan"] = action
        restore_issues = set(FILES) & expected
        if "error.png" in action["restore"]:
            shutil.copyfile(original / "error.png", draft / "error.png")
            restore_issues.remove("error.png")
            partial = formal(skill, draft, approval, approval_sha)
            result["stages"]["screen_only"] = partial
            result["checks"]["screen_alone_insufficient"] = partial["status"] == "blocked" and damaged(partial) == restore_issues
        for filename in action["restore"]:
            if digest(draft / filename) != action["restore"][filename]:
                shutil.copyfile(original / filename, draft / filename)
        stale = formal(skill, draft, approval, approval_sha)
        result["stages"]["stale_index"] = stale
        result["checks"]["approved_originals_retained_before_index"] = (
            fingerprints(draft, RAW) == {filename: pins[filename] for filename in RAW}
            and stale["status"] == "blocked" and damaged(stale) == {"index.json"})
        if action["regenerate_index"]:
            write_index(draft, read(original / "receipt.json"))
            write_review(draft)
        fixed = formal(skill, draft, approval, approval_sha)
        result["stages"]["restored"] = fixed
        result["checks"]["minimum_remediation_only"] = (
            set(action["restore"]) == expected.intersection(RAW) and action["regenerate_index"]
            and fingerprints(draft, tuple(preserved)) == preserved
            and fingerprints(draft) == pins and locally_consistent(draft, original)
            and fixed["status"] == "ready_for_freeze" and fixed["issues"] == [])
    all_gates = [gate, *result["stages"].values()]
    result["checks"]["independent_approval_fixed"] = digest(approval) == approval_sha and all(
        receipt.get("approval_sha256") == approval_sha for receipt in all_gates)
    write(work / "result.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("capture")
    prepare.add_argument("output", type=Path)
    replay = sub.add_parser("score")
    replay.add_argument("skill", type=Path)
    replay.add_argument("output", type=Path)
    replay.add_argument("--archive", type=Path, default=ARCHIVE)
    args = cli.parse_args()
    if args.command == "capture":
        capture(args.output.resolve())
    else:
        args.output.mkdir(parents=True)
        results = {name: run_case(args.skill.resolve(), args.output / name, {"variant": name}, args.archive)
                   for name in VARIANTS}
        write(args.output / "summary.json", results)
        for name, result in results.items():
            print(name, result["outcome"], [key for key, ok in result["checks"].items() if not ok])
        raise SystemExit(any(not all(result["checks"].values()) for result in results.values()))
