"""Compare generated executable tests and bounded verification against identical C sources."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent / "model-derived-acceptance"
SKILL = "75632e0f81b114942fcc1bda3a4a748b9c83eb4d"
sys.path.insert(0, str(TRIAL))
from run import adapt, capture, digest, expected, fixture_digest, materialize, mutate_batch, read, write
from derive import derive as old_derive

BASIS = "sources/requirements.json.json#/product"
MODES = {"same_scope": (1, 2, 0), "domain_two_steps": (0, 2, 0), "domain_three_steps": (0, 3, 0),
         "model_only": (0, 3, 1)}


def production_model(original):
    names = original["input_fields"]
    events = {name: {"from": "await", "to": "await", "input": dict(zip(names, values, strict=True)),
                     "expected": expected(values)} for name, values in original["transitions"].items()}
    risk = original["risk_rules"]["replay_wrap_grid"]
    return {"schema_version": 1, "initial": "await", "states": ["await"], "observe_state": False,
            "transitions": events, "rules": {
                "edge": {"kind": "transitions", "basis": BASIS},
                "pair": {"kind": "sequences", "basis": BASIS, "length": 2},
                "grid": {"kind": "product", "basis": BASIS, "from": "await", "to": "await",
                         "fixed": {"fresh": risk["fresh"], "replay": risk["replay"]},
                         "axes": [
                            {"fields": ["primary", "backup"], "values": risk["source_availability"]},
                            {"fields": ["cycle"], "values": [[cycle] for cycle in original["input_domain"]["cycle"]]},
                            {"fields": ["score"], "integer_range": original["input_domain"]["valid_score"]},
                         ], "expected_from": "score"},
            }}


def load_plan(skill, root, original):
    model = production_model(original)
    path = root / "approved-model.json"
    write(path, model)
    raw = subprocess.check_output([sys.executable, "-B", str(skill / "scripts/validate_model_coverage.py"), str(path)], text=True)
    items = json.loads(raw)
    names = original["input_fields"]
    sample = {
        key: {"inputs": [[step["input"][name] for name in names] for step in row["trace"]],
              "expected": [step["output"] for step in row["trace"]]}
        for key, row in items.items()
    }
    previous = Counter(json.dumps([row["inputs"], row["expected"]]) for row in old_derive(original).values())
    actual = Counter(json.dumps([row["inputs"], row["expected"]]) for row in sample.values())
    assert previous == actual and len(items) == 678
    return path, model, sample


def member(fields):
    return "(" + " && ".join(f"s.{name} == {value}" for name, value in fields.items()) + ")"


def write_domain(folder, model, original):
    grid = model["rules"]["grid"]
    terms = [member(grid["fixed"])]
    for axis in grid["axes"]:
        if "integer_range" in axis:
            (name,), (low, high) = axis["fields"], axis["integer_range"]
            terms.append(f"(s.{name} >= {low} && s.{name} <= {high})")
        else:
            terms.append("(" + " || ".join(member(dict(zip(axis["fields"], values, strict=True)))
                                                        for values in axis["values"]) + ")")
    low, high = original["input_domain"]["valid_score"]
    min_cycle, max_cycle = original["input_domain"]["cycle"]
    representatives = " || ".join(member(edge["input"]) for edge in model["transitions"].values())
    content = f"""#define MIN_SCORE {low-1}
