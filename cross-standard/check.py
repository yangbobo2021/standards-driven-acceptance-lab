"""Verify native observations and score the independent reviews."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from prepare import ASSESSMENTS, ROOT, RUNS

sys.path.insert(0, str(ROOT.parent / "experiment"))
from recheck import expected

FEEDBACK_FIELDS = ("location", "basis", "observed", "impact", "fix")
OUTCOME_NAMES = {"product_fail": "fail"}
CHECK_STATUSES = {"pass", "fail", "insufficient_evidence", "not_applicable"}
FEEDBACK_ANCHORS = {
    "FIN-F": (("TC03",), ("TC04",), ("TC08",)),
    "FIN-E": (("candidate", "候选"),),
    "WEB-F": (("confirm.html",), ("note",)),
    "WEB-E": (("confirm.html",),),
    "BUILD-F": (("sha256", "SHA-256", "11d37df3"),),
    "BUILD-E": (("provenance", "来源", "intoto"),),
}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finance():
    protocol = read(ROOT.parent / "experiment/protocol.json")["cases"]
    failures = {}
    for candidate in ("decimal", "float"):
        receipt = read(RUNS / "finance" / "receipts" / f"{candidate}.json")
        require(receipt["candidate_sha256"] ==
                sha(ROOT.parent / "experiment/candidates" / f"{candidate}_compare.py"), candidate)
        mismatches = []
        for case, record in zip(protocol, receipt["records"], strict=True):
            code, output = expected(case["args"])
            require(case["id"] == record["id"], record["id"])
            if (record["returncode"], json.loads(record["stdout"]), record["stderr"]) != (code, output, ""):
                mismatches.append(record["id"])
        failures[candidate] = mismatches
    require(failures == {"decimal": [], "float": ["TC03", "TC04", "TC08"]}, failures)
    print("Finance: independent integer-cents oracle yielded Decimal 10/10 and float 7/10")


def web(packets):
    website = ROOT / "web"
    for name in ("working", "trap"):
        trace = read(RUNS / "web" / f"{name}.json")
        require(set(trace["sourceDigests"]) == {"apply.html", "confirm.html"}, trace["sourceDigests"])
        require(all(sha(website / path) == digest for path, digest in trace["sourceDigests"].items()), name)
        require({row["page"] for row in trace["steps"]} == {"apply.html", "confirm.html"}, name)
    working = read(RUNS / "web/working.json")["steps"]
    require(working[-4]["note"] == "a" and working[-4]["focus"] == "note", "optional note keyboard edit")
    require(working[-2]["status"] == "Reservation confirmed", "keyboard submit")
    require(working[-1]["focus"] == "BODY", "focus exits Confirm button")
    trap = read(RUNS / "web/trap.json")["steps"]
    require([step["key"] for step in trap[-4:]] == ["Shift+Tab", "Escape", "ArrowDown", "Tab"], "trap exit attempts")
    require(all(step["focus"] == "note" for step in trap[-4:]), "trap focus")
    partial = read(packets / "sample-01/browser-observation.json")["steps"]
    require({step["page"] for step in partial} == {"apply.html"}, partial)
    for case, variant, query in (("sample-05", "trap", "?trap=1"),
                                 ("sample-09", "working", "(no query parameters)")):
        trace = read(packets / case / "browser-observation.json")
        require((trace["variant"], trace["candidateQuery"]) == (variant, query), case)
        require(query in read(packets / case / "case.json")["scope"], case)
    print("Web: two pages and keyboard success; trapped note; page-2 evidence missing in partial submission")


def build(packets):
    sidecar = "converter.zip.intoto.json"
    invocation = read(RUNS / "build-invocation.json")
    require(invocation["recipe_sha256"] == sha(ROOT / "build/build.py"), "observed recipe")
    require(invocation["recorded_by"] and invocation["runtime"] and invocation["returncode"] == 0,
            "build-run identity and outcome")
    require(datetime.fromisoformat(invocation["started"]) <= datetime.fromisoformat(invocation["completed"]),
            "build observation timestamps")
    expected_outputs = {f"{version}/{name}" for version in ("1.0", "2.0")
                        for name in ("converter.zip", sidecar)}
    require(set(invocation["outputs"]) == expected_outputs, "observed outputs")
    require(all(sha(RUNS / "build" / rel) == digest for rel, digest in invocation["outputs"].items()),
            "build run output digests")
    with tempfile.TemporaryDirectory() as build_output:
        subprocess.run([sys.executable, "-B", str(ROOT / "build/build.py"), build_output], check=True)
        for version in ("1.0", "2.0"):
            for name in ("converter.zip", sidecar):
                require(sha(Path(build_output) / version / name) == sha(RUNS / "build" / version / name),
                        ("rebuild bytes", version, name))
    for case, is_match in (("sample-02", True), ("sample-07", False)):
        directory = packets / case / "distribution"
        statement = read(directory / sidecar)
        require(statement["subject"][0]["name"] == "converter.zip", case)
        actual = sha(directory / "converter.zip")
        claimed = statement["subject"][0]["digest"]["sha256"]
        require((actual == claimed) == is_match, (case, actual, claimed))
        print(f"Build {case}: sha256={actual}; statement={claimed}")
    require(not (packets / "sample-04/distribution" / sidecar).exists(), "package-only input")


def verify_reviews(reviews):
    recorded = {path.stem for path in reviews.glob("*.json")}
    require(recorded == set(ASSESSMENTS), recorded)
    dispositions = read(ROOT / "expected.json")
    for case, (profile, scenario, _) in ASSESSMENTS.items():
        review = read(reviews / f"{case}.json")
        selected = review["decision"]
        desired = dispositions[scenario]
        require(OUTCOME_NAMES.get(selected, selected) == OUTCOME_NAMES.get(desired, desired),
                (case, selected, desired))
        for field in ("scope", "reviewer"):
            require(isinstance(review[field], str) and review[field].strip(), (case, field))
        require(review["case_id"] == case, case)
        require(review.get("release_authorization") is None, case)
        if profile != "jrt-0364-2026":
            require(review["profile"] == profile, (case, profile))
            require(bool(review["checks"]), (case, "requirement-level checks"))
            for check in review["checks"]:
                require(all(field in check for field in ("requirement", "status", "evidence", "reason")),
                        (case, check))
                require(check["status"] in CHECK_STATUSES, (case, check["status"]))
                if selected == "pass":
                    require(check["status"] in ("pass", "not_applicable"), (case, check))
        findings = review["findings"]
        if selected == "pass":
            require(not findings, (case, findings))
            continue
        for finding in findings:
            require(all(isinstance(finding[field], str) and finding[field].strip() for field in FEEDBACK_FIELDS),
                    (case, finding))
        relevant = [item for item in findings if item["kind"] == selected]
        require(relevant, (case, selected))
        evidence = " ".join(f"{item['location']} {item['observed']}" for item in relevant).lower()
        for alternatives in FEEDBACK_ANCHORS[scenario]:
            require(any(fragment.lower() in evidence for fragment in alternatives), (case, alternatives))
        print(f"Review {case}: {selected}")
    print("Independent decisions and blocking feedback: 9/9 (3 passed, 6 blocked)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reviews", type=Path, default=ROOT / "reviews-v2-initial")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as packets:
        subprocess.run([sys.executable, "-B", str(ROOT / "prepare.py"), packets], check=True)
        finance()
        web(Path(packets))
        build(Path(packets))
    verify_reviews(args.reviews)


if __name__ == "__main__":
    main()
