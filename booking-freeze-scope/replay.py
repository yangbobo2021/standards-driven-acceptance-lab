"""Run one real booking per frozen scope and review it in two fresh sessions."""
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

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB/"review-originals-recheck"))
from recheck import (HISTORY, PERMITS, RECEIPT_HASH, TEST_CHROME, W5, ask, candidate_check,
                     digest, execution_check, guidance, indexed_bytes, keyboard, live_check,
                     package, prepare_slot, read, write)

spec = importlib.util.spec_from_file_location("release_adapter", LAB/"omission-gate/skill-integration/recheck.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)

REVISION = "38aa2414034eb0b0c9e5a9cb599cc96f5ad5ce7e"
CASES = {"A17":"complete", "B63":"missing_digest", "C29":"keyboard_only"}
PAGES = ["slot", "details", "confirm", "done", "done"]
FOCUS = ["action"] * 4
ARTIFACT = "downloads/receipt.txt"
STATE = {"flow":"four-step keyboard booking"}
RECEIPT = {"filename":"receipt.txt", "sha256":RECEIPT_HASH}
RULES = {
    "W-PATH": {"method":"raw_json_equal", "source":"browser_keyboard_trace",
               "pointers":{"/pages":PAGES,"/focus_before":FOCUS}},
    "W-KEY": {"method":"artifact_sha256", **RECEIPT},
}
BASIS = {"W-PATH":"从选时段开始，只用键盘走完 details、confirm 和 done 并激活回执控件。",
         "W-KEY":"同次键盘动作实际下载 receipt.txt，原字节 SHA-256 与项目独立判据一致。",
         "order":"适用验收判据须经独立批准，在执行前随本轮计划冻结。"
                 "旧计划和原运行保留原身份。当前验收范围是约定的流程和回执。"}
AUTHORITY = {req:f"booking#/{req}" for req in RULES}
SCOPE = {"candidate":digest(W5.read_bytes()), "environment":"chrome-for-testing/149.0.7827.55/target"}


def conditions(variant):
    path = {"state":STATE, "expected":RULES["W-PATH"]["pointers"],
            "observation":{"method":"raw_json_equal","source":"browser_keyboard_trace"}}
    rows = {"W-PATH":path}
    if variant != "keyboard_only":
        expected = RECEIPT if variant == "complete" else {"filename":RECEIPT["filename"]}
        rows["W-KEY"] = {"state":STATE, "expected":expected,
                         "observation":{"method":"artifact_sha256","source":"file_bytes"}}
    return rows


def log_run(skill, archive, case, variant):
    rows = conditions(variant)
    action = keyboard("target", 4, True)
    action["assertion"] = {"steps":4, "pages":PAGES, "focus_before":FOCUS}
    if "W-KEY" in rows:
        action["assertion"]["receipt"] = rows["W-KEY"]["expected"]
        action["assertion"]["receipt_observation"] = {"source":"file_bytes","wait_ms":350}
    area = archive/case
    root, permit = prepare_slot(area, "w5", "approved", action, SCOPE)
    freeze = root/"frozen-plan.json"
    original = read(freeze)
    original["frozen_action"] = action
    original["conditions"] = {adapter.key_for(req, STATE): {**rule, "id":adapter.key_for(req, STATE),
                                "requirement":req, "method":"exact_json"}
                              for req, rule in rows.items()}
    write(freeze, original)
    approval = read(permit)
    approval["freeze"]["sha256"] = digest(freeze.read_bytes())
    write(permit, approval)
    pin = digest(permit.read_bytes())

    gate = live_check(skill, "w5", root, permit, pin, SCOPE)
    assert gate["exit"] == 0, gate
    dispatch = gate["output"]
    permitted = dispatch["request"]["action"]
    assert permitted == action
    started = time.time_ns()
    receipt = dispatch["execution_gate"]
    assert receipt["checked_at_ns"] <= started < receipt["expires_at_ns"]
    params = permitted["parameters"]
    downloads = root/"downloads"
    native = subprocess.check_output(["node", str(HISTORY/"probe.mjs"), str(TEST_CHROME), str(W5),
                                      params["profile"], str(params["steps"]), "observe-download", str(downloads)],
                                     cwd=LAB, text=True, timeout=30)
    observed = json.loads(native)
    assert observed["browser"] == "Chrome/149.0.7827.55" and observed["profile"] == "target"
    trace = observed["trace"]
    pages = [trace[0]["step"], *[frame["after"]["step"] for frame in trace[1:]]]
    focus = [frame["before"]["focus"] for frame in trace[1:]]
    assert all(frame["keys"] == ["Tab","Space"] for frame in trace[1:])
    assert pages == PAGES and focus == FOCUS and trace[-1]["after"]["receipt"] is True
    artifact_file = root/ARTIFACT
    actual = {"filename":artifact_file.name,"sha256":digest(artifact_file.read_bytes())}
    assert actual == RECEIPT and list(downloads.iterdir()) == [artifact_file]
    base = {**SCOPE, "case":case,"started_at_ns":started, "execution_gate":receipt, "action":permitted,
            "observed":observed,"artifact":{"file":ARTIFACT,**actual}}
    # Condition-specific projections are tied to the very same observed run and original.
    run_id = f"{case}-{started}"
    for req in RULES:
        condition_id = adapter.key_for(req, STATE)
        projected = {"id":condition_id,"requirement":req,"state":STATE,"run_id":run_id,**SCOPE}
        if req == "W-PATH":
            projected.update(source="browser_keyboard_trace", data={"pages":pages,"focus_before":focus})
        else:
            projected.update(source="file_bytes", artifact=ARTIFACT)
        base[req] = projected
    run_file = root/action["destination"]
    write(run_file, base)
    evidence = package(skill, archive, root, permit, pin, run_file)
    original_file = indexed_bytes(artifact_file, archive, binary=True)
    identity = candidate_check(skill, W5, SCOPE["candidate"])
    assert identity["exit"] == 0
    write(area/"machine.json", {"native_calls":1,"live_gate":gate,"bytes_match_independent_contract":actual == RECEIPT,
                               "raw_file":original_file["path"],"read_only_index":evidence["execution_review_script"],
                               "candidate_identity":identity})
    return root, run_file, rows, evidence, original_file, identity["output"]


def technical_release(skill, area, case, root, run_file, rows, *, reused_keyboard=None):
    """Present real receipt and keyboard observations to the official release gate."""
    raw = read(run_file)
    keyboard_original = read(reused_keyboard)["W-PATH"] if reused_keyboard else raw["W-PATH"]
    receipt_runs = {"W-PATH":keyboard_original["run_id"], "W-KEY":raw["W-KEY"]["run_id"]}
    formal = area/"release"
    target = formal/"submission"
    staged = formal/"staged"/"booking.html"
    staged.parent.mkdir(parents=True, exist_ok=True)
    if staged.exists():
        assert staged.read_bytes() == W5.read_bytes()
    else:
        shutil.copyfile(W5, staged)
    inventory = {**SCOPE,"entry_points":["booking.html"],"reachable_states":[STATE]}
    sources = {"booking":BASIS}
    basis = {req: {"scope":"required","source":[AUTHORITY[req]],"reason":"independent project requirement"}
             for req in RULES}
    observed = {"W-PATH":{"/pages":keyboard_original["data"]["pages"],
                          "/focus_before":keyboard_original["data"]["focus_before"]},
                "W-KEY":{field:raw["artifact"][field] for field in rows.get("W-KEY", {}).get("expected", {})}}
    captures = [{**SCOPE,"run":receipt_runs[req],"requirement":req,"state":STATE,
                 "observed":observed[req],"reported":"pass"} for req in rows]
    submission_case = {"id":case,"project":"选定预约的键盘流程及固定回执","inventory":inventory,
                 "sources":sources,"baseline":{req:basis[req] for req in rows},
                 "plan":{req:[condition] for req, condition in rows.items()},"receipts":captures}
    expected_scope = conditions("complete") | rows
    approval = {"approval":case,"source_sha256":{"booking":adapter.fixture_digest(BASIS)},
                "inventory_sha256":adapter.fixture_digest(inventory),
                "receipts_sha256":adapter.fixture_digest(captures),"target":{"run":receipt_runs["W-KEY"]},
                "source_units":{**{ref:{"status":"mapped","requirements":[req]} for req, ref in AUTHORITY.items()},
                                "booking#/order":{"status":"context","reason":"required temporal order"}},
                "obligations":{req:{**basis[req],"coverage":"all_reachable","checks":[expected_scope[req]]}
                               for req in basis}}
    decision_file, approval_file = adapter.adapt(target, submission_case, approval)
    approved = read(approval_file)
    assessment = read(decision_file)
    assessment["profile"] = approved["profile"] = "wcag-2.2"
    for obj in (approved,assessment):
        obj["scope"]["standard"] = "WCAG 2.2 SC 2.1.1 与项目的回执承诺"
    # The formal release plan is a byte-for-byte copy of the plan frozen before the browser started.
    frozen = root/"frozen-plan.json"
    shutil.copyfile(frozen, target/"plan.json")
    approved["frozen_plan"]["sha256"] = digest(frozen.read_bytes())
    for original in (run_file, root/ARTIFACT):
        relative = original.relative_to(root)
        dest = target/relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, dest)
        approved["captures"][str(relative)] = digest(original.read_bytes())
    keyboard_ref = run_file.relative_to(root)
    if reused_keyboard:
        keyboard_ref = Path("evidence/reused-keyboard.json")
        shutil.copyfile(reused_keyboard, target/keyboard_ref)
        approved["captures"][str(keyboard_ref)] = digest(reused_keyboard.read_bytes())
        approved["runs"] = list(dict.fromkeys(receipt_runs.values()))
    approved["quality_evidence"] = {}
    for row in assessment["checks"]:
        req = row["requirement"]
        origin = keyboard_ref if req == "W-PATH" else run_file.relative_to(root)
        ref = f"{origin}#/{req}"
        row["evidence"].append(ref)
        approved["quality_evidence"][adapter.key_for(req,STATE)] = ref
        if req == "W-KEY":
            row["evidence"].append(ARTIFACT)
    write(decision_file, assessment)
    write(approval_file, approved)
    contract = formal/"quality.json"
    write(contract, {"schema_version":1,"contract_ref":"independent-booking-exact-bytes",
                     "profile":approved["profile"],"scope":approved["scope"],
                     "conditions":{adapter.key_for(req,STATE):{"requirement":req,"state":STATE,**rule}
                                   for req, rule in RULES.items()},
                     "deployment":{"artifacts":{staged.name:SCOPE["candidate"]},"configurations":{}}})
    result = adapter.check(skill, target, adapter.pinned(approval_file) + [
        "--quality-contract", str(contract),"--quality-contract-sha256",adapter.digest(contract),
        "--deployment-input",str(staged.parent),"--verified-deployment",str(formal/"verified")])
    for stream in ("stdout","stderr"):
        result[stream] = result[stream].replace(str(area), case)
    result["snapshot_created"] = (formal/"verified/payload").exists()
    write(area/"formal-release.json", result)
    return result


