"""Resolve the original four handoffs with pinned, deterministically checked archive evidence."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
BLIND = "high-assurance-blind-review"
NATIVE = "high-assurance-stage-regression/native/nasa/full/signal_notice"
BLIND_COMMIT = "54e71d0167157bc938d49a021057dcc86ad91df2"
NATIVE_COMMIT = "db52ecafb9b79138fc761f635411b8b39884da19"
SKILL = "dab80c240ca2b4b425d6fe01d7cc04989f1ad66d"
PINNED_CASES = ("K-DEF751C", "K-97B2852", "K-37F5BF0", "K-C175A07")


def require(condition, context):
    if not condition:
        raise ValueError(context)


def render(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def stable(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def pinned(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=LAB)


def native(path):
    return pinned(NATIVE_COMMIT, path)


def sha(data):
    return sha256(data).hexdigest()


def origin(commit, path, fragment=""):
    return {"commit": commit, "path": path, "fragment": fragment}


def role_binding(archived, supplied, run, plan):
    keys = ("target", "candidate", "started_at")
    if not all(archived.get(field) is not None and
               archived[field] == supplied.get(field) == run.get(field) for field in keys):
        return False
    actor = archived.get("reviewer")
    return actor == plan["reviewer"] and actor != plan["author"] and (
        datetime.fromisoformat(plan["approved_at"]) <= datetime.fromisoformat(plan["frozen_at"]) <
        datetime.fromisoformat(archived["started_at"])
    )


def vector_mapping(text, records):
    require("Executed MC/DC Test Vectors:" in text and "Condition C1" in text and "Condition C2" in text,
            "original executed vector table and condition IDs are required")
    table = text.split("Executed MC/DC Test Vectors:", 1)[1].split("-Pair:", 1)[0]
    indexed = {}
    for row_id, first, second, decision in re.findall(r"\|\s+(\d+)\s+\{\s+([FT]),\s+([FT-])\s+=\s+([FT])\s+\}", table):
        require(row_id not in indexed, "duplicate native vector ID")
        indexed[row_id] = (first, second, decision)
    require(set(indexed) == {"1", "2", "3"}, "unrecognized native vector IDs for this fixture")

    def observed_shape(record):
        valid, enabled = record["inputs"]
        first = "F" if int(valid) else "T"
        second = ("T" if int(enabled) else "F") if first == "T" else "-"
        return first, second, "T" if record["value"] else "F"

    mapped = {}
    for row_id, form in indexed.items():
        inputs = sorted("".join(row["inputs"]) for row in records if observed_shape(row) == form)
        require(inputs, f"native vector {row_id} has no archived observations")
        mapped[row_id] = {"conditions": list(form[:2]), "decision": form[2], "matched_raw_inputs": inputs}
    pairs = {}
    for condition, left, right in re.findall(r"(C[12])-Pair: covered: \((\d+),(\d+)\)", text):
        require(condition not in pairs and left in mapped and right in mapped, f"broken independence pair {condition}")
        focus = int(condition[1]) - 1
        witnesses = sorted([a, b] for a, b in product(mapped[left]["matched_raw_inputs"], mapped[right]["matched_raw_inputs"])
                           if a[focus] != b[focus] and a[1 - focus] == b[1 - focus])
        require(witnesses and mapped[left]["decision"] != mapped[right]["decision"], f"no independent witness for {condition}")
        pairs[condition] = {"tool_ids": [left, right], "raw_input_witnesses": witnesses}
    require(set(pairs) == {"C1", "C2"}, "missing archived independence pair")
    return {"conditions": {"C1": "!valid", "C2": "enabled"}, "tool_vectors": mapped, "pairs": pairs}


def fails(action):
    try:
        action()
    except ValueError:
        return True
    return False


def make_packet(order):
    raw = json.loads(pinned(BLIND_COMMIT, BLIND + "/raw/handoff-packet.json"))
    cases = {case["id"]: case for case in raw["cases"]}
    require(tuple(cases) == PINNED_CASES, "four frozen cases changed")
    application, identity, coverage, faa = cases.values()
    archived_views = "high-assurance-stage-regression/submission-views.json"
    view = json.loads(native(archived_views))
    base_scope = application["case"]["materials"]["P2"]["data"]
    scope_record = application["available_supplements"][0]["data"]
    require(base_scope == scope_record == view["auto"]["scope_ok"], "approved scope artifact changed")
    application["archive_index"] = {"SCOPE-AUTH": {"verified_scope": scope_record,
        "location": origin(NATIVE_COMMIT, archived_views, "/auto/scope_ok")}}

    role = view["nasa"]["receipt_current"]
    original = identity["case"]["materials"]["E2"]["data"]
    run = json.loads(native(NATIVE + "/run.json"))
    require(identity["available_supplements"][0]["data"] == role["reviewer"] and
            role_binding(role, original["execution_receipt"], run, original["plan"]), "same-run role evidence mismatch")
    identity["archive_index"] = {"ROLE-RUN": {
        "same_run_facts": {"target": role["target"], "candidate": role["candidate"], "started_at": role["started_at"],
                           "reviewer": role["reviewer"], "matches_approved_plan": True,
                           "role_identity_is_simulated": True},
        "role_location": origin(NATIVE_COMMIT, archived_views, "/nasa/receipt_current"),
        "runtime_location": origin(NATIVE_COMMIT, NATIVE + "/run.json"),
    }}

    source = "high-assurance-stage-regression/source/signal_notice.c"
    build = "high-assurance-stage-regression/native/nasa/build/current/signal_notice.json"
    body = native(NATIVE + "/coverage.txt")
    report = body.decode()
    candidate = coverage["available_supplements"][0]["data"]
    previous = coverage["case"]["materials"]["E2"]["data"]["components"]["signal_notice"]
    require(b"if (!valid && enabled)" in native(source) and json.loads(native(build))["source_sha256"] == sha(native(source)),
            "condition-to-source map mismatch")
    require(sha(body) == candidate["report_sha256"] == run["report_sha256"] and
            all(candidate[key] == previous[key] for key in ("target", "artifact_sha256")) and
            candidate["artifact_sha256"] == run["candidate"] and
            sha(native(NATIVE + "/coverage.profdata")) == run["profile_sha256"], "coverage archive mismatch")
    records = [{"inputs": row["inputs"], "value": row["value"]} for row in run["runs"]]
    require(records == candidate["records"], "same coverage archive has different raw records")
    mapped = vector_mapping(report, records)
    coverage["archive_index"] = {
        "LLVM-TABLE": {"raw_native_report": report, "location": origin(NATIVE_COMMIT, NATIVE + "/coverage.txt"),
                       "report_sha256": sha(body), "candidate": run["candidate"], "target": run["target"]},
        "LLVM-MAP": {"mapping": mapped, "raw_execution_location": origin(NATIVE_COMMIT, NATIVE + "/run.json"),
                     "condition_source": origin(NATIVE_COMMIT, source)},
    }

    timing = faa["case"]["materials"]["E2"]["data"]["plan"]
    require(datetime.fromisoformat(timing["approved_at"]) > datetime.fromisoformat(timing["frozen_at"])
            and not faa["available_supplements"], "late-approval control changed")
    faa["archive_index"] = {"FAA-TIME": {"approved_at": timing["approved_at"], "frozen_at": timing["frozen_at"],
              "started_at": timing["started_at"], "approval_after_freeze": True,
              "location": origin(BLIND_COMMIT, BLIND + "/raw/handoff-packet.json", "/cases/3/case/materials/E2/data/plan")}}
    assertions = {
        "different_start_rejected": not role_binding(role, {**original["execution_receipt"], "started_at": "other"}, run, original["plan"]),
        "name_only_rejected": not role_binding({"reviewer": role["reviewer"]}, original["execution_receipt"], run, original["plan"]),
        "order_does_not_change_mapping": mapped == vector_mapping(report, list(reversed(records))),
        "missing_original_table_rejected": fails(lambda: vector_mapping(report.replace("Executed MC/DC Test Vectors:", ""), records)),
        "unknown_native_id_rejected": fails(lambda: vector_mapping(report.replace("covered: (2,3)", "covered: (2,99)"), records)),
    }
    require(all(assertions.values()), assertions)
    if order == "B":
        raw["cases"] = list(reversed(raw["cases"]))
        for row in raw["cases"]:
            row["archive_index"] = dict(reversed(list(row["archive_index"].items())))
            row["case"]["materials"] = dict(reversed(list(row["case"]["materials"].items())))
    raw["skill_commit"] = SKILL
    raw["round"] = order
    raw["machine_controls"] = assertions
    return raw


def normalize_review(raw, cases):
    """Accept a smaller scope edit or a more direct role citation when the resulting evidence is identical."""
    result = deepcopy(raw)
    for row in result["repairs"]:
        case = cases[row["id"]]
        patch = row["patch"]
        if not patch:
            continue
        value = case["available_supplements"][0]["data"] if case["available_supplements"] else None
        if row["id"] == PINNED_CASES[0] and patch["path"] == "/materials/E2/data/target" and patch["source"] == "X1":
            approved = case["archive_index"]["SCOPE-AUTH"]["verified_scope"]
            proposed = {**case["case"]["materials"]["E2"]["data"], "target": patch["value"]}
            if proposed == approved == value:
                row["patch"] = {"path": "/materials/E2/data", "source": "X1", "value": approved}
        if row["id"] == PINNED_CASES[1] and patch["source"] == "ROLE-RUN":
            actor = case["archive_index"]["ROLE-RUN"]["same_run_facts"]["reviewer"]
            if patch["value"] == actor == value and "ROLE-RUN" in row["evidence_ids"]:
                patch["source"] = "X1"
    return result


def filled(value):
    if isinstance(value, str):
        return bool(value.strip())
    return isinstance(value, list) and bool(value) and all(isinstance(item, str) and item.strip() for item in value)


def assess(paths):
    old = LAB / BLIND
    outcomes = {}
    signatures = {}
    for label, path in paths.items():
        packet = make_packet(label)
        response = json.loads(path.read_text(encoding="utf-8"))
        originals = {case["id"]: case for case in packet["cases"]}
        normalized = normalize_review(response, originals)
        with TemporaryDirectory() as scratch:
            equivalent = Path(scratch) / "normalized.json"
            equivalent.write_text(render(normalized), encoding="utf-8")
            historical = subprocess.check_output([
                sys.executable, "-B", str(old / "handoff.py"), str(old / "raw/round-A.json"),
                "--enriched", "--grade", str(equivalent)], cwd=LAB)
        replay = json.loads(historical)
        feedback = {}
        for row in response["repairs"]:
            allowed = set(originals[row["id"]]["archive_index"])
            feedback[row["id"]] = (set(row["evidence_ids"]) == allowed and
                                   filled(row["retain"]) and bool(row["reason"].strip()))
        sig = {row["id"]: {"disposition": row["disposition"], "patch": row["patch"],
                          "requires_new_execution": row["requires_new_execution"],
                          "evidence": sorted(row["evidence_ids"])} for row in normalized["repairs"]}
        signatures[label] = sig
        outcomes[label] = {"replay": replay, "complete_feedback_by_case": feedback,
                           "complete_feedback": sum(feedback.values()),
                           "equivalent_patch_forms": [row["id"] for row, converted in zip(
                               response["repairs"], normalized["repairs"], strict=True) if row["patch"] != converted["patch"]]}
    return {"rounds": outcomes, "same_normalized_actions": signatures["A"] == signatures["B"],
            "canonical_case_sha256": stable(sorted(make_packet("A")["cases"], key=lambda item: item["id"])),
            "machine_controls": make_packet("A")["machine_controls"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    packet = command.add_parser("packet")
    packet.add_argument("order", choices=("A", "B"))
    grade = command.add_parser("grade")
    grade.add_argument("raw_a", type=Path)
    grade.add_argument("raw_b", type=Path)
    args = parser.parse_args()
    data = make_packet(args.order) if args.command == "packet" else assess({"A": args.raw_a, "B": args.raw_b})
    print(render(data), end="")
