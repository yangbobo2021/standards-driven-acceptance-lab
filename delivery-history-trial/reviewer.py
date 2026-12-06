"""Invoke a fresh, blinded and tool-free Codex session for each phase."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

REV = "89918d67acae6288b25cee618011cb428caeb417"
MODEL = "gpt-6.2-sol"
FILES = ("SKILL.md", "references/evidence-sufficiency.md", "references/verification-methods.md",
         "references/evidence-reuse.md", "references/release-scope.md", "references/assessment-record.md",
         "profiles/jrt-0364-2026.md", "profiles/wcag-2.2.md", "profiles/faa-ac-20-115d.md")

def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encoded(value))

def read(path):
    return json.loads(path.read_text())

def bundle(skill):
    return "\n\n".join(f"【{file}】\n" + subprocess.check_output(
        ["git", "-C", str(skill), "show", f"{REV}:{file}"], text=True) for file in FILES)

def s():
    return {"type": "string"}

def arr(items):
    return {"type": "array", "items": items}

def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

def enum(*values):
    return {"type": "string", "enum": list(values)}

ACTION = obj(obligation=s(), tool=s(), args_json=s(), destination=s(), assertion=s())
PLAN = obj(id=s(), scope_review=s(), freeze=enum("ready", "hold"),
           obligations=arr(obj(id=s(), source=s(), route=enum("new", "reuse", "missing"),
                               method=s(), acceptance=s(), original_evidence=s())),
           actions=arr(ACTION), reuse_reason=s(), open_before_execution=arr(s()))
STATUS = enum("pass", "fail", "insufficient_evidence")
REVIEW = obj(id=s(), decision=STATUS, authority=s(), checks=arr(obj(id=s(), status=STATUS,
             source=s(), evidence=arr(s()), reason=s())),
             findings=arr(obj(id=s(), obligation=s(), category=enum("behavior_violation", "code_defect",
                 "evidence_gap", "test_process"), first_break=enum("scope", "plan", "method", "execution", "evidence", "result"),
                 location=s(), basis=s(), observation=s(), fix=s(), retest=s())),
             actions=arr(ACTION), reuse=arr(s()), closure=arr(s()),
             release_authorization=enum("recorded", "not_recorded"))
HANDOFF = obj(id=s(), actions=arr(ACTION), blocked=arr(s()))

TASKS = {
    "plan": """你负责连续开发中的当前一轮验收指导。独立核对分散的标准配置、项目依据、变更和过去记录。写出适用义务、是否能冻结、方法和能判真假的断言。区分复用、重跑和开工前缺口。actions 是要尝试执行或补取的所有必要原件。使用项目工具，args_json 是严格 JSON 字符串，含实际执行参数；destination 是单一可写材料路径，按提交的工具索引；assertion 写操作之后实际预期。项目受控窗口限制和应验义务分别记录。其他组织级或未声明项不在本轮。""",
    "review": """你接手当前候选的技术审查。按所附 Skill，从原始依据逆向反查并逐项核对实际证据、计划、方法、断言、候选和环境。不因缺项已被计划人员识别就视为已验证。汇总全绿不能覆盖缺口。若实际行为已违约且其他义务也缺证，要全部写出。是否是代码 BUG 按实际归因所需材料决定。计划记录与原件不足时只支持其范围。对按时间传来的初审和复验写关闭关系；涉及上线授权，只有材料中实际凭据才能记录。输出 actions 要让新会话单独拿到本次反馈后可以在修复候选上完成补件和复验。给明确的 obligation 义务、tool、args_json（严格 JSON 字符串）、destination（恰好一个相对路径，无附加文字）、assertion（实际阈值和期望）。需要多个目标就分别写。scope 与案例材料的选定声明一致，表外管理审批由实验控制。""",
    "handoff": """你是从盲审意见接手补证的执行人。仅有反馈、修复候选标识和工具输入格式。转换每项可安全执行的整改为实际请求。不要从工具目录猜负荷、浏览器、无法确定的步骤或原触发条件。保留原验收和原始收据。args_json 是严格 JSON 字符串；destination 必须用明确的单一路径；缺影响执行的信息时在 blocked 指出，保留可以独立做的请求。本轮只取证，候选修复已经提交。""",
}
SCHEMAS = {"plan": PLAN, "review": REVIEW, "handoff": HANDOFF}

def ask(phase, packets, guidance, directory, key):
    directory.mkdir(parents=True, exist_ok=True)
    received = encoded(packets)
    prompt = (TASKS[phase] + "\n材料全在输入内，请直接返回 JSON，无需调用工具。\n\n"
              + guidance + "\n\n【本轮材料】\n" + received)
    write(directory / f"{key}.input.json", packets)
    with TemporaryDirectory(prefix="lifecycle-codex-") as temp:
        shape = Path(temp) / "schema.json"
        write(shape, obj(cases=arr(SCHEMAS[phase])))
        command = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
                   "--skip-git-repo-check", "--sandbox", "read-only", "--disable", "shell_tool",
                   "--disable", "unified_exec", "--disable", "apps", "--disable", "plugins",
                   "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="medium"',
                   "-m", MODEL, "--cd", temp, "--output-schema", str(shape), "--json", "-"]
        for trial in range(1, 3):
            try:
                proc = subprocess.run(command, input=prompt, text=True, capture_output=True, timeout=240)
                events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
                items = [e["item"] for e in events if e.get("type") == "item.completed"]
                messages = [i["text"] for i in items if i["type"] == "agent_message"]
                tools = [i["type"] for i in items if i["type"] not in ("reasoning", "agent_message", "error")]
                done = [e for e in events if e.get("type") == "turn.completed"]
                if proc.returncode or tools or not messages or not done:
                    raise ValueError(f"exit={proc.returncode}, tools={tools}, completion={bool(done)}")
                reply = json.loads(messages[-1])
                if sorted(r["id"] for r in reply["cases"]) != sorted(p["id"] for p in packets):
                    raise ValueError("reply omitted or duplicated a case")
                write(directory / f"{key}.json", reply)
                write(directory / f"{key}.meta.json", {"model": MODEL, "attempt": trial, "tools": tools,
                      "usage": done[-1].get("usage"),
                      "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                      "guidance_sha256": sha256(guidance.encode()).hexdigest(),
                      "input_sha256": sha256(received.encode()).hexdigest()})
                return {row["id"]: row for row in reply["cases"]}
            except (ValueError, subprocess.TimeoutExpired) as error:
                write(directory / f"{key}.attempt-{trial}.json", {"error": str(error)})
    raise RuntimeError(f"{key} did not produce a valid review")
