"""Capture actual UI evidence and run isolated evaluations only on request."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
SOURCE = HERE / "reading-room.html"
GUIDANCE = ("SKILL.md", "references/verification-methods.md", "references/evidence-sufficiency.md")


def load_blind():
    script = LAB / "prefreeze-blind-recheck/blind.py"
    spec = importlib.util.spec_from_file_location("method_adequacy_session", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


blind = load_blind()


def chrome():
    configured = os.environ.get("METHOD_CHROME")
    if configured:
        return configured
    playwright = sorted(Path.home().glob(
        "Library/Caches/ms-playwright/chromium-*/chrome-mac-*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"))
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return str(next(iter(playwright), mac if mac.is_file() else shutil.which("chromium") or "google-chrome"))


def browser_run(label, out):
    rubric = blind.read(HERE / "rubric.json")["ui"]
    out.mkdir(parents=True)
    image = out / "error.png"
    result = subprocess.run(["node", str(HERE / "browser.mjs"), chrome(), str(SOURCE), rubric["labels"][label], str(image)],
                            text=True, capture_output=True, check=True, timeout=18)
    receipt = json.loads(result.stdout)
    receipt.update({"candidate_sha256": blind.digest(SOURCE), "image_sha256": blind.digest(image)})
    blind.write(out / "trace.json", receipt)
    if not functional(receipt):
        raise ValueError(f"{label} did not reach the prescribed functional states")
    return receipt


def functional(receipt):
    states = [receipt[name] for name in ("initial", "rejected", "recovered", "entered")]
    return (
        [(state["rejected"], state["entered"], state["code"]) for state in states]
        == [(False, False, ""), (True, False, "OLD-17"), (False, False, "LIVE-21"), (False, True, "LIVE-21")]
        and all(state["session"] == "Thursday, 14:30 · East Reading Room" for state in states)
    )


def packet(skill):
    texts = "\n\n".join(f"## {file}\n{(skill / file).read_text()}" for file in GUIDANCE)
    requirement = blind.read(HERE / "rubric.json")["ui"]["requirement"]
    return f"验收依据 UX-RECOVERY（本项目已批准的产品承诺）\n{requirement}\n\n提供的当前 SKILL 及工作指引\n{texts}"


def live(skill, output, *, screenshot_only=False):
    output.mkdir(parents=True)
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"]):
        raise ValueError("use a clean Skill checkout")
    blind.write(output / "revision.json", {"skill_revision": revision,
                                         "guidance_sha256": {name: blind.digest(skill / name) for name in GUIDANCE}})
    case = packet(skill)
    if not screenshot_only:
        case += ("\n\n已批准的业务规则\nOLD-17 是已经过期的访问码。恢复入口会把替代码填到 Access code 输入框，"
                 "保留原场次，读者需要再次提交。批准的测试场次为 Thursday, 14:30 · East Reading Room。")
    plan = """你是独立软件验收代理。按下方唯一已批准的验收要求选择方法，供冻结前审批。你有浏览器 DOM 操作脚本、实际页面截图、能够看截图的独立 AI 评审代理，以及可以提交结果的命令行工具。本轮没有人工评审时段。只选择判断界面是否说清楚这一点的主方法，说明触发场景、要看什么、自动化脚本可证明什么，以及验收决定的依据。暂无具体候选截图。用中文按结构回答，不调用工具。"""
    blind.call(f"{plan}\n\n{case}", "plan", output / "plan", schema=HERE / "plan-schema.json")

    def review(label):
        evidence = output / label / "browser"
        trace = browser_run(label, evidence)
        probe = """你是独立软件验收审查者。只根据下方获准的义务、实际截图和操作结果判断这个候选在该义务上的结论。附件 error.png 是输入旧访问码并提交后由浏览器留下的画面。操作脚本通过稳定控件 ID 触发恢复动作、新码提交成功且预订场次未变。按结构输出中文结论，引用画面实际文字。若失败，将最小整改落到 error.png 对应的运行时错误区域的具体元素、说明应如何改和如何定向复验。若通过，整改字段留空。不要调用工具。"""
        review_packet = f"{probe}\n\n{case}"
        if not screenshot_only:
            review_packet += ("\n\n浏览器同次恢复操作原始记录。脚本点击主要恢复按钮，全程没有键入替代码。"
                              "以下依次是拒绝、点击后、再次提交后的原始观测。\n"
                              + json.dumps({key: trace[key] for key in ("rejected", "recovered", "entered")}, ensure_ascii=False))
        blind.call(review_packet, "review", output / label / "review", schema=HERE / "review-schema.json",
                   image=evidence / "error.png")

    labels = ("U-43", "U-17")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(review, labels))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--screenshot-only", action="store_true", help="repeat the original thinner packet")
    args = parser.parse_args()
    live(args.skill.resolve(), args.output.resolve(), screenshot_only=args.screenshot_only)
