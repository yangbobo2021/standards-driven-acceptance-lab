"""Repair only the affected proof references in isolated release packets."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from replay import ARTIFACT, CASES, OLD, PATH_RUN, RUN, VARIANTS, adapter, digest, read, run_gates, write


def repair(skill, archive, home, case, variant):
    origin = OLD/case/"release"
    case_dir = home/case/variant
    release = case_dir/"release"
    shutil.copytree(archive/case/variant/"release",release,ignore=shutil.ignore_patterns("verified"))
    submission = release/"submission"
    approval = release/"independent-approval.json"
    replacement = read(approval)
    approved = read(origin/"independent-approval.json")
    altered = [RUN] if variant.startswith("old_") else [PATH_RUN]
    if variant == "old_coherent":
        altered.append("observations.json")
    if variant.startswith("old_"):
        assert (submission/ARTIFACT).read_bytes() == (origin/"submission"/ARTIFACT).read_bytes()
    changed = {}
    for name in altered:
        file = submission/name
        old = digest(file.read_bytes())
        assert old != approved["captures"][name]
        shutil.copyfile(origin/"submission"/name,file)
        replacement["captures"][name] = digest(file.read_bytes())
        changed[name] = {"before":old,"after":replacement["captures"][name]}
    assert replacement == approved
    write(approval,replacement)
    for name in (RUN,PATH_RUN,ARTIFACT,"plan.json"):
        assert (submission/name).read_bytes() == (origin/"submission"/name).read_bytes()
    result = run_gates(skill,case_dir)
    assert result["exit_code"] == 0 and result["snapshot_created"]
    return {"restored":changed,"native_calls":0,"formal_gate":result}


def old_approval_check(skill, archive, home, case, variant):
    original = OLD/case/"release/independent-approval.json"
    formal = archive/case/variant/"release"
    output = home/f"unchanged-approval-{case}-{variant}"
    contract = formal/"quality.json"
    result = adapter.check(skill,formal/"submission",adapter.pinned(original) + [
        "--quality-contract",str(contract),"--quality-contract-sha256",adapter.digest(contract),
        "--deployment-input",str(formal/"staged"),"--verified-deployment",str(output)])
    assert result["exit_code"] != 0 and not (output/"payload").exists()
    assert "SHA-256" in result["stderr"] or "digest" in result["stderr"], result
    return result


def rerun_gate(skill, archive, home, case, variant):
    case_dir = home/"rerun"/case/variant
    source = archive/case/variant
    shutil.copytree(source/"release",case_dir/"release",ignore=shutil.ignore_patterns("verified"))
    actual = run_gates(skill,case_dir)
    assert actual == read(source/"gates.json")["formal_release"]
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="booking-evidence-restore-") as work:
        result = {case:{variant:repair(args.skill.resolve(),args.archive.resolve(),Path(work).resolve(),case,variant)
                        for variant in VARIANTS if variant != "control"} for case in CASES}
        unchanged = {case:{variant:old_approval_check(args.skill.resolve(),args.archive.resolve(),Path(work).resolve(),case,variant)
                           for variant in VARIANTS if variant != "control"} for case in CASES}
        repeated = {case:{variant:rerun_gate(args.skill.resolve(),args.archive.resolve(),Path(work).resolve(),case,variant)
                          for variant in VARIANTS} for case in CASES}
    write(args.archive/"restored-gates-repeat.json",repeated)
    write(args.archive/"restore.json",result)
    write(args.archive/"unchanged-approval.json",unchanged)


if __name__ == "__main__":
    main()
