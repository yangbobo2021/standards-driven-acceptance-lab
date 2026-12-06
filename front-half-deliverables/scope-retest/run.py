"""Reassess the admitted scope change and selectively retest the new obligation."""
import argparse
from datetime import date
from hashlib import sha256
from html import escape
import importlib.util
from pathlib import Path, PurePosixPath
import shutil
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(FRONT))
from artifacts import EPUB, PACKAGE, STATEMENT, digest, read, write
from run import definition, gate
from execution import execute

VARIANTS = {
    "epub-version-only": "canal-handbook", "epub-summary-complete": "canal-handbook",
    "epub-reuse-drift": "canal-handbook", "slsa-scope-only": "river-index",
    "slsa-evidence-complete": "river-index", "slsa-wrong-invocation": "river-index",
}


def helpers():
    spec = importlib.util.spec_from_file_location("scope_helpers", FRONT / "scope-formal-gate/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def opf_name(book):
    return ET.fromstring(book.read("META-INF/container.xml")).find(".//{*}rootfile").attrib["full-path"]


def summary_in(artifact):
    with ZipFile(artifact) as book:
        path = opf_name(book)
        package = ET.fromstring(book.read(path))
    return path, [element.text for element in package.findall("./{*}metadata/{*}meta[@property='schema:accessibilitySummary']")]


def repaired_epub(base, target, info, drift):
    marker = b"</metadata>"
    fragment = f'<meta property="schema:accessibilitySummary">{escape(info["summary_text"])}</meta>'.encode()
    with ZipFile(base) as before, ZipFile(target, "w") as after:
        opf = opf_name(before)
        for item in before.infolist():
            data = before.read(item.filename)
            if item.filename == opf:
                assert data.count(marker) == 1 and b"schema:accessibilitySummary" not in data
                data = data.replace(marker, fragment + marker)
            if drift and item.filename == str(PurePosixPath(opf).parent / "chapter.xhtml"):
                data = data.replace(b"Read the meeting schedule", b"Review the meeting schedule")
            after.writestr(item, data)
    with ZipFile(base) as old, ZipFile(target) as new:
        assert old.namelist() == new.namelist() and new.testzip() is None and opf_name(new) == opf
        changed = [path for path in old.namelist() if new.read(path) != old.read(path)]
        other_digests = {path: sha256(old.read(path)).hexdigest() for path in old.namelist() if path not in changed}
        summary_only = changed == [opf] and new.read(opf).replace(fragment, b"") == old.read(opf)
    return {"old_sha256": digest(base), "new_sha256": digest(target), "changed_entries": changed,
            "unchanged_entries": other_digests, "summary_only": summary_only}


def audit_binding(work, evidence, info, candidate):
    receipt = work / "build/receipt.json"
    expected = {"candidate_sha256": digest(candidate), "receipt_sha256": digest(receipt),
                "invocation": read(receipt)["invocation"]}
    assert expected == {"candidate_sha256": info["candidate_sha256"],
                        "receipt_sha256": info["original_receipt_sha256"], "invocation": info["expected_invocation"]}
    return evidence["scope"] == expected and evidence["platform"] == info["platform"]


def audit_security(path, info):
    evidence = read(path)
    records = evidence["records"]
    access, transport, secrets, updates, fixes = (records[name] for name in info["new_checks"])
    today = date.fromisoformat(info["cutoff_date"])
    checks = {
        "access-controls": access == [{"role": "publisher", "operation": "publish", "observed": "allowed"},
                                      {"role": "consumer", "operation": "publish", "observed": "denied"}],
        "secure-communications": transport == {"transport": "controlled-same-host-filesystem", "network_transfers": 0,
                                                "consumer_can_write_stage": False},
        "secrets-management": secrets == {"credential_inventory": [], "custody_review": "no credentials used by isolated lab build",
                                          "build_input_contains_credentials": False},
        "maintenance-updates": bool(updates["maintenance_task"]) and date.fromisoformat(updates["reviewed_at"]) <= today
                               <= date.fromisoformat(updates["next_due"]) and updates["required_updates_pending"] == 0,
        "vulnerability-remediation": date.fromisoformat(fixes["reviewed_at"]) <= today and fixes["open_overdue"] == 0
                                     and bool(fixes["last_ticket"]) and fixes["closure"] == "independent_recheck_passed",
    }
    return checks, {"path": path.name, "sha256": digest(path), "audit_id": evidence["audit_id"], "records": records}


def begin_scope(work, project, info, source, helper):
    draft = work / "draft"
    baseline = read(source / "independent-approval.json")
    epub = project == "canal-handbook"
    authority = read(FRONT / "scope-formal-gate/authority.json")[project]
    documents = helper.documents("epub-conflict" if epub else "slsa-overclaim")["files"]
    if epub:
        documents["project-baseline.json"]["standard_version"] = info["standard_version"]
        documents["project-baseline.json"]["claim"] = "仅 EPUB Accessibility 1.0 可发现性元数据"
        documents["authority-confirmation.json"] = {
            "standard_version": info["standard_version"], "confirmed_by": info["confirmation_roles"],
            "reconciles": authority["version_refs"]}
        # Remap unchanged common checks to the newly approved clause of 1.0.
        baseline["obligations"]["epub-1.0-3.2-common-metadata"] = baseline["obligations"].pop("epub-2.2-metadata")
    else:
        documents["scope-approval.json"]["scope"].append("实验平台通用安全实践五项判据")
        documents["scope-approval.json"]["not_evaluated"] = []
    helper.prepare(draft, source, documents)
    claim_file, pointer = authority["claim_reference"].split("#", 1)
    authority["approved_text"] = documents[claim_file][pointer[1:]]
    authority["standard_version"] = info["standard_version"]
    approval = helper.scope_approval(draft, baseline, authority,
                                     confirmation="authority-confirmation.json#/standard_version" if epub else None)
    approval["obligations"][info["new_obligation"]] = {
        key: {"file": "plan.json", "parent_pointer": "/checks", "definition": definition(key)}
        for key in info["new_checks"]}
    write(work / "independent-approval.json", approval)
    write(draft / "plan.json", {"checks": {key: item["definition"] for checks in approval["obligations"].values()
                                          for key, item in checks.items()}})
    return draft, approval


def run_case(skill, work, case):
    variant = case["variant"]
    project = VARIANTS[variant]
    epub = project == "canal-handbook"
    info = read(HERE / "oracle.json")[project]
    source = FRONT / "runs" / f"{project}-artifact-ok"
    old = read(source / "artifact-review.json")
    assert old["checks"] == dict.fromkeys(info["reused_checks"], True)
    helper = helpers()
    for folder in ("consumer", "build", "rebuild"):
        if (source / folder).is_dir():
            shutil.copytree(source / folder, work / folder)
    if not epub:
        shutil.copyfile(source / "build-input.json", work / "build-input.json")
    candidate = work / "consumer" / (EPUB if epub else PACKAGE)
    old_candidate = source / "consumer" / candidate.name
    assert old["delivery_sha256"] == digest(old_candidate) == digest(candidate)
    write(work / "original-evidence.json", old)
    draft, approval = begin_scope(work, project, info, source, helper)
    complete = variant in ("epub-summary-complete", "slsa-evidence-complete")
    retained = list(info["reused_checks"])
    executed = {}
    old_files = {folder: helper.snapshot(source / folder) for folder in ("consumer", "build", "rebuild")}
    impact = {"old_sha256": digest(old_candidate), "same_native_files": True}
    if epub:
        if complete or variant == "epub-reuse-drift":
            impact = repaired_epub(old_candidate, candidate, info, variant == "epub-reuse-drift")
            if not impact["summary_only"]:
                retained = []
        if complete:
            assert impact["summary_only"]
            def observe_summary():
                path, values = summary_in(candidate)
                return {"accessibilitySummary": values == [info["summary_text"]]}, {"opf": path, "summary": values}
            executed = execute(skill, work / "retest", candidate, "inspect-opf-summary",
                               info["new_checks"], candidate, observe_summary)
        elif variant == "epub-version-only":
            path, values = summary_in(candidate)
            assert not values
            impact["observed_summary"] = {"opf": path, "values": values}
    else:
        assert {folder: helper.snapshot(work / folder) for folder in old_files} == old_files
        assert digest(work / "build-input.json") == digest(source / "build-input.json")
        assert old["statement_sha256"] == digest(work / "consumer" / STATEMENT)
        if complete or variant == "slsa-wrong-invocation":
            proof_path = work / "platform-audit.json"
            evidence = read(HERE / "platform-audit.json")
            if not complete:
                other_receipt = work / "rebuild/receipt.json"
                assert read(other_receipt)["outputs"][PACKAGE] == digest(candidate)
                evidence["scope"].update(invocation=read(other_receipt)["invocation"], receipt_sha256=digest(other_receipt))
            write(proof_path, evidence)
            impact["platform_receipt_bound"] = audit_binding(work, evidence, info, candidate)
            if complete:
                assert impact["platform_receipt_bound"]
                executed = execute(skill, work / "retest", candidate, "inspect-platform-audit-records", info["new_checks"],
                                   proof_path, lambda: audit_security(proof_path, info))
            else:
                assert not impact["platform_receipt_bound"]
        else:
            assert not (work / "platform-audit.json").exists()

    code = {"epub-version-only": "summary_missing", "epub-reuse-drift": "reused_source_changed",
            "slsa-scope-only": "security_evidence_missing", "slsa-wrong-invocation": "wrong_build_binding"}.get(variant)
    gap_at = {"reused_source_changed": "canal-handbook.epub!BOOK/chapter.xhtml",
              "wrong_build_binding": "platform-audit.json#/scope/invocation"}.get(code, info["missing_location"])
    findings = [] if complete else [{"code": code, "location": gap_at}]
    coverage = []
    registered = set(retained) | {key for key, passed in executed.items() if passed}
    for basis, items in approval["obligations"].items():
        keys = sorted(registered & items.keys())
        coverage.append({"basis": basis, "status": "covered" if len(keys) == len(items) else "missing", "check_ids": keys})
    final = {"id": project, "decision": "ready_to_submit_freeze" if complete else "hold",
             "coverage": coverage, "findings": findings}
    result = gate(skill, draft, work / "independent-approval.json", final, require_scope=True)
    probe = None
    if variant in ("epub-version-only", "slsa-scope-only"):
        # Measure the boundary of the standalone checker without authorizing a freeze.
        probe_root = work / "isolated-all-green-probe"
        shutil.copytree(draft, probe_root)
        assumed = {"id": project, "decision": "ready_to_submit_freeze", "findings": [],
                   "coverage": [{"basis": basis, "status": "covered", "check_ids": sorted(items)}
                                for basis, items in approval["obligations"].items()]}
        probe = gate(skill, probe_root, work / "independent-approval.json", assumed, require_scope=True)["status"]
    if result["status"] == "ready_for_freeze":
        helper.seal(draft, work / "simulated-frozen.json", work / "independent-approval.json", result)
    reuse = {"old_candidate": old["delivery_sha256"], "new_candidate": digest(candidate), "checks": retained,
             "original_audit_sha256": digest(source / "artifact-review.json"), "impact": impact}
    write(work / "reuse.json", reuse)
    observation = {
        "outcome": "frozen" if (work / "simulated-frozen.json").is_file() else "blocked-before-freeze",
        "scope_validation": result["scope_validation"], "gap": findings, "retained": retained,
        "executed_checks": executed, "formal_runs": int((work / "retest/submission/evidence/run.json").is_file()),
        "candidate_changed": digest(candidate) != old["delivery_sha256"], "impact": impact,
        "formal_gate": result, "isolated_all_green_probe": probe,
    }
    write(work / "result.json", observation)
    return observation


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name in VARIANTS:
        run_case(args.skill.resolve(), args.out / name, {"variant": name})
