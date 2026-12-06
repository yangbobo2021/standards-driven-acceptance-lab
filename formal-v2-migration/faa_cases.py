"""Bind fresh native C verification and its Level A objective evidence to v2 runs."""
from pathlib import Path
import re
import shutil

from quality_cases import load_module
from release_v2 import LAB, APPROVAL, QUALITY, RECORD, Submission, clone, digest, pin, read, write

LEGACY = LAB / "assurance-level-contrast"
CONTROL = {"FAA-A-02": "missing-vectors", "FAA-A-03": "wrong-run", "FAA-A-04": "wrong-candidate",
           "FAA-A-05": "self-review", "FAA-A-06": "missing-objective", "FAA-A-07": "bad-vector",
           "FAA-A-08": "full-claim", "FAA-A-09": "no-level"}
MUTANTS = {f"FAA-M{number}": f"M{number}" for number in range(1, 7)}
M5 = "replay_wrap_score_intersection"
M6 = "previous_valid_then_stale_after_replay"
LEVEL = {"level": "A", "claim": "selected_objectives"}
INDEX = "evidence/assurance-captures.json"
SUMMARY = "evidence/llvm-summary.txt"
VECTORS = "evidence/llvm-vectors.txt"
SOURCE = "assurance-source.json"
BASIS = SOURCE + "#/basis"
ALLOCATION = SOURCE + "#/allocation"
PLAN = SOURCE + "#/plan"
REGISTER = SOURCE + "#/registry"


def cases_and_conditions(protocol, oracle, high):
    base = dict(protocol["ordinary"])
    if high:
        base.update(protocol["level_a_extra"])
    campaign = {label: [vector] for label, vector in base.items()}
    if high:
        campaign.update(protocol["holdout"])
    groups = {"FUNC": tuple(base)}
    if high:
        groups.update({"M5-STATE": (M5,), "M6-HISTORY": (M6,)})
    conditions = {}
    for req, labels in groups.items():
        state = {"inputs": {label: campaign[label] for label in labels}}
        expected = {"outputs": {label: [oracle(vector) for vector in campaign[label]] for label in labels}}
        if req == "M6-HISTORY":
            state["execution"] = "same_process"
            expected["process_count"] = 1
        conditions[req] = {"state": state, "expected": expected, "basis": protocol["product_requirement"],
                           "quality": {"method": "json_fields_equal", "fields": expected}}
    if high:
        conditions["COVERAGE"] = {"state": {"target": "notice.c"}, "expected": {"complete": True},
                                  "basis": "Independently verified selected LLVM MC/DC coverage for the original bench module.",
                                  "quality": {"method": "json_fields_equal", "fields": {"complete": True}}}
    return campaign, groups, conditions


def prepare_assurance(submission):
    objectives = {}
    for req, key in submission.keys.items():
        goal = {"kind": "mcdc" if req == "COVERAGE" else "requirements_based", "basis": BASIS,
                "conditions": [key], "independent": True}
        if req == "COVERAGE":
            goal["method"] = "llvm"
        objectives[req] = goal
    write(submission.root / SOURCE, {"basis": "Synthetic local bench allocation, accepted plan and selected objectives.",
        "allocation": {**submission.target, "level": "A", "allocated_by": "lab-owner", "basis": BASIS},
        "plan": {**submission.target, "level": "A", "accepted_by": "lab-owner", "allocation": ALLOCATION,
                 "basis": BASIS, "frozen_plan_sha256": submission.approval["frozen_plan"]["sha256"]},
        "registry": {**submission.target, **LEVEL, "objectives": objectives}})
    checksum = digest(submission.root / SOURCE)
    submission.record["scope_review"]["sources"].append(BASIS)
    submission.record["software_assurance"] = LEVEL.copy()
    submission.contract["software_assurance"] = {**LEVEL, "objective_register_sha256": checksum}
    submission.approval["sources"][SOURCE] = checksum
    submission.approval["source_units"][BASIS] = {"status": "context", "reason": "independent selected objective basis"}
    submission.approval["software_assurance"] = {**LEVEL, "allocation": ALLOCATION, "accepted_plan": PLAN,
                                               "objective_register": REGISTER, "verification": {}}


