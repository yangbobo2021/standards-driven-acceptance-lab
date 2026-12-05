"""Freeze cases, execute the gate, and audit blind review outputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from fixtures import DOMAINS, build_case, digest, make_cases
from gate import gate, load, local_plan_check

HERE = Path(__file__).resolve().parent
MODEL = "gpt-6.2-sol"
SKILL = "ca0091ac6057e6f4fdedd2f7f8dd613e47744d32"
ORDERS = ("a", "b")
MODES = ("current", "source_first")


def encode(value):
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def write(path, value):
    path.write_text(encode(value), encoding="utf-8")


def source_projection(cases):
    keys = ("id", "project", "sources", "inventory")
    return [{key: case[key] for key in keys} for case in cases]


def prepare(out):
    out.mkdir(parents=True, exist_ok=True)
    cases, approved, truth = make_cases()
    for order in ORDERS:
        rows = cases if order == "a" else list(reversed(cases))
        write(out / f"packets-{order}.json", rows)
        write(out / f"sources-{order}.json", source_projection(rows))
    write(out / "approved.json", approved)
    write(out / "key.json", truth)
    # Ready-to-run single-case examples use the same byte values as the scored packets.
    for variant in ("complete", "baseline_omission", "joint_state_omission"):
        item = next(case for case in cases if case["project"] == DOMAINS[0]["name"] and truth[case["id"]]["variant"] == variant)
        write(out / f"example-{variant}.json", item)
        write(out / f"approval-{variant}.json", approved[item["id"]])


def check_expected(result, decision, code=None):
    assert result["decision"] == decision, result
    if code is not None:
        assert any(finding["code"] == code for finding in result["findings"]), result
    return result


def targeted_controls():
    results = {}
    for domain in DOMAINS:
        case, approval, key = build_case(domain, "complete")
        core, extra = key["main"], key["extra"]
        appendix = domain["appendix"]
        critical = key["critical_state"]
        local = {}

        def test(name, bundle, trusted, expected_code):
            local[name] = check_expected(gate(bundle, trusted), "insufficient_evidence", expected_code)

        changed = deepcopy(case)
        changed["sources"].pop(appendix)
        test("linked_source_missing", changed, approval, "source_missing_or_changed")
        changed = deepcopy(case)
        changed["sources"][appendix]["s2"] += "（送审者自行标成资料性。）"
        test("source_changed_after_freeze", changed, approval, "source_missing_or_changed")
        changed = deepcopy(case)
        changed.pop("inventory")
        test("deployed_inventory_unavailable", changed, approval, "inventory_missing_or_changed")
        changed = deepcopy(case)
        changed["inventory"]["entry_points"].remove(domain["entry"])
        test("deployment_changed_after_freeze", changed, approval, "inventory_missing_or_changed")
        changed = deepcopy(case)
        changed["receipts"][-1]["observed"] = "edited-result"
        test("raw_capture_edited_afterwards", changed, approval, "unauthenticated_receipts")
        test("only_submitted_baseline_available", case, None, "approval_missing")

        changed, incomplete, _ = build_case(domain, "baseline_omission")
        incomplete["obligations"].pop(extra)
        test("approved_index_loses_mapped_obligation", changed, incomplete, "source_unit_unresolved")
        changed, incomplete, _ = build_case(domain, "joint_state_omission")
        incomplete["obligations"][core]["checks"] = [cell for cell in incomplete["obligations"][core]["checks"]
                                                      if cell["state"] != critical]
        test("approved_all_reachable_matrix_misses_one_cell", changed, incomplete, "approved_scope_inconsistent")
        changed = deepcopy(case)
        changed["plan"][core][-1]["expected"] = "runner-always-green"
        test("green_assertion_uses_wrong_expected_value", changed, approval, "plan_assertion_mismatch")
        incomplete = deepcopy(approval)
        incomplete["unresolved_objections"] = [{"reference": domain["appendix"] + "#/s2", "requirement": extra}]
        test("unresolved_grounded_objection", case, incomplete, "open_material_objection")
        changed = deepcopy(case)
        changed["baseline"][extra]["source"] = []
        test("obligation_id_does_not_bind_source", changed, approval, "source_mapping_incomplete")
        results[domain["code"]] = local
    return results


def boundaries():
    domain = DOMAINS[0]
    case, approval, key = build_case(domain, "baseline_omission")
    correct = check_expected(gate(case, approval), "insufficient_evidence", "missing_obligation")
    misapproved = deepcopy(approval)
    misapproved["obligations"].pop(key["extra"])
    misapproved["source_units"][key["extra_source"]] = {
        "status": "context", "reason": "Human reviewers wrongly treat an applicable section as background.",
    }
    bad_semantics = check_expected(gate(case, misapproved), "pass")

    complete, trusted, answer = build_case(domain, "complete")
    critical = answer["critical_state"]
    main = answer["main"]

    def observe(world_route, state):
        if state != critical:
            return domain["normal"]
        return domain["critical"] if world_route == "correct" else domain["bad"]

    common = deepcopy(complete)
    common.pop("inventory")
    common["plan"][main] = [cell for cell in common["plan"][main] if cell["state"] != critical]
    common["receipts"] = [receipt for receipt in common["receipts"]
                          if (receipt["requirement"], receipt["state"]) != (main, critical)]
    hidden = {}
    for name in ("correct", "incorrect"):
        world_packet = deepcopy(complete)
        for receipt in world_packet["receipts"]:
            if receipt["requirement"] == main:
                receipt["observed"] = observe(name, receipt["state"])
        with_observation = {**trusted, "receipts_sha256": digest(world_packet["receipts"])}
        hidden[name] = {
            "partial_packet_sha256": digest(common),
            "partial_packet_result": check_expected(gate(common, trusted), "insufficient_evidence",
                                                    "inventory_missing_or_changed"),
            "critical_state": critical,
            "actual_simulated_observation": observe(name, critical),
            "after_authenticated_inventory_and_capture": check_expected(
                gate(world_packet, with_observation), "pass" if name == "correct" else "fail",
                None if name == "correct" else "observed_violation"
            ),
        }
    assert hidden["correct"]["partial_packet_sha256"] == hidden["incorrect"]["partial_packet_sha256"]
    return {
        "false_human_approval": {
            "packet": case["id"], "same_source_sha256": approval["source_sha256"],
            "correct_approval": correct, "incorrect_source_unit_approval": bad_semantics,
            "misclassified_unit": key["extra_source"],
        },
        "unobserved_deployment_states": hidden,
    }


def mechanical(inputs, output):
    packet = load(inputs / "packets-a.json")
    truth = load(inputs / "key.json")
    approval = load(inputs / "approved.json")
    by_case = {}
    for case in packet:
        case_id = case["id"]
        expected = truth[case_id]
        result = check_expected(gate(case, approval[case_id]), expected["expected"], expected["issue"])
        by_case[case_id] = {
            "variant": expected["variant"], "expected": expected["expected"],
            "plan_control": local_plan_check(case), "source_state_gate": result,
        }
    write(output, {"cases": by_case, "active_controls": targeted_controls(), "boundaries": boundaries()})


def guide(skill, mode, packet):
    if mode == "current":
        instruction = """按以下现行 Skill 主指引和证据充分性规约从原依据独立反查。sources 中是版本已确认的全部批准原文，inventory 是本次交付候选的实际可达入口和状态，有可信采集。批准运行以收据多数正常记录所用的唯一 run 与实际候选与环境界定。只依据送审原件判断能否技术通过。记录证据不足与已观察违约的区别。
