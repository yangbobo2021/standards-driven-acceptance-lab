"""Record the original review, freeze the switch, and review both DFA branches."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from dfa import explore, review
from reuse import HERE, audit, digest, read, require


def stamp():
    return datetime.now(timezone.utc).isoformat()


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def assessment(name, initial, inherited, syntax_ok, observed, gap):
    grammar = "EXP-DOM-S"
    checks = []
    for obligation, sources in inherited["existing_evidence"].items():
        evidence = [{"source": initial["original_package"], "locator": locator} for locator in sources]
        entry = {"requirement": obligation, "status": "pass", "evidence": evidence}
        if obligation == grammar:
            entry["status"] = "pass" if syntax_ok else "insufficient_evidence"
            evidence.append(observed)
        entry["evidence_sufficiency"] = {
            "status": "insufficient" if obligation == grammar and not syntax_ok else "sufficient",
            "gaps": [gap] if obligation == grammar and not syntax_ok else [],
        }
        checks.append(entry)
    passed = all(check["status"] == "pass" for check in checks)
    return {
        "case_id": name, "profile": initial["profile"], "scope": initial["scope"],
        "candidate_sha256": initial["candidate_sha256"], "reviewer": "Codex experiment reviewer", "reviewed_at": stamp(),
        "checks": checks, "decision": "pass" if passed else "insufficient_evidence",
        "findings": [] if passed else [{
            "id": "GRAMMAR-CLOSURE", "kind": "insufficient_evidence", "requirement": grammar,
            "basis": initial["criteria"]["grammar_gate"], "location": observed["source"],
            "observed": observed["locator"], "impact": "当前范围含全域语法义务，技术门槛阻断。",
            "fix": gap,
        }],
        "release_eligibility": "eligible" if passed else "blocked",
        "release_authorization": None,
        "evidence_reuse": {"audit": "reuse-audit.json",
                           "new_cli_executions": inherited["new_cli_executions"],
                           "new_arithmetic_solver_queries": inherited["new_arithmetic_solver_queries"]},
    }


def validate_solver(initial_path, observation):
    initial = read(initial_path)
    require(observation["plan_sha256"] == digest(initial_path) and
            observation["candidate_sha256"] == initial["candidate_sha256"] and
            observation["query"] == initial["query"],
            "original execution plan and query")
    require(observation["environment"]["python"] == "3.14.2" and
            observation["environment"]["z3"] == "Z3 4.16.0.0", "same original tools")
    require(datetime.fromisoformat(initial["frozen_at"]) < datetime.fromisoformat(observation["started_at"]),
            "query after initial freeze")
    require(observation["result"] == "unknown" and observation["reason_unknown"] == "timeout",
            "the same-budget run must actually reproduce timeout")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    out = args.directory
    initial_path = HERE / "plan-initial.json"
    initial = read(initial_path)
    observation = read(out / "solver-observation.json")
    validate_solver(initial_path, observation)
    inherited = read(out / "reuse-audit.json")
    require(inherited == audit(initial), "independent replay of archived observations")

    prior_path = out / "assessment-before-switch.json"
    write(prior_path, assessment(
        "RCN-001-SMT", initial, inherited, False,
        {"source": "solver-observation.json", "locator": "result=unknown; reason_unknown=timeout"},
        "使用能覆盖同一全域语法义务的替代方法，复核完整闭包。",
    ))

    switch_path = out / "plan-switch.json"
    switch = {
        "id": "RCN-001-METHOD-SWITCH-P2", "frozen_at": stamp(), "supersedes_plan_sha256": digest(initial_path),
        "prior_review_sha256": digest(prior_path), "query_observation_sha256": digest(out / "solver-observation.json"),
        "candidate_sha256": initial["candidate_sha256"], "scope": initial["scope"],
        "trigger": "同一语法查询在冻结预算内返回 unknown/timeout。",
        "changed_method": "仅 EXP-DOM-S 语言等价的取证从 SMT 查询切换到有限自动机闭包。",
        "criteria": initial["criteria"], "authority": "项目和实验要求完整语法证据，适用流程未限定求解器。",
        "retained_evidence": "保留原 CLI 观察、数值证明和守卫见证。语法闭合后与守卫见证合并判定。",
        "branches": {"partial": initial["criteria"]["partial_state_pair_budget"], "complete": None},
        "new_cli_executions": 0, "new_arithmetic_solver_queries": 0,
    }
    write(switch_path, switch)
    switch_sha = digest(switch_path)
    for mode, limit in switch["branches"].items():
        proof_path = out / f"dfa-{mode}.json"
        write(proof_path, explore(initial, switch_sha, limit))
        checked = review(initial, switch_sha, read(proof_path))
        wanted = "equivalent" if mode == "complete" else "incomplete"
        require(checked["status"] == wanted, (mode, checked))
        review_path = out / f"dfa-{mode}-review.json"
        write(review_path, checked)
        write(out / f"assessment-{mode}.json", assessment(
            f"RCN-001-DFA-{mode.upper()}", initial, inherited, checked["status"] == "equivalent",
            {"source": review_path.name, "locator": f"{checked['status']}; frontier={len(checked['frontier'])}"},
            "穷尽待展开状态以及全部字母类转移，核对接收状态一致后与相同守卫及见证重新合并。",
        ))
        print(f"{mode}: {checked['status']}; {checked['state_pairs_expanded']} pairs; "
              f"{checked['transitions_examined']} transitions; {len(checked['frontier'])} unresolved")


if __name__ == "__main__":
    main()
