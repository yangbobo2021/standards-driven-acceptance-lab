"""Audit the retained booking evidence and recompute each release gate."""

from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
FIXTURE = HERE.parent / "end-to-end-check" / "inputs" / "accessibility"


def require(value, context):
    if not value:
        raise ValueError(context)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def at(value):
    return datetime.fromisoformat(value)


def review_automatic():
    freeze = read(OUT / "freeze-auto.json")
    root = OUT / "automatic"
    for path, expected in freeze["files"].items():
        require(digest(HERE / path) == expected, ("frozen artifact", path))
    run = read(root / "receipt.json")
    require(at(freeze["frozen_at"]) < at(run["started"]) <= at(run["finished"]), "freeze before execution")
    candidate = {name: digest(FIXTURE / name) for name in ("apply.html", "confirm.html")}
    require(candidate == run["candidate"] and freeze["files"]["automatic.cjs"] == run["fixture_script_sha256"],
            "real candidate and runner identity")
    require(digest(root / "events.ndjson") == run["events_sha256"], "raw events")
    require(run["link"] and run["filled"] and run["skipped"] == "harness-assumption-failed", "genuine gap")
    for name in ("link", "filled", "skipped"):
        with ZipFile(root / f"{name}-playwright.zip") as trace:
            require(trace.testzip() is None, name)
    responses = run["responses"]
    require(len(responses) == 5, responses)
    for item in responses:
        require(item["status"] == 200 and item["sha256"] == item["expected_sha256"] ==
                candidate[item["path"].removeprefix("/")], item)

    observations = {item["id"]: item for item in lines(root / "events.ndjson")}
    require(observations["L01"]["after"]["focus"] == "next" and
            observations["L02"]["before"]["focus"] == "next" and observations["L02"]["after"]["focus"] == "BODY",
            "entry link can be focused and exited")
    require(observations["F-navigate"]["after"]["path"] == "/confirm.html" and
            observations["F04"]["after"]["note"] == "Desk", "filled branch entry and input")
    require(observations["F05"]["before"]["focus"] == "note" and observations["F05"]["after"]["focus"] == "confirm" and
            observations["F07"]["before"]["focus"] == "confirm" and observations["F07"]["after"]["focus"] == "note",
            "filled branch focus exits")
    require(observations["F06"]["before"]["result"] == "" and observations["F06"]["after"]["result_visible"] and
            observations["F06"]["after"]["result"] == "Reservation confirmed", "filled branch activation")
    gap = observations["S04"]
    require(gap["before"]["focus"] == "note" and gap["after"]["focus"] == "BODY" and
            not gap["after"]["document_focused"] and not gap["pass"] and
            all(f"S0{index}" not in observations for index in (5, 6, 7, 8)), "harness stopped before activation")
    return run, observations


def focus_has(row, expected):
    label = row["ax"].rsplit("The focused UI element is ", maxsplit=1)[-1]
    return f"ID: {expected}" in label


def recompute():
    automatic, observations = review_automatic()
    initial = read(OUT / "assessment-auto.json")
    plan = read(OUT / "plan-switch.json")
    partial = read(OUT / "manual-partial.json")
    partial_review = read(OUT / "assessment-partial.json")
    continuation = read(OUT / "manual-continuation.json")
    final = read(OUT / "assessment-final.json")
    require(at(automatic["finished"]) < at(initial["reviewed_at"]) < at(plan["frozen_at"]) <
            at(partial["started_at"]), "actual switch after initial review")
    require(at(partial["boundary"]["at"]) < at(partial_review["reviewed_at"]) <
            at(continuation["rows"][0]["at"]) < at(final["reviewed_at"]), "partial reviewed before complete branch")
    require(plan["prior_review_sha256"] == digest(OUT / "assessment-auto.json") and
            plan["automatic_receipt_sha256"] == digest(OUT / "automatic/receipt.json") and
            plan["candidate"] == automatic["candidate"] and
            plan["original_plan_sha256"] == digest(HERE / "DESIGN.md"), "method switch traceability")
    require(partial["switch_plan_sha256"] == digest(OUT / "plan-switch.json") and
            continuation["prior_receipt_sha256"] == partial_review["manual_receipt_sha256"] ==
            digest(OUT / "manual-partial.json") and continuation["partial_review_sha256"] ==
            final["prior_review_sha256"] == digest(OUT / "assessment-partial.json"), "immutable partial review")

    responses = lines(OUT / "responses.ndjson")
    prior = sorted((row["path"], row["sha256"]) for row in responses
                   if at(row["at"]) < at(plan["frozen_at"]))
    later = [row for row in responses if at(row["at"]) >= at(plan["frozen_at"])]
    require(prior == sorted((row["path"], row["sha256"]) for row in automatic["responses"]), "auto response binding")
    require([row["path"] for row in later] == ["/apply.html", "/confirm.html"] and
            all(row["status"] == 200 and row["sha256"] == automatic["candidate"][row["path"][1:]]
                and f'Chrome/{automatic["chrome"].split(".")[0]}.' in row["user_agent"] for row in later),
            "manual candidate byte identity and observed Chrome major version")

    prefix = partial["rows"]
    suffix = continuation["rows"]
    require([item["key"] for item in prefix] == ["Tab", "Return", "Tab", "Tab"] and
            [item["key"] for item in suffix] == ["space", "Shift+Tab", "Tab"], "keyboard-only sequence")
    require(focus_has(prefix[0], "next") and "/confirm.html" in prefix[1]["ax"] and
            focus_has(prefix[2], "note") and focus_has(prefix[3], "confirm"), "manual entry and note exit")
    require(partial["boundary"]["state"] == {
        "focus": "confirm", "note": "", "result": "", "result_visible": False
    }, "explicit pre-activation checkpoint")
    require(all(focus_has(row, item) for row, item in zip(suffix, ["confirm", "note", "confirm"], strict=True)),
            "post-result standard exits")
    for record, item in ((continuation["confirmation"], "confirm"), (continuation["departed"], "note")):
        require(urlsplit(record["url"]).path == "/confirm.html" and record["state"] == {
            "focus": item, "note": "", "result": "Reservation confirmed", "result_visible": True,
        }, "actual observable completion")

    ids = plan["reuse_ids"]
    require(len(set(ids)) == len(ids) and set(ids) <= observations.keys() and
            "S04" in ids and not observations["S04"]["pass"], "reuse observation distinct from harness verdict")
    for decision, state, eligible in ((initial, "insufficient_evidence", "blocked"),
                                      (partial_review, "insufficient_evidence", "blocked"),
                                      (final, "pass", "eligible")):
        require((decision["decision"], decision["release_eligibility"], decision["release_authorization"]) ==
                (state, eligible, None), decision["case_id"])
    require({check["requirement"]: check["status"] for check in final["checks"]} ==
            {"2.1.1": "pass", "2.1.2": "pass"}, "scoped criteria")
    return {"candidate": automatic["candidate"], "auto": initial["decision"],
            "after_switch_before_activation": partial_review["decision"], "complete": final["decision"],
            "automatic_key_observations_retained": len(ids), "manual_observed_keys_before_activation": len(prefix),
            "additional_manual_keys_for_closure": len(suffix), "manual_responses_bound": len(later),
            "eligibility": final["release_eligibility"], "production_authorization": None}


if __name__ == "__main__":
    print(json.dumps(recompute(), ensure_ascii=False, indent=2))
