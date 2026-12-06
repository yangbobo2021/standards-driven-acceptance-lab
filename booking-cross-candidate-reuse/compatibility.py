"""Replay existing release cases and identify historical approval schema limits."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from cross_candidate import LAB, binding_fixture, read, write

sys.path.insert(0, str(LAB / "booking-delivery-modes"))
from verify import audit as audit_modes


def quality_schema_result(skill, output):
    script = LAB / "release-quality-recheck/official-integration/recheck.py"
    completed = subprocess.run([sys.executable, "-B", str(script), str(skill), str(output)],
                               capture_output=True, text=True, check=False)
    if completed.returncode == 0:
        return {"exit": 0, "result": read(output)}
    diagnostic = next(line for line in completed.stderr.splitlines() if line.startswith("AssertionError:"))
    assert "P-CONFORM" in diagnostic and "formal release requires approval schema_version 2" in diagnostic
    return {"exit": completed.returncode, "diagnostic": diagnostic}


def compatibility(skill, before, archive):
    modes = audit_modes(skill, LAB / "booking-delivery-modes/runs")
    with TemporaryDirectory() as temporary:
        scratch = Path(temporary).resolve()
        binding_fixture.REV = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
        previous = sys.argv
        try:
            sys.argv = ["replay.py", str(skill), str(scratch / "run-binding")]
            binding_fixture.main()
        finally:
            sys.argv = previous
        binding = read(scratch / "run-binding/results.json")
        old_quality = quality_schema_result(before, scratch / "before-quality.json")
        quality = quality_schema_result(skill, scratch / "current-quality.json")
        assert old_quality == quality, (old_quality, quality)
    write(archive / "same-candidate-compatibility.json", modes)
    write(archive / "binding-compatibility.json", binding)
    write(archive / "historical-quality-schema.json", {"before": old_quality, "after": quality})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    compatibility(args.skill.resolve(), args.before.resolve(), args.archive.resolve())
