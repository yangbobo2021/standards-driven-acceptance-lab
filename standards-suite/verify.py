"""Recompute eight scoped decisions and exercise incomplete or false submissions."""

import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import itertools
import json
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PASS = "pass"
FAIL = "fail"
MISSING = "insufficient_evidence"
INVALID = "invalid_submission"

DELIVERABLES = {
    "gb-rusp": ("product-user-index.json", "test-plan.json", "test-description.json", "test-results.json"),
    "iso-rusp": ("offered-scope.json", "plan.json", "description.json", "results.json"),
    "iso-measurement": ("quality-measures.json",),
    "iso-process": ("strategy.json", "monitoring.json", "completion.json"),
    "asvs-headers": ("requirement-matrix.json",),
    "wcag-keyboard": ("page-state-inventory.json",),
    "nasa-assurance": ("hazard-assurance-index.json", "decision-witnesses.json"),
    "faa-assurance": ("certification-evidence-index.json", "bounded-check.json"),
}
IDS = {
    "gb-rusp": "gb-t-25000-51-2016", "iso-rusp": "iso-iec-25051-2014",
    "iso-measurement": "iso-iec-25023-2016", "iso-process": "iso-iec-ieee-29119-2-2021",
    "asvs-headers": "owasp-asvs-5-0", "wcag-keyboard": "wcag-2.2",
    "nasa-assurance": "nasa-std-8739-8b", "faa-assurance": "faa-ac-20-115d",
}
ROUND_CODES = {
    "gb-rusp": "GB", "iso-rusp": "ISO51", "iso-measurement": "M", "iso-process": "PROC",
    "asvs-headers": "ASVS", "wcag-keyboard": "WCAG", "nasa-assurance": "NASA", "faa-assurance": "FAA",
}
FUNCTIONS = {"F01", "F02", "F03"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(condition, detail):
    if not condition:
        raise ValueError(detail)


def materials(runs):
    raw = {file.stem: read(file) for file in (runs / "raw").glob("*.json")}
    source = runs / "candidate.zip"
    candidate = sha(source.read_bytes())
    for group in ("build", "functional", "browser", "http", "execution", "coverage"):
        need(raw[group]["candidate_sha256"] == candidate, group)
    with ZipFile(source) as archive:
        need(archive.testzip() is None, source)
        need(all(claim in archive.read("PRODUCT.md").decode() for claim in FUNCTIONS), "claims")
        need("Review Desk 1.0" in archive.read("USER.md").decode(), "guide version")
        need(raw["build"]["binary_sha256"] == raw["coverage"]["binary_sha256"] ==
             sha(archive.read("decision")), "binary origin")
        need(raw["build"]["decision_source_sha256"] == sha(archive.read("decision.c")), "source origin")
    timing = raw["execution"]
    need(timing["plan_sha256"] == sha((runs / "raw/plan.json").read_bytes()), "frozen plan identity")
    times = [raw["plan"]["frozen_at"], timing["started_at"], timing["completed_at"]]
    need([datetime.fromisoformat(item) for item in times] == sorted(datetime.fromisoformat(item) for item in times),
         "test dates")
    for key, name in (("functional", "functional.json"), ("browser", "browser.json"), ("http", "http.json"),
                      ("coverage", "decision-mcdc.txt")):
        need(timing["sources"][key] == sha((runs / "raw" / name).read_bytes()), key)
    need(raw["coverage"]["profile_sha256"] == sha((runs / "raw/decision.profdata").read_bytes()), "profile digest")
    raw["mcdc"] = (runs / "raw/decision-mcdc.txt").read_text(encoding="utf-8")
    return candidate, raw


def application_results(raw):
    functional = raw["functional"]["rows"]
    matrix = {tuple(row["input"]): row["actual"] for row in functional}
    outcomes = {bits: ("Ready" if bits == (1, 1, 0) else "Hold") for bits in itertools.product((0, 1), repeat=3)}
    correct = (len(functional) == 8 and matrix == outcomes and all(row["status"] == 200 and
               row["expected"] == outcomes[tuple(row["input"])] for row in functional))
    steps = raw["browser"]["steps"]
    opened = any(step["path"] == "/review" and step["focus"] == "evidence" for step in steps)
    toggled = any(step["checked"] == ["evidence", "reviewed", "defect"] for step in steps)
    returned = len(steps) > 1 and steps[-2]["focus"] == "return-home" and steps[-1]["path"] == "/"
    return {
        "F01": (opened, opened and toggled),
        "F02": (len(matrix) == 8, correct),
        "F03": (returned, returned and steps[-1]["key"] == "Enter"),
    }


def keyboard_flow(raw):
    steps = raw["browser"]["steps"]
    paths = [step["path"] for step in steps]
    controls = {"open-review", "evidence", "reviewed", "defect", "evaluate", "return-home", "redo-review"}
    exits = {a["focus"] for a, b in zip(steps, steps[1:])
             if a["focus"] != b["focus"] and b["key"] in ("Tab", "Shift+Tab")}
    return (set(paths) == {"/", "/review", "/result"} and
            raw["browser"]["input"] == "keyboard-only" and
            {step["outcome"] for step in steps if step["outcome"]} == {"Ready", "Hold"} and
            any(a["focus"] == "redo-review" and b["path"] == "/review" and b["key"] == "Enter"
                for a, b in zip(steps, steps[1:])) and
            controls <= {step["focus"] for step in steps} and controls <= exits and
            paths[-1] == "/" and steps[-2]["focus"] == "return-home")


def mcdc_verified(raw, witnesses):
    rows = raw["functional"]["rows"]
    actual = {tuple(row["input"]): row["actual"] for row in rows}
    pairs = witnesses["conditions"]
    if [item["condition"] for item in pairs] != ["evidence", "reviewed", "open_defect"]:
        return False
    for index, pair in enumerate(pairs):
        a, b = tuple(pair["true_vector"]), tuple(pair["other_vector"])
        if [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y] != [index]:
            return False
        if {actual.get(a), actual.get(b)} != {"Ready", "Hold"}:
            return False
    return ("MC/DC Coverage for Decision: 100.00%" in raw["mcdc"] and
            set(re.findall(r"(C[123])-Pair: covered:", raw["mcdc"])) == {"C1", "C2", "C3"})


def assess(case, packet, candidate, raw):
    expected_files = DELIVERABLES[case]
    if any(file not in packet for file in expected_files):
        return MISSING
    if packet["deliverables.json"]["profile"] != IDS[case] or any(
            record["candidate_sha256"] != candidate for record in packet.values()):
        return MISSING
    need(packet["deliverables.json"]["release_authorization"] is None, "No lab approval")
    observed = application_results(raw)
    if case in ("gb-rusp", "iso-rusp"):
        plan = packet["test-plan.json"] if case == "gb-rusp" else packet["plan.json"]
        test = packet["test-description.json"] if case == "gb-rusp" else packet["description.json"]
        results = packet["test-results.json"] if case == "gb-rusp" else packet["results.json"]
        claims = packet["product-user-index.json"] if case == "gb-rusp" else packet["offered-scope.json"]
        need(set(claims["claims"]) == set(plan["scope"]) == set(observed) and
             test["vectors"] == raw["plan"]["vectors"], case)
        if case == "gb-rusp":
            descriptions = {row["id"]: row for row in test["cases"]}
            execution = {row["case_id"]: row for row in results["execution"]}
            if descriptions.keys() != execution.keys() or len(descriptions) != 9:
                return MISSING
            if any(not all(row.get(field) for field in ("objective", "input", "boundary", "steps", "expected_output", "verdict"))
                   for row in descriptions.values()):
                return MISSING
        if not all(exists and correct for exists, correct in observed.values()):
            return FAIL
        if {row["id"]: (row["implemented"], row["correct"]) for row in results["summary"]} != observed:
            return INVALID
        return PASS
    if case == "iso-measurement":
        measures = packet["quality-measures.json"]
        rows = {item["id"]: (item["implemented"], item["correct"]) for item in measures["functions"]}
        if measures["denominator"] != len(observed) or rows != observed:
            return INVALID
        recalculated = {key: 1 - sum(not item[index] for item in rows.values()) / len(rows)
                        for index, key in enumerate(("FCp-1-G", "FCr-1-G"))}
        if recalculated != measures["measures"]:
            return INVALID
        need(measures["threshold_source"] == "BASELINE.md project decision" and measures["threshold"] == 1.0,
             "threshold identity")
        return PASS if all(value >= measures["threshold"] for value in recalculated.values()) else FAIL
    if case == "iso-process":
        strategy, monitor, final = (packet[name] for name in ("strategy.json", "monitoring.json", "completion.json"))
        if strategy["exit_criteria"] != raw["plan"]["exit_criteria"] or final["exit_criteria"] != strategy["exit_criteria"]:
            return INVALID
        completed = datetime.fromisoformat(final["reported_at"]) >= datetime.fromisoformat(raw["execution"]["completed_at"])
        counts = (monitor["planned"], monitor["executed"], monitor["passed"])
        if not completed or counts != (8, len(raw["functional"]["rows"]),
                                      sum(row["expected"] == row["actual"] for row in raw["functional"]["rows"])):
            return INVALID
        return PASS if counts == (8, 8, 8) and all(all(row) for row in observed.values()) and not final["unresolved_blockers"] else FAIL
    if case == "asvs-headers":
        exchanges = raw["http"]["exchanges"]
        matrix = packet["requirement-matrix.json"]["rows"]
        if any(not all(row.get(key) for key in ("applicability", "method", "status", "evidence", "retest"))
               or "defects" not in row for row in matrix):
            return INVALID
        need({row["id"] for row in matrix} ==
             {"v5.0.0-3.4.4", "v5.0.0-3.4.5"}, case)
        if {row["status"] for row in exchanges} != {200, 404, 405}:
            return MISSING
        return PASS if all(row["headers"].get("x-content-type-options") == "nosniff" and
                           row["headers"].get("referrer-policy") == "no-referrer" for row in exchanges) else FAIL
    if case == "wcag-keyboard":
        inventory = packet["page-state-inventory.json"]
        need(set(inventory["criteria"]) == {"2.1.1", "2.1.2"}, case)
        return PASS if keyboard_flow(raw) else MISSING
    if case == "nasa-assurance":
        need(mcdc_verified(raw, packet["decision-witnesses.json"]), "decision witnesses")
        baseline = packet["hazard-assurance-index.json"]
        return MISSING if not baseline["formal_safety_critical_classification"] or not baseline["accepted_safety_baseline"] else INVALID
    if case == "faa-assurance":
        claims = packet["bounded-check.json"]
        rows = raw["functional"]["rows"]
        counterexamples = [row["input"] for row in rows if row["actual"] == "Ready" and row["input"] != [1, 1, 0]]
        need(claims["rows_checked"] == len(rows) == 8 and claims["counterexamples"] == counterexamples,
             "bounded check")
        index = packet["certification-evidence-index.json"]
        prerequisites = ("airborne_certification_basis", "assigned_software_level", "accepted_psac", "licensed_objective_matrix")
        return MISSING if any(not index[name] for name in prerequisites) else INVALID
    raise ValueError(case)


def negative_checks(packets, candidate, raw):
    records = []

    def exercise(name, case, expected, invalidate):
        packet = deepcopy(packets[case])
        originals = deepcopy(raw)
        invalidate(packet, originals)
        decision = assess(case, packet, candidate, originals)
        need(decision == expected, (name, case, decision, expected))
        records.append({"case": case, "mutation": name, "decision": decision})

    exercise("withheld case description", "gb-rusp", MISSING, lambda packet, _: packet.pop("test-description.json"))
    exercise("test results quote another candidate", "iso-rusp", MISSING,
             lambda packet, _: packet["results.json"].update(candidate_sha256="another-release"))
    exercise("wrong functional denominator", "iso-measurement", INVALID,
             lambda packet, _: packet["quality-measures.json"].update(denominator=8))
    exercise("completion report absent", "iso-process", MISSING, lambda packet, _: packet.pop("completion.json"))
    exercise("remove nosniff on the 404", "asvs-headers", FAIL,
             lambda _, originals: next(row for row in originals["http"]["exchanges"]
                                       if row["status"] == 404)["headers"].pop("x-content-type-options"))
    exercise("trace ends before the result", "wcag-keyboard", MISSING,
             lambda _, originals: originals["browser"].update(steps=[
                 row for row in originals["browser"]["steps"] if row["path"] != "/result"]))
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, default=ROOT / "runs")
    parser.add_argument("--reviews", type=Path, default=ROOT / "reviews.json")
    parser.add_argument("--raw-only", action="store_true")
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    candidate, raw = materials(args.runs)
    manifest = read(args.runs / "manifest.json")
    need(manifest["candidate_sha256"] == candidate and manifest["candidate_path"] == "candidate.zip" and
         manifest["packs"] == {profile: f"packs/{case}/deliverables.json" for case, profile in IDS.items()} and
         all((args.runs / item).is_file() for item in manifest["shared_evidence"]), "suite index")
    packets = {case: {file.name: read(file) for file in (args.runs / "packs" / case).glob("*.json")}
               for case in DELIVERABLES}
    outcomes = {case: assess(case, packet, candidate, raw) for case, packet in packets.items()}
    expected = read(ROOT / "expected.json")
    need(outcomes == expected, outcomes)
    failures = negative_checks(packets, candidate, raw)
    for case, decision in outcomes.items():
        print(case, decision)
    if args.write:
        with args.write.open("x", encoding="utf-8") as stream:
            json.dump({"candidate_sha256": candidate, "scoped_decisions": outcomes, "negative_controls": failures},
                      stream, indent=2)
            stream.write("\n")
    if not args.raw_only:
        reviews = read(args.reviews)
        need(reviews.keys() == outcomes.keys(), "review keys")
        for case, item in reviews.items():
            need(item["case_id"] == ROUND_CODES[case] and item["profile"] == IDS[case] and item["reviewer"], case)
            decision_basis = item.get("formal_gate", item)
            need(decision_basis["decision"] == outcomes[case] and item["release_authorization"] is None,
                 (case, decision_basis["decision"]))
            need(item["checks"] and item["scope"], case)
            if decision_basis["decision"] != PASS:
                need(decision_basis["findings"], case)
            for finding in decision_basis["findings"]:
                need(all(finding[key] for key in ("kind", "location", "basis", "observed", "impact", "fix")), finding)
    print(f"Verified {len(outcomes)} profile packets and {len(failures)} negative controls.")
    if not args.raw_only:
        print(f"Verified {len(outcomes)} independent reviews.")


if __name__ == "__main__":
    main()
