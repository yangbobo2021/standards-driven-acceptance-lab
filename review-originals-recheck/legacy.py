"""Run the established 28 controls with this experiment's Skill revision."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    script = LAB/"observation-execution-gates/run.py"
    spec = importlib.util.spec_from_file_location("previous_controls", script)
    suite = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(suite)
    suite.REVISION = subprocess.check_output(
        ["git", "-C", str(args.skill), "rev-parse", "HEAD"], text=True).strip()
    sys.argv = [str(script), str(args.skill), str(args.archive/"previous-gate-regression.json")]
    suite.main()
