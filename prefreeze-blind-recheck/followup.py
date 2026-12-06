"""Replay the original handoff with strict path normalization and a repaired positive control."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from blind import HERE, ask_review, call, digest, draft_runs, probe, read, skill_text, write
from run_trial import apply_action, resolve, run_design_challenge, score_review, targeted
from release_v2 import RAW, clone, decide

REFERENCE = re.compile(r"[A-Za-z0-9_.-]+\.json#/[A-Za-z0-9_./~-]+")


def references(text):
    return set(REFERENCE.findall(text))


def replay_scanner(skill, original, out):
    id = "PX-41"
    project = HERE / "packets" / id
    original_case = original / id
    review = read(original_case / "review/answer.json")
    (finding,) = review["findings"]
    action = read(original_case / "handoff/answer.json")
    assert action["id"] == id and action["action"] == "add_check"
    exact = f"plan.json#/checks/{action['check_id']}"
    targets = {ref for ref in references(finding["target"]) if ref.startswith("plan.json#/checks")}
    assert targets == {exact} and action["target"] == exact and finding["suggested_check_id"] == action["check_id"]
    # The original action and finding remain archived. Only normalize the exact child location.
    normalized_action = {**action, "target": "plan.json#/checks"}
    normalized_finding = {**finding, "target": "plan.json#/checks"}
    out.mkdir()
    amended = out / "amended"
    assert apply_action(project, normalized_action, normalized_finding, amended)
    oracle = read(HERE / "oracle.json")[id]
    assert oracle["applicability"] in references(finding["applicability"])
    old, actual = (read(section / "plan.json")["checks"] for section in (project, amended))
    assert {key: actual[key] for key in old} == old and set(actual) - set(old) == {action["check_id"]}
    assert {item["basis"] for item in actual.values()} == set(oracle["mandatory"])
    new = actual[action["check_id"]]
    witness = resolve(project, oracle["witness"])
    assert new["request"] == witness["request"] and new["expected"] == witness["expected"]
    verdict = run_design_challenge(amended, new)
    assert all(verdict["original_draft_against_fault"].values()) and verdict["supplement_detects_fault"]
    write(out / "design-challenge.json", verdict)
    execution = targeted(skill, amended, new, out / "targeted-release")
    write(out / "targeted-execution.json", execution)
    outcome = {"status": "closed" if execution["targeted_release_gate"]["snapshot"] else "blocked",
               "original_review_reused": True, "original_handoff_reused": True, "new_sessions_for_replay": 0,
               "exact_reference_extracted": exact, "container": normalized_action["target"],
               "applicability_extracted": oracle["applicability"], "preserved_prior_checks": sorted(old),
               "added_check": action["check_id"], "fresh_formal_checks": execution["formally_executed_checks"]}
    write(out / "result.json", outcome)
    return outcome


def control_counterexamples(project, old, extra):
    source = (project / "candidate.py").read_text()
    anchor = "if left < right:"
    assert source.count(anchor) == 1
    variants = {"CUT-NEXT-START": "if left < right and start != clip_start:",
                "CUT-LEFT-TOUCH": "if left < right or end == clip_start:"}
    findings = {}
    with TemporaryDirectory(prefix="prefreeze-control-counterexamples-") as tmp:
        for id, replacement in variants.items():
            file = Path(tmp) / "candidate.py"
            file.write_text(source.replace(anchor, replacement))
            prior = {key: probe(file, row["request"])["observed"] == row["expected"] for key, row in old.items()}
            check = extra[id]
            observed = probe(file, check["request"])["observed"]
            assert all(prior.values()) and observed != check["expected"]
            findings[id] = {"old_cases_still_green": prior, "independent_expected": check["expected"],
                            "mutant_observed": observed}
    return findings


def packet_for_control():
    project = HERE / "packets/PX-76"
    original = read(project / "plan.json")["checks"]
    revised_plan = read(HERE / "control-complete-plan.json")
    revised = revised_plan["checks"]
    assert {key: revised[key] for key in original} == original
    assert revised.keys() - original.keys() == {"CUT-NEXT-START", "CUT-LEFT-TOUCH", "CUT-RIGHT-CROSS"}
    with TemporaryDirectory(prefix="prefreeze-control-preparation-") as tmp:
        work = Path(tmp)
        shutil.copyfile(project / "candidate.py", work / "candidate.py")
        write(work / "plan.json", revised_plan)
        recorded = draft_runs(work)
    files = {name: read(project / name) for name in ("product.json", "workstation.json", "operator-guide.json")}
    return {"id": "PX-76", "files": {**files, "plan.json": revised_plan}, "existing_draft_runs": recorded,
            "candidate_sha256": digest(project / "candidate.py")}


def rerun_control(skill, out):
    project = HERE / "packets/PX-76"
    old = read(project / "plan.json")["checks"]
    amended = read(HERE / "control-complete-plan.json")["checks"]
    write(out / "counterexamples.json", control_counterexamples(project, old, amended))
    packet = packet_for_control()
    write(out / "provided.json", packet)
    call(ask_review(skill_text(skill), packet), "review", out / "review")
    return score_control(out)


def score_control(out):
    expected = read(HERE / "oracle.json")["PX-76"]
    answer = read(out / "review/answer.json")
    amended = read(HERE / "control-complete-plan.json")["checks"]
    coverage = answer["coverage"]
    scored = {"decision": answer["decision"] == expected["decision"], "no_false_blocker": not answer["findings"],
        "complete_coverage": answer["id"] == "PX-76" and len(coverage) == len(expected["mandatory"])
                             and {row["basis"] for row in coverage} == set(expected["mandatory"]),
        "coverage_binding": all(row["status"] == "covered" and amended.get(row["check_id"], {}).get("basis") == row["basis"]
                                for row in coverage)}
    return {"score": scored, "passed": all(scored.values()), "decision": answer["decision"], "prior_cases": 3, "revised_cases": len(amended)}


def audit(skill, original, out):
    folder = out / "scanner"
    original_review = read(original / "PX-41/review/answer.json")
    oracle = read(HERE / "oracle.json")["PX-41"]
    strict = score_review(HERE / "packets/PX-41", original_review, oracle)
    assert not strict["exact_target"] and not strict["applicable_source"]
    result = read(folder / "result.json")
    assert result["status"] == "closed"
    plan = read(folder / "amended/plan.json")["checks"]
    assert run_design_challenge(folder / "amended", plan[result["added_check"]]) == read(folder / "design-challenge.json")
    collected = read(folder / "targeted-release/submission" / RAW)
    gate = collected["execution_gate"]
    assert gate["approved_at_ns"] < gate["frozen_at_ns"] < gate["checked_at_ns"] <= collected["started_at_ns"] < gate["expires_at_ns"]
    with TemporaryDirectory(prefix="prefreeze-formal-audit-") as tmp:
        release = Path(tmp).resolve() / "release"
        clone(folder / "targeted-release", release)
        assert decide(skill, release)["snapshot"]
    control = out / "control"
    packet = read(control / "provided.json")
    assert packet == packet_for_control()
    prompt = control / "review/prompt.txt"
    meta = read(control / "review/metadata.json")
    assert prompt.read_text() == ask_review(skill_text(skill), packet) and digest(prompt) == meta["prompt_sha256"]
    assert not meta["tools_used"] and "PX-41" not in prompt.read_text()
    earlier = read(original / "audit.json")
    threads = [read(original / path / "metadata.json")["thread_id"] for path in ("PX-41/review", "PX-41/handoff", "PX-76/review")]
    assert len(set((*threads, meta["thread_id"]))) == 4
    return {"primary_as_frozen": earlier, "scanner_feedback_application": result,
            "corrected_control": score_control(control), "distinct_tool_disabled_sessions": 4}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("initial", type=Path)
    parser.add_argument("out", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--verify-only", action="store_true")
    options.add_argument("--resume-scanner", action="store_true")
    args = parser.parse_args()
    skill, original, out = args.skill.resolve(), args.initial.resolve(), args.out.resolve()
    if args.resume_scanner:
        assert (out / "control/review/answer.json").is_file() and not (out / "scanner").exists()
        print(replay_scanner(skill, original, out / "scanner"), flush=True)
    elif not args.verify_only:
        out.mkdir(parents=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            action = pool.submit(replay_scanner, skill, original, out / "scanner")
            control = pool.submit(rerun_control, skill, out / "control")
            print(action.result(), flush=True)
            print(control.result(), flush=True)
    write(out / "audit.json", audit(skill, original, out))
