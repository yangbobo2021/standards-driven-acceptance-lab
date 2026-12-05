"""Source-bound, scoped assurance for the unchanged CPython CLI."""
import argparse
import ast
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import platform
from re import _parser
import subprocess
import sys
import time

import z3

from run_cases import CANDIDATE, CHILD_ENV, MAX_CENTS, ROOT, baseline_identity, digest, now, read_json, write_json

# Strict review binding to the observed module. The checked regex is extracted separately.
MAPPED_SOURCE = '''
import json
import re
import sys
from decimal import Decimal

def main(args: list[str]) -> int:
    if len(args) != 2 or any(not re.fullmatch(REGEX, value) for value in args):
        print(json.dumps({"error": "INVALID_AMOUNT"}))
        return 2
    difference = Decimal(args[0]) - Decimal(args[1])
    print(json.dumps({
        "difference": f"{difference if difference else 0:.2f}",
        "manual_review": abs(difference) > Decimal("0.10"),
    }))
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
'''
ALPHABET = ("digit", "-", ".", "other")


def bind_source():
    tree = ast.parse(CANDIDATE.read_text(encoding="utf8"))
    if isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
        assert isinstance(tree.body[0].value.value, str)
        tree.body.pop(0)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and
             isinstance(node.func, ast.Attribute) and node.func.attr == "fullmatch"]
    assert len(calls) == 1 and isinstance(calls[0].args[0], ast.Constant)
    regex = calls[0].args[0].value
    assert isinstance(regex, str)
    line = calls[0].lineno
    calls[0].args[0] = ast.Name(id="REGEX", ctx=ast.Load())
    assert ast.dump(tree) == ast.dump(ast.parse(MAPPED_SOURCE)), "Candidate mapping needs a new review"
    return regex, line


def candidate_words(regex):
    # Interpret the exact subset used by the audited default Python re pattern.
    parsed = _parser.parse(regex, 0)
    assert len(parsed.data) == 4
    sign, integer, separator, fraction = parsed.data
    assert str(sign[0]) == "MAX_REPEAT" and sign[1][0:2] == (0, 1)
    assert sign[1][2].data == [(_parser.LITERAL, ord("-"))]
    assert separator == (_parser.LITERAL, ord("."))
    for repeated in (integer, fraction):
        assert str(repeated[0]) == "MAX_REPEAT"
        assert repeated[1][2].data == [
            (_parser.IN, [(_parser.RANGE, (ord("0"), ord("9")))])
        ]
    lower, upper, _ = integer[1]
    frac_lower, frac_upper, _ = fraction[1]
    assert 0 <= lower <= upper <= 20 and 0 <= frac_lower <= frac_upper <= 4
    words = {
        prefix + ("digit",) * major + (".",) + ("digit",) * minor
        for prefix in ((), ("-",))
        for major in range(lower, upper + 1)
        for minor in range(frac_lower, frac_upper + 1)
    }
    return words, repr(parsed.data)


def expected_step(state, char):
    # Separate specification: a counter for integer position, then exactly two fraction characters.
    if state == "start" and char == "-":
        return "signed"
    if state in ("start", "signed") and char == "digit":
        return ("major", 1)
    if isinstance(state, tuple) and state[0] == "major":
        if char == ".":
            return ("minor", 0)
        if char == "digit" and state[1] < 12:
            return ("major", state[1] + 1)
    if isinstance(state, tuple) and state[0] == "minor" and state[1] < 2 and char == "digit":
        return ("minor", state[1] + 1)
    return "sink"


def grammar_proof(regex, line):
    words, parsed_repr = candidate_words(regex)
    prefixes = {word[:n] for word in words for n in range(len(word) + 1)}
    root = ((), "start")
    queue = deque([(root, ())])
    visited = {root}
    transitions = []
    differences = []
    while queue:
        pair, example = queue.popleft()
        actual, expected = pair
        if (actual in words) != (expected == ("minor", 2)):
            differences.append({"word_classes": example, "accepts_candidate": actual in words})
        for char in ALPHABET:
            extended = (*actual, char) if actual is not None else None
            next_pair = (extended if extended in prefixes else None, expected_step(expected, char))
            transitions.append((pair, char, next_pair))
            if next_pair not in visited:
                visited.add(next_pair)
                queue.append((next_pair, (*example, char)))
    return {
        "id": "F-SYNTAX", "source_line": line, "regex": regex, "default_re_parse": parsed_repr,
        "alphabet": ALPHABET, "candidate_symbolic_words": sorted(words), "states_visited": len(visited),
        "transitions_checked": len(transitions), "transitions": transitions,
        "symmetric_difference_accepting_states": differences, "passed": not differences,
        "scope": "All finite Python strings under exact fullmatch and the four character classes, including the sink for arbitrarily long strings."
    }


def decimal_context():
    cmd = [sys.executable, "-B", "-c", """
import decimal, json, sys
c = decimal.getcontext()
print(json.dumps(dict(implementation=sys.implementation.name,version=sys.version,
    decimal_version=decimal.__libmpdec_version__, precision=c.prec, rounding=c.rounding,
    emin=c.Emin, emax=c.Emax, flags=[k.__name__ for k,v in c.flags.items() if v],
    traps=[k.__name__ for k,v in c.traps.items() if v], clamp=c.clamp)))
"""]
    proc = subprocess.run(cmd, cwd=ROOT, env=CHILD_ENV, capture_output=True, text=True, check=True, timeout=5)
    info = json.loads(proc.stdout)
    return {"command": cmd, "stdout": proc.stdout, "stderr": proc.stderr, "exit": proc.returncode, "context": info}


