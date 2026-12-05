"""Concrete checks and independent project oracle for the local reconciliation CLI."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import random
import runpy
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "end-to-end-check/inputs/finance/compare.py"
FLOAT = ROOT / "experiment/candidates/float_compare.py"
MAX_CENTS = 99_999_999_999_999
RARE = ("271828182845.90", "271828182846.01")
WIDTH_PATTERN = r"-?[0-9]{1,12}\.[0-9]{2}"
THRESHOLD_EXPR = 'abs(difference) > Decimal("0.10")'


def create_candidates(destination):
    destination.mkdir()
    source = ORIGINAL.read_text(encoding="utf-8")
    if source.count(WIDTH_PATTERN) != 1 or source.count(THRESHOLD_EXPR) != 1:
        raise ValueError("Candidate differs from the frozen source fixture")
    unicode = destination / "unicode_digits.py"
    unicode.write_text(source.replace("[0-9]", r"\d"), encoding="utf-8")
    rare = destination / "rare_negative.py"
    branch = f'({THRESHOLD_EXPR}) and not (Decimal(args[0]) == Decimal("{RARE[0]}") and Decimal(args[1]) == Decimal("{RARE[1]}"))'
    rare.write_text(source.replace(THRESHOLD_EXPR, branch), encoding="utf-8")
    return {"candidate": ORIGINAL, "float": FLOAT, "unicode_digits": unicode, "rare_negative": rare}


def cents(text):
    unsigned = text.removeprefix("-")
    whole, dot, fraction = unsigned.partition(".")
    if not dot or not 1 <= len(whole) <= 12 or len(fraction) != 2:
        raise ValueError(text)
    if any(char not in "0123456789" for char in whole + fraction):
        raise ValueError(text)
    amount = int(whole) * 100 + int(fraction)
    return -amount if text.startswith("-") else amount


def amount(value, width=1):
    whole, fraction = divmod(abs(value), 100)
    sign = "-" if value < 0 else ""
    return f"{sign}{whole:0{width}d}.{fraction:02d}"


def spec(args):
    if len(args) != 2:
        return 2, {"error": "INVALID_AMOUNT"}
    try:
        left, right = map(cents, args)
    except ValueError:
        return 2, {"error": "INVALID_AMOUNT"}
    difference = left - right
    return 0, {"difference": amount(difference),
               "manual_review": difference < -10 or difference > 10}


def concrete_main(main, args):
    out, errors = StringIO(), StringIO()
    exception = None
    with redirect_stdout(out), redirect_stderr(errors):
        try:
            status = main(list(args))
        except Exception as error:
            status = None
            exception = f"{type(error).__name__}: {error}"
    return status, out.getvalue(), errors.getvalue(), exception


def cli(path, args):
    proc = subprocess.run([sys.executable, "-I", "-B", str(path), *args],
                          capture_output=True, encoding="utf-8", timeout=10, check=False)
    return proc.returncode, proc.stdout, proc.stderr, None


def no_duplicate_keys(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("duplicate JSON field")
    return data


def observe(case_id, args, actual, kind=None):
    returncode, stdout, stderr, exception = actual
    expected_code, expected_data = spec(args)
    try:
        parsed = json.loads(stdout, object_pairs_hook=no_duplicate_keys)
    except ValueError:
        parsed = None
    matches = (returncode == expected_code and not exception and type(parsed) is dict
               and parsed.keys() == expected_data.keys()
               and all(type(parsed[k]) is type(v) and parsed[k] == v for k, v in expected_data.items()))
    return {"id": case_id, "kind": kind, "args": list(args),
            "expected": {"exit": expected_code, "json": expected_data},
            "actual": {"exit": returncode, "stdout": stdout, "stderr": stderr, "exception": exception},
            "match": matches}


def unit_inputs():
    boundaries = [(f"delta-{d}", [amount(100 + d), "1.00"]) for d in (-11, -10, -9, 0, 9, 10, 11)]
    return boundaries + [
        ("negative-zero", ["-0.00", "0000.00"]),
        ("maximum-spread", [amount(MAX_CENTS), amount(-MAX_CENTS)]),
        ("high-equality", ["999999999998.17", "999999999998.07"]),
        ("bad-left-precision", [".1", "0.00"]),
        ("bad-right-exponent", ["0.00", "1e0"]),
        ("arity", ["1.00", "0.00", "0.00"]),
    ]


def unit_checks(path):
    target = runpy.run_path(str(path))["main"]
    rows = []
    suite = unittest.TestSuite()

    def verify(case_id, args):
        result = observe(case_id, args, concrete_main(target, args), "fixed")
        rows.append(result)
        if not result["match"]:
            raise AssertionError(case_id)

    for case_id, args in unit_inputs():
        suite.addTest(unittest.FunctionTestCase(lambda key=case_id, inputs=args: verify(key, inputs)))
    result = unittest.TestResult()
    suite.run(result)
    if result.errors or result.testsRun != len(rows):
        raise RuntimeError(result.errors)
    return rows


def random_amount(rng, value=None):
    if value is None:
        width = rng.randint(1, 12)
        value = rng.randrange(-10 ** (width + 2) + 1, 10 ** (width + 2))
    label = amount(value)
    visible_width = len(label.lstrip("-").split(".", 1)[0])
    return amount(value, rng.randint(visible_width, 12))


def fuzz_inputs():
    replacements = ["١", "०", "９", "+", " ", "e", ",", "\n", "\t", ".", "", "0", "−"]
    for seed in (1009, 2017):
        rng = random.Random(seed)
        for index in range(1024):
            args = [random_amount(rng), random_amount(rng)]
            mode = index % 4
            if mode == 1:
                right = rng.randrange(-MAX_CENTS + 100, MAX_CENTS - 99)
                delta = rng.choice([-11, -10, -9, -1, 0, 1, 9, 10, 11])
                args = [random_amount(rng, right + delta), random_amount(rng, right)]
            elif mode == 2:
                side = rng.randrange(2)
                word = args[side]
                offset = rng.randrange(len(word))
                replacement = rng.choice(replacements)
                args[side] = word[:offset] + replacement + word[offset + 1:]
            elif mode == 3:
                args = [random_amount(rng) for _ in range(rng.choice([0, 1, 3, 4]))]
            yield f"{seed}/{index}", args, ("valid", "boundary", "mutation", "arity")[mode]


def fuzz_checks(path):
    target = runpy.run_path(str(path))["main"]
    return [observe(case_id, args, concrete_main(target, args), kind)
            for case_id, args, kind in fuzz_inputs()]
