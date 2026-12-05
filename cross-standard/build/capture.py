"""Observe a local build and record its actual invocation and outputs."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

RECIPE = Path(__file__).with_name("build.py")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    if args.receipt.exists() or args.output.exists():
        parser.error("use new paths for receipt and build output")
    started = now()
    process = subprocess.run([sys.executable, "-B", str(RECIPE), str(args.output)],
                             check=True, text=True, capture_output=True)
    receipt = {
        "recorded_by": "standards-driven-acceptance-lab local observer",
        "started": started,
        "completed": now(),
        "procedure": "python3 -B build.py <new output directory>",
        "runtime": f"{platform.python_implementation()} {platform.python_version()} on {platform.system()}",
        "recipe_sha256": digest(RECIPE),
        "returncode": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "outputs": {str(path.relative_to(args.output)): digest(path)
                    for path in sorted(args.output.glob("*/*")) if path.is_file()},
    }
    with args.receipt.open("x", encoding="utf-8") as handle:
        json.dump(receipt, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
