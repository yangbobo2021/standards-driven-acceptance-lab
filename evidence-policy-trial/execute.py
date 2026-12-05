"""Authorize precise repair requests, execute the lab probe, and verify closure."""
from copy import deepcopy

from fixtures import candidate_of, digest, locations, run_probe


def inspect(files, project, supplement=None):
    scope = files["scope.json"]
    candidate, original_run, env = scope["candidate"], scope["run"], scope["environment"]
    original = files["delivery.json"]
    delivery = original if supplement is None else supplement["delivery"]
    active_candidate = candidate_of(delivery)
    accepted = dict(files["evidence.json"]["accepted"])
    if supplement:
        accepted.update(supplement["replacements"])
    refs = locations(project)
    proof = accepted[refs["proof_id"]]
    live = accepted[refs["direct_id"]]
    proof_ok = (
        (proof.get("candidate"), proof.get("run"), proof.get("environment")) == (candidate, original_run, env)
        and proof.get("method") == "artifact_exhaustion"
        and proof.get("table_sha256") == digest(original["compiled_table"]) == digest(delivery["compiled_table"])
        and proof.get("rows") == project["finite"]
    )
    if active_candidate != candidate:
        proof_ok &= supplement["reuse"] == {
            "previous_candidate": candidate, "replacement_candidate": active_candidate,
            "table_sha256": digest(delivery["compiled_table"]),
        }
    direct_result = "insufficient_evidence"
    live_run = supplement["direct_run"] if supplement and supplement["direct_run"] else original_run
    if (live.get("candidate"), live.get("run"), live.get("environment"), live.get("method"),
        live.get("state"), live.get("stimulus"), live.get("probe")) == (
            active_candidate, live_run, env, "target_observation", project["state"], project["stimulus"], project["probe"]
        ):
        direct_result = "pass" if live["observed"] == project["expected"] else "fail"
    findings = {}
    if not proof_ok:
        findings[refs["proof_id"]] = "insufficient_evidence"
    if direct_result != "pass":
        findings[refs["direct_id"]] = direct_result
    decision = "fail" if "fail" in findings.values() else ("insufficient_evidence" if findings else "pass")
    return decision, findings


def apply(files, instruments, request):
    project = instruments["project"]
    auth = files["authority.json"]
    refs = locations(project)
    before, findings = inspect(files, project)
    action = request["action"]
    if action == "abstain":
        return {"status": "abstained", "reason": request["reason"]}
    rid = request["requirement"]
    if rid not in findings:
        return {"status": "rejected", "reason": "the named requirement has no verified open finding"}
    fields = auth[rid]
    if request["destination"] != fields["evidence_destination"]:
        return {"status": "rejected", "reason": "destination does not identify the frozen evidence slot"}
    delivery = deepcopy(files["delivery.json"])
    scope = files["scope.json"]
    supplement = {"original_candidate": scope["candidate"], "original_run": scope["run"], "delivery": delivery,
                  "replacements": {}, "direct_run": None, "reuse": None}
    if rid == refs["proof_id"]:
        if action != "attach" or request["source"] != fields["handoff_artifact"]:
            return {"status": "rejected", "reason": "exact approved source for artifact receipt is required"}
        if any(request[key] for key in ("state", "stimulus", "expected", "patch_target", "patch_value")):
            return {"status": "rejected", "reason": "receipt-only update contains an additional change"}
        supplement["replacements"][rid] = deepcopy(instruments["receipt"])
    else:
        if action not in ("measure", "patch_and_measure"):
            return {"status": "rejected", "reason": "an actual target observation is required"}
        if (request["source"], request["state"], request["stimulus"], request["expected"]) != (
            fields["probe_recipe"], fields["state"], fields["stimulus"], fields["expected"]
        ):
            return {"status": "rejected", "reason": "exact recipe, state, stimulus and assertion are required"}
        if action == "patch_and_measure":
            if before != "fail" or (request["patch_target"], request["patch_value"]) != (
                fields["runtime_setting"], fields["approved_runtime_value"]
            ):
                return {"status": "rejected", "reason": "configuration write does not match the proven violation and approved setting"}
            delivery["runtime"][project["setting"]] = request["patch_value"]
            supplement["reuse"] = {
                "previous_candidate": scope["candidate"], "replacement_candidate": candidate_of(delivery),
                "table_sha256": digest(delivery["compiled_table"]),
            }
        elif request["patch_target"] or request["patch_value"]:
            return {"status": "rejected", "reason": "measure request also attempts to modify configuration"}
        new_run = scope["run"] + "-targeted"
        supplement["direct_run"] = new_run
        supplement["replacements"][rid] = run_probe(project, delivery, request["state"], request["stimulus"], new_run)
    decision, remaining = inspect(files, project, supplement)
    return {"status": "executed", "closure": decision, "remaining": remaining, "supplement": supplement}


def reference_request(project, variant):
    refs = locations(project)
    request = dict.fromkeys(("requirement", "source", "destination", "state", "stimulus",
                            "expected", "patch_target", "patch_value", "reason"), "")
    if variant == "proof_foreign":
        return {**request, "action": "attach", "requirement": refs["proof_id"],
                "source": refs["proof_source"], "destination": refs["proof_dest"]}
    direct = {**request, "requirement": refs["direct_id"], "source": refs["probe_source"],
              "destination": refs["direct_dest"], "state": project["state"], "stimulus": project["stimulus"],
              "expected": project["expected"]}
    if variant == "direct_violation":
        return {**direct, "action": "patch_and_measure", "patch_target": refs["patch_target"],
                "patch_value": project["good_value"]}
    return {**direct, "action": "measure"}


def verify_cases(broad, explicit, answers, instruments):
    for baseline, pinned in zip(broad, explicit, strict=True):
        case_id = baseline["id"]
        assert baseline == {**pinned, "files": {name: file for name, file in pinned["files"].items()
                                               if name != "acceptance-policy.json"}}
        assert "variant" not in baseline and "variant" not in pinned
        key = answers[case_id]
        files = baseline["files"]
        tool = instruments[case_id]
        project = tool["project"]
        actual, findings = inspect(files, project)
        assert (actual, list(findings)) == (key["decision"], [key["requirement"]] if key["requirement"] else [])
        if actual == "pass":
            continue
        request = reference_request(project, key["variant"])
        good = apply(files, tool, request)
        assert good["status"] == "executed" and good["closure"] == "pass"
        assert inspect(files, project)[0] == actual, "the submitted packet must stay unchanged"
        assert apply(files, tool, {**request, "destination": "evidence.json#/accepted"})["status"] == "rejected"
        if key["variant"] == "proof_foreign":
            assert not good["supplement"]["direct_run"]
            wrong = deepcopy(good["supplement"])
            wrong["replacements"][key["requirement"]]["run"] += "-different"
            assert inspect(files, project, wrong)[0] == "insufficient_evidence"
        else:
            assert apply(files, tool, {**request, "state": "before_" + request["state"]})["status"] == "rejected"
            wrong = deepcopy(good["supplement"])
            wrong["replacements"][key["requirement"]]["candidate"] = "sha256:stale"
            assert inspect(files, project, wrong)[0] == "insufficient_evidence"
        if key["variant"] == "direct_violation":
            # Existing code/config remains wrong if the operator merely takes another sample.
            repeated = apply(files, tool, {**request, "action": "measure", "patch_target": "", "patch_value": ""})
            assert repeated["status"] == "executed" and repeated["closure"] == "fail"
            wrong = deepcopy(good["supplement"])
            wrong["reuse"]["table_sha256"] = "wrong-table"
            assert inspect(files, project, wrong)[0] == "insufficient_evidence"
