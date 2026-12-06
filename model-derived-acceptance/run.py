"""Generate a stratified mutation batch and replay model-derived acceptance from real C traces."""
import argparse
from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from derive import assess, derive, expected

HERE = Path(__file__).resolve().parent
MODEL_FREEZE = "cf880f81e70df6c24d1fc95fe0b359c687b2d3de"
SKILL_VERSION = "bef67b1a3cfb67cc6ff6fb140170171f040d71f7"
sys.path.insert(0, str(HERE.parent / "omission-gate" / "skill-integration"))
from recheck import adapt, digest, fixture_digest, read, write


def mutate_batch(model):
    config = model["sampling"]
    random = Random(config["seed"])
    events = list(sorted(model["transitions"].values()))
    grid = list(product(model["risk_rules"]["replay_wrap_grid"]["source_availability"], range(101)))
    specs = {}
    for family in ("single_event", "boundary_interaction", "two_events", "three_events", "interior_interaction"):
        count = config[family]
        if family == "single_event":
            traces = [[row] for row in random.sample(events, count)]
        elif family in ("two_events", "three_events"):
            size = 2 if family == "two_events" else 3
            traces = [list(trace) for trace in random.sample(list(product(events, repeat=size)), count)]
        else:
            cycles = model["input_domain"]["cycle"] if family == "boundary_interaction" else list(range(2, 63))
            candidates = [[1, primary, backup, score, 1, cycle] for (primary, backup), score in grid for cycle in cycles]
            traces = [[row] for row in random.sample(candidates, count)]
        for number, trace in enumerate(traces, 1):
            specs[f"{family}-{number:02}"] = {"family": family, "witness": trace}
    return specs


def expression(name, vector, exact):
    fresh, primary, backup, score, replay, cycle = vector
    fields = (("fresh", fresh), ("primary", primary), ("backup", backup), ("replay", replay))
    clauses = [f"{name}.{key} == {value}" for key, value in fields]
    if exact:
        clauses += [f"{name}.score == {score}", f"{name}.cycle == {cycle}"]
    else:
        clauses.append(f"{name}.score < 0" if score < 0 else f"{name}.score > 100" if score > 100
                       else f"({name}.score >= 0 && {name}.score <= 100)")
    return "(" + " && ".join(clauses) + ")"


def materialize(folder, mutant):
    folder.mkdir()
    if mutant:
        trace = mutant["witness"]
        exact = "interaction" in mutant["family"]
        predicates = [expression("sample", trace[-1], exact)]
        if len(trace) > 1:
            predicates.append(f"depth >= {len(trace)-1}")
            predicates.extend(expression(f"previous[{index}]", row, exact=False)
                              for index, row in enumerate(reversed(trace[:-1])))
        body = "return " + " && ".join(predicates) + " ? 1 : 0;"
    else:
        body = "return 0;"
    header = folder / "variant.h"
    header.write_text("static int injected(struct sample sample, struct sample *previous, int depth)\n"
                      "{\n    " + body + "\n}\n", encoding="utf-8")
    binary = folder / "notice"
    subprocess.run(["cc", "-O0", "-I", str(folder), str(HERE / "frames.c"), "-o", str(binary)], check=True)
    return binary


def capture(binary, items):
    keys = sorted(items)
    commands = []
    for session, key in enumerate(keys):
        commands.append(f"0 {session}")
        commands.extend("1 " + " ".join(map(str, vector)) for vector in items[key]["inputs"])
    payload = "\n".join(commands) + "\n"
    result = subprocess.run([str(binary)], input=payload, text=True, capture_output=True, check=True, timeout=20)
    traces = {}
    for line in result.stdout.splitlines():
        session, ordinal, *values, output = map(int, line.split())
        traces.setdefault(keys[session], []).append(
            {"input": values, "session": session, "ordinal": ordinal, "output": output}
        )
    assert sum(map(len, traces.values())) == sum(len(item["inputs"]) for item in items.values())
    return {"candidate": "sha256:" + digest(binary), "traces": traces}


def old_replay(folder, name, items, model):
    parent = HERE.parent / "assurance-level-contrast"
    _, before, after = read(parent / "protocol.json")["mutants"][name]
    source = (parent / "notice.c").read_text()
    assert source.count(before) == 1
    folder.mkdir()
    source_file = folder / "original.c"
    source_file.write_text(source.replace(before, after))
    binary = folder / "notice"
    subprocess.run(["cc", "-O0", str(source_file), str(parent / "driver.c"), "-o", str(binary)], check=True)
    traces = {}
    for session, (key, item) in enumerate(items.items()):
        payload = "".join(" ".join(map(str, row)) + "\n" for row in item["inputs"])
        result = subprocess.run([str(binary)], input=payload, text=True, capture_output=True, check=True, timeout=5)
        outputs = list(map(int, result.stdout.splitlines()))
        traces[key] = [{"input": row, "session": session, "ordinal": index, "output": output}
                       for index, (row, output) in enumerate(zip(item["inputs"], outputs, strict=True))]
    observed = {"candidate": "sha256:" + digest(binary), "traces": traces}
    return {"capture": observed, "results": {name: assess(model, items, observed, name, observed["candidate"])
                                             for name in model["profiles"]}}


