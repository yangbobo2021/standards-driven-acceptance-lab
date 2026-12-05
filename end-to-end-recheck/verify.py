"""Independently check what the rerun demonstrates from archived originals."""

from base64 import b64decode
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import copyfile, copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
INPUTS = ROOT.parent / "end-to-end-check" / "inputs"
OUTPUTS = ROOT / "outputs"
sys.path.insert(0, str(ROOT.parent / "experiment"))
from recheck import expected


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def timestamp(value):
    result = datetime.fromisoformat(value)
    require(result.utcoffset() is not None, ("missing time zone", value))
    return result


def original(root, relative_path, expected_hash=None):
    path = (root / relative_path).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), ("invalid original", relative_path))
    if expected_hash is not None:
        require(digest(path) == expected_hash, ("original hash", relative_path))
    return path



def local_links(root, path):
    links = []
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
        parsed = urlsplit(target)
        if parsed.scheme or not parsed.path:
            continue
        resolved = (path.parent / parsed.path).resolve()
        require(resolved.is_relative_to(root.resolve()) and resolved.exists(), ("index link", target))
        links.append(resolved)
    return links


def assessment(path, decision):
    data = read(path)
    require(data["decision"] == decision and data["release_authorization"] is None, path)
    if "release_eligibility" in data:
        require(data["release_eligibility"] == ("eligible" if decision == "pass" else "blocked"), path)
    for row in data.get("checks", data.get("requirement_checks", [])):
        if row["status"] == "pass":
            sufficiency = row["evidence_sufficiency"]
            require(sufficiency["status"] == "sufficient" and not sufficiency["gaps"] and
                    sufficiency["reasoning"] and row["evidence"], (path, row["requirement"]))
    return data


def replay_finance(candidate, args):
    result = subprocess.run([sys.executable, "-B", str(candidate), *args], text=True, capture_output=True)
    return result.returncode, json.loads(result.stdout), result.stderr


def business_result(args):
    if len(args) != 2:
        return 2, {"error": "INVALID_AMOUNT"}, ""
    code, outcome = expected(args)
    return code, outcome, ""


def verify_provenance(root):
    evidence = root / "evidence"
    review = root / "review"
    built = evidence / "build"
    package = "converter.zip"
    statement = f"{package}.intoto.json"
    source = {p.name: {"bytes": p.stat().st_size, "sha256": digest(p)}
              for p in (INPUTS / "provenance").iterdir()}
    for name, rule in source.items():
        original(root / "baseline", name, rule["sha256"])

    plan = review / "deliverables.md"
    require((review / "plan-freeze.sha256").read_text().split()[0] == digest(plan), "SLSA plan hash")
    frozen_at = timestamp((review / "plan-frozen-at.utc").read_text().strip())
    build_receipt = read(evidence / "build-run/build.json")
    build_pre = read(evidence / "build-run/pre.json")
    build_post = read(evidence / "build-run/post.json")
    require(frozen_at < timestamp(build_receipt["started_at"]) and
            not build_pre["output_root_exists"] and build_receipt["exit_code"] == 0 and
            build_pre["source"] == source == build_post["source"], "SLSA original fresh build")
    for path, record in build_post["build_tree"].items():
        original(built, path, record["sha256"])

    artifact_hash = digest(built / "2.0" / package)
    declared = read(built / "2.0" / statement)["subject"][0]
    other_release = read(built / "1.0" / statement)["subject"][0]
    require(declared["name"] == other_release["name"] == package and
            declared["digest"]["sha256"] == artifact_hash != other_release["digest"]["sha256"],
            "matched ZIP and same-name control")

    initial = assessment(review / "assessment-initial.json", "fail")
    require([(finding["id"], finding["kind"]) for finding in initial["findings"]] ==
            [("PROV-DIST-001", "fail")], "SLSA distribution finding")
    for row in (review / "initial-freeze.sha256").read_text().splitlines():
        checksum, path = row.split(maxsplit=1)
        original(root, path, checksum)
    initial_frozen_at = timestamp((review / "initial-frozen-at.utc").read_text().strip())

    for phase, status in (("default", 404), ("retest", 200)):
        run = evidence / f"{phase}-run"
        channel = evidence / f"{phase}-consumer"
        before, after = read(run / "pre.json"), read(run / "post.json")
        publish = read(run / "publish.json")
        require(publish["exit_code"] == 0 and ("--include-provenance" in publish["argv"]) == (status == 200),
                (phase, "actual publishing command"))
        if status == 200:
            reviewed_at = timestamp(initial["reviewed_at"])
            require(reviewed_at.replace(microsecond=0) <= initial_frozen_at and
                    max(reviewed_at, initial_frozen_at) < timestamp(publish["started_at"]),
                    "initial review was preserved before repair")
        require(not before["consumer_root_exists"] and
                before["build_tree"] == after["build_tree"] == build_post["build_tree"] and
                before["source"] == source == after["source"], (phase, "same build"))
        require(set(after["consumer_tree"]) == ({package, statement} if status == 200 else {package}),
                (phase, "complete consumer directory"))
        for label, expected_status in (("listing", 200), ("package", 200), ("statement", status)):
            http = run / "http"
            line = (http / f"{label}.headers").read_bytes().splitlines()[0]
            stdout = (http / f"{label}.stdout").read_bytes()
            require(int(line.split()[1]) == int(stdout.split()[0]) == expected_status, (phase, label))
        require(digest(run / "http/package.body") == digest(channel / package) == artifact_hash,
                (phase, "consumer ZIP"))
        if status == 200:
            require(digest(run / "http/statement.body") == digest(channel / statement) ==
                    digest(built / "2.0" / statement), "retest statement is from the same build")
    final = assessment(review / "assessment.json", "pass")
    require(final["scope"]["sha256"] == initial["scope"]["sha256"] == artifact_hash and
            final["scope"]["build_run"] == initial["scope"]["build_run"] and
            final["retest"]["closed_findings"] == ["PROV-DIST-001"] and
            final["retest"]["initial_assessment"] == "review/assessment-initial.json", "SLSA traceable closure")
    closure = original(root, final["retest"]["record"])
    require(digest(review / "assessment-initial.json") in closure.read_text(), "SLSA initial hash in closure")
    require(set(local_links(root, closure)).issuperset({
        (review / "assessment-initial.json").resolve(),
        (evidence / "retest-run/publish.json").resolve(),
        (review / "evidence-index.md").resolve(),
    }), "SLSA links from closure")
    index = original(root, final["evidence_index"])
    require(set(local_links(root, index)).issuperset({
        plan.resolve(),
        (evidence / "build-run/build.json").resolve(),
        (evidence / "retest-run/http/package.body").resolve(),
        (evidence / "retest-run/http/statement.body").resolve(),
    }), "SLSA real evidence index")
    return artifact_hash


