"""Recompute observation counts without trusting test runner summaries."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
AMOUNT = re.compile(r"(?:-)?[0123456789]{1,12}\.[0123456789]{2}")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind(plan, receipt, evidence):
    assert receipt["candidate_sha256"] == plan["candidate_sha256"] == sha(ROOT / "candidate/compare.py")
    assert receipt["plan_sha256"] == sha(ROOT / "plan.json")
    assert receipt["baseline_sha256"] == plan["baseline_sha256"] == sha(ROOT / "baseline.json")
    assert datetime.fromisoformat(plan["freeze"]["at"]) <= datetime.fromisoformat(receipt["started_at"])
    assert datetime.fromisoformat(receipt["started_at"]) <= datetime.fromisoformat(receipt["finished_at"])
    if "raw_sha256" in receipt:
        assert receipt["raw_sha256"] == sha(evidence)


def check_json(actual, expected):
    return type(actual) is dict and set(actual) == set(expected) and all(
        type(actual[key]) is type(value) and actual[key] == value for key, value in expected.items()
    )


def cents(s):
    return int(s.replace(".", ""))


def expected_observation(args):
    if len(args) != 2 or not all(AMOUNT.fullmatch(s) for s in args):
        return 2, {"error": "INVALID_AMOUNT"}
    delta = cents(args[0]) - cents(args[1])
    prefix = "-" if delta < 0 else ""
    digits = str(abs(delta)).zfill(3)
    return 0, {"difference": prefix + digits[:-2] + "." + digits[-2:],
               "manual_review": delta < -10 or delta > 10}


def summarize_cli(plan, evidence, mode):
    receipt = read(evidence / f"{mode}-receipt.json")
    raw = evidence / f"{mode}.ndjson"
    bind(plan, receipt, raw)
    rows = [json.loads(line) for line in raw.read_text(encoding="utf8").splitlines()]
    fixed = read(ROOT / "tools/point-cases.json")
    if mode == "point":
        assert len(rows) == len(fixed)
        for row, vector in zip(rows, fixed):
            assert all(row[key] == vector[key] for key in vector)
    else:
        assert len(rows) == receipt["strategy"]["budget"] == 120
        assert receipt["strategy"]["seed"] == 20261205
        assert Counter(row["strategy"] for row in rows) == receipt["strategies"]
    assert len({row["id"] for row in rows}) == len(rows)
    statistics = {}
    for row in rows:
        assert row["run_id"] == receipt["run_id"]
        code, desired = expected_observation(row["argv"])
        assert row["expected"]["exit"] == code and check_json(row["expected"]["json"], desired)
        actual = row["actual"]
        try:
            output = json.loads(actual["stdout"])
        except ValueError:
            output = None
        passed = actual["exit"] == code and not actual["stderr"] and check_json(output, desired)
        assert row["passed"] == passed
        stat = statistics.setdefault(row["check"], {"executed": 0, "passed": 0})
        stat["executed"] += 1
        stat["passed"] += passed
    zones = Counter(row["zone"] for row in rows)
    assert zones == receipt["zones"]
    if mode == "fuzz":
        assert set(zones) == {"arity_invalid", "left_invalid", "right_invalid", "below_-10", "at_-10", "strictly_inside", "at_10", "above_10"}
    for ident, stat in statistics.items():
        for key in ("executed", "passed"):
            assert stat[key] == receipt["checks"][f"{ident}.{key}"]
    return statistics, rows


def summarize_formal(plan, evidence, point_rows):
    path = evidence / "formal.json"
    formal = read(path)
    bind(plan, formal, path)
    items = {item["id"]: item for item in formal["observations"]}
    assert set(items) == {"F-ARITH", "F-SYNTAX", "F-REJECT"}
    import z3
    arith = items["F-ARITH"]
    assert arith["solver_version"] == formal["executor"]["z3"] == z3.get_full_version()
    ctx = arith["context_observation"]["context"]
    assert ctx["precision"] >= 15 and ctx["emin"] <= -2 and ctx["emax"] >= 12
    results = {}
    assert len(arith["queries"]) == 6
    for query in arith["queries"]:
        solver = z3.Solver()
        solver.set(timeout=5000)
        solver.from_file(str(evidence / query["query"]))
        answer = str(solver.check())
        assert answer == query["result"]
        results[query["id"]] = answer
    assert all(answer == "unsat" for answer in results.values())
    grammar = items["F-SYNTAX"]
    assert not grammar["symmetric_difference_accepting_states"]
    assert grammar["transitions_checked"] == grammar["states_visited"] * len(grammar["alphabet"])
    for source, char, target in grammar["transitions"]:
        assert char in grammar["alphabet"]
        actual, expected = source
        observed_accept = actual in grammar["candidate_symbolic_words"]
        oracle_accept = expected == ["minor", 2]
        assert observed_accept == oracle_accept
    reject = items["F-REJECT"]
    by_id = {row["id"]: row for row in point_rows}
    assert reject["point_evidence_sha256"] == sha(evidence / "point.ndjson")
    assert len(reject["paths"]) == 4
    for path in reject["paths"]:
        for case in path["replay"]:
            row = by_id[case]
            expected_exit = 0 if path["expected"] == "success branch" else 2
            assert row["actual"]["exit"] == expected_exit and row["passed"]
    assert all(item["passed"] for item in items.values())
    return {
        "F-ARITH": {"executed": len(results), "passed": len(results), "solver_replay": results},
        "F-SYNTAX": {"product_states": grammar["states_visited"], "transitions": grammar["transitions_checked"]},
        "F-REJECT": {"partitions": len(reject["paths"])},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--formal", action="store_true")
    args = parser.parse_args()
    plan = read(ROOT / "plan.json")
    baseline = read(ROOT / "baseline.json")
    assert baseline["schema_version"] == 1 and baseline["profile"] == "jrt-0364-2026"
    ids = {item["id"] for item in plan["checks"]}
    assert len(ids) == len(plan["checks"]) == 7
    assert {item["id"] for item in baseline["requirements"] if item["disposition"] == "required"} == {
        requirement for check in plan["checks"] for requirement in check["requirement_ids"]
    }
    for artifact in plan["freeze_inputs"]:
        path = (ROOT / artifact["path"]).resolve()
        assert path.is_relative_to(ROOT) and artifact["sha256"] == sha(path)
    point, point_rows = summarize_cli(plan, args.evidence, "point")
    fuzz, fuzz_rows = summarize_cli(plan, args.evidence, "fuzz")
    proof = summarize_formal(plan, args.evidence, point_rows) if args.formal else {}
    observed_checks = set(point) | set(fuzz) | set(proof)
    assert observed_checks <= ids
    summary = {
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "planned": len(plan["checks"]), "executed": len(observed_checks),
        "passed": sum(stat["passed"] == stat["executed"] for stat in (point | fuzz).values()) + len(proof),
        "observed_cli": {"count": len(point_rows) + len(fuzz_rows), "checks": point | fuzz},
        "formal": proof, "pending": sorted(ids - observed_checks),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