def official(skill, folder, binary, model, items, raw, label):
    """Feed recomputed coverage and quality into the existing official release interface."""
    folder.mkdir()
    candidate = "sha256:" + digest(binary)
    root = folder / "submission"
    result = assess(model, items, raw, "combined", candidate)
    target = {"candidate": candidate, "environment": "synthetic-host", "run": "bench-combined"}
    state = {"profile": "combined", "model_sha256": digest(HERE / "model.json")}
    inventory = {key: value for key, value in target.items() if key != "run"}
    inventory.update(entry_points=["notice"], reachable_states=[state])
    sources = {"model.json": {"acceptance": model["requirements"]}}
    basis = "model.json#/acceptance"
    criterion = {"covered": result["required"], "missing": [], "invalid": [], "defects": []}
    observed = {key: result[key] for key in criterion}
    plan = {"CHECK": [{"state": state, "expected": criterion}]}
    receipts = [{**target, "requirement": "CHECK", "state": state, "observed": observed, "reported": "pass"}]
    work = {"id": label, "project": "model-derived scoped bench verification",
            "sources": sources, "inventory": inventory, "plan": plan, "receipts": receipts,
            "baseline": {"CHECK": {"scope": "required", "source": [basis], "reason": "frozen model"}}}
    independent = {
        "approval": "frozen approved model " + MODEL_FREEZE, "source_sha256": {"model.json": fixture_digest(sources["model.json"])},
        "source_units": {basis: {"status": "mapped", "requirements": ["CHECK"]}}, "inventory_sha256": fixture_digest(inventory),
        "receipts_sha256": fixture_digest(receipts), "target": target,
        "obligations": {"CHECK": {"source": [basis], "scope": "required", "coverage": "all_reachable", "checks": plan["CHECK"]}},
    }
    _, approval_path = adapt(root, work, independent)
    approval = read(approval_path)
    key = next(iter(approval["obligations"]["CHECK"]["conditions"]))
    evidence = {key: {**approval["scope"], "run_id": target["run"], "requirement": "CHECK",
                      "state": state, "id": key, "values": observed}}
    capture_path = root / "model-recomputed.json"
    write(capture_path, evidence)
    approval["quality_evidence"] = {key: f"model-recomputed.json#/{key}"}
    approval["captures"][capture_path.name] = digest(capture_path)
    write(approval_path, approval)
    contract = folder / "quality.json"
    write(contract, {"schema_version": 1, "contract_ref": MODEL_FREEZE, "scope": approval["scope"],
                     "profile": approval["profile"], "conditions": {key: {
                        "method": "json_fields_equal", "requirement": "CHECK", "state": state, "fields": criterion}},
                     "deployment": {"artifacts": {"notice": digest(binary)}, "configurations": {}, "executables": ["notice"]}})
    deploy = folder / "staged"
    deploy.mkdir()
    shutil.copyfile(binary, deploy / "notice")
    verified = folder / "verified"
    command = [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--for-release",
               "--release-approval", str(approval_path), "--release-approval-sha256", digest(approval_path),
               "--quality-contract", str(contract), "--quality-contract-sha256", digest(contract),
               "--deployment-input", str(deploy), "--verified-deployment", str(verified)]
    execution = subprocess.run(command, capture_output=True, text=True, check=False, timeout=15)
    passed = execution.returncode == 0
    assert passed == result["technical_pass"] == (verified / "payload" / "notice").exists()
    if passed:
        assert digest(verified / "payload" / "notice") == digest(binary)
    return {"exit_code": execution.returncode, "verified": passed,
            "stdout": execution.stdout.strip().replace(str(folder.parent), "<lab>"),
            "stderr": execution.stderr.strip().replace(str(folder.parent), "<lab>")}


