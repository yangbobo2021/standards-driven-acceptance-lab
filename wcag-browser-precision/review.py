"""Recompute the paired booking decisions from the frozen requirements and raw evidence."""

import importlib.util
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ARCHIVE = LAB / "wcag-keyboard-switch"
EVIDENCE = "wcag-keyboard-switch/outputs/"

spec = importlib.util.spec_from_file_location("booking_archive", ARCHIVE / "verify.py")
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)


def read_evidence():
    automatic, events = archive.review_automatic()
    out = ARCHIVE / "outputs"
    plan = archive.read(out / "plan-switch.json")
    partial = archive.read(out / "manual-partial.json")
    final = archive.read(out / "manual-continuation.json")
    responses = archive.lines(out / "responses.ndjson")
    archive.require(plan["candidate"] == automatic["candidate"] and
                    plan["automatic_receipt_sha256"] == archive.digest(out / "automatic/receipt.json") and
                    partial["switch_plan_sha256"] == archive.digest(out / "plan-switch.json") and
                    final["prior_receipt_sha256"] == archive.digest(out / "manual-partial.json"),
                    "candidate and observation chain")

    before = partial["rows"]
    after = final["rows"]
    rows = before + after
    archive.require([step["key"] for step in rows] ==
                    ["Tab", "Return", "Tab", "Tab", "space", "Shift+Tab", "Tab"], "keyboard sequence")
    tabs = {step["ax"].split(",", 1)[0] for step in rows}
    archive.require(len(tabs) == 1 and next(iter(tabs)).startswith("Browser tab: "), "one observed tab")
    archive.require(archive.focus_has(before[0], "next") and
                    "/confirm.html" in before[1]["ax"] and
                    urlsplit(before[2]["url"]).path == "/confirm.html" and
                    archive.focus_has(before[2], "note") and archive.focus_has(before[3], "confirm"),
                    "navigation, focus entry and focus exit")
    archive.require(partial["boundary"]["state"] == {
        "focus": "confirm", "note": "", "result": "", "result_visible": False
    }, "blank pre-activation state")
    for record, focus in ((final["confirmation"], "confirm"), (final["departed"], "note")):
        archive.require(urlsplit(record["url"]).path == "/confirm.html" and record["state"] == {
            "focus": focus, "note": "", "result": "Reservation confirmed", "result_visible": True
        }, "observable completion and keyboard departure")
    archive.require(all(archive.focus_has(step, focus)
                        for step, focus in zip(after, ("confirm", "note", "confirm"), strict=True)),
                    "post-result focus sequence")

    browser_requests = [(line, entry) for line, entry in enumerate(responses, 1)
                        if archive.at(entry["at"]) >= archive.at(plan["frozen_at"])]
    archive.require([entry["path"] for _, entry in browser_requests] == ["/apply.html", "/confirm.html"] and
                    all(entry["status"] == 200 and entry["sha256"] == automatic["candidate"][entry["path"][1:]]
                        for _, entry in browser_requests), "operator session candidate response")
    entry, confirmation = (archive.at(item["at"]) for _, item in browser_requests)
    archive.require(entry < archive.at(before[0]["at"]) < confirmation <= archive.at(before[1]["at"]) and
                    archive.at(before[-1]["at"]) < archive.at(partial["boundary"]["at"]) <
                    archive.at(after[0]["at"]) < archive.at(after[-1]["at"]), "session chronology")
    archive.require(all(urlsplit(url).query == "" for url in
                        [automatic["base"], partial["initial_url"]] + [step["url"] for step in rows]),
                    "unmodified entry conditions")
    tokens = {re.search(r"\bChrome/([\d.]+)", response["user_agent"])[1] for _, response in browser_requests}
    archive.require(len(tokens) == 1 and "本地 Chrome" in partial["browser"] and
                    "浏览器连接器识别为 Chrome" in final["browser_identity"]["manual"], "observed Chrome identity")
    token = tokens.pop()
    reuse_ids = plan["reuse_ids"]
    archive.require(len(reuse_ids) == len(set(reuse_ids)) and set(reuse_ids) <= events.keys() and
                    "S04" in reuse_ids and not events["S04"]["pass"], "only recorded automatic observations")
    return {
        "candidate": automatic["candidate"],
        "automation": {
            "major": automatic["chrome"].split(".")[0],
            "full": automatic["chrome"],
            "version_source": EVIDENCE + "automatic/receipt.json#/chrome",
            "rows": reuse_ids,
        },
        "operator": {
            "major": token.split(".")[0],
            "full": None,
            "user_agent_token": "Chrome/" + token,
            "version_sources": [EVIDENCE + f"responses.ndjson:{line}" for line, _ in browser_requests] +
                               [EVIDENCE + "manual-continuation.json#/browser_identity"],
            "rows": [step["id"] for step in rows],
        },
        "behavior": {
            "2.1.1": {"filled": ["F-navigate", "F04", "F06"], "skipped": ["M02", "M05"]},
            "2.1.2": {"filled": ["L01", "L02", "F05", "F07"], "skipped": ["M03", "M04", "M06"]},
        },
    }


def decide(case, observed):
    required = case["version"]
    versions = {}
    for method in ("automation", "operator"):
        actual = observed[method][case["precision"]]
        status = "insufficient_evidence" if actual is None else ("pass" if actual == required else "fail")
        versions[method] = {"observed": actual, "status": status}

    states = {item["status"] for item in versions.values()}
    decision = "fail" if "fail" in states else ("insufficient_evidence" if "insufficient_evidence" in states else "pass")
    blocked = decision != "pass"
    return {
        "case_id": case["id"],
        "precision": case["precision"],
        "required_chrome": required,
        "versions": versions,
        "checks": [
            {"requirement": requirement, "status": decision, "observed_behavior": observations}
            for requirement, observations in observed["behavior"].items()
        ],
        "findings": ([{
            "id": "BOOKING-BROWSER-01",
            "scope": "无备注分支的逐键确认、结果和随后焦点退出，影响 2.1.1 及 2.1.2。",
            "basis": "DESIGN.md#两份项目条件",
            "reason": "逐键会话只有主版本证据。完整版本收据仅关联自动化运行，该运行未完成无备注分支。",
            "evidence": observed["operator"]["version_sources"] + [observed["automation"]["version_source"]],
            "remediation": "补交绑定原逐键会话的可信完整版本记录。若无法补交，只重取无备注分支所缺的键盘证据，并留存该次运行的完整版本。保留已有效的自动化原件。",
        }] if versions["operator"]["status"] == "insufficient_evidence" else []),
        "decision": decision,
        "release_eligibility": "blocked" if blocked else "eligible",
        "release_authorization": None,
    }


def main():
    protocol = archive.read(HERE / "protocol.json")
    for name, expected in protocol["inputs"].items():
        archive.require(archive.digest(LAB / name) == expected, f"frozen input changed: {name}")
    observed = read_evidence()
    result = {
        "protocol_sha256": archive.digest(HERE / "protocol.json"),
        "skill_commit": protocol["skill_commit"],
        "scope": protocol["scope"],
        "evidence": observed,
        "decisions": [decide(case, observed) for case in protocol["cases"]],
        "new_product_runs": 0,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
