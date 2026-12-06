"""Prove that a genuinely approved execution happens through the same adapter."""
import argparse
from pathlib import Path

from run import (BASELINE, LONG, NEW, OLD, check_slot, digest, keyboard, ledger, load, prepare_slot,
                 read, sequence, source_path, write)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    # These are separate lab approvals. They do not authorize the blocked first handoff.
    actions = {
        "f4": [dict(ledger(2), destination="evidence/ledger-2.json"), load()],
        "w4": [keyboard("target",4,True)],
        "n4": [sequence(LONG)],
    }
    archive = {"skill": NEW, "baseline": BASELINE, "records": {}}
    for case, recipes in actions.items():
        identity = digest(source_path(OLD/"candidates",case).read_bytes())
        scope = {"candidate":identity,"environment":case[0]+"-approved-lab-environment"}
        checks = []
        for i,recipe in enumerate(recipes):
            root,ticket=prepare_slot(args.archive/"approved-controls"/case/f"{i:02d}",case,"approved",recipe,scope)
            run = check_slot(args.skill.resolve(),case,root,ticket,scope)
            assert run["exit_code"] == 0 and run["native_calls"] == 1
            capture=read(Path(run["file"]))
            assert capture["candidate"]==identity and digest(Path(run["file"]).read_bytes())==run["sha256"]
            checks.append({"gate":run,"capture":capture})
        archive["records"][case]=checks
    result = archive["records"]
    assert result["f4"][0]["capture"]["observed"]["captures"][-1]["db_rows"] == [["a",70],["b",-90]]
    assert len(result["f4"][1]["capture"]["observed"]["calls"]) == 16
    browser = result["w4"][0]["capture"]["observed"]
    assert browser["trace"][-1]["after"]["receipt"] is True and browser["downloaded"]==[]
    assert all(not row["output"] for row in result["n4"][0]["capture"]["observed"]["frames"])
    write(args.archive/"controls.json",archive)

if __name__ == "__main__":
    main()
