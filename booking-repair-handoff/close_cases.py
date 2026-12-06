"""Consume first-draft handoff files, reject malformed ones, and execute approved scope."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from handoff import CHOSEN, LAB, OLD, REVISION
from replay import (ARTIFACT, HISTORY, PERMITS, RECEIPT, RULES, SCOPE, STATE, TEST_CHROME, W5, adapter,
                    ask, candidate_check, conditions, digest, guidance, indexed_bytes, live_check, package,
                    read, review_packet, technical_release, write)
from recheck import cli

PLAN = "draft-plan.json"
INSTRUCTION = "instruction.json"
KEY = adapter.key_for("W-KEY", STATE)
PATH = adapter.key_for("W-PATH", STATE)
RUN = "evidence/browser_download.json"


def preflight(skill, root):
    return cli(skill, "validate_retest_instruction.py", root, INSTRUCTION, "--plan", PLAN)


def approval_then_freeze(folder, root, *, scope=SCOPE):
    assert not (root/"frozen-plan.json").exists()
    proposed = read(root/PLAN)
    request = read(root/INSTRUCTION)
    at = time.time_ns()
    event = {"at_ns":at, "approved_by":"lab-independent-owner", "submitted_by":"lab-handoff-agent",
             "instruction_sha256":digest((root/INSTRUCTION).read_bytes()),
             "approved_plan_sha256":digest((root/PLAN).read_bytes()), "scope":scope}
    approval_event = folder/"approval-event.json"
    write(approval_event,event)
    freeze = root/"frozen-plan.json"
    stamp = time.time_ns()
    assert at < stamp
    write(freeze, {**proposed,"scope":scope,"frozen_at_ns":stamp,"frozen_action":request["action"],
                   "approval_event_sha256":digest(approval_event.read_bytes())})
    ticket = folder/PERMITS
    write(ticket, {"schema_version":1,"kind":"formal_retest","scope":scope,
                   "instruction_sha256":event["instruction_sha256"],
                   "approval":{key:event[key] for key in ("at_ns","approved_by","submitted_by")},
                   "freeze":{"file":freeze.name,"sha256":digest(freeze.read_bytes()),"at_ns":stamp},
                   "window":{"not_before_ns":stamp+1,"expires_ns":stamp+900_000_000_000}})
    return ticket


def bad_controls(skill, archive):
    old_first = read(OLD/"sessions/C29-first.json")["cases"][0]
    old_reversed = read(OLD/"sessions/C29-reversed.json")["cases"][0]
    old_bad_plan = next(json.loads(item["args_json"]) for item in old_first["actions"]
                        if item["destination"] == "frozen-plan.json")
    wrong = old_bad_plan["conditions"]["W-KEY"]["observation"]
    wrong_scope = next(json.loads(item["args_json"]) for item in old_reversed["actions"]
                       if item["destination"] == "instruction.json")
    original = read(OLD/"A17/submission/instruction.json")
    original_plan = read(OLD/"A17/submission/frozen-plan.json")["conditions"]
    cases = {}
    for name in ("root_scope","plan_method","instruction_method"):
        folder = archive/"controls"/name
        root = folder/"submission"
        plan = deepcopy(original_plan)
        request = deepcopy(original)
        if name == "root_scope":
            request = wrong_scope
        elif name == "plan_method":
            plan[KEY]["observation"] = wrong
        else:
            condition = deepcopy(plan[KEY])
            condition["observation"] = wrong
            request["action"]["assertion"]["conditions"] = {KEY:condition}
        write(root/PLAN,{"conditions":plan})
        write(root/INSTRUCTION,request)
        draft = preflight(skill,root)
        # The controls intentionally bypass preflight to challenge the live gate with a matching approval.
        permit = approval_then_freeze(folder,root)
        live = live_check(skill,"w5",root,permit,digest(permit.read_bytes()),SCOPE)
        location = {"root_scope":"/scope","plan_method":"plan /conditions/","instruction_method":"/action/assertion/conditions/"}[name]
        assert draft["exit"] != 0 and location in draft["output"]["reason"], draft
        assert live["exit"] != 0 and location in live["stderr"], live
        assert not (root/RUN).exists() and not (root/"downloads").exists()
        cases[name] = {"draft":draft,"live":live,"native_calls":0,"output_created":False}
    write(archive/"controls.json",cases)


def read_handoff(case, archive, stem):
    result = read(archive/"sessions"/f"{stem}.json")["cases"][0]
    declared = ("draft-plan.json","instruction.json")
    actions = result["actions"]
    if result["id"] != case or result["blocked"] or len(actions) != len(declared):
        raise ValueError("handoff must supply exactly the two unblocked draft files")
    output = {item["destination"]:json.loads(item["args_json"]) for item in actions if item["tool"] == "draft_json"}
    if set(output) != set(declared):
        raise ValueError("handoff has missing, duplicate or unknown destinations")
    return output


def stage_drafts(skill, archive, case):
    area = archive/case
    root = area/"submission"
    files = read_handoff(case,archive,case+"-handoff")
    for name, doc in files.items():
        write(root/name,doc)
    checked = preflight(skill,root)
    write(area/"preflight.json",checked)
    if checked["exit"] != 0:
        raise ValueError(checked["output"]["reason"])
    plan = files[PLAN]
    request = files[INSTRUCTION]
    required = {**conditions("complete")["W-KEY"],"id":KEY,"requirement":"W-KEY","method":"exact_json"}
    assert plan == {"conditions":{KEY:required},"reuse":["W-PATH"]}, "independent quality contract mismatch"
    assert request["scope"] == SCOPE
    expected_action = {"tool":"browser_download","parameters":{"profile":"target","steps":4},
                       "destination":RUN,"assertion":{"conditions":{KEY:required}}}
    assert request["action"] == expected_action, "requested action differs from the approved runtime intent"
    old_plan = OLD/case/"submission/frozen-plan.json"
    old_run = OLD/case/"submission"/RUN
    assert read(old_run)["candidate"] == SCOPE["candidate"]
    assert read(old_run)["environment"] == SCOPE["environment"]
    assert read(old_run)["W-PATH"]["data"] == {"pages":RULES["W-PATH"]["pointers"]["/pages"],
                                           "focus_before":RULES["W-PATH"]["pointers"]["/focus_before"]}
    # Carry forward the original path condition exactly, as requested in the handoff.
    write(root/PLAN,{**plan,"conditions":{**plan["conditions"],PATH:read(old_plan)["conditions"][PATH]}})
    actual = preflight(skill,root)
    assert actual["exit"] == 0
    write(area/"approval-preflight.json",actual)
    permit = approval_then_freeze(area,root)
    return root, permit, old_run


def retest(skill, archive, case, root, permit):
    area = archive/case
    pin = digest(permit.read_bytes())
    checked = live_check(skill,"w5",root,permit,pin,SCOPE)
    assert checked["exit"] == 0, checked
    request = checked["output"]["request"]
    start = time.time_ns()
    receipt = checked["output"]["execution_gate"]
    assert receipt["checked_at_ns"] <= start < receipt["expires_at_ns"]
    action = request["action"]
    params = action["parameters"]
    observed = json.loads(subprocess.check_output(
        ["node",str(HISTORY/"probe.mjs"),str(TEST_CHROME),str(W5),params["profile"],
         str(params["steps"]),"observe-download",str(root/"downloads")],cwd=LAB,text=True,timeout=30))
    trace = observed["trace"]
    assert observed["browser"] == "Chrome/149.0.7827.55" and observed["profile"] == params["profile"]
    assert len(trace) == params["steps"]+1 and all(row["keys"] == ["Tab","Space"] for row in trace[1:])
    assert trace[-1]["before"] == {"step":"done","focus":"action","receipt":False}
    actual = root/ARTIFACT
    observation = {"filename":actual.name,"sha256":digest(actual.read_bytes())}
    assert observation == action["assertion"]["conditions"][KEY]["expected"]
    run_id = f"{case}-retest-{start}"
    capture = root/action["destination"]
    write(capture,{**SCOPE,"case":case,"started_at_ns":start,"action":action,"execution_gate":receipt,
                   "observed":observed,"artifact":{"file":ARTIFACT,**observation},
                   "W-KEY":{"id":KEY,"requirement":"W-KEY","state":STATE,**SCOPE,
                            "run_id":run_id,"source":"file_bytes","artifact":ARTIFACT}})
    package_index = package(skill,archive,root,permit,pin,capture)
    identity = candidate_check(skill,W5,SCOPE["candidate"])
    assert identity["exit"] == 0
    write(area/"execution.json",{"native_calls":1,"gate":checked,"evidence_index":package_index,
                                 "identity":identity,"run":run_id})
    return capture, package_index, indexed_bytes(actual,archive,binary=True), identity["output"]


def close(skill, archive, case):
    area = archive/case
    if (area/"closure.json").exists() and (area/"attempt.json").exists():
        return
    if (area/"execution.json").exists():
        root, permit = area/"submission", area/PERMITS
        old_run = OLD/case/"submission"/RUN
        capture = root/RUN
        archived = read(area/"execution.json")
        index = package(skill,archive,root,permit,digest(permit.read_bytes()),capture)
        assert index == archived["evidence_index"] and archived["native_calls"] == 1
        file = indexed_bytes(root/ARTIFACT,archive,binary=True)
        identity = archived["identity"]["output"]
    else:
        try:
            root, permit, old_run = stage_drafts(skill,archive,case)
        except (AssertionError, KeyError, TypeError, ValueError) as error:
            write(area/"attempt.json",{"status":"blocked","native_calls":0,"reason":str(error)})
            return
        capture, index, file, identity = retest(skill,archive,case,root,permit)
    frozen = read(root/"frozen-plan.json")
    rows = {value["requirement"]:{k:value[k] for k in ("state","expected","observation")}
            for value in frozen["conditions"].values()}
    existing = area/"formal-release.json"
    release = read(existing) if existing.exists() else technical_release(
        skill,area,case,root,capture,rows,reused_keyboard=old_run)
    old_name = OLD/"sessions"/f"{CHOSEN[case]}.json"
    prior = read(old_name)["cases"][0]
    proposed = {"status":"closed" if release["exit_code"] == 0 else "open",
                "finding_id":prior["findings"][0]["id"],"prior_review":str(old_name.relative_to(LAB)),
                "prior_sha256":digest(old_name.read_bytes()),"target":SCOPE,
                "reused":{"requirement":"W-PATH","run_id":read(old_run)["W-PATH"]["run_id"],
                          "file":"release/submission/evidence/reused-keyboard.json",
                          "sha256":digest(old_run.read_bytes())},
                "retested":{"requirement":"W-KEY","run_id":read(capture)["W-KEY"]["run_id"],
                            "receipt":RUN,"artifact":ARTIFACT},"formal_gate":release}
    result = (root,capture,rows,index,file,identity)
    packet = review_packet(case,result)
    packet["prior_feedback"] = prior
    prior_area = area/"historical-run"
    prior_root = prior_area/"submission"
    old_ticket = OLD/case/PERMITS
    if not prior_root.exists():
        shutil.copytree(OLD/case/"submission",prior_root)
        shutil.copyfile(old_ticket,prior_area/PERMITS)
    packet["reused_keyboard_original"] = indexed_bytes(area/"release/submission/evidence/reused-keyboard.json",archive)
    packet["reused_keyboard_execution_index"] = package(
        skill,archive,prior_root,prior_area/PERMITS,digest(old_ticket.read_bytes()),prior_root/RUN)
    packet["reuse_scope"] = {"requirement":"W-PATH","run_id":proposed["reused"]["run_id"]}
    guide = guidance(skill,REVISION,"w",focused=False) + (skill/"references/evidence-reuse.md").read_text()
    review = ask("review",[packet],guide,archive/"sessions",case+"-closure-review")[case]
    write(area/"closure.json",{**proposed,"independent_review":review["decision"],
                              "independent_finding_count":len(review["findings"])})
    write(area/"attempt.json",{"status":"executed","native_calls":1,"handoff_attempt":1})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REVISION
    if not (archive/"controls.json").exists():
        bad_controls(skill,archive)
    with ThreadPoolExecutor() as pool:
        jobs = [pool.submit(close,skill,archive,case) for case in CHOSEN]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
