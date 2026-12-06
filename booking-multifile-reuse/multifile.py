"""Compare the untouched release gate with an isolated multi-file impact verifier."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PRIOR = LAB / "booking-iteration-delivery"
sys.path.insert(0, str(PRIOR))
from iteration import APPROVAL, KEYBOARD, TDD, assemble, digest, plan, read, write
import acceptance
from develop import BROWSER, TEST_CHROME, path_values
from trial_gate import METHOD

SKILL_REV = "90f600d8b3bdf1735596eb8075fe80f045d0c136"
TEMPLATE = "receipt.json"
DEP_PATH = "review/keyboard-dependencies.json"
IMPACT = "review/impact.json"
REF = IMPACT + "#/keyboard"
EXPECTED = {
    "baseline": (0, 0, ""),
    "template-only": (1, 0, ""),
    "template-fresh": (0, 0, ""),
    "script-changed": (1, 1, "keyboard dependencies changed: shared/steps.js"),
    "style-changed": (1, 1, "keyboard dependencies changed: shared/focus.css"),
    "missing-list": (1, 1, "restore the independently approved complete dependency list"),
    "incomplete-list": (1, 1, "missing=['shared/focus.css']"),
}


def snapshot_files(site):
    return {file.relative_to(site).as_posix(): file.read_bytes() for file in sorted(site.rglob("*")) if file.is_file()}


def artifact_files(manifest):
    return manifest.parent / "site"


def candidate(archive, label, previous=None, mutate=None):
    manifest = archive / "candidates" / label / "manifest.json"
    site = artifact_files(manifest)
    shutil.copytree(HERE / "site" if previous is None else artifact_files(previous), site)
    if mutate is not None:
        name, before, after = mutate
        field = site / name
        content = field.read_bytes()
        assert content.count(before) == 1
        field.write_bytes(content.replace(before, after, 1))
    files = {name: sha256(value).hexdigest() for name, value in snapshot_files(site).items()}
    write(manifest, {"version": 1, "files": files})
    return manifest


@contextmanager
def serve(manifest):
    loaded = set()
    data = snapshot_files(artifact_files(manifest))
    assert read(manifest)["files"] == {name: sha256(value).hexdigest() for name, value in data.items()}

    class FixtureServer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            name = urlsplit(self.path).path.removeprefix("/")
            if name not in data:
                self.send_error(404)
                return
            payload = data[name]
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            loaded.add(name)

    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureServer) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/booking.html", loaded
        finally:
            server.shutdown()
            thread.join()


def prepare_probe(archive):
    path = archive / "probe-http.mjs"
    probe = (LAB / "delivery-history-trial/probe.mjs").read_text()
    original = 'const url = pathToFileURL(file);'
    assert probe.count(original) == 1
    path.write_text(probe.replace(original, 'const url = new URL(file);'))
    return path


def trace(probe, manifest, booking, downloads=None):
    mode = "observe-download" if downloads else "isolate-download"
    if downloads:
        downloads.parent.mkdir(parents=True, exist_ok=True)
    with serve(manifest) as (url, loaded):
        seen = json.loads(subprocess.check_output(
            ["node", str(probe), str(TEST_CHROME), url, "target", "4", mode,
             str(downloads) if downloads else "", booking or ""], cwd=LAB, text=True, timeout=40))
    assert seen["browser"] == BROWSER and seen["profile"] == "target"
    assert all(frame["keys"] == ["Tab", "Space"] for frame in seen["trace"][1:])
    assert set(read(manifest)["files"]) - loaded <= ({TEMPLATE} if downloads is None else set())
    seen["loaded_files"] = sorted(loaded)
    seen["served_candidate_manifest_sha256"] = digest(manifest)
    return seen


def capture(skill, probe, folder, manifest, rules, labels):
    observer = acceptance.observe
    acceptance.observe = lambda file, booking, downloads=None: trace(probe, file, booking, downloads)
    try:
        return {label: acceptance.capture(skill, folder, manifest, label, rules[label]) for label in labels}
    finally:
        acceptance.observe = observer


def packet(archive, name, manifest, requirements, rules, captures, folders, previous=None):
    analysis = {"previous_candidate": digest(previous) if previous else None, "target_candidate": digest(manifest),
                "purpose": "fixture-specific scope: only the approved receipt data file may change"}
    release = assemble(archive, name, manifest, requirements, rules, captures, folders, analysis)
    shutil.copytree(artifact_files(manifest), release / "staged", dirs_exist_ok=True)
    contract_file = release / "quality.json"
    contract = read(contract_file)
    assert digest(manifest) == contract["scope"]["candidate"]
    contract["deployment"]["artifacts"] = read(manifest)["files"]
    write(contract_file, contract)
    return release


def approve(release, previous, current, rules):
    root = release / "submission"
    approval_path = release / APPROVAL
    approval = read(approval_path)
    rule = rules[KEYBOARD]
    binding = approval["obligations"]["W-PATH"]["conditions"][rule["id"]]["run_binding"]
    binding["reuse"] = {"method": METHOD, "source_candidate": digest(previous), "impact": REF}
    for phase, manifest in (("previous", previous), ("current", current)):
        destination = root / "evidence/bundles" / phase
        shutil.copytree(manifest.parent, destination)
        for file in destination.rglob("*"):
            if file.is_file():
                approval["captures"][file.relative_to(root).as_posix()] = digest(file)
    dependencies = sorted(set(read(previous)["files"]) - {TEMPLATE})
    write(root / DEP_PATH, {"version": 1, "keyboard_files": dependencies, "data_only_file": TEMPLATE})
    write(root / IMPACT, {"keyboard": {"id": rule["id"], "requirement": "W-PATH", "state": rule["state"],
          "method": METHOD, "source_candidate": digest(previous), "target_candidate": digest(current),
          "environment": approval["scope"]["environment"], "reviewer": approval["independent_reviewer"],
          "original": binding["original"], "run_id": binding["run_id"], "dependency_file": DEP_PATH,
          "previous_manifest": "evidence/bundles/previous/manifest.json",
          "current_manifest": "evidence/bundles/current/manifest.json"}})
    for name in (DEP_PATH, IMPACT):
        approval["captures"][name] = digest(root / name)
    assessment = root / "review/assessment.json"
    record = read(assessment)
    next(check for check in record["checks"] if check["requirement"] == "W-PATH")["evidence"].append(REF)
    write(assessment, record)
    write(approval_path, approval)
    contract_path = release / "quality.json"
    contract = read(contract_path)
    contract["conditions"][rule["id"]]["cross_candidate_reuse"] = {
        "method": METHOD, "receipt_template": TEMPLATE, "dependency_sha256": digest(root / DEP_PATH)}
    write(contract_path, contract)


def release_gate(skill, release, mode):
    production = skill / "scripts/validate_assessment.py"
    cli = [str(production)] if mode == "official" else [str(HERE / "trial_gate.py"), str(skill)]
    verified = release / f"verified-{mode}"
    approval, quality = release / APPROVAL, release / "quality.json"
    process = subprocess.run([sys.executable, "-B", *cli, str(release / "submission"), "--for-release",
        "--release-approval", str(approval), "--release-approval-sha256", digest(approval),
        "--quality-contract", str(quality), "--quality-contract-sha256", digest(quality),
        "--deployment-input", str(release / "staged"), "--verified-deployment", str(verified)],
        capture_output=True, text=True, check=False)
    snapshot = verified / "payload"
    assert snapshot.is_dir() == (process.returncode == 0)
    if snapshot.is_dir():
        assert snapshot_files(snapshot) == snapshot_files(release / "staged")
    return {"exit": process.returncode, "stdout": process.stdout.strip().replace(str(release), "release"),
            "stderr": process.stderr.strip().replace(str(release), "release"), "snapshot": snapshot.is_dir()}


def evaluate(skill, release):
    case = release.parent.name
    expected_official, expected_trial, cause = EXPECTED[case]
    official, trial = (release_gate(skill, release, mode) for mode in ("official", "trial"))
    assert (official["exit"], trial["exit"]) == (expected_official, expected_trial), (case, official, trial)
    if expected_official:
        assert "supported cross-candidate impact verification method" in official["stderr"]
    if expected_trial:
        assert cause in trial["stderr"], trial
    result = {"official": official, "trial": trial}
    write(release.parent / "results.json", result)
    return result


def dependency_fault(release, incomplete, rules):
    root = release / "submission"
    path = root / DEP_PATH
    if not incomplete:
        path.unlink()
        return
    data = read(path)
    data["keyboard_files"].remove("shared/focus.css")
    write(path, data)
    approval = read(release / APPROVAL)
    approval["captures"][DEP_PATH] = digest(path)
    write(release / APPROVAL, approval)
    contract = read(release / "quality.json")
    contract["conditions"][rules[KEYBOARD]["id"]]["cross_candidate_reuse"]["dependency_sha256"] = digest(path)
    write(release / "quality.json", contract)


def experiment(skill, archive, *, revision=SKILL_REV, evaluate_release=evaluate):
    assert subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip() == revision
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"])
    archive.mkdir(parents=True)
    probe = prepare_probe(archive)
    old = candidate(archive, "baseline")
    new = candidate(archive, "template-only", old, (TEMPLATE, b'"prefix":""', b'"prefix":"Reservation: "'))
    script = candidate(archive, "script-changed", new, ("shared/steps.js", b'"details", "confirm"', b'"confirm", "details"'))
    style = candidate(archive, "style-changed", new, ("shared/focus.css", b"3px solid", b"0px solid"))
    base_requirements = read(TDD / "requirements.json")
    requirements = read(PRIOR / "runs/requirements.json")
    matrix = plan(requirements)
    assert plan(base_requirements)[KEYBOARD] == matrix[KEYBOARD]
    base_area = archive / "baseline"
    baseline_runs = capture(skill, probe, base_area, old, plan(base_requirements), matrix)
    baseline_folders = {label: base_area / "executions" / label for label in matrix}
    baseline = packet(archive, "baseline", old, base_requirements, plan(base_requirements), baseline_runs, baseline_folders)
    results = {"baseline": evaluate_release(skill, baseline)}
    receipt_labels = [label for label in matrix if label != KEYBOARD]
    for name, manifest in (("template-only", new), ("script-changed", script), ("style-changed", style)):
        area = archive / name
        receipts = capture(skill, probe, area, manifest, matrix, receipt_labels)
        runs = dict(baseline_runs, **receipts)
        folders = {KEYBOARD: baseline_folders[KEYBOARD],
                   **{label: area / "executions" / label for label in receipt_labels}}
        release = packet(archive, name, manifest, requirements, matrix, runs, folders, old)
        approve(release, old, manifest, matrix)
        results[name] = evaluate_release(skill, release)
        if name == "template-only":
            template_release = release
            fresh_area = archive / "template-fresh"
            fresh_runs = dict(runs, **capture(skill, probe, fresh_area, new, matrix, [KEYBOARD]))
            fresh_folders = {**folders, KEYBOARD: fresh_area / "executions" / KEYBOARD}
            fresh = packet(archive, "template-fresh", new, requirements, matrix, fresh_runs, fresh_folders)
            results["template-fresh"] = evaluate_release(skill, fresh)
        else:
            write(area / "keyboard-diagnostic.json", trace(probe, manifest, None))
    for name in ("missing-list", "incomplete-list"):
        release = archive / name / "release"
        shutil.copytree(template_release, release, ignore=shutil.ignore_patterns("verified-*"))
        dependency_fault(release, name == "incomplete-list", matrix)
        results[name] = evaluate_release(skill, release)
    write(archive / "results.json", {"skill": revision, "cases": results})


def outline(browser):
    return [frame["before"]["outline_width"] for frame in browser["trace"][1:]]


def verify_evidence(archive):
    base = archive / "baseline/release"
    clean = archive / "template-only/release"
    base_files, new_files = [snapshot_files(release / "staged") for release in (base, clean)]
    assert {name for name in base_files if base_files[name] != new_files[name]} == {TEMPLATE}
    assert base_files.keys() == new_files.keys()
    raw_name = "evidence/keyboard-ci.json"
    old_trace = read(base / "submission" / raw_name)
    assert outline(old_trace["observed"]) == ["3px"] * 4
    fresh = read(archive / "template-fresh/release/submission" / raw_name)
    assert path_values(old_trace["observed"]) == path_values(fresh["observed"])
    assert outline(old_trace["observed"]) == outline(fresh["observed"])
    for path in (raw_name, "execution/keyboard-ci/instruction.json", "execution/keyboard-ci/frozen-plan.json"):
        assert (base / "submission" / path).read_bytes() == (clean / "submission" / path).read_bytes()
    assert (base / "run-approvals/keyboard-ci.json").read_bytes() == (clean / "run-approvals/keyboard-ci.json").read_bytes()
    assert old_trace["candidate"] != read(clean / APPROVAL)["scope"]["candidate"]
    new_runs = {}
    for case in ("template-only", "script-changed", "style-changed"):
        area = archive / case
        rules = plan(read(PRIOR / "runs/requirements.json"))
        runs = area / "executions"
        assert {directory.name for directory in runs.iterdir()} == rules.keys() - {KEYBOARD}
        new_runs[case] = {}
        for folder in runs.iterdir():
            run = read(folder / "result.json")
            raw = read(folder / "submission" / run["receipt"])
            gate = raw["execution_gate"]
            assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= gate["checked_at_ns"] <= raw["started_at_ns"]
            assert raw["candidate"] == raw["observed"]["served_candidate_manifest_sha256"] == read(area / "release" / APPROVAL)["scope"]["candidate"]
            assert set(raw["observed"]["loaded_files"]) == set(read(area / "release/quality.json")["deployment"]["artifacts"])
            assert digest(folder / "submission" / run["original"]["artifact"]) == rules[folder.name]["expected"]["sha256"]
            new_runs[case][folder.name] = run["run_id"]
    script = read(archive / "script-changed/keyboard-diagnostic.json")
    style = read(archive / "style-changed/keyboard-diagnostic.json")
    script_values = path_values(script)
    old_values = path_values(old_trace["observed"])
    assert script_values != old_values and path_values(style) == old_values
    assert outline(style) == ["0px"] * 4
    return {"template_only_formal_keyboard_runs": 0, "template_only_formal_receipt_runs": len(new_runs["template-only"]),
            "previous_and_current_candidate_differ": True, "original_keyboard_bytes_preserved": True,
            "changed_script_route": script_values["/pages"], "original_route": old_values["/pages"],
            "focus_outline_pixels_before_after": [outline(old_trace["observed"]), outline(style)],
            "fresh_receipt_runs": new_runs}


def verify(skill, archive):
    results = read(archive / "results.json")
    assert results["skill"] == SKILL_REV and set(results["cases"]) == set(EXPECTED)
    evidence = verify_evidence(archive)
    clean = archive / "template-only/release"
    with TemporaryDirectory() as directory:
        sandbox = Path(directory).resolve()
        for case in EXPECTED:
            release = sandbox / case / "release"
            shutil.copytree(archive / case / "release", release, ignore=shutil.ignore_patterns("verified-*"))
            assert {mode: release_gate(skill, release, mode) for mode in ("official", "trial")} == results["cases"][case]
        for case in ("missing-list", "incomplete-list"):
            release = sandbox / case / "release"
            for name in ("submission/" + DEP_PATH, APPROVAL, "quality.json"):
                shutil.copyfile(clean / name, release / name)
            assert release_gate(skill, release, "trial")["exit"] == 0
    return {"exit_codes": {case: {mode: status["exit"] for mode, status in modes.items()}
                           for case, modes in results["cases"].items()},
            **evidence, "dependency_restore_without_browser": ["missing-list", "incomplete-list"],
            "audit_browser_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    if not args.verify_only:
        experiment(skill, archive)
    write(archive / "audit.json", verify(skill, archive))
