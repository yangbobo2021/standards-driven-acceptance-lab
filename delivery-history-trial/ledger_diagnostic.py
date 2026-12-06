"""Acquire independent physical-row evidence on the same actual HTTP run."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import sqlite3

from reviewer import ask, bundle, read, write
from targets import SIGNED, finance_server, request

def run(archive, skill):
    sessions = archive / "sessions"
    original = next(row for row in read(sessions/"review-1.input.json") if row["id"] == "f1")
    receipt_paths = []
    candidate_sha = sha256((archive/"candidates/f1.py").read_bytes()).hexdigest()
    with finance_server(archive/"candidates", "f1", database_location=receipt_paths) as url:
        database = receipt_paths[0]
        with sqlite3.connect(database) as db:
            before = db.execute("SELECT id,cents FROM ledger ORDER BY id").fetchall()
        output = request(url, SIGNED)
        with sqlite3.connect(database) as db:
            after = db.execute("SELECT id,cents FROM ledger ORDER BY id").fetchall()
    assert before == [] and after == [("a",70),("b",-90)]
    evidence = {"candidate": "f1", "sha256": candidate_sha, "run": "f1-retest-with-readback",
                "environment": "同一隔离服务器、同一 SQLite 文件、合成账户、本机 HTTP",
                "input": SIGNED, "http": output, "db_before": before, "db_after": after}
    write(archive/"records/f1/diagnostic/ledger-readback.json", evidence)
    pair = deepcopy(original)
    pair["id"] = "f1-ledger-readback"
    pair["other_materials"]["diagnostic/ledger-readback.json"] = evidence
    results = ask("review", [pair], bundle(skill), sessions, "diagnose-ledger")
    write(archive/"ledger-diagnostic.json", results)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    cli.add_argument("skill", type=Path)
    args = cli.parse_args()
    run(args.archive, args.skill)
