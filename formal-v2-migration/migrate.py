"""Reproduce the migrated v2 scenarios using the current production CLI."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import faa_cases
import quality_cases
from release_v2 import APPROVAL, FREEZE, INSTRUCTION, OBS, PERMIT, QUALITY, RAW, clone, decide, digest, read, write

HERE = Path(__file__).resolve().parent


def scenarios():
    return {item["id"]: item for item in read(HERE / "scenarios.json")}


def run(skill, work, selected):
    definitions = scenarios()
    if not selected or not selected <= definitions.keys():
        raise ValueError("select at least one known v2 case")
    work.mkdir(parents=True, exist_ok=True)
    packets = quality_cases.packets(skill, work, selected)
    packets.update(faa_cases.packets(skill, work, selected))
    assert packets.keys() == selected
    outcomes = {}
    for name, path in sorted(packets.items()):
        result = decide(skill, path)
        write(path / "decision.json", result)
        outcomes[name] = result
    return outcomes


def verify_chronology(folder):
    submission = folder / "submission"
    approved = read(folder / APPROVAL)
    actual = read(submission / RAW)
    event = read(folder / "approval-event.json")
    receipt = actual["execution_gate"]
    assert event["at_ns"] == receipt["approved_at_ns"] < receipt["frozen_at_ns"] < receipt["checked_at_ns"] <= actual["started_at_ns"]
    assert receipt["instruction_sha256"] == digest(submission / INSTRUCTION)
    assert receipt["frozen_plan_sha256"] == digest(submission / FREEZE)
    assert receipt["approval_sha256"] == digest(folder / PERMIT)
    assert receipt["scope"]["candidate"] == approved["scope"]["candidate"]
    assert approved["captures"][RAW] == digest(submission / RAW) and approved["captures"][OBS] == digest(submission / OBS)
    planned = set(read(submission / "plan.json")["conditions"])
    assert set(actual["conditions"]) == planned == approved["quality_evidence"].keys()
    return actual["conditions"].values()


def p95_ms(rows):
    ns = sorted(row["elapsed_ns"] for row in rows)
    return ns[(95 * len(ns) + 99) // 100 - 1] / 1_000_000


def metrics(archive):
    originals = {case: list(verify_chronology(archive / case)) for case in
                 ("P95-01", "P95-02", "LOAD-01", "LOAD-02", "LEDGER-01", "LEDGER-02", "FAA-A-01", "FAA-A-10", *faa_cases.MUTANTS)}
    latency = [p95_ms(originals[key][0]["samples"]) for key in ("P95-01", "P95-02")]
    assert latency[0] <= 70 < latency[1]
    peak = [quality_cases.peak_intervals(originals[key][0]["samples"]) for key in ("LOAD-01", "LOAD-02")]
    assert peak == [4, 1]
    ledger = [originals[key][0]["values"] for key in ("LEDGER-01", "LEDGER-02")]
    assert ledger[0]["committed_rows"] == [["recovery-order-47", 23]] and not ledger[1]["committed_rows"]
    assert ledger[0]["responses"] == ledger[1]["responses"] == [{"code": 200, "accepted": True}] * 2
    coverage = read(archive / "FAA-A-01/product-check.json")
    assert coverage["mcdc_covered"] == coverage["mcdc_total"] == 5 and coverage["failed_inputs"] == []
    mutant_checks = {key: read(archive / key / "product-check.json") for key in faa_cases.MUTANTS}
    assert all(report["failed_inputs"] for report in mutant_checks.values())
    assert mutant_checks["FAA-M5"]["failed_inputs"] == [faa_cases.M5] and mutant_checks["FAA-M6"]["failed_inputs"] == [faa_cases.M6]
    assert read(archive / "FAA-A-10/product-check.json")["processes"][faa_cases.M6] == 2
    return {"p95_ms_good_and_slow": latency, "observed_peaks_concurrent_and_serialized": peak,
            "actual_ledger_readbacks": ledger, "faa_base_mcdc": [coverage["mcdc_covered"], coverage["mcdc_total"]],
            "faa_original_mutants": mutant_checks}


def audit(skill, work):
    stored = read(work / "results.json")
    definitions = scenarios()
    assert set(stored["cases"]) == definitions.keys()
    with TemporaryDirectory(prefix="formal-v2-replay-") as directory:
        scratch = Path(directory).resolve()
        for case, expected in definitions.items():
            packet = scratch / case
            clone(work / case, packet)
            rerun = decide(skill, packet)
            assert rerun == stored["cases"][case] == read(work / case / "decision.json"), (case, rerun)
            assert rerun["outcome"] == expected["expected"], (case, rerun)
            for field in ("reason", "location"):
                assert not expected[field] or expected[field] in rerun["diagnostic"], (case, rerun)
    return {"decisions": {key: row["exit"] for key, row in stored["cases"].items()}, "reran_product_during_audit": False,
            **metrics(work)}


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("skill", type=Path)
    args.add_argument("output", type=Path)
    args.add_argument("--verify-only", action="store_true")
    options = args.parse_args()
    skill, archive = options.skill.resolve(), options.output.resolve()
    if not options.verify_only:
        archive.mkdir(parents=True)
        revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
        results = run(skill, archive, set(scenarios()))
        write(archive / "results.json", {"skill": revision, "cases": results})
    write(archive / "audit.json", audit(skill, archive))
