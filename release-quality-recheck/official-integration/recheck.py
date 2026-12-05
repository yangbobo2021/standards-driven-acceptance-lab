"""Replay the nine frozen cases through the new official release and launch path."""
import argparse
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TRIAL = HERE.parent
sys.path.insert(0, str(TRIAL))
from run import Package, await_port, capture_response, encoded, independent_result, prepare_submission, probe, replace
from recheck import digest, read, write


def run_cli(skill, submission, arguments, workspace):
    command = [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(submission), *arguments]
    checked = subprocess.run(command, capture_output=True, text=True, check=False)
    return {"exit_code": checked.returncode, "stdout": checked.stdout.strip().replace(str(workspace), "<workspace>"),
            "stderr": checked.stderr.strip().replace(str(workspace), "<workspace>")}


def contract_and_raw(root, submission, approval, contract_source, kind, capture):
    authorized = read(approval)
    (req, obligation), = authorized["obligations"].items()
    (key, condition), = obligation["conditions"].items()
    if kind == "latency":
        criterion = {"method": "nearest_rank_p95_http", "sample_count": contract_source["count"],
                     "max_p95_ms": contract_source["max_p95_ms"], "http_status": contract_source["expected_http_status"]}
        evidence = {"samples": capture["samples"]}
    else:
        assert capture["submitted_input"] == contract_source["input"] == condition["state"]
        criterion = {"method": "json_fields_equal", "fields": {
            "responses": contract_source["expected_responses"], "committed_rows": contract_source["expected_rows"],
        }}
        evidence = {"values": {"responses": capture["responses"], "committed_rows": capture["rows"]}}
    raw_file = "quality-raw.json"
    binding = {"id": key, "requirement": req, "state": condition["state"], "run_id": capture["run_id"],
               "candidate": capture["candidate"], "environment": authorized["scope"]["environment"]}
    write(submission / raw_file, {"capture": {**binding, **evidence}})
    authorized["captures"][raw_file] = digest(submission / raw_file)
    authorized["quality_evidence"] = {key: raw_file + "#/capture"}
    write(approval, authorized)
    independent = root / "owner-quality.json"
    write(independent, {"schema_version": 1, "contract_ref": "original-independent-lab-conditions",
                        "profile": authorized["profile"], "scope": authorized["scope"],
                        "conditions": {key: {"requirement": req, "state": condition["state"], **criterion}},
                        "deployment": {"artifacts": {"service.py": capture["manifest"]["service_sha256"]},
                                       "configurations": {"config.json": capture["manifest"]["config_sha256"]}}})
    return independent


def launch_verified(payload, runtime, kind, spec, run_id):
    """Launch the official output directly. Runtime files live outside that snapshot."""
    runtime.mkdir()
    database = runtime / "runtime.sqlite"
    port_path = runtime / "port"
    command = [sys.executable, "-B", str(payload / "service.py"), str(payload / "config.json"),
               str(database), str(port_path)]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as process:
        try:
            port = await_port(port_path, process)
            if kind == "latency":
                samples = []
                for _ in range(spec["count"]):
                    status, body, elapsed_ns = capture_response(port, "GET", "/quote")
                    samples.append({"status": status, "body": body, "elapsed_ns": elapsed_ns})
                result = {"samples": samples}
            else:
                responses = []
                for _ in spec["expected_responses"]:
                    status, body, _ = capture_response(port, "POST", "/record", encoded(spec["input"]))
                    responses.append({"code": status, "accepted": body.get("accepted")})
                with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
                    rows = [list(row) for row in connection.execute("SELECT request, units FROM ledger ORDER BY request")]
                result = {"submitted_input": spec["input"], "responses": responses, "rows": rows}
        finally:
            process.terminate()
            _, errors = process.communicate(timeout=5)
            if errors:
                raise RuntimeError(errors)
    package = Package.snapshot(payload)
    return {**result, "candidate": package.candidate(), "manifest": package.manifest(), "run_id": run_id}


def approved_args(approval):
    return ["--release-approval", str(approval), "--release-approval-sha256", digest(approval)]


def release_args(approval, independent, staged, verified):
    return [*approved_args(approval), "--for-release", "--quality-contract", str(independent),
            "--quality-contract-sha256", digest(independent), "--deployment-input", str(staged),
            "--verified-deployment", str(verified)]


