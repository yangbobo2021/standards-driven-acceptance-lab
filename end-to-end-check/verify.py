"""Cross-check the archived end-to-end decisions against original observations."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "experiment"))
from recheck import expected


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_assessment(path, profile, decision):
    row = read(path)
    check(row["decision"] == decision and row.get("release_authorization") is None, path)
    if profile is not None:
        check(row["profile"] == profile and row["release_eligibility"] ==
              ("eligible" if decision == "pass" else "blocked"), path)
    for item in row.get("checks", row.get("requirement_checks", [])):
        if item["status"] == "pass":
            reasoning = item["evidence_sufficiency"]
            check(reasoning["status"] == "sufficient" and not reasoning["gaps"] and
                  reasoning["reasoning"] and item["evidence"], (path, item))
    return row


def verify_accessibility(root, project):
    raw = root / "raw"
    plan = root / "review/deliverables.md"
    data = read(raw / "observations.json")
    check((raw / "pre-execution-plan.sha256").read_text(encoding="utf-8").split()[0] == sha(plan), "WCAG plan")
    candidate = data["candidate"]
    hashes = {name: sha(project / name) for name in ("PROJECT.md", "apply.html", "confirm.html")}
    check(candidate["fileIdentityStable"] and candidate["beforeSha256"] == candidate["afterSha256"] ==
          candidate["plannedSha256"] == hashes, "WCAG tested bytes")
    scenarios = {case["name"]: case for case in data["cases"]}
    check(set(scenarios) == {"filled", "blank", "link_exit"}, scenarios.keys())
    for name, case in scenarios.items():
        check(not case["pageErrors"] and all(row["matches"] for row in case["assertions"]), name)
        for document in case["documentResponses"]:
            path = urlsplit(document["url"]).path.split("/")[-1]
            check(document["status"] == 200 and document["sha256"] == hashes[path], (name, path))
        check(all(not urlsplit(step["after"]["url"]).query for step in case["steps"]), name)
    for name, entered in (("filled", "Desk7"), ("blank", "")):
        close = scenarios[name]["steps"][-1]["after"]
        check(close["noteValue"] == entered and close["result"]["visible"] and
              close["result"]["text"] == "Reservation confirmed", name)
    states = scenarios["filled"]["steps"]
    for control in ("note", "confirm"):
        check(any(step["before"]["focus"]["id"] == control and step["after"]["focus"]["id"] != control
                  for step in states if step["key"] in {"Tab", "Shift+Tab"}), (control, "focus exit"))
    exit_step = scenarios["link_exit"]["steps"][-1]
    check(exit_step["before"]["focus"]["id"] == "next" and exit_step["after"]["focus"]["id"] != "next",
          "link focus exit")
    assessment = verify_assessment(root / "review/assessment.json", "wcag-2.2-keyboard", "pass")
    check(len(assessment["checks"]) >= 2, "two scoped accessibility criteria")
    return sum(len(case["steps"]) for case in scenarios.values())


def verify_provenance(root, project):
    evidence = root / "evidence"
    plan = root / "review/deliverables.md"
    freeze = read(root / "review/plan-freeze.json")
    build = read(evidence / "build/receipt.json")
    check(sha(plan) == freeze["sha256"] == build["plan_sha256"] and
          datetime.fromisoformat(freeze["frozen_at"]) < datetime.fromisoformat(build["started_at"]),
          "SLSA freeze before build")
    inputs = {name: sha(project / name) for name in ("PROJECT.md", "build.py", "publish.py")}
    check(build["input_sha256_before"] == build["input_sha256_after"] == inputs, "SLSA source identity")
    zip_name = "converter.zip"
    statement_name = f"{zip_name}.intoto.json"
    artifacts = evidence / "build/artifacts/2.0"
    digest = sha(artifacts / zip_name)
    check(digest == build["outputs"][f"2.0/{zip_name}"]["sha256"], "built ZIP")
    statement = read(artifacts / statement_name)
    check(statement["subject"][0]["digest"]["sha256"] == digest, "built statement subject")
    for stage, expected_status in (("initial", 404), ("repaired", 200)):
        stage_root = evidence / stage
        response = {urlsplit(record["url"]).path: record
                    for record in read(stage_root / "http.json")["responses"]}
        check(response["/"]["status"] == response[f"/{zip_name}"]["status"] == 200 and
              response[f"/{statement_name}"]["status"] == expected_status, stage)
        for record in response.values():
            check(sha(stage_root / record["body"]) == record["body_sha256"], record["url"])
        publish = read(stage_root / "publish.json")
        check(publish["build_run_id"] == build["run_id"] and
              sha(stage_root / "consumer" / zip_name) == digest, (stage, "same ZIP"))
        if stage == "initial":
            check(statement_name not in publish["channel_files"], "initial complete directory")
        else:
            check(sha(stage_root / "consumer" / statement_name) == sha(artifacts / statement_name) and
                  publish["initial_assessment_sha256"] == sha(root / "review/assessment-initial.json"),
                  "republished declaration and original decision retained")
    verify_assessment(root / "review/assessment-initial.json", "slsa-1.2-build-l1", "fail")
    verify_assessment(root / "review/assessment.json", "slsa-1.2-build-l1", "pass")
    return digest


def verify_finance_round(acceptance, project):
    baseline = read(acceptance / "baseline.json")
    plan = read(acceptance / "plan.json")
    submission = read(acceptance / "submission.json")
    results = read(acceptance / "results.json")
    check(baseline["profile"] == "jrt-0364-2026" and
          {req["id"] for req in baseline["requirements"]} == {"REQ-01", "REQ-02", "REQ-03"}, "JR/T scope")
    check(sha(acceptance / "baseline.json") == submission["baseline_sha256"] and
          sha(acceptance / "plan.json") == submission["plan_sha256"], "JR/T frozen version")
    artifact = submission["candidate"]["artifacts"][0]
    candidate = acceptance / artifact["path"]
    check(sha(candidate) == artifact["sha256"] == sha(project / "compare.py"), "JR/T candidate")
    accepted = 0
    vulnerable = []
    for case, result in zip(plan["checks"], results["checks"], strict=True):
        check(case["id"] == result["id"] and result["status"] == "passed", case["id"])
        args = case["operation"]["argv"][3:]
        code, outcome = expected(args) if len(args) == 2 else (2, {"error": "INVALID_AMOUNT"})
        replay = subprocess.run([sys.executable, "-B", str(candidate), *args], capture_output=True, text=True)
        check((replay.returncode, json.loads(replay.stdout), replay.stderr) == (code, outcome, ""), case["id"])
        originals = {}
        for item in result["evidence"]:
            raw = acceptance / item["path"]
            check(sha(raw) == item["sha256"] and item["locator"], item)
            originals[raw.name] = raw
        receipt = read(originals["receipt.json"])
        check(receipt["check_id"] == case["id"] and receipt["inputs"] == args and
              receipt["candidate_sha256_before"] == receipt["candidate_sha256_after"] == sha(candidate) and
              receipt["baseline_sha256"] == submission["baseline_sha256"] and
              receipt["plan_sha256"] == submission["plan_sha256"] and
              datetime.fromisoformat(plan["freeze"]["at"]) < datetime.fromisoformat(receipt["started_at"]),
              (case["id"], "receipt identity and timing"))
        check(receipt["returncode"] == code and
              json.loads(originals["stdout.raw"].read_text(encoding="utf-8")) == outcome and
              originals["stderr.raw"].read_bytes() == b"", (case["id"], "observed outcome"))
        if code == 0 and (abs(float(args[0]) - float(args[1])) > 0.10) != outcome["manual_review"]:
            vulnerable.append(case["id"])
        accepted += 1
    check(results["summary"] == {"planned": accepted, "executed": accepted, "passed": accepted}, "JR/T counts")
    return accepted, vulnerable


def verify_finance(root, project):
    count_initial, vulnerable_initial = verify_finance_round(root / "round-1/acceptance", project)
    count_final, vulnerable_final = verify_finance_round(root / "acceptance", project)
    check(count_initial == 88 and not vulnerable_initial and count_final == 92, "JR/T two-stage scope")
    check(set(vulnerable_final) == {"FLOAT-P10", "FLOAT-N10", "FLOAT-LARGE-P10", "FLOAT-LARGE-N10"},
          (vulnerable_final, "JR/T intentionally distinguishing evidence"))
    initial = verify_assessment(root / "round-1/acceptance/review/decision.json", "jrt-0364-2026",
                                "insufficient_evidence")
    final_plan = read(root / "acceptance/plan.json")
    check(datetime.fromisoformat(initial["at"]) < datetime.fromisoformat(final_plan["freeze"]["at"]) and
          any(row["kind"] == "insufficient_evidence" and "浮点" in row["observed"]
              for row in initial["findings"]), "original JR/T coverage gap retained")
    decision = verify_assessment(root / "acceptance/review/decision.json", "jrt-0364-2026", "pass")
    check({item["requirement"].split("（", 1)[0] for item in decision["requirement_checks"]} ==
          {"REQ-01", "REQ-02", "REQ-03"}, "JR/T check coverage")
    return f"{count_initial} initially plus {count_final} on repass; four discriminating checks"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--outputs", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()
    controls = {
        "finance": verify_finance,
        "accessibility": verify_accessibility,
        "provenance": verify_provenance,
    }
    for name, verify in controls.items():
        root = args.outputs / name
        result = verify(root, ROOT / "inputs" / name)
        summary = read(root / "run-summary.json")
        check(summary["decision"] == "pass" and summary["release_authorization"] is None, name)
        print(f"{name}: original evidence rechecked ({result})")


if __name__ == "__main__":
    main()
