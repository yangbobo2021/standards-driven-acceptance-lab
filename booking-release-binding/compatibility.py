"""Replay the historical scope checks as intermediate checks, using archived fixtures."""
import argparse
import importlib.util
from pathlib import Path

from replay import LAB, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    filename = LAB/"omission-gate/skill-integration/recheck.py"
    spec = importlib.util.spec_from_file_location("previous_scope_checks",filename)
    suite = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(suite)

    def pinned(approval, approval_digest=None):
        return ["--release-approval",str(approval),"--release-approval-sha256",approval_digest or suite.digest(approval)]

    suite.pinned = pinned
    cases = suite.original_cases(args.skill.resolve(),suite.FIXTURES)
    controls = suite.controls(args.skill.resolve(),suite.FIXTURES)
    write(args.archive/"previous-scope-checks.json",{"cases":cases,"controls":controls})


if __name__ == "__main__":
    main()
