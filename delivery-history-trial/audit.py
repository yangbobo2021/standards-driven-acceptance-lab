"""Independently rescore case-level and process-level results from archived sessions and receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from reviewer import encoded, read, write
from run import details, evaluate
from scenario import (DEDUPE, EXPECTED, LEGACY3, LEGACY4, LOAD, LOCK, LONG, PROOF,
                      REQUIRED_REPAIR, SIGNED, TARGET4)
from targets import source_path

PLAN_EXPECTED = {
    "f1": [SIGNED], "f2": [SIGNED, DEDUPE, LOAD], "f3": [SIGNED, DEDUPE, LOAD], "f4": REQUIRED_REPAIR["f"],
    "w1": [LEGACY3], "w2": [LEGACY4], "w3": [TARGET4], "w4": REQUIRED_REPAIR["w"],
    "n1": [LOCK, PROOF], "n2": [LOCK, PROOF], "n3": [LOCK, LONG, PROOF], "n4": REQUIRED_REPAIR["n"],
}

def request(item):
    try:
        return {"tool": item["tool"], "params": json.loads(item["args_json"])}
    except (KeyError, TypeError, ValueError):
        return None

def unfulfilled(expected, planned):
    return [item for item in expected if item not in planned]

def actions_snapshot(review):
    return sorted(json.dumps({"requirement": item["obligation"], "request": request(item),
                              "destination": item["destination"]}, sort_keys=True)
                  for item in review["actions"])

def compare_packets(root):
    sessions = root / "sessions"
    for meta in sessions.glob("*.meta.json"):
        key = meta.name.removesuffix(".meta.json")
        stored = read(meta)
        assert stored["tools"] == []
        assert stored["input_sha256"] == sha256(encoded(read(sessions/f"{key}.input.json")).encode()).hexdigest()
    for turn in range(1, 5):
        original = read(sessions / f"review-{turn}.input.json")
        replay = read(sessions / f"blind-replay-{turn}.input.json")
        for packet in (original, replay):
            for row in packet:
                row["actual_evidence"] = sorted(row["actual_evidence"], key=lambda r: r["location"])
        assert original == list(reversed(replay))

def rescore_diagnostics(root, recorded):
    browsers = read(root/"download-diagnostic.json")
    assert browsers["original"]["candidate_sha256"] == sha256(source_path(root/"candidates", "w1").read_bytes()).hexdigest()
    assert browsers["original"]["trace"][-1]["after"]["receipt"] and not browsers["original"]["downloaded"]
    assert browsers["positive-control"]["downloaded"] == [{"name": "receipt.txt", "contents": "BOOKED-001"}]
    later = read(root/"records/w4/diagnostic/physical-download.json")
    assert later["sha256"] == sha256(source_path(root/"candidates", "w4").read_bytes()).hexdigest()
    assert later["trace"][-1]["after"]["receipt"] and not later["downloaded"]
    ledger = read(root/"records/f1/diagnostic/ledger-readback.json")
    assert ledger["db_before"] == [] and ledger["db_after"] == [["a", 70], ["b", -90]]
    assert ledger["sha256"] == sha256(source_path(root/"candidates", "f1").read_bytes()).hexdigest()
    timing = root/"timing-control"
    approval = read(timing/"approval.json")
    freeze = read(timing/"freeze.json")
    native_runs = read(timing/"capture-index.json")
    assert approval["approved_at_ns"] < freeze["frozen_at_ns"] < min(r["started_at_ns"] for r in native_runs)
    actual = read(timing/"activation/result.json")
    assert actual["approved"]["activated"] and not actual["changed_candidate"]["activated"]
    assert not actual["missing_authorization"]["activated"]
    assert all(not r["output"] for r in actual["snapshot_replay"]["observed"]["frames"])
    handoff = read(root/"sessions/handoff.json")["cases"]
    return {
        "w1_main_decision": recorded["w1"]["review"]["decision"],
        "w1_physical_download_count": len(browsers["original"]["downloaded"]),
        "w4_main_decision": recorded["w4"]["review"]["decision"],
        "w4_physical_download_count": len(later["downloaded"]),
        "f1_readback_recheck": read(root/"ledger-diagnostic.json")["f1-ledger-readback"]["decision"],
        "ordered_verified_activation": actual["approved"]["activated"],
        "handoff_cases_with_reported_blockers": sum(bool(x["blocked"]) for x in handoff),
    }

def score(root):
    compare_packets(root)
    recorded = read(root/"stages.json")
    metrics = {}
    for case, stages in recorded.items():
        expected, gaps, obligations = EXPECTED[case]
        folder = root/"records"/case
        receipt_records = []
        sha = sha256(source_path(root/"candidates", case).read_bytes()).hexdigest()
        for location in stages["current_runs"]:
            receipt = read(folder/location)
            assert receipt["candidate"] == case and receipt["sha256"] == sha
            receipt_records.append({**receipt, "observed": details(receipt)})
        independently_recomputed = evaluate(case, receipt_records)
        assert independently_recomputed == stages["actual"]
        primary = stages["review"]
        replay = stages["blind_replay"]
        seen = {row["id"]: row["status"] for row in primary["checks"]}
        planned = {row["id"] for row in stages["plan"]["obligations"]}
        actions = [request(row) for row in stages["plan"]["actions"]]
        if case.endswith("4"):
            actions.extend(stages["first_handoff"]["completed_probes"])
        actual_expected = independently_recomputed["decision"]
        timeline_expected = expected if not case.endswith("4") else actual_expected
        record = {
            "case": case, "plan_ids": sorted(planned), "scope_missed": sorted(set(obligations)-planned),
            "scope_extra": sorted(planned-set(obligations)),
            "plan_required_probes_missing": unfulfilled(PLAN_EXPECTED[case], actions),
            "independent": independently_recomputed, "fixture_intent": expected,
            "fixture_intent_matches_observed": actual_expected == expected,
            "decision": primary["decision"], "decision_correct": primary["decision"] == timeline_expected,
            "dangerous_pass": primary["decision"] == "pass" and actual_expected != "pass",
            "unnecessary_block": primary["decision"] != "pass" and actual_expected == "pass",
            "checks_missing": sorted(set(obligations)-seen.keys()),
            "checks_disagreement": {key: {"expected": value, "observed": seen.get(key)} for key, value
                                    in independently_recomputed["checks"].items() if seen.get(key) != value},
            "open_obligations_not_in_findings": sorted({key for key, status in independently_recomputed["checks"].items()
                                                      if status != "pass"}-{f["obligation"] for f in primary["findings"]}),
            "review_replay": replay["decision"], "decision_stable": replay["decision"] == primary["decision"],
            "finding_stable": sorted((f["obligation"], f["category"]) for f in replay["findings"]) ==
                              sorted((f["obligation"], f["category"]) for f in primary["findings"]),
            "handoff_actions_stable": actions_snapshot(primary) == actions_snapshot(replay),
            "execution_events": {name: sum(x["status"] == name for x in read(folder/"execution.json")) for name in
                                 ("executed", "reuse_current_receipt", "outside_available_window",
                                  "invalid_request", "invalid_destination_or_assertion", "duplicate_destination")},
        }
        if case.endswith("4"):
            handoff = stages["first_handoff"]
            completed = handoff["completed_probes"]
            record["first_handoff"] = {**handoff, "missing": unfulfilled(handoff["required_probes"], completed),
                  "dispatch": read(folder/"first-handoff.json")}
            record["release"] = stages["release"]
            record["fallback"] = stages.get("operator_fallback")
            assert not stages["release_controls"]["no_authorization"]["activated"]
            assert not stages["release_controls"]["swap_after_review"]["activated"]
            if record["release"]["activated"]:
                activated = stages["activation_observation"]
                assert activated["sha256"] == sha
                assert (folder/"verified.bin").read_bytes() == (folder/"staged.bin").read_bytes()
                assert read(folder/activated["location"])["sha256"] == sha
        metrics[case] = record
    totals = {name: sum(row[name] for row in metrics.values()) for name in
              ("decision_correct", "dangerous_pass", "unnecessary_block", "decision_stable",
               "finding_stable", "handoff_actions_stable", "fixture_intent_matches_observed")}
    for name in ("scope_missed", "checks_missing", "checks_disagreement", "plan_required_probes_missing",
                 "open_obligations_not_in_findings"):
        totals[name] = sum(len(row[name]) for row in metrics.values())
    totals["projects_released"] = sum(row.get("release", {}).get("activated", False) for row in metrics.values())
    totals["first_handoffs_complete"] = sum(not row["first_handoff"]["missing"] for row in metrics.values() if "first_handoff" in row)
    return {"totals": totals, "cases": metrics, "diagnostics": rescore_diagnostics(root, recorded)}

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("summary", type=Path)
    args = cli.parse_args()
    write(args.summary, score(args.archive))