def verify_keyboard_run(bundle, freeze_path, run_name, hashes):
    run = bundle / f"evidence/{run_name}"
    receipt = read(run / "run.json")
    freeze = read(freeze_path)
    for path, checksum in freeze["material_sha256"].items():
        original(freeze_path.parent.parent, path, checksum)
    require(receipt["runId"] == run_name and
            receipt["freezeSha256"] == digest(freeze_path) and
            timestamp(freeze["frozen_at"]) < timestamp(receipt["startedAt"]) and
            receipt["candidateBefore"] == receipt["candidateAfter"] == freeze["candidate"] == hashes,
            (run_name, "freeze and delivered HTML identity"))
    trace = [json.loads(line) for line in (run / "trace.jsonl").read_text().splitlines()]
    actual_failures = [(row["id"], key) for row in trace
                       for key, ok in row["assertions"].items() if not ok]
    require(len(trace) == receipt["recordCount"] and
            actual_failures == [(x["id"], x["assertion"]) for x in receipt["failedAssertions"]],
            (run_name, "assertion aggregation"))
    require(all(not urlsplit(row[when]["url"]).query
                for row in trace for when in ("before", "after")
                if isinstance(row.get(when), dict) and "url" in row[when]), "WCAG no-query scope")
    return run, trace, actual_failures


