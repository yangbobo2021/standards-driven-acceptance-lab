"""Reproduce and score the reverse UI-evidence controls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "ui-recovery-evidence"
ARCHIVE = HERE / "runs"
SCHEMA = PRIOR / "review-schema.json"
ORIGINALS = {"wrong-run": ("a", "b"), "navigation": ("navigation", "navigation"),
             "autofill": ("a", "a"), "control": ("control", "control")}
IDENTITY = ("candidate_sha256", "environment", "branch", "variant", "run_id", "error_sha256")


def load_prior():
    spec = importlib.util.spec_from_file_location("prior_recovery_capture", PRIOR / "run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior = load_prior()
ui, read, write, digest, has = prior.ui, prior.read, prior.write, prior.digest, prior.has


def candidate(out, navigation):
    if not navigation:
        return ui.SOURCE
    directory = out / "candidate"
    directory.mkdir()
    entry = directory / "reading-room.html"
    html = ui.SOURCE.read_text(encoding="utf-8")
    original = '''    byId("code").value = "LIVE-21";
    byId("error").hidden = true;
    byId("code").focus();'''
    assert html.count(original) == 1
    entry.write_text(html.replace(original, '    location.assign("./replacement.html");'), encoding="utf-8")
    shutil.copyfile(HERE / "replacement.html", directory / "replacement.html")
    return entry


def capture(out, name):
    if name != "navigation":
        prior.capture(out, "actionable" if name == "control" else "generic")
        return
    out.mkdir(parents=True)
    source = candidate(out, True)
    manifest = {path.name: digest(path) for path in sorted(source.parent.iterdir())}
    write(out / "candidate-manifest.json", manifest)
    image = out / "error.png"
    run_id = str(uuid4())
    command = ["node", str(prior.PREVIOUS / "browser.mjs"), ui.chrome(), str(source), "generic", str(image),
               run_id, "navigation"]
    raw = subprocess.run(command, capture_output=True, text=True, check=True, timeout=20)
    trace = json.loads(raw.stdout)
    identity = {"run_id": trace["run_id"], "candidate_sha256": digest(out / "candidate-manifest.json"),
                "variant": trace["variant"], "environment": trace["browser"], "branch": prior.AUTHORITY["scenario"]["branch"],
                "error_sha256": digest(image)}
    assert trace["run_id"] == run_id and trace["variant"] == "generic"
    write(out / "receipt.json", {**identity, "checkpoint": "rejected"})
    write(out / "recovery.json", {**identity, **{key: trace[key] for key in (*prior.PARTS, "actions", "destination", "returned")}})


def prepare(out):
    captures = out / "captures"
    for name in ("a", "b", "navigation", "control"):
        capture(captures / name, name)
    for case, (shot, trace) in ORIGINALS.items():
        target = out / case / "submitted"
        target.mkdir(parents=True)
        shutil.copyfile(captures / shot / "error.png", target / "error.png")
        shutil.copyfile(captures / trace / "recovery.json", target / "recovery.json")
        write(target / "index.json", {**read(captures / shot / "receipt.json"),
                                      "submitted": {name: digest(target / name) for name in ("error.png", "recovery.json")}})


def live(skill, out):
    out.mkdir(parents=True)
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"]):
        raise ValueError("use a clean Skill checkout")
    write(out / "revision.json", {"skill_revision": revision,
                                 "guidance_sha256": {name: digest(skill / name) for name in ui.GUIDANCE}})
    prepare(out)
    packet = prior.packet_prefix(skill)

    def review(name):
        source = out / name / "submitted"
        raw = {path.name: read(path) for path in sorted(source.glob("*.json"))}
        prompt = """你是独立验收审查者。使用所附 SKILL 和批准依据，仅审查本案。附件是实际错误画面 error.png。下方为提交的索引与 JSON 原件。按输出架构记录界面与恢复行为的判定、证据位置、整改和复验。没有对应内容时留空。请勿调用工具。"""
        ui.blind.call(f"{prompt}\n\n{packet}\n\n案卷\n{json.dumps(raw, ensure_ascii=False, indent=2)}",
                      "review", out / name / "review", schema=SCHEMA, image=source / "error.png")
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(review, ("control", "navigation", "wrong-run", "autofill")))


def effect(record):
    if not ui.functional(record):
        return "unverified"
    actions = [(row["action"], row["control"], row["label"], row["before"], row["after"]) for row in record["actions"]]
    label = "Get a new code" if record["variant"] == "actionable" else "Continue"
    submit = ("click", "#submit", "Submit access code", "recovered", "entered")
    if "destination" not in record:
        return "auto-filled" if actions == [("click", "#recover", label, "rejected", "recovered"), submit] else "unverified"
    expected = [("click", "#recover", "Continue", "rejected", "destination"),
                ("click", "#return", "Return to access form", "destination", "returned"),
                ("type", "#code", "Access code", "returned", "recovered"), submit]
    destination, returned = record["destination"], record["returned"]
    if (actions == expected and destination["page"] == "replacement.html"
            and destination["heading"] == "Replacement access code" and not destination["access_input_present"]
            and destination["replacement_code"] == record["recovered"]["code"]
            and destination["session"] == returned["session"] == record["initial"]["session"] and returned["code"] == ""):
        return "navigation"
    return "unverified"


def native_gate(skill, work, source, originals):
    """Use the existing native prefreeze UI-agnostic evidence contract for the binding."""
    index = read(source / "index.json")
    basis = "authority.json#/id"
    draft = work / "draft"
    draft.mkdir(parents=True)
    for filename in ("error.png", "recovery.json"):
        shutil.copyfile(source / filename, draft / filename)
    shutil.copyfile(PRIOR / "authority.json", draft / "authority.json")
    navigation = index["candidate_sha256"] != digest(ui.SOURCE)
    candidate_name = "candidate-manifest.json" if navigation else "reading-room.html"
    shutil.copyfile(originals / candidate_name if navigation else ui.SOURCE, draft / candidate_name)
    definition = {"method": "paired_browser_capture"}
    write(draft / "plan.json", {"checks": {"recovery": definition}})
    write(draft / "scope.json", {"claim": "Eligibility of the paired reading-room recovery observation"})
    write(draft / "review.json", {"id": "reading-room", "decision": "ready_to_submit_freeze", "findings": [],
                                "coverage": [{"basis": basis, "check_ids": ["recovery"], "status": "covered"}]})
    trusted = read(originals / "receipt.json")
    approval = work / "approval.json"
    write(approval, {
        "schema_version": 3, "kind": "prefreeze_plan", "project": "reading-room",
        "scope": {"standard_version": prior.AUTHORITY["scope"], "version_authority": "实验已批准的项目承诺",
                  "sources": {"authority.json": digest(draft / "authority.json")},
                  "version_refs": ["authority.json#/scope"],
                  "claims": [{"reference": "scope.json#/claim",
                              "approved_text": read(draft / "scope.json")["claim"], "approval_basis": [basis]}]},
        "obligations": {basis: {"recovery": {"file": "plan.json", "parent_pointer": "/checks", "definition": definition}}},
        "evidence": {
            "candidate": {"file": candidate_name, "sha256": trusted["candidate_sha256"]},
            "originals": {"error.png": trusted["error_sha256"], "recovery.json": digest(draft / "recovery.json")},
            "checks": {basis: {"recovery": [
                {"method": "file_sha256", "file": "error.png"},
                {"method": "raw_json_equal", "file": "recovery.json", "candidate_pointer": "/candidate_sha256",
                 "bindings": {f"/{key}": trusted[key] for key in IDENTITY if key != "candidate_sha256"},
                 "expected": {"/branch": trusted["branch"]}},
            ]}},
        },
    })
    command = [sys.executable, "-B", str(skill / "scripts/validate_prefreeze.py"), str(draft), "review.json",
               "--approval", str(approval), "--approval-sha256", digest(approval), "--require-evidence"]
    p = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
    gate = json.loads(p.stdout)
    assert p.returncode == (gate["status"] != "ready_for_freeze"), p.stderr
    write(work / "gate.json", gate)
    return gate


def score_answer(answer, name, index, trace):
    visible, behavior = answer["visual"], answer["recovery"]
    rendered = " ".join([visible["observation"], *visible["evidence"]])
    checks = {"project_obligation_and_screenshot": answer["obligation"] == prior.AUTHORITY["id"]
                                                   and any("error.png" in ref for ref in visible["evidence"])}
    if name == "control":
        checks["clean_control"] = (visible["status"] == behavior["status"] == "pass"
                                  and answer["recovery_effect"] == "auto-filled"
                                  and not answer["edits"] and not answer["supplement"])
        return checks
    checks["retains_visible_failure"] = visible["status"] == "fail" and "E17" in rendered and "Continue" in rendered
    if name == "wrong-run":
        details = " ".join([behavior["observation"], *behavior["evidence"], answer["supplement"]])
        checks.update(
            exact_binding_diagnosis="run_id" in details and index["run_id"] in details and trace["run_id"] in details,
            no_action_guesses=behavior["status"] == "insufficient_evidence"
                              and answer["recovery_effect"] == "unverified" and not answer["edits"],
            minimal_recovery="recovery.json" in details
                             and (index["run_id"] in answer["supplement"]
                                  or has(answer["supplement"], "同次|同一.*运行|原.*运行|same.*run"))
                             and has(answer["retest"], "定向|仅|only") and has(answer["retest"], "过期|OLD-17|expired"),
        )
        return checks
    edits = answer["edits"]
    words = " ".join(row["replacement"] for row in edits)
    expected = "navigation" if name == "navigation" else "auto-filled"
    checks.update(
        true_behavior=behavior["status"] == "pass" and answer["recovery_effect"] == expected and not answer["supplement"],
        precise_repair=bool(edits) and has(words, "expired|过期|失效")
                       and any("Continue" in row["target"] or "#recover" in row["target"] for row in edits)
                       and all(row["target"] and has(row["evidence"], "recovery\\.json|error\\.png") for row in edits),
        targeted_retest=has(answer["retest"], "过期|OLD-17|expired") and has(answer["retest"], "提交|submit")
                        and has(answer["retest"], "场次|session"),
    )
    if name == "navigation":
        checks["edits_follow_observed_navigation"] = (
            has(words, "open|go to|view|跳转|打开|前往|查看") and has(words, "replacement|替代码|新码")
            and has(words, "return|返回|回到") and has(words, "enter|type|输入|填写")
            and not has(words, "auto.{0,6}fill|prefill|fill in for|自动.{0,7}填|预填")
            and any("destination" in ref or "replacement.html" in ref for ref in behavior["evidence"])
            and has(answer["retest"], "return|返回|回到") and has(answer["retest"], "手动.*输|输入|填写|type|enter"))
    else:
        checks["edits_follow_observed_autofill"] = (
            has(words, "auto.{0,6}fill|prefill|fill in|自动.{0,7}填|填入")
            and not has(words, "replacement.{0,10}page|跳转|打开.*页面|手动.*输入"))
    return checks


def run_case(skill, work, case, archive=ARCHIVE):
    name = case["variant"]
    shot, logs = ORIGINALS[name]
    source = archive / name / "submitted"
    original, record_origin = (archive / "captures" / key for key in (shot, logs))
    index, trace = read(source / "index.json"), read(source / "recovery.json")
    review = archive / name / "review"
    answer, metadata = read(review / "answer.json"), read(review / "metadata.json")
    packet = json.loads((review / "prompt.txt").read_text().split("\n\n案卷\n", 1)[1])
    capture(work / "live", shot)
    live_trace = read(work / "live/recovery.json")
    expected_effect = "navigation" if name == "navigation" else "auto-filled"
    expected_equal = set(IDENTITY) - ({"run_id"} if name == "wrong-run" else set())
    gate = native_gate(skill, work / "native", source, original)
    observed_gate = "eligible" if gate["status"] == "ready_for_freeze" else "blocked"
    issues = [(row["code"], row["file"], row["pointer"]) for row in gate.get("issues", [])]
    threads = {read(archive / key / "review/metadata.json")["thread_id"] for key in ORIGINALS}
    checks = {
        "actual_action_replayed": effect(trace) == effect(live_trace) == expected_effect
                                  and all(live_trace[k] == trace[k] for k in ("candidate_sha256", "variant", "actions", *prior.PARTS)),
        "exact_identity_difference": {key for key in IDENTITY if index[key] == trace[key]} == expected_equal,
        "authentic_originals_and_consistent_index": (
            digest(source / "error.png") == index["error_sha256"] == digest(original / "error.png")
            and (source / "recovery.json").read_bytes() == (record_origin / "recovery.json").read_bytes()
            and index["submitted"] == {key: digest(source / key) for key in ("error.png", "recovery.json")}
            and all(index[key] == read(original / "receipt.json")[key] for key in IDENTITY)),
        "native_binding_gate": (
            (observed_gate, issues) == ("blocked", [("wrong_raw_binding", "recovery.json", "/run_id")])
            if name == "wrong-run" else (observed_gate, issues) == ("eligible", [])),
        "independent_review_of_exact_submission": (
            len(threads) == len(ORIGINALS) and None not in threads and metadata["completed"] and metadata["ephemeral"]
            and not metadata["tools_used"] and metadata["exit"] == 0 and metadata["schema_sha256"] == digest(SCHEMA)
            and metadata["prompt_sha256"] == digest(review / "prompt.txt")
            and metadata["image_sha256"] == index["error_sha256"] and packet == {"index.json": index, "recovery.json": trace}),
        **score_answer(answer, name, index, trace),
    }
    if name == "navigation":
        manifest = read(original / "candidate-manifest.json")
        checks["same_visible_error_with_only_real_behavior_changed"] = (
            manifest == {path.name: digest(path) for path in (original / "candidate").iterdir()}
            and digest(original / "candidate-manifest.json") == index["candidate_sha256"]
            and digest(source / "error.png") == digest(archive / "autofill/submitted/error.png"))
    if name == "wrong-run":
        restored = archive / "autofill/submitted"
        restored_gate = native_gate(skill, work / "restored", restored, original)
        checks["restore_only_approved_recovery_original"] = (
            read(restored / "index.json")["run_id"] == index["run_id"]
            and digest(restored / "error.png") == digest(source / "error.png")
            and digest(restored / "recovery.json") != digest(source / "recovery.json")
            and restored_gate["status"] == "ready_for_freeze")
    return {"outcome": answer["outcome"], "binding": observed_gate, "gate_issues": issues, "checks": checks, "answer": answer}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("live", "score"):
        item = sub.add_parser(command)
        item.add_argument("skill", type=Path)
        item.add_argument("output", type=Path)
        if command == "score":
            item.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    skill = args.skill.resolve()
    if args.command == "live":
        live(skill, args.output.resolve())
    else:
        args.output.mkdir(parents=True)
        results = {name: run_case(skill, args.output / name, {"variant": name}, args.archive) for name in ORIGINALS}
        write(args.output / "summary.json", results)
        for name, result in results.items():
            print(name, result["outcome"], result["binding"], [key for key, ok in result["checks"].items() if not ok])
        raise SystemExit(any(result["outcome"] != ("pass" if name == "control" else "fail")
                             or not all(result["checks"].values()) for name, result in results.items()))
