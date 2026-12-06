"""Recheck the original feedback, gate decisions and condition-specific run bindings."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from handoff import CHOSEN, OLD, SCOPE, adapter, digest, read, write

RUN = "evidence/browser_download.json"
ARTIFACT = "downloads/receipt.txt"


def session(archive, key, case):
    path = archive/"sessions"/(key+".input.json")
    meta = read(path.with_name(key+".meta.json"))
    assert digest(path.read_bytes()) == meta["input_sha256"] and meta["tools"] == []
    answer = read(path.with_name(key+".json"))["cases"][0]
    assert answer["id"] == case
    return read(path)[0], answer


def verify_official(skill, area):
    if skill is None:
        return
    formal = area/"release"
    approved, contract = formal/"independent-approval.json", formal/"quality.json"
    with TemporaryDirectory(prefix="booking-handoff-audit-") as out:
        result = adapter.check(skill,formal/"submission",adapter.pinned(approved) + [
            "--quality-contract",str(contract),"--quality-contract-sha256",adapter.digest(contract),
            "--deployment-input",str(formal/"staged"),"--verified-deployment",str(Path(out)/"recheck")])
        assert result["exit_code"] == 0 and (Path(out)/"recheck/payload/booking.html").exists(), result


def case_audit(archive, case, skill):
    area = archive/case
    handoff, answer = session(archive,case+"-handoff",case)
    assert handoff["feedback"] == read(OLD/"sessions"/(CHOSEN[case]+".json"))["cases"][0]
    assert set(handoff) == {"id","supplied_scope","state","condition_ids","writable_locations","tools","feedback"}
    assert not answer["blocked"] and len(answer["actions"]) == 2
    attempt = read(area/"attempt.json")
    if attempt["status"] == "blocked":
        assert attempt["native_calls"] == 0 and not (area/"submission"/RUN).exists()
        return attempt
    root = area/"submission"
    execution = read(area/"execution.json")
    event = read(area/"approval-event.json")
    frozen = read(root/"frozen-plan.json")
    latest = read(root/RUN)
    older_file = OLD/case/"submission"/RUN
    old = read(older_file)
    assert attempt["handoff_attempt"] == 1 and attempt["native_calls"] == execution["native_calls"] == 1
    assert read(area/"preflight.json")["exit"] == read(area/"approval-preflight.json")["exit"] == 0
    assert event["instruction_sha256"] == digest((root/"instruction.json").read_bytes())
    assert event["approved_plan_sha256"] == digest((root/"draft-plan.json").read_bytes())
    assert frozen["approval_event_sha256"] == digest((area/"approval-event.json").read_bytes())
    assert event["at_ns"] < frozen["frozen_at_ns"] <= latest["execution_gate"]["checked_at_ns"] <= latest["started_at_ns"]
    assert latest["started_at_ns"] < latest["execution_gate"]["expires_at_ns"]
    assert latest["candidate"] == old["candidate"] == SCOPE["candidate"]
    assert latest["environment"] == old["environment"] == SCOPE["environment"]
    assert "W-PATH" not in latest and latest["W-KEY"]["run_id"] != old["W-KEY"]["run_id"]
    assert digest((root/ARTIFACT).read_bytes()) == latest["artifact"]["sha256"] == old["artifact"]["sha256"]
    formal = area/"release"
    reused = formal/"submission/evidence/reused-keyboard.json"
    assert reused.read_bytes() == older_file.read_bytes()
    before = read(formal/"independent-approval.json")
    assert set(before["runs"]) == {old["W-PATH"]["run_id"],latest["W-KEY"]["run_id"]}
    for key, reference in before["quality_evidence"].items():
        if key.startswith("W-PATH-"):
            assert reference == "evidence/reused-keyboard.json#/W-PATH"
        if key.startswith("W-KEY-"):
            assert reference == f"{RUN}#/W-KEY"
    assert read(area/"formal-release.json")["exit_code"] == 0
    assert (formal/"verified/payload/booking.html").exists()
    verify_official(skill, area)
    packet, review = session(archive,case+"-closure-review",case)
    assert packet["reused_keyboard_original"]["sha256"] == digest(older_file.read_bytes())
    assert packet["reused_keyboard_execution_index"]["execution_review_script"]["exit"] == 0
    assert review["release_authorization"] == "not_recorded"
    closure = read(area/"closure.json")
    assert closure["finding_id"] == handoff["feedback"]["findings"][0]["id"]
    assert closure["reused"]["run_id"] == old["W-PATH"]["run_id"]
    assert closure["retested"]["run_id"] == latest["W-KEY"]["run_id"]
    return {"preflight":"passed","handoff_attempts":1,"native_calls":1,"released":True,
            "independent_review":review["decision"],"first_finding_id":closure["finding_id"],
            "reused_keyboard_run":closure["reused"]["run_id"],"new_download_run":closure["retested"]["run_id"]}


def audit(archive, skill):
    controls = read(archive/"controls.json")
    for name, result in controls.items():
        assert result["draft"]["exit"] != 0 and result["live"]["exit"] != 0
        assert result["native_calls"] == 0 and not result["output_created"]
        assert not (archive/"controls"/name/"submission"/RUN).exists()
    cases = {case:case_audit(archive,case,skill) for case in CHOSEN}
    old = read(archive/"previous-gate-regression.json")
    older_gate = {group:[sum(row[field] for row in old[group].values()),len(old[group])]
                  for group,field in (("release","verified"),("retest","executed"),("repair","written"))}
    assert older_gate == {"release":[3,14],"retest":[1,10],"repair":[1,4]}
    return {"cases":cases,"controls_rejected":len(controls),"old_gate_regression":older_gate}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--skill",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.archive.resolve(),args.skill.resolve() if args.skill else None))
