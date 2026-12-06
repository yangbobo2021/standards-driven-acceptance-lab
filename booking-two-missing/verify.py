"""Replay the release decisions and independently reconcile the two execution scopes."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from sequential import APPROVAL, FILE, KEY, OBS, PATH, SEQUENCE, condition, digest, formal, per_condition, protected_evidence, read, write


def replay_gate(skill, release, expected, home):
    location = home/"release"
    shutil.copytree(release,location,ignore=shutil.ignore_patterns("verified"))
    result = formal(skill,location)
    assert result == expected, (release.name,result,expected)


def audit(skill, archive):
    saved = read(archive/"results.json")
    kept = {}
    with TemporaryDirectory(prefix="booking-double-missing-audit-") as tmp:
        home = Path(tmp).resolve()
        replay_gate(skill,archive/"control/release",saved["control"],home/"control")
        for name, _, key in SEQUENCE:
            area = archive/name
            root = area/"new-execution/submission"
            item = read(area/"result.json")
            assert item == saved["rounds"][name]
            lookup = read(area/"lookup.json")
            approval = read(area/"pending/release"/APPROVAL)
            paths = read(area/"availability-policy.json")["search_roots"]
            files = sorted(f for source in paths for f in (area/source).rglob("*") if f.is_file())
            hashes = {digest(path):str(path.relative_to(area)) for path in files}
            assert lookup["files_examined"] == len(files) and lookup["new_browser_invocations"] == 0
            missing = []
            for item_key in (KEY,PATH):
                mapped = condition(approval,item_key)["run_binding"]
                pin = approval["captures"][mapped["original"].split("#")[0]]
                assert lookup["condition_originals"][item_key] == {
                    "required_run":mapped["run_id"],"required_original_sha256":pin,"matched_file":hashes.get(pin)}
                if pin not in hashes:
                    missing.append(item_key)
            assert missing == ([KEY,PATH] if name == "round-1" else [PATH])

            execution = read(root.parent/"execution.json")
            request = read(root/"instruction.json")
            event = read(root.parent/"approval-event.json")
            frozen = read(root/"frozen-plan.json")
            assert list(request["action"]["assertion"]["conditions"]) == list(frozen["conditions"]) == [key]
            assert event["instruction_sha256"] == digest(root/"instruction.json")
            assert frozen["approval_event_sha256"] == digest(root.parent/"approval-event.json")
            assert execution["native_calls"] == item["native_calls"] == 1
            assert execution["browser_candidate_sha256"] == digest(archive/execution["browser_candidate"])
            assert execution["browser_candidate_sha256"] == approval["scope"]["candidate"]
            receipt = read(root/request["action"]["destination"])
            assert event["at_ns"] < frozen["frozen_at_ns"] <= receipt["execution_gate"]["checked_at_ns"]
            assert receipt["execution_gate"]["checked_at_ns"] <= receipt["started_at_ns"] < receipt["execution_gate"]["expires_at_ns"]
            assert read(root.parent/"gates.json")["calls_before_approval"] == 0
            if key == PATH:
                assert "artifact" not in receipt and not (root/"downloads").exists()

            phase = {"pending":(item["before"],1),"waiting-for-original":(item["approved_but_no_original"],1),
                     "final":(item["after"],int(name == "round-1"))}
            for kind,(result,code) in phase.items():
                release = area/kind/"release"
                assert result["exit_code"] == code
                assert result["snapshot_created"] == (release/"verified/payload").exists() == (code == 0)
                replay_gate(skill,release,result,home/name/kind)
            final = area/"final/release"
            assert item["conditions"] == per_condition(skill,final)
            assert item["before_conditions"] == per_condition(skill,area/"pending/release")
            assert item["conditions"][key]["status"] == "pass"
            kept[name] = {"tested":key,"run_id":item["new_run"],"after":item["after"]["exit_code"],
                          "condition_states":{k:v["status"] for k,v in item["conditions"].items()},
                          "native_calls":item["native_calls"]}

        first = archive/"round-1/final/release"
        final = archive/"round-2/final/release"
        reused = protected_evidence(first,final,KEY)
        assert reused["run_id"] == kept["round-1"]["run_id"]
        assert reused["run_id"] != kept["round-2"]["run_id"]
        assert read(final/"submission"/OBS)["conditions"][PATH]["run_id"] == kept["round-2"]["run_id"]

        # Test that the published final pass still depends on the first receipt.
        removed = home/"without-first-receipt/release"
        shutil.copytree(final,removed,ignore=shutil.ignore_patterns("verified"))
        (removed/"submission"/FILE).unlink()
        required = formal(skill,removed)
        conditions = per_condition(skill,removed)
        assert required["exit_code"] == 1 and not required["snapshot_created"]
        assert conditions[KEY]["status"] == "blocked" and conditions[PATH]["status"] == "pass"
    return {"rounds":kept,"preserved_receipt_run":reused["run_id"],
            "formal_gate_without_first_receipt":required,
            "only_scripted_verification":True,"browser_calls_during_audit":0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.skill.resolve(),args.archive.resolve()))
