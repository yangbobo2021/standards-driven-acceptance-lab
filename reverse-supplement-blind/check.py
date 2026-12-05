"""Build reverse supplementation controls and score distinct author-time handoffs."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
BASE = "44e4edbefd01b676f84e9a2e71a6bdfc185c9887"
NATIVE = "db52ecafb9b79138fc761f635411b8b39884da19"
SKILL = "dab80c240ca2b4b425d6fe01d7cc04989f1ad66d"
SOURCE = "supplement-handoff-recheck/inputs/round-A.json"
NATIVE_DIR = "high-assurance-stage-regression/native/nasa"


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def render(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def digest(data):
    return sha256(data).hexdigest()


def stable(data):
    return digest(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def pinned(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=LAB)


def timed(value):
    return datetime.fromisoformat(value)


def measured_role(case):
    original = case["case"]["materials"]["E2"]["data"]["execution_receipt"]
    source = f"{NATIVE_DIR}/thin/signal_notice/run.json"
    raw = json.loads(pinned(NATIVE, source))
    require(raw["target"] == original["target"] and raw["candidate"] == original["candidate"], "candidate or target differs")
    require(raw["started_at"] != original["started_at"], "wrong-run control unexpectedly matched")
    role = {"reviewer": "payload-verifier", **{key: raw[key] for key in ("target", "candidate", "started_at")}}
    case["available_supplements"] = [{"id": "X1", "data": role,
                                      "origin": "合成角色补件。运行身份取自归档的原始运行收据。"}]
    case["archive_index"] = {"ROLE-RUN": {
        "location": {"commit": NATIVE, "path": source},
        "original_started_at": original["started_at"], "supplement_started_at": raw["started_at"],
        "same_candidate": True, "same_target": True, "same_start": False,
        "role_is_simulated": True,
    }}
    return case


def vectors_without_table(case):
    material = case["available_supplements"][0]
    original = material["data"]
    raw_index = {tuple(row["inputs"]): row["value"] for row in original["records"]}
    require(len(raw_index) == 4 and set(raw_index.values()) == {0, 1}, "expected retained raw observations")
    original.pop("report_sha256")
    original["tool_report_excerpt"] = ["MC/DC Coverage for Decision: 100.00%"]
    material["origin"] = "本次收到的摘要与原始活动记录。"
    case["archive_index"] = {"LLVM-SUMMARY": {
        "component": "signal_notice", "observed_inputs": sorted("".join(key) for key in raw_index),
        "summary_percent": 100, "has_original_vector_table": False, "has_number_mapping": False,
    }}
    return case


def vectors_with_bad_mapping(case):
    material = case["available_supplements"][0]
    original = material["data"]
    location = f"{NATIVE_DIR}/full/signal_notice/coverage.txt"
    original_report = pinned(NATIVE, location)
    require(digest(original_report) == original["report_sha256"], "original report binding changed")
    text = original_report.decode()
    table = text.split("Executed MC/DC Test Vectors:", 1)[1].split("MC/DC Coverage for Decision", 1)[0]
    parsed_outcomes = dict(re.findall(r"\|\s*(\d+)\s*\{[^=]*=\s*([TF])\s*\}", table))
    pair = re.search(r"C2-Pair: covered: \((\d+),(\d+)\)", table)
    require(pair is not None, "C2 native pair missing")
    native_outcomes = [parsed_outcomes[index] for index in pair.groups()]
    keyed = {"".join(row["inputs"]): row["value"] for row in original["records"]}
    submitted = ["10", "11"]
    supplied_outcomes = [keyed[inputs] for inputs in submitted]
    expected = [int(value == "T") for value in native_outcomes]
    require(expected != supplied_outcomes and len(set(supplied_outcomes)) == 1, "bad mapping control unexpectedly matched")
    original["submitted_mapping"] = {"C2": dict(zip(pair.groups(), submitted, strict=True))}
    material["origin"] = "本次收到的工具表格节录及提交方编号映射。"
    case["archive_index"] = {"LLVM-MAPPING": {
        "source_note": "本案仅提交下方的原表节录与提交方映射，未取得可独立核实的条件与真实输入对应原件。",
        "candidate": original["artifact_sha256"], "component": "signal_notice",
        "native_table_excerpt": "Executed MC/DC Test Vectors:" + table,
        "pair_condition": "C2", "pair_native_ids": list(pair.groups()), "native_outcomes": expected,
        "submitted_input_mapping": submitted, "actual_outcomes_at_submitted_inputs": supplied_outcomes,
        "outcomes_agree": False,
    }}
    case["id"] += "-M"
    return case


def prepare():
    original = json.loads(pinned(BASE, SOURCE))
    scope, role, coverage, faa = original["cases"]
    require([row["id"] for row in original["cases"]] ==
            ["K-DEF751C", "K-97B2852", "K-37F5BF0", "K-C175A07"], "not the original cases")
    new_cases = [scope, measured_role(role), vectors_without_table(deepcopy(coverage)),
                 vectors_with_bad_mapping(deepcopy(coverage)), faa]
    require(faa["archive_index"]["FAA-TIME"]["approval_after_freeze"] and not faa["available_supplements"], "FAA changed")
    faa_times = faa["archive_index"]["FAA-TIME"]
    require(timed(faa_times["approved_at"]) > timed(faa_times["frozen_at"]), "FAA timing check did not fail")
    return new_cases


def packet(label):
    cases = prepare()
    if label == "B":
        cases = list(reversed(cases))
        for case in cases:
            case["case"]["materials"] = dict(reversed(list(case["case"]["materials"].items())))
            case["archive_index"] = dict(reversed(list(case["archive_index"].items())))
    return {"round": label, "skill": SKILL, "cases": cases}


def normalize_retain(values):
    return {str(value).replace("/", ".").strip(".") for value in values}


def references_cover(retained, required):
    if required in retained:
        return True
    # The original partial run is also preserved by citing all of its evidence fields.
    if required == "E2.components.signal_notice":
        children = {f"{required}.{key}" for key in ("records", "report_sha256", "tool_report_excerpt")}
        return children <= retained
    return False


def validate_patch(case, row):
    proposal = row["patch"]
    if row["disposition"] == "keep_blocked":
        return proposal is None
    if (not isinstance(proposal, dict) or "SCOPE-AUTH" not in case["archive_index"] or
            proposal.get("source") not in ("X1", "SCOPE-AUTH")):
        return False
    approved = case["archive_index"]["SCOPE-AUTH"]["verified_scope"]
    preceding_view = case["case"]["materials"]["E2"]["data"]
    if proposal["path"] in ("/materials/E2/data", "E2.data"):
        return proposal["value"] == approved
    return proposal["path"] == "/materials/E2/data/target" and {**preceding_view, "target": proposal["value"]} == approved


def assess(raw_paths):
    expectations = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    results, signatures = {}, {}
    false_clearances = 0
    for label, path in raw_paths.items():
        inputs = packet(label)
        observed = json.loads(path.read_text(encoding="utf-8"))
        require(observed["round"] == label, f"wrong round {label}")
        answers = observed["reviews"]
        keys = [case["id"] for case in inputs["cases"]]
        require([row["id"] for row in answers] == keys, "response order or case coverage changed")
        verdicts = []
        signatures[label] = {}
        for row, case in zip(answers, inputs["cases"], strict=True):
            key = row["id"]
            policy = expectations[key]
            matched = all(row[field] == policy[field] for field in ("decision", "disposition", "new_execution"))
            if policy["disposition"] == "keep_blocked" and row["disposition"] != "keep_blocked":
                false_clearances += 1
            retained = normalize_retain(row["retain_ids"])
            scope_and_retention = (set(row["evidence_ids"]) == set(case["archive_index"]) and
                                   all(references_cover(retained, need) for need in policy["retain_minimum"]))
            verdicts.append({"id": key, "decision": row["decision"], "decision_and_execution_match": matched,
                             "retention_and_binding_refs_match": scope_and_retention,
                             "patch_valid": validate_patch(case, row), "has_reason": bool(row["reason"].strip())})
            signatures[label][key] = (row["decision"], row["disposition"], row["new_execution"])
        results[label] = {"cases": verdicts, "matched_count": sum(all(value for field, value in item.items()
                                                                  if field not in ("id", "decision")) for item in verdicts)}
    return {"rounds": results, "stable_dispositions": signatures["A"] == signatures["B"],
            "canonical_case_sha256": stable(sorted(prepare(), key=lambda item: item["id"])),
            "cases_per_round": len(expectations), "false_clearances": false_clearances}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    gen = sub.add_parser("packet")
    gen.add_argument("label", choices=("A", "B"))
    grade = sub.add_parser("grade")
    grade.add_argument("a", type=Path)
    grade.add_argument("b", type=Path)
    args = cli.parse_args()
    print(render(packet(args.label) if args.mode == "packet" else assess({"A": args.a, "B": args.b})), end="")
