"""Exercise the unmodified Skill on a refactored booking candidate."""
import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import time

from develop import HERE, LAB, ENVIRONMENT, digest, observe, path_values, read, write
sys.path.insert(0,str(LAB/"booking-repair-handoff"))
from close_cases import approval_then_freeze, cli, package, preflight

spec = importlib.util.spec_from_file_location("tdd_binding_fixture", LAB/"booking-release-binding/replay.py")
binding_fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(binding_fixture)
adapter_spec = importlib.util.spec_from_file_location("tdd_release_adapter", LAB/"omission-gate/skill-integration/recheck.py")
adapter = importlib.util.module_from_spec(adapter_spec)
adapter_spec.loader.exec_module(adapter)

REV = "30804100e4405764af04ea7205f37b15b32214f3"
APPROVAL, OBS = binding_fixture.APPROVAL,binding_fixture.OBS


def plan(requirements):
    keyboard = requirements["W-PATH"]
    expected = {"/pages":keyboard["pages"],"/focus_before":keyboard["focus_before"]}
    specs = [
        ("keyboard-ci","W-PATH",{"flow":"four-step keyboard booking"},expected,
         {"method":"raw_json_equal","source":"browser_keyboard_trace"},None)
    ]
    receipt = requirements["W-KEY"]
    for sample in receipt["samples"]:
        criteria = {"filename":receipt["filename"],"sha256":sha256(sample["text"].encode()).hexdigest()}
        specs.append((sample["case"],"W-KEY",{"booking":sample["booking"]},criteria,
                      {"method":"artifact_sha256","source":"file_bytes"},sample["booking"]))
    return {label:{"id":adapter.key_for(req,state),"requirement":req,"state":state,"method":"exact_json",
                   "expected":expectation,"observation":observing,"booking":booking}
            for label,req,state,expectation,observing,booking in specs}


def capture(skill, archive, candidate, label, specification):
    area = archive/"executions"/label
    root = area/"submission"
    scope = {"candidate":digest(candidate),"environment":ENVIRONMENT}
    rule = {field:value for field,value in specification.items() if field != "booking"}
    key = rule["id"]
    link = f"evidence/{label}.json"
    download = rule["requirement"] == "W-KEY"
    action = {"tool":"browser_download" if download else "keyboard",
              "parameters":{"profile":"target","steps":4,"booking":specification["booking"]},
              "destination":link,"assertion":{"conditions":{key:rule}}}
    write(root/"instruction.json",{"schema_version":1,"kind":"formal_retest","scope":scope,"action":action})
    write(root/"draft-plan.json",{"conditions":{key:rule}})
    drafted = preflight(skill,root)
    assert drafted["exit"] == 0,drafted
    options = [root,"instruction.json","--candidate",scope["candidate"],"--candidate-file",candidate,
               "--environment",scope["environment"]]
    denied = cli(skill,"validate_execution_gate.py",*options)
    assert denied["exit"] != 0 and not (root/link).exists(),denied
    approval = approval_then_freeze(area,root,scope=scope)
    allowed = cli(skill,"validate_execution_gate.py",*options,"--execution-approval",approval,
                  "--execution-approval-sha256",digest(approval))
    assert allowed["exit"] == 0,allowed
    permitted = allowed["output"]
    request = permitted["request"]["action"]
    assert request == action
    checked = permitted["execution_gate"]
    started = time.time_ns()
    assert checked["checked_at_ns"] <= started < checked["expires_at_ns"] and digest(candidate) == scope["candidate"]
    downloads = root/f"downloads/{label}" if download else None
    browser = observe(candidate,request["parameters"]["booking"],downloads)
    req = rule["requirement"]
    run_id = f"{label}-{started}"
    original = {**scope,"id":key,"requirement":req,"state":rule["state"],"run_id":run_id,
                "source":rule["observation"]["source"]}
    if download:
        filename = rule["expected"]["filename"]
        artifact = downloads/filename
        seen = {"filename":filename,"sha256":digest(artifact)}
        assert browser["trace"][-1]["after"]["receipt"] is True and list(downloads.iterdir()) == [artifact]
        original["artifact"] = str(artifact.relative_to(root))
    else:
        seen = path_values(browser)
        original["data"] = {"pages":seen["/pages"],"focus_before":seen["/focus_before"]}
        assert "downloaded" not in browser
    assert seen == rule["expected"]
    write(root/link,{**scope,"started_at_ns":started,"execution_gate":checked,"action":request,
                     "observed":browser,req:original})
    evidence = package(skill,archive,root,approval,digest(approval),root/link)
    result = {"run_id":run_id,"original":original,"value":seen,"receipt":link,
              "preflight":drafted,"unapproved":denied,"execution":evidence["execution_review_script"],
              "native_calls":1}
    write(area/"result.json",result)
    return result


