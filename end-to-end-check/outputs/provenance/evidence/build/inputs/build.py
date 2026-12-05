"""Produce two ZIPs and create provenance in the same build invocation."""

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

BUILDER = "https://github.com/yangbobo2021/standards-driven-acceptance-lab/tree/main/cross-standard/build"
TYPE = f"{BUILDER}#deterministic-zip-demo-v1"


def package(root, release):
    folder = root / release
    folder.mkdir(parents=True)
    output = folder / "converter.zip"
    entry = zipfile.ZipInfo("converter.py", date_time=(2026, 1, 1, 0, 0, 0))
    payload = f'RELEASE = "{release}"\n\ndef to_celsius(fahrenheit):\n    return (fahrenheit - 32) * 5 / 9\n'
    with zipfile.ZipFile(output, "x") as archive:
        archive.writestr(entry, payload)
    statement = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": output.name, "digest": {"sha256": hashlib.sha256(output.read_bytes()).hexdigest()}}],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {
            "buildDefinition": {"buildType": TYPE, "externalParameters": {"release": release}},
            "runDetails": {"builder": {"id": BUILDER}},
        },
    }
    (folder / "converter.zip.intoto.json").write_text(json.dumps(statement, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for label in ("1.0", "2.0"):
        package(args.output, label)
