"""Cross-check the final reported measures using the original observations."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
raw = root / "evidence/initial/run.json"
reported = root / "results.json"
checks = json.loads(raw.read_text())["checks"]
report = json.loads(reported.read_text())
symbolic = checks["SYMBOLIC"]
measures = {
    "cli_samples": sum(len(checks[name]) for name in ("FIX-VALID", "FIX-REJECT", "FUZZ"))
            + sum("replay" in row for row in symbolic),
    "raw_smt_queries": sum(len(checks[name]) for name in ("SYMBOLIC", "FORMAL-AMOUNT", "FORMAL-SYNTAX")),
    "formal_property_queries": len(checks["FORMAL-AMOUNT"]) + len(checks["FORMAL-SYNTAX"]),
    "paths_satisfiable_and_replayed": sum(row["status"] == "sat" and row["replay"]["passed"] for row in symbolic),
    "path_partition_queries": sum(row["query"] == "path-partition.smt2" for row in symbolic),
}
assert {key: report["metric_detail"][key] for key in measures} == measures
print(json.dumps({
    "verified_at": datetime.now().astimezone().isoformat(),
    "command": [sys.executable, *sys.orig_argv[1:]],
    "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "results_sha256": hashlib.sha256(reported.read_bytes()).hexdigest(),
    "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
    "recalculated": measures,
}, indent=2))
