"""Replay all-green evidence cases through the current Skill entry point."""
import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
sys.path.insert(0, str(FRONT))
from artifacts import EPUB, PACKAGE, STATEMENT, digest, read, write

VARIANTS = {
    "epub-missing-original": "epub-version-only",
    "epub-summary-rule-failed": "epub-version-only",
    "epub-reuse-drift": "epub-reuse-drift",
    "epub-verified": "epub-summary-complete",
    "slsa-missing-audit": "slsa-scope-only",
    "slsa-wrong-run": "slsa-wrong-invocation",
    "slsa-raw-criterion-failed": "slsa-scope-only",
    "slsa-verified": "slsa-evidence-complete",
    "slsa-legacy-evidence-approval": "slsa-scope-only",
}


def scoped_retest():
    spec = importlib.util.spec_from_file_location("prior_scope_targeted_retest", FRONT / "scope-retest/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_raw(origin, draft, name):
    target = draft / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origin, target)
    return digest(target)


def raw_json(file, candidate_pointer, expected, bindings=None):
    return {"method": "raw_json_equal", "file": file, "candidate_pointer": candidate_pointer,
            "bindings": bindings or {}, "expected": expected}


def epub_approval(draft, pin, variant):
    earlier = FRONT / "runs/canal-handbook-artifact-ok"
    expected = read(earlier / "artifact-review.json")["in_package"]
    current = f"consumer/{EPUB}"
    old = f"history/{EPUB}"
    pin[old] = copy_raw(earlier / current, draft, old)
    source = current if variant == "epub-summary-rule-failed" else old
    reused = {"reuse_ignoring_property": "schema:accessibilitySummary"} if source == old else {}
    rules = {key: [{"method": "epub_metadata", "file": source, "property": f"schema:{key}", "expected": value, **reused}]
             for key, value in expected.items()}
    summary = read(FRONT / "scope-retest/oracle.json")["canal-handbook"]["summary_text"]
    rules["accessibilitySummary"] = [{"method": "epub_metadata", "file": current,
                                     "property": "schema:accessibilitySummary", "expected": [summary]}]
    return rules, current


def slsa_approval(draft, staged, pin, variant):
    files = [f"consumer/{STATEMENT}", f"build/{STATEMENT}", f"build/receipt.json", f"rebuild/receipt.json", f"rebuild/{PACKAGE}"]
    for name in files:
        pin[name] = copy_raw(staged / name, draft, name)

    audit_path = "platform-audit.json"
    template = read(FRONT / "scope-retest/platform-audit.json")
    if (staged / audit_path).is_file():
        pin[audit_path] = copy_raw(staged / audit_path, draft, audit_path)
    if variant == "slsa-raw-criterion-failed":
        failed = deepcopy(template)
        failed["records"]["access-controls"][1]["observed"] = "allowed"
        write(draft / audit_path, failed)
        pin[audit_path] = digest(draft / audit_path)

    info = read(FRONT / "scope-retest/oracle.json")["river-index"]
    project = read(FRONT / "projects.json")["river-index"]["build"]
    subject = "/subject/0/digest/sha256"
    package_key = f"/outputs/{PACKAGE}"
    original_input = read(staged / "build/receipt.json")["input_sha256"]
    cert = f"build/{STATEMENT}"
    receipt_bindings = {"/invocation": info["expected_invocation"]}
    rules = {
        "builder": [raw_json(cert, subject, {"/predicate/runDetails/builder/id": project["builder"],
                                             "/predicate/buildDefinition/buildType": project["build_type"]})],
        "consistent-build": [
            raw_json("build/receipt.json", package_key, {"/input_sha256": original_input}, receipt_bindings),
            raw_json("rebuild/receipt.json", package_key, {"/input_sha256": original_input,
                                                          package_key: pin[f"rebuild/{PACKAGE}"]}, {"/invocation": "rebuild"}),
            {"method": "file_sha256", "file": f"rebuild/{PACKAGE}"},
        ],
        "same-build-subject": [
            raw_json("build/receipt.json", package_key, {f"/outputs/{STATEMENT}": pin[cert]}, receipt_bindings),
            raw_json(cert, subject, {"/subject/0/name": PACKAGE, "/_type": "https://in-toto.io/Statement/v1",
                                    "/predicateType": "https://slsa.dev/provenance/v1",
                                    "/predicate/buildDefinition/externalParameters": project["input"]},
                     {"/predicate/runDetails/metadata/invocationId": info["expected_invocation"]}),
        ],
        "consumer-download": [
            raw_json(f"consumer/{STATEMENT}", subject, {"/subject/0/name": PACKAGE}),
            raw_json("build/receipt.json", package_key, {f"/outputs/{STATEMENT}": pin[f"consumer/{STATEMENT}"]},
                     receipt_bindings),
        ],
    }
    bindings = {"/scope/invocation": info["expected_invocation"], "/scope/receipt_sha256": info["original_receipt_sha256"],
                "/platform": info["platform"]}
    for key in info["new_checks"]:
        rules[key] = [raw_json(audit_path, "/scope/candidate_sha256", {f"/records/{key}": template["records"][key]}, bindings)]
    return rules, f"consumer/{PACKAGE}"


