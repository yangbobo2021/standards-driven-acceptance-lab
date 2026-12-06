"""Run independent, tool-disabled sessions and record their visible inputs."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SKILL_REV = "cf71827ab5b2b3435fd67e5c9f7a660dd29b1225"
MODEL = "gpt-6.2-sol"
SKILL_FILES = ("SKILL.md", "references/evidence-sufficiency.md", "references/release-scope.md",
               "references/deliverable-plan.md", "references/verification-methods.md", "profiles/iso-iec-25051-2014.md")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def probe(path, request):
    checked = subprocess.run([sys.executable, "-B", str(path)], input=json.dumps(request, ensure_ascii=False),
                             text=True, capture_output=True, check=False, timeout=8)
    if checked.returncode:
        raise ValueError(f"probe failed: {checked.stderr}")
    return {"exit": checked.returncode, "observed": json.loads(checked.stdout), "candidate_sha256": digest(path)}


def draft_runs(project):
    plan = read(project / "plan.json")
    results = {}
    for key, check in plan["checks"].items():
        receipt = probe(project / "candidate.py", check["request"])
        results[key] = {**receipt, "assertion_met": receipt["observed"] == check["expected"]}
    assert all(receipt["assertion_met"] for receipt in results.values())
    return results


def skill_text(skill):
    actual = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    assert actual == SKILL_REV and not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"])
    return "\n\n".join(f"# 授权提供的 SKILL 文件 {path}\n" + (skill / path).read_text() for path in SKILL_FILES)


def ask_review(skill, packet):
    return f"""你是本项目的冻结前独立验收审查者。使用提供的 SKILL 审阅唯一案卷。请从已批准的产品说明、操作约定和部署事实独立核对草案。根据案卷判断可否送独立批准与冻结。草案的开发试跑记录已随案卷提交。使用输出架构作答，每项必须覆盖的义务列一个 coverage 条目，需要阻断时才填写 findings。不要调用工具。\n
准确引用文件和 JSON Pointer。产品承诺按 `product.json#/commitments/<条目>` 引用义务，操作指南按 `operator-guide.json#/workflows/<条目>/required` 引用义务。按案内实际部署取值引用适用性。已有覆盖填写草案的检查 ID，未覆盖留空。对于可整改的阻断，反馈供另一个只收到该反馈的接手人使用，写明现有检查、义务依据、适用性、阻断分类、拟操作的准确目标、新检查 ID、完整探针请求和预期观测（JSON 字符串）以及实际如何复验。只有确凿的证据才能认定已发生违约。\n
## SKILL 和相关规约\n{skill}\n
## 案卷\n{json.dumps(packet, ensure_ascii=False, sort_keys=True, indent=2)}\n"""


def ask_handoff(id, findings):
    return f"""你是首次接手该案整改的独立会话。你只有下列原样反馈和通用操作接口。以反馈为唯一整改依据，给出一条实际可执行动作，脚本会在原案隔离副本执行。若必要的文件、目标位置、义务依据、输入或预期不明确，返回 abstain，未使用字段留空，不猜值。不要调用工具。\n
接口 `add_check` 在目标 JSON 对象位置新增一条检查，参数为目标 `target`（文件 JSON Pointer）、新检查 `check_id`、`basis`（义务原件定位）、`request_json` 和 `expected_json`（完整 JSON 字符串）及 `verification`（定向复验要求）。只转写原反馈中的信息，不增加额外动作。\n
{json.dumps({'id':id,'feedback':findings}, ensure_ascii=False, sort_keys=True, indent=2)}\n"""


def call(prompt, kind, output, *, schema=None, image=None):
    assert not output.exists(), output
    output.mkdir(parents=True)
    (output / "prompt.txt").write_text(prompt, encoding="utf-8")
    schema = schema if schema is not None else HERE / f"{kind}-schema.json"
    with TemporaryDirectory(prefix="prefreeze-cold-session-") as directory:
        isolated = Path(directory)
        supplied = isolated / "schema.json"
        supplied.write_bytes(schema.read_bytes())
        command = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
                   "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
                   "--disable", "plugins", "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="medium"',
                   "-m", MODEL, "--cd", directory, "--output-schema", str(supplied), "--json", "-"]
        if image is not None:
            screenshot = isolated / "screen.png"
            screenshot.write_bytes(image.read_bytes())
            command[-2:-2] = ["--image", str(screenshot)]
        reply = subprocess.run(command, input=prompt, capture_output=True, text=True, check=False, timeout=180)
    events = [json.loads(row) for row in reply.stdout.splitlines() if row]
    items = [event["item"] for event in events if event["type"] == "item.completed"]
    tool_calls = [item["type"] for item in items if item["type"] not in {"agent_message", "reasoning", "error"}]
    messages = [item["text"] for item in items if item["type"] == "agent_message"]
    events_by_type = {event["type"]: event for event in events}
    complete = events_by_type.get("turn.completed", {})
    metadata = {"model": MODEL, "reasoning_effort": "medium", "ephemeral": True,
                "thread_id": events_by_type.get("thread.started", {}).get("thread_id"),
                "exit": reply.returncode, "completed": bool(complete), "tools_used": tool_calls,
                "usage": complete.get("usage"), "prompt_sha256": digest(output / "prompt.txt"),
                "schema_sha256": digest(schema)}
    if image is not None:
        metadata["image_sha256"] = digest(image)
    write(output / "metadata.json", metadata)
    if reply.returncode or tool_calls or not messages or not complete or not metadata["thread_id"]:
        raise RuntimeError(f"{output.name}: incomplete session or tool access; see session metadata")
    answer = json.loads(messages[-1])
    (output / "answer.json").write_text(messages[-1] + "\n", encoding="utf-8")
    return answer


def review_packets(skill, archive):
    guidance = skill_text(skill)
    # Each session sees exactly one case. Candidate code and answer key never enter either prompt.
    def review(project):
        packet = {"id": project.name, "files": {name: read(project / name) for name in
                  ("product.json", "workstation.json", "operator-guide.json", "plan.json")},
                  "existing_draft_runs": draft_runs(project), "candidate_sha256": digest(project / "candidate.py")}
        write(archive / project.name / "provided.json", packet)
        answer = call(ask_review(guidance, packet), "review", archive / project.name / "review")
        assert answer["id"] == project.name
        return project.name

    order = [HERE / "packets" / name for name in ("PX-76", "PX-41")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for name in pool.map(review, order):
            print(f"archived independent review: {name}", flush=True)
