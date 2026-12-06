"""Replay archived booking faults with independent per-condition approval bindings."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
CLOSED = LAB/"booking-repair-handoff/runs"
ORIGINAL = LAB/"booking-identity-regression/runs"
REV = "30804100e4405764af04ea7205f37b15b32214f3"
CASES = ("B63","C29")
KEY, PATH = "W-KEY-9db608347b35", "W-PATH-9db608347b35"
RUN, KEYBOARD, OBS, FILE = ("evidence/browser_download.json","evidence/reused-keyboard.json",
                             "observations.json","downloads/receipt.txt")
PERMIT = "independent-execution-approval.json"
APPROVAL = "independent-approval.json"
BASELINE = {
    "control": (None,None),
    "old_download": (KEY,"same-run original does not match"),
    "old_coherent": (KEY,"submitted observation does not match the condition's approved run"),
    "other_candidate": (PATH,"same-run original does not match"),
    "other_browser": (PATH,"same-run original does not match"),
}
ADDED = {
    "old_run_authorized_for_receipt": (KEY,"original pre-execution freeze lacks this condition"),
    "started_before_gate_check": (KEY,"actual start must be at or after the gate check"),
    "missing_original": (KEY,"file must exist within the submission root"),
    "missing_freeze": (KEY,"file must exist within the submission root"),
    "missing_condition_binding": (KEY,"'run_binding'"),
    "old_approval": (None,"formal release requires approval schema_version 2"),
}
VARIANTS = BASELINE | ADDED


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def copy(source,destination):
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,destination)
    assert digest(source) == digest(destination)


def official(skill, release, *args):
    root = release/"submission"
    result = subprocess.run([sys.executable,"-B",str(skill/"scripts/validate_assessment.py"),
                             str(root),*args],text=True,capture_output=True,check=False)
    return {"exit_code":result.returncode,
            "stdout":result.stdout.strip().replace(str(release),"release"),
            "stderr":result.stderr.strip().replace(str(release),"release")}


def formal(skill, release):
    approval, quality = release/APPROVAL, release/"quality.json"
    result = official(skill,release,"--for-release","--release-approval",str(approval),
                      "--release-approval-sha256",digest(approval),"--quality-contract",str(quality),
                      "--quality-contract-sha256",digest(quality),"--deployment-input",str(release/"staged"),
                      "--verified-deployment",str(release/"verified"))
    result["snapshot_created"] = (release/"verified/payload").exists()
    assert result["snapshot_created"] == (result["exit_code"] == 0)
    return result


def condition(approval, key):
    req = "W-KEY" if key == KEY else "W-PATH"
    return approval["obligations"][req]["conditions"][key]


def upgrade(case, release):
    source = CLOSED/case
    closure = read(source/"closure.json")
    approval_file = release/APPROVAL
    approval = read(approval_file)
    approval["schema_version"] = 2
    root = release/"submission"
    for key,label,origin,ref,run in (
        (KEY,"receipt",source,RUN+"#/W-KEY",closure["retested"]["run_id"]),
        (PATH,"keyboard",source/"historical-run",KEYBOARD+"#/W-PATH",closure["reused"]["run_id"]),
    ):
        records = f"execution/{label}"
        authority = f"run-approvals/{label}.json"
        for name in ("instruction.json","frozen-plan.json"):
            copy(origin/"submission"/name,root/records/name)
        copy(origin/PERMIT,release/authority)
        item = {"run_id":run,"observation":f"{OBS}#/conditions/{key}","original":ref,
                "instruction":records+"/instruction.json",
                "execution_approval":{"file":authority,"sha256":digest(release/authority)}}
        if key == PATH:
            item["legacy_assertion_fields"] = {"/pages":"/pages","/focus_before":"/focus_before"}
        condition(approval,key)["run_binding"] = item
    write(approval_file,approval)


def make_case(archive, case, variant):
    relative = variant if variant in BASELINE else "old_coherent" if variant == "old_run_authorized_for_receipt" else "control"
    release = archive/case/variant/"release"
    shutil.copytree(ORIGINAL/case/relative/"release",release,ignore=shutil.ignore_patterns("verified"))
    if variant == "old_approval":
        return release
    upgrade(case,release)
    root = release/"submission"
    approval_file = release/APPROVAL
    approved = read(approval_file)
    if variant == "old_run_authorized_for_receipt":
        key = condition(approved,KEY)["run_binding"]
        historical = condition(approved,PATH)["run_binding"]
        key.update(run_id=historical["run_id"],instruction=historical["instruction"],
                   execution_approval=historical["execution_approval"],
                   legacy_assertion_fields={"filename":"/receipt/filename","sha256":"/receipt/sha256"})
    elif variant == "started_before_gate_check":
        receipt = read(root/RUN)
        receipt["started_at_ns"] = receipt["execution_gate"]["frozen_at_ns"]
        write(root/RUN,receipt)
        approved["captures"][RUN] = digest(root/RUN)
    elif variant == "missing_original":
        (root/RUN).unlink()
    elif variant == "missing_freeze":
        (root/"execution/receipt/frozen-plan.json").unlink()
    elif variant == "missing_condition_binding":
        condition(approved,KEY).pop("run_binding")
    write(approval_file,approved)
    return release


def restore(skill, archive, case, variant, failed_release):
    correct = archive/case/"control/release"
    repairs = {
        "old_download":[RUN], "old_coherent":[RUN,OBS], "other_candidate":[KEYBOARD],
        "other_browser":[KEYBOARD], "old_run_authorized_for_receipt":[RUN,OBS],
        "started_before_gate_check":[RUN], "missing_original":[RUN],
        "missing_freeze":["execution/receipt/frozen-plan.json"],
        "missing_condition_binding":[], "old_approval":[],
    }
    key = VARIANTS[variant][0]
    affected = {name for name in repairs[variant]}
    with TemporaryDirectory(prefix="booking-binding-restore-") as temp:
        release = Path(temp).resolve()/"release"
        shutil.copytree(failed_release,release,ignore=shutil.ignore_patterns("verified"))
        root = release/"submission"
        # Restore the authenticated sources for one affected condition from the trusted archive.
        for name in sorted(affected):
            copy(correct/"submission"/name,root/name)
        if variant == "old_approval":
            upgrade(case,release)
        else:
            approval = read(release/APPROVAL)
            prior = read(correct/APPROVAL)
            for name in affected:
                if name in prior["captures"]:
                    approval["captures"][name] = prior["captures"][name]
            condition(approval,key)["run_binding"] = condition(prior,key)["run_binding"]
            other_key = PATH if key == KEY else KEY
            other_file = KEYBOARD if key == KEY else RUN
            assert condition(approval,other_key) == condition(prior,other_key)
            assert (root/other_file).read_bytes() == (failed_release/"submission"/other_file).read_bytes()
            write(release/APPROVAL,approval)
        result = formal(skill,release)
        assert result["exit_code"] == 0, (case,variant,result)
    return {"restored":sorted(affected),"binding":key,"native_calls":0,"result":result}


def reviewed_control(skill, archive):
    area = archive/"reviewed_condition"
    release = area/"release"
    shutil.copytree(archive/"B63/control/release",release,ignore=shutil.ignore_patterns("verified"))
    root = release/"submission"
    approval = read(release/APPROVAL)
    plan = read(root/"plan.json")
    receipt = read(root/OBS)
    contract = read(release/"quality.json")
    row = condition(approval,PATH)
    criterion = "An independent review confirmed the complete keyboard trace for the approved target."
    row["method"] = "reviewed_evidence"
    row["criterion"] = criterion
    row["run_binding"] = {"run_id":row["run_binding"]["run_id"],"observation":row["run_binding"]["observation"]}
    row.pop("expected")
    row.pop("observation")
    approval["quality_evidence"].pop(PATH)
    plan["conditions"][PATH] = {**{k:row[k] for k in ("method","state","criterion")},
                                "id":PATH,"requirement":"W-PATH"}
    current = receipt["conditions"][PATH]
    current.update(method="reviewed_evidence",criterion=criterion,decision="pass",
                   reviewer="lab-independent-reviewer",reason="reviewed the original keyboard trace",
                   evidence=[KEYBOARD+"#/W-PATH"])
    current.pop("observed")
    contract["conditions"][PATH] = {"requirement":"W-PATH","state":row["state"],
                                    "method":"reviewed_evidence","criterion":criterion}
    write(root/"plan.json",plan)
    write(root/OBS,receipt)
    approval["frozen_plan"]["sha256"] = digest(root/"plan.json")
    approval["captures"][OBS] = digest(root/OBS)
    write(release/APPROVAL,approval)
    write(release/"quality.json",contract)
    control = formal(skill,release)
    assert control["exit_code"] == 0, control
    other = archive/"reviewed_wrong_run/release"
    shutil.copytree(release,other,ignore=shutil.ignore_patterns("verified"))
    receipt["conditions"][PATH]["run_id"] = condition(approval,KEY)["run_binding"]["run_id"]
    write(other/"submission"/OBS,receipt)
    approval["captures"][OBS] = digest(other/"submission"/OBS)
    write(other/APPROVAL,approval)
    blocked = formal(skill,other)
    assert blocked["exit_code"] != 0 and PATH+"/run_binding" in blocked["stderr"],blocked
    return {"approved_review":control,"wrong_review_identity":blocked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(),args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REV
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True)
    results = {}
    for case in CASES:
        results[case] = {}
        for variant,(key,diagnostic) in VARIANTS.items():
            release = make_case(archive,case,variant)
            inspected = official(skill,release,"--record-only")
            assert inspected["exit_code"] == int(variant == "missing_original"), (case,variant,inspected)
            result = formal(skill,release)
            assert result["exit_code"] == int(variant != "control"), (case,variant,result)
            if diagnostic:
                assert diagnostic in result["stderr"], (case,variant,result)
                if variant == "missing_original":
                    assert RUN+"#/W-KEY" in result["stderr"], (case,variant,result)
                elif key:
                    assert key+"/run_binding" in result["stderr"], (case,variant,result)
            record = {"affected_condition":key,"record_only":inspected,"formal_gate":result}
            if variant != "control":
                record["restoration"] = restore(skill,archive,case,variant,release)
            if variant == "old_approval":
                approval = release/APPROVAL
                scope = official(skill,release,"--release-approval",str(approval),
                                 "--release-approval-sha256",digest(approval))
                assert scope["exit_code"] == 0, scope
                record["scope_only"] = scope
            results[case][variant] = record
            write(archive/case/variant/"result.json",record)
    extra = reviewed_control(skill,archive)
    write(archive/"results.json",{"skill":REV,"cases":results,"reviewed_evidence":extra,"native_calls":0})


if __name__ == "__main__":
    main()
