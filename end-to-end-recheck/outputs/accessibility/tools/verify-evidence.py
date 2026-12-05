"""Verify the frozen material, raw Chrome input, response bodies, and key observations."""
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from zipfile import ZipFile

root = Path(__file__).resolve().parent.parent
files = ["PROJECT.md", "apply.html", "confirm.html"]
run_id = sys.argv[1] if len(sys.argv) > 1 else "chrome-20261205-r2"
evidence_dir = Path(os.environ.get("BOOKING_EVIDENCE_DIR", root / "evidence"))
run = evidence_dir / run_id
previous_root = root / "review/rounds/01/frozen"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    return digest(path.read_bytes())


def rows(raw):
    return [json.loads(line) for line in raw.splitlines()]


def check_freeze(directory):
    freeze_path = directory / "review/freeze.json"
    freeze = read(freeze_path)
    for relative, value in freeze["material_sha256"].items():
        assert digest_file(directory / relative) == value, relative
    for name, value in freeze["candidate"].items():
        assert digest_file(root / "candidate" / name) == value, name
    return freeze_path, freeze


freeze_path, freeze = check_freeze(root)
original_freeze_path, original_freeze = check_freeze(previous_root)
assert freeze["previous_freeze_sha256"] == digest_file(original_freeze_path)
assert freeze["candidate"] == original_freeze["candidate"]
r1_receipt = read(root / "evidence/chrome-20261205-r1/run.json")
assert r1_receipt["freezeSha256"] == digest_file(original_freeze_path)
for name, value in r1_receipt["outputSha256"].items():
    assert digest_file(root / "evidence/chrome-20261205-r1" / name) == value, name

receipt = read(run / "run.json")
assert receipt["freezeSha256"] == digest_file(freeze_path)
timeline = [original_freeze["frozen_at"], r1_receipt["startedAt"], r1_receipt["finishedAt"],
            freeze["frozen_at"], receipt["startedAt"], receipt["finishedAt"]]
times = [datetime.fromisoformat(value) for value in timeline]
assert times == sorted(times) and len(set(times)) == len(times)
assert receipt["candidateBefore"] == receipt["candidateAfter"] == freeze["candidate"]
assert receipt["chrome"]["product"] == "Chrome/158.0.8127.108"
assert receipt["profile"] != r1_receipt["profile"]
assert Path(receipt["chromePath"]).name == "Google Chrome"
assert set(receipt["outputSha256"]) == {"trace.jsonl", "playwright-trace.zip", "filled.png", "skip.png"}
for name, value in receipt["outputSha256"].items():
    assert digest_file(run / name) == value, name
trail = rows((run / "trace.jsonl").read_bytes())
indexed = {entry["id"]: entry for entry in trail}
assert len(trail) == len(indexed) == receipt["recordCount"]
assert all(all(row["assertions"].values()) for row in trail)

with ZipFile(run / "playwright-trace.zip") as archive:
    assert archive.testzip() is None
    browser_calls = [event for event in rows(archive.read("trace.trace")) if event["type"] == "before"]
    urls = [call["params"]["url"] for call in browser_calls if call.get("method") == "goto"]
    assert urls == [receipt["applyURL"], receipt["applyURL"]]
    key_calls = [call for call in browser_calls if call.get("method") == "keyboardPress"]
    keys = [call["params"]["key"] for call in key_calls]
    assert keys == [entry["action"] for entry in trail if entry["action"] in receipt["inputs"]]
    assert len({call["pageId"] for call in key_calls}) == 2
    prohibited = {"click", "tap", "fill", "focus", "mouseClick", "dispatchEvent", "press", "type", "insertText"}
    assert not (prohibited & {call.get("method") for call in browser_calls})
    responses = []
    for entry in rows(archive.read("trace.network")):
        snapshot = entry.get("snapshot")
        if not snapshot:
            continue
        url = snapshot["request"]["url"]
        if url not in {receipt["applyURL"], receipt["expectedDestination"]}:
            continue
        location = urlparse(url)
        assert location.scheme == "file" and not location.query and not location.fragment
        name = Path(location.path).name
        response = snapshot["response"]
        resource = "resources/" + response["content"]["_sha1"]
        actual = digest(archive.read(resource))
        assert response["status"] == 200 and actual == freeze["candidate"][name]
        responses.append({"url": url, "status": response["status"], "sha256": actual, "resource": resource})
assert Counter(row["url"] for row in responses) == {
    receipt["applyURL"]: 2, receipt["expectedDestination"]: 2,
}

for step in trail:
    for state in (step.get("before"), step.get("after")):
        if state and "url" in state:
            assert not state["search"] and not state["fragment"]
            assert state["url"] in {receipt["applyURL"], receipt["expectedDestination"]}
for step in ("NF-04", "NS-04"):
    assert indexed[step]["action"] == "Enter"
    assert indexed[step]["before"]["focus"] == "next"
    assert indexed[step]["after"]["url"] == receipt["expectedDestination"]
    assert indexed[step]["after"]["outcome"] == ""
for step, before, after in (
    ("NF-01", "BODY", "next"), ("NF-02", "next", "BODY"), ("NF-03", "BODY", "next"),
    ("F-01", "BODY", "note"), ("F-05", "note", "confirm"), ("F-06", "confirm", "note"),
    ("F-09", "confirm", "note"), ("F-10", "note", "confirm"), ("S-01", "BODY", "note"),
    ("S-04", "note", "confirm"), ("S-05", "confirm", "note"), ("S-08", "confirm", "note"),
    ("S-09", "note", "confirm"),
):
    row = indexed[step]
    assert (row["before"]["focus"], row["after"]["focus"]) == (before, after)
    assert any(event["type"] == "keydown" and event["isTrusted"] for event in row["events"])
assert indexed["NF-02"]["after"]["documentHasFocus"] is False
assert indexed["F-02-5"]["after"]["note"] == "bookn"
assert indexed["F-03"]["after"]["note"] == "book"
assert indexed["F-04"]["milliseconds"] >= 1250
for step, key, note in (("F-08", "Enter", "book"), ("S-07", "Space", "")):
    row = indexed[step]
    assert row["action"] == key and row["before"]["focus"] == "confirm"
    assert row["before"]["outcome"] == "" and row["after"]["outcome"] == "Reservation confirmed"
    assert row["before"]["note"] == note == row["after"]["note"]
    assert row["after"]["outcomeVisible"]
    assert any(event["type"] == "click" and event["isTrusted"] and event["target"] == "confirm"
               for event in row["events"])

print(json.dumps({
    "verified_at": datetime.now(timezone.utc).isoformat(),
    "run_id": run_id,
    "initial_round_archive_intact": True,
    "freeze_id": freeze["id"],
    "freeze_sha256": digest_file(freeze_path),
    "candidate_id": freeze["candidate_id"],
    "observations_verified": len(trail),
    "keyboard_actions_verified": len(key_calls),
    "file_responses_verified": responses,
    "focus_and_result_checks": "pass"
}, indent=2))