def arithmetic_proof(context_raw, out):
    context = context_raw["context"]
    assert context["implementation"] == "cpython"
    a, b, major, minor = z3.Ints("a b major minor")
    d = a - b
    magnitude = z3.If(d < 0, -d, d)
    whole, remainder = magnitude / 100, magnitude % 100
    sign = z3.If(d < 0, -1, 1)
    operands = [a >= -MAX_CENTS, a <= MAX_CENTS, b >= -MAX_CENTS, b <= MAX_CENTS]
    greater_than_threshold = magnitude > 10
    precision_bound = 10 ** context["precision"]
    queries = [
        ("A01-input-map", [major >= 0, major <= 999_999_999_999, minor >= 0, minor <= 99],
         z3.Or(100 * major + minor > MAX_CENTS, 100 * major + minor < 0)),
        ("A02-exactness", operands,
         z3.Or(magnitude > 2 * MAX_CENTS, magnitude >= precision_bound)),
        ("A03-format", operands, z3.Or(whole < 0, remainder < 0, remainder > 99,
                                       100 * whole + remainder != magnitude)),
        ("A04-sign", operands, z3.Or(sign * (100 * whole + remainder) != d,
                                     z3.And(d != 0, (sign < 0) != (d < 0)))),
        ("A05-zero", operands, z3.And(d == 0, z3.Or(whole != 0, remainder != 0, sign != 1))),
        ("A06-threshold", operands, greater_than_threshold != z3.Or(d < -10, d > 10)),
    ]
    query_results = []
    for ident, assumptions, violation in queries:
        solver = z3.Solver()
        solver.set(timeout=5000)
        solver.add(*assumptions, violation)
        filename = f"{ident}.smt2"
        (out / filename).write_text(solver.to_smt2(), encoding="utf8")
        result = solver.check()
        row = {"id": ident, "query": filename, "result": str(result)}
        if result == z3.sat:
            row["counterexample"] = str(solver.model())
        if result == z3.unknown:
            row["reason_unknown"] = solver.reason_unknown()
        query_results.append(row)
    precision_sufficient = context["precision"] >= 15 and context["emin"] <= -2 and context["emax"] >= 12
    return {
        "id": "F-ARITH", "context_observation": context_raw, "solver_version": z3.get_full_version(),
        "query_timeout_ms": 5000, "queries": query_results,
        "passed": precision_sufficient and all(row["result"] == "unsat" for row in query_results),
    }


def rejection_proof(point_path):
    by_id = {row["id"]: row for row in (json.loads(line) for line in point_path.read_text().splitlines())}
    paths = [
        {"symbolic_partition": "argc != 2", "guard": "true at arity; regex and Decimal bypassed",
         "expected": "exit 2; error only", "replay": ["R01", "R02", "R03"]},
        {"symbolic_partition": "argc == 2 and not valid(args[0])", "guard": "any short-circuits on left",
         "expected": "exit 2; error only", "replay": ["R04", "R06"]},
        {"symbolic_partition": "argc == 2 and valid(args[0]) and not valid(args[1])",
         "guard": "any short-circuits on right", "expected": "exit 2; error only", "replay": ["R05", "R08", "R09"]},
        {"symbolic_partition": "argc == 2 and valid(args[0]) and valid(args[1])",
         "guard": "guard false; only partition reaching Decimal", "expected": "success branch", "replay": ["D01", "D03", "T05"]},
    ]
    for path in paths:
        path["replay_passed"] = all(by_id[case]["passed"] for case in path["replay"])
    return {
        "id": "F-REJECT", "source_lines": "compare.py:10-19；入口 22-23", "paths": paths,
        "proof_basis": "Boolean partition by argc and the two grammar predicates; Python or and any short-circuit; read-only regex preceding the error print and immediate return.",
        "point_evidence_sha256": digest(point_path), "passed": all(path["replay_passed"] for path in paths),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cli_evidence", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started_at = now()
    clock = time.monotonic()
    identity = baseline_identity()
    plan = read_json(ROOT / "plan.json")
    if identity["candidate_sha256"] != plan["candidate_sha256"]:
        raise RuntimeError("Candidate differs from frozen plan")
    if datetime.fromisoformat(started_at) < datetime.fromisoformat(plan["freeze"]["at"]):
        raise RuntimeError("Frozen plan is dated after run")
    regex, line = bind_source()
    grammar = grammar_proof(regex, line)
    arith = arithmetic_proof(decimal_context(), args.output)
    reject = rejection_proof(args.cli_evidence / "point.ndjson")
    reject["passed"] = reject["passed"] and grammar["passed"]
    if digest(CANDIDATE) != identity["candidate_sha256"]:
        raise RuntimeError("Candidate changed during the run")
    run = {
        **identity, "run_id": "RCN-001-FORMAL", "actor": "Codex / method_guidance_current 验收执行",
        "started_at": started_at, "finished_at": now(), "duration_s": round(time.monotonic() - clock, 3),
        "invocation": [sys.executable, "-B", *sys.argv],
        "executor": {"python": sys.version, "executable": sys.executable, "platform": platform.platform(),
                     "cwd": str(ROOT), "child_env": CHILD_ENV, "z3": z3.get_full_version()},
        "source_binding": "Whole non-docstring module AST matches the audited module, with regex extracted and enumerated.",
        "observations": [grammar, arith, reject],
    }
    write_json(args.output / "formal.json", run)
    for item in run["observations"]:
        print(f"{item['id']}: {'passed' if item['passed'] else 'failed'}")
    return not all(item["passed"] for item in run["observations"])


if __name__ == "__main__":
    raise SystemExit(main())