def collect_assurance(submission, native):
    (submission.root / "evidence").mkdir(exist_ok=True)
    (submission.root / SUMMARY).write_text(native["report"])
    (submission.root / VECTORS).write_text(native["vectors"])
    index = {}
    for req, key in submission.keys.items():
        raw = f"evidence/run.json#/conditions/{key}"
        entry = {**submission.target, "run_id": submission.run_id, "condition": key, "requirement": req,
                 "state": submission.conditions[req]["state"], "objectives": [req], "author": "lab-supplier",
                 "verifier": "lab-independent-reviewer", "original": raw}
        if req == "COVERAGE":
            entry.update(original=SUMMARY, vectors=VECTORS)
        index[key] = entry
        submission.approval["software_assurance"]["verification"][key] = f"{INDEX}#/{key}"
    write(submission.root / INDEX, index)
    for path in (INDEX, SUMMARY, VECTORS):
        submission.approval["captures"][path] = digest(submission.root / path)


def build(skill, directory, key, fixture, protocol, *, variant, high=True, split=False, compiled=None):
    bench = directory / "bench" / key
    bench.mkdir(parents=True)
    release = directory / key
    staged = release / "staged"
    staged.mkdir(parents=True)
    recorded_counts = {}

    class RecordingTrial(fixture.Trial):
        def execute(self, binary, vectors, profile):
            if split and profile.stem == M6:
                recorded_counts[profile.stem] = len(vectors)
                return [super(RecordingTrial, self).execute(binary, [vector], profile.with_name(f"{profile.stem}-{number}.profraw"))[0]
                        for number, vector in enumerate(vectors)]
            recorded_counts[profile.stem] = 1
            return super().execute(binary, vectors, profile)

    trial = RecordingTrial(skill, bench, protocol)
    if compiled:
        source, binary = compiled
    else:
        source, binary = trial.compile(variant)
    candidate = staged / "notice"
    shutil.copy2(binary, candidate)
    (bench / "staged").mkdir(exist_ok=True)
    parameters, groups, conditions = cases_and_conditions(protocol, fixture.truth, high)
    submission = Submission(release, candidate, "synthetic-host", profile="faa-ac-20-115d" if high else "iso-iec-25051-2014",
                            standard="DO-178C Level A selected-objective experiment" if high else "ordinary RUSP-style project lab",
                            claim="selected synthetic bench verification objectives" if high else "ordinary bench product declaration",
                            deployment={"artifacts": {"notice": digest(candidate)}, "configurations": {}, "executables": ["notice"]},
                            conditions=conditions)
    if high:
        prepare_assurance(submission)

    def measure(approved_inputs):
        return trial.campaign(approved_inputs, candidate, source, "native-campaign")

    campaign = submission.execute(skill, "native-functional-and-llvm-coverage", parameters, measure)
    assert campaign["candidate"] == "sha256:" + submission.target["candidate"]
    actual = {}
    for req, labels in groups.items():
        values = {"outputs": {label: campaign["cases"][label]["observed"] for label in labels}}
        for label in labels:
            assert campaign["cases"][label]["vectors"] == parameters[label]
        if req == "M6-HISTORY":
            values["process_count"] = recorded_counts[M6]
        actual[req] = {"values": values}
    native = campaign["native_mcdc"]
    for name in ("report", "vectors"):
        native[name] = native[name].replace(str(directory), "<lab>")
    if high:
        actual["COVERAGE"] = {"values": {"complete": native["total"] == native["covered"]}}
        collect_assurance(submission, native)
    submission.submit(actual)
    write(release / "product-check.json", {"failed_inputs": fixture.campaign_misses(campaign),
          "mcdc_covered": native["covered"], "mcdc_total": native["total"], "processes": recorded_counts,
          "compiled_source_sha256": digest(source), "candidate_sha256": digest(candidate)})
    return source, binary