def prepare_release(archive, location, candidate, requirements, matrix, captures):
    target = location/"submission"
    scope = {"candidate":digest(candidate),"environment":ENVIRONMENT}
    deploy = location/"staged/booking.html"
    deploy.parent.mkdir(parents=True)
    shutil.copyfile(candidate,deploy)
    inventory = {**scope,"entry_points":["booking.html"],"reachable_states":[x["state"] for x in matrix.values()]}
    basis = {req:{"scope":"required","source":[f"booking#/{req}"],"reason":"independent product requirement"}
             for req in ("W-PATH","W-KEY")}
    plan_rows = {req:[{k:rule[k] for k in ("state","expected","observation")}
                      for rule in matrix.values() if rule["requirement"] == req] for req in basis}
    receipts = [{**scope,"run":details["run_id"],"requirement":matrix[label]["requirement"],"state":matrix[label]["state"],
                 "observed":details["value"],"reported":"pass"} for label,details in captures.items()]
    args = {"id":"booking-tdd","project":"目标浏览器预约键盘流程及三个回执场景","inventory":inventory,
            "sources":{"booking":requirements},"baseline":basis,"plan":plan_rows,"receipts":receipts}
    independent = {"approval":"booking-tdd","source_sha256":{"booking":adapter.fixture_digest(requirements)},
                   "inventory_sha256":adapter.fixture_digest(inventory),
                   "receipts_sha256":adapter.fixture_digest(receipts),
                   "target":{"run":captures["keyboard-ci"]["run_id"]},
                   "source_units":{**{f"booking#/{req}":{"status":"mapped","requirements":[req]} for req in basis},
                                   "booking#/order":{"status":"context","reason":"project authorization timing"}},
                   "obligations":{req:{**basis[req],"coverage":"explicit_states","checks":plan_rows[req]} for req in basis}}
    decision_path, approval_path = adapter.adapt(target,args,independent)
    approved, record = read(approval_path),read(decision_path)
    for obj in (approved,record):
        obj["profile"] = "wcag-2.2"
        obj["scope"]["standard"] = "WCAG 2.2 SC 2.1.1 和项目回执判据"
    approved["schema_version"] = 2
    approved["runs"] = [item["run_id"] for item in captures.values()]
    approved["quality_evidence"] = {}
    reviewed = {check["requirement"]:check for check in record["checks"]}
    for label,item in captures.items():
        area = archive/"executions"/label
        req,key = matrix[label]["requirement"],matrix[label]["id"]
        receipt = item["receipt"]
        authority = f"run-approvals/{label}.json"
        instruction = f"execution/{label}/instruction.json"
        names = {receipt:receipt,"instruction.json":instruction,
                 "frozen-plan.json":f"execution/{label}/frozen-plan.json"}
        if req == "W-KEY":
            artifact = item["original"]["artifact"]
            names[artifact] = artifact
            reviewed[req]["evidence"].append(artifact)
        for old,new in names.items():
            file = target/new
            file.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(area/"submission"/old,file)
            if new == receipt or req == "W-KEY" and new == artifact:
                approved["captures"][new] = digest(file)
        (location/authority).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(area/"independent-execution-approval.json",location/authority)
        original = receipt+"#/"+req
        reviewed[req]["evidence"].append(original)
        approved["quality_evidence"][key] = original
        approved["obligations"][req]["conditions"][key]["run_binding"] = {
            "run_id":item["run_id"],"observation":f"{OBS}#/conditions/{key}","original":original,
            "instruction":instruction,"execution_approval":{"file":authority,"sha256":digest(location/authority)}}

    if len(captures) != len(matrix):
        record.update(decision="insufficient_evidence",release_eligibility="blocked")
        reviewed["W-KEY"].update(status="insufficient_evidence",reason="正式回执原件待采集",
                evidence_sufficiency={"status":"insufficient","covered":"当前只有正式键盘运行",
                                      "reasoning":"日常开发回执观察仍待正式采信","gaps":["缺少正式回执原件"]})
        record["findings"] = [{"id":"receipt-formal-gap","requirement":"W-KEY","kind":"insufficient_evidence",
            "category":"evidence_gap","location":"plan.json","basis":"sources/booking.json#/W-KEY",
            "observed":"正式回执取证尚未执行","impact":"该必验项无法正式关闭",
            "fix":"采集已批准回执样例的实际文件","evidence":["plan.json"]}]
    write(decision_path,record)
    write(approval_path,approved)
    conditions = {}
    for item in matrix.values():
        observation = item["observation"]
        rule = {k:item[k] for k in ("requirement","state")}
        rule["method"] = observation["method"]
        if item["requirement"] == "W-KEY":
            rule.update(item["expected"])
        else:
            rule.update(source=observation["source"],pointers=item["expected"])
        conditions[item["id"]] = rule
    write(location/"quality.json",{"schema_version":1,"profile":approved["profile"],"scope":approved["scope"],
             "contract_ref":"booking-tdd-fixed-requirements","conditions":conditions,
             "deployment":{"artifacts":{"booking.html":scope["candidate"]},"configurations":{}}})


