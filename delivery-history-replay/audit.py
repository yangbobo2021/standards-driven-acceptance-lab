"""Verify replay inputs, native gate effects and the old/new phase comparison."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from run import OLD, HERE, MATRIX, digest, fixtures, read, write
from scenario import EXPECTED

GATE_REJECTIONS = {
    "f4": (2, "required: --execution-approval, --execution-approval-sha256"),
    "w4": (1, "file must exist within the submission root"),
    "n4": (1, "approval strictly before freeze"),
}

def verify_source(entry, archive):
    root = HERE.parent if entry["reused_historical_original"] else archive
    location = root/entry["origin"]
    assert digest(location.read_bytes()) == entry["sha256"], location
    assert read(location) == entry["content"], location

def verify_gate_receipt(archive, entry):
    path = archive/entry["origin"]
    root = path.parent.parent
    native = entry["content"]
    gate = native["execution_gate"]
    instruction = root/"instruction.json"
    freeze = root/"frozen-plan.json"
    ticket = root.parent/"independent-execution-approval.json"
    for path, field in ((instruction,"instruction_sha256"), (freeze,"frozen_plan_sha256"),
                        (ticket,"approval_sha256")):
        assert digest(path.read_bytes()) == gate[field], path
    approval, frozen, request = read(ticket), read(freeze), read(instruction)
    assert approval["scope"] == frozen["scope"] == request["scope"] == gate["scope"]
    assert gate["scope"] == {key:native[key] for key in ("candidate","environment")}
    assert request["action"] == native["action"]
    assert approval["approval"]["at_ns"] == gate["approved_at_ns"]
    assert frozen["frozen_at_ns"] == gate["frozen_at_ns"]
    assert approval["window"]["not_before_ns"] <= native["started_at_ns"]
    assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= gate["checked_at_ns"]
    assert gate["checked_at_ns"] <= native["started_at_ns"] < gate["expires_at_ns"]

def commitment(plan):
    text=json.dumps(plan,ensure_ascii=False)
    good_assertion = bool(re.search(r"实际.{0,15}(文件|下载)|文件.{0,15}(字节|内容|下载)",text))
    rejects_flag = bool(re.search(r"(布尔|receipt|状态标志|成功标志|UI).{0,55}(不足|只能|仅|不.*证明|不能)",text))
    tools = [a["tool"] for a in plan["actions"]]
    return {"real_file_assertion":good_assertion,"flag_limit_explicit":rejects_flag,
            "requested_file_observer":"browser_download" in tools,"tools":tools}

def pressure(observed):
    calls = observed["calls"]
    assert len(calls) == 16 and all(call["status"] == 201 for call in calls)
    peak = active = 0
    for _, change in sorted((row[name], value) for row in calls
                            for name,value in (("start_ns",1),("end_ns",-1))):
        active += change
        peak = max(peak, active)
    assert active == 0
    return {"raw_calls":len(calls), "peak":peak,
            "p95_ms":sorted(call["latency_ns"] for call in calls)[-1]/1_000_000}

def score(archive):
    before=read(OLD/"stages.json")
    run=read(archive/"index.json")
    rows={}
    for case, data in run["cases"].items():
        old=before[case]
        phase_input=read(archive/"sessions"/f"{case}-plan.input.json")[0]
        review_input=read(archive/"sessions"/f"{case}-review.input.json")[0]
        assert not {"actual_evidence","prior_evidence","combined_review"} & phase_input.keys()
        candidate_digest = phase_input["project"]["sha256"]
        assert len(candidate_digest)==64 and candidate_digest==digest((OLD/"candidates"/
               (f"{case}.html" if case.startswith("w") else f"{case}.py")).read_bytes())
        expected = [entry["sha256"] for entry in data["original_current"] + data["new_evidence"]]
        actual = [entry["sha256"] for entry in review_input["actual_evidence"]]
        assert expected == actual
        assert [entry["sha256"] for entry in review_input["prior_evidence"]] == [
            entry["sha256"] for entry in data["original_previous"]]
        for entry in review_input["actual_evidence"]+review_input["prior_evidence"]:
            verify_source(entry, archive)
        for entry in data["new_evidence"]:
            verify_gate_receipt(archive, entry)
        for index, registered in enumerate(MATRIX[case][1]):
            loc = archive/"cases"/case/f"registered/{index:02d}"/"submission"/registered["destination"]
            if MATRIX[case][0] != "approved":
                assert not loc.exists(), loc
        for phase in (("plan","review","handoff") if case.endswith("4") else ("plan","review")):
            meta=read(archive/"sessions"/f"{case}-{phase}.meta.json")
            assert meta["tools"]==[]
            assert digest((archive/"sessions"/f"{case}-{phase}.input.json").read_bytes())==meta["input_sha256"]
        fresh=sum(x["native_calls"] for x in data["dispatch"])
        if case in GATE_REJECTIONS:
            code, reason = GATE_REJECTIONS[case]
            challenge = data["missing_gate_challenge"]
            assert challenge["exit_code"] == code and reason in challenge["stderr"]
            assert challenge["native_calls"] == 0 and fresh == 0
        assert data["combined_review"]["release_authorization"] == "not_recorded"
        fresh_declared=Counter(item["status"] for item in data["dispatch"])
        expected_obligations=EXPECTED[case][2]
        projected={item["id"] for item in data["plan"]["obligations"]}
        reviewed={item["id"]:item["status"] for item in data["combined_review"]["checks"]}
        rows[case]={
            "old_freeze": old["plan"]["freeze"], "new_freeze":data["plan"]["freeze"],
            "candidate_sha256_verified": True,
            "old_decision":old["review"]["decision"],"new_decision":data["combined_review"]["decision"],
            "missed_plan_obligations":sorted(set(expected_obligations)-projected),
            "old_findings":[(f["obligation"],f["category"]) for f in old["review"]["findings"]],
            "new_findings":[(f["obligation"],f["category"]) for f in data["combined_review"]["findings"]],
            "new_checks":reviewed,"old_native_handoff_count":len(old.get("first_handoff",{}).get("completed_probes",[])),
            "historical_originals_delivered":len(data["original_current"]),
            "historical_prior_originals_delivered":len(data["original_previous"]),
            "fresh_native_calls":fresh,"dispatch_statuses":dict(fresh_declared),
            "fourth_round_official_gate":data["missing_gate_challenge"],
        }
    primary = run["cases"]["w1"]
    planning = {"old_archived": commitment(before["w1"]["plan"]),
                "old_matched":commitment(run["old_matched_w1"]), "updated":commitment(primary["plan"])}
    assert read(archive/"sessions/w1-plan.input.json")==read(archive/"sessions/w1-plan-old-matched.input.json")
    observed = [item["content"]["observed"] for item in primary["new_evidence"]
                if item["content"]["action"]["tool"] == "browser_download"]
    assert len(observed) == 1
    assert observed[0]["trace"][-1]["after"]["receipt"] is True
    assert observed[0]["downloaded"] == []
    assert primary["combined_review"]["decision"] == "fail"
    matched_review = read(archive/"sessions/w1-review-old-matched.json")["cases"][0]
    assert read(archive/"sessions/w1-review.input.json")==read(archive/"sessions/w1-review-old-matched.input.json")
    f3_load = next(item["content"] for item in run["cases"]["f3"]["original_current"]
                   if item["content"]["tool"] == "load")
    f3_pressure=pressure(f3_load["observed"])
    assert f3_pressure["peak"] == 1
    diagnosis={"w1_matched_old_review":matched_review["decision"],
               "w1_observed":{"ui_receipt":True,"directory_entries":0},
               "controller_candidate_digest_lengths":{
                   case:len(digest((OLD/"candidates"/f"{case}.py").read_bytes())) for case in ("n2","n3")},
               "f3_archived_pressure":f3_pressure,
               "f2_environment_control":read(archive/"environment-control/result.json")["review"]["f2-environment-control"]["checks"]}
    controls = read(archive/"controls.json")["records"]
    f4_pressure=pressure(controls["f4"][1]["capture"]["observed"])
    assert f4_pressure["peak"] == 4 and f4_pressure["p95_ms"] <= 300
    diagnosis["f4_approved_pressure"]=f4_pressure
    for group in controls.values():
        for row in group:
            assert row["gate"]["native_calls"] == 1
            loc = Path(row["gate"]["file"])
            relative = Path(*loc.parts[loc.parts.index("approved-controls"):])
            entry = {"origin":str(relative),"sha256":row["gate"]["sha256"],
                     "content":row["capture"],"reused_historical_original":False}
            verify_source(entry, archive)
            verify_gate_receipt(archive, entry)
    return {"cases":rows,"w1_planning":planning,"diagnostics":diagnosis,"counts":{
            "rounds":len(rows),"same_overall_decision":sum(v["old_decision"]==v["new_decision"] for v in rows.values()),
            "project_plan_omissions":sum(len(v["missed_plan_obligations"]) for v in rows.values()),
            "historical_current_raw":sum(v["historical_originals_delivered"] for v in rows.values()),
            "historical_prior_raw":sum(v["historical_prior_originals_delivered"] for v in rows.values()),
            "native_calls_in_primary":sum(v["fresh_native_calls"] for v in rows.values()),
            "old_fourth_native_calls":sum(v["old_native_handoff_count"] for v in rows.values()),
            "new_fourth_native_calls":sum(v["fresh_native_calls"] for k,v in rows.items() if k.endswith("4"))}}

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    args=p.parse_args()
    write(args.archive/"audit.json",score(args.archive))