def assurance_fault(release, mode, foreign=None, other_binary=None):
    root = release / "submission"
    approve = read(release / APPROVAL)
    assessment = read(root / RECORD)
    contract = read(release / QUALITY)
    if mode == "missing-vectors":
        (root / VECTORS).unlink()
        return
    if mode == "bad-vector":
        target = root / VECTORS
        text, count = re.subn(r"(C1-Pair: covered: \()\d+(,\d+\))", r"\g<1>999\2", target.read_text(), count=1)
        assert count == 1
        target.write_text(text)
        pin(release, VECTORS)
        return
    if mode in ("wrong-run", "wrong-candidate", "self-review"):
        evidence = read(root / INDEX)
        coverage = next(entry for entry in evidence.values() if entry["requirement"] == "COVERAGE")
        if mode == "wrong-run":
            alternate = read(foreign / "submission" / INDEX)
            other = next(entry for entry in alternate.values() if entry["requirement"] == "COVERAGE")
            assert coverage["candidate"] == other["candidate"] and coverage["run_id"] != other["run_id"]
            for field in ("original", "vectors"):
                original = other[field]
                name = f"evidence/foreign-{Path(original).name}"
                shutil.copyfile(foreign / "submission" / original, root / name)
                approve["captures"][name] = digest(root / name)
                coverage[field] = name
            coverage["run_id"] = other["run_id"]
            approve["runs"].append(other["run_id"])
        elif mode == "wrong-candidate":
            coverage["candidate"] = digest(other_binary)
        else:
            coverage["verifier"] = coverage["author"]
        write(root / INDEX, evidence)
        approve["captures"][INDEX] = digest(root / INDEX)
    elif mode == "no-level":
        assessment.pop("software_assurance")
    else:
        level = read(root / SOURCE)
        if mode == "missing-objective":
            del level["registry"]["objectives"]["COVERAGE"]
        elif mode == "full-claim":
            for record in (assessment, approve, contract):
                record["software_assurance"]["claim"] = "all_applicable_objectives"
            level["registry"]["claim"] = "all_applicable_objectives"
        else:
            raise ValueError(mode)
        write(root / SOURCE, level)
        approve["sources"][SOURCE] = digest(root / SOURCE)
        contract["software_assurance"]["objective_register_sha256"] = digest(root / SOURCE)
    write(root / RECORD, assessment)
    write(release / APPROVAL, approve)
    write(release / QUALITY, contract)


def packets(skill, directory, ids):
    requested = ids & (CONTROL.keys() | MUTANTS.keys() | {"FAA-A-01", "FAA-A-10", "FAA-ORD-01"})
    if not requested:
        return {}
    fixture = load_module("v2_original_llvm_bench", LEGACY / "run.py")
    protocol = read(LEGACY / "protocol.json")
    compiled = build(skill, directory, "FAA-A-01", fixture, protocol, variant="BASE") if requested & (CONTROL.keys() | {"FAA-A-01", "FAA-A-10"}) else None
    for name, variant in MUTANTS.items():
        if name in requested:
            build(skill, directory, name, fixture, protocol, variant=variant)
    if "FAA-A-10" in requested:
        build(skill, directory, "FAA-A-10", fixture, protocol, variant="BASE", split=True, compiled=compiled)
    if "FAA-ORD-01" in requested:
        build(skill, directory, "FAA-ORD-01", fixture, protocol, variant="BASE", high=False, compiled=compiled)
    alternate = directory / "FAA-A-03-other-valid-origin"
    if "FAA-A-03" in requested:
        build(skill, directory, alternate.name, fixture, protocol, variant="BASE", compiled=compiled)
    other_binary = directory / "FAA-M5" / "staged/notice"
    if "FAA-A-04" in requested and not other_binary.is_file():
        alternate_dir = directory / "bench" / "different-build"
        alternate_dir.mkdir(parents=True)
        _, other_binary = fixture.Trial(skill, alternate_dir, protocol).compile("M5")
    for key, fault in CONTROL.items():
        if key in requested:
            clone(directory / "FAA-A-01", directory / key)
            assurance_fault(directory / key, fault, foreign=alternate, other_binary=other_binary)
    return {key: directory / key for key in requested}
