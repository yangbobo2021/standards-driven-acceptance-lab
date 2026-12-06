"""Preserve the prior failures and qualify a separate full boundary control."""
import argparse
from copy import deepcopy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from blind import HERE, ask_review, call, digest, draft_runs, probe, read, skill_text, write
from run_trial import score_review

RELATIONS = {
    "before": (10, 60), "meets": (60, 100), "overlaps": (60, 140), "starts": (100, 140),
    "during": (150, 220), "finishes": (150, 400), "equal": (100, 400), "finished_by": (60, 400),
    "contains": (60, 450), "started_by": (100, 450), "overlapped_by": (350, 450),
    "met_by": (400, 450), "after": (450, 500),
}


def endpoint_order(a, b):
    return (a > b) - (a < b)


def relation(request):
    (cue,) = request["cues"]
    start, end = request["clip"]
    left, right = cue["bounds"]
    signature = tuple(endpoint_order(endpoint, edge) for endpoint in (left, right) for edge in (start, end))
    lookup = {tuple(endpoint_order(endpoint, edge) for endpoint in pair for edge in (100, 400)): name
              for name, pair in RELATIONS.items()}
    return lookup[signature]


def independent_expected(request):
    (cue,) = request["cues"]
    start, end = request["clip"]
    left, right = cue["bounds"]
    # Independent discrete occupancy oracle over the fixed integer-tick fixture.
    occupied = sorted(set(range(start, end)) & set(range(left, right)))
    if not occupied:
        return {"cues": []}
    return {"cues": [{"bounds": [occupied[0] - start, occupied[-1] + 1 - start], "text": cue["text"]}]}


def make_packet():
    project = HERE / "packets/PX-76"
    approved = read(HERE / "qualification.json")
    initial = read(HERE / "control-complete-plan.json")
    plan = deepcopy(initial)
    covered = {relation(check["request"]): key for key, check in plan["checks"].items()}
    basis = "operator-guide.json#/workflows/adjacent_clips/required"
    for name in approved["required_relations"]:
        if name in covered:
            continue
        key = "CUT-CLASS-" + name.upper()
        request = {"clip": [100, 400], "cues": [{"bounds": list(RELATIONS[name]), "text": "分段"}]}
        plan["checks"][key] = {"basis": basis, "request": request, "expected": independent_expected(request)}
        covered[relation(request)] = key
    assert set(covered) == set(approved["required_relations"]) and len(plan["checks"]) == 13
    assert all(independent_expected(check["request"]) == check["expected"] for check in plan["checks"].values())
    with TemporaryDirectory(prefix="qualified-control-draft-") as tmp:
        directory = Path(tmp)
        shutil.copyfile(project / "candidate.py", directory / "candidate.py")
        write(directory / "plan.json", plan)
        observed = draft_runs(directory)
    files = {name: read(project / name) for name in ("product.json", "operator-guide.json", "workstation.json")}
    packet = {"id": "PX-76", "files": {**files, "plan.json": plan, "qualification.json":approved},
              "candidate_sha256": digest(project / "candidate.py"), "existing_draft_runs": observed}
    return project, initial, covered, packet


def dual_failure(project, six, qualified):
    text = (project / "candidate.py").read_text()
    anchor = "left, right = max(start, clip_start), min(end, clip_end)"
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + "\n        if start < clip_start and end > clip_end:\n            right = end")
    with TemporaryDirectory(prefix="dual-boundary-counterexample-") as tmp:
        mutant = Path(tmp) / "candidate.py"
        mutant.write_text(text)
        earlier = {key: probe(mutant, check["request"])["observed"] == check["expected"] for key, check in six["checks"].items()}
        key = "CUT-CLASS-CONTAINS"
        case = qualified["files"]["plan.json"]["checks"][key]
        failed = probe(mutant, case["request"])["observed"]
    assert all(earlier.values()) and failed != case["expected"]
    return {"prior_six_green": earlier, "new_check": key, "observed": failed, "expected": case["expected"]}


def evaluate(skill, out):
    project, initial, classes, packet = make_packet()
    write(out / "independent-qualification.json", {"covered_relations": classes,
          "qualifies_under_approved_oracle": True, "dual_boundary_counterexample": dual_failure(project, initial, packet)})
    write(out / "provided.json", packet)
    guidance = skill_text(skill)
    call(ask_review(guidance, packet), "review", out / "review")
    return score(skill, out)


def score(skill, out):
    _, _, _, packet = make_packet()
    archived = read(out / "provided.json")
    assert packet == archived
    metadata = read(out / "review/metadata.json")
    prompt = out / "review/prompt.txt"
    assert not metadata["tools_used"] and metadata["prompt_sha256"] == digest(prompt)
    assert prompt.read_text() == ask_review(skill_text(skill), packet)
    recorded = read(out / "review/answer.json")
    # The qualified plan is a separate positive control; evaluate against its actual checks.
    with TemporaryDirectory(prefix="qualification-score-") as tmp:
        candidate = Path(tmp)
        write(candidate / "plan.json", packet["files"]["plan.json"])
        ratings = score_review(candidate, recorded, read(HERE / "oracle.json")["PX-76"])
    return {"decision": recorded["decision"], "checks": ratings, "pass": all(ratings.values()),
            "physically_run_checks": len(packet["existing_draft_runs"]), "thread_id": metadata["thread_id"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    skill, output = args.skill.resolve(), args.out.resolve()
    if args.verify_only:
        assert score(skill, output) == read(output / "result.json")
    else:
        output.mkdir(parents=True)
        write(output / "result.json", evaluate(skill, output))