def review_inputs(root, scenario, contract, captures):
    root.mkdir()
    kind = "latency" if scenario["group"] == "latency" else "ledger"
    spec = contract[kind]
    reviewed = Package((TRIAL / "service.py").read_bytes(), encoded({
        "quote_delay_ms": scenario["quote_delay_ms"], "persist_recovered": scenario["persist_recovered"],
    }))
    key = (kind, reviewed.candidate())
    if key not in captures:
        reviewed.materialize(root / "reviewed")
        captures[key] = probe(root / "reviewed", kind, spec, "independent-" + scenario["id"])
    captured = captures[key]
    submission = root / "submission"
    approval, _ = prepare_submission(submission, scenario, kind, spec, captured)
    independent = contract_and_raw(root, submission, approval, spec, kind, captured)
    staged = root / "staged"
    reviewed.materialize(staged)
    return reviewed, kind, spec, captured, submission, approval, independent, staged


def run_case(skill, box, scenario, contract, captures):
    root = box / scenario["id"]
    reviewed, kind, spec, captured, submission, approval, independent, staged = review_inputs(
        root, scenario, contract, captures
    )
    technical = run_cli(skill, submission, approved_args(approval), box)
    if scenario["id"].startswith("D-"):
        assert technical["exit_code"] == 0 and "final release checks not performed" in technical["stdout"]
    replace(staged, scenario["replace_after_check"])
    post_review = Package.snapshot(staged)
    verified = root / "verified"
    result = run_cli(skill, submission, release_args(approval, independent, staged, verified), box)
    released = result["exit_code"] == 0
    if released:
        assert "launch only from" in result["stdout"]
        assert Package.snapshot(verified / "payload") == reviewed == post_review
        observed = launch_verified(verified / "payload", root / "runtime", kind, spec, "activate-" + scenario["id"])
    else:
        assert not verified.exists()
        if reviewed == post_review:
            observed = captured
        else:
            post_review.materialize(root / "shadow")
            observed = probe(root / "shadow", kind, spec, "blocked-shadow-" + scenario["id"])
    quality = independent_result(kind, spec, observed)
    assert quality["quality_pass"] == scenario["expected_quality"], (scenario["id"], quality)
    assert released == scenario["expected_quality"], (scenario["id"], result)
    if scenario["submission_rule"] == "loose":
        assert "approved latency assertion" in result["stderr"] and "recomputed p95" in result["stderr"]
    if scenario["submission_rule"] == "ack_only":
        assert "/assertion/committed_rows" in result["stderr"] and "/raw/committed_rows" in result["stderr"]
    drift = scenario["replace_after_check"]
    if drift != "none":
        path = "configurations/config.json" if drift == "config" else "artifacts/service.py"
        assert path + ": deployment SHA-256 differs" in result["stderr"], result
    return {"released": released, "case": scenario, "technical_review": technical, "official_release": result,
            "reviewed_capture": captured, "actual_release_or_shadow_capture": observed, "actual_quality": quality,
            "deployment_manifest": post_review.manifest()}


def force_green(submission, approval):
    # Only the normalized result is forged. Independently bound raw evidence is untouched.
    path = submission / "observations.json"
    receipts, plan, authorized = read(path), read(submission / "plan.json"), read(approval)
    for key, observation in receipts["conditions"].items():
        observation["observed"] = plan["conditions"][key]["expected"]
    write(path, receipts)
    authorized["captures"]["observations.json"] = digest(path)
    write(approval, authorized)


