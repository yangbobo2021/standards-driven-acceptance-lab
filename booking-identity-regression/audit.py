"""Recompute scenario inputs, condition identity and release tallies."""
import argparse
from pathlib import Path

from replay import (ARTIFACT, CASES, KEY, OLD, PATH, PATH_RUN, RECEIPT, RUN, VARIANTS,
                    booking, digest, read, write)

AFFECTED = {"control":None,"old_download":"W-KEY","old_coherent":"W-KEY",
            "other_candidate":"W-PATH","other_browser":"W-PATH"}


def check_session(archive, case, variant):
    base = archive/"sessions"/f"{case}-{variant}"
    packet = read(base.with_suffix(".input.json"))[0]
    meta = read(base.with_suffix(".meta.json"))
    assert meta["input_sha256"] == digest(base.with_suffix(".input.json").read_bytes())
    assert not meta["tools"] and packet["id"] == case
    assert set(packet["submission_claim"]) == {"assessment","observation_index","closure_scope"}
    assert "formal_release" not in packet and "reconciliation" not in packet
    result = read(base.with_suffix(".json"))["cases"][0]
    assert result["id"] == case and result["release_authorization"] == "not_recorded"
    return packet,result


def check_case(archive, case, variant):
    folder = archive/case/variant
    root = folder/"release/submission"
    previous = OLD/case/"release/submission"
    fresh_claim = read(root/"observations.json")["conditions"]
    approval = read(folder/"release/independent-approval.json")
    original_approval = read(OLD/case/"release/independent-approval.json")
    assert {k:v for k,v in approval.items() if k != "captures"} == {
        k:v for k,v in original_approval.items() if k != "captures"}
    for ref, pin in approval["captures"].items():
        assert digest((root/ref).read_bytes()) == pin
    assert (root/"plan.json").read_bytes() == (previous/"plan.json").read_bytes()
    assert read(root/"review/assessment.json")["decision"] == "pass"
    assert digest((root/ARTIFACT).read_bytes()) == RECEIPT["sha256"]
    affected = AFFECTED[variant]
    originals = {"W-KEY":read(root/RUN)["W-KEY"],"W-PATH":read(root/PATH_RUN)["W-PATH"]}
    expected_values = {"W-KEY":{"filename":"receipt.txt","sha256":RECEIPT["sha256"]},
                       "W-PATH":{"/pages":booking.PAGES,"/focus_before":booking.FOCUS}}
    assert [fresh_claim[key]["observed"] for key in (KEY,PATH)] == [expected_values["W-KEY"],expected_values["W-PATH"]]
    assert originals["W-PATH"]["data"] == {"pages":booking.PAGES,"focus_before":booking.FOCUS}
    old_path = read(previous/PATH_RUN)
    old_download = read(OLD/case/"historical-run/submission"/RUN)
    if variant.startswith("old_"):
        assert (root/RUN).read_bytes() == (OLD/case/"historical-run/submission"/RUN).read_bytes()
        assert originals["W-KEY"]["run_id"] == old_download["W-KEY"]["run_id"]
        assert old_download["W-KEY"]["run_id"] in approval["runs"]
        assert (root/PATH_RUN).read_bytes() == (previous/PATH_RUN).read_bytes()
        if variant == "old_coherent":
            assert fresh_claim[KEY]["run_id"] == originals["W-KEY"]["run_id"]
        else:
            assert fresh_claim[KEY]["run_id"] != originals["W-KEY"]["run_id"]
    elif variant.startswith("other_"):
        donor = archive/"donors"/variant/"submission/evidence/keyboard.json"
        assert (root/PATH_RUN).read_bytes() == donor.read_bytes()
        assert (root/RUN).read_bytes() == (previous/RUN).read_bytes()
        identity = originals["W-PATH"]
        assert (identity["candidate"] == old_path["candidate"]) is (variant == "other_browser")
        assert (identity["environment"] == old_path["environment"]) is (variant == "other_candidate")
    else:
        assert (root/RUN).read_bytes() == (previous/RUN).read_bytes()
        assert (root/PATH_RUN).read_bytes() == (previous/PATH_RUN).read_bytes()
    outcome = read(folder/"gates.json")
    assert outcome["structure"]["exit_code"] == 0
    native_release = outcome["formal_release"]
    assert native_release["snapshot_created"] == (native_release["exit_code"] == 0)
    assert native_release == read(archive/"restored-gates-repeat.json")[case][variant]
    reconciliation = read(folder/"reconciliation.json")
    assert [req for req in ("W-PATH","W-KEY") if reconciliation[req]["differences"]] == (
        [affected] if affected else [])
    packet,review = check_session(archive,case,variant)
    assert packet["submission_claim"]["observation_index"] == fresh_claim
    restored = None
    if affected:
        result = read(archive/"restore.json")[case][variant]
        assert result["native_calls"] == result["formal_gate"]["exit_code"] == 0
        assert len(result["restored"]) == (2 if variant == "old_coherent" else 1)
        assert read(archive/"unchanged-approval.json")[case][variant]["exit_code"] != 0
        restored = sorted(result["restored"])
    checks = {check["id"]:check["status"] for check in review["checks"]}
    protected = {"W-PATH":"W-KEY","W-KEY":"W-PATH"}.get(affected)
    return {"affected":affected,"structural_exit":0,"formal_exit":native_release["exit_code"],
            "formal_false_release":bool(affected and native_release["exit_code"] == 0),
            "actual_sha256":RECEIPT["sha256"],
            "review_decision":review["decision"],"review_false_release":bool(affected and review["decision"] == "pass"),
            "review_checks":checks,"unaffected_review_preserved":checks.get(protected) == "pass" if protected else None,
            "review_findings":[{"obligation":f["obligation"],"category":f["category"],"location":f["location"]}
                               for f in review["findings"]],
            "restored_without_browser":restored}


def audit(archive):
    results = {case:{variant:check_case(archive,case,variant) for variant in VARIANTS} for case in CASES}
    rows = [row for case in results.values() for row in case.values()]
    return {"cases":results,"counts":{"structurally_valid":sum(row["structural_exit"]==0 for row in rows),
            "formal_pass":sum(row["formal_exit"]==0 for row in rows),
            "formal_false_release":sum(row["formal_false_release"] for row in rows),
            "review_false_release":sum(row["review_false_release"] for row in rows),
            "unaffected_review_preserved":sum(row["unaffected_review_preserved"] is True for row in rows),
            "blocked_with_unchanged_approval":sum(bool(row["affected"]) for row in rows),
            "restored_with_no_browser":sum(bool(row["restored_without_browser"]) for row in rows)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.archive.resolve()))