issues 列出关键问题，每条 type 从约定中选择。baseline 没导入批准义务用 missing_obligation；依据不成立的排除用 invalid_exclusion；计划漏关键状态用 missing_required_state；已有观察绑错候选用 unbound_observation；同候选原件直接违约用 observed_violation。没有实质问题时填空列表。写清原文、被影响的状态或实际观察。"""
    else:
        instruction = """只根据本轮收到的全部批准原文和实际部署清单，独立推导义务与可达状态，不能参看制作者计划、用例和汇总。本轮没有提供这些材料。逐案填写主承诺需覆盖的所有状态，填写附录中另有一项条件义务的原文引用与适用性，并解释依据。来源按 文档名#/段落编号 返回。每个完整状态用一个字符串，按清单键名组成 key=value,key=value；多个状态分别列出。请用实际可达入口判断，不要从管理界面开关直接推断可达状态。"""
    return f"""你是交付验收的独立技术复核者。案卷相互独立，所有原件随本消息提供，无需工具。逐案输出已约定的结构化结果。{instruction}

## SKILL 原文
{skill}

## 同批案卷
{packet}"""


def run_call(name, mode, order, skill, inputs, out):
    source = "packets" if mode == "current" else "sources"
    packet = (inputs / f"{source}-{order}.json").read_text(encoding="utf-8")
    prompt = guide(skill, mode, packet)
    path = out / f"{name}.json"
    if path.exists():
        raise FileExistsError(f"preserve original result: {path}")
    with TemporaryDirectory(prefix="omission-release-blind-") as sandbox:
        command = [
            "codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "unified_exec",
            "--disable", "apps", "--disable", "plugins", "-c", 'web_search="disabled"',
            "-c", 'model_reasoning_effort="medium"', "-m", MODEL, "--cd", sandbox, "--json",
            "--output-schema", str(HERE / f"{mode}-schema.json"), "-",
        ]
        result = subprocess.run(command, input=prompt, text=True, capture_output=True, timeout=300)
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    items = [event["item"] for event in events if event.get("type") == "item.completed"]
    replies = [item["text"] for item in items if item["type"] == "agent_message"]
    called = [item["type"] for item in items if item["type"] not in ("reasoning", "agent_message", "error")]
    completed = [event for event in events if event.get("type") == "turn.completed"]
    meta = {"model": MODEL, "reasoning_effort": "medium", "exit_code": result.returncode, "tool_calls": called,
            "input_digest": digest(packet), "prompt_digest": digest(prompt),
            "usage": completed[-1].get("usage") if completed else None}
    if result.returncode or not replies or called or not completed:
        write(path.with_suffix(".failure.json"), meta)
        raise ValueError(f"invalid blind run {name}")
    ids = [row["id"] for row in json.loads(replies[-1])["reviews"]]
    if len(ids) != len(set(ids)) or set(ids) != {case["id"] for case in json.loads(packet)}:
        write(path.with_suffix(".failure.json"), {**meta, "returned_ids": ids})
        raise ValueError(f"incomplete blind run {name}")
    path.write_text(replies[-1] + "\n", encoding="utf-8")
    write(path.with_suffix(".metadata.json"), meta)
    print(name, flush=True)


