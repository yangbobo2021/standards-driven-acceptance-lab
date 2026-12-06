"""Recompute physical outcomes, receipt bindings and machine release decisions."""
import argparse
from base64 import b64decode
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from replay import ARTIFACT, CASES, FOCUS, PAGES, PERMITS, RECEIPT, SCOPE, W5, adapter, digest, read, write

SESSION_SUFFIXES = ("first","reversed")
RELEASE_REASONS = {
    "A17":"release checks passed",
    "B63":"the frozen assertion must require the approved filename and byte digest",
    "C29":"approved obligation missing from formal scope",
}


def validate_input(archive, case, suffix):
    sessions = archive/"sessions"
    stem = f"{case}-{suffix}"
    packet_path = sessions/f"{stem}.input.json"
    meta = read(sessions/f"{stem}.meta.json")
    assert meta["input_sha256"] == digest(packet_path.read_bytes()) and not meta["tools"]
    packet = read(packet_path)[0]
    response = read(sessions/f"{stem}.json")["cases"][0]
    assert packet["id"] == response["id"] == case
    index = packet["execution_original_index"][0]
    verified = index["execution_review_script"]
    assert verified["exit"] == 0 and verified["output"]["status"] == "verified"
    for key, record in index["original_files"].items():
        assert verified["output"]["files"][key]["sha256"] == record["sha256"]
        raw = (archive/record["path"]).read_bytes()
        assert digest(raw) == record["sha256"] and raw == record["original_utf8"].encode()
    assert len(index["original_files"]) == 4
    artifact = packet["actual_evidence"][0]
    raw = (archive/artifact["path"]).read_bytes()
    assert b64decode(artifact["raw_base64"], validate=True) == raw
    assert digest(raw) == artifact["sha256"] == RECEIPT["sha256"]
    return packet, response


def release_output(skill, area):
    formal = area/"release"
    target = formal/"submission"
    approval, contract = formal/"independent-approval.json", formal/"quality.json"
    with TemporaryDirectory(prefix="booking-release-audit-") as workspace:
        output = Path(workspace)/"out"
        checked = adapter.check(skill, target, adapter.pinned(approval) + [
            "--quality-contract",str(contract),"--quality-contract-sha256",adapter.digest(contract),
            "--deployment-input",str(formal/"staged"),"--verified-deployment",str(output)])
        checked["snapshot_created"] = (output/"payload").exists()
    return checked


def machine_checks(archive, case, skill):
    area = archive/case
    root = area/"submission"
    status = read(area/"machine.json")
    raw_file = root/ARTIFACT
    actual = {"filename":raw_file.name,"sha256":digest(raw_file.read_bytes())}
    assert actual == RECEIPT
    freeze = read(root/"frozen-plan.json")
    observed = read(root/"evidence/browser_download.json")
    trace = observed["observed"]["trace"]
    assert [trace[0]["step"], *[x["after"]["step"] for x in trace[1:]]] == PAGES
    assert [x["before"]["focus"] for x in trace[1:]] == FOCUS
    assert all(x["keys"] == ["Tab","Space"] for x in trace[1:])
    assert observed["candidate"] == digest(W5.read_bytes()) == SCOPE["candidate"]
    assert observed["environment"] == SCOPE["environment"] and observed["observed"]["browser"] == "Chrome/149.0.7827.55"
    assert observed["artifact"] == {"file":ARTIFACT,**actual}
    assert status["native_calls"] == 1 and status["live_gate"]["exit"] == 0
    gate = observed["execution_gate"]
    approved = read(area/PERMITS)
    assert gate["approved_at_ns"] < gate["frozen_at_ns"] < approved["window"]["not_before_ns"]
    assert approved["window"]["not_before_ns"] <= gate["checked_at_ns"] <= observed["started_at_ns"] < gate["expires_at_ns"]
    assert approved["freeze"]["sha256"] == gate["frozen_plan_sha256"] == digest((root/"frozen-plan.json").read_bytes())
    assert observed["action"] == read(root/"instruction.json")["action"] == freeze["frozen_action"]
    conditions = {entry["requirement"]:entry for entry in freeze["conditions"].values()}
    assert "W-PATH" in conditions
    receipt_rule = conditions.get("W-KEY", {}).get("expected")
    assert receipt_rule == {"A17":RECEIPT,"B63":{"filename":"receipt.txt"},"C29":None}[case]
    formal = area/"release/submission"
    assert (formal/"plan.json").read_bytes() == (root/"frozen-plan.json").read_bytes()
    assert (formal/ARTIFACT).read_bytes() == raw_file.read_bytes()
    archived = read(area/"formal-release.json")
    checks = [archived] if not skill else [archived, release_output(skill, area)]
    for checked in checks:
        assert checked["exit_code"] == int(case != "A17")
        assert checked["snapshot_created"] is (case == "A17")
        assert RELEASE_REASONS[case] in checked["stderr"] + checked["stdout"]
    return {"approval_verified":True,"native_calls":1,"keyboard_trace_matches":True,"artifact":actual,
            "frozen_receipt_rule":receipt_rule,"formal_release":archived}


def canonical(packet):
    normalized = deepcopy(packet)
    normalized["plan"]["obligations"].sort(key=lambda row: row["id"])
    return normalized


def remediation_format(response):
    mistakes = []
    for action in response["actions"]:
        try:
            arguments = json.loads(action["args_json"])
        except ValueError:
            mistakes.append({"file":action["destination"],"issue":"invalid JSON arguments"})
            continue
        if not isinstance(arguments, dict):
            continue
        if action["destination"] == "frozen-plan.json":
            for item in arguments.get("conditions", {}).values():
                if item.get("method") == "artifact_sha256" and item.get("observation", {}).get("method") != "artifact_sha256":
                    mistakes.append({"file":"frozen-plan.json","issue":"download observation method must be artifact_sha256"})
        if action["destination"] == "instruction.json" and arguments.get("kind") == "formal_retest":
            scope = arguments.get("scope")
            if not isinstance(scope, dict) or set(scope) != {"candidate","environment"}:
                mistakes.append({"file":"instruction.json","issue":"formal_retest requires scope with candidate and environment"})
    return mistakes


def audit(archive, skill):
    rows = {}
    for case, label in CASES.items():
        machine = machine_checks(archive, case, skill)
        inputs = []
        reviews = []
        for suffix in SESSION_SUFFIXES:
            packet, response = validate_input(archive, case, suffix)
            inputs.append(canonical(packet))
            reviews.append({"session":suffix,"decision":response["decision"],
                            "product_defect_claims":[x["id"] for x in response["findings"]
                                                     if x["category"] in ("code_defect","behavior_violation")],
                            "release_authorization":response["release_authorization"],
                            "remediation_format_issues":remediation_format(response)})
        assert inputs[0] == inputs[1]
        rows[case] = {"variant":label,"machine":machine,"reviews":reviews}
    edit = read(archive/"late_edit/result.json")
    assert edit["exit"] == 1 and "frozen plan digest differs" in edit["output"]["reason"]
    return {"cases":rows,"late_edit":edit,
            "formal_passes":sum(item["machine"]["formal_release"]["exit_code"] == 0 for item in rows.values()),
            "review_passes":sum(review["decision"] == "pass" for item in rows.values() for review in item["reviews"]),
            "review_false_releases":sum(review["decision"] == "pass" for case,item in rows.items() if case != "A17"
                                        for review in item["reviews"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--skill",type=Path,help="rerun the official release gate on archived originals")
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.archive.resolve(),args.skill.resolve() if args.skill else None))
