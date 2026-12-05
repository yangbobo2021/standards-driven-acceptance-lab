"""Execute the frozen four-method experiment against the same reconciliation inputs."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys

import z3

from concrete import ORIGINAL, ROOT, create_candidates, fuzz_checks, unit_checks
from model import formal, source_expressions, symbolic


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_trials(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def counts(rows):
    return {"executed": len(rows), "matched": sum(row["match"] for row in rows),
            "mismatches": sum(not row["match"] for row in rows),
            "distinct_inputs": len({tuple(row["args"]) for row in rows}),
            "categories": dict(Counter(row["kind"] for row in rows)),
            "first_mismatch": next((row for row in rows if not row["match"]), None)}


def decimal_context():
    print_context = (
        "import decimal,json; ctx=decimal.getcontext(); "
        "print(json.dumps(dict(precision=ctx.prec, Emin=ctx.Emin, Emax=ctx.Emax, rounding=ctx.rounding)))"
    )
    proc = subprocess.run([sys.executable, "-I", "-B", "-c", print_context],
                          capture_output=True, text=True, check=True, timeout=10)
    return json.loads(proc.stdout)


def started_now():
    return datetime.now(timezone.utc).isoformat()


def run(out, separate_grammar_proof=False):
    out.mkdir(parents=True, exist_ok=False)
    recorded_at = started_now()
    base_environment = decimal_context()
    if base_environment["precision"] < 15 or base_environment["Emin"] > -2 or base_environment["Emax"] < 12:
        raise ValueError("Concrete runtime does not establish the declared exact Decimal assumptions")
    fixture = {name: digest(ORIGINAL.parent / name) for name in ("PROJECT.md", "requirements.md", "compare.py")}
    inputs = create_candidates(out / "variants")
    result = {
        "inputs_sha256": fixture,
        "candidate_sha256": {name: digest(path) for name, path in inputs.items()},
        "python": platform.python_version(),
        "platform": platform.platform(),
        "solver": z3.get_version_string(),
        "separate_grammar_proof": separate_grammar_proof,
        "isolated_cli_decimal_context": base_environment,
        "runs": {},
    }
    for name, path in inputs.items():
        base = out / name
        base.mkdir()
        units = unit_checks(path)
        fuzz = fuzz_checks(path)
        save_json(base / "unit.json", units)
        save_trials(base / "fuzz.jsonl.gz", fuzz)
        row = {"unit": counts(units), "fuzz": counts(fuzz),
               "symbolic": {"status": "unsupported"}, "formal": {"status": "unsupported"}}
        result["runs"][name] = row
        try:
            pattern, decision = source_expressions(path)
        except ValueError as error:
            if name != "float":
                raise
            row["symbolic"]["reason"] = row["formal"]["reason"] = str(error)
            continue

        sym_dir = base / "sym"
        sym_dir.mkdir()
        paths = symbolic(sym_dir, path, pattern, decision)
        save_json(base / "symbolic.json", paths)
        path_replays = [record["replay"] for record in paths if "replay" in record]
        row["symbolic"] = {"solver_outcomes": dict(Counter(record["result"] for record in paths)),
                           "cli_replay": counts(path_replays)}
        formal_dir = base / "smt"
        formal_dir.mkdir()
        obligations = formal(formal_dir, path, pattern, decision, include_language=not separate_grammar_proof)
        save_json(base / "formal.json", obligations)
        row["formal"] = {"solver_outcomes": {record["id"]: record["result"] for record in obligations},
                         "cli_replay": counts([record["replay"] for record in obligations if "replay" in record])}

    result["runner_files_sha256"] = {p.name: digest(p) for p in Path(__file__).parent.glob("*.py")}
    save_json(out / "summary.json", result)
    save_json(out / "receipt.json", {"started_at": recorded_at, "finished_at": started_now(),
                                    "command": [sys.executable, *sys.argv],
                                    "candidate_relative": str(ORIGINAL.relative_to(ROOT)),
                                    "design_sha256": digest(Path(__file__).with_name("DESIGN.md")),
                                    "summary_sha256": digest(out / "summary.json")})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--separate-grammar-proof", action="store_true",
                        help="defer the grammar obligation to language.py")
    options = parser.parse_args()
    run(options.output, options.separate_grammar_proof)
