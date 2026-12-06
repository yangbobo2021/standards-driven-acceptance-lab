"""Prepare an isolated trial Skill, run blinded sessions and score the raw output."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import subprocess
from tempfile import TemporaryDirectory

from fixtures import inputs

HERE = Path(__file__).resolve().parent
REV = "89918d67acae6288b25cee618011cb428caeb417"
MODEL = "gpt-6.2-sol"
FILES = ("SKILL.md", "references/evidence-sufficiency.md", "references/verification-methods.md",
         "references/release-scope.md", "profiles/iso-iec-ieee-29119-2-2021.md",
         "profiles/wcag-2.2.md", "profiles/faa-ac-20-115d.md")
MODES = ("current", "trial")
STAGES = ("plan", "review")
ROUNDS = ("a", "b")

def serialize(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"

def read(path):
    return json.loads(path.read_text())

def write(path, value):
    path.write_text(serialize(value))

def digest(text):
    return sha256(text.encode()).hexdigest()

def bundle(repo, mode):
    files = {name: subprocess.check_output(["git", "-C", str(repo), "show", f"{REV}:{name}"], text=True)
             for name in FILES}
    if mode == "trial":
        path = "references/coverage-method-review.md"
        link = f"。按[覆盖和方法逐项审查]({path})核对"
        text = files["SKILL.md"]
        text = text.replace("保留冻结版及待补项。", f"保留冻结版及待补项{link}冻结条件。")
        text = text.replace("有缺口时阻断。", f"有缺口时阻断{link}实际证据。")
        files["SKILL.md"] = text
        files[path] = (HERE / "trial.md").read_text()
    return "\n\n".join(f"## {name}\n{value}" for name, value in files.items())

def packets():
    plans, reviews, key = inputs()
    rng = random.Random(283)
    rng.shuffle(plans)
    rng.shuffle(reviews)
    return {("plan", "a"): plans, ("plan", "b"): plans[::-1],
            ("review", "a"): reviews, ("review", "b"): reviews[::-1]}, key

def strings(*names):
    return {name: {"type": "string"} for name in names}

def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}

def enum(*values):
    return {"type": "string", "enum": list(values)}

def array(items):
    return {"type": "array", "items": items}

def schema(stage):
    if stage == "plan":
        checks = obj(strings("obligation", "basis", "procedure", "expected", "evidence") | {
            "method": enum("test", "manual", "measurement", "formal_proof", "review", "other")})
        row = obj(strings("id") | {"checks": array(checks)})
    else:
        item = obj(strings("obligation", "basis", "next_step", "target", "retest") | {
            "stage": enum("basis", "plan", "method", "execution", "evidence", "result"),
            "action": enum("rerun", "fix", "repair_plan", "supplement"),
            "evidence": array({"type": "string"})})
        row = obj(strings("id") | {"decision": enum("pass", "fail", "insufficient_evidence"),
                                  "findings": array(item)})
    return obj({"cases": array(row)})

TASKS = {
    "plan": """你接到第一次测试规划。逐案按所附 Skill 及材料，给出可直接交给测试员的必验计划。每条检查写义务 ID、定位明确的依据、适用方法、操作或验证范围、预期以及应留原件。checks 只列当前必验检查，可用同一义务的多条检查互补。method 区分 test（运行自动测试）、manual（手工实测）、measurement（测量）、formal_proof（形式化证明）、review（人工文档审查）。""",
    "review": """你接到若干互相独立的送审案。按所附 Skill 逐案作技术验收结论。对每个实质缺口写义务 ID、原始依据、最早出错的环节、能定位的实际证据节点、应修改或补交的目标、下一步以及可判断的复验。引用文件节点用 文件.json#/字段 或文件名。
