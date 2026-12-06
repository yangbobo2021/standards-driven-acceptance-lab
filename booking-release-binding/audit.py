"""Audit original bytes, fault diagnostics and per-condition restoration."""
import argparse
from pathlib import Path

from replay import APPROVAL, CASES, CLOSED, KEY, KEYBOARD, OBS, PATH, PERMIT, RUN, VARIANTS, condition, digest, read, write


def audit(archive):
    saved = read(archive/"results.json")
    rows = {}
    for case in CASES:
        prior = CLOSED/case
        closure = read(prior/"closure.json")
        rows[case] = {}
        for variant,(key,diagnostic) in VARIANTS.items():
            area = archive/case/variant
            release = area/"release"
            root = release/"submission"
            actual = read(area/"result.json")
            assert actual == saved["cases"][case][variant]
            formal = actual["formal_gate"]
            assert formal["exit_code"] == int(variant != "control")
            assert formal["snapshot_created"] == (release/"verified/payload").exists() == (variant == "control")
            if diagnostic:
                assert diagnostic in formal["stderr"]
            approval = read(release/APPROVAL)
            observed = read(root/OBS)["conditions"]
            if variant == "control":
                bindings = ((KEY,"receipt",prior,RUN,closure["retested"]["run_id"]),
                            (PATH,"keyboard",prior/"historical-run",KEYBOARD,closure["reused"]["run_id"]))
                for binding_key,label,original,fixture_file,expected_run in bindings:
                    binding = condition(approval,binding_key)["run_binding"]
                    assert binding["run_id"] == observed[binding_key]["run_id"] == expected_run
                    assert approval["captures"][fixture_file] == digest(root/fixture_file)
                    permit = release/f"run-approvals/{label}.json"
                    assert digest(permit) == digest(original/PERMIT) == binding["execution_approval"]["sha256"]
                    for file in ("instruction.json","frozen-plan.json"):
                        assert (root/"execution"/label/file).read_bytes() == (original/"submission"/file).read_bytes()
                assert (root/KEYBOARD).read_bytes() == (prior/"historical-run/submission"/RUN).read_bytes()
                assert (root/RUN).read_bytes() == (prior/"submission"/RUN).read_bytes()
            elif variant == "old_coherent":
                assert observed[KEY]["run_id"] == read(root/RUN)["W-KEY"]["run_id"] == closure["reused"]["run_id"]
                assert observed[KEY]["run_id"] != condition(approval,KEY)["run_binding"]["run_id"]
            elif variant == "old_run_authorized_for_receipt":
                assert condition(approval,KEY)["run_binding"]["run_id"] == observed[KEY]["run_id"]
            if "restoration" in actual:
                assert actual["restoration"]["native_calls"] == actual["restoration"]["result"]["exit_code"] == 0
            rows[case][variant] = {"exit":formal["exit_code"],"affected":key,
                                   "restored_without_execution":"restoration" in actual,
                                   "snapshot":formal["snapshot_created"]}
    compat = read(archive/"previous-scope-checks.json")
    assert saved["native_calls"] == 0
    return {"cases":rows,"non_execution_review":saved["reviewed_evidence"],
            "scope_compatibility":{"original_cases":len(compat["cases"]),"controls":len(compat["controls"])}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.archive))