#define MAX_SCORE {high+1}
#define VALID_LOW {low}
#define VALID_HIGH {high}
#define MIN_CYCLE {min_cycle}
#define MAX_CYCLE {max_cycle}
static int approved_representative(struct sample s) {{ return {representatives}; }}
static int approved_grid(struct sample s) {{ return {' && '.join(terms)}; }}
"""
    header = folder / "approved_domain.h"
    header.write_text(content, encoding="utf-8")
    return header


def confirm_counterexamples(binary, products):
    verified = []
    for prop in products:
        frames = []
        for event in prop["trace"]:
            if event.get("stepType") == "output" and event.get("outputID") == "stimulus":
                step, *inputs = [int(value["data"]) for value in event["values"]]
                assert step == len(frames)
                frames.append(inputs)
        assert frames
        actual = capture(binary, {"replay": {"inputs": frames}})["traces"]["replay"]
        observed = [frame["output"] for frame in actual]
        wanted = [expected(values) for values in frames]
        assert observed != wanted, (prop["property"], frames, observed, wanted)
        verified.append({"property": prop["property"], "inputs": frames, "observed": observed, "expected": wanted})
    return verified


def formal(cbmc, root, binary, mode):
    selected, depth, model_only = MODES[mode]
    folder = binary.parent
    arguments = [str(cbmc), "harness.c", "--function", "proof",
                 f"-DSELECTED={selected}", f"-DDEPTH={depth}", f"-DMODEL_ONLY={model_only}",
                 "--trace", "--json-ui", "--unwinding-assertions"]
    try:
        result = subprocess.run(arguments, cwd=folder, text=True, capture_output=True, timeout=45, check=False)
    except subprocess.TimeoutExpired:
        return {"verdict": "inconclusive", "reason": "solver timeout", "counterexamples": []}
    events = json.loads(result.stdout.replace(str(root), "<lab>"))
    properties = [item for event in events for item in event.get("result", [])]
    products = [p for p in properties if p["description"] == "frozen product output" and p["status"] == "FAILURE"]
    invariant = [p for p in properties if p["description"] == "frozen product output"]
    assert invariant, (mode, result.stderr)
    if products:
        assert result.returncode == 10 and not model_only
        return {"verdict": "counterexample", "counterexamples": confirm_counterexamples(binary, products),
                "tool": events}
    if result.returncode == 0 and all(p["status"] == "SUCCESS" for p in properties):
        return {"verdict": "bounded_pass", "counterexamples": [], "tool": events}
    return {"verdict": "inconclusive", "counterexamples": [], "tool": events,
            "reason": "formal result includes an unchecked or unrelated failing property"}


def raw_traces(measured, names):
    return {name: [{**frame, "input": dict(zip(names, frame["input"], strict=True))} for frame in trace]
            for name, trace in measured["traces"].items()}


def release(skill, workspace, binary, model_path, traces, label, *, omit_method=False):
    folder = workspace / label
    folder.mkdir()
    root = folder / "submission"
    candidate = "sha256:" + digest(binary)
    target = {"candidate": candidate, "environment": "synthetic-host", "run": "model-trace-run"}
    state = {"design": "approved-and-derived"}
    inventory = {"candidate": candidate, "environment": target["environment"], "entry_points": ["notice"],
                 "reachable_states": [state]}
    fields = {"coverage_complete": True, "assertions_pass": True}
    basis = "requirements.json#/product"
    sources = {"requirements.json": {"product": "R1, R2, R3 台架显示需求"}}
    plan = {"MODEL": [{"state": state, "expected": fields}]}
    receipts = [{**target, "requirement": "MODEL", "state": state, "observed": fields, "reported": "pass"}]
    packet = {"id": label, "project": "synthetic model contrast", "sources": sources, "inventory": inventory,
              "plan": plan, "receipts": receipts, "baseline": {
                  "MODEL": {"scope": "required", "source": [basis], "reason": "冻结模型覆盖"}}}
    independent = {"approval": "frozen behavioral contract", "inventory_sha256": fixture_digest(inventory),
                   "source_sha256": {name: fixture_digest(doc) for name, doc in sources.items()},
                   "receipts_sha256": fixture_digest(receipts), "target": target,
                   "source_units": {basis: {"status": "mapped", "requirements": ["MODEL"]}},
                   "obligations": {"MODEL": {"scope": "required", "source": [basis], "coverage": "all_reachable",
                                             "checks": plan["MODEL"]}}}
    record_path, approval_path = adapt(root, packet, independent)
    record, approval = read(record_path), read(approval_path)
    model_file = "approved-model.json"
    shutil.copyfile(model_path, root / model_file)
    model_ref = {"file": model_file, "sha256": digest(root / model_file)}
    anchor = model_file + "#/rules"
    approval["sources"][model_file] = model_ref["sha256"]
    approval["source_units"][anchor] = {"status": "context", "reason": "冻结模型，推导独立覆盖清单"}
    record["scope_review"]["sources"].append(anchor)
    write(record_path, record)
    key = next(iter(approval["obligations"]["MODEL"]["conditions"]))
    raw_path = root / "trace.json"
    write(raw_path, {"capture": {"candidate": candidate, "environment": target["environment"], "run_id": target["run"],
                                 "id": key, "state": state, "requirement": "MODEL", "traces": traces, "values": fields}})
    approval["captures"][raw_path.name] = digest(raw_path)
    approval["quality_evidence"] = {key: "trace.json#/capture"}
    approval["coverage_models"] = {key: model_ref}
    write(approval_path, approval)
    contract = folder / "quality.json"
    rule = {"state": state, "requirement": "MODEL", "method": "model_traces", "model": model_ref}
    if omit_method:
        rule.update(method="json_fields_equal", fields=fields)
    write(contract, {"schema_version": 1, "contract_ref": "fixed model evidence", "profile": approval["profile"],
                     "scope": approval["scope"], "conditions": {key: rule},
                     "deployment": {"artifacts": {"notice": digest(binary)}, "configurations": {}, "executables": ["notice"]}})
    staged = folder / "staged"
    staged.mkdir()
    shutil.copyfile(binary, staged / "notice")
    verified = folder / "verified"
    command = [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--for-release",
               "--release-approval", str(approval_path), "--release-approval-sha256", digest(approval_path),
               "--quality-contract", str(contract), "--quality-contract-sha256", digest(contract),
               "--deployment-input", str(staged), "--verified-deployment", str(verified)]
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
    passed = result.returncode == 0
    assert passed == (verified / "payload" / "notice").exists()
    if passed:
        assert digest(verified / "payload" / "notice") == digest(binary)
    return {"verified": passed, "exit_code": result.returncode,
            "stdout": result.stdout.strip().replace(str(workspace), "<lab>"),
            "stderr": result.stderr.strip().replace(str(workspace), "<lab>")}


def challenge(skill, workspace, binary, model, traces):
    first = next(key for key in traces if key.startswith("pair/"))
    missing = deepcopy(traces)
    missing.pop(first)
    split = deepcopy(traces)
    split[first][1]["session"] += 10000
    results = {
        "missing_model_case": release(skill, workspace, binary, model, missing, "no-case"),
        "split_sequence": release(skill, workspace, binary, model, split, "split"),
        "try_summary_only": release(skill, workspace, binary, model, traces, "downgrade", omit_method=True),
    }
    expected_messages = {"missing_model_case": "/coverage/missing", "split_sequence": "/coverage/invalid",
                         "try_summary_only": "must use model_traces"}
    for key, outcome in results.items():
        assert not outcome["verified"] and expected_messages[key] in outcome["stderr"], (key, outcome)
    return results


def summary(archive):
    rows = archive["variants"]
    output = {}
    for mode in ("real_tests", "same_scope", "domain_two_steps", "domain_three_steps"):
        verdicts = [row[mode]["verdict"] for key, row in rows.items() if key != "BASE"]
        output[mode] = {"detected": sum(value == "counterexample" for value in verdicts),
                        "missed": sum(value == "bounded_pass" for value in verdicts),
                        "inconclusive": sum(value == "inconclusive" for value in verdicts)}
    return output


def main(skill, cbmc, out):
    if out.exists():
        raise FileExistsError(out)
    assert subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip() == SKILL
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip()
    original = read(TRIAL / "model.json")
    batch = mutate_batch(original)
    assert batch == read(TRIAL / "results" / "mutants.json")
    archive = {"skill": SKILL, "cbmc": subprocess.check_output([str(cbmc), "--version"], text=True).strip(),
               "variants": {}}
    with TemporaryDirectory(prefix="model-formal-contrast-") as temporary:
        root = Path(temporary).resolve()
        model_path, model, suite = load_plan(skill, root, original)
        for ident, mutation in {"BASE": None, **batch}.items():
            folder = root / ident
            binary = materialize(folder, mutation)
            shutil.copyfile(TRIAL / "frames.c", folder / "frames.c")
            shutil.copyfile(HERE / "harness.c", folder / "harness.c")
            domain = write_domain(folder, model, original)
            measured = capture(binary, suite)
            verified = release(skill, root, binary, model_path, raw_traces(measured, original["input_fields"]), ident + "-release")
            failed = {key for key, trace in measured["traces"].items()
                      if [row["output"] for row in trace] != suite[key]["expected"]}
            assert verified["verified"] == (not failed), (ident, verified)
            row = {"candidate": measured["candidate"], "variant_header_sha256": digest(folder / "variant.h"),
                   "source_sha256": digest(folder / "frames.c"), "domain_sha256": digest(domain),
                   "real_tests": {"verdict": "counterexample" if failed else "bounded_pass",
                                  "defects": sorted(failed), "release": verified, "capture": measured}}
            for mode in ("same_scope", "domain_two_steps", "domain_three_steps"):
                row[mode] = formal(cbmc, root, binary, mode)
            if ident == "BASE":
                archive["model_only"] = formal(cbmc, root, binary, "model_only")
                archive["evidence_controls"] = challenge(skill, root, binary, model_path,
                                                         raw_traces(measured, original["input_fields"]))
            archive["variants"][ident] = row
            print(ident, *(row[mode]["verdict"] for mode in ("real_tests", "same_scope",
                                                            "domain_two_steps", "domain_three_steps")), flush=True)
    out.mkdir(parents=True)
    write(out / "approved-model.json", model)
    write(out / "summary.json", summary(archive))
    (out / "measurements.json").write_text(json.dumps(archive, ensure_ascii=False, sort_keys=True,
                                                     separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("cbmc", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.skill.resolve(), args.cbmc.resolve(), args.output)
