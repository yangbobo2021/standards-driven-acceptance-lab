"""Stage the local consumer view for release 2.0."""

import argparse
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("built", type=Path)
parser.add_argument("consumer", type=Path)
parser.add_argument("--include-provenance", action="store_true")
args = parser.parse_args()
args.consumer.mkdir(parents=True, exist_ok=False)
names = ["converter.zip"]
if args.include_provenance:
    names.append("converter.zip.intoto.json")
for name in names:
    shutil.copyfile(args.built / name, args.consumer / name)
