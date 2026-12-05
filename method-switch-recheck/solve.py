"""Replay the archived REQ03 SMT-LIB query with its original solver settings."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import monotonic


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--solver-package", type=Path)
    args = parser.parse_args()
    if args.solver_package:
        sys.path.insert(0, str(args.solver_package))
    import z3

    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes)
    source = args.plan.resolve().parent.parent / plan["query"]["path"]
    query = source.read_bytes()
    if sha256(query).hexdigest() != plan["query"]["sha256"]:
        raise ValueError("Archived query identity does not match the frozen plan")
    solver = z3.Solver()
    solver.set(timeout=plan["query"]["timeout_ms"], random_seed=plan["query"]["random_seed"])
    solver.from_string(query.decode("utf-8"))
    started = now()
    clock = monotonic()
    result = solver.check()
    elapsed = monotonic() - clock
    observation = {
        "run_id": "RCN-001-GRAMMAR-SMT-RECHECK",
        "plan_sha256": sha256(plan_bytes).hexdigest(),
        "candidate_sha256": plan["candidate_sha256"],
        "query": plan["query"],
        "command": [sys.executable, "-B", *sys.argv],
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "z3": z3.get_full_version()},
        "started_at": started, "finished_at": now(), "elapsed_seconds": round(elapsed, 3),
        "result": str(result),
    }
    if result == z3.unknown:
        observation["reason_unknown"] = solver.reason_unknown()
    if result == z3.sat:
        observation["model"] = str(solver.model())
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(observation, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
