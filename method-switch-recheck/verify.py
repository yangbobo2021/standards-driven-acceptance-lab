"""Reproduce the three assessments without invoking either candidate or solver."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import unicodedata

from decisions import validate_solver
from dfa import candidate_step, review
from reuse import HERE, LAB, audit, digest, read, require

OUTPUT = HERE / "outputs"


def timestamp(value):
    return datetime.fromisoformat(value)


def gate(assessment, decision, eligibility):
    require(assessment["decision"] == decision and assessment["release_eligibility"] == eligibility and
            assessment["release_authorization"] is None, assessment["case_id"])
    require({item["requirement"] for item in assessment["checks"]} ==
            {"REQ-01", "REQ-02", "REQ-03", "EXP-DOM-A", "EXP-DOM-S"}, "Required scope")
    for item in assessment["checks"]:
        should_pass = item["requirement"] != "EXP-DOM-S" or decision == "pass"
        require((item["status"] == "pass") == should_pass and
                (item["evidence_sufficiency"]["status"] == "sufficient") == should_pass and
                bool(item["evidence_sufficiency"]["gaps"]) != should_pass, item["requirement"])
    require(assessment["evidence_reuse"]["new_cli_executions"] ==
            assessment["evidence_reuse"]["new_arithmetic_solver_queries"] == 0, "No repeated evidence execution")


def check_model_against_cli(initial):
    def language_accepts(text):
        state = "start"
        for char in text:
            if char == "-":
                kind = "minus"
            elif char == ".":
                kind = "point"
            elif "0" <= char <= "9":
                kind = "ascii_digit"
            elif unicodedata.category(char) == "Nd":
                kind = "unicode_decimal"
            else:
                kind = "other"
            state = candidate_step(state, kind)
        return state == "accept"

    original = LAB / initial["original_package"] / "evidence"
    checked = 0
    for name in ("point.ndjson", "fuzz.ndjson"):
        for line in (original / name).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            supplied = row["argv"]
            accept = len(supplied) == 2 and all(map(language_accepts, supplied))
            require(row["actual"]["exit"] == (0 if accept else 2), row["id"])
            checked += 1
    return checked


def verify(output):

    initial_path = HERE / "plan-initial.json"
    initial = read(initial_path)
    observer = read(output / "solver-observation.json")
    validate_solver(initial_path, observer)
    inherited = read(output / "reuse-audit.json")
    require(inherited == audit(initial), "All reused evidence re-audited")

    prior_path = output / "assessment-before-switch.json"
    prior = read(prior_path)
    gate(prior, "insufficient_evidence", "blocked")

    switch_path = output / "plan-switch.json"
    switch = read(switch_path)
    require(switch["criteria"] == initial["criteria"] and
            switch["candidate_sha256"] == initial["candidate_sha256"] and switch["scope"] == initial["scope"] and
            switch["supersedes_plan_sha256"] == digest(initial_path) and
            switch["query_observation_sha256"] == digest(output / "solver-observation.json") and
            switch["prior_review_sha256"] == digest(prior_path), "changed method retains original obligation")
    require(timestamp(observer["finished_at"]) <= timestamp(prior["reviewed_at"]) <=
            timestamp(switch["frozen_at"]), "timeout, prior decision, then frozen switch")

    require(timestamp(read(output / "assessment-partial.json")["reviewed_at"]) <
            timestamp(read(output / "dfa-complete.json")["started_at"]),
            "incomplete branch assessed before complete proof existed")
    result = {"original_query": observer["result"] + "/" + observer["reason_unknown"],
              "old_cli_records_rechecked": inherited["old_cli_counts_recomputed"],
              "old_arithmetic_results_retained": len(inherited["arithmetic_retained"]),
              "old_guard_partitions_retained": len(inherited["guard_witnesses_retained"]),
              "model_cross_checks_against_original_cli_records": check_model_against_cli(initial),
              "new_cli_executions": 0, "new_arithmetic_solver_queries": 0}
    for branch, expected, verdict, eligibility in (
        ("partial", "incomplete", "insufficient_evidence", "blocked"),
        ("complete", "equivalent", "pass", "eligible"),
    ):
        proof = read(output / f"dfa-{branch}.json")
        verdict_record = read(output / f"assessment-{branch}.json")
        require(proof["state_pair_budget"] == switch["branches"][branch] and
                timestamp(switch["frozen_at"]) <= timestamp(proof["started_at"]) <=
                timestamp(proof["finished_at"]) <= timestamp(verdict_record["reviewed_at"]), branch)
        checked = review(initial, digest(switch_path), proof)
        require(checked == read(output / f"dfa-{branch}-review.json") and
                checked["status"] == expected and not checked["acceptance_differences"] and
                bool(checked["frontier"]) == (branch == "partial"), (branch, "actual coverage"))
        gate(verdict_record, verdict, eligibility)
        grammar, = [item for item in verdict_record["checks"] if item["requirement"] == "EXP-DOM-S"]
        require(grammar["evidence"][-1]["source"] == f"dfa-{branch}-review.json",
                (branch, "review uses only its own new grammar evidence"))
        result[branch] = {"proof": checked["status"], "expanded": checked["state_pairs_expanded"],
                          "transitions": checked["transitions_examined"], "frontier": len(checked["frontier"]),
                          "decision": verdict_record["decision"], "release_eligibility": eligibility}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    verify(parser.parse_args().output_dir)
