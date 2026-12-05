"""Run the unchanged candidate through its CLI, retaining each process observation."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "candidate/compare.py"
INVALID = {"exit": 2, "json": {"error": "INVALID_AMOUNT"}}
CHILD_ENV = {
    "PATH": "/usr/bin:/bin",
    "LC_ALL": "C",
    "TZ": "UTC",
    "PYTHONUTF8": "1",
    "PYTHONCOERCECLOCALE": "0",
}
SEED = 20261205
MAX_CENTS = 99_999_999_999_999


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def baseline_identity():
    return {
        "candidate_id": "RCN-001-compare",
        "candidate_path": "candidate/compare.py",
        "candidate_sha256": digest(CANDIDATE),
        "baseline_sha256": digest(ROOT / "baseline.json"),
        "plan_sha256": digest(ROOT / "plan.json"),
    }


def parse_cents(value):
    # Independent character-based oracle, including leading zeros and negative zero.
    sign = -1 if value.startswith("-") else 1
    unsigned = value[1:] if sign < 0 else value
    major, dot, minor = unsigned.partition(".")
    if dot != "." or not (1 <= len(major) <= 12 and len(minor) == 2):
        raise ValueError("length")
    if any(not "0" <= digit <= "9" for digit in major + minor):
        raise ValueError("digit")
    return sign * (100 * int(major) + int(minor))


def oracle(argv):
    if len(argv) != 2:
        return INVALID
    try:
        delta = parse_cents(argv[0]) - parse_cents(argv[1])
    except ValueError:
        return INVALID
    major, minor = divmod(abs(delta), 100)
    difference = f"{'-' if delta < 0 else ''}{major}.{minor:02d}"
    return {"exit": 0, "json": {"difference": difference, "manual_review": not -10 <= delta <= 10}}


def money(value, rng):
    major, minor = divmod(abs(value), 100)
    width = rng.randint(len(str(major)), 12)
    negative = value < 0 or (value == 0 and rng.choice([True, False]))
    return f"{'-' if negative else ''}{major:0{width}d}.{minor:02d}"


def generate():
    rng = random.Random(SEED)
    for _ in range(40):
        yield "valid_wide", [money(rng.randint(-MAX_CENTS, MAX_CENTS), rng) for _ in range(2)]
    offsets = [-11, -10, -9, 0, 9, 10, 11, -1]
    for index in range(32):
        offset = offsets[index % len(offsets)]
        anchor = rng.randint(-MAX_CENTS + 11, MAX_CENTS - 11)
        yield "valid_near", [money(anchor + offset, rng), money(anchor, rng)]

    mutations = [
        ("plus", lambda s: "+" + s),
        ("whitespace", lambda s: s + "\t"),
        ("unicode", lambda s: s[:-1] + rng.choice("０𝟡١")),
        ("bad_integer_length", lambda s: rng.choice("0123456789") * 13 + s[-3:]),
        ("bad_fraction_length", lambda s: s + "1"),
        ("separator", lambda s: s.replace(".", ",")),
        ("embedded_newline", lambda s: s[:1] + "\n" + s[1:]),
        ("exponent", lambda s: s + "e3"),
        ("empty", lambda s: ""),
    ]
    for index in range(48):
        argv = [money(rng.randint(-MAX_CENTS, MAX_CENTS), rng) for _ in range(2)]
        strategy = index % 12
        if strategy == 9:
            yield "arity_zero", []
            continue
        if strategy == 10:
            yield "arity_one", argv[:1]
            continue
        if strategy == 11:
            yield "arity_three", [*argv, "0.00"]
            continue
        name, mutate = mutations[strategy]
        side = index % 2 if index < 24 else 1 - index % 2
        argv[side] = mutate(argv[side])
        yield name, argv


def decision_zone(argv):
    if len(argv) != 2:
        return "arity_invalid"
    try:
        left = parse_cents(argv[0])
    except ValueError:
        return "left_invalid"
    try:
        right = parse_cents(argv[1])
    except ValueError:
        return "right_invalid"
    delta = left - right
    if delta < -10:
        return "below_-10"
    if delta in (-10, 10):
        return f"at_{delta}"
    if delta > 10:
        return "above_10"
    return "strictly_inside"


def observe(argv, expected):
    proc = subprocess.run(
        [sys.executable, "-B", str(CANDIDATE), *argv],
        cwd=ROOT, env=CHILD_ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        timeout=5,
    )
    stdout = proc.stdout.decode("utf8", errors="backslashreplace")
    stderr = proc.stderr.decode("utf8", errors="backslashreplace")
    try:
        actual_json = json.loads(stdout)
    except ValueError:
        actual_json = None
    actual = {"exit": proc.returncode, "json": actual_json, "stdout": stdout, "stderr": stderr}
    same_json_types_and_values = json.dumps(actual_json, sort_keys=True) == json.dumps(
        expected["json"], sort_keys=True
    )
    return actual, proc.returncode == expected["exit"] and same_json_types_and_values and not stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["point", "fuzz"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    plan = read_json(ROOT / "plan.json")
    identity = baseline_identity()
    if identity["candidate_sha256"] != plan["candidate_sha256"]:
        raise RuntimeError("Candidate differs from frozen plan")
    started_at = now()
    if datetime.fromisoformat(started_at) < datetime.fromisoformat(plan["freeze"]["at"]):
        raise RuntimeError("Frozen plan is dated after run")
    start_clock = time.monotonic()
    run_id = {"point": "RCN-001-POINT", "fuzz": "RCN-001-FUZZ"}[args.mode]
    rows = (
        read_json(ROOT / "tools/point-cases.json")
        if args.mode == "point"
        else [
            {"id": f"G{index:03}", "check": "F-GEN", "strategy": strategy, "argv": argv, "expected": oracle(argv)}
            for index, (strategy, argv) in enumerate(generate(), 1)
        ]
    )
    counters = Counter()
    zones = Counter()
    strategies = Counter()
    failure_ids = []
    with (args.output / f"{args.mode}.ndjson").open("w", encoding="utf8") as raw:
        for row in rows:
            actual, passed = observe(row["argv"], row["expected"])
            zone = decision_zone(row["argv"])
            raw.write(json.dumps({"run_id": run_id, **row, "zone": zone, "actual": actual, "passed": passed}, ensure_ascii=False) + "\n")
            counters[f"{row['check']}.executed"] += 1
            counters[f"{row['check']}.passed"] += int(passed)
            zones[zone] += 1
            if row.get("strategy"):
                strategies[row["strategy"]] += 1
            if not passed:
                failure_ids.append(row["id"])

    if digest(CANDIDATE) != identity["candidate_sha256"]:
        raise RuntimeError("Candidate changed during the run")
    write_json(
        args.output / f"{args.mode}-receipt.json",
        {
            **identity, "run_id": run_id, "actor": "Codex / method_guidance_current 验收执行",
            "started_at": started_at, "finished_at": now(), "duration_s": round(time.monotonic() - start_clock, 3),
            "invocation": [sys.executable, "-B", *sys.argv],
            "candidate_invocation": [sys.executable, "-B", str(CANDIDATE), "<argv in each raw row>"],
            "executor": {"python": sys.version, "executable": sys.executable, "platform": platform.platform(),
                         "cwd": str(ROOT), "child_env": CHILD_ENV, "candidate_timeout_seconds": 5},
            "strategy": {"seed": SEED, "budget": 120, "oracle": "parse_cents / oracle in tools/run_cases.py"} if args.mode == "fuzz" else {"fixed_vectors": "tools/point-cases.json"},
            "checks": dict(counters), "zones": dict(zones), "strategies": dict(strategies),
            "failure_ids": failure_ids, "raw_sha256": digest(args.output / f"{args.mode}.ndjson"),
        },
    )
    print(f"{run_id}: {len(rows) - len(failure_ids)}/{len(rows)} passed; failed={failure_ids}")
    return bool(failure_ids)


if __name__ == "__main__":
    raise SystemExit(main())
