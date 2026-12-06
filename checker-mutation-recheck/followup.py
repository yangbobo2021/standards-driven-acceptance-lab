"""Check minimal supplemental cases and replay the published measurement decision."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from sweep import BASE, MUTATIONS, classify, evaluate, isolated_copy, load_catalog, read, revision, write


SUPPLEMENTS = {
    "RUN-REF": "RUN-07",
    "STATE-MISSING": "SCOPE-STATE-02",
    "STATE-EXTRA": "SCOPE-STATE-03",
    "DEPLOY-CONTRACT": "DEPLOY-02",
}


def selected_additions(before):
    survived = {mutation for mutation, result in before.items() if result["status"] == "all_green"}
    missing = survived - SUPPLEMENTS.keys()
    if missing:
        raise ValueError(f"no minimal follow-up for {sorted(missing)}")
    return {name: SUPPLEMENTS[name] for name in sorted(survived)}


def comparable(case):
    return case["status"], case.get("checks"), case.get("observed", {}).get("outcome")


def replay_matrix(before, after):
    original = read(before / "original-107.json")
    amended = read(after / "original-expanded.json")
    assert original["skill_revision"] == amended["skill_revision"] == BASE
    originals_unchanged = all(comparable(case) == comparable(amended["cases"][id]) for id, case in original["cases"].items())
    assert originals_unchanged and original["totals"] == {"pass": 107, "fail": 0, "error": 0}
    matrix = {}
    for name in MUTATIONS:
        probe = read(before / f"{name}.json")
        assert probe["cases"].keys() == original["cases"].keys()
        assert probe["catalog_sha256"] == original["catalog_sha256"]
        assert probe["harness_digests"] == original["harness_digests"]
        matrix[name] = classify(probe)
    assert matrix == read(before / "matrix-before.json")
    added = selected_additions(matrix)
    assert set(amended["cases"]) - set(original["cases"]) == set(added.values())
    assert amended["totals"] == {"pass": 107 + len(added), "fail": 0, "error": 0}
    control = read(after / "matched-inventory-control.json")
    assert control["totals"] == {"pass": 1, "fail": 0, "error": 0}
    reruns = {}
    for name, id in added.items():
        tested = read(after / f"{name}-supplements.json")
        assert set(tested["cases"]) == set(added.values())
        assert tested["catalog_sha256"] == amended["catalog_sha256"]
        result = classify(tested)
        assert result["unsafe_release"] == [id] and tested["totals"] == {"pass": len(added) - 1, "fail": 1, "error": 0}
        reruns[name] = result
    return {"loaded_full_baseline": 107, "mutants": len(matrix), "before": matrix, "targeted_supplements": reruns,
            "added": added, "original_full_replay": amended["totals"], "original_107_results_unchanged": originals_unchanged}


def followup(skill, before, after):
    assert revision(skill) == BASE
    after.mkdir(parents=True)
    matrix = read(before / "matrix-before.json")
    assert set(matrix) == set(MUTATIONS)
    added = selected_additions(matrix)
    current = load_catalog()
    new_cases = [case for case in current if case["id"] in added.values()]
    control = {**next(case for case in new_cases if case["id"] == "SCOPE-STATE-02"),
               "id": "CONTROL-EXACT-STATE", "mutation": "reachable_exact", "expected": "released",
               "reason": None, "location": None}
    write(after / "original-expanded.json", evaluate(skill, current))
    write(after / "matched-inventory-control.json", evaluate(skill, [control]))
    with TemporaryDirectory(prefix="checker-supplements-") as directory:
        scratch = Path(directory).resolve()
        for name in added:
            mutant = isolated_copy(skill, scratch / name, name)
            result = evaluate(mutant, new_cases)
            write(after / f"{name}-supplements.json", result)
    write(after / "audit.json", replay_matrix(before, after))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    if args.audit_only:
        assert replay_matrix(args.before, args.after) == read(args.after / "audit.json")
    else:
        followup(args.skill.resolve(), args.before.resolve(), args.after.resolve())