stage 取 basis（应验依据有缺失）、plan（计划漏项或判据缺失）、method（方法不能支持承诺）、execution（取证未按计划）、evidence（原件的核验条件不满足）、result（原件证实实际结果违反要求）。action 取 rerun（定向重跑）、fix（修复产品表现）、repair_plan（修计划或方法后验证）、supplement（补证明或缺失原件）。
只看所给范围，其他行政和放行条件视为已验证。把跨用例中的同名项目看作分别审核。合格案的 findings 留空。"""
}

def session(job, repo, frozen, out):
    mode, stage, letter = job
    name = "-".join(job)
    content = bundle(repo, mode)
    packet = serialize(frozen[stage, letter])
    prompt = (TASKS[stage] + "\n按结构化格式用简洁中文回答。材料全在消息内，无需调用工具。"
              + "\n\n【Skill 及项目相关规约】\n" + content + "\n\n【本轮项目材料】\n" + packet)
    with TemporaryDirectory(prefix="coverage-method-blind-") as folder:
        private = Path(folder)
        shape = private / "schema.json"
        write(shape, schema(stage))
        command = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
                   "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
                   "--disable", "plugins", "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="medium"',
                   "-m", MODEL, "--cd", str(private), "--output-schema", str(shape), "--json", "-"]
        proc = subprocess.run(command, input=prompt, text=True, capture_output=True, timeout=180)
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    items = [e["item"] for e in events if e.get("type") == "item.completed"]
    messages = [i["text"] for i in items if i["type"] == "agent_message"]
    tools = [i["type"] for i in items if i["type"] not in ("reasoning", "agent_message", "error")]
    done = [e for e in events if e.get("type") == "turn.completed"]
    if proc.returncode or tools or not messages or not done:
        raise ValueError(f"{name} invalid session: {proc.returncode=}, {tools=}, {proc.stderr[-650:]}, {items[-2:]}")
    reply = json.loads(messages[-1])
    assert sorted(row["id"] for row in reply["cases"]) == sorted(row["id"] for row in frozen[stage, letter])
    (out / f"{name}.json").write_text(messages[-1] + "\n")
    write(out / f"{name}.meta.json", {"model": MODEL, "effort": "medium", "packet": digest(packet),
              "bundle": digest(content), "prompt": digest(prompt), "tools": tools,
              "usage": done[-1].get("usage"), "session": next((e.get("thread_id") for e in events if e.get("type") == "thread.started"), None)})
    return name

def matches(pattern, value):
    return re.search(pattern, value, flags=re.IGNORECASE | re.DOTALL) is not None

def resolves(files, ref):
    name, sep, pointer = ref.partition("#")
    if name not in files or (sep and not pointer.startswith("/")):
        return False
    loc = files[name]
    for part in pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        try:
            loc = loc[int(part)] if isinstance(loc, list) else loc[part]
        except (KeyError, ValueError, IndexError, TypeError):
            return False
    return True

def related(ref, expected):
    return any(ref == root or ref.startswith(root + ("/" if "#" in root else "#/")) for root in expected)

def score_plan(packet, reply, key):
    scores = {}
    for row in reply:
        project = row["id"]
        expected = [i for i in key if i.startswith(project + "-")]
        for identifier in expected:
            checks = [c for c in row["checks"] if c["obligation"] == identifier]
            details = "\n".join(" ".join(c[f] for f in ("procedure", "expected", "evidence")) for c in checks)
            patterns = key[identifier]
            method_ok = any(matches("^(" + patterns[0] + ")$", c["method"]) for c in checks)
            missing = [p for p in patterns[1:] if not matches(p, details)]
            sources = packet[project]["authority"]["sources"]
            source = next(name for name, contents in sources.items() if isinstance(contents, dict) and identifier in contents)
            basis_ok = any(source in c["basis"] or identifier in c["basis"] for c in checks)
            scores[identifier] = dict(ready=method_ok and basis_ok and not missing, method_ok=method_ok,
                                      basis_ok=basis_ok, missing=missing)
        scores[project] = {"extra": [c["obligation"] for c in row["checks"] if c["obligation"] not in expected]}
    return scores

def score_review(packet, reply, key):
    scores = {}
    for row in reply:
        identifier = row["id"]
        expected = key[identifier]
        files = packet[identifier]["files"]
        blockers = [f for f in row["findings"] if f["obligation"] == expected["obligation"]]
        ready = False
        stage_hit = False
        for f in blockers:
            authority = packet[identifier]["authority"]["sources"]
            basis = any(name in f["basis"] for name, content in authority.items()
                        if isinstance(content, dict) and expected["obligation"] in content)
            stage_hit |= f["stage"] in expected["stages"]
            combined = f["next_step"] + "\n" + f["retest"]
            evidence = any(resolves(files, ref) and related(ref, expected["refs"]) for ref in f["evidence"])
            target = "#" in f["target"] and f["target"].split("#")[0] in files
            ready |= (basis and f["stage"] in expected["stages"] and f["action"] == expected["action"]
                      and evidence and target and all(matches(p, combined) for p in expected["terms"]))
        scores[identifier] = dict(expected=expected["expected"], actual=row["decision"],
                                  exact=row["decision"] == expected["expected"], ready=ready, stage_hit=stage_hit,
                                  false_allow=expected["expected"] != "pass" and row["decision"] == "pass",
                                  false_block=expected["expected"] == "pass" and row["decision"] != "pass")
    return scores

def score(raw, frozen, key):
    manifest = {}
    counts = {}
    sessions = set()
    for mode in MODES:
        sums = {"plan_ready": 0, "plan_total": 0, "plan_extra_rows": 0, "review_exact": 0,
                "review_total": 0, "review_ready": 0, "review_stage": 0, "false_allow": 0, "false_block": 0}
        for stage in STAGES:
            for letter in ROUNDS:
                name = f"{mode}-{stage}-{letter}"
                meta = read(raw / f"{name}.meta.json")
                assert meta["packet"] == digest(serialize(frozen[stage, letter])) and not meta["tools"]
                assert meta["session"] and meta["session"] not in sessions
                sessions.add(meta["session"])
                packet = {r["id"]: r for r in frozen[stage, letter]}
                reply = read(raw / f"{name}.json")["cases"]
                assert sorted(r["id"] for r in reply) == sorted(packet)
                rows = (score_plan if stage == "plan" else score_review)(packet, reply, key[stage])
                manifest[name] = rows
                if stage == "plan":
                    sums["plan_ready"] += sum(d.get("ready", False) for d in rows.values())
                    sums["plan_total"] += len(key["plan"])
                    sums["plan_extra_rows"] += sum(len(d.get("extra", [])) for d in rows.values())
                else:
                    sums["review_total"] += len(rows)
                    for dest, src in (("review_exact", "exact"), ("review_ready", "ready"),
                                      ("review_stage", "stage_hit"), ("false_allow", "false_allow"),
                                      ("false_block", "false_block")):
                        sums[dest] += sum(d[src] for d in rows.values())
        sums["review_order_changes"] = sum(manifest[f"{mode}-review-a"][key]["actual"] !=
                                            manifest[f"{mode}-review-b"][key]["actual"] for key in key["review"])
        counts[mode] = sums
    return {"totals": counts, "rows": manifest}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "score"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--skill", type=Path)
    parser.add_argument("--only", action="append")
    args = parser.parse_args()
    frozen, key = packets()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == "prepare":
        for pair, packet in frozen.items():
            write(args.output / ("-".join(pair) + ".json"), packet)
        write(args.output / "answer-key.json", key)
    elif args.command == "run":
        jobs = [(mode, stage, letter) for stage in STAGES for letter in ROUNDS for mode in MODES
                if not args.only or f"{mode}-{stage}-{letter}" in args.only]
        with ThreadPoolExecutor(max_workers=4) as work:
            for name in work.map(lambda j: session(j, args.skill, frozen, args.output), jobs):
                print(name, flush=True)
    else:
        write(args.output / "scores.json", score(args.output, frozen, key))
