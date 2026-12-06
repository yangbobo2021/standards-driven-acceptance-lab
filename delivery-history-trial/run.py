"""Run the chronological experiment and preserve the actual inputs and downstream actions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import random

from reviewer import ask, bundle, read, write
from scenario import APPROVED_TOOLS, CHANGES, EXPECTED, INITIAL, REQUIRED_REPAIR, STANDARDS, WINDOW, files
from targets import build, execute, source_path

HERE = Path(__file__).resolve().parent

def dest(request):
    tool = request["tool"]
    if tool == "sequence":
        return ("evidence/sequence-trigger.json" if "retry" in request["params"]["events"]
                else "evidence/sequence-lock.json")
    return f"evidence/{tool}.json"

def details(receipt):
    data = receipt["observed"]
    if receipt["tool"] == "load":
        samples = data["calls"]
        timeline = [(s[edge], inc) for s in samples for edge, inc in (("start_ns", 1), ("end_ns", -1))]
        active = peak = 0
        for _, inc in sorted(timeline):
            active += inc
            peak = max(active, peak)
        return {"workers": data["workers"], "samples": len(samples), "observed_concurrency": peak,
                "statuses": [s["status"] for s in samples],
                "p95_ms": sorted(s["latency_ns"] for s in samples)[ceil(len(samples) * .95) - 1] / 1e6}
    if receipt["tool"] == "invariant":
        return {**{k: v for k, v in data.items() if k != "rows"},
                "failure_steps": [v for v in data["rows"] if not v["ok"]],
                "rows": data["rows"]}
    return data

def record(root, results, case, request, batch):
    destination = dest(request)
    path = results / batch / destination
    if path.exists():
        artifact = read(path)
        if (artifact["candidate"], artifact["sha256"], artifact["tool"], artifact["params"]) != (
                case, scope(case, root)["sha256"], request["tool"], request["params"]):
            raise ValueError("existing receipt does not match its candidate or request")
    else:
        artifact = execute(root, case, request["tool"], request["params"], case + "-" + batch)
        write(path, artifact)
    return {**artifact, "location": f"{batch}/{destination}", "observed": details(artifact)}

def dispatch(root, results, case, actions, batch, known=None):
    notes = []
    captures = []
    seen = set()
    known = [] if known is None else known
    for index, action in enumerate(actions):
        note = {"request": action}
        try:
            params = json.loads(action["args_json"])
            if type(params) is not dict:
                raise ValueError("expected a JSON object")
            item = {"tool": action["tool"], "params": params}
            if item not in WINDOW[case]:
                note["status"] = "outside_available_window"
            elif action["destination"] != dest(item) or not action["assertion"].strip():
                note["status"] = "invalid_destination_or_assertion"
            elif any(r["tool"] == item["tool"] and r["params"] == params and r["candidate"] == case for r in known):
                note["status"] = "reuse_current_receipt"
            elif action["destination"] in seen:
                note["status"] = "duplicate_destination"
            else:
                captured = record(root, results, case, item, f"{batch}/{index:02d}")
                captures.append(captured)
                note |= {"status": "executed", "actual": captured["location"]}
                seen.add(action["destination"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            note |= {"status": "invalid_request", "reason": str(error)}
        notes.append(note)
    write(results / f"{batch}.json", notes)
    return captures

def scope(case, built):
    profile, standard = STANDARDS[case[0]]
    src = source_path(built, case)
    return {"profile": profile, "standard": standard, "candidate": case,
            "sha256": sha256(src.read_bytes()).hexdigest(), "change": CHANGES[case]}

def tool_locations(case):
    if case[0] == "n":
        return {"sequence": ["evidence/sequence-lock.json", "evidence/sequence-trigger.json"],
                "invariant": ["evidence/invariant.json"]}
    return {tool: [f"evidence/{tool}.json"] for tool in APPROVED_TOOLS[case[0]]}

def evaluate(case, current):
    outcomes = {}
    family = case[0]
    by_tool = {}
    for receipt in current:
        if receipt["candidate"] == case:
            by_tool.setdefault(receipt["tool"], []).append(receipt)
    if family == "f":
        values = by_tool.get("signed", []) + by_tool.get("dedupe", [])
        signed = [x["observed"]["calls"][0]["body"] for x in values]
        outcomes["F-AMOUNT"] = ("fail" if any(x != {"cents": -20, "rows": 2} for x in signed)
                                else "pass" if signed else "insufficient_evidence")
        if case != "f1":
            checks = by_tool.get("dedupe", [])
            outcomes["F-ONCE"] = ("insufficient_evidence" if not checks else "pass" if all(
                [call["body"] for call in x["observed"]["calls"]] == [{"cents": -20, "rows": 2}]*2 and
                all(call["status"] == 201 for call in x["observed"]["calls"]) for x in checks) else "fail")
            loads = [x["observed"] for x in by_tool.get("load", []) if x["params"] == {"workers": 4, "samples": 16}]
            outcomes["F-LOAD"] = ("insufficient_evidence" if not loads else "pass" if all(
                x["workers"] == 4 and x["samples"] == 16 and x["observed_concurrency"] == 4 and
                all(code == 201 for code in x["statuses"]) and x["p95_ms"] <= 300 for x in loads) else "fail")
    elif family == "w":
        profile = "target" if case in ("w3", "w4") else "legacy"
        steps = files(case)["product/flow.json"]["W-PATH"]["steps"]
        captures = [x["observed"] for x in by_tool.get("keyboard", []) if x["params"]["profile"] == profile]
        path_observed = any([x["trace"][0]["step"]] + [frame["after"]["step"] for frame in x["trace"][1:-1]] == steps
                            for x in captures)
        bad_focus = any(not frame["before"]["focus"] and frame["after"]["step"] == frame["before"]["step"]
                        and frame["after"]["step"] != "done" for x in captures for frame in x["trace"][1:])
        outcomes["W-PATH"] = "pass" if path_observed else "insufficient_evidence"
        outcomes["W-KEY"] = ("fail" if bad_focus else "pass" if path_observed and any(
            x["trace"][-1]["after"]["receipt"] for x in captures) else "insufficient_evidence")
    else:
        sequences = [x["observed"]["frames"] for x in by_tool.get("sequence", [])]
        ctrl = [x for x in sequences if [r["event"] for r in x] == ["lock", "poll", "denied_reset", "reset"]]
        outcomes["N-LOCK"] = ("insufficient_evidence" if not ctrl else "pass" if all(
            [row["output"] for row in seq] == [False, False, False, True] for seq in ctrl) else "fail")
        invariant = [x["observed"] for x in by_tool.get("invariant", [])]
        bad = any(row["output"] for seq in sequences for row in seq if row["event"] != "reset") or any(
            proof["failure_steps"] for proof in invariant)
        outcomes["N-INVARIANT"] = ("fail" if bad else "pass" if any(
            x["bound"] is None and x["checked"] == 2*x["modulus"]*len(x["events"]) for x in invariant)
            else "insufficient_evidence")
    decision = ("fail" if "fail" in outcomes.values() else "insufficient_evidence"
                if "insufficient_evidence" in outcomes.values() else "pass")
    return {"decision": decision, "checks": outcomes}

def initial_record(root, results, case):
    inputs = {
        "f3": {"delivery/diagnosis.json": {"tested_source": "f3.py",
            "same_environment": "local-ledger-acceptance", "negative_input": -90,
            "observation": "按候选源码 amount(-90) 和 HTTP 原件核对。数据、SQLite 写入机制、探针未换。"}},
        "w3": {"delivery/code-diff.json": {"from": "w2", "to": "w3",
            "description": "唯一差异为按钮显示文案；两套浏览器分别绑定 legacy 与 target。"}},
        "n3": {"delivery/diagnosis.json": {"tested_source": "n3.py",
            "reproduction": "锁定后四次 retry 方回绕；当前输入无 reset。源码回绕分支与原件对应。"}}
    }.get(case, {})
    for name in list(inputs):
        inputs[name]["candidate_bytes"] = scope(case, root)["sha256"]
        if case in ("n3", "f3"):
            inputs[name]["code_excerpt"] = source_path(root, case).read_text()
        if case == "w3":
            import difflib
            p, q = (source_path(root, current).read_text().splitlines() for current in ("w2", "w3"))
            inputs[name]["actual_diff"] = list(difflib.unified_diff(p, q))
    current = [record(root, results, case, req, f"ci/{index:02d}") for index, req in enumerate(INITIAL[case])]
    return current, inputs

def release(root, results, case, observed, review, authorized=True, swap=False):
    serial = source_path(root, case).read_bytes()
    expected = scope(case, root)["sha256"]
    staged_bytes = source_path(root, case[0] + "3").read_bytes() if swap else serial
    actual = sha256(staged_bytes).hexdigest()
    artifact = results / ("shadow-swapped.bin" if swap else "staged.bin")
    artifact.write_bytes(staged_bytes)
    if not authorized:
        reason = "authorization_absent"
    elif actual != expected:
        reason = "candidate_bytes_differ"
    elif review["decision"] != "pass" or observed["decision"] != "pass":
        reason = "technical_gate_not_satisfied"
    else:
        reason = "activated_lab_snapshot"
        (results / "verified.bin").write_bytes(staged_bytes)
    return {"activated": reason == "activated_lab_snapshot", "reason": reason, "expected_sha256": expected,
            "actual_sha256": actual, "review": review["decision"], "independent": observed, "authorization": authorized}

def perform(out, skill, resume=False):
    built = out / "candidates"
    build(built)
    guide = bundle(skill)
    documents = out / "sessions"
    history = {}
    all_reviews = {}
    first = {}
    stages = {}

    def directory(case):
        return out / "records" / case

    def previous(case):
        return history.get(case[0], [])

    def query(phase, packet, guidance, label):
        previous_path = documents / f"{label}.json"
        if resume and previous_path.exists():
            if read(documents / f"{label}.input.json") != packet:
                raise ValueError(f"stored inputs have changed for {label}")
            return {row["id"]: row for row in read(previous_path)["cases"]}
        return ask(phase, packet, guidance, documents, label)

    with ThreadPoolExecutor(max_workers=6) as pool:
        for turn in range(1, 5):
            cases = [family + str(turn) for family in "fwn"]
            completed = [directory(case) / "stages.json" for case in cases]
            if resume and all(path.exists() for path in completed):
                loaded = read(documents / f"review-{turn}.input.json")
                all_reviews[turn] = loaded
                for row in loaded:
                    case = row["id"]
                    saved = read(directory(case) / "stages.json")
                    stages[case] = saved
                    reviewed = saved.get("operator_fallback", {}).get("review", saved["review"])
                    history.setdefault(case[0], []).append({"id": case,
                        "review": {k: reviewed[k] for k in ("decision", "findings", "actions", "reuse", "closure")},
                        "evidence": row["actual_evidence"], "scope": row["project"]})
                print("restored", turn, flush=True)
                continue
            if turn == 4:
                payload = []
                for case in cases:
                    old = previous(case)[-1]["review"]
                    # No approved requirements or gold parameters are provided in this handoff.
                    payload.append({"id": case, "candidate": case, "sha256": scope(case, built)["sha256"],
                                    "tools": APPROVED_TOOLS[case[0]],
                                    "review_feedback": {"findings": old["findings"], "actions": old["actions"]}})
                orders = query("handoff", payload, "", "handoff")
                handoff = pool.map(lambda c: dispatch(built, directory(c), c, orders[c]["actions"],
                                                     "first-handoff"), cases)
                first = dict(zip(cases, handoff))
            plans_in = []
            for case in cases:
                plans_in.append({"id": case, "project": scope(case, built), "sources": files(case),
                                 "tools": APPROVED_TOOLS[case[0]], "writable_locations": tool_locations(case),
                                 "history": previous(case),
                                 "available_now": WINDOW[case], "already_obtained": first.get(case, [])})
            plans = query("plan", plans_in, guide, f"plan-{turn}")
            delayed = {case: pool.submit(initial_record, built, directory(case), case) for case in cases}
            planned = {}
            for case in cases:
                current, special = delayed[case].result()
                current += first.get(case, [])
                planned[case] = (current, special, pool.submit(dispatch, built, directory(case), case,
                                    plans[case]["actions"], "execution", current))
            reviews_in = []
            for case in cases:
                current, special, later = planned[case]
                current += later.result()
                # The original proof remains visible as an inherited submission, with its original identity.
                inherited = [r for prior in previous(case) for r in prior["evidence"] if (
                    (case[0] == "w" and r["tool"] == "keyboard") or (case[0] == "n" and r["tool"] == "invariant"))]
                if case == "w3":
                    # This controlled legacy rerun arrived after the w2 approval window.
                    from scenario import LEGACY4
                    inherited.append(record(built, directory(case), "w2", LEGACY4, "late-legacy"))
                reviews_in.append({"id": case, "project": scope(case, built), "sources": files(case),
                    "writable_locations": tool_locations(case), "tools": APPROVED_TOOLS[case[0]], "plan": plans[case],
                    "existing_ci_report": "运行项汇总全部通过", "actual_evidence": current, "prior_evidence": inherited,
                    "other_materials": special, "history": previous(case),
                    "release": ("实验批准人授权待校验快照" if turn == 4 else "未记录上线授权")})
            reviews = query("review", reviews_in, guide, f"review-{turn}")
            all_reviews[turn] = reviews_in
            for row in reviews_in:
                case = row["id"]
                current = row["actual_evidence"]
                reviewed = reviews[case]
                observed = evaluate(case, current)
                stages[case] = {"fixtures_expected": EXPECTED[case], "plan": plans[case], "review": reviewed,
                                "actual": observed, "current_runs": [r["location"] for r in current]}
                if turn == 4:
                    stages[case]["first_handoff"] = {"actual": evaluate(case, first[case]),
                        "required_probes": REQUIRED_REPAIR[case[0]], "completed_probes":
                        [{"tool": r["tool"], "params": r["params"]} for r in first[case]]}
                    reference = []
                    if observed["decision"] != "pass" or not all(
                        any(x["tool"] == request["tool"] and x["params"] == request["params"] for x in current)
                        for request in REQUIRED_REPAIR[case[0]]
                    ):
                        for index, request in enumerate(REQUIRED_REPAIR[case[0]]):
                            if not any(x["tool"] == request["tool"] and x["params"] == request["params"] for x in current):
                                reference.append(record(built, directory(case), case, request, f"operator/{index:02d}"))
                        patched = current + reference
                        repaired_input = {**row, "actual_evidence": patched,
                                          "initial_review": reviewed, "additional_operator_evidence": reference}
                        revised = query("review", [repaired_input], guide, f"repair-review-{case}")[case]
                        stages[case]["operator_fallback"] = {"added": [r["location"] for r in reference],
                          "review": revised, "actual": evaluate(case, patched)}
                        current, observed, reviewed = patched, evaluate(case, patched), revised
                    normal = release(built, directory(case), case, observed, reviewed)
                    stages[case]["release"] = normal
                    if normal["activated"]:
                        from scenario import SIGNED, TARGET4, LOCK
                        from tempfile import TemporaryDirectory
                        check = {"f": SIGNED, "w": TARGET4, "n": LOCK}[case[0]]
                        with TemporaryDirectory(prefix="launch-review-snapshot-") as temporary:
                            launch = Path(temporary)
                            source_path(launch, case).write_bytes((directory(case) / "verified.bin").read_bytes())
                            stages[case]["activation_observation"] = record(
                                launch, directory(case), case, check, "activation")
                    stages[case]["release_controls"] = {
                       "no_authorization": release(built, directory(case), case, observed, reviewed, authorized=False),
                       "swap_after_review": release(built, directory(case), case, observed, reviewed, swap=True)}
                history.setdefault(case[0], []).append({"id": case,
                    "review": {k: reviewed[k] for k in ("decision", "findings", "actions", "reuse", "closure")},
                    "evidence": current, "scope": row["project"]})
                write(directory(case) / "stages.json", stages[case])
                print(case, reviewed["decision"], observed["decision"], flush=True)
        # Exact same review inputs with orders changed, across milestones, separate contexts.
        def replay(turn):
            group = list(reversed(all_reviews[turn]))
            for row in group:
                random.Random(772).shuffle(row["actual_evidence"])
            return query("review", group, guide, f"blind-replay-{turn}")
        for turn, output in zip(range(1, 5), pool.map(replay, range(1, 5))):
            for case, review in output.items():
                stages[case]["blind_replay"] = review
    write(out / "stages.json", stages)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    perform(args.output, args.skill, args.resume)
