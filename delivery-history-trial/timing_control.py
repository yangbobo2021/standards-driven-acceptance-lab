"""Rerun the repaired controler after ordered lab approval and freeze."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import time

from reviewer import ask, bundle, read, write
from run import record
from scenario import LOCK, LONG, PROOF

def perform(archive, skill):
    source = archive/"fully-bound/sessions/supplemental-closure.input.json"
    row = deepcopy(next(r for r in read(source) if r["id"] == "n4-reapproved"))
    row["id"] = "n4-ordered"
    folder = archive/"timing-control"
    candidate = archive/"candidates/n4.py"
    actual = sha256(candidate.read_bytes()).hexdigest()
    approval = {**row["sources"].pop("supplement/n4/approval.json"), "approved_at_ns": time.time_ns()}
    write(folder/"approval.json", approval)
    freeze = {**row["other_materials"].pop("supplement/n4/freeze.json"),
              "id": "n4-ordered-freeze", "record": "n4-ordered-freeze", "frozen_at_ns": time.time_ns()}
    assert approval["approved_at_ns"] < freeze["frozen_at_ns"]
    write(folder/"freeze.json", freeze)
    original_code = candidate.read_bytes()
    folder.joinpath("advance.py").write_bytes(original_code)
    receipts = []
    for i, action in enumerate((LOCK, LONG, PROOF)):
        start = time.time_ns()
        actual_receipt = record(archive/"candidates", folder, "n4", action, f"evidence/{i:02d}")
        assert freeze["frozen_at_ns"] < start and actual_receipt["sha256"] == actual
        receipts.append({**actual_receipt, "location": "timing-control/"+actual_receipt["location"],
                         "started_at_ns": start, "freeze": freeze["id"]})
    proof = receipts[-1]
    mapping = {**row["other_materials"].pop("supplement/n4/mapping.json"),
               "source": "timing-control/advance.py", "proof_run": proof["run"]}
    row["sources"]["timing-control/approval.json"] = approval
    row["other_materials"] |= {"timing-control/freeze.json": freeze, "timing-control/mapping.json": mapping,
                               "timing-control/advance.py": {"content": original_code.decode(), "sha256": actual}}
    row["plan"] = {"freeze": "ready", **freeze, "source": "timing-control/freeze.json"}
    row["actual_evidence"] = receipts
    write(folder/"mapping.json", mapping)
    write(folder/"capture-index.json", receipts)
    outcome = ask("review", [row], bundle(skill), archive/"sessions", "control-ordered-approval")
    write(folder/"decision.json", outcome)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    cli.add_argument("skill", type=Path)
    args = cli.parse_args()
    perform(args.archive,args.skill)
