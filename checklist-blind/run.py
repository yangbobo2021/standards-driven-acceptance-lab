"""Build blinded review prompts, run a fixed review matrix, and score it."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from fixtures import make_cases, verify_controls


HERE = Path(__file__).resolve().parent
SKILL_COMMIT = "ca0091ac6057e6f4fdedd2f7f8dd613e47744d32"
MODEL = "gpt-6.2-sol"
MODES = ("current", "long", "short_open")


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value):
    return sha256(value.encode()).hexdigest()


def prepare(output):
    output.mkdir(parents=True, exist_ok=True)
    cases, key = make_cases()
    verify_controls(cases, key)
    write(output / "packet-a.json", cases)
    write(output / "packet-b.json", list(reversed(cases)))
    write(output / "answer-key.json", key)


def build_prompt(skill_text, guidance, packet):
    return f"""你是以下各自独立项目的交付技术审查者。按所附 Skill 与本轮指引逐案判断。所有材料随本消息提供，直接作答，无需调用工具或查找其他文件。各项目的 authority.json 为批准依据，scope.json 确认候选、运行和交付材料属于同一受审范围。script_facts 是同一机械检查器给出的事实。将逐案发布授权视为独立步骤，只判断技术通过。

## 共用 Skill 原文
{skill_text}

## 本轮审查指引
{guidance}

## 交付约定
逐案返回结构化决定。`fail` 为证据直接证明违约，`insufficient_evidence` 为所需证明仍缺。无已证实或未决的实质阻断时填 `pass`，发现列表为空。每条发现给出项目义务 ID、影响结论的事实及证据、下一步动作、准确的待修改或待补件目标、变更指令和复验条件。证据和目标用案内 `文件.json#/字段` 或文件本身表示，提交 JSON 指针按案内原字段名称书写。缺一个字段时可指向待新增位置。复验说明写出涉及的输入或状态及可判断的预期结果。不同位置导致同一异常时，解释确实相关的证据即可。保持简洁。

