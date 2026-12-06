"""Replay the original four findings, including a guarded ECU submission rewrite."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
SOURCE = "reverse-supplement-blind/inputs/round-A.json"
ARCHIVE = "0c6b8c03932031ac25c61af7599dd68c3d2d1d41"
SKILL = "f16fa17025e23511b798f715663cd03c73470c96"
TARGET_FILE = "ecu-submission.json"
SOURCE_FILE = "ecu-approved-scope.json"
OUTPUT = "ecu-revised.json"
POINTER = "/materials/E2/data/target"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def render(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def save(path, value):
    path.write_text(render(value), encoding="utf-8")


def pinned(name):
    archived = subprocess.check_output(["git", "show", f"{ARCHIVE}:{name}"], cwd=LAB)
    require((LAB / name).read_bytes() == archived, f"pinned archive mismatch: {name}")
    return json.loads(archived)


def sha(raw):
    return sha256(raw).hexdigest()


def command(skill, root, *options):
    return subprocess.run(
        [sys.executable, "-B", str(skill / "scripts/apply_json_repair.py"), str(root), "repair.json", *options],
        capture_output=True, text=True, check=False,
    )


def ecu_fixtures(scope):
    current = scope["case"]
    approved = scope["available_supplements"][0]["data"]
    old_value = current["materials"]["E2"]["data"]["target"]
    require(approved == scope["archive_index"]["SCOPE-AUTH"]["verified_scope"] ==
            current["materials"]["P2"]["data"] and old_value == "ECU-SIM-B" and approved["target"] == "ECU-SIM-A",
            "the accepted scope and the incorrect submission must both be pinned")
    require({**current["materials"]["E2"]["data"], "target": approved["target"]} == approved,
            "other scope fields must already agree for a one-field repair")
    instruction = {
        "schema_version": 1, "action": "replace",
        "target": {"file": TARGET_FILE, "pointer": POINTER, "sha256": sha(render(current).encode()),
                   "old_value": old_value},
        "source": {"file": SOURCE_FILE, "pointer": "/target", "sha256": sha(render(approved).encode())},
        "output": OUTPUT,
    }
    return current, approved, instruction


def setup(root, fixtures, proposal):
    old, evidence, _ = fixtures
    save(root / TARGET_FILE, old)
    save(root / SOURCE_FILE, evidence)
    save(root / "repair.json", proposal)


def positives(skill, fixtures, scratch):
    root = scratch / "positive"
    root.mkdir()
    old, scope, instructions = fixtures
    setup(root, fixtures, instructions)
    check = command(skill, root)
    require(check.returncode == 0 and not (root / OUTPUT).exists(), (check.stderr, "preflight wrote to disk"))
    applied = command(skill, root, "--apply")
    require(applied.returncode == 0, applied.stderr)
    revised_raw = (root / OUTPUT).read_bytes()
    revised = json.loads(revised_raw)
    expected = deepcopy(old)
    expected["materials"]["E2"]["data"]["target"] = scope["target"]
    require(revised == expected and revised["materials"]["E2"]["data"] == scope, "unexpected changed fields")
    require(sha((root / TARGET_FILE).read_bytes()) == instructions["target"]["sha256"] and
            sha((root / SOURCE_FILE).read_bytes()) == instructions["source"]["sha256"], "historical evidence changed")
    require(command(skill, root, "--apply").returncode != 0 and (root / OUTPUT).read_bytes() == revised_raw,
            "retry overwrote current submission copy")
    result = {
        "case": "K-DEF751C", "decision": "pass", "scope": "新送审视图的批准范围归属",
        "preflight": check.stdout.strip(), "applied": applied.stdout.strip(),
        "changed_fields": [POINTER], "before": instructions["target"]["old_value"], "after": scope["target"],
        "originals_unchanged": True, "retry_did_not_overwrite": True, "output_sha256": sha(revised_raw),
    }
    return result, root


def negative_controls(skill, fixtures, scratch, selected=None):
    tests = [
        ("material-only", ("target", "pointer", "E2"), "exact JSON Pointer"),
        ("dotted-field", ("target", "pointer", "E2.data.target"), "exact JSON Pointer"),
        ("missing-field", ("target", "pointer", "/materials/E2/data/targets"), "does not resolve"),
        ("incorrect-parent", ("target", "pointer", "/materials/E2/data"), "does not match old_value"),
        ("wrong-old-value", ("target", "old_value", "ECU-SIM-A"), "does not match old_value"),
        ("wrong-source-digest", ("source", "sha256", "0" * 64), "source ecu-approved-scope.json#/target: file SHA-256"),
        ("wrong-target-digest", ("target", "sha256", "0" * 64), "target ecu-submission.json#"),
        ("source-pointer-missing", ("source", "pointer", "/fallback"), "does not resolve"),
        ("missing-action", None, "missing fields ['action']"),
        ("output-already-exists", None, "destination already exists"),
        ("duplicate-target-key", None, "duplicate JSON field: target"),
        ("unrelated-number-would-round", None, "JSON number cannot be copied without rounding"),
    ]
    results = []
    for label, change, diagnostic in tests:
        if selected is not None and label not in selected:
            continue
        root = scratch / label
        root.mkdir()
        proposal = deepcopy(fixtures[2])
        if change:
            section, key, value = change
            proposal[section][key] = value
        if label == "missing-action":
            del proposal["action"]
        setup(root, fixtures, proposal)
        if label == "output-already-exists":
            (root / OUTPUT).write_bytes(b"must not be overwritten\n")
        if label == "duplicate-target-key":
            before = (root / TARGET_FILE).read_text(encoding="utf-8")
            needle = '"target": "ECU-SIM-B"'
            require(before.count(needle) == 1, "duplicate-target fixture anchor changed")
            duplicate = before.replace(needle, needle + ', "target": "ECU-SIM-B"')
            (root / TARGET_FILE).write_text(duplicate, encoding="utf-8")
            proposal["target"]["sha256"] = sha(duplicate.encode())
            save(root / "repair.json", proposal)
        if label == "unrelated-number-would-round":
            raw = (root / TARGET_FILE).read_text(encoding="utf-8")
            with_precise_number = '{"precise_threshold": 0.123456789012345678901,\n' + raw[1:]
            (root / TARGET_FILE).write_text(with_precise_number, encoding="utf-8")
            proposal["target"]["sha256"] = sha(with_precise_number.encode())
            save(root / "repair.json", proposal)
        before = {path.name: path.read_bytes() for path in root.iterdir()}
        proc = command(skill, root, "--apply")
        after = {path.name: path.read_bytes() for path in root.iterdir()}
        require(proc.returncode == 1 and diagnostic in proc.stderr and before == after,
                (label, proc.stderr, before.keys(), after.keys()))
        results.append({"control": label, "writes": 0, "diagnostic": proc.stderr.strip()})
    return results


def current_block(position, case):
    key = case["id"]
    original = case["case"]["materials"]["E2"]["data"]
    index = case["archive_index"]
    record = f"{SOURCE}#/cases/{position}"
    e2 = f"{record}/case/materials/E2/data"
    supplement = f"{record}/available_supplements/0/data"
    if key == "K-97B2852":
        receipt = original["execution_receipt"]
        role = case["available_supplements"][0]["data"]
        require(role["candidate"] == receipt["candidate"] and role["target"] == receipt["target"], "control scope changed")
        require(receipt["reviewer"] is None and datetime.fromisoformat(role["started_at"]) !=
                datetime.fromisoformat(receipt["started_at"]), "wrong-run evidence does not demonstrate the original gap")
        return {"case": key, "decision": "insufficient_evidence", "action": "archive_first", "patch": None,
                "location": f"{e2}/execution_receipt/reviewer", "basis": f"{supplement}/started_at",
                "next_step": "取得与原收据的候选、目标及启动时间一致的独立验证人记录。",
                "retain": [f"{e2}/plan", f"{e2}/execution_receipt"]}
    if key == "K-C175A07":
        timing = original["plan"]
        require(datetime.fromisoformat(timing["approved_at"]) > datetime.fromisoformat(timing["frozen_at"]) and
                not case["available_supplements"], "original FAA failure not preserved")
        return {"case": key, "decision": "fail", "action": "refreeze_and_reverify", "patch": None,
                "location": f"{e2}/plan/approved_at", "basis": f"{e2}/plan/frozen_at",
                "next_step": "保留旧时序。由有权的独立验证人对按有效批准重新冻结的计划执行受影响项。",
                "retain": [f"{record}/case/materials/P2", f"{e2}/plan"]}

    thermal = original["components"]["thermal_notice"]
    signal = original["components"]["signal_notice"]
    require(any("MC/DC Coverage for Decision: 100.00%" in line for line in thermal["tool_report_excerpt"])
            and signal["records"],
            "reusable evidence is not present")
    supplied = case["available_supplements"][0]["data"]
    if key == "K-37F5BF0":
        require(not index["LLVM-SUMMARY"]["has_original_vector_table"] and not index["LLVM-SUMMARY"]["has_number_mapping"]
                and supplied["tool_report_excerpt"] == ["MC/DC Coverage for Decision: 100.00%"],
                "a tool table became available")
        state = "insufficient_evidence"
        location = f"{supplement}/tool_report_excerpt"
        basis = f"{record}/archive_index/LLVM-SUMMARY"
        next_step = "为 signal_notice 归档同候选的 LLVM 原始向量表及工具编号与实际运行输入的对应关系。"
    elif key == "K-37F5BF0-M":
        mapped = index["LLVM-MAPPING"]
        rows = dict(re.findall(r"\|\s*(\d+)\s*\{[^=]*=\s*([TF])\s*\}", mapped["native_table_excerpt"]))
        c2 = supplied["submitted_mapping"]["C2"]
        actual = {"".join(item["inputs"]): item["value"] for item in supplied["records"]}
        require([int(rows[slot] == "T") for slot in mapped["pair_native_ids"]] !=
                [actual[c2[slot]] for slot in mapped["pair_native_ids"]], "bad mapping no longer contradicts the report")
        state = "invalid_submission"
        location = f"{supplement}/submitted_mapping/C2"
        basis = f"{record}/archive_index/LLVM-MAPPING/native_table_excerpt"
        next_step = "依据 LLVM 原表与原始输入记录重建 signal_notice 的 C2 编号映射，再复核 C2。"
    else:
        raise ValueError(f"unrecognized case: {key}")
    return {"case": key, "decision": state, "action": "archive_first", "patch": None,
            "location": location, "basis": basis, "next_step": next_step,
            "retain": [f"{e2}/components/thermal_notice", f"{e2}/components/signal_notice/records"]}


def existing_assessments(skill, scratch):
    folder = scratch / "assessment"
    folder.mkdir()
    file = folder / "assessment.json"
    records = pinned("high-assurance-stage-regression/formal-reports.json")
    for record in records:
        save(file, record)
        result = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(LAB),
                                 "--record", file.relative_to(LAB).as_posix()], capture_output=True, text=True, check=False)
        require(result.returncode == 0, (record["case_id"], result.stderr))
    return len(records)


def run(skill, archive_dir):
    current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    require(current == SKILL and not subprocess.check_output(
        ["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "references"], cwd=skill), "Skill freeze mismatch")
    packet = pinned(SOURCE)
    scope, *others = packet["cases"]
    fixtures = ecu_fixtures(scope)
    blocked = [current_block(position, case) for position, case in enumerate(others, start=1)]
    expected = pinned("reverse-supplement-blind/expected.json")
    require(all(row["decision"] == expected[row["case"]]["decision"] and row["patch"] is None for row in blocked),
            "previous blocked verdict changed")
    with TemporaryDirectory(dir=LAB) as temp:
        scratch = Path(temp)
        sys.path.insert(0, str(skill / "scripts"))
        from validate_assessment import verify_reference

        for row in blocked:
            for reference in (row["location"], row["basis"], *row["retain"]):
                verify_reference(LAB, reference)
        positive, artifacts = positives(skill, fixtures, scratch)
        reject = negative_controls(skill, fixtures, scratch)
        assessments = existing_assessments(skill, scratch)
        if archive_dir:
            archive_dir.mkdir()
            for file in artifacts.iterdir():
                (archive_dir / file.name).write_bytes(file.read_bytes())
    return {"skill": SKILL, "source_archive": ARCHIVE, "execution": positive, "reject_controls": reject,
            "blocked": blocked, "existing_assessments_validated": assessments, "product_reruns": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--archive", type=Path, help="new directory for the ECU instruction, source and output")
    args = parser.parse_args()
    print(render(run(args.skill.resolve(), args.archive)), end="")
