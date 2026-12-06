"""Run isolated TDD and existing-candidate entry paths through the same release gate."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
TDD = LAB/"booking-tdd-acceptance"
sys.path.insert(0,str(TDD))
from acceptance import APPROVAL, binding_fixture, capture, plan, prepare_release
from develop import digest, read, write

REVISION = "c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6"
DEVELOPMENT = {"red":"805bf05","green":"6bd62ba","refactor":"190c5f2"}


def command(*args):
    subprocess.run([sys.executable,"-B",*map(str,args)],cwd=LAB,check=True)


def tdd(skill, folder):
    for stage, revision in DEVELOPMENT.items():
        command(TDD/"develop.py",stage,folder,"--source-revision",revision)
    command(TDD/"acceptance.py",skill,folder,"--skill-revision",REVISION)
    command(TDD/"audit.py",skill,folder)
    return read(folder/"acceptance.json")


def standard(skill, folder):
    source_revision = subprocess.check_output(["git","rev-parse",DEVELOPMENT["refactor"]],cwd=LAB,text=True).strip()
    candidate = folder/"candidate/booking.html"
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(subprocess.check_output(
        ["git","show",f"{source_revision}:booking-tdd-acceptance/booking.html"],cwd=LAB))
    requirements = read(TDD/"requirements.json")
    matrix = plan(requirements)
    write(folder/"intake.json",{"candidate":digest(candidate),"candidate_revision":source_revision,
                               "requirements_sha256":digest(TDD/"requirements.json"),"conditions":matrix,
                               "input_kind":"existing release candidate and project acceptance requirements"})
    captures = {"keyboard-ci":capture(skill,folder,candidate,"keyboard-ci",matrix["keyboard-ci"])}
    pending = folder/"keyboard-only/release"
    prepare_release(folder,pending,candidate,requirements,matrix,captures)
    blocked = binding_fixture.formal(skill,pending)
    assert blocked["exit_code"] == 1 and "technical release blocked" in blocked["stdout"],blocked
    write(pending.parent/"result.json",blocked)
    for label,rule in matrix.items():
        if label != "keyboard-ci":
            captures[label] = capture(skill,folder,candidate,label,rule)
    final = folder/"final/release"
    prepare_release(folder,final,candidate,requirements,matrix,captures)
    checked = binding_fixture.formal(skill,final)
    assert checked["exit_code"] == 0 and checked["snapshot_created"],checked
    result = {"skill":REVISION,"candidate":digest(candidate),"gate":{"keyboard_only":blocked,"final":checked},
              "keyboard_reused_run":captures["keyboard-ci"]["run_id"],
              "frozen_runs":{label:run["run_id"] for label,run in captures.items()},
              "formal_browser_invocations":sum(run["native_calls"] for run in captures.values())}
    write(folder/"acceptance.json",result)
    return result


def wrong_receipt(skill, folder):
    valid = folder/"final/release"
    release = folder/"wrong-receipt/release"
    shutil.copytree(valid,release,ignore=shutil.ignore_patterns("verified"))
    root = release/"submission"
    approval_file = release/APPROVAL
    target = "downloads/booking-527/receipt.txt"
    mismatched = root/"downloads/booking-002/receipt.txt"
    shutil.copyfile(mismatched,root/target)
    assert (root/target).read_bytes() == b"BOOKED-002"
    approval = read(approval_file)
    approval["captures"][target] = digest(root/target)
    write(approval_file,approval)
    checked = binding_fixture.formal(skill,release)
    assert checked["exit_code"] == 1 and not checked["snapshot_created"]
    assert "produced artifact bytes differ from the approved assertion" in checked["stderr"],checked
    write(release.parent/"result.json",checked)
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(),args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REVISION
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True)
    outcomes = {}
    for label,run in (("tdd",tdd),("standard",standard)):
        folder = archive/label
        result = run(skill,folder)
        outcomes[label] = {**result,"wrong_receipt":wrong_receipt(skill,folder)}
    assert outcomes["tdd"]["candidate"] == outcomes["standard"]["candidate"]
    assert set(outcomes["tdd"]["frozen_runs"].values()).isdisjoint(outcomes["standard"]["frozen_runs"].values())
    write(archive/"results.json",outcomes)


if __name__ == "__main__":
    main()