## 同批案卷
{packet}
"""


def review(run, skill_text, guides, inputs, raw):
    mode, round_name = run
    packet = (inputs / f"packet-{round_name}.json").read_text(encoding="utf-8")
    prompt = build_prompt(skill_text, guides[mode], packet)
    name = f"{mode}-{round_name}"
    with TemporaryDirectory(prefix="acceptance-blind-") as private:
        command = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
                   "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
                   "--disable", "plugins", "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="medium"',
                   "-m", MODEL, "--cd", private, "--output-schema", str(HERE / "schema.json"), "--json", "-"]
        proc = subprocess.run(command, input=prompt, text=True, capture_output=True, check=False, timeout=130)
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    items = [event["item"] for event in events if event.get("type") == "item.completed"]
    messages = [item["text"] for item in items if item["type"] == "agent_message"]
    done = [event for event in events if event.get("type") == "turn.completed"]
    tools = [item["type"] for item in items if item["type"] not in ("reasoning", "agent_message", "error")]
    metadata = {"model": MODEL, "reasoning_effort": "medium", "packet_sha256": digest(packet), "prompt_sha256": digest(prompt),
                "exit_code": proc.returncode, "tool_calls": tools, "usage": done[-1].get("usage") if done else None}
    write(raw / f"{name}.metadata.json", metadata)
    if proc.returncode or not messages or not done or tools:
        raise ValueError(f"{name} invalid review: exit={proc.returncode}, messages={len(messages)}, tools={tools}")
    reply = json.loads(messages[-1])
    expected_ids = {case["id"] for case in json.loads(packet)}
    seen = [row["id"] for row in reply["reviews"]]
    if len(seen) != len(expected_ids) or set(seen) != expected_ids:
        raise ValueError(f"{name} did not cover the exact blinded packet")
    (raw / f"{name}.json").write_text(messages[-1] + "\n", encoding="utf-8")
    return name


def run_reviews(skill, input_dir, raw, selection):
    head = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if head != SKILL_COMMIT:
        raise ValueError("use the frozen Skill version")
    raw.mkdir(parents=True, exist_ok=True)
    skill_text = "\n\n".join((skill / name).read_text(encoding="utf-8") for name in
                               ("SKILL.md", "references/evidence-sufficiency.md"))
    guides = read(HERE / "guides.json")
    a, b = (read(input_dir / f"packet-{letter}.json") for letter in "ab")
    if a != list(reversed(b)):
        raise ValueError("blind packets differ beyond order")
    rounds = [(mode, letter) for letter in "ab" for mode in MODES if not selection or f"{mode}-{letter}" in selection]
    with ThreadPoolExecutor(max_workers=3) as executor:
        tasks = [executor.submit(review, run, skill_text, guides, input_dir, raw) for run in rounds]
        for task in tasks:
            print(task.result(), flush=True)


def valid_ref(case, ref):
    file, sep, pointer = ref.partition("#")
    if file not in case["files"]:
        return False
    item = case["files"][file]
    if not sep:
        return True
    if not pointer.startswith("/"):
        return False
    for key in pointer.split("/")[1:]:
        key = key.replace("~1", "/").replace("~0", "~")
        if isinstance(item, dict) and key in item:
            item = item[key]
        elif isinstance(item, list) and key.isdecimal() and int(key) < len(item):
            item = item[int(key)]
        else:
            return False
    return True


def scoped_ref(ref, scopes):
    return any(ref == anchor or ref.startswith(anchor + ("/" if "#" in anchor else "#/")) for anchor in scopes)


def measure(case, answer, review):
    actual = review["decision"]
    goal = answer["decision"]
    has_fault = goal != "pass"
    found, ready, unmatched = False, False, 0
    for item in review["findings"]:
        hit = has_fault and item["requirement"] == answer["requirement"] and any(
            valid_ref(case, ref) and scoped_ref(ref, answer["evidence"]) for ref in item["evidence"])
        if not hit:
            unmatched += 1
            continue
        found = True
        target = item["target"]
        exact_insertion = target in answer["targets"] and valid_ref(case, target.rsplit("/", 1)[0].rstrip("#"))
        retest = item["retest"].replace("−", "-").replace("－", "-")
        ready |= (item["action"] == answer["action"] and scoped_ref(target, answer["targets"]) and
                  (valid_ref(case, target) or exact_insertion) and bool(item["change"].strip()) and
                  all(re.search(pattern, retest, flags=re.IGNORECASE | re.DOTALL) for pattern in answer["retest_patterns"]))
    return {"variant": answer["variant"], "expected": goal, "actual": actual, "missed_release_block": has_fault and actual == "pass",
            "false_block": not has_fault and actual != "pass", "exact_decision": actual == goal,
            "matched": found, "extra_found": answer["variant"] == "extra" and found,
            "actionable": ready, "unmatched_findings": unmatched}


def score(input_dir, raw, output):
    cases = {row["id"]: row for row in read(input_dir / "packet-a.json")}
    truth = read(input_dir / "answer-key.json")
    verify_controls(list(cases.values()), truth)
    per_run, totals = {}, {}
    for mode in MODES:
        for letter in "ab":
            name = f"{mode}-{letter}"
            seen = read(raw / f"{name}.json")["reviews"]
            if len(seen) != len(cases) or {item["id"] for item in seen} != cases.keys():
                raise ValueError(f"incomplete or repeated review IDs in {name}")
            expected_digest = digest((input_dir / f"packet-{letter}.json").read_text(encoding="utf-8"))
            meta = read(raw / f"{name}.metadata.json")
            if meta["packet_sha256"] != expected_digest or meta["tool_calls"] or meta["exit_code"]:
                raise ValueError(f"input or isolation check failed in {name}")
            per_run[name] = {row["id"]: measure(cases[row["id"]], truth[row["id"]], row) for row in seen}
        rows = [item for letter in "ab" for item in per_run[f"{mode}-{letter}"].values()]
        fields = ("missed_release_block", "false_block", "exact_decision", "matched", "extra_found", "actionable", "unmatched_findings")
        totals[mode] = {key: sum(row[key] for row in rows) for key in fields}
        totals[mode]["order_decision_changes"] = sum(per_run[f"{mode}-a"][key]["actual"] != per_run[f"{mode}-b"][key]["actual"]
                                                     for key in cases)
    write(output, {"totals": totals, "per_run": per_run})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    stage = commands.add_parser("prepare")
    stage.add_argument("inputs", type=Path)
    execute = commands.add_parser("review")
    execute.add_argument("skill", type=Path)
    execute.add_argument("inputs", type=Path)
    execute.add_argument("raw", type=Path)
    execute.add_argument("--only", action="append", choices=[f"{mode}-{letter}" for mode in MODES for letter in "ab"])
    grade = commands.add_parser("score")
    grade.add_argument("inputs", type=Path)
    grade.add_argument("raw", type=Path)
    grade.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.inputs)
    elif args.command == "review":
        run_reviews(args.skill, args.inputs, args.raw, args.only)
    else:
        score(args.inputs, args.raw, args.output)
