"""Build one candidate, execute its interfaces, and generate eight independent packs."""

import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "project"
FUNCTIONS = {
    "F01": "Open the checklist and set its three states.",
    "F02": "Evaluate the specified decision across its eight Boolean inputs.",
    "F03": "Return from the result to the Review Desk entrance.",
}
PROFILES = {
    "gb-rusp": "gb-t-25000-51-2016",
    "iso-rusp": "iso-iec-25051-2014",
    "iso-measurement": "iso-iec-25023-2016",
    "iso-process": "iso-iec-ieee-29119-2-2021",
    "asvs-headers": "owasp-asvs-5-0",
    "wcag-keyboard": "wcag-2.2",
    "nasa-assurance": "nasa-std-8739-8b",
    "faa-assurance": "faa-ac-20-115d",
}
VECTOR_PLAN = [
    {"input": bits, "expected": "Ready" if bits == (1, 1, 0) else "Hold"}
    for bits in itertools.product((0, 1), repeat=3)
]
HTTP_PLAN = [("GET", "/"), ("GET", "/review"), ("GET", "/result?evidence=1&reviewed=1"),
             ("GET", "/unlisted"), ("POST", "/review")]


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def capture(client, path, method="GET"):
    try:
        response = urlopen(Request(client + path, method=method), timeout=8)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        return {
            "method": method, "path": path, "status": response.status,
            "headers": {name.lower(): response.headers[name] for name in
                        ("Content-Type", "X-Content-Type-Options", "Referrer-Policy")
                        if name in response.headers},
            "body": body.decode("utf-8"),
        }


