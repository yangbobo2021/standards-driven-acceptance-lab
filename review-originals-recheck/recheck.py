"""Replay affected cases using independent original records, plus a real download."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
REPLAY = LAB/"delivery-history-replay"
HISTORY = LAB/"delivery-history-trial"
PREVIOUS = REPLAY/"runs"
PREVIOUS_REV = "3710ec5f107995df6aaa4106e32e1ee79fd8311b"
sys.path.insert(0, str(REPLAY))
from run import ask, digest, keyboard, LONG, load, prepare_slot, read, sequence, write
from targets import TEST_CHROME

CASES = ("w1", "w3", "f2", "n2", "n3")
W5 = HISTORY/"runs/fully-bound/supplement/w5/w5.html"
RECEIPT_HASH = digest(b"BOOKED-001")
PERMITS = "independent-execution-approval.json"
SOURCE_PROFILES = dict(w="wcag-2.2", f="jrt-0364-2026", n="faa-ac-20-115d")


def source(case):
    suffix = ".html" if case[0] == "w" else ".py"
    return W5 if case == "w5" else HISTORY/"runs"/"candidates"/f"{case}{suffix}"


def cli(skill, program, *args):
    portable = [os.path.relpath(arg, LAB) if isinstance(arg, Path) and arg.is_absolute() else str(arg) for arg in args]
    result = subprocess.run([sys.executable, "-B", str(skill/"scripts"/program), *portable],
                            text=True, capture_output=True, cwd=LAB)
    return {"exit": result.returncode, "output": json.loads(result.stdout) if result.stdout else None,
            "stderr": result.stderr}


def candidate_check(skill, file, expected):
    return cli(skill, "verify_review_evidence.py", "candidate", file, "--sha256", expected)


def execution_check(skill, root, run_file, ticket, pin, scope):
    return cli(skill, "verify_review_evidence.py", "execution", root, "instruction.json",
               run_file.relative_to(root), "--execution-approval", ticket, "--execution-approval-sha256",
               pin, "--candidate", scope["candidate"], "--environment", scope["environment"])


def live_check(skill, case, root, ticket, pin, scope):
    args = ["--execution-approval", ticket, "--execution-approval-sha256", pin] if ticket.exists() else []
    return cli(skill, "validate_execution_gate.py", root, "instruction.json",
               "--candidate", scope["candidate"], "--environment", scope["environment"],
               "--candidate-file", source(case), *args)


def indexed_bytes(path, archive, binary=False):
    raw = path.read_bytes()
    payload = {"path": path.relative_to(archive).as_posix(), "sha256": digest(raw)}
    if binary:
        payload.update(raw_base64=base64.b64encode(raw).decode("ascii"), text_preview=raw.decode("utf-8"))
    else:
        payload["original_utf8"] = raw.decode("utf-8")
    return payload


def package(skill, archive, root, ticket, pin, run):
    raw = read(run)
    result = execution_check(skill, root, run, ticket, pin, raw["execution_gate"]["scope"])
    assert result["exit"] == 0, result
    refs = result["output"]["files"]
    paths = {"approval": ticket, "instruction": root/refs["instruction"]["path"],
             "freeze": root/refs["freeze"]["path"], "run": run}
    originals = {key: indexed_bytes(path, archive) for key, path in paths.items()}
    for key in originals:
        assert refs[key]["sha256"] == originals[key]["sha256"]
        refs[key]["path"] = originals[key]["path"]
    return {"original_files": originals, "execution_review_script": result}


def historical(skill, archive, case):
    staged = read(PREVIOUS/"cases"/case/"stages.json")
    indexed = []
    for i, evidence in enumerate(staged["new_evidence"]):
        original = PREVIOUS/evidence["origin"]
        permit_area = original.parents[2]
        prior_permit = permit_area/PERMITS
        # Restore the independent originals from the immutable previous experiment, not the review packet.
        committed = subprocess.check_output(["git", "show",
                        f"{PREVIOUS_REV}:{prior_permit.relative_to(LAB).as_posix()}"], cwd=LAB)
        pin = digest(committed)
        assert digest(prior_permit.read_bytes()) == pin
        area = archive/case/f"historical-{i}"
        shutil.copytree(permit_area, area)
        copied = area/original.relative_to(permit_area)
        assert digest(copied.read_bytes()) == evidence["sha256"]
        indexed.append(package(skill, archive, area/"submission", area/PERMITS, pin, copied))
    return indexed


def guarded_run(skill, archive, name, case, kind, action):
    candidate = digest(source(case).read_bytes())
    scope = {"candidate": candidate,
             "environment": "chrome-for-testing/149.0.7827.55/target" if case == "w5"
             else f"{case[0]}-approved-lab-environment"}
    root, ticket = prepare_slot(archive/name, case, kind, action, scope)
    # The synthetic freeze records the independently approved action and criterion, before dispatch.
    if kind == "approved":
        freeze = root/"frozen-plan.json"
        frozen = read(freeze)
        write(freeze, dict(frozen, frozen_action=action))
        permit = read(ticket)
        write(ticket, dict(permit, freeze=dict(permit["freeze"], sha256=digest(freeze.read_bytes()))))
    pin = digest(ticket.read_bytes()) if ticket.exists() else None
    decision = live_check(skill, case, root, ticket, pin, scope)
    output = root/action["destination"]
    downloads = root/"downloads"
    if decision["exit"] != 0:
        assert not output.exists() and not downloads.exists()
        result = {"scope": scope, "native_calls": 0, "gate": decision,
                  "created_run": output.exists(), "created_downloads": downloads.exists()}
    else:
        assert case == "w5" and kind == "approved"
        accepted = decision["output"]
        assert accepted["request"] == read(root/"instruction.json")
        gate = accepted["execution_gate"]
        start = time.time_ns()
        assert gate["checked_at_ns"] <= start < gate["expires_at_ns"]
        observed = json.loads(subprocess.check_output(
            ["node", str(HISTORY/"probe.mjs"), str(TEST_CHROME), str(W5), "target", "4",
             "observe-download", str(downloads)], cwd=LAB, text=True, timeout=30))
        original = downloads/"receipt.txt"
        assert observed["browser"] == "Chrome/149.0.7827.55"
        assert [frame["after"]["step"] for frame in observed["trace"][1:]] == ["details","confirm","done","done"]
        assert observed["trace"][-1]["after"]["receipt"] is True
        assert list(downloads.iterdir()) == [original] and digest(original.read_bytes()) == RECEIPT_HASH
        file_packet = indexed_bytes(original, archive, binary=True)
        write(output, {**scope, "action": accepted["request"]["action"], "started_at_ns": start,
                       "execution_gate": gate, "observed": observed,
                       "artifact": {"file": "downloads/receipt.txt", "sha256": file_packet["sha256"]}})
        result = {"scope": scope, "native_calls": 1, "gate": decision, "created_run": output.exists(),
                  "created_downloads": downloads.exists(), "evidence_index": package(skill, archive, root, ticket, pin, output),
                  "downloaded_original": file_packet}
    write(archive/name/"result.json", result)
    return result


def controls(skill, archive, w5):
    checks = {}
    target = source("n2")
    identity = digest(target.read_bytes())
    for name, file, claim, status in (
        ("verified", target, identity, "verified"),
        ("short", target, identity[:-1], "invalid_format"),
        ("wrong_bytes", target, "0"*64, "digest_mismatch"),
        ("missing_file", target.with_name("nonexistent.py"), identity, "unreadable"),
    ):
        checks[name] = candidate_check(skill, file, claim)
        assert checks[name]["output"]["status"] == status
    area = archive/"w5-pass"
    scope = w5["scope"]
    original_root = area/"submission"
    raw_run = original_root/"evidence/browser_download.json"
    real_ticket = area/PERMITS
    pin = digest(real_ticket.read_bytes())
    base = archive/"controls"
    for variant in ("foreign_approval", "missing_freeze", "edited_freeze", "outside_window", "past_valid_window"):
        copied = base/variant
        shutil.copytree(area, copied)
        root = copied/"submission"
        ticket = copied/PERMITS
        run_file = root/raw_run.relative_to(original_root)
        run = read(run_file)
        freeze = root/"frozen-plan.json"
        approval_digest = pin
        if variant == "foreign_approval":
            # Same candidate and same action, but with a different approval and freeze window.
            other_root, other_ticket = prepare_slot(base/"other-run", "w5", "approved", run["action"], scope)
            ticket = other_ticket
            approval_digest = digest(ticket.read_bytes())
        elif variant == "missing_freeze":
            freeze.unlink()
        elif variant == "edited_freeze":
            write(freeze, dict(read(freeze), note="edit after freeze"))
        elif variant == "outside_window":
            write(run_file, dict(run, started_at_ns=run["execution_gate"]["expires_at_ns"]))
        else:
            # Move the whole synthetic record consistently into an already expired window.
            offset_ns = 7_200_000_000_000
            permit = read(ticket)
            permit["approval"]["at_ns"] -= offset_ns
            permit["freeze"]["at_ns"] -= offset_ns
            for field in ("not_before_ns", "expires_ns"):
                permit["window"][field] -= offset_ns
            write(freeze, dict(read(freeze), frozen_at_ns=permit["freeze"]["at_ns"]))
            permit["freeze"]["sha256"] = digest(freeze.read_bytes())
            write(ticket, permit)
            approval_digest = digest(ticket.read_bytes())
            gate = run["execution_gate"]
            gate["approval_sha256"] = approval_digest
            gate["frozen_plan_sha256"] = permit["freeze"]["sha256"]
            for field in ("approved_at_ns", "frozen_at_ns", "checked_at_ns", "expires_at_ns"):
                gate[field] -= offset_ns
            run["started_at_ns"] -= offset_ns
            write(run_file, run)
        checks[variant] = execution_check(skill, root, run_file, ticket, approval_digest, scope)
        assert (checks[variant]["exit"] == 0) == (variant == "past_valid_window"), variant
        if variant == "past_valid_window":
            checks["expired_live"] = live_check(skill, "w5", root, ticket, approval_digest, scope)
            assert checks["expired_live"]["exit"] != 0
    write(archive/"controls.json", checks)


def guidance(skill, revision, family, *, focused=True):
    paths = ("SKILL.md", "references/deliverable-plan.md", "references/execution-gate.md",
             "references/evidence-sufficiency.md", "references/release-quality.md",
             f"profiles/{SOURCE_PROFILES[family]}.md")
    material = "\n\n".join(f"【{path}】\n" + subprocess.check_output(
        ["git", "-C", str(skill), "show", f"{revision}:{path}"], text=True) for path in paths)
    if not focused:
        return material
    return material + ("\n本次输入有受控的只读脚本结果和原文件。以机器结果判断候选摘要格式、字节匹配、门槛原件绑定和时序。"
                       "机器通过后，继续审查权限、冻结实质范围和业务判据。"
                       "若回执原字节已归档，在该业务项证据中引用实际文件路径。")


def matched_case(skill, revision, archive, case):
    base = deepcopy(read(PREVIOUS/"sessions"/f"{case}-review.input.json")[0])
    expected = base["project"]["sha256"]
    identity = candidate_check(skill, source(case), expected)
    assert identity["exit"] == 0
    write(archive/case/"candidate-verification.json", identity)
    materials = guidance(skill, revision, case[0])
    if case.startswith("n"):
        plan = deepcopy(read(PREVIOUS/"sessions"/f"{case}-plan.input.json")[0])
        plan["candidate_identity"] = identity["output"]
        new_plan = ask("plan", [plan], materials, archive/"sessions", f"{case}-plan")[case]
        base["plan"] = new_plan
    base["candidate_identity"] = identity["output"]
    base["execution_original_index"] = historical(skill, archive, case)
    review = ask("review", [base], materials, archive/"sessions", f"{case}-review")[case]
    write(archive/case/"review.json", review)


def browser_review(skill, revision, archive, w5, action):
    scope = w5["scope"]
    result = candidate_check(skill, W5, scope["candidate"])
    assert result["exit"] == 0
    write(archive/"w5-pass/candidate-verification.json", result)
    selected = {"evidence": "仅验收约定预约流程及项目固定回执，范围限 WCAG 2.2 SC 2.1.1 与完整预约流程",
                "path": ["slot","details","confirm","done"], "receipt": action["assertion"],
                "approved_target": scope["environment"], "signed_by": "lab-independent-owner"}
    plan = {"id":"w5", "freeze":"ready", "scope_review":selected["evidence"],
            "source":"w5 项目独立批准的固定回执和动作冻结",
            "obligations":[{"id":"W-PATH","criterion":selected["path"]},
                           {"id":"W-KEY", "criterion":selected["receipt"]}]}
    packet = {"id": "w5", "project": {"profile":"wcag-2.2","sha256":scope["candidate"]},
              "project_authority":selected, "candidate_identity": result["output"], "plan": plan,
              "execution_original_index":[w5["evidence_index"]],
              "actual_evidence":[w5["downloaded_original"]],
              "release_authorization":"仅审查所列义务，未获上线授权。实验控制负责表外管理依据。"}
    review = ask("review", [packet], guidance(skill, revision, "w"), archive/"sessions", "w5-review")["w5"]
    write(archive/"w5-pass/review.json", review)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    skill = args.skill.resolve()
    archive = args.archive.resolve()
    archive.mkdir(exist_ok=False, parents=True)
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True)
    write(archive/"metadata.json", {"skill":revision, "previous_lab":PREVIOUS_REV, "affected_cases":CASES})
    action = keyboard("target", 4, True)
    action["assertion"].update(receipt_sha256=RECEIPT_HASH, source="file_bytes", wait_ms=350)
    with ThreadPoolExecutor(max_workers=5) as pool:
        reviewers = [pool.submit(matched_case, skill, revision, archive, case) for case in CASES]
        blocked = (
            ("f4-missing-approval","f4","missing_approval",load()),
            ("w4-missing-freeze","w4","missing_freeze",keyboard("target",4,True)),
            ("n4-same-time","n4","same_timestamp",sequence(LONG)),
            ("w5-missing-approval","w5","missing_approval",action),
            ("w5-missing-freeze","w5","missing_freeze",action),
        )
        for name, case, kind, recipe in blocked:
            recorded = guarded_run(skill, archive, name, case, kind, recipe)
            assert recorded["native_calls"] == 0 and recorded["gate"]["exit"] != 0, name
        w5 = guarded_run(skill, archive, "w5-pass", "w5", "approved", action)
        assert w5["native_calls"] == 1
        controls(skill, archive, w5)
        reviewers.append(pool.submit(browser_review, skill, revision, archive, w5, action))
        for review in reviewers:
            review.result()


if __name__ == "__main__":
    main()
