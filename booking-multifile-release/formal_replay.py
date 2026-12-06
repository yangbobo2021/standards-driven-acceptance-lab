"""Re-run the multi-file booking cases through the released CLI, without an adapter."""
import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
OLD = LAB / "booking-multifile-reuse/runs"
sys.path.insert(0, str(OLD.parent))
from multifile import APPROVAL, DEP_PATH, experiment, read, release_gate, verify_evidence, write


REVISION = "74c9ff77c93bfb216430dc8b6c9e4b14c79a5e71"
REMEDIABLE = ("missing-list", "incomplete-list")
EXPECTED = {"baseline": None, "template-only": None, "template-fresh": None,
            "script-changed": "keyboard dependencies changed: shared/steps.js",
            "style-changed": "keyboard dependencies changed: shared/focus.css",
            "missing-list": "restore the independently approved complete dependency list",
            "incomplete-list": "missing=['shared/focus.css']"}
GUARDS = {"archive-extra-file": "extra=['unlisted.js']",
          "contract-wrong-list": "independent quality contract must pin this condition's verified dependency list",
          "staged-style-replaced": "shared/focus.css: deployment SHA-256 differs"}


def run_gate(skill, release, expected):
    decision = release_gate(skill, release, "official")
    assert decision["exit"] == int(expected is not None), (release.name, decision)
    if expected is not None:
        assert expected in decision["stderr"], (expected, decision)
    return decision


def evaluate(skill, release):
    decision = run_gate(skill, release, EXPECTED[release.parent.name])
    write(release.parent / "results.json", decision)
    return decision


def clone_release(source, target):
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("verified-*"))


def supplement_guards(skill, clean, archive):
    reports = {}
    for name, expected in GUARDS.items():
        release = archive / name / "release"
        clone_release(clean, release)
        if name == "archive-extra-file":
            (release / "submission/evidence/bundles/previous/site/unlisted.js").write_text("// extra file\n")
        elif name == "contract-wrong-list":
            path = release / "quality.json"
            quality = read(path)
            condition = next(rule for rule in quality["conditions"].values() if "cross_candidate_reuse" in rule)
            condition["cross_candidate_reuse"]["dependency_sha256"] = "0" * 64
            write(path, quality)
        else:
            path = release / "staged/shared/focus.css"
            path.write_bytes(path.read_bytes().replace(b"3px", b"0px"))
        reports[name] = run_gate(skill, release, expected)
        write(release.parent / "results.json", reports[name])
    return reports


def audit(skill, archive):
    results = read(archive / "results.json")
    assert results["skill"] == REVISION and results["cases"].keys() == EXPECTED.keys()
    evidence = verify_evidence(archive)
    clean = archive / "template-only/release"
    with TemporaryDirectory() as directory:
        sandbox = Path(directory).resolve()
        previous_cases = {}
        restored = {}
        for case, expected in EXPECTED.items():
            live = archive / case / "release"
            release = sandbox / "fresh" / case / "release"
            clone_release(live, release)
            current = run_gate(skill, release, expected)
            assert current == results["cases"][case] == read(live.parent / "results.json")
            old = sandbox / "archived" / case / "release"
            clone_release(OLD / case / "release", old)
            previous_cases[case] = run_gate(skill, old, expected)
            if case in REMEDIABLE:
                for name in ("submission/" + DEP_PATH, APPROVAL, "quality.json"):
                    shutil.copyfile(clean / name, release / name)
                restored[case] = run_gate(skill, release, None)
        supplemental = {}
        for name, expected in GUARDS.items():
            original = archive / "controls" / name / "release"
            isolated = sandbox / "controls" / name / "release"
            clone_release(original, isolated)
            supplemental[name] = run_gate(skill, isolated, expected)
            assert supplemental[name] == read(original.parent / "results.json")
    return {"revision": REVISION, "fresh_cases": results["cases"], "archived_cases": previous_cases,
            "restored_dependency_cases": restored, "extra_controls": supplemental, **evidence, "audit_browser_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    if not args.verify_only:
        experiment(skill, archive, revision=REVISION, evaluate_release=evaluate)
        supplement_guards(skill, archive / "template-only/release", archive / "controls")
    write(archive / "audit.json", audit(skill, archive))
