"""Check archived input bytes, actions and fresh-session outputs without running a model."""
import argparse
import base64
from pathlib import Path

from recheck import CASES, PREVIOUS, RECEIPT_HASH, candidate_check, digest, execution_check, read, source, write

EXPECTED_BLOCKS = {
    "f4-missing-approval": "required: --execution-approval",
    "w4-missing-freeze": "file must exist within the submission root",
    "n4-same-time": "approval strictly before freeze",
    "w5-missing-approval": "required: --execution-approval",
    "w5-missing-freeze": "file must exist within the submission root",
}


def check_session(archive, key):
    folder = archive/"sessions"
    packet = folder/f"{key}.input.json"
    meta = read(folder/f"{key}.meta.json")
    assert meta["input_sha256"] == digest(packet.read_bytes()) and meta["tools"] == []
    return read(packet)[0], read(folder/f"{key}.json")["cases"][0]


def check_index(archive, index, skill):
    assert index["execution_review_script"]["exit"] == 0
    verified = index["execution_review_script"]["output"]
    assert verified["status"] == "verified"
    assert set(index["original_files"]) == {"approval", "instruction", "freeze", "run"}
    for key, entry in index["original_files"].items():
        raw = (archive/entry["path"]).read_bytes()
        assert digest(raw) == entry["sha256"] == verified["files"][key]["sha256"]
        assert raw == entry["original_utf8"].encode()
        assert entry["path"] == verified["files"][key]["path"]
    if skill:
        paths = {key: archive/ref["path"] for key, ref in verified["files"].items()}
        again = execution_check(skill, paths["instruction"].parent, paths["run"], paths["approval"],
                                verified["files"]["approval"]["sha256"], verified["scope"])
        assert again["exit"] == 0
        assert all(again["output"]["files"][key]["sha256"] == entry["sha256"]
                   for key, entry in verified["files"].items())
    return len(index["original_files"])


def audit(archive, skill):
    cases = {}
    original_count = 0
    for case in CASES:
        packet, response = check_session(archive, f"{case}-review")
        before = read(PREVIOUS/"cases"/case/"stages.json")
        identity = read(archive/case/"candidate-verification.json")
        assert identity["exit"] == 0 and packet["candidate_identity"] == identity["output"]
        assert identity["output"]["actual_sha256"] == digest(source(case).read_bytes())
        if skill:
            assert candidate_check(skill, source(case), packet["project"]["sha256"]) == identity
        count = sum(check_index(archive, index, skill) for index in packet["execution_original_index"])
        original_count += count
        assert count == 4 * len(before["new_evidence"])
        if case.startswith("n"):
            plan_packet, plan = check_session(archive, f"{case}-plan")
            assert plan_packet["candidate_identity"] == identity["output"]
            assert packet["plan"] == plan
        cases[case] = {"previous":before["combined_review"]["decision"], "current":response["decision"],
                       "candidate_sha256":identity["output"]["status"], "execution_originals_delivered":count,
                       "review_checks":{row["id"]:row["status"] for row in response["checks"]}}

    packet, response = check_session(archive, "w5-review")
    result = read(archive/"w5-pass/result.json")
    assert result["native_calls"] == 1 and result["gate"]["exit"] == 0
    original_count += check_index(archive, packet["execution_original_index"][0], skill)
    file = packet["actual_evidence"][0]
    assert file == result["downloaded_original"]
    original = archive/file["path"]
    assert original.name == "receipt.txt"
    assert original.read_bytes() == base64.b64decode(file["raw_base64"], validate=True)
    assert digest(original.read_bytes()) == file["sha256"] == RECEIPT_HASH
    evidence = response["checks"]
    paired = {}
    for case, phase in (("n3", "plan"), ("w5", "review")):
        matched, answer = check_session(archive, f"{case}-{phase}-skill-only")
        primary, _ = check_session(archive, f"{case}-{phase}")
        assert matched == primary
        paired[case] = answer
    cases["w5"] = {"current":response["decision"], "skill_only":paired["w5"]["decision"], "bytes":original.stat().st_size, "artifact_sha256":RECEIPT_HASH,
                   "download_checks":[row for row in evidence if row["id"] == "W-KEY"],
                   "cites_exact_file":any(file["path"] in ref for row in evidence for ref in row["evidence"])}

    rejections = {}
    for name, reason in EXPECTED_BLOCKS.items():
        result = read(archive/name/"result.json")
        assert result["gate"]["exit"] != 0 and reason in result["gate"]["stderr"]
        assert result["native_calls"] == 0 and not result["created_run"] and not result["created_downloads"]
        assert not (archive/name/"submission/downloads").exists()
        action = read(archive/name/"submission/instruction.json")["action"]
        assert not (archive/name/"submission"/action["destination"]).exists()
        rejections[name] = {"exit":result["gate"]["exit"], "native_calls":result["native_calls"]}

    controls = read(archive/"controls.json")
    cases["controls"] = {name:result["exit"] for name, result in controls.items()}
    assert {name for name, result in controls.items() if result["exit"] == 0} == {"verified", "past_valid_window"}
    old = read(archive/"previous-gate-regression.json")
    legacy = {}
    for group, field in (("release","verified"),("retest","executed"),("repair","written")):
        legacy[group] = [sum(row[field] for row in old[group].values()), len(old[group])]
    assert legacy == {"release":[3,14],"retest":[1,10],"repair":[1,4]}
    return {"cases":cases, "execution_originals_delivered":original_count, "zero_execute":rejections,
            "previous_gate_regression":legacy}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--skill", type=Path, help="rerun the current Skill checks on the archived originals")
    args = cli.parse_args()
    write(args.archive/"audit.json", audit(args.archive.resolve(), args.skill.resolve() if args.skill else None))