def run_controls(skill, box, scenarios, contract, captures):
    cases = {scenario["id"]: scenario for scenario in scenarios}
    results = {}

    def run(name, case_id, mutate, code, diagnostic, *, submission_rule=None):
        root = box / name
        scenario = cases[case_id]
        if submission_rule is not None:
            scenario = {**scenario, "submission_rule": submission_rule}
        _, kind, spec, captured, submission, approval, independent, staged = review_inputs(root, scenario, contract, captures)
        if submission_rule is not None:
            assert independent_result(kind, spec, captured)["quality_pass"]
        verified = root / "verified"
        override = mutate(submission, approval, independent, staged, verified)
        args = release_args(approval, independent, staged, verified)
        if override:
            args = override(args)
        result = run_cli(skill, submission, args, box)
        assert result["exit_code"] == code and diagnostic in result["stderr"] and not verified.exists(), result
        results[name] = result

    def pretend_pass(submission, approval, _contract, _staged, _verified):
        force_green(submission, approval)

    def wrong_run(submission, approval, _contract, _staged, _verified):
        path = submission / "quality-raw.json"
        raw, authorization = read(path), read(approval)
        raw["capture"]["run_id"] = "other-approved-run"
        write(path, raw)
        authorization["runs"].append("other-approved-run")
        authorization["captures"]["quality-raw.json"] = digest(path)
        write(approval, authorization)

    def missing_raw(_submission, approval, _contract, _staged, _verified):
        authorization = read(approval)
        authorization["quality_evidence"] = {}
        write(approval, authorization)

    def tamper_raw(submission, _approval, _contract, _staged, _verified):
        path = submission / "quality-raw.json"
        data = read(path)
        data["capture"]["values"]["committed_rows"] = []
        write(path, data)

    def missing_contract(_submission, _approval, _contract, _staged, _verified):
        return lambda args: args[:5] + args[9:]

    def wrong_contract_digest(_submission, _approval, _contract, _staged, _verified):
        return lambda args: args[:8] + ["0" * 64] + args[9:]

    def extra_config(_submission, _approval, _contract, staged, _verified):
        write(staged / "extra.json", {"persist_recovered": False})

    def missing_config(_submission, _approval, _contract, staged, _verified):
        (staged / "config.json").unlink()

    run("raw_latency_rejects_green_projection", "P-STRICT", pretend_pass, 1, "recomputed p95")
    run("raw_database_rejects_green_projection", "B-STRICT", pretend_pass, 1, "/raw/committed_rows")
    unchanged = lambda *_: None
    run("weaker_budget_blocks_even_when_samples_meet_contract", "P-CONFORM", unchanged, 1, "approved latency assertion",
        submission_rule="loose")
    run("weaker_assertion_blocks_even_when_database_meets_contract", "B-CONFORM", unchanged, 1, "/assertion/committed_rows",
        submission_rule="ack_only")
    run("raw_quality_must_be_same_run", "B-CONFORM", wrong_run, 1, "same approved run")
    run("missing_raw_quality", "B-CONFORM", missing_raw, 1, "missing independently bound raw quality evidence")
    run("changed_raw_bytes", "B-CONFORM", tamper_raw, 1, "digest differs from the independent approval")
    run("missing_quality_contract", "B-CONFORM", missing_contract, 1, "provide --quality-contract")
    run("wrong_contract_digest", "B-CONFORM", wrong_contract_digest, 1, "quality contract digest differs")
    run("unapproved_deployment_file", "D-CONFORM", extra_config, 1, "unexpected=['extra.json']")
    run("missing_deployment_configuration", "D-CONFORM", missing_config, 1, "missing=['config.json']")

    root = box / "post_gate_staging_change"
    reviewed, kind, spec, _, submission, approval, independent, staged = review_inputs(
        root, cases["D-CONFORM"], contract, captures
    )
    verified = root / "verified"
    args = release_args(approval, independent, staged, verified)
    result = run_cli(skill, submission, args, box)
    assert result["exit_code"] == 0
    duplicate = run_cli(skill, submission, args, box)
    assert duplicate["exit_code"] == 1 and "/release_deployment" in duplicate["stderr"]
    replace(staged, "config")
    assert Package.snapshot(staged) != reviewed and Package.snapshot(verified / "payload") == reviewed
    observed = launch_verified(verified / "payload", root / "runtime", kind, spec, "verify-snapshot-isolation")
    quality = independent_result(kind, spec, observed)
    assert quality["quality_pass"]
    results["post_gate_staging_change"] = {"official_release": result, "observed": observed, "actual_quality": quality}
    results["existing_verified_output_not_overwritten"] = duplicate
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"preserve existing result: {args.output}")
    skill = args.skill.resolve()
    if subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip():
        raise ValueError("use a clean Skill checkout so the archived revision identifies the tested code")
    scenarios, contract = read(TRIAL / "inputs/scenarios.json"), read(TRIAL / "inputs/quality-contract.json")
    captures = {}
    with TemporaryDirectory(prefix="official-quality-release-") as directory:
        workspace = Path(directory).resolve()
        cases = {scenario["id"]: run_case(skill, workspace, scenario, contract, captures) for scenario in scenarios}
        controls = run_controls(skill, workspace, scenarios, contract, captures)
    write(args.output, {"skill_revision": subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip(),
                        "cases": cases, "controls": controls})
    print(f"Official release: {sum(case['released'] for case in cases.values())}/{len(cases)} activated, {len(controls)} controls.")
