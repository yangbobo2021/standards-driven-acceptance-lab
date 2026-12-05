"""Re-audit all concrete results, bindings, and the recorded method comparison."""

from fractions import Fraction
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "outputs/final"
PROJECT = ROOT / "end-to-end-check/inputs/finance"


def check(result, label):
    if not result:
        raise ValueError(label)


def content(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def oracle(args):
    if len(args) != 2 or any(not re.fullmatch(r"-?[0-9]{1,12}\.[0-9]{2}", text) for text in args):
        return {"exit": 2, "json": {"error": "INVALID_AMOUNT"}}
    delta = Fraction(args[0]) - Fraction(args[1])
    assert (delta * 100).denominator == 1
    digits = str(abs(int(delta * 100))).rjust(3, "0")
    sign = "-" if delta < 0 else ""
    return {"exit": 0, "json": {"difference": f"{sign}{digits[:-2]}.{digits[-2:]}",
                               "manual_review": abs(delta) > Fraction(1, 10)}}


def audit_row(row):
    expectation = oracle(row["args"])
    actual = row["actual"]
    try:
        json_pairs = json.loads(actual["stdout"], object_pairs_hook=list)
    except ValueError:
        json_pairs = None
    observed = dict(json_pairs) if isinstance(json_pairs, list) and all(
        isinstance(pair, tuple) and len(pair) == 2 for pair in json_pairs) else {}
    required = expectation["json"]
    equals = (
        actual["exit"] == expectation["exit"] and not actual["exception"]
        and isinstance(json_pairs, list) and len(json_pairs) == len(observed)
        and observed.keys() == required.keys()
        and all(type(observed[key]) is type(value) and observed[key] == value for key, value in required.items())
    )
    check(expectation == row["expected"] and equals == row["match"], row["id"])
    return not equals


def audit_queries(path):
    rows = content(path)
    for row in rows:
        check(digest(OUT / row["smt2"]) == row["sha256"], row["id"])
        if "replay" in row:
            check(row["witness"] == row["replay"]["args"], row["id"])
            audit_row(row["replay"])
    return rows


def verify():
    summary = content(OUT / "summary.json")
    receipt = content(OUT / "receipt.json")
    check(receipt["summary_sha256"] == digest(OUT / "summary.json") and
          receipt["design_sha256"] == digest(HERE / "DESIGN.md"), "frozen plan and run")
    for name, checksum in summary["runner_files_sha256"].items():
        check(digest(HERE / name) == checksum, name)
    for name, checksum in summary["inputs_sha256"].items():
        check(digest(PROJECT / name) == checksum, name)
    candidates = {"candidate": PROJECT / "compare.py",
                  "float": ROOT / "experiment/candidates/float_compare.py",
                  "unicode_digits": OUT / "variants/unicode_digits.py",
                  "rare_negative": OUT / "variants/rare_negative.py"}
    language = content(OUT / "language.json")
    check(digest(HERE / "language.py") == language["script_sha256"], "language checker identity")
    references = None
    comparison = {}
    for name, path in candidates.items():
        check(digest(path) == summary["candidate_sha256"][name], name)
        directory = OUT / name
        rows = content(directory / "unit.json")
        with gzip.open(directory / "fuzz.jsonl.gz", "rt", encoding="utf-8") as stream:
            fuzz = [json.loads(row) for row in stream]
        inputs = [(row["id"], row["args"], row["kind"]) for row in fuzz]
        if references is None:
            references = inputs
        check(references == inputs and len(rows) == 13 and len(fuzz) == 2048, (name, "frozen samples"))
        counts = [sum(map(audit_row, rows)), sum(map(audit_row, fuzz))]
        observed = summary["runs"][name]
        check(counts == [observed["unit"]["mismatches"], observed["fuzz"]["mismatches"]], name)
        if name == "float":
            check(observed["formal"]["status"] == observed["symbolic"]["status"] == "unsupported", name)
            comparison[name] = [*counts, None, None]
            continue

        paths = audit_queries(directory / "symbolic.json")
        formal = audit_queries(directory / "formal.json")
        mismatch = sum(not row.get("replay", {"match": True})["match"] for row in paths)
        check(mismatch == observed["symbolic"]["cli_replay"]["mismatches"], name)
        check(all(row["result"] == "sat" and "replay" in row for row in paths), (name, "complete path witnesses"))
        for row in paths:
            observation = row["replay"]["actual"]
            if "predicted_exit" in row:
                check(observation["exit"] == row["predicted_exit"], row["id"])
            if "predicted_manual_review" in row:
                check(json.loads(observation["stdout"])["manual_review"] is row["predicted_manual_review"], row["id"])
        violated = {row["id"] for row in formal if row["result"] != "unsat"}
        lexical = language["comparisons"][name]
        check(lexical["candidate_sha256"] == digest(path), name)
        if lexical["status"] == "equivalent":
            check(len(lexical["examined"]) * 5 == lexical["transitions"] and
                  all(pair["accepts"][0] == pair["accepts"][1] for pair in lexical["examined"]), name)
        else:
            check(audit_row(lexical["cli_replay"]), name)
            violated.add("REQ03-grammar")
        comparison[name] = [*counts, mismatch, sorted(violated)]

    check(comparison == {
        "candidate": [0, 0, 0, []],
        "float": [2, 44, None, None],
        "unicode_digits": [0, 113, 0, ["REQ03-grammar"]],
        "rare_negative": [0, 0, 1, ["REQ02-threshold-violation"]],
    }, comparison)
    original_language = content(HERE / "outputs/initial/candidate/formal.json")
    check(any(row["id"] == "REQ03-acceptance-language" and row["result"] == "unknown" for row in original_language),
          "original unknown preserved")
    print(json.dumps(comparison, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    verify()