def substituted(skill, archive, positive, stage, rule):
    folder = archive/"controls"/stage/"release"
    shutil.copytree(positive,folder,ignore=shutil.ignore_patterns("verified"))
    target = folder/"submission"
    approved = read(folder/APPROVAL)
    current = approved["obligations"]["W-KEY"]["conditions"][rule["id"]]["run_binding"]
    earlier = read(archive/stage/"browser.json")
    raw_path = current["original"].split("#")[0]
    file = target/"downloads/booking-527/receipt.txt"
    shutil.copyfile(archive/stage/"downloads/receipt.txt",file)
    # Carry the actual developer candidate and bytes, without inventing an execution-gate receipt.
    write(target/raw_path,{"candidate":earlier["candidate"],"environment":earlier["environment"],
              "started_at_ns":earlier["started_at_ns"],"observed":earlier["observed"],
              "W-KEY":{"candidate":earlier["candidate"],"environment":earlier["environment"],
                       "run_id":earlier["run_id"],"id":rule["id"],"requirement":"W-KEY","state":rule["state"],
                       "source":"file_bytes","artifact":str(file.relative_to(target))}})
    observed = read(target/OBS)
    observed["conditions"][rule["id"]].update(candidate=earlier["candidate"],run=earlier["run_id"],run_id=earlier["run_id"])
    write(target/OBS,observed)
    previous = current["run_id"]
    current["run_id"] = earlier["run_id"]
    approved["runs"] = [earlier["run_id"] if run == previous else run for run in approved["runs"]]
    for name in (raw_path,OBS,str(file.relative_to(target))):
        approved["captures"][name] = digest(target/name)
    write(folder/APPROVAL,approved)
    result = binding_fixture.formal(skill,folder)
    assert result["exit_code"] != 0 and not result["snapshot_created"],result
    expected = "original observation must match" if stage == "green" else "run must contain the original execution_gate"
    assert expected in result["stderr"],result
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--skill-revision",default=REV,help="pin the exact Skill checkout used by this run")
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    revision = subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip()
    assert revision == args.skill_revision
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    requirements = read(HERE/"requirements.json")
    assert digest(HERE/"requirements.json") == read(archive/"red/manifest.json")["requirements_sha256"]
    matrix = plan(requirements)
    candidate = archive/"candidate/booking.html"
    candidate.parent.mkdir()
    shutil.copyfile(archive/"refactor/booking.html",candidate)
    captures = {"keyboard-ci":capture(skill,archive,candidate,"keyboard-ci",matrix["keyboard-ci"])}
    pending = archive/"keyboard-only/release"
    prepare_release(archive,pending,candidate,requirements,matrix,captures)
    intermediate = binding_fixture.formal(skill,pending)
    assert intermediate["exit_code"] != 0 and "technical release blocked" in intermediate["stdout"],intermediate
    write(pending.parent/"result.json",intermediate)
    for label,rule in matrix.items():
        if label != "keyboard-ci":
            captures[label] = capture(skill,archive,candidate,label,rule)
    final = archive/"final/release"
    prepare_release(archive,final,candidate,requirements,matrix,captures)
    release = binding_fixture.formal(skill,final)
    assert release["exit_code"] == 0 and release["snapshot_created"],release
    controls = {stage:substituted(skill,archive,final,stage,matrix["booking-527"])
                for stage in ("green","refactor")}
    write(archive/"acceptance.json",{"skill":revision,"candidate":digest(candidate),
          "gate":{"keyboard_only":intermediate,**controls,"final":release},
          "keyboard_reused_run":captures["keyboard-ci"]["run_id"],
          "frozen_runs":{label:data["run_id"] for label,data in captures.items()},
          "formal_browser_invocations":sum(data["native_calls"] for data in captures.values())})


if __name__ == "__main__":
    main()
