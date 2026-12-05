"""Measure which deliberately weakened acceptance rules the regression can detect."""

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import ModuleType

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
V1 = "87792acd288ca9f46ccd20f6f8f1c05808b71383"
FREEZE = "50bd2008af7fc30797addd3fa9af1a79f5f3f274"
SKILL = "51b440ede3d7c5733731b1e588a02309fe325f15"
LEGACY = LAB / "stage-fault-injection/run.py"
VALIDATOR = "scripts/validate_assessment.py"


def pinned(root, path, revision):
    data = (root / path).read_bytes()
    recorded = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=root)
    if data != recorded:
        raise ValueError(f"frozen data changed: {path}")
    return data.decode("utf-8")


def stage_module(source):
    module = ModuleType("sufficiency_stage_checks")
    module.__file__ = str(LEGACY)
    # The only executable input here is the pinned lab script with one frozen rule change.
    exec(compile(source, str(LEGACY), "exec"), module.__dict__)
    return module


def mutate(source, probe):
    if source.count(probe["match"]) != 1:
        raise ValueError(f"{probe['id']} must modify exactly one frozen rule")
    return source.replace(probe["match"], probe["replace"], 1)


def summary(rows):
    counts = Counter(probe["stage"] for probe in rows)
    return [
        {"stage": stage, "probes": counts[stage],
         "v1_detected": sum(bool(row["detected_by_v1"]) for row in rows if row["stage"] == stage),
         "expanded_detected": sum(bool(row["detected_by_v1"] or row["detected_by_additions"])
                                  for row in rows if row["stage"] == stage)}
        for stage in sorted(counts)
    ]


def run(skill):
    legacy = pinned(LAB, LEGACY.relative_to(LAB).as_posix(), V1)
    official_validator = pinned(skill, VALIDATOR, SKILL)
    probes = json.loads(pinned(LAB, "regression-sufficiency/probes.json", FREEZE))
    module = stage_module(legacy)
    suite = module.pinned_json("stage-fault-injection/cases.json", module.FREEZE)
    v1_ids = {row["id"] for row in suite["cases"]}
    additions = probes["additional_cases"]
    suite["cases"] += additions
    measured = []
    with TemporaryDirectory(dir=LAB) as scratch_name:
        scratch = Path(scratch_name)
        generated_script = scratch / VALIDATOR
        generated_script.parent.mkdir()
        normal = module.evaluate(deepcopy(suite), skill, scratch)
        if not all(row["scored"] for row in normal):
            raise ValueError([row for row in normal if not row["scored"]])
        for probe in probes["mutants"]:
            cases = [row for row in suite["cases"] if row["stage"] == probe["stage"]]
            narrow = {**deepcopy(suite), "cases": cases}
            if probe["stage"] == 5:
                generated_script.write_text(mutate(official_validator, probe), encoding="utf-8")
                actual = module.evaluate(narrow, scratch, scratch)
            else:
                mutated = stage_module(mutate(legacy, probe))
                actual = mutated.evaluate(narrow, skill, scratch)
            failed = [row["case"] for row in actual if not row["scored"]]
            measured.append({
                "probe": probe["id"], "stage": probe["stage"], "regression": probe["description"],
                "detects_engine": "skill-validator" if probe["stage"] == 5 else "lab-script",
                "detected_by_v1": [case for case in failed if case in v1_ids],
                "detected_by_additions": [case for case in failed if case not in v1_ids],
            })
    return {
        "skill_commit": SKILL, "v1_archive": V1, "probe_commit": FREEZE,
        "normal_v1_cases": len(v1_ids), "normal_additional_cases": len(additions),
        "by_stage": summary(measured), "mutations": measured,
        "added_case_results": [row for row in normal if row["case"] not in v1_ids],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path, help="frozen Skill checkout")
    skill = parser.parse_args().skill.resolve()
    print(json.dumps(run(skill), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
