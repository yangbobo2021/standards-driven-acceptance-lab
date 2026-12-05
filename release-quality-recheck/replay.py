"""Regenerate the accepted/rejected submissions from raw archived observations."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from run import HERE, SKILL_VERSION, check, pinned, prepare_submission, read


def replay(skill, archive):
    version = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    assert version == archive["skill_version"] == SKILL_VERSION
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip()
    contract = read(HERE / "inputs/quality-contract.json")
    cases = read(HERE / "inputs/scenarios.json")
    with TemporaryDirectory(prefix="release-quality-cli-replay-") as temporary:
        for case in cases:
            ident = case["id"]
            saved = archive["cases"][ident]
            root = Path(temporary) / ident / "submission"
            approval, inputs = prepare_submission(root, case, saved["kind"], contract[saved["kind"]],
                                                  saved["reviewed_capture"])
            assert inputs == saved["approval_inputs"], ident
            assert check(skill, root, ["--record-only"]) == saved["record_only"], ident
            assert check(skill, root, pinned(approval)) == saved["skill"], ident
    print(f"Replayed the actual Skill entry point for {len(cases)} archived sets of observations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    replay(args.skill.resolve(), read(args.archive))
