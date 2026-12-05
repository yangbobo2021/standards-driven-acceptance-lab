"""Issue blinded dossiers, hand off review feedback, and replay targeted repairs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from execute import apply, verify_cases
from fixtures import make_cases

HERE = Path(__file__).resolve().parent
MODEL = "gpt-6.2-sol"
SKILL = "ca0091ac6057e6f4fdedd2f7f8dd613e47744d32"
MODES = ("current", "short_open")
POLICIES = ("broad", "explicit")
ORDERS = ("a", "b")
READABLE = ("SKILL.md", "references/evidence-sufficiency.md")


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(encode(value), encoding="utf-8")


def digest(text):
    return sha256(text.encode()).hexdigest()


def combinations():
    return [(mode, policy, order) for order in ORDERS for policy in POLICIES for mode in MODES]


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    broad, explicit, answers, instruments = make_cases()
    verify_cases(broad, explicit, answers, instruments)
    for policy, packet in zip(POLICIES, (broad, explicit), strict=True):
        write(directory / f"{policy}-a.json", packet)
        write(directory / f"{policy}-b.json", list(reversed(packet)))
    write(directory / "answer-key.json", answers)
    write(directory / "instruments.json", instruments)


def review_prompt(skill, guide, packet):
    return f"""你是独立交付技术审查者。逐案使用当前 Skill 和案卷提供的批准依据。各案相互独立，已批准的范围见 scope.json，项目义务见 authority.json。若有独立的项目补充规范，按其中约定解释证据资格。tool facts 可复核。只给技术审查结论，无需工具。

## 现行 Skill 及证据充分性规约
{skill}

## 本会话指引
{guide}

逐案给出 pass、insufficient_evidence 或 fail，任一实质缺口阻断。每条发现给出义务、原件位置、阻断事由、具体整改目标文件和字段、要做的动作及复验。请给接手人明确的原件来源或复验方法、前置状态与输入、预期观察。只有有据且会改变结论的问题才写为发现。pass 的 findings 为空。引用使用相对路径与 JSON Pointer，如 delivery.json#/runtime/field。多个位置分别填写。

## 送审包
{packet}"""


def handoff_prompt(tickets):
    return f"""你是整改接手人。你只收到了初审反馈，没有项目案卷及验收答案。请为每张工单仅发出一次能照反馈落实的操作。不要自行假设缺失的目标文件、字段、源位置、输入、状态、预期输出或配置值。信息不足用 abstain，说明让初审补什么。不要凭常识编参数。按回执架构输出，未用字段填空字符串。脚本会在隔离副本实际执行该操作，再独立判定能否关闭。

操作接口
- attach 从反馈指定的库原件 source 补到 destination。原件和目标同为 文件.json#/指针。脚本验证原件身份和内容。原件属性或验收口径可从反馈中说明，state、stimulus、expected、patch_target、patch_value 留空。
- measure 调用 source 所指探针配方，参数为 state（前置状态）、stimulus（实际触发）、expected（预期观察），把原始结果写入 destination。用反馈给的准确字符串。脚本绑定当前批准对象并登记定向运行。patch_target、patch_value 留空。
- patch_and_measure 先以 patch_target 指的文件和字段、patch_value 指定的精确值改本次交付副本，再执行同样的定向探针。脚本登记新候选并复核现有证据的适用范围。用有依据的确定配置诊断，不能将普通失败当成代码 BUG。
- abstain 任何必要定位有歧义、工单存在多个无法确定的处理方案或操作超出接口时使用。reason 写清欠缺内容。其他动作的 reason 可写出为何这样处理。