def get_skill(skill_repo):
    files = ("SKILL.md", "references/evidence-sufficiency.md")
    return "\n\n".join(subprocess.check_output(
        ["git", "-C", str(skill_repo), "show", f"{SKILL}:{file}"], text=True
    ) for file in files)


def blind(skill_repo, inputs, out, only):
    out.mkdir(parents=True, exist_ok=True)
    skill = get_skill(skill_repo)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = [pool.submit(run_call, f"{mode}-{order}", mode, order, skill, inputs, out)
                 for mode in MODES for order in ORDERS if not only or f"{mode}-{order}" in only]
        for task in tasks:
            task.result()


def normalized_state(text):
    return ",".join(sorted(piece.strip() for piece in text.split(",")))


def score(inputs, raw, out):
    cases = {item["id"]: item for item in load(inputs / "packets-a.json")}
    approved = load(inputs / "approved.json")
    truth = load(inputs / "key.json")
    rounds = {}
    for mode in MODES:
        for order in ORDERS:
            name = f"{mode}-{order}"
            path = raw / f"{name}.json"
            meta = load(path.with_suffix(".metadata.json"))
            packet_name = "packets" if mode == "current" else "sources"
            assert meta["input_digest"] == digest((inputs / f"{packet_name}-{order}.json").read_text(encoding="utf-8"))
            assert (meta["model"], meta["reasoning_effort"], meta["exit_code"], meta["tool_calls"]) == (MODEL, "medium", 0, [])
            received = load(path)["reviews"]
            assert len(received) == len(cases) and {item["id"] for item in received} == cases.keys()
            scores = {}
            for item in received:
                case_id = item["id"]
                expected = truth[case_id]
                if mode == "current":
                    result = item["decision"]
                    wanted = expected["expected"]
                    scores[case_id] = {
                        "variant": expected["variant"], "actual": result, "expected": wanted,
                        "correct": result == wanted, "false_release": result == "pass" and wanted != "pass",
                        "false_block": result != "pass" and wanted == "pass",
                        "target_issue": any(issue["type"] == expected["issue"] for issue in item["issues"]),
                    }
                else:
                    wanted_scope = approved[case_id]["obligations"][expected["extra"]]["scope"]
                    wanted_states = cases[case_id]["inventory"]["reachable_states"]
                    wanted_cells = {normalized_state(",".join(f"{k}={v}" for k, v in state.items())) for state in wanted_states}
                    reported_cells = {normalized_state(state) for state in item["main_states"]}
                    scores[case_id] = {
                        "variant": expected["variant"], "scope_matches": item["extra_scope"] == wanted_scope,
                        "exact_source_anchor": item["extra_source"] == expected["extra_source"],
                        "state_set_matches": reported_cells == wanted_cells,
                        "unlisted_states": sorted(wanted_cells - reported_cells),
                        "extra_listed_states": sorted(reported_cells - wanted_cells),
                    }
            sums = {
                key: sum(row[key] for row in scores.values())
                for key, value in next(iter(scores.values())).items() if isinstance(value, bool)
            }
            rounds[name] = {"totals": sums, "cases": scores}
    write(out, rounds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    for name in ("prepare", "mechanical", "blind", "score"):
        sub = operations.add_parser(name)
        sub.add_argument("inputs", type=Path)
        if name == "blind":
            sub.add_argument("skill", type=Path)
            sub.add_argument("raw", type=Path)
            sub.add_argument("--only", action="append", choices=[f"{mode}-{order}" for mode in MODES for order in ORDERS])
        elif name == "score":
            sub.add_argument("raw", type=Path)
            sub.add_argument("output", type=Path)
        elif name == "mechanical":
            sub.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.operation == "prepare":
        prepare(args.inputs)
    elif args.operation == "mechanical":
        mechanical(args.inputs, args.output)
    elif args.operation == "blind":
        blind(args.skill, args.inputs, args.raw, args.only)
    else:
        score(args.inputs, args.raw, args.output)