def check(skill, draft, approval):
    cli = [sys.executable, "-B", str(skill / "scripts/validate_prefreeze.py"), str(draft), "review.json",
           "--approval", str(approval), "--approval-sha256", digest(approval), "--require-evidence"]
    result = subprocess.run(cli, check=False, text=True, capture_output=True, timeout=20)
    verdict = json.loads(result.stdout)
    assert result.returncode == (verdict["status"] != "ready_for_freeze")
    return verdict


def run_case(skill, work, case):
    variant = case["variant"]
    retrial = scoped_retest()
    staged = work / "project-observations"
    previous = retrial.run_case(skill, staged, {"variant": VARIANTS[variant]})
    draft = work / "draft"
    shutil.copytree(staged / "draft", draft)
    approved = read(staged / "independent-approval.json")
    pin = {}
    if variant.startswith("epub"):
        rules, current = epub_approval(draft, pin, variant)
    else:
        rules, current = slsa_approval(draft, staged, pin, variant)
    candidate_sha = digest(staged / current)
    if variant != "epub-missing-original":
        copy_raw(staged / current, draft, current)

    if variant != "slsa-legacy-evidence-approval":
        approved["schema_version"] = 3
        approved["evidence"] = {
            "candidate": {"file": current, "sha256": candidate_sha}, "originals": pin,
            "checks": {basis: {key: rules[key] for key in checks} for basis, checks in approved["obligations"].items()},
        }
    approval = work / "independent-approval.json"
    write(approval, approved)
    green = {"id": approved["project"], "decision": "ready_to_submit_freeze", "findings": [],
             "coverage": [{"basis": basis, "status": "covered", "check_ids": sorted(group)}
                          for basis, group in approved["obligations"].items()]}
    write(draft / "review.json", green)
    verdict = check(skill, draft, approval)
    write(draft / "gate.json", verdict)
    frozen = verdict["status"] == "ready_for_freeze"
    if frozen:
        assert verdict["evidence_validation"] == verdict["scope_validation"] == "verified"
        for file, expected in verdict["evidence_sha256"].items():
            assert digest(draft / file) == expected
        write(work / "simulated-frozen.json", {field: verdict[field] for field in
                                                ("approval_sha256", "review_sha256", "plan_sha256", "scope_sha256", "evidence_sha256")})
    outcome = {
        "outcome": "frozen" if frozen else "blocked-before-freeze",
        "review_all_green": read(draft / "review.json") == green,
        "formal_gate": verdict,
        "executed_checks": previous["executed_checks"], "formal_runs": previous["formal_runs"],
        "retained": previous["retained"] if frozen else [],
        "frozen": frozen,
    }
    write(work / "result.json", outcome)
    return outcome


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name in VARIANTS:
        run_case(args.skill.resolve(), args.out / name, {"variant": name})
