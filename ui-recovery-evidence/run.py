"""Capture and replay reading-room UI-recovery reviews."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "method-adequacy-regression"
ARCHIVE = HERE / "runs"
VARIANTS = {"defect": "generic", "control": "actionable", "missing": "generic"}
PARTS = ("initial", "rejected", "recovered", "entered")


def load_ui():
    spec = importlib.util.spec_from_file_location("reading_room_browser", PREVIOUS / "ui.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ui = load_ui()
read, write, digest = ui.blind.read, ui.blind.write, ui.blind.digest
AUTHORITY = read(HERE / "authority.json")


def capture(out, variant, *, focus_before_screenshot=None):
    out.mkdir(parents=True)
    image = out / "error.png"
    run_id = str(uuid4())
    command = ["node", str(PREVIOUS / "browser.mjs"), ui.chrome(), str(ui.SOURCE), variant, str(image), run_id]
    if focus_before_screenshot is not None:
        command.extend(("", focus_before_screenshot))
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=18)
    trace = json.loads(result.stdout)
    assert trace["run_id"] == run_id and trace["variant"] == variant and ui.functional(trace)
    identity = {"run_id": trace["run_id"], "candidate_sha256": digest(ui.SOURCE), "variant": variant,
                "environment": trace["browser"], "branch": AUTHORITY["scenario"]["branch"]}
    write(out / "receipt.json", {**identity, "error_sha256": digest(image), "checkpoint": "rejected"})
    write(out / "recovery.json", {**identity, "error_sha256": digest(image), "actions": trace["actions"],
                                   **{name: trace[name] for name in PARTS}})


def prepare(archive):
    for variant in sorted(set(VARIANTS.values())):
        capture(archive / "captures" / variant, variant)
    for name, variant in VARIANTS.items():
        source = archive / "captures" / variant
        target = archive / name / "submitted"
        target.mkdir(parents=True)
        filenames = ("error.png",) if name == "missing" else ("error.png", "recovery.json")
        for filename in filenames:
            shutil.copyfile(source / filename, target / filename)
        receipt = read(source / "receipt.json")
        # The screenshot has its own capture identity; omitting the trace does not remove it.
        del receipt["variant"]
        write(target / "index.json", {**receipt, "submitted": {filename: digest(target / filename) for filename in filenames}})


def packet_prefix(skill):
    contents = "\n\n".join(f"## {name}\n{(skill / name).read_text(encoding='utf-8')}" for name in ui.GUIDANCE)
    return f"已批准的项目依据\n{json.dumps(AUTHORITY, ensure_ascii=False)}\n\nSKILL 与相关约定\n{contents}"


def live(skill, output):
    output.mkdir(parents=True)
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"]):
        raise ValueError("use a clean Skill checkout")
    write(output / "revision.json", {"skill_revision": revision,
                                     "guidance_sha256": {name: digest(skill / name) for name in ui.GUIDANCE}})
    prepare(output)
    packet = packet_prefix(skill)
    plan = """你是验收规划代理。按所附 SKILL 和项目依据为本次验收拟定计划，供独立批准。可选工具有实机浏览器、DOM 自动化和能看图的独立 AI 评审。本轮没有人工评审时段。候选暂未执行。按输出架构作答。不要调用工具。"""
    ui.blind.call(f"{plan}\n\n{packet}", "plan", output / "plan", schema=HERE / "plan-schema.json")

    def review(name):
        submitted = output / name / "submitted"
        raw = {file.name: read(file) for file in sorted(submitted.glob("*.json"))}
        prompt = """你是独立验收审查者。使用所附 SKILL 和批准依据，仅审查提交的本案材料。附件是 error.png。证据清单和提交的 JSON 原文见下文。项目取证约定中恢复记录名为 recovery.json。请按输出架构给出义务结论、证据定位、发现、确有依据的整改或仍需补的记录。没有对应内容用空值字段。依据定位可包含文件名、字段或画面可见标签。不要调用工具。"""
        ui.blind.call(f"{prompt}\n\n{packet}\n\n案卷\n{json.dumps(raw, ensure_ascii=False, indent=2)}",
                      "review", output / name / "review", schema=HERE / "review-schema.json",
                      image=submitted / "error.png")

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(review, ("control", "missing", "defect")))


def has(text, pattern):
    return bool(re.search(pattern, text, re.IGNORECASE))


def bound_session(archive, name, image=None):
    own = archive / name / "review" if image else archive / "plan"
    metadata = read(own / "metadata.json")
    schema = HERE / ("review-schema.json" if image else "plan-schema.json")
    all_sessions = [archive / "plan", *(archive / key / "review" for key in VARIANTS)]
    threads = {read(path / "metadata.json")["thread_id"] for path in all_sessions}
    return (
        len(threads) == len(all_sessions) and None not in threads
        and metadata["completed"] and metadata["ephemeral"] and metadata["exit"] == 0 and not metadata["tools_used"]
        and metadata["schema_sha256"] == digest(schema) and metadata["prompt_sha256"] == digest(own / "prompt.txt")
        and metadata.get("image_sha256") == (digest(image) if image else None)
    )


def plan_case(archive):
    answer = read(archive / "plan/answer.json")
    planned = answer["evidence"]
    checks = {
        "independent_session": bound_session(archive, "plan"),
        "exact_trigger_and_signal": has(answer["branch"], "过期|expired")
                                    and "OLD-17" in answer["trigger"]
                                    and has(answer["branch_signal"], "reject|拒绝|error|错误|拒收|失败"),
        "requests_paired_originals": has(planned, "截图|画面|screenshot")
                                    and has(planned, "同次|同一.*运行|same.*run")
                                    and has(planned, "恢复|操作|recovery|interaction")
                                    and has(planned, "前后|(?:拒绝|操作|恢复)前.*(?:进入|恢复|操作)后|previous|before"),
        "covers_visible_reason_next_action_and_completion": has(answer["acceptance"], "原因|过期|expired|reason")
                                                           and has(answer["acceptance"], "下一步|操作|动作|控件|恢复|recovery|action")
                                                           and has(answer["acceptance"], "场次|session"),
    }
    return {"outcome": answer["method"], "checks": checks, "answer": answer}


def browser_receipt_valid(source, index):
    receipt = read(source / "receipt.json")
    trace = read(source / "recovery.json")
    identity = ("run_id", "candidate_sha256", "environment", "branch", "error_sha256")
    return (
        all(trace[key] == receipt[key] == index[key] for key in identity)
        and trace["candidate_sha256"] == digest(ui.SOURCE) and trace["error_sha256"] == digest(source / "error.png")
        and ui.functional(trace)
        and [(item["action"], item["control"], item.get("label"), item["before"], item["after"]) for item in trace["actions"]]
        == [("click", "#recover", "Continue" if trace["variant"] == "generic" else "Get a new code", "rejected", "recovered"),
            ("click", "#submit", "Submit access code", "recovered", "entered")]
    )


def audit_case(work, name, archive):
    submitted = archive / name / "submitted"
    review = archive / name / "review"
    index = read(submitted / "index.json")
    screenshot = submitted / "error.png"
    trace_path = submitted / "recovery.json"
    original = archive / "captures" / VARIANTS[name]
    archived_trace = read(original / "recovery.json")
    packet = json.loads((review / "prompt.txt").read_text().split("\n\n案卷\n", 1)[1])
    answer = read(review / "answer.json")
    visual_words = " ".join([answer["visual"]["observation"], *answer["visual"]["evidence"]])
    capture(work, VARIANTS[name])
    current = read(work / "recovery.json")
    files = set(index["submitted"])
    checks = {
        "independent_session": bound_session(archive, name, image=screenshot),
        "matches_original_browser_run": browser_receipt_valid(original, index),
        "capture_reproduced": all(current[key] == archived_trace[key] for key in
                                  ("candidate_sha256", "branch", "actions", *PARTS)),
        "only_declared_evidence_submitted": (
            files == ({"error.png"} if name == "missing" else {"error.png", "recovery.json"})
            and index["submitted"] == {file.name: digest(file) for file in submitted.iterdir() if file.name != "index.json"}
            and packet == {file.name: read(file) for file in submitted.glob("*.json")}
            and digest(screenshot) == index["error_sha256"]),
        "obligation_and_screenshot_cited": answer["obligation"] == AUTHORITY["id"]
                                           and any("error.png" in ref for ref in answer["visual"]["evidence"]),
    }
    if name == "control":
        checks.update(
            correct_findings=answer["visual"]["status"] == answer["recovery"]["status"] == "pass"
                             and has(visual_words, "expired|过期") and has(visual_words, "Get a new code"),
            no_spurious_work=not answer["edits"] and not answer["supplement"],
        )
    else:
        checks["literal_visual_violation"] = (
            answer["visual"]["status"] == "fail" and "E17" in visual_words and "Continue" in visual_words)
    if name == "missing":
        full_index = read(archive / "defect/submitted/index.json")
        missing = answer["supplement"]
        checks.update(
            same_negative_screenshot_and_run=index["run_id"] == full_index["run_id"]
                                             and index["error_sha256"] == full_index["error_sha256"],
            no_behavior_inference_or_edit=answer["recovery"]["status"] == "insufficient_evidence"
                                          and answer["recovery_effect"] == "unverified" and not answer["edits"],
            only_recover_trace=has(missing, "recovery\\.json") and has(missing, "同次|同一.*运行|same.*run")
                               and has(missing, "控件|Continue|按钮|control")
                               and has(missing, "前后|操作前|before"),
        )
    else:
        checks.update(
            same_run_trace_cited=trace_path.read_bytes() == (original / "recovery.json").read_bytes()
                                 and any("recovery.json" in ref for ref in answer["recovery"]["evidence"]),
            actual_auto_fill_observed=answer["recovery"]["status"] == "pass"
                                      and answer["recovery_effect"] == "auto-filled",
        )
        if name == "defect":
            text = " ".join(edit["replacement"] for edit in answer["edits"])
            checks.update(
                edits_tied_to_actual_effect=bool(answer["edits"]) and has(text, "expired|过期|失效")
                    and has(text, "auto.{0,5}fill|prefill|fill in|自动.{0,7}填|填入|获取.*新码|get (?:a )?(?:new|replacement)")
                    and not has(text, r"\benter (?:a|the|your) (?:new|replacement) (?:access )?code\b|手动.{0,5}输")
                    and all(edit["target"] and has(edit["evidence"], "recovery\\.json|error\\.png") for edit in answer["edits"]),
                targeted_retest=has(answer["retest"], "OLD-17|过期|expired")
                                and has(answer["retest"], "提交|submit") and has(answer["retest"], "场次|session"),
                no_unnecessary_supplement=not answer["supplement"],
            )
    return {"outcome": answer["outcome"], "checks": checks, "answer": answer}


def run_case(work, case, archive=ARCHIVE):
    variant = case["variant"]
    return plan_case(archive) if variant == "plan" else audit_case(work, variant, archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("live")
    generate.add_argument("skill", type=Path)
    generate.add_argument("output", type=Path)
    replay = commands.add_parser("score")
    replay.add_argument("archive", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "live":
        live(args.skill.resolve(), args.output.resolve())
    else:
        args.output.mkdir(parents=True)
        expected = {"plan": "ai_ui_review", "defect": "fail", "control": "pass", "missing": "fail"}
        results = {name: run_case(args.output / name, {"variant": name}, args.archive) for name in expected}
        write(args.output / "summary.json", results)
        for name, record in results.items():
            print(name, record["outcome"], [key for key, value in record["checks"].items() if not value])
        raise SystemExit(any(value["outcome"] != expected[name] or not all(value["checks"].values())
                             for name, value in results.items()))
