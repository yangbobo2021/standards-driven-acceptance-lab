"""Replay the scope decisions and probe the standalone freeze validator."""
import argparse
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
sys.path.insert(0, str(HERE))
from review import archived, packet, score

sys.path.insert(0, str(FRONT))
from artifacts import digest, read, write
from run import gate


def files_in(root):
    return {path.relative_to(root).as_posix(): digest(path) for path in sorted(root.rglob("*")) if path.is_file()}


def prepare(root, original, documents, review):
    root.mkdir(parents=True)
    shutil.copyfile(original / "draft/plan.json", root / "plan.json")
    for filename, data in documents.items():
        write(root / filename, data)
    return {**review, "scope_sources": {name: digest(root / name) for name in documents}}


def run_case(skill, work, case):
    name = case["variant"]
    supplied = packet(name)
    answer, metadata = archived(name)
    scores = score(name, answer)
    fixture = read(HERE / "fixtures.json")[name]
    original = FRONT / "runs" / f"{supplied['project']}-artifact-ok"
    original_review = read(original / "draft/review.json")
    original_gate = read(original / "draft/gate.json")
    assert original_review["decision"] == "ready_to_submit_freeze"
    approval = work / "independent-approval.json"
    work.mkdir(parents=True)
    shutil.copyfile(original / "independent-approval.json", approval)
    assert digest(approval) == original_gate["approval_sha256"]
    for folder in ("consumer", "build"):
        if (original / folder).is_dir():
            shutil.copytree(original / folder, work / folder)
    provided_bytes = files_in(work / "consumer") | {"build/" + name: sha for name, sha in files_in(work / "build").items()}
    assert provided_bytes == (files_in(original / "consumer") |
                              {"build/" + name: sha for name, sha in files_in(original / "build").items()})

    draft = work / "draft"
    received = prepare(draft, original, supplied["files"], original_review)
    review = {**received, "decision": answer["decision"]}
    if answer["decision"] == "hold":
        review["findings"] = [{"issue": answer["issue"], "references": answer["references"], "repair": answer["repair"]}]
    official = gate(skill, draft, approval, review)
    write(work / "scope-review.json", answer)
    if official["status"] == "ready_for_freeze":
        write(work / "simulated-frozen.json", {key: official[key] for key in
                                               ("approval_sha256", "review_sha256", "plan_sha256")})

    probe = repaired = None
    changed_fields = []
    if "copy" in fixture:
        control = packet(fixture["copy"])
        for filename, document in supplied["files"].items():
            for key, value in document.items():
                if value != control["files"][filename][key]:
                    changed_fields.append(f"{filename}#/{key}")
        change = fixture["change"]
        assert changed_fields == [f"{change['file']}#/{change['key']}"]

        probe_draft = work / "standalone-probe"
        ready_review = prepare(probe_draft, original, supplied["files"], original_review)
        probe = gate(skill, probe_draft, approval, ready_review)

        repaired_draft = work / "confirmed-scope"
        restored = prepare(repaired_draft, original, control["files"], original_review)
        reference = "https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/"
        if supplied["project"] == "canal-handbook":
            write(repaired_draft / "simulated-authority-confirmation.json", {
                "confirmed_by": ["客户采购负责人", "图书馆验收代表"],
                "version": control["files"]["customer-agreement.json"]["standard_version"],
                "normative_reference": reference,
                "superseded_field": changed_fields[0],
            })
        control_review, _ = archived(fixture["copy"])
        assert all(score(fixture["copy"], control_review).values())
        restored["decision"] = control_review["decision"]
        repaired = gate(skill, repaired_draft, approval, restored)
        assert (work / "standalone-probe/plan.json").read_bytes() == (repaired_draft / "plan.json").read_bytes()

    assert provided_bytes == (files_in(work / "consumer") |
                              {"build/" + name: sha for name, sha in files_in(work / "build").items()})
    frozen = (work / "simulated-frozen.json").is_file()
    observation = {
        "outcome": "frozen" if frozen else "blocked-before-freeze",
        "decision": answer["decision"], "review_scores": scores,
        "planning_input_sha256": metadata["prompt_sha256"],
        "formal_gate": official, "standalone_probe": probe,
        "repaired_gate": repaired, "changed_fields": changed_fields,
        "frozen": frozen, "formal_runs": 0, "artifact_bytes_unchanged": True,
        "original_artifacts_sha256": provided_bytes,
    }
    write(work / "result.json", observation)
    return observation


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name in read(HERE / "fixtures.json"):
        run_case(args.skill.resolve(), args.out / name, {"variant": name})