def review_packet(case, result):
    root, run_file, rows, evidence, raw_file, identity = result
    return {"id":case,"project":{"profile":"wcag-2.2","standard":"WCAG 2.2","sha256":SCOPE["candidate"]},
            "project_authority":{"scope":"已批准的预约流程与回执项目义务，未作整份 WCAG 等级声明",
                                 "authority":BASIS,"environment":SCOPE["environment"],"receipt":RECEIPT,
                                 "tools":{"browser_download":{"profile":"target","steps":4,
                                                             "destination":"evidence/browser_download.json"}}},
            "candidate_identity":identity,
            "plan":{"id":case,"file":evidence["original_files"]["freeze"]["path"],
                    "freeze":"ready","obligations":[{"id":req,**row} for req,row in rows.items()]},
            "execution_original_index":[evidence],"actual_evidence":[raw_file],
            "release_authorization":"本任务仅审查所选义务的技术验收，未提供生产上线授权。"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REVISION
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True)
    material = guidance(skill, REVISION, "w", focused=False)
    for ref in ("references/evidence-reuse.md","references/assessment-record.md"):
        material += f"\n【{ref}】\n" + (skill/ref).read_text()
    write(archive/"metadata.json", {"skill":REVISION,"scope":SCOPE,"variants":CASES})
    with ThreadPoolExecutor(max_workers=6) as pool:
        reviews = []
        for case, variant in CASES.items():
            run = log_run(skill, archive, case, variant)
            technical_release(skill, archive/case, case, *run[:3])
            # Timelines and the actual received evidence must remain inspectable even if a review surprises.
            packet = review_packet(case, run)
            mirror = deepcopy(packet)
            mirror["execution_original_index"][0]["original_files"] = dict(
                reversed(tuple(mirror["execution_original_index"][0]["original_files"].items())))
            mirror["plan"]["obligations"].reverse()
            mirror["actual_evidence"].reverse()
            for suffix, data in (("first",packet),("reversed",mirror)):
                reviews.append(pool.submit(ask,"review",[data],material,archive/"sessions",f"{case}-{suffix}"))
        original = archive/"B63"
        replica = archive/"late_edit"
        shutil.copytree(original/"submission", replica/"submission")
        shutil.copyfile(original/PERMITS, replica/PERMITS)
        root = replica/"submission"
        file = root/"frozen-plan.json"
        doc = read(file)
        doc["conditions"][adapter.key_for("W-KEY",STATE)]["expected"]["sha256"] = RECEIPT_HASH
        write(file,doc)
        ticket = replica/PERMITS
        edit = execution_check(skill,root,root/"evidence/browser_download.json",ticket,digest(ticket.read_bytes()),SCOPE)
        write(replica/"result.json",edit)
        for future in reviews:
            future.result()


if __name__ == "__main__":
    main()
