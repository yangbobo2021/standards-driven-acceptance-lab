"""Check matched packets with the Skill alone and the inherited phase prompt."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from recheck import ask, guidance, read


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("archive", type=Path)
    cli.add_argument("case", choices=("n3", "w5"), nargs="?")
    args = cli.parse_args()
    revision = read(args.archive/"metadata.json")["skill"]
    sessions = args.archive/"sessions"
    runs = tuple((case, phase) for case, phase in (("n3", "plan"), ("w5", "review"))
                 if args.case in (None, case))
    with ThreadPoolExecutor() as pool:
        pending = [
            pool.submit(ask, phase, read(sessions/f"{case}-{phase}.input.json"),
                        guidance(args.skill, revision, case[0], focused=False),
                        sessions, f"{case}-{phase}-skill-only")
            for case, phase in runs
        ]
        for review in pending:
            review.result()


if __name__ == "__main__":
    main()