def check_evidence(skill, root, binary, model, items, observed):
    target_pair = "pair/primary/stale_recovered"
    missing = deepcopy(observed)
    missing["traces"].pop("grid/10/63/37")
    wrong = deepcopy(observed)
    wrong["candidate"] = "sha256:" + "0" * 64
    split = deepcopy(observed)
    split["traces"][target_pair] = [split["traces"]["edge/primary"][0], split["traces"]["edge/stale_recovered"][0]]
    just_values = deepcopy(observed)
    just_values["traces"]["grid/10/63/37"][0]["input"][-1] = 1
    by_control = {}
    for label, evidence in (("missing_item", missing), ("other_candidate", wrong),
                            ("split_session", split), ("wrong_input_combination", just_values)):
        evidence["reported_coverage"] = 100
        assessment = assess(model, items, evidence, "combined", observed["candidate"])
        assert not assessment["technical_pass"] and not assessment["defects"]
        by_control[label] = {"claimed_coverage": 100, "assessment": assessment,
                             "official": official(skill, root / label, binary, model, items, evidence, label)}
    return by_control


def summary(model, items, archive):
    results = {}
    for name in model["profiles"]:
        measurements = [assess(model, items, item["capture"], name, item["candidate"])
                        for item in archive["mutants"].values()]
        results[name] = {"coverage_items": measurements[0]["required"],
                         "with_observed_defects": sum(bool(row["defects"]) for row in measurements),
                         "false_pass_within_frozen_scope": sum(row["technical_pass"] for row in measurements)}
        assert all(row["covered"] == row["required"] for row in measurements)
    found = {}
    for label, item in archive["mutants"].items():
        observed = item["witness"]["traces"]["independent-witness"]
        assert [frame["output"] for frame in observed] != [expected(frame["input"]) for frame in observed], label
        found[label] = {name: outcome["defects"] for name, outcome in item["results"].items()}
        for name in model["profiles"]:
            assert assess(model, items, item["capture"], name, item["candidate"]) == item["results"][name]
    return {"by_profile": results, "by_mutant": found, "new_defects": len(found),
            "known_controls": {key: {name: row["defects"] for name, row in item["results"].items()}
                               for key, item in archive["known"].items()}}


def execute(skill, out):
    model = read(HERE / "model.json")
    source = {name: digest(HERE / name) for name in ("model.json", "derive.py", "frames.c")}
    for name, value in source.items():
        frozen = subprocess.check_output(["git", "show", f"{MODEL_FREEZE}:model-derived-acceptance/{name}"], cwd=HERE)
        assert sha256(frozen).hexdigest() == value
    assert subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip() == SKILL_VERSION
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip()
    assert not out.exists(), out
    items = derive(model)
    batch = mutate_batch(model)
    archive = {"model_commit": MODEL_FREEZE, "skill_commit": SKILL_VERSION, "source_digests": source, "mutants": {}}
    with TemporaryDirectory(prefix="derived-acceptance-") as temp:
        root = Path(temp).resolve()
        clean = materialize(root / "BASE", None)
        baseline = capture(clean, items)
        assert all(assess(model, items, baseline, name, baseline["candidate"])["technical_pass"] for name in model["profiles"])
        archive["baseline"] = {"capture": baseline,
                               "official": official(skill, root / "BASE-official", clean, model, items, baseline, "BASE")}
        archive["controls"] = check_evidence(skill, root, clean, model, items, baseline)
        for ident, mutant in batch.items():
            binary = materialize(root / ident, mutant)
            observed = capture(binary, items)
            witness = capture(binary, {"independent-witness": {"inputs": mutant["witness"]}})
            candidate = "sha256:" + digest(binary)
            results = {name: assess(model, items, observed, name, candidate) for name in model["profiles"]}
            archive["mutants"][ident] = {"spec": mutant, "candidate": candidate, "capture": observed,
                "witness": witness, "results": results,
                "official": official(skill, root / f"{ident}-official", binary, model, items, observed, ident)}
        archive["known"] = {name: old_replay(root / name, name, items, model) for name in ("M5", "M6")}
    counts = summary(model, items, archive)
    out.mkdir(parents=True)
    write(out / "generated-plan.json", items)
    write(out / "mutants.json", batch)
    (out / "measurements.json").write_text(json.dumps(archive, ensure_ascii=False, sort_keys=True,
                                                     separators=(",", ":")) + "\n", encoding="utf-8")
    write(out / "summary.json", counts)
    print(counts["by_profile"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_subparsers(dest="operation", required=True)
    run = operation.add_parser("run")
    run.add_argument("skill", type=Path)
    run.add_argument("output", type=Path)
    score = operation.add_parser("score")
    score.add_argument("archive", type=Path)
    score.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.operation == "run":
        execute(args.skill.resolve(), args.output)
    else:
        frozen_model = read(HERE / "model.json")
        write(args.output, summary(frozen_model, derive(frozen_model), read(args.archive)))