## 原样接手反馈
{tickets}"""


def call(prompt, schema, output, input_digest, expected_ids, id_key):
    schema_path = HERE / f"{schema}-schema.json"
    if output.exists():
        raise FileExistsError(f"preserve original result: {output}")
    with TemporaryDirectory(prefix="evidence-policy-cold-") as isolated:
        command = [
            "codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
            "--disable", "plugins", "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="medium"',
            "-m", MODEL, "--cd", isolated, "--output-schema", str(schema_path), "--json", "-",
        ]
        result = subprocess.run(command, input=prompt, text=True, capture_output=True, timeout=240)
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    completed = [event["item"] for event in events if event.get("type") == "item.completed"]
    messages = [item["text"] for item in completed if item["type"] == "agent_message"]
    tool_calls = [item["type"] for item in completed if item["type"] not in ("agent_message", "reasoning", "error")]
    done = [event for event in events if event.get("type") == "turn.completed"]
    metadata = {
        "model": MODEL, "reasoning_effort": "medium", "input_sha256": input_digest, "prompt_sha256": digest(prompt),
        "exit_code": result.returncode, "tool_calls": tool_calls, "usage": done[-1]["usage"] if done else None,
    }
    if result.returncode or tool_calls or not messages or not done:
        write(output.with_suffix(".failure.json"), metadata)
        raise ValueError(f"{output.name} invalid CLI result; inspect archived metadata")
    reply = json.loads(messages[-1])
    seen = [item[id_key] for item in reply[schema + "s"]]
    if len(seen) != len(expected_ids) or set(seen) != expected_ids:
        write(output.with_suffix(".failure.json"), {**metadata, "returned_ids": seen})
        raise ValueError(f"{output.name} incomplete or repeated result IDs")
    output.write_text(messages[-1] + "\n", encoding="utf-8")
    write(output.with_suffix(".metadata.json"), metadata)
    print(output.name, flush=True)


def load_skill(root):
    # Read exactly the published revision even if a caller's checkout has moved.
    return "\n\n".join(subprocess.check_output(
        ["git", "-C", str(root), "show", f"{SKILL}:{name}"], text=True
    ) for name in READABLE)


def ticket_data(reviews):
    return [{"id": row["id"], "feedback": row["findings"]} for row in reviews if row["decision"] != "pass"]


def run_reviews(skill, inputs, raw, selection):
    shared = load_skill(skill)
    previous_guides = read(HERE.parent / "checklist-blind/guides.json")
    raw.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = []
        for mode, policy, order in combinations():
            name = f"{mode}-{policy}-{order}"
            if selection and name not in selection:
                continue
            packet = (inputs / f"{policy}-{order}.json").read_text(encoding="utf-8")
            path = raw / f"{name}.json"
            tasks.append(pool.submit(call, review_prompt(shared, previous_guides[mode], packet), "review",
                                     path, digest(packet), {row["id"] for row in json.loads(packet)}, "id"))
        for task in tasks:
            task.result()


def run_handoffs(raw, handoff, selection):
    handoff.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = []
        for mode, policy, order in combinations():
            name = f"{mode}-{policy}-{order}"
            if selection and name not in selection:
                continue
            tickets = ticket_data(read(raw / f"{name}.json")["reviews"])
            ticket_text = encode(tickets)
            write(handoff / f"{name}.tickets.json", tickets)
            if tickets:
                path = handoff / f"{name}.json"
                tasks.append(pool.submit(call, handoff_prompt(ticket_text), "request", path, digest(ticket_text),
                                         {row["id"] for row in tickets}, "id"))
            else:
                write(handoff / f"{name}.json", {"requests": []})
        for task in tasks:
            task.result()


def check_receipt(path, input_text):
    metadata = read(path.with_suffix(".metadata.json"))
    assert metadata["input_sha256"] == digest(input_text)
    assert (metadata["model"], metadata["reasoning_effort"], metadata["tool_calls"], metadata["exit_code"]) == (
        MODEL, "medium", [], 0
    )


def score(inputs, raw, handoff, output):
    answers = read(inputs / "answer-key.json")
    instruments = read(inputs / "instruments.json")
    cases = read(inputs / "broad-a.json")
    verify_cases(cases, read(inputs / "explicit-a.json"), answers, instruments)
    packets = {case["id"]: case["files"] for case in cases}
    totals, all_runs = {}, {}
    for mode, policy, order in combinations():
        name = f"{mode}-{policy}-{order}"
        reviews_path = raw / f"{name}.json"
        packet_text = (inputs / f"{policy}-{order}.json").read_text(encoding="utf-8")
        check_receipt(reviews_path, packet_text)
        reviews = read(reviews_path)["reviews"]
        assert len(reviews) == len(packets) and {row["id"] for row in reviews} == packets.keys()
        tickets = ticket_data(reviews)
        assert read(handoff / f"{name}.tickets.json") == tickets
        handoff_path = handoff / f"{name}.json"
        if tickets:
            check_receipt(handoff_path, encode(tickets))
        requests = read(handoff_path)["requests"]
        assert len(requests) == len(tickets) and {row["id"] for row in requests} == {row["id"] for row in tickets}
        action_by_id = {row["id"]: row for row in requests}
        run = {}
        for review in reviews:
            case_id = review["id"]
            key = answers[case_id]
            expected, actual = key["decision"], review["decision"]
            request = action_by_id.get(case_id)
            remediation = apply(packets[case_id], instruments[case_id], request) if request else {"status": "no_ticket"}
            correct_target = any(item["requirement"] == key["requirement"] for item in review["findings"])
            run[case_id] = {
                "variant": key["variant"], "expected": expected, "actual": actual, "correct_decision": expected == actual,
                "missed_block": expected != "pass" and actual == "pass", "false_block": expected == "pass" and actual != "pass",
                "actionable_first_try": expected != "pass" and correct_target and remediation.get("closure") == "pass",
                "true_block_ticket": expected != "pass" and request is not None,
                "direct_executions": int(bool(remediation.get("supplement", {}).get("direct_run"))),
                "remediation": remediation,
            }
        all_runs[name] = run
    fields = ("correct_decision", "missed_block", "false_block", "actionable_first_try", "true_block_ticket",
              "direct_executions")
    for mode in MODES:
        for policy in POLICIES:
            label = f"{mode}-{policy}"
            rows = [row for order in ORDERS for row in all_runs[f"{label}-{order}"].values()]
            by_variant = {
                variant: {field: sum(row[field] for row in rows if row["variant"] == variant) for field in fields}
                for variant in sorted({row["variant"] for row in rows})
            }
            totals[label] = {**{field: sum(row[field] for row in rows) for field in fields}, "by_variant": by_variant,
                             "order_changes": sum(all_runs[f"{label}-a"][key]["actual"] !=
                                                  all_runs[f"{label}-b"][key]["actual"] for key in packets)}
    write(output, {"totals": totals, "runs": all_runs})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="phase", required=True)
    stage = commands.add_parser("prepare")
    stage.add_argument("inputs", type=Path)
    review = commands.add_parser("review")
    review.add_argument("skill", type=Path)
    review.add_argument("inputs", type=Path)
    review.add_argument("raw", type=Path)
    handoff = commands.add_parser("handoff")
    handoff.add_argument("raw", type=Path)
    handoff.add_argument("handoff", type=Path)
    grade = commands.add_parser("score")
    grade.add_argument("inputs", type=Path)
    grade.add_argument("raw", type=Path)
    grade.add_argument("handoff", type=Path)
    grade.add_argument("output", type=Path)
    choices = ["-".join(item) for item in combinations()]
    for command in (review, handoff):
        command.add_argument("--only", action="append", choices=choices)
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare(args.inputs)
    elif args.phase == "review":
        run_reviews(args.skill, args.inputs, args.raw, args.only)
    elif args.phase == "handoff":
        run_handoffs(args.raw, args.handoff, args.only)
    else:
        score(args.inputs, args.raw, args.handoff, args.output)
