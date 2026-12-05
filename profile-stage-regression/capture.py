"""Replay the three existing project fixtures and record observations for the matrix."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
INPUTS = LAB / "end-to-end-check/inputs"
ARCHIVE = LAB / "end-to-end-recheck/outputs"
FREEZE = "3bcd7c0a4ea8a42815e4cbf1ccf61f07098add24"


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def command(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, **kwargs)


def finance(output, work):
    previous = LAB / "experiment/candidates/float_compare.py"
    current = INPUTS / "finance/compare.py"
    frozen = ARCHIVE / "finance/acceptance/plan.json"
    report = {"started_at": now(), "plan_sha256": digest(frozen), "candidate_sha256": digest(current),
              "older_sha256": digest(previous)}
    vectors = read(frozen)["checks"]

    def execute(candidate, args):
        run = command([sys.executable, "-B", str(candidate), *args], cwd=work)
        return {"args": args, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}

    args = ["0.30", "0.40"]
    report["old_trigger"] = execute(previous, args)
    old = json.loads(report["old_trigger"]["stdout"])
    require(old == {"difference": "-0.10", "manual_review": True}, "old candidate should exhibit the targeted failure")
    save(output / "finance-initial.json", {"at": now(), "candidate": digest(previous), "finding": "FIN-NEG-EQUAL",
                                         "basis": "REQ-02", "decision": "fail", "evidence": report["old_trigger"]})
    checks = []
    for vector in vectors:
        record = execute(current, vector["operation"]["args"])
        expected = vector["expected"]
        record["id"] = vector["id"]
        record["matched"] = (record["exit_code"] == expected["returncode"] and
                             json.loads(record["stdout"]) == expected["stdout_json"] and not record["stderr"])
        checks.append(record)
    report["checks"] = checks
    report["current_trigger"] = execute(current, args)
    current_result = json.loads(report["current_trigger"]["stdout"])
    report["ended_at"] = now()
    save(output / "finance.json", report)
    require(all(item["matched"] for item in checks) and current_result == {"difference": "-0.10", "manual_review": False},
            "current candidate must satisfy the frozen plan and initial trigger")
    return {"current_sha": digest(current), "old_sha": digest(previous), "normal_equal": current_result["manual_review"],
            "float_equal": old["manual_review"], "current_trigger_ok": not current_result["manual_review"],
            "old_trigger_ok": not old["manual_review"], "executed_plan_count": len(checks)}


def booking(output, work, playwright, chrome):
    archived_runner = ARCHIVE / "accessibility/tools/run-keyboard.cjs"
    setup = work / "booking"
    (setup / "tools").mkdir(parents=True)
    runner = setup / "tools/run-keyboard.cjs"
    runner.write_text(archived_runner.read_text(encoding="utf-8").replace(
        "Codex /root/recheck_keyboard", "profile-stage-regression/capture.py"), encoding="utf-8")
    browser_output = output / "booking"
    browser_output.mkdir()
    original = INPUTS / "accessibility"
    altered = work / "without-feedback"
    shutil.copytree(original, altered)
    page = altered / "confirm.html"
    original_page = page.read_text(encoding="utf-8")
    require(original_page.count('textContent = "Reservation confirmed"') == 1, "controlled mutation anchor")
    page.write_text(original_page.replace('textContent = "Reservation confirmed"', 'textContent = ""'), encoding="utf-8")
    shutil.copyfile(page, browser_output / "without-feedback.confirm.html")
    reports = {}
    for label, candidate in (("without-feedback", altered), ("normal", original)):
        inputs = {name: digest(candidate / name) for name in ("PROJECT.md", "apply.html", "confirm.html")}
        freeze = {"id": label, "frozen_at": now(), "candidate": inputs, "runner_sha256": digest(runner),
                  "archived_runner_sha256": digest(archived_runner)}
        save(setup / "review/freeze.json", freeze)
        env = dict(os.environ, BOOKING_INPUT=str(candidate), BOOKING_EVIDENCE_DIR=str(browser_output),
                   BOOKING_PLAYWRIGHT_CORE=str(playwright), BOOKING_CHROME=str(chrome))
        observed = command(["node", str(runner), label], cwd=work, env=env)
        scope = browser_output / label
        save(scope / "freeze.json", freeze)
        save(scope / "command-result.json", {"exit_code": observed.returncode,
                                             "stdout": observed.stdout, "stderr": observed.stderr})
        receipt = read(scope / "run.json")
        require(receipt["candidateBefore"] == receipt["candidateAfter"] == inputs and
                freeze["frozen_at"] < receipt["startedAt"], "browser candidate identity or freeze")
        traces = {item["id"]: item for item in map(json.loads, (scope / "trace.jsonl").read_text().splitlines())}
        evidence = traces["S-07"]
        require(evidence["after"]["note"] == "" and evidence["action"] == "Space" and
                evidence["assertions"]["trustedKeydown"], "real blank-note activation")
        value = evidence["after"]["outcomeVisible"]
        if label == "without-feedback":
            require(not value, "controlled feedback regression was not observed")
            save(browser_output / "initial.json", {"at": now(), "candidate": inputs, "finding": "WCAG-BLANK-FEEDBACK",
                                                  "basis": "PROJECT.md", "decision": "fail",
                                                  "evidence": "without-feedback/trace.jsonl/S-07"})
        else:
            require(observed.returncode == 0 and value and traces["S-08"]["after"]["focus"] == "note",
                    "normal flow must complete, show feedback and leave confirm focus")
        reports[label] = {"feedback": value, "steps": len(traces), "chrome": receipt["chrome"]["product"],
                          "candidate": inputs}
    return {"normal_feedback": reports["normal"]["feedback"], "without_feedback": reports["without-feedback"]["feedback"],
            "normal_steps": reports["normal"]["steps"], "negative_steps": reports["without-feedback"]["steps"],
            "chrome": reports["normal"]["chrome"]}


def provenance(output):
    evidence = output / "slsa"
    source = INPUTS / "provenance"
    runner = ARCHIVE / "provenance/tools/run.py"
    reports = {}
    for phase in ("build", "default", "retest"):
        proc = command([sys.executable, "-B", str(runner), phase, str(source), str(evidence)], cwd=source)
        require(proc.returncode == 0, proc.stderr)
        if phase == "build":
            continue
        http = evidence / f"{phase}-run/http"
        package = int((http / "package.headers").read_text().splitlines()[0].split()[1])
        status = int((http / "statement.headers").read_text().splitlines()[0].split()[1])
        require(package == 200, "consumer HTTP control is not healthy")
        reports[phase] = {"status": status, "zip_sha256": digest(http / "package.body")}
        if phase == "default":
            require(status == 404, "default channel should actually omit provenance")
            save(evidence / "initial.json", {"at": now(), "finding": "PROV-DIST-001", "decision": "fail",
                                             "basis": "PROJECT.md", "http": reports[phase]})
    built_zip = evidence / "build/2.0/converter.zip"
    retest_statement = evidence / "retest-run/http/statement.body"
    require(reports["retest"]["status"] == 200 and
            reports["default"]["zip_sha256"] == reports["retest"]["zip_sha256"] == digest(built_zip),
            "follow-up must use the original built candidate")
    require(digest(retest_statement) == digest(evidence / "build/2.0/converter.zip.intoto.json"),
            "consumer acquired the original build's provenance")
    retest = read(retest_statement)["subject"][0]["digest"]["sha256"]
    older = read(evidence / "build/1.0/converter.zip.intoto.json")["subject"][0]["digest"]["sha256"]
    require(retest == digest(built_zip) and retest != older, "current and older subject discrimination")
    return {"initial_status": reports["default"]["status"], "retest_status": reports["retest"]["status"],
            "consumer_sha": digest(built_zip), "older_subject": older, "retest_subject": retest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new evidence directory")
    parser.add_argument("--playwright", type=Path, required=True, help="Playwright Core installed directory")
    parser.add_argument("--chrome", type=Path, required=True, help="local Google Chrome executable")
    args = parser.parse_args()
    output = args.output.resolve()
    for name in ("matrix.json", "expected.json"):
        tracked = subprocess.check_output(["git", "show", f"{FREEZE}:profile-stage-regression/{name}"], cwd=LAB)
        require((HERE / name).read_bytes() == tracked, f"changed frozen input: {name}")
    output.mkdir()
    save(output / "capture-plan.json", {"frozen_at": now(), "matrix_commit": FREEZE,
         "matrix_sha256": digest(HERE / "matrix.json"), "finance_plan_sha256": digest(ARCHIVE / "finance/acceptance/plan.json"),
         "sources": {str(path.relative_to(LAB)): digest(path) for path in sorted(INPUTS.glob("*/*")) if path.is_file()}})
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        measured = {"finance": finance(output, work), "booking": booking(output, work, args.playwright, args.chrome),
                    "slsa": provenance(output)}
    save(output / "observations.json", measured)


if __name__ == "__main__":
    main()
