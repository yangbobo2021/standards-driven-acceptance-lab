"""Recompute expected values in integer cents, then replay the evidence matrix."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
AMOUNT = re.compile(r"(-?)([0-9]{1,12})\.[0-9]{2}")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cents(value):
    return int(value.replace(".", ""))


def expected(args):
    if not all(AMOUNT.fullmatch(value) for value in args):
        return 2, {"error": "INVALID_AMOUNT"}
    delta = cents(args[0]) - cents(args[1])
    magnitude = abs(delta)
    amount = f"{'-' if delta < 0 else ''}{magnitude // 100}.{magnitude % 100:02}"
    return 0, {"difference": amount, "manual_review": magnitude > 10}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    args = parser.parse_args()
    cases = load(ROOT / "experiment/protocol.json")["cases"]
    counts = {}
    for name in ("float", "decimal"):
        run = load(args.evidence / f"receipts/{name}.json")
        candidate = ROOT / f"experiment/candidates/{name}_compare.py"
        assert run["candidate_sha256"] == hashlib.sha256(candidate.read_bytes()).hexdigest()
        failures = []
        for case, record in zip(cases, run["records"], strict=True):
            exit_code, output = expected(case["args"])
            assert record["id"] == case["id"], case["id"]
            assert (exit_code, output) == (case["exit"], case["expected"]), case["id"]
            if record["returncode"] != exit_code or json.loads(record["stdout"]) != output or record["stderr"]:
                failures.append(case["id"])
        counts[name] = (len(cases) - len(failures), len(cases), failures)
    assert counts == {"float": (7, 10, ["TC03", "TC04", "TC08"]), "decimal": (10, 10, [])}, counts

    original = load(args.evidence / "decisions.json")
    expected_decisions = {
        "candidate-float": "product_fail",
        "candidate-decimal": "pass",
        "missing-receipt": "insufficient_evidence",
        "wrong-candidate": "insufficient_evidence",
        "wrong-environment": "insufficient_evidence",
        "missing-case": "insufficient_evidence",
        "bad-shape": "invalid_submission",
        "false-summary": "product_fail",
    }
    assert {name: row["decision"] for name, row in original.items()} == expected_decisions
    assert {item["control"] for item in original["false-summary"]["findings"]} == {"P03", "P04"}
    with tempfile.TemporaryDirectory() as out:
        subprocess.run([sys.executable, "-B", "experiment/run.py", "--output", out], cwd=ROOT, check=True)
        assert original == load(Path(out) / "decisions.json")
    print(f"Integer-cent oracle: {counts}")
    print("Decision and finding matrix reproduced in a clean directory: 8/8")


if __name__ == "__main__":
    main()
