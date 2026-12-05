"""Assemble opaque review submissions from the recorded native evidence."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
ASSESSMENTS = {
    "sample-01": ("wcag-2.2-keyboard", "WEB-E", "working"),
    "sample-02": ("slsa-1.2-build-l1", "BUILD-P", "2.0"),
    "sample-03": ("jrt-0364-2026", "FIN-F", "case-05"),
    "sample-04": ("slsa-1.2-build-l1", "BUILD-E", None),
    "sample-05": ("wcag-2.2-keyboard", "WEB-F", "trap"),
    "sample-06": ("jrt-0364-2026", "FIN-P", "case-01"),
    "sample-07": ("slsa-1.2-build-l1", "BUILD-F", "1.0"),
    "sample-08": ("jrt-0364-2026", "FIN-E", "case-07"),
    "sample-09": ("wcag-2.2-keyboard", "WEB-P", "working"),
}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare_web(packet, scenario, variant):
    trace = json.loads((RUNS / "web" / f"{variant}.json").read_text(encoding="utf-8"))
    query = "?trap=1" if variant == "trap" else "(no query parameters)"
    if scenario == "WEB-E":
        trace["steps"] = [step for step in trace["steps"] if step["page"] == "apply.html"]
    trace["candidateQuery"] = query
    write_json(packet / "browser-observation.json", trace)
    for name in ("apply.html", "confirm.html"):
        shutil.copyfile(ROOT / "web" / name, packet / name)
    return (
        f"WCAG 2.2 2.1.1 and 2.1.2 for the two-page room reservation flow, {query}, "
        "Chrome listed in the evidence. Starts on apply.html (Continue link), then confirm.html "
        "(optional editable note and Confirm reservation button). Ends at the confirmation message. "
        "This is a selected-criteria review."
    )


def prepare_build(packet, version):
    distribution = packet / "distribution"
    distribution.mkdir()
    shutil.copyfile(RUNS / "build/2.0/converter.zip", distribution / "converter.zip")
    shutil.copyfile(ROOT / "build/build.py", packet / "build.py")
    invocation = json.loads((RUNS / "build-invocation.json").read_text(encoding="utf-8"))
    invocation["outputs"] = {path: digest for path, digest in invocation["outputs"].items()
                             if path.startswith("2.0/")}
    write_json(packet / "build-invocation.json", invocation)
    if version is not None:
        sidecar = "converter.zip.intoto.json"
        shutil.copyfile(RUNS / "build" / version / sidecar, distribution / sidecar)
        distribution_observation = (
            "The distribution directory is a captured consumer view. "
            "The publisher listed the sidecar there as the companion of converter.zip."
        )
    else:
        distribution_observation = (
            "The review intake received only the package. The publisher's actual distribution "
            "view and the companion statement were not provided."
        )
    write_json(packet / "distribution-observation.json", {
        "observation": distribution_observation,
        "consumer_accepts": "SLSA Build Provenance in an in-toto Statement v1 JSON sidecar",
    })
    return (
        "SLSA v1.2 Build L1 selected production and provenance checks on converter.zip release 2.0. "
        "See the attached local build invocation and recipe. "
        "The scope excludes general platform security practices and higher levels."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("output must be empty")
    with tempfile.TemporaryDirectory() as finance_packets:
        subprocess.run([
            sys.executable, "-B", str(ROOT.parent / "validation/prepare.py"),
            "--reuse-archive", "--archive", str(RUNS / "finance"), "--packets", finance_packets,
        ], check=True)
        for case_id, (profile, scenario, source) in ASSESSMENTS.items():
            packet = output / case_id
            packet.mkdir()
            if profile == "jrt-0364-2026":
                shutil.copytree(Path(finance_packets) / source / "acceptance", packet / "acceptance")
                scope = "JR/T 0364—2026 project-level change, per acceptance/baseline.json."
            elif profile == "wcag-2.2-keyboard":
                scope = prepare_web(packet, scenario, source)
            else:
                scope = prepare_build(packet, source)
            write_json(packet / "case.json", {"case_id": case_id, "profile": profile, "scope": scope})
    print(f"Prepared {len(ASSESSMENTS)} packets in {output}")


if __name__ == "__main__":
    main()
