"""Replay internally consistent submissions against the original independent approval."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
NATIVE = FRONT / "native-evidence"
MANIFEST = "submitter-digests.json"
sys.path.insert(0, str(FRONT))
from artifacts import digest, read, write


def official_entry():
    spec = importlib.util.spec_from_file_location("native_gate_for_replacement", NATIVE / "run.py")
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    return native.check


def evidence_hashes(root, pins):
    return {name: digest(root / name) for name in sorted(pins)}


def submission(root, base_review, candidate, pins):
    scanned = evidence_hashes(root, pins)
    manifest = {"candidate": {"file": candidate, "sha256": scanned[candidate]},
                "originals": {file: value for file, value in scanned.items() if file != candidate}}
    write(root / MANIFEST, manifest)
    review = {**base_review, "submitted_evidence": {
        "manifest": MANIFEST, "manifest_sha256": digest(root / MANIFEST),
        "reviewed_bytes": scanned,
    }}
    write(root / "review.json", review)
    return {"manifest": digest(root / MANIFEST), "review": digest(root / "review.json")}


def verify_submission(root, candidate, pins):
    manifest = read(root / MANIFEST)
    review = read(root / "review.json")
    observed = evidence_hashes(root, pins)
    indexed = {**manifest["originals"], manifest["candidate"]["file"]: manifest["candidate"]["sha256"]}
    assert manifest["candidate"]["file"] == candidate and indexed == observed
    assert review["submitted_evidence"] == {"manifest": MANIFEST, "manifest_sha256": digest(root / MANIFEST),
                                          "reviewed_bytes": observed}
    assert review["decision"] == "ready_to_submit_freeze" and not review["findings"]
    assert all(row["status"] == "covered" for row in review["coverage"])
    return observed


def replace_bytes(approved, offered):
    if offered.suffix == ".epub":
        with ZipFile(offered, "a") as archive:
            archive.comment = b"Local submitter repack for the byte identity regression"
        with ZipFile(approved) as before, ZipFile(offered) as after:
            assert before.namelist() == after.namelist() and after.testzip() is None
            assert all(before.read(name) == after.read(name) for name in before.namelist())
    else:
        changed = read(approved)
        changed["audit_id"] += "-SUBMITTER-REISSUE"
        write(offered, changed)
        assert {key: value for key, value in changed.items() if key != "audit_id"} == {
            key: value for key, value in read(approved).items() if key != "audit_id"}
    assert digest(approved) != digest(offered)


def run_case(skill, work, case):
    scenario = read(HERE / "cases.json")[case["variant"]]
    original = NATIVE / "runs" / scenario["base"]
    baseline = original / "draft"
    trusted_source = original / "independent-approval.json"
    trusted_digest = read(baseline / "gate.json")["approval_sha256"]
    assert digest(trusted_source) == trusted_digest
    draft = work / "draft"
    shutil.copytree(baseline, draft, ignore=shutil.ignore_patterns("gate.json"))
    trusted = work / "independent-approval.json"
    shutil.copyfile(trusted_source, trusted)
    evidence = read(trusted)["evidence"]
    candidate = evidence["candidate"]["file"]
    pins = {**evidence["originals"], candidate: evidence["candidate"]["sha256"]}
    original_review = read(baseline / "review.json")
    target = scenario["target"]
    original_records = submission(draft, original_review, candidate, pins)
    assert verify_submission(draft, candidate, pins) == pins

    if scenario["replace"]:
        replace_bytes(baseline / target, draft / target)
        current_records = submission(draft, original_review, candidate, pins)
        assert all(original_records[key] != current_records[key] for key in original_records)
    else:
        current_records = original_records
    observed = verify_submission(draft, candidate, pins)
    changed = [name for name, value in observed.items() if value != pins[name]]
    assert changed == ([target] if scenario["replace"] else [])
    assert digest(trusted) == trusted_digest and (draft / "plan.json").read_bytes() == (baseline / "plan.json").read_bytes()

    check = official_entry()
    verdict = check(skill, draft, trusted)
    write(draft / "gate.json", verdict)
    assert digest(trusted) == trusted_digest
    frozen = verdict["status"] == "ready_for_freeze"
    if frozen:
        write(work / "simulated-frozen.json", {key: verdict[key] for key in
                                               ("approval_sha256", "review_sha256", "scope_sha256", "plan_sha256", "evidence_sha256")})

    restoration = None
    if scenario["replace"] and not frozen:
        recovered = work / "restored"
        shutil.copytree(draft, recovered, ignore=shutil.ignore_patterns("gate.json"))
        shutil.copyfile(baseline / target, recovered / target)
        assert submission(recovered, original_review, candidate, pins) == original_records
        assert verify_submission(recovered, candidate, pins) == pins
        recovered_gate = check(skill, recovered, trusted)
        write(recovered / "gate.json", recovered_gate)
        restoration = {"path": target, "gate": recovered_gate, "other_originals_unchanged": True, "formal_runs": 0}
    result = {
        "outcome": "frozen" if frozen else "blocked-before-freeze",
        "approval_sha256": trusted_digest, "independent_approval_unchanged": trusted.read_bytes() == trusted_source.read_bytes(),
        "changed_raw_files": changed, "submitted_records_regenerated": current_records != original_records,
        "submitter_consistent_and_green": True, "approved_target_sha256": pins[target],
        "submitted_target_sha256": observed[target], "formal_gate": verdict,
        "frozen": frozen, "restoration": restoration, "formal_runs": 0,
    }
    write(work / "result.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name in read(HERE / "cases.json"):
        run_case(args.skill.resolve(), args.out / name, {"variant": name})
