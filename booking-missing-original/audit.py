"""Recheck missing originals, new runs, preserved bytes and formal release decisions."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from targeted import APPROVAL, CASES, FILE, KEY, OBS, PATH, condition, digest, formal, read, write


def protected_evidence(pending, final, condition_id):
    approved = read(pending/APPROVAL)
    final_approval = read(final/APPROVAL)
    binding = condition(approved,condition_id)["run_binding"]
    assert condition(approved,condition_id) == condition(final_approval,condition_id)
    check_paths = [binding["original"].split("#")[0],binding["instruction"],
                   str(Path(binding["instruction"]).with_name("frozen-plan.json")),"plan.json"]
    if condition_id == KEY:
        check_paths.append(FILE)
    for name in check_paths:
        assert (pending/"submission"/name).read_bytes() == (final/"submission"/name).read_bytes(), name
    permit = binding["execution_approval"]
    assert digest(final/permit["file"]) == digest(pending/permit["file"]) == permit["sha256"]
    assert read(pending/"submission"/OBS)["conditions"][condition_id] == read(final/"submission"/OBS)["conditions"][condition_id]
    return binding


def verify(archive, case, missing, skill):
    area = archive/case
    pending = area/"pending/release"
    waiting = area/"waiting-for-original/release"
    final = area/"final/release"
    control = archive/"controls"/case/"release"
    exec_area = area/"new-execution"
    actual = read(area/"result.json")

    lookup = read(area/"lookup.json")
    paths = read(area/"availability-policy.json")["search_roots"]
    files = sorted(file for path in paths for file in (area/path).rglob("*") if file.is_file())
    hashes = {digest(file):str(file.relative_to(area)) for file in files}
    assert lookup["files_examined"] == len(files)
    assert lookup["new_browser_invocations"] == 0
    original = read(pending/APPROVAL)
    retained = PATH if missing == KEY else KEY
    for check in (missing,retained):
        binding = condition(original,check)["run_binding"]
        pin = original["captures"][binding["original"].split("#")[0]]
        found = lookup["condition_originals"][check]
        assert found == {"required_run":binding["run_id"],"required_original_sha256":pin,
                         "matched_file":hashes.get(pin)}
        assert (pin in hashes) is (check == retained)
    if missing == KEY:
        earlier = area/"available-archive"
        assert digest(earlier/FILE) == original["captures"][FILE]
        old_action = read(earlier/"earlier-run.json")["action"]
        assert old_action["assertion"]["receipt"] == {"filename":"receipt.txt"}
    else:
        assert lookup["alternatives"]["retained-download-run"]["approved_action_conditions"] == [KEY]
        assert lookup["alternatives"]["alternate-browser.json"]["environment"] != original["scope"]["environment"]

    root = exec_area/"submission"
    execution = read(exec_area/"execution.json")
    assert execution["native_calls"] == actual["native_calls"] == 1
    assert execution["tested_condition"] == actual["condition_retested"] == missing
    assert execution["browser_candidate_sha256"] == digest(archive/execution["browser_candidate"])
    assert execution["browser_candidate_sha256"] == original["scope"]["candidate"]
    frozen = read(root/"frozen-plan.json")
    action = read(root/"instruction.json")["action"]
    approved = read(exec_area/"approval-event.json")
    raw = read(root/action["destination"])
    assert list(frozen["conditions"]) == list(action["assertion"]["conditions"]) == [missing]
    assert frozen["frozen_action"] == action == raw["action"]
    assert frozen["approval_event_sha256"] == digest(exec_area/"approval-event.json")
    assert approved["instruction_sha256"] == digest(root/"instruction.json")
    assert approved["at_ns"] < frozen["frozen_at_ns"] <= raw["execution_gate"]["checked_at_ns"] <= raw["started_at_ns"]
    assert raw["started_at_ns"] < raw["execution_gate"]["expires_at_ns"]
    gates = read(exec_area/"gates.json")
    assert gates["before_approval"]["exit"] != 0 and gates["calls_before_approval"] == 0
    if missing == PATH:
        assert action["tool"] == "keyboard" and "artifact" not in raw and "downloaded" not in raw["observed"]
        assert not (root/"downloads").exists()
    else:
        assert action["tool"] == "browser_download"
        assert digest(root/FILE) == raw["artifact"]["sha256"]
    new = condition(read(final/APPROVAL),missing)["run_binding"]
    assert new["run_id"] == actual["new_run"] != lookup["condition_originals"][missing]["required_run"]
    assert new["run_id"] == raw["W-KEY" if missing == KEY else "W-PATH"]["run_id"]
    preserved = protected_evidence(pending,final,retained)
    assert preserved["run_id"] == actual["reused_run"]
    for name,release,code in (("baseline_control",control,0),("before_retest",pending,1),
                              ("approved_but_no_original",waiting,1),("after_retest",final,0)):
        assert actual[name]["exit_code"] == code
        assert actual[name]["snapshot_created"] == (release/"verified/payload").exists() == (code == 0)
        if skill is not None:
            with TemporaryDirectory(prefix="booking-missing-audit-") as folder:
                isolated = Path(folder).resolve()/"release"
                shutil.copytree(release,isolated,ignore=shutil.ignore_patterns("verified"))
                assert formal(skill,isolated) == actual[name], (case,name)
    return {"retested":missing,"reused":retained,"new_run":actual["new_run"],"reused_run":actual["reused_run"],
            "blocked_while_original_unavailable":True,"released":True,"native_calls":actual["native_calls"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--skill",type=Path,help="rerun only the formal gate on archive copies")
    args = parser.parse_args()
    archive = args.archive.resolve()
    skill = args.skill.resolve() if args.skill else None
    write(archive/"audit.json",{case:verify(archive,case,missing,skill) for case,missing in CASES.items()})
