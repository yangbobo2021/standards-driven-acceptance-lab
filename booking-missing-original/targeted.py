"""Retest exactly the condition whose authorized original is unavailable."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(LAB/"booking-repair-handoff"))
from close_cases import SCOPE, TEST_CHROME, HISTORY, approval_then_freeze, cli, preflight, package

spec = importlib.util.spec_from_file_location("previous_binding", LAB/"booking-release-binding/replay.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
APPROVAL, OBS, RUN, KEYBOARD, FILE, REV = base.APPROVAL, base.OBS, base.RUN, base.KEYBOARD, base.FILE, base.REV
KEY, PATH = base.KEY, base.PATH
read, write, digest, copy, formal, condition = base.read, base.write, base.digest, base.copy, base.formal, base.condition
PRIOR = LAB/"booking-release-binding/runs"
CASES = {"B63":KEY,"C29":PATH}
PAGES = ["slot","details","confirm","done","done"]
FOCUS = ["action"]*4


def stage(archive, case, missing):
    previous = PRIOR/case/"control/release"
    control = archive/"controls"/case/"release"
    shutil.copytree(previous,control,ignore=shutil.ignore_patterns("verified"))
    area = archive/case
    pending = area/"pending"/"release"
    omitted = {Path(RUN).name,Path(FILE).name} if missing == KEY else {Path(KEYBOARD).name}
    shutil.copytree(previous,pending,ignore=shutil.ignore_patterns("verified",*omitted))
    vault = area/"available-archive"
    if missing == KEY:
        old = LAB/"booking-repair-handoff/runs"/case/"historical-run/submission"
        copy(old/RUN,vault/"earlier-run.json")
        copy(old/FILE,vault/FILE)
        always = {RUN, FILE}
    else:
        donor = LAB/"booking-identity-regression/runs/donors/other_browser/submission/evidence/keyboard.json"
        copy(donor,vault/"alternate-browser.json")
        always = {KEYBOARD}
    assert all(not (pending/"submission"/name).exists() for name in always)
    write(area/"availability-policy.json", {"search_roots":["pending/release/submission","available-archive"],
                                           "excluded":"independent fixture repository and separate control directory",
                                           "withheld":sorted(always)})
    return area,control,pending


def find_originals(area, pending):
    approved = read(pending/APPROVAL)
    files = []
    for name in read(area/"availability-policy.json")["search_roots"]:
        files.extend(path for path in (area/name).rglob("*") if path.is_file())
    hashes = {digest(path):str(path.relative_to(area)) for path in sorted(files)}
    found = {}
    for key in (KEY,PATH):
        binding = condition(approved,key)["run_binding"]
        ref = binding["original"].split("#")[0]
        pin = approved["captures"][ref]
        found[key] = {"required_run":binding["run_id"],"required_original_sha256":pin,
                      "matched_file":hashes.get(pin)}
    alternatives = {}
    for file in sorted((area/"available-archive").glob("*.json")):
        receipt = read(file)
        alternatives[file.name] = {"sha256":digest(file),"browser":receipt["observed"]["browser"],
                                   "candidate":receipt["candidate"],"environment":receipt["environment"],
                                   "observed_runs":{req:receipt[req]["run_id"] for req in ("W-KEY","W-PATH") if req in receipt}}
    retained_receipt = pending/"submission"/RUN
    if retained_receipt.exists():
        retained = read(retained_receipt)
        alternatives["retained-download-run"] = {"observed_keyboard_frames":len(retained["observed"]["trace"])-1,
            "approved_action_conditions":sorted(retained["action"]["assertion"]["conditions"])}
    result = {"files_examined":len(files),"condition_originals":found,
              "alternatives":alternatives,"new_browser_invocations":0}
    write(area/"lookup.json",result)
    return [key for key,evidence in found.items() if evidence["matched_file"] is None]


def gate_for_staged(skill, root, permit=None):
    approval = [] if permit is None else [
        "--execution-approval",permit,"--execution-approval-sha256",digest(permit)]
    return cli(skill,"validate_execution_gate.py",root,"instruction.json","--candidate",SCOPE["candidate"],
               "--candidate-file",staged_candidate(root),"--environment",SCOPE["environment"],*approval)


def prepare(skill, area, pending, missing):
    target = area/"new-execution"
    root = target/"submission"
    approval = read(pending/APPROVAL)
    release_plan = read(pending/"submission/plan.json")
    frozen_condition = release_plan["conditions"][missing]
    contract = read(pending/"quality.json")["conditions"][missing]
    if missing == KEY:
        assert frozen_condition["expected"] == {key:contract[key] for key in ("filename","sha256")}
    else:
        assert frozen_condition["expected"] == contract["pointers"]
    assert frozen_condition["observation"]["method"] == contract["method"]
    assert approval["scope"]["candidate"] == SCOPE["candidate"]
    assert approval["scope"]["environment"] == SCOPE["environment"]
    tool = "browser_download" if missing == KEY else "keyboard"
    action = {"tool":tool,"parameters":{"profile":"target","steps":4},
              "destination":RUN if missing == KEY else "evidence/keyboard.json",
              "assertion":{"conditions":{missing:frozen_condition}}}
    write(root/"instruction.json",{"schema_version":1,"kind":"formal_retest","scope":SCOPE,"action":action})
    write(root/"draft-plan.json",{"conditions":{missing:frozen_condition}})
    checked = preflight(skill,root)
    assert checked["exit"] == 0,checked
    before = gate_for_staged(skill,root)
    assert before["exit"] != 0 and "--execution-approval" in before["stderr"]
    assert not (root/action["destination"]).exists()
    permit = approval_then_freeze(target,root)
    after = gate_for_staged(skill,root,permit)
    assert after["exit"] == 0,after
    write(target/"gates.json",{"preflight":checked,"before_approval":before,"allowed":after,"calls_before_approval":0})
    return root,permit,after


def execute(skill, archive, case, root, permit, staged, missing):
    gate = staged["output"]["execution_gate"]
    action = staged["output"]["request"]["action"]
    assert list(action["assertion"]["conditions"]) == [missing]
    params = action["parameters"]
    start = time.time_ns()
    assert gate["checked_at_ns"] <= start < gate["expires_at_ns"]
    candidate = staged_candidate(root)
    assert digest(candidate) == gate["scope"]["candidate"]
    downloads = root/"downloads"
    capture_mode = ["observe-download",str(downloads)] if action["tool"] == "browser_download" else ["isolate-download"]
    try:
        observed = json.loads(subprocess.check_output(
            ["node",str(HISTORY/"probe.mjs"),str(TEST_CHROME),str(candidate),params["profile"],
             str(params["steps"]),*capture_mode],cwd=root,text=True,timeout=30))
    except subprocess.TimeoutExpired as error:
        write(root.parent/"failure.json",{"condition":missing,"outcome":"browser_timeout",
                                           "seconds":error.timeout,"valid_receipt":False,"native_calls":1})
        raise
    trace = observed["trace"]
    pages = [trace[0]["step"],*[entry["after"]["step"] for entry in trace[1:]]]
    focus = [entry["before"]["focus"] for entry in trace[1:]]
    assert observed["browser"] == "Chrome/149.0.7827.55" and observed["profile"] == "target"
    assert all(entry["keys"] == ["Tab","Space"] for entry in trace[1:])
    expected = action["assertion"]["conditions"][missing]
    req = expected["requirement"]
    run_id = f"{case}-targeted-{req}-{start}"
    source = {"id":missing,"requirement":req,"state":expected["state"],**SCOPE,"run_id":run_id,
              "source":expected["observation"]["source"]}
    receipt_fields = {}
    if req == "W-KEY":
        actual = downloads/"receipt.txt"
        assert trace[-1]["before"]["step"] == "done" and trace[-1]["after"]["receipt"] is True
        assert list(downloads.iterdir()) == [actual]
        raw_value = {"filename":actual.name,"sha256":digest(actual)}
        assert raw_value == expected["expected"]
        source["artifact"] = FILE
        receipt_fields["artifact"] = {"file":FILE,**raw_value}
    else:
        source["data"] = {"pages":pages,"focus_before":focus}
        assert {"/pages":pages,"/focus_before":focus} == expected["expected"]
        assert "downloaded" not in observed and not downloads.exists()
    receipt = root/action["destination"]
    write(receipt,{**SCOPE,"started_at_ns":start,"action":action,"execution_gate":gate,"observed":observed,
                   **receipt_fields,req:source})
    verified = package(skill,archive,root,permit,digest(permit),receipt)
    write(root.parent/"execution.json",{"native_calls":1,"tested_condition":missing,
                                         "browser_candidate":str(candidate.relative_to(archive)),
                                         "browser_candidate_sha256":digest(candidate),
                                         "run_id":run_id,"receipt":verified["execution_review_script"]})
    return receipt,source


def staged_candidate(root):
    return root.parents[1]/"pending/release/staged/booking.html"


def integrate(area, pending, root, permit, missing, receipt=None, observation=None, *, label="targeted"):
    phase = "final" if receipt else "waiting-for-original"
    release = area/phase/"release"
    shutil.copytree(pending,release,ignore=shutil.ignore_patterns("verified"))
    submission = release/"submission"
    records = f"execution/{label}"
    auth = f"run-approvals/{label}.json"
    for name in ("frozen-plan.json","instruction.json"):
        copy(root/name,submission/records/name)
    copy(permit,release/auth)

    approved = read(release/APPROVAL)
    bound = condition(approved,missing)["run_binding"]
    source_name = bound["original"].split("#")[0]
    bound.update(instruction=f"{records}/instruction.json",execution_approval={"file":auth,"sha256":digest(permit)})
    bound.pop("legacy_assertion_fields",None)
    if receipt:
        copy(receipt,submission/source_name)
        approved["captures"][source_name] = digest(submission/source_name)
        if missing == KEY:
            copy(root/FILE,submission/FILE)
            approved["captures"][FILE] = digest(submission/FILE)
        observations = read(submission/OBS)
        observations["conditions"][missing].update(run_id=observation["run_id"],run=observation["run_id"])
        write(submission/OBS,observations)
        approved["captures"][OBS] = digest(submission/OBS)
        previous = bound["run_id"]
        bound["run_id"] = observation["run_id"]
        approved["runs"] = [observation["run_id"] if run == previous else run for run in approved["runs"]]
    write(release/APPROVAL,approved)
    return release


def exercise(skill, archive, case, missing, area, control, pending):
    accepted = formal(skill,control)
    blocked = formal(skill,pending)
    assert accepted["exit_code"] == 0 and blocked["exit_code"] != 0 and not blocked["snapshot_created"]
    sought = find_originals(area,pending)
    assert sought == [missing]
    root,permit,allowed = prepare(skill,area,pending,missing)
    # This output deliberately predates creation of the new run receipt.
    waiting = formal(skill,integrate(area,pending,root,permit,missing))
    assert waiting["exit_code"] != 0 and not waiting["snapshot_created"]
    receipt,observation = execute(skill,archive,case,root,permit,allowed,missing)
    final = integrate(area,pending,root,permit,missing,receipt,observation)
    released = formal(skill,final)
    assert released["exit_code"] == 0 and released["snapshot_created"],released

    other = PATH if missing == KEY else KEY
    approved = read(final/APPROVAL)
    old = read(pending/APPROVAL)
    preserved = condition(approved,other)["run_binding"]
    assert preserved == condition(old,other)["run_binding"]
    for name in (preserved["original"].split("#")[0],preserved["instruction"],
                 str(Path(preserved["instruction"]).with_name("frozen-plan.json")), "plan.json"):
        assert digest(final/"submission"/name) == digest(pending/"submission"/name)
    file = preserved["execution_approval"]["file"]
    assert digest(final/file) == digest(pending/file) == preserved["execution_approval"]["sha256"]
    assert read(final/"submission"/OBS)["conditions"][other] == read(pending/"submission"/OBS)["conditions"][other]
    if other == KEY:
        assert digest(final/"submission"/FILE) == digest(pending/"submission"/FILE)
    result = {"condition_retested":missing,"condition_reused":other,"new_run":observation["run_id"],
              "reused_run":preserved["run_id"],"native_calls":1,"baseline_control":accepted,
              "before_retest":blocked,"approved_but_no_original":waiting,"after_retest":released}
    write(area/"result.json",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--resume",action="store_true",help="keep completed cases and archive failed attempts before retrying")
    args = parser.parse_args()
    skill, archive = args.skill.resolve(),args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REV
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True,exist_ok=args.resume)
    results = {}
    isolated = {}
    for case, missing in CASES.items():
        case_dir = archive/case
        if (case_dir/"result.json").exists():
            assert args.resume
            results[case] = read(case_dir/"result.json")
            continue
        if case_dir.exists():
            assert args.resume and not (case_dir/"new-execution/execution.json").exists()
            attempts = archive/"attempts"/case
            attempts.mkdir(parents=True,exist_ok=True)
            failed = attempts/str(len(list(attempts.iterdir()))+1)
            failed.mkdir()
            shutil.move(case_dir,failed/"case")
            control = archive/"controls"/case
            if control.exists():
                shutil.move(control,failed/"control")
        isolated[case] = stage(archive,case,missing)
    with ThreadPoolExecutor() as pool:
        jobs = {case:pool.submit(exercise,skill,archive,case,CASES[case],*parts)
                for case,parts in isolated.items()}
        results.update({case:job.result() for case,job in jobs.items()})
    write(archive/"results.json",{"skill":REV,"cases":results})


if __name__ == "__main__":
    main()
