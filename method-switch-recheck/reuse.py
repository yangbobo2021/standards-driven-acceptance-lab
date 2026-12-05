"""Verify archived observations without launching the CLI or solving arithmetic."""

from collections import Counter
import decimal
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
from runpy import run_path
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ORACLE = run_path(str(LAB / "method-selection" / "verify.py"))["oracle"]
ASCII_AMOUNT = re.compile(r"-?[0-9]{1,12}\.[0-9]{2}")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def classify(args):
    if len(args) != 2:
        return "arity"
    if ASCII_AMOUNT.fullmatch(args[0]) is None:
        return "left_invalid"
    if ASCII_AMOUNT.fullmatch(args[1]) is None:
        return "right_invalid"
    return "success"


def audit(initial):
    old = LAB / initial["original_package"]
    for relative, checksum in initial["prior_files"].items():
        require(digest(old / relative) == checksum, relative)
    prior_plan_hash = digest(old / "plan.json")
    baseline_hash = digest(old / "baseline.json")
    candidate_hash = digest(old / "candidate/compare.py")
    prior_results = read(old / "results.json")
    by_id = {row["id"]: row for row in prior_results["checks"]}
    require(candidate_hash == initial["candidate_sha256"] and
            candidate_hash == digest(LAB / "end-to-end-check/inputs/finance/compare.py"),
            "Same original CLI source")
    baseline = read(old / "baseline.json")
    require(baseline["profile"] == initial["profile"], "profile")
    require({req["id"] for req in baseline["requirements"] if req["disposition"] == "required"} ==
            {"REQ-01", "REQ-02", "REQ-03", "EXP-DOM-A", "EXP-DOM-S"}, "unchanged obligations")

    def check_identity(receipt):
        require(receipt["plan_sha256"] == prior_plan_hash and
                receipt["baseline_sha256"] == baseline_hash and receipt["candidate_sha256"] == candidate_hash and
                receipt["executor"]["python"] == sys.version and
                receipt["executor"]["platform"] == platform.platform(), receipt["run_id"])

    for group in ("P-DIFF", "P-THRESH", "P-REJECT", "F-GEN", "F-ARITH"):
        check = by_id[group]
        require(check["status"] == "passed", group)
        for citation in check["evidence"]:
            require(digest(old / citation["path"]) == citation["sha256"], (group, citation["path"]))

    cli_counts = Counter()
    replay_rows = {}
    runs = []
    for group in ("point", "fuzz"):
        raw = old / "evidence" / f"{group}.ndjson"
        receipt_name = f"evidence/{group}-receipt.json"
        receipt = read(old / receipt_name)
        check_identity(receipt)
        require(receipt["raw_sha256"] == digest(raw), group)
        runs.append({"run_id": receipt["run_id"], "plan_sha256": prior_plan_hash,
                     "receipt": f"{initial['original_package']}/{receipt_name}",
                     "receipt_sha256": digest(old / receipt_name)})
        for line in raw.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            oracle = ORACLE(row["argv"])
            actual = row["actual"]
            require(row["run_id"] == receipt["run_id"] and row["passed"] and row["expected"] == oracle and
                    actual["exit"] == oracle["exit"] and not actual["stderr"] and
                    json.dumps(json.loads(actual["stdout"]), sort_keys=True) ==
                    json.dumps(oracle["json"], sort_keys=True), row["id"])
            require(row["id"] not in replay_rows, row["id"])
            replay_rows[row["id"]] = row
            cli_counts[group] += 1

    prior_formal = read(old / "evidence/formal.json")
    check_identity(prior_formal)
    evidence_items = {item["id"]: item for item in prior_formal["observations"]}
    arith = evidence_items["F-ARITH"]
    context = decimal.getcontext()
    observed = arith["context_observation"]["context"]
    current_context = {
        "decimal_version": decimal.__libmpdec_version__, "precision": context.prec, "rounding": context.rounding,
        "emin": context.Emin, "emax": context.Emax, "clamp": context.clamp,
        "flags": [key.__name__ for key, value in context.flags.items() if value],
        "traps": [key.__name__ for key, value in context.traps.items() if value],
    }
    require(all(observed[key] == value for key, value in current_context.items()), "Arithmetic context")
    proof_queries = arith["queries"]
    require(arith["passed"] and len(proof_queries) == 6, "Six recorded arithmetic properties")
    for query in proof_queries:
        key = f"evidence/{query['query']}"
        require(query["result"] == "unsat" and key in initial["prior_files"], key)

    guards = evidence_items["F-REJECT"]
    require(guards["point_evidence_sha256"] == digest(old / "evidence/point.ndjson"), "guard witness receipt")
    partitions = {}
    for partition, path in zip(("arity", "left_invalid", "right_invalid", "success"), guards["paths"], strict=True):
        require(path["replay"], partition)
        for name in path["replay"]:
            example = replay_rows[name]
            require(example["passed"] and classify(example["argv"]) == partition, name)
        partitions[partition] = path["replay"]
    return {
        "candidate_sha256": candidate_hash, "original_plan_sha256": prior_plan_hash,
        "original_baseline_sha256": baseline_hash, "old_cli_counts_recomputed": dict(cli_counts),
        "original_runs": runs, "original_proof_run_id": prior_formal["run_id"],
        "arithmetic_retained": [x["id"] for x in proof_queries],
        "guard_witnesses_retained": partitions, "old_grammar_result_used": False,
        "whole_old_rejection_verdict_used": False, "new_cli_executions": 0, "new_arithmetic_solver_queries": 0,
        "existing_evidence": {
            "REQ-01": ["P-DIFF", "P-THRESH", "F-GEN"],
            "REQ-02": ["P-THRESH", "F-GEN"],
            "REQ-03": ["P-REJECT", "F-GEN"],
            "EXP-DOM-A": ["F-ARITH"],
            "EXP-DOM-S": ["F-REJECT.paths as retained concrete witnesses"]
        },
        "arithmetic_context_matches": True
    }


if __name__ == "__main__":
    print(json.dumps(audit(read(HERE / "plan-initial.json")), ensure_ascii=False, indent=2))
