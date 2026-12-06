"""Activate only exact approved laboratory bytes after the ordered control passes."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from reviewer import read, write
from run import evaluate, record, release
from scenario import LONG
from targets import source_path

def activate(archive):
    folder = archive/"timing-control"
    case = "n4"
    records = read(folder/"capture-index.json")
    technical = read(folder/"decision.json")["n4-ordered"]
    approved = read(folder/"approval.json")
    frozen = read(folder/"freeze.json")
    candidate = sha256(source_path(archive/"candidates",case).read_bytes()).hexdigest()
    valid = (approved["candidate_sha256"] == frozen["candidate_sha256"] == candidate
             and approved["approved_at_ns"] < frozen["frozen_at_ns"]
             and all(r["started_at_ns"] > frozen["frozen_at_ns"] and r["sha256"] == candidate
                     and r["freeze"] == frozen["id"] for r in records))
    assert valid and technical["decision"] == "pass"
    independent = evaluate(case, records)
    assert independent["decision"] == "pass"
    stage = folder/"activation"
    stage.mkdir(parents=True, exist_ok=True)
    write(stage/"lab-authorization.json", {"authorizer": "lab-release-controller", "candidate_sha256": candidate,
         "scope": "local repaired Python controller and selected verification goals only",
         "based_on": "timing-control/decision.json"})
    kwargs = dict(root=archive/"candidates", results=stage, case=case, observed=independent, review=technical)
    passed = release(**kwargs)
    no_authorization = release(**kwargs, authorized=False)
    swapped = release(**kwargs, swap=True)
    assert passed["activated"] and not no_authorization["activated"] and not swapped["activated"]
    with TemporaryDirectory(prefix="ordered-release-payload-") as temporary:
        launch = Path(temporary)
        source_path(launch, case).write_bytes((stage/"verified.bin").read_bytes())
        replay = record(launch, stage, case, LONG, "replay")
    assert replay["sha256"] == candidate and all(not row["output"] for row in replay["observed"]["frames"])
    write(stage/"result.json", {"approved": passed, "missing_authorization": no_authorization,
                               "changed_candidate": swapped, "snapshot_replay": replay})

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    activate(cli.parse_args().archive)
