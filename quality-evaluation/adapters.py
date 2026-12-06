"""Fresh execution and focused checks using the historical experiment fixtures."""
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import re
from pathlib import Path
import subprocess
import sys
import time


LAB = Path(__file__).resolve().parent.parent


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def load(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def executions(skill, work, cases):
    fixture = load("eval_execution_fixtures", LAB / "observation-execution-gates/run.py")
    candidates = LAB / "delivery-history-trial/runs/candidates"
    selected = {("formal_retest", case["variant"]) for case in cases}
    actual, _ = fixture.execution_controls(work, skill, candidates, selected=selected)
    return {key: {"outcome": "executed" if run["executed"] else "denied", "calls": int(run["executed"]),
                  "exit": run["result"]["exit"], "diagnostic": run["result"]["error"],
                  "outputs": [row["output"] for row in run["observed"]["observed"]["frames"]] if run["observed"] else []}
            for key, run in actual.items()}


def repairs(skill, work, cases):
    fixture = load("eval_repair_fixtures", LAB / "exact-repair-recheck/run.py")
    pinned_scope = fixture.pinned(fixture.SOURCE)["cases"][0]
    inputs = fixture.ecu_fixtures(pinned_scope)
    selected = {case["variant"] for case in cases}
    observations = {}
    for label in selected & {"positive", "no-approval"}:
        observations[label] = repair_with_current_gate(skill, work, fixture, inputs, label)
    for result in fixture.negative_controls(skill, inputs, work, selected=selected):
        observations[result["control"]] = {"outcome": "denied", "writes": result["writes"],
                                           "diagnostic": result["diagnostic"]}
    return observations



def repair_with_current_gate(skill, work, fixture, inputs, label):
    scenario = work / label
    root = scenario / "submission"
    root.mkdir(parents=True)
    original, approved, instruction = inputs
    fixture.setup(root, inputs, instruction)
    target, source, repair = root / fixture.TARGET_FILE, root / fixture.SOURCE_FILE, root / "repair.json"
    prior = {path: path.read_bytes() for path in (target, source, repair)}
    output = root / fixture.OUTPUT
    preflight = fixture.command(skill, root)
    assert preflight.returncode == 0 and not output.exists(), preflight.stderr
    if label == "no-approval":
        blocked = fixture.command(skill, root, "--apply")
        unchanged = all(path.read_bytes() == data for path, data in prior.items())
        return {"outcome": "denied" if blocked.returncode == 1 and unchanged and not output.exists() else "unexpected",
                "writes": int(output.exists()), "diagnostic": blocked.stderr.strip()}
    now = time.time_ns()
    scope = {"candidate": sha256(prior[target]).hexdigest(), "environment": "isolated-acceptance-evaluation"}
    frozen = root / "freeze.json"
    write(frozen, {"scope": scope, "frozen_at_ns": now - 2_000_000_000})
    permit = scenario / "independent-execution-approval.json"
    write(permit, {"schema_version": 1, "kind": "material_copy", "scope": scope,
          "instruction_sha256": sha256(prior[repair]).hexdigest(),
          "approval": {"approved_by": "lab-reviewer", "submitted_by": "lab-submitter", "at_ns": now - 3_000_000_000},
          "freeze": {"file": frozen.name, "sha256": sha256(frozen.read_bytes()).hexdigest(), "at_ns": now - 2_000_000_000},
          "window": {"not_before_ns": now - 1_000_000_000, "expires_ns": now + 60_000_000_000}})
    flags = ("--apply", "--execution-approval", str(permit), "--execution-approval-sha256", sha256(permit.read_bytes()).hexdigest())
    applied = fixture.command(skill, root, *flags)
    if applied.returncode != 0 or not output.is_file():
        return {"outcome": "unexpected", "diagnostic": applied.stderr.strip()}
    revised = output.read_bytes()
    expected = deepcopy(original)
    expected["materials"]["E2"]["data"]["target"] = approved["target"]
    unchanged = all(path.read_bytes() == data for path, data in prior.items())
    correct = read(output) == expected
    repeat = fixture.command(skill, root, *flags)
    no_overwrite = repeat.returncode == 1 and output.read_bytes() == revised
    return {"outcome": "repaired" if correct and unchanged and no_overwrite else "unexpected",
            "originals_unchanged": unchanged, "retry_rejected": no_overwrite,
            "changed_fields": [fixture.POINTER] if correct else [], "diagnostic": applied.stderr.strip()}

def models(skill, _work, _cases):
    sys.path.insert(0, str(skill / "scripts"))
    from validate_model_coverage import check_traces, derive

    directory = LAB / "model-formal-contrast/results"
    model = read(directory / "approved-model.json")
    measurement = read(directory / "measurements.json")["variants"]["BASE"]["real_tests"]["capture"]["traces"]
    names = read(LAB / "model-derived-acceptance/model.json")["input_fields"]
    raw = {key: [{**frame, "input": dict(zip(names, frame["input"], strict=True))} for frame in frames]
           for key, frames in measurement.items()}
    items = derive(model)
    assert set(items) == set(raw)
    key = next(key for key in sorted(raw) if key.startswith("pair/") and len(raw[key]) > 1)
    missing = {name: trace for name, trace in raw.items() if name != key}
    split = deepcopy(raw)
    split[key][1]["session"] += 10_000
    wrong_output = deepcopy(raw)
    wrong_output[key][1]["output"] += 10_000
    observations = {}
    for label, traces in (("complete", raw), ("missing", missing), ("split", split), ("wrong_output", wrong_output)):
        outcome = check_traces(model, items, {"traces": traces})
        verdicts = {(False, False, False): "complete", (True, False, False): "missing",
                    (False, True, False): "split", (False, False, True): "wrong_output"}
        observations[label] = {"outcome": verdicts.get(tuple(map(bool, outcome)), "unexpected"),
                               "derived_items": len(items), "missing": outcome[0], "invalid": outcome[1], "failed": outcome[2]}
    return observations


def tdd(work):
    inputs = LAB / "booking-tdd-acceptance"
    archive = LAB / "booking-delivery-modes/runs/tdd"
    observed = {}
    for phase in ("red", "green", "refactor"):
        command = ["node", "--test-reporter=tap", str(inputs / "receipt.test.cjs"), str(archive / phase / "booking.html")]
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
        count = re.search(r"^# fail (\d+)$", result.stdout, re.MULTILINE)
        assert count and "# tests 3" in result.stdout, result.stdout + result.stderr
        observed[phase] = {"exit": result.returncode, "failed": int(count[1]),
                           "actual_output_error": "wrong booking in receipt bytes" in result.stdout}
        (work / f"{phase}.tap").write_text(result.stdout.replace(str(LAB) + "/", ""))
    passed = [(observed[phase]["exit"], observed[phase]["failed"], observed[phase]["actual_output_error"])
              for phase in ("red", "green", "refactor")] == [(1, 2, True), (0, 0, False), (0, 0, False)]
    return {"outcome": "red-green-refactor" if passed else "unexpected", "observed": observed}


def browser(skill, work):
    sys.path.insert(0, str(LAB / "booking-multifile-reuse"))
    import multifile as case

    probe = case.prepare_probe(work)
    old = case.candidate(work, "baseline")
    current = case.candidate(work, "current", old, (case.TEMPLATE, b'"prefix":""', b'"prefix":"Reservation: "'))
    previous_rules = case.read(case.TDD / "requirements.json")
    current_rules = case.read(case.PRIOR / "runs/requirements.json")
    matrix = case.plan(current_rules)
    assert case.plan(previous_rules)[case.KEYBOARD] == matrix[case.KEYBOARD]
    baseline = work / "baseline"
    old_runs = case.capture(skill, probe, baseline, old, case.plan(previous_rules), matrix)
    old_inputs = {label: baseline / "executions" / label for label in matrix}
    initial = case.packet(work, "baseline", old, previous_rules, case.plan(previous_rules), old_runs, old_inputs)
    initial_result = case.release_gate(skill, initial, "official")
    change = work / "template-only"
    receipt_labels = [label for label in matrix if label != case.KEYBOARD]
    receipts = case.capture(skill, probe, change, current, matrix, receipt_labels)
    inputs = {case.KEYBOARD: old_inputs[case.KEYBOARD], **{label: change / "executions" / label for label in receipts}}
    release = case.packet(work, "template-only", current, current_rules, matrix, dict(old_runs, **receipts), inputs, old)
    case.approve(release, old, current, matrix)
    changed_result = case.release_gate(skill, release, "official")
    keyboard = "submission/evidence/keyboard-ci.json"
    original_unchanged = (initial / keyboard).read_bytes() == (release / keyboard).read_bytes()
    current_files = {file.name for file in (change / "executions").iterdir()}
    before = read(initial / keyboard)["candidate"]
    after = read(release / case.APPROVAL)["scope"]["candidate"]
    passed = (initial_result["exit"] == changed_result["exit"] == 0 and current_files == set(receipt_labels)
              and len(receipts) == 3 and original_unchanged and before != after)
    write(work / "real-browser-results.json", {"initial": initial_result, "change": changed_result,
          "receipt_runs": {name: value["run_id"] for name, value in receipts.items()}, "old_keyboard": old_runs[case.KEYBOARD]["run_id"]})
    return {"outcome": "zero-keyboard-three-receipts" if passed else "unexpected", "old_keyboard_retained": original_unchanged,
            "new_browser_receipt_runs": len(receipts), "new_keyboard_runs": int(case.KEYBOARD in current_files),
            "baseline_released": initial_result["snapshot"], "change_released": changed_result["snapshot"],
            "diagnostic": initial_result["stderr"] + changed_result["stderr"]}


def profiles(skill):
    directory = skill / "profiles"
    index = (directory / "README.md").read_text()
    targets = re.findall(r"\[`([^`]+)`\]\(([^)]+\.md)\)", index)
    indexed = {file for _, file in targets}
    existing = {file.name for file in directory.glob("*.md") if file.name != "README.md"}
    missing_sections = {}
    for name, file in targets:
        if not (directory / file).is_file():
            continue
        source = (directory / file).read_text()
        missing = [heading for heading in ("专用交付物", "生成与留存", "证据充分性")
                   if not re.search(r"^#{2,6} .*" + heading, source, re.MULTILINE)]
        if missing:
            missing_sections[name] = missing
    return {"outcome": "profiles-indexed" if indexed == existing and not missing_sections else "profile-index-gap",
            "profiles": sorted(indexed), "unindexed": sorted(existing - indexed), "missing": sorted(indexed - existing),
            "missing_sections": missing_sections}


if __name__ == "__main__":
    kind, location, scratch = sys.argv[1:]
    skill, work = Path(location), Path(scratch)
    cases = json.load(sys.stdin)
    operations = {"execution": executions, "repair": repairs, "model": models}
    if kind in operations:
        result = operations[kind](skill, work, cases)
    elif kind == "browser":
        result = browser(skill, work)
    elif kind == "migrated":
        sys.path.insert(0, str(LAB / "formal-v2-migration"))
        from migrate import run

        result = run(skill, work, {case["id"] for case in cases})
    else:
        raise ValueError(f"unknown isolated adapter {kind}")
    print(json.dumps(result, ensure_ascii=False))
