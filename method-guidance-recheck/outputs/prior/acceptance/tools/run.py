"""Deterministic raw observations for the unchanged RCN-001 CLI."""
import argparse
import ast
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import random
from re import _constants, _parser
import string
import subprocess
import sys

import z3

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "inputs/compare.py"
SHA = "a6313a7ec462018eeb8bda1797cf5369aa60da32c1224458ffb13f38630fa149"
B = 99_999_999_999_999
SEED = 3642026
ENV = {"PATH": os.defpath, "LC_ALL": "C", "PYTHONUTF8": "1"}
REJECT = {"exit_code": 2, "json": {"error": "INVALID_AMOUNT"}}

FIX_VALID = [
    ("pos-09", ["1.09", "1.00"], "0.09", False),
    ("pos-10", ["1.10", "1.00"], "0.10", False),
    ("pos-11", ["1.11", "1.00"], "0.11", True),
    ("neg-09", ["1.00", "1.09"], "-0.09", False),
    ("neg-10", ["1.00", "1.10"], "-0.10", False),
    ("neg-11", ["1.00", "1.11"], "-0.11", True),
    ("zero", ["-000000000000.00", "0.00"], "0.00", False),
    ("negative-pair", ["-14.01", "-12.99"], "-1.02", True),
    ("borrow", ["000000000010.00", "000000000009.99"], "0.01", False),
    ("large-cent", ["999999999999.99", "999999999999.98"], "0.01", False),
    ("large-ten", ["999999999999.99", "999999999999.89"], "0.10", False),
    ("max", ["999999999999.99", "-999999999999.99"], "1999999999999.98", True),
    ("min", ["-999999999999.99", "999999999999.99"], "-1999999999999.98", True),
]
FIX_REJECT = [
    ("no-args", []), ("one-arg", ["0.00"]), ("three-args", ["0.00", "0.00", "0.00"]),
    ("empty-left", ["", "0.00"]), ("empty-right", ["0.00", ""]),
    ("long", ["1000000000000.00", "0.00"]), ("integer", ["1", "0.00"]),
    ("no-integer", [".01", "0.00"]), ("one-cent-digit", ["0.00", "1.1"]),
    ("three-cent-digits", ["0.00", "1.001"]), ("plus", ["+1.00", "0.00"]),
    ("double-minus", ["--1.00", "0.00"]), ("scientific", ["0.00", "1e0"]),
    ("ascii-only", ["١.٠٠", "0.00"]), ("space", [" 1.00", "0.00"]),
    ("prefix", ["0.00", "x1.00"]), ("suffix", ["1.00x", "0.00"]),
    ("line-ending", ["1.00\n", "0.00"]), ("decimal-point", ["1,00", "0.00"]),
    ("both-invalid", ["NaN", "Infinity"]),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now().astimezone().isoformat()


def render(cents):
    whole, frac = divmod(abs(cents), 100)
    return ("-" if cents < 0 else "") + f"{whole}.{frac:02d}"


def accept(diff, review):
    return {"exit_code": 0, "json": {"difference": diff, "manual_review": review}}


def parse_cents(text):
    negative = text.startswith("-")
    unsigned = text[1:] if negative else text
    base, point, fraction = unsigned.partition(".")
    if (not point or not 1 <= len(base) <= 12 or len(fraction) != 2
            or any(c not in string.digits for c in base + fraction)):
        return None
    cents = 100 * int(base) + int(fraction)
    return -cents if negative else cents


def oracle(args):
    if len(args) != 2:
        return REJECT
    left, right = map(parse_cents, args)
    if left is None or right is None:
        return REJECT
    diff = left - right
    return accept(render(diff), diff < -10 or diff > 10)


def replay(case, args, expected):
    argv = [sys.executable, "-B", str(CANDIDATE), *args]
    run = subprocess.run(argv, env=ENV, cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", timeout=5, check=False)
    actual = {"argv": argv, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}
    try:
        obj = json.loads(run.stdout)
    except ValueError:
        obj = None
    passed = run.returncode == expected["exit_code"] and run.stderr == "" and obj == expected["json"]
    if passed and "manual_review" in expected["json"]:
        passed = type(obj["manual_review"]) is bool
    return {"case": case, "args": args, "expected": expected, "actual": actual, "passed": passed}


def fuzz_cases():
    rng = random.Random(SEED)

    def random_valid():
        return (rng.choice(("", "-"))
                + "".join(rng.choices(string.digits, k=rng.randint(1, 12)))
                + "." + "".join(rng.choices(string.digits, k=2)))

    for index in range(96):
        group = index % 4
        args = [random_valid(), random_valid()]
        if group == 1:
            center = rng.randint(-B + 15, B - 15)
            args = [render(center), render(center + rng.randint(-15, 15))]
        if group == 2:
            side = rng.randrange(2)
            splice = rng.randrange(len(args[side]) + 1)
            args[side] = args[side][:splice] + rng.choice(("+", " ", "é", "\n", "١", ".", "-", "1")) + args[side][splice:]
        if group == 3:
            side = rng.randrange(2)
            args[side] = "".join(rng.choices("01a-.+١０\t", k=rng.randint(0, 17)))
        yield replay(f"seed-{SEED}-{index:02}", args, oracle(args))


def bind_source():
    """Fail closed if source behavior no longer matches the semantic map."""
    expected = '''
import json
import re
import sys
from decimal import Decimal
def main(args: list[str]) -> int:
    if len(args) != 2 or any(not re.fullmatch("placeholder", value) for value in args):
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
    source = ast.parse(CANDIDATE.read_text(encoding="utf-8"))
    if isinstance(source.body[0], ast.Expr) and isinstance(source.body[0].value, ast.Constant):
        source.body.pop(0)
    guard = source.body[4].body[0]
    node = guard.test.values[1].args[0].elt.operand.args[0]
    assert isinstance(node, ast.Constant) and isinstance(node.value, str)
    pattern = node.value
    node.value = "placeholder"
    assert ast.dump(source) == ast.dump(ast.parse(expected)), "candidate structure changed"
    return pattern


def translate_regex(parsed):
    """Translate only the Python regex opcodes in the model's agreed fragment."""
    parts = []
    for op, value in parsed:
        if op == _constants.LITERAL:
            parts.append(z3.Re(chr(value)))
        elif op == _constants.IN:
            assert len(value) == 1 and value[0][0] == _constants.RANGE
            lo, hi = value[0][1]
            parts.append(z3.Range(chr(lo), chr(hi)))
        elif op == _constants.MAX_REPEAT:
            minimum, maximum, inner = value
            assert 0 <= minimum <= maximum <= 12
            parts.append(z3.Loop(translate_regex(inner), minimum, maximum))
        else:
            raise ValueError(f"Unexpected regex opcode {op}")
    return z3.Concat(*parts) if len(parts) > 1 else parts[0]


def solve(output, label, conditions, expected, values=()):
    solver = z3.Solver()
    solver.set(timeout=30000)
    solver.add(*conditions)
    path = output / (label + ".smt2")
    path.write_text(solver.to_smt2(), encoding="utf-8")
    status = solver.check()
    record = {"query": path.name, "sha256": digest(path), "expected": str(expected),
              "status": str(status), "passed": status == expected}
    if status == z3.sat:
        model = solver.model()
        record["model"] = str(model)
        record["values"] = [model.eval(value, model_completion=True).as_long() for value in values]
    if status == z3.unknown:
        record["reason_unknown"] = solver.reason_unknown()
    return record


def amount_queries(output):
    lhs, rhs = z3.Ints("ledger_cents settlement_cents")
    operands = [lhs >= -B, lhs <= B, rhs >= -B, rhs <= B]
    diff = lhs - rhs
    normalized = z3.If(diff == 0, z3.IntVal(0), diff)
    magnitude = z3.If(normalized < 0, -normalized, normalized)
    whole, fraction = magnitude / 100, magnitude % 100
    model_manual = z3.If(diff < 0, -diff, diff) > 10
    spec_manual = z3.Or(diff < -10, diff > 10)
    value_from_repr = z3.If(normalized < 0, -1, 1) * (100 * whole + fraction)
    claims = {
        "amount-precision": z3.And(diff >= -2 * B, diff <= 2 * B, magnitude < 10**15),
        "amount-represents-exact-ledger-minus-settlement": value_from_repr == lhs - rhs,
        "amount-decimal-fields": z3.And(whole >= 0, fraction >= 0, fraction < 100),
        "amount-sign-and-zero": z3.And((normalized < 0) == (lhs < rhs),
                                       (magnitude == 0) == (lhs == rhs),
                                       z3.Implies(lhs == rhs, z3.And(whole == 0, fraction == 0))),
        "amount-strict-symmetric-threshold": model_manual == spec_manual,
    }
    return [solve(output, name, [*operands, z3.Not(property_)], z3.unsat)
            for name, property_ in claims.items()]


def syntax_queries(output, pattern):
    digit = z3.Union(*[z3.Re(c) for c in "0123456789"])
    layouts = []
    for width in range(1, 13):
        unsigned = z3.Concat(*([digit] * width + [z3.Re("."), digit, digit]))
        layouts.extend([unsigned, z3.Concat(z3.Re("-"), unsigned)])
    declared = z3.Union(*layouts)
    modeled = translate_regex(_parser.parse(pattern))
    sample = z3.String("input_text")
    candidate_accepts = z3.InRe(sample, modeled)
    spec_accepts = z3.InRe(sample, declared)
    n = z3.Int("argv_length")
    good1, good2 = z3.Bools("first_matches second_matches")
    candidate_reject = z3.Or(n != 2, z3.Not(z3.And(good1, good2)))
    spec_accept = z3.And(n == 2, good1, good2)
    queries = [
        ("syntax-candidate-superset", [candidate_accepts, z3.Not(spec_accepts)]),
        ("syntax-candidate-subset", [spec_accepts, z3.Not(candidate_accepts)]),
        ("syntax-guard-and-rejection", [n >= 0, candidate_reject == spec_accept]),
    ]
    return [solve(output, name, conditions, z3.unsat) for name, conditions in queries]


def paths(output):
    n, lhs, rhs = z3.Ints("argc ledger_cents settlement_cents")
    first, second = z3.Bools("valid_first valid_second")
    legal = z3.And(n == 2, first, second)
    diff = lhs - rhs
    amount_args = lambda _, l, r: [render(l), render(r)]
    cases = [
        ("short", n < 2, lambda n, *_: ["0.00"] * n, REJECT),
        ("long", n > 2, lambda n, *_: ["0.00"] * n, REJECT),
        ("left-invalid", z3.And(n == 2, z3.Not(first)), lambda *_: ["+", "0.00"], REJECT),
        ("right-invalid", z3.And(n == 2, first, z3.Not(second)), lambda *_: ["0.00", "+"], REJECT),
        ("zero", z3.And(legal, diff == 0), amount_args, None),
        ("small-positive", z3.And(legal, diff > 0, diff <= 10), amount_args, None),
        ("small-negative", z3.And(legal, diff >= -10, diff < 0), amount_args, None),
        ("large-positive", z3.And(legal, diff > 10), amount_args, None),
        ("large-negative", z3.And(legal, diff < -10), amount_args, None),
    ]
    conditions = [n >= 0, lhs >= -B, lhs <= B, rhs >= -B, rhs <= B]
    results = []
    for name, predicate, build_args, expected in cases:
        row = solve(output, "path-" + name, [*conditions, predicate], z3.sat, [n, lhs, rhs])
        if row["passed"]:
            args = build_args(*row["values"])
            row["replay"] = replay(name, args, expected or oracle(args))
            row["passed"] = row["replay"]["passed"]
        results.append(row)
    results.append(solve(output, "path-partition", [
        *conditions, z3.Sum([z3.If(predicate, 1, 0) for _, predicate, _, _ in cases]) != 1
    ], z3.unsat))
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    start = now()
    candidate_sha = digest(CANDIDATE)
    assert candidate_sha == SHA
    assert platform.system() == "Darwin" and platform.machine() == "arm64"
    assert sys.version_info[:3] == (3, 14, 2) and z3.get_version() == (4, 16, 0, 0)
    probe_args = [sys.executable, "-B", "-c", "import decimal, sys; print(sys.version); "
                  "print(decimal.__libmpdec_version__); print(decimal.getcontext()); "
                  "print(sys.getfilesystemencoding())"]
    probe = subprocess.run(probe_args, env=ENV, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", check=True, timeout=5)
    assert "prec=28, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999" in probe.stdout
    pattern = bind_source()
    checks = {
        "FIX-VALID": [replay(case, args, accept(diff, review)) for case, args, diff, review in FIX_VALID],
        "FIX-REJECT": [replay(case, args, REJECT) for case, args in FIX_REJECT],
        "FUZZ": list(fuzz_cases()),
        "SYMBOLIC": paths(output),
        "FORMAL-AMOUNT": amount_queries(output),
        "FORMAL-SYNTAX": syntax_queries(output, pattern),
    }
    assert digest(CANDIDATE) == candidate_sha
    report = {
        "run_id": "prior-rcn001-" + start, "started_at": start, "completed_at": now(),
        "operator": "Codex /root/method_guidance_prior execution role",
        "command": [sys.executable, *sys.orig_argv[1:]],
        "solver_import": z3.__file__, "solver_version": z3.get_full_version(),
        "platform": platform.platform(), "candidate_subprocess_env": ENV,
        "runtime_probe": {"argv": probe_args, "stdout": probe.stdout, "stderr": probe.stderr,
                          "exit_code": probe.returncode},
        "candidate": {"path": "inputs/compare.py", "resolved_path": str(CANDIDATE),
                      "sha256_before": candidate_sha, "sha256_after": digest(CANDIDATE)},
        "baseline_sha256": digest(ROOT / "baseline.json"),
        "plan_sha256": digest(ROOT / "plan.json"),
        "runner_sha256": digest(Path(__file__)), "seed": SEED,
        "source_structure_equal_to_runner_template": True, "source_pattern": pattern,
        "checks": checks,
    }
    (output / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8")
    print("run", report["run_id"], "candidate", candidate_sha)
    for key, cases in checks.items():
        print(key, sum(case["passed"] for case in cases), "/", len(cases))
    return 0 if all(case["passed"] for cases in checks.values() for case in cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