def compile_package(out, work):
    binary = work / "decision"
    command = ["clang", "-O0", "-fprofile-instr-generate", "-fcoverage-mapping", "-fcoverage-mcdc",
               "project/adapter.c", "project/decision.c", "-o", str(binary)]
    subprocess.run(command, cwd=ROOT, check=True)
    release = out / "candidate.zip"
    with ZipFile(release, "x", compression=ZIP_DEFLATED) as archive:
        for source in sorted(PROJECT.iterdir()):
            archive.write(source, source.name)
        archive.write(binary, "decision")
    record = {
        "candidate_sha256": sha(release), "binary_sha256": sha(binary),
        "decision_source_sha256": sha(PROJECT / "decision.c"),
        "clang": subprocess.check_output(["clang", "--version"], text=True).splitlines()[0],
        "build_options": command[1:-4], "build_inputs": command[-4:-2],
        "build_tool": command[0], "os": platform.platform(),
        "python": platform.python_version(), "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    }
    write(out / "raw/build.json", record)
    return release, record


def run_candidate(release, work, out, args, package_sha):
    started_at = now()
    deploy = work / "deploy"
    deploy.mkdir()
    with ZipFile(release) as archive:
        archive.extractall(deploy)
    (deploy / "decision").chmod(0o755)
    coverage = work / "coverage"
    coverage.mkdir()
    environment = {**os.environ, "LLVM_PROFILE_FILE": str(coverage / "decision-%p.profraw")}
    with subprocess.Popen([sys.executable, "-B", str(deploy / "server.py"), "--port", "0"],
                          env=environment, stdout=subprocess.PIPE, text=True) as server:
        try:
            port = int(server.stdout.readline())
            base = f"http://127.0.0.1:{port}"
            observations = []
            for check in VECTOR_PLAN:
                query = urlencode(dict(zip(("evidence", "reviewed", "defect"), check["input"])))
                row = capture(base, "/result?" + query)
                outcome = re.search(r'<p id="outcome">(Ready|Hold)</p>', row["body"])
                observations.append({**check, "actual": outcome.group(1), "status": row["status"], "path": row["path"]})
            write(out / "raw/functional.json", {"candidate_sha256": package_sha, "rows": observations})
            exchanges = [capture(base, path, method) for method, path in HTTP_PLAN]
            write(out / "raw/http.json", {"candidate_sha256": package_sha, "exchanges": exchanges})
            subprocess.run(["node", str(ROOT / "browser.cjs"), str(args.playwright), str(args.chrome),
                            base, package_sha, str(out / "raw/browser.json")], check=True)
        finally:
            server.terminate()
    profile = out / "raw/decision.profdata"
    subprocess.run(["xcrun", "llvm-profdata", "merge", "-sparse", *map(str, sorted(coverage.glob("*.profraw"))),
                    "-o", str(profile)], check=True)
    result = subprocess.run(["xcrun", "llvm-cov", "show", str(deploy / "decision"), "-instr-profile", str(profile.resolve()),
                                                          "-show-mcdc", "project/decision.c"], cwd=ROOT, check=True, capture_output=True, text=True)
    (out / "raw/decision-mcdc.txt").write_text(result.stdout, encoding="utf-8")
    coverage_record = {
        "candidate_sha256": package_sha, "binary_sha256": sha(deploy / "decision"),
        "scope": "decision.c only; command-line adapter outside selected scope",
        "raw": "raw/decision-mcdc.txt", "profile": "raw/decision.profdata", "profile_sha256": sha(profile),
    }
    write(out / "raw/coverage.json", coverage_record)
    write(out / "raw/execution.json", {
        "started_at": started_at, "completed_at": now(), "candidate_sha256": package_sha,
        "plan_sha256": sha(out / "raw/plan.json"), "observer": "Review Desk laboratory harness",
        "sources": {"functional": sha(out / "raw/functional.json"), "http": sha(out / "raw/http.json"),
                    "browser": sha(out / "raw/browser.json"), "coverage": sha(out / "raw/decision-mcdc.txt")},
    })


def create_packs(out, build, frozen):
    digest = build["candidate_sha256"]
    functional = read(out / "raw/functional.json")["rows"]
    browser = read(out / "raw/browser.json")
    exact_cases = all(row["status"] == 200 and row["actual"] == row["expected"] for row in functional)
    functions = [
        {"id": "F01", "implemented": any(s["path"] == "/review" for s in browser["steps"]),
         "correct": any(s["checked"] == ["evidence", "reviewed", "defect"] for s in browser["steps"]),
         "evidence": "raw/browser.json#/steps"},
        {"id": "F02", "implemented": len(functional) == 8, "correct": exact_cases,
         "evidence": "raw/functional.json#/rows"},
        {"id": "F03", "implemented": browser["steps"][-1]["path"] == "/",
         "correct": browser["steps"][-1]["key"] == "Enter" and browser["steps"][-2]["focus"] == "return-home",
         "evidence": "raw/browser.json#/steps"},
    ]

    def pack(case, artifacts):
        directory = out / "packs" / case
        directory.mkdir(parents=True)
        write(directory / "deliverables.json", {
            "profile": PROFILES[case], "candidate_sha256": digest,
            "product": "candidate.zip", "artifacts": list(artifacts),
            "scope": "Selected profile objectives per the frozen project baseline", "release_authorization": None,
        })
        for name, content in artifacts.items():
            write(directory / name, {"candidate_sha256": digest, **content})


    observations = {"functional": "raw/functional.json", "browser": "raw/browser.json", "summary": functions}
    receipt = read(out / "raw/execution.json")
    described = [
        {"id": f"DT-{number:02}", "objective": "F02", "input": vector["input"],
         "boundary": "exact three Boolean values", "steps": "Open /result with the three approved input flags.",
         "expected_output": vector["expected"], "verdict": "HTTP 200 and exact outcome agree with design"}
        for number, vector in enumerate(VECTOR_PLAN, 1)
    ]
    described.append({"id": "UI-01", "objective": "F01,F03", "input": "keyboard and checklist controls",
                      "boundary": "three-page Chrome local workflow", "steps": frozen["browser_flow"],
                      "expected_output": "Ready, focus moves and returns to entrance",
                      "verdict": "planned pages and focus moves observable in the Chrome trace"})
    executed = [
        {"case_id": test["id"], "execution_time": receipt["completed_at"], "actor": receipt["observer"],
         "role": "automated execution", "expected": row["expected"], "actual": row["actual"],
         "evidence": f"raw/functional.json#/rows/{index}", "anomalies": [] if row["expected"] == row["actual"] else ["verdict"]}
        for index, (test, row) in enumerate(zip(described[:-1], functional, strict=True))
    ]
    executed.append({"case_id": "UI-01", "execution_time": receipt["completed_at"], "actor": receipt["observer"],
                     "role": "automated execution", "expected": "Ready and returns to entrance",
                     "actual": f'{next(item["outcome"] for item in browser["steps"] if item["outcome"])} and returned to {browser["steps"][-1]["path"]}',
                     "evidence": "raw/browser.json#/steps", "anomalies": []})
    pack("gb-rusp", {
        "product-user-index.json": {"product": "candidate.zip!PRODUCT.md", "user": "candidate.zip!USER.md",
                                    "claims": FUNCTIONS, "basis": "GB/T §§5 and 6, selected obligations"},
        "test-plan.json": {**frozen, "risks_and_controls": {
                               "wrong candidate identity": "Recompute the deployment ZIP digest",
                               "insufficient UI coverage": "Capture every path and focus transition",
                           }, "tools": {"clang": build["clang"], "Chrome": browser["version"], "Python": build["python"]},
                           "stages": {"prepare": "freeze before compiling", "execute": "run after packaging",
                                      "review": "recompute archived results after candidate server stops"},
                           "roles": {"prepare": "test planner", "execute": "lab harness", "review": "independent reviewer"},
                           "communication": "Share indexed test artifacts through the experiment review packet"},
        "test-description.json": {"vectors": VECTOR_PLAN, "cases": described,
                                  "procedure": {"prepare": "Unpack identified candidate and start localhost server",
                                                "run": "Run each Boolean combination and planned Chrome walkthrough",
                                                "record": "Capture responses, outcome and focus observations",
                                                "stop": "Stop localhost server after the last case",
                                                "restart": "Re-run with the same identified candidate after interrupted runs",
                                                "retest": "After correction repeat affected and related cases on the new candidate"}},
        "test-results.json": {**observations, "execution": executed,
                              "execution_receipt": "raw/execution.json", "anomalies": [],
                              "human_executor_name": None, "scope_limit": "Automated lab identity; no human tester attestation"},
    })
    pack("iso-rusp", {
        "offered-scope.json": {"claims": FUNCTIONS, "product": "candidate.zip!PRODUCT.md",
                               "guide": "candidate.zip!USER.md", "basis": "ISO/IEC 25051 public test-document categories"},
        "plan.json": frozen,
        "description.json": {"vectors": VECTOR_PLAN, "expected_browser_flow": frozen["browser_flow"]},
        "results.json": observations,
    })
    base = len(functions)
    pack("iso-measurement", {
        "quality-measures.json": {
            "functions": functions, "denominator": base, "threshold_source": "BASELINE.md project decision",
            "threshold": 1.0, "measures": {
                "FCp-1-G": 1 - sum(not item["implemented"] for item in functions) / base,
                "FCr-1-G": 1 - sum(not item["correct"] for item in functions) / base,
            },
        },
    })
    pack("iso-process", {
        "strategy.json": {**frozen, "resources": ["local HTTP", "Chrome", "Apple Silicon macOS"],
                          "methods": ["decision table", "actual keyboard walkthrough"],
                          "test_data": "raw/plan.json#/vectors", "archives": ["raw/functional.json", "raw/browser.json"]},
        "monitoring.json": {"planned": 8, "executed": len(functional),
                            "passed": sum(row["actual"] == row["expected"] for row in functional),
                            "sources": ["raw/functional.json", "raw/browser.json", "raw/execution.json"]},
        "completion.json": {"reported_at": now(), "exit_criteria": frozen["exit_criteria"],
                            "unresolved_blockers": [], "artifacts": ["raw/functional.json", "raw/browser.json"],
                            "observations": observations, "test_summary": "Scoped laboratory execution complete",
                            "communication": "Experiment review packet", "environment_state": "Server stopped"},
    })
    exchanges = read(out / "raw/http.json")["exchanges"]
    asvs = []
    for control, header, value in (
        ("v5.0.0-3.4.4", "x-content-type-options", "nosniff"),
        ("v5.0.0-3.4.5", "referrer-policy", "no-referrer"),
    ):
        failures = [index for index, row in enumerate(exchanges) if row["headers"].get(header) != value]
        asvs.append({
            "id": control, "assert": f"{header}: {value}",
            "applicability": "The candidate uses HTML over HTTP with normal and error responses",
            "method": "Inspect scheduled GET/POST responses and the handler's shared header configuration",
            "status": "fail" if failures else "pass",
            "scope": "five local HTTP observations plus the reviewed server handler",
            "evidence": ["raw/http.json#/exchanges", "candidate.zip!server.py#end_headers"],
            "defects": [{"exchange_index": index} for index in failures],
            "retest": {"status": "pending" if failures else "not_required",
                       "reason": "Recheck after fixing the header" if failures else "No finding in the scoped check"},
        })
    pack("asvs-headers", {
        "requirement-matrix.json": {"version": "5.0.0", "scope": "local HTTP route and error-response sample",
                                    "rows": asvs, "evidence": "raw/http.json",
                                    "configuration": "candidate.zip!server.py#end_headers"},
    })
    pack("wcag-keyboard", {
        "page-state-inventory.json": {"pages": ["/", "/review", "/result"],
                                     "controls": ["open-review", "evidence", "reviewed", "defect", "evaluate", "return-home", "redo-review"],
                                     "criteria": ["2.1.1", "2.1.2"], "trace": "raw/browser.json"},
    })
    by_bits = {tuple(row["input"]): row["actual"] for row in functional}
    witnesses = []
    for bit, name in enumerate(("evidence", "reviewed", "open_defect")):
        other = [1, 1, 0]
        other[bit] ^= 1
        witnesses.append({"condition": name, "true_vector": [1, 1, 0],
                          "other_vector": other, "true_result": by_bits[(1, 1, 0)],
                          "other_result": by_bits[tuple(other)]})
    pack("nasa-assurance", {
        "decision-witnesses.json": {"decision": "decision.c#ready", "conditions": witnesses,
                                    "compiler_report": "raw/decision-mcdc.txt", "truth_table": "raw/functional.json"},
        "hazard-assurance-index.json": {
            "basis": "NASA-STD-8739.8B §4.2 and Table 1 SWE-205/SWE-219",
            "training_hazard_example": "A work item is incorrectly marked Ready before review",
            "example_control": "decision.c#ready", "formal_safety_critical_classification": None,
            "accepted_safety_baseline": None, "evidence": ["raw/coverage.json", "raw/decision-mcdc.txt",
                                                          "raw/functional.json"],
        },
    })
    pack("faa-assurance", {
        "certification-evidence-index.json": {
            "basis": "FAA AC 20-115D §§1,2,6,8", "actual_use": "local ground training",
            "airborne_certification_basis": None, "assigned_software_level": None, "accepted_psac": None,
            "licensed_objective_matrix": None, "verification_example": "bounded-check.json",
            "requested_supplement_review": "DO-333, suitability demonstration only",
        },
        "bounded-check.json": {
            "domain": "all 2^3 Boolean states of the training function",
            "property": "Ready implies complete evidence, independent review and no blocking defect",
            "rows_checked": len(functional),
            "counterexamples": [row["input"] for row in functional if row["actual"] == "Ready" and row["input"] != [1, 1, 0]],
            "raw": "raw/functional.json", "qualification_or_authority_acceptance": None,
        },
    })


def record_suite_index(out, build):
    write(out / "manifest.json", {
        "candidate_path": "candidate.zip", "candidate_sha256": build["candidate_sha256"],
        "packs": {profile: f"packs/{case}/deliverables.json" for case, profile in PROFILES.items()},
        "shared_evidence": sorted(str(file.relative_to(out)) for file in (out / "raw").iterdir()),
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("playwright", type=Path)
    parser.add_argument("chrome", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        parser.error("output must be empty")
    (args.output / "raw").mkdir()
    frozen = {"frozen_at": now(), "scope": list(FUNCTIONS), "vectors": VECTOR_PLAN,
              "environment": "Apple Silicon macOS; loopback HTTP; Chrome",
              "browser_flow": [
                  {"page": "/", "action": "Tab to Open checklist, activate it, repeat focus navigation"},
                  {"page": "/review", "action": "Reach all states by Tab, toggle evidence and review, toggle defect on/off, submit"},
                  {"page": "/result", "action": "Observe Ready, move between both links, revisit the checklist, submit its default Hold case, then return to the entrance"},
              ],
              "exit_criteria": ["8 functional vectors pass", "3 page workflow completes by keyboard",
                                "0 unresolved mandatory findings"]}
    write(args.output / "raw/plan.json", frozen)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        release, build = compile_package(args.output, work)
        run_candidate(release, work, args.output, args, build["candidate_sha256"])
    create_packs(args.output, build, frozen)
    record_suite_index(args.output, build)
    print(f"Generated eight packs for candidate {build['candidate_sha256']}.")


if __name__ == "__main__":
    main()