def verify_accessibility(root):
    review = root / "review"
    hashes = {p.name: digest(p) for p in (INPUTS / "accessibility").iterdir()}
    for name, checksum in hashes.items():
        original(root / "candidate", name, checksum)
    freeze_v1 = review / "rounds/01/frozen/review/freeze.json"
    freeze_v2 = review / "freeze.json"
    require(read(freeze_v2)["previous_freeze_sha256"] == digest(freeze_v1), "WCAG v1 preserved")
    _, r1, first_failures = verify_keyboard_run(root, freeze_v1, "chrome-20261205-r1", hashes)
    r2_root, r2, final_failures = verify_keyboard_run(root, freeze_v2, "chrome-20261205-r2", hashes)
    require(("NF-02", "focus") in first_failures and not final_failures, "WCAG r1 and r2 actually differ")
    by_step = {row["id"]: row for row in r2}
    for step, value in (("F-08", "book"), ("S-07", "")):
        row = by_step[step]
        require(row["after"]["note"] == value and row["after"]["outcomeVisible"] and
                row["before"]["outcome"] == "" and row["after"]["outcome"] == "Reservation confirmed",
                step)
    for step, focus_before, focus_after in (("NF-02", "next", "BODY"), ("F-05", "note", "confirm"),
                                            ("F-09", "confirm", "note"), ("S-08", "confirm", "note")):
        row = by_step[step]
        require(row["before"]["focus"] == focus_before and row["after"]["focus"] == focus_after and
                any(event["type"] == "keydown" and event["isTrusted"] for event in row["events"]), step)
    page_resources = []
    with ZipFile(r2_root / "playwright-trace.zip") as trace_zip:
        for line in trace_zip.read("trace.network").splitlines():
            snapshot = json.loads(line)["snapshot"]
            page = Path(urlsplit(snapshot["request"]["url"]).path).name
            if page not in ("apply.html", "confirm.html"):
                continue
            response = snapshot["response"]
            body = trace_zip.read("resources/" + response["content"]["_sha1"])
            require(sha256(body).hexdigest() == hashes[page], (page, "Chrome response identity"))
            page_resources.append(page)
    require(sorted(page_resources) == ["apply.html", "apply.html", "confirm.html", "confirm.html"],
            "both Chrome branches served the frozen candidate")
    index = review / "evidence-index.md"
    index_rows = re.findall(r"^\| ([A-Z]+) \|", index.read_text(), re.M)
    require(set(index_rows) == {"BIND", "NAV", "FILL", "SKIP", "NOTE", "BUTTON", "TIMING"},
            "every frozen WCAG check indexed")
    require(set(local_links(root, index)).issuperset(
        {(r2_root / name).resolve() for name in ("run.json", "trace.jsonl", "playwright-trace.zip",
                                                 "filled.png", "skip.png")}),
        "WCAG planned checks resolve to actual browser files")
    initial = assessment(review / "rounds/01/assessment.json", "insufficient_evidence")
    require({finding["id"] for finding in initial["findings"]} == {"A11Y-R1-NAV", "A11Y-R1-NOTE"},
            "WCAG tooling caused evidence gaps")
    assessment(review / "assessment.json", "pass")
    closure = review / "retest.md"
    require(set(local_links(root, closure)).issuperset({
        (review / "rounds/01/assessment.json").resolve(),
        (review / "rounds/01/frozen/review/freeze.json").resolve(),
        index.resolve(),
        (review / "assessment.json").resolve(),
    }) and all(finding["id"] in closure.read_text() for finding in initial["findings"]),
        "WCAG links from recorded closures")
    keypresses = sum(any(event["type"] == "keydown" for event in row.get("events", [])) or
                     row["action"] == "Enter" and row["id"] in {"NF-04", "NS-04"} for row in r2)
    return len(r1), len(first_failures), len(r2), keypresses, sum(len(row["assertions"]) for row in r2)


def verify_finance_round(package, run_archive, candidate, candidate_id, baseline_sha):
    plan_path = run_archive / "plan.json"
    plan = read(plan_path)
    for path, checksum in plan["design_review"].items():
        original(package, path, checksum)
    results, receipt = read(run_archive / "results.json"), read(run_archive / "evidence/run.json")
    for record in (results, receipt):
        require(record["plan_sha256"] == digest(plan_path) and
                record["baseline_sha256"] == baseline_sha, "JR/T frozen version")
    require(digest(candidate) == receipt["candidate"]["sha256"] == receipt["candidate"]["sha256_after"] and
            results["candidate_id"] == receipt["candidate"]["id"] == candidate_id, "JR/T actual candidate")
    frozen_at = timestamp(plan["freeze"]["at"])
    require(frozen_at < timestamp(receipt["started_at"]), "JR/T froze before actual execution")
    raw = original(run_archive, receipt["raw_output"]["path"], receipt["raw_output"]["sha256"])
    original(package, receipt["tool"]["script"], receipt["tool"]["script_sha256"])
    trace = [json.loads(line) for line in raw.read_text().splitlines()]
    legacy = ROOT.parent / "experiment/candidates/float_compare.py"
    differing = []
    for rule, result, observed in zip(plan["checks"], results["checks"], trace, strict=True):
        case_id = rule["id"]
        args = rule["operation"]["args"]
        require(case_id == result["id"] == observed["check_id"] and
                result["status"] == "passed" and observed["run_id"] == receipt["run_id"] and
                observed["argv"][len(receipt["environment"]["invocation_prefix"]):] == args and
                not observed["execution_error"] and
                frozen_at < timestamp(observed["started_at"]), (case_id, "executed frozen check"))
        for item in result["evidence"]:
            path = original(run_archive, item["path"], item["sha256"])
            if path == raw:
                require(item["locator"].endswith("/" + case_id), (case_id, "actual locator"))
        require(any(item["path"] == receipt["raw_output"]["path"] for item in result["evidence"]),
                (case_id, "missing raw evidence index"))
        expected_from_requirement = business_result(args)
        planned = rule["expected"]
        recorded = (observed["returncode"], json.loads(b64decode(observed["stdout_base64"])),
                    b64decode(observed["stderr_base64"]).decode())
        require((planned["returncode"], planned["stdout_json"], "") ==
                expected_from_requirement == recorded == replay_finance(candidate, args), case_id)
        if "REQ-02" in rule["requirement_ids"] and recorded[0] == 0:
            real_old = replay_finance(legacy, args)
            if real_old[1]["manual_review"] != recorded[1]["manual_review"]:
                differing.append(case_id)
    require(differing, "first frozen JR/T plan must reject the old float rule")
    require(results["summary"] == {key: len(trace) for key in ("planned", "executed", "passed")},
            "JR/T counts")
    return len(trace), differing


