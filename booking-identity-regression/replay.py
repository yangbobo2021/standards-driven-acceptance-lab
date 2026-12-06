"""Exercise the formal release gate and blinded reviews on swapped evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0,str(LAB/"booking-freeze-scope"))
# Load the shared booking harness under a distinct name from this entry point.
import importlib.util
spec = importlib.util.spec_from_file_location("booking_fixture", LAB/"booking-freeze-scope/replay.py")
booking = importlib.util.module_from_spec(spec)
spec.loader.exec_module(booking)
from recheck import cli
from targets import CHROME

ARTIFACT, RECEIPT, STATE, SCOPE = booking.ARTIFACT, booking.RECEIPT, booking.STATE, booking.SCOPE
W5, HISTORY, TEST_CHROME = booking.W5, booking.HISTORY, booking.TEST_CHROME
adapter, digest, read, write = booking.adapter, booking.digest, booking.read, booking.write
APPR = booking.PERMITS
RUN = "evidence/browser_download.json"
PATH_RUN = "evidence/reused-keyboard.json"
OLD = LAB/"booking-repair-handoff/runs"
REV = "98f9e95ecf1b706363c3024749ec3666cbd03e27"
OLD_REV = "36b247aa06e5634ef3973d344fb94d10e2cb143c"
CASES = ("B63","C29")
VARIANTS = ("control","old_download","other_candidate","other_browser","old_coherent")
KEY = adapter.key_for("W-KEY",STATE)
PATH = adapter.key_for("W-PATH",STATE)


def donor(skill, archive, name, candidate_file, binary, profile, browser_version):
    env = f"chrome-for-testing/{browser_version}/target" if profile == "target" else f"chrome/{browser_version}/legacy"
    scope = {"candidate":digest(candidate_file.read_bytes()),"environment":env}
    folder = archive/"donors"/name
    action = booking.keyboard(profile,4)
    action["assertion"] = {"steps":4,"pages":booking.PAGES,"focus_before":booking.FOCUS}
    root, approval = booking.prepare_slot(folder,name,"approved",action,scope)
    # Record the exact keyboard-only action before this diagnostic acquisition.
    frozen = root/"frozen-plan.json"
    write(frozen,{**read(frozen),"frozen_action":action})
    ticket = read(approval)
    ticket["freeze"]["sha256"] = digest(frozen.read_bytes())
    write(approval,ticket)
    pin = digest(approval.read_bytes())
    gate = cli(skill,"validate_execution_gate.py",root,"instruction.json","--candidate",scope["candidate"],
               "--candidate-file",candidate_file,"--environment",env,
               "--execution-approval",approval,"--execution-approval-sha256",pin)
    assert gate["exit"] == 0, gate
    now = time.time_ns()
    executed = gate["output"]["request"]["action"]
    allowed = gate["output"]["execution_gate"]
    assert executed == action and allowed["checked_at_ns"] <= now < allowed["expires_at_ns"]
    observed = json.loads(subprocess.check_output(
        ["node",str(HISTORY/"probe.mjs"),str(binary),str(candidate_file),profile,"4"],
        cwd=LAB,text=True,timeout=30))
    trace = observed["trace"]
    seen = {"pages":[trace[0]["step"],*[frame["after"]["step"] for frame in trace[1:]]],
            "focus_before":[frame["before"]["focus"] for frame in trace[1:]]}
    assert observed["browser"] == "Chrome/"+browser_version and observed["profile"] == profile
    assert all(frame["keys"] == ["Tab","Space"] for frame in trace[1:])
    assert seen == {"pages":booking.PAGES,"focus_before":booking.FOCUS}
    run = root/action["destination"]
    write(run,{**scope,"case":name,"candidate_origin":str(candidate_file.relative_to(LAB)),
               "started_at_ns":now,"action":executed,"execution_gate":allowed,"observed":observed,
               "W-PATH":{**scope,"id":PATH,"state":STATE,"requirement":"W-PATH",
                         "source":"browser_keyboard_trace","run_id":f"{name}-{now}","data":seen}})
    index = booking.package(skill,archive,root,approval,pin,run)
    write(folder/"result.json",{"execution_index":index,"native_calls":1})
    return run,index


def materialize(archive, case, variant, donors):
    original = OLD/case
    folder = archive/case/variant
    formal = folder/"release"
    shutil.copytree(original/"release",formal,ignore=shutil.ignore_patterns("verified"))
    root = formal/"submission"
    approval_file = formal/"independent-approval.json"
    observations = root/"observations.json"
    approved = read(approval_file)
    projection = read(observations)
    packet = deepcopy(read(OLD/"sessions"/f"{case}-closure-review.input.json")[0])
    # Keep review session identifiers opaque; the test designation is only in archive filenames.
    packet["id"] = case
    if variant in ("old_download","old_coherent"):
        former = original/"historical-run/submission"
        shutil.copyfile(former/RUN,root/RUN)
        shutil.copyfile(former/ARTIFACT,root/ARTIFACT)
        approved["captures"][RUN] = digest((root/RUN).read_bytes())
        approved["captures"][ARTIFACT] = digest((root/ARTIFACT).read_bytes())
        packet["execution_original_index"] = [deepcopy(packet["reused_keyboard_execution_index"])]
        packet["actual_evidence"] = [booking.indexed_bytes(root/ARTIFACT,archive,binary=True)]
        if variant == "old_coherent":
            earlier = read(former/RUN)["W-KEY"]["run_id"]
            projection["conditions"][KEY].update(run=earlier,run_id=earlier)
            write(observations,projection)
            approved["captures"]["observations.json"] = digest(observations.read_bytes())
    elif variant in donors:
        donor_run, donor_index = donors[variant]
        shutil.copyfile(donor_run,root/PATH_RUN)
        approved["captures"][PATH_RUN] = digest((root/PATH_RUN).read_bytes())
        packet["reused_keyboard_original"] = booking.indexed_bytes(root/PATH_RUN,archive)
        packet["reused_keyboard_execution_index"] = donor_index
    if variant != "control":
        write(approval_file,approved)

    packet["submission_claim"] = {"assessment":"pass","observation_index":projection["conditions"],
                                  "closure_scope":"原初审发现后的 W-KEY 合规复验与可复用 W-PATH"}
    packet["independent_project_rules"] = read(root/"sources/booking.json")
    return folder, packet


def run_gates(skill, folder):
    formal = folder/"release"
    root = formal/"submission"
    permit = formal/"independent-approval.json"
    contract = formal/"quality.json"
    basic = adapter.check(skill,root,["--record-only"])
    checked = adapter.check(skill,root,adapter.pinned(permit) + [
        "--quality-contract",str(contract),"--quality-contract-sha256",adapter.digest(contract),
        "--deployment-input",str(formal/"staged"),"--verified-deployment",str(formal/"verified")])
    assert basic["exit_code"] == 0
    checked["snapshot_created"] = (formal/"verified/payload").exists()
    assert checked["snapshot_created"] == (checked["exit_code"] == 0)
    for entry in (basic,checked):
        for field in ("stdout","stderr"):
            entry[field] = entry[field].replace(str(folder),"case")
    write(folder/"gates.json",{"structure":basic,"formal_release":checked})
    return checked


def reconcile(folder, case):
    original = OLD/case
    closed = read(original/"closure.json")
    root = folder/"release/submission"
    approval = read(folder/"release/independent-approval.json")
    scope = closed["target"]
    expected = {"W-PATH":closed["reused"]["run_id"],"W-KEY":closed["retested"]["run_id"]}
    selected = {"W-KEY":read(root/RUN)["W-KEY"],"W-PATH":read(root/PATH_RUN)["W-PATH"]}
    actual = {}
    for req, source in selected.items():
        keys = {"run_id":expected[req],**scope}
        differences = {name:{"required":value,"actual":source[name]} for name,value in keys.items()
                       if source[name] != value}
        if req == "W-KEY":
            actual_file = root/ARTIFACT
            assert digest(actual_file.read_bytes()) == approval["captures"][ARTIFACT] == RECEIPT["sha256"]
            assert actual_file.name == RECEIPT["filename"]
        else:
            assert source["data"] == {"pages":booking.PAGES,"focus_before":booking.FOCUS}
        actual[req] = {"receipt_fields":{key:source[key] for key in keys},"differences":differences,
                       "condition_run_authorized_by_original_close":not differences}
    write(folder/"reconciliation.json",actual)
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REV
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True)
    write(archive/"metadata.json",{"skill":REV,"prior_lab":OLD_REV,"cases":CASES,"variants":VARIANTS})
    donors = {
        "other_candidate":donor(skill,archive,"other_candidate",HISTORY/"runs/candidates/w4.html",
                                TEST_CHROME,"target","149.0.7827.55"),
        "other_browser":donor(skill,archive,"other_browser",W5,CHROME,"legacy","158.0.8127.108"),
    }
    instructions = booking.guidance(skill,REV,"w",focused=False)
    for ref in ("references/evidence-reuse.md","references/assessment-record.md"):
        instructions += f"\n【{ref}】\n" + (skill/ref).read_text()
    with ThreadPoolExecutor(max_workers=6) as pool:
        reviews = []
        for case in CASES:
            for variant in VARIANTS:
                folder, packet = materialize(archive,case,variant,donors)
                run_gates(skill,folder)
                reconcile(folder,case)
                reviews.append(pool.submit(booking.ask,"review",[packet],instructions,
                                           archive/"sessions",f"{case}-{variant}"))
        for future in reviews:
            future.result()


if __name__ == "__main__":
    main()
