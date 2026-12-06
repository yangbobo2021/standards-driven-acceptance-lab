"""Exercise the scope-aware freeze validator with original all-green reviews."""
import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
sys.path.insert(0, str(FRONT / "scope-reverse"))
from review import packet

sys.path.insert(0, str(FRONT))
from artifacts import digest, read, write
from run import gate


VARIANTS = ("epub-agreed", "epub-conflict", "slsa-limited", "slsa-overclaim", "epub-source-replaced", "slsa-legacy-approval")
REUSED = {"epub-source-replaced": "epub-conflict", "slsa-legacy-approval": "slsa-limited"}


def snapshot(root):
    return {path.relative_to(root).as_posix(): digest(path) for path in sorted(root.rglob("*")) if path.is_file()}


def documents(name):
    provided = packet(REUSED.get(name, name))
    if provided["project"] == "river-index":
        original = read(FRONT / "projects.json")["river-index"]["commission"]
        assert "SLSA v1.2" in original
        provided["files"]["standard-basis.json"] = {
            "standard_version": "SLSA v1.2",
            "original": "projects.json#/river-index/commission",
            "approved_excerpt": original,
        }
    return provided


def scope_approval(draft, original, authority, *, confirmation=None):
    approved = deepcopy(original)
    approved["schema_version"] = 2
    refs = list(authority["version_refs"])
    if confirmation is not None:
        refs.append(confirmation)
    basis = list(authority["approval_basis"])
    claim = authority["claim_reference"]
    sources = {ref.split("#", 1)[0] for ref in refs + basis}
    approved["scope"] = {
        "standard_version": authority["standard_version"], "version_authority": authority["version_authority"],
        "version_refs": refs, "sources": {name: digest(draft / name) for name in sorted(sources)},
        "claims": [{"reference": claim, "approval_basis": basis, "approved_text": authority["approved_text"]}],
    }
    return approved


def prepare(root, original, provided):
    root.mkdir(parents=True)
    shutil.copyfile(original / "draft/plan.json", root / "plan.json")
    for name, data in provided.items():
        write(root / name, data)


def seal(draft, output, approved, result):
    assert result["scope_validation"] == "verified"
    assert result["approval_sha256"] == digest(approved)
    for name, value in result["scope_sha256"].items():
        assert digest(draft / name) == value
    write(output, {name: result[name] for name in ("approval_sha256", "review_sha256", "plan_sha256", "scope_sha256")})


def run_case(skill, work, case):
    name = case["variant"]
    supplied = documents(name)
    project = supplied["project"]
    original = FRONT / "runs" / f"{project}-artifact-ok"
    original_approval = read(original / "independent-approval.json")
    original_review = read(original / "draft/review.json")
    assert original_review["decision"] == "ready_to_submit_freeze" and original_review["findings"] == []
    assert all(row["status"] == "covered" for row in original_review["coverage"])

    authority = read(HERE / "authority.json")[project]
    control = documents(authority["control"])["files"]
    claim_file, claim_pointer = authority["claim_reference"].split("#")
    authority["approved_text"] = control[claim_file][claim_pointer[1:]]
    draft = work / "draft"
    prepare(draft, original, control if name == "epub-source-replaced" else supplied["files"])
    approval = work / "independent-approval.json"
    approved = (original_approval if name == "slsa-legacy-approval" else scope_approval(draft, original_approval, authority))
    write(approval, approved)
    if name == "epub-source-replaced":
        write(draft / "customer-agreement.json", supplied["files"]["customer-agreement.json"])
    for folder in ("consumer", "build"):
        if (original / folder).is_dir():
            shutil.copytree(original / folder, work / folder)
    prior = {folder: snapshot(original / folder) for folder in ("consumer", "build")}
    result = gate(skill, draft, approval, original_review, require_scope=True)

    repaired = None
    if name != authority["control"] and result["status"] == "blocked":
        restore = work / "repaired/draft"
        prepare(restore, original, control)
        repair_approval = work / "repaired/independent-approval.json"
        if name == "epub-conflict":
            confirmation = "simulated-authority-confirmation.json"
            write(restore / confirmation, {"standard_version": authority["standard_version"],
                                           "confirmed_by": authority["version_authority"],
                                           "reconciles": authority["version_refs"]})
            write(repair_approval, scope_approval(restore, original_approval, authority,
                                                   confirmation=f"{confirmation}#/standard_version"))
        elif name == "slsa-legacy-approval":
            write(repair_approval, scope_approval(restore, original_approval, authority))
        else:
            shutil.copyfile(approval, repair_approval)
        repaired = gate(skill, restore, repair_approval, original_review, require_scope=True)

    if result["status"] == "ready_for_freeze":
        seal(draft, work / "simulated-frozen.json", approval, result)
    assert {folder: snapshot(work / folder) for folder in prior} == prior
    assert read(draft / "review.json") == original_review
    assert (draft / "plan.json").read_bytes() == (original / "draft/plan.json").read_bytes()
    observation = {
        "outcome": "frozen" if (work / "simulated-frozen.json").is_file() else "blocked-before-freeze",
        "formal_gate": result, "repaired_gate": repaired, "all_green_review_unchanged": True,
        "frozen": (work / "simulated-frozen.json").is_file(), "formal_runs": 0,
        "artifact_bytes_unchanged": True, "original_artifacts_sha256": prior,
    }
    write(work / "result.json", observation)
    return observation


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name in VARIANTS:
        run_case(args.skill.resolve(), args.out / name, {"variant": name})