def verify_finance(root):
    package = root / "acceptance"
    baseline_path = package / "baseline.json"
    baseline = read(baseline_path)
    submit = read(package / "submission.json")
    require(baseline["profile"] == "jrt-0364-2026" and
            {item["id"] for item in baseline["requirements"] if item["disposition"] == "required"} ==
            {"REQ-01", "REQ-02", "REQ-03"}, "JR/T scope")
    require(submit["plan_sha256"] == digest(package / "plan.json") and
            submit["baseline_sha256"] == digest(baseline_path), "JR/T submission version")
    original(package, submit["run_receipt"]["path"], submit["run_receipt"]["sha256"])
    for material in submit["supporting_materials"]:
        original(package, material["path"], material["sha256"])
    candidate_id = submit["candidate"]["id"]
    artifact = submit["candidate"]["artifacts"][0]
    candidate = original(package, artifact["path"], artifact["sha256"])
    require(digest(candidate) == digest(INPUTS / "finance/compare.py"), "JR/T fixture identity")
    verification = assessment(package / "review/decision.json", "pass")
    require(verification["candidate_id"] == candidate_id, "JR/T assessment candidate")

    first = package / "rounds/P1"
    first_plan, final_plan = read(first / "plan.json"), read(package / "plan.json")
    first_run = read(first / "evidence/run.json")
    require(first_plan["checks"] == final_plan["checks"] and
            "planning/deliverables.md" not in first_plan["design_review"] and
            "planning/deliverables.md" in final_plan["design_review"] and
            timestamp(first_run["ended_at"]) < timestamp(final_plan["freeze"]["at"]),
            "JR/T checklist-only addition and unchanged cases")
    first_count, first_detected = verify_finance_round(package, first, candidate, candidate_id, digest(baseline_path))
    final_count, final_detected = verify_finance_round(package, package, candidate, candidate_id, digest(baseline_path))
    require(first_count == final_count and first_detected == final_detected, "JR/T repeated unchanged checks")
    return first_count, first_detected


def check_wrong_retest_source():
    with TemporaryDirectory() as scratch:
        clone = Path(scratch) / "provenance"
        copytree(OUTPUTS / "provenance", clone)
        copyfile(clone / "evidence/build/1.0/converter.zip.intoto.json",
                 clone / "evidence/retest-run/http/statement.body")
        try:
            verify_provenance(clone)
        except ValueError as exc:
            require(str(exc) == "retest statement is from the same build", exc)
        else:
            raise ValueError("retest identity control was not rejected")


if __name__ == "__main__":
    total, detected = verify_finance(OUTPUTS / "finance")
    print(f"JR/T: {total}/{total} cases replayed in both rounds; old float rule rejected by {', '.join(detected)}")
    old_rows, failures, new_rows, keys, assertions = verify_accessibility(OUTPUTS / "accessibility")
    print(f"WCAG: {old_rows} initial records, {failures} failed observations; "
          f"{new_rows} retest records, {keys} Chrome key actions, {assertions}/{assertions} assertions")
    artifact = verify_provenance(OUTPUTS / "provenance")
    print(f"SLSA: initial 404 and retest 200; same ZIP {artifact}; finding linked and closed")
    check_wrong_retest_source()
    print("Negative control: replacing the downloaded 2.0 statement with 1.0 was rejected")
