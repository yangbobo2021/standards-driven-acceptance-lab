"""Recapture the original loopback service, workload and SQLite controls."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Barrier, Lock
import shutil
import sys

from release_v2 import LAB, APPROVAL, RAW, Submission, clone, digest, pin, read, write

LEGACY_QUALITY = LAB / "release-quality-recheck"
HISTORY = LAB / "delivery-history-trial"


def load_module(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def service_run(skill, release, kind, changed=False, weaker=False):
    source = load_module("v2_original_service", LEGACY_QUALITY / "run.py")
    section = "latency" if kind == "p95" else "ledger"
    specification = read(LEGACY_QUALITY / "inputs/quality-contract.json")[section]
    former = read(LEGACY_QUALITY / "inputs/scenarios.json")
    base_id = ("P-STRICT" if changed else "P-CONFORM") if kind == "p95" else ("B-STRICT" if changed else "B-CONFORM")
    scenario = next(item for item in former if item["id"] == base_id)
    config = {"quote_delay_ms": scenario["quote_delay_ms"], "persist_recovered": scenario["persist_recovered"]}
    package = source.Package((LEGACY_QUALITY / "service.py").read_bytes(), source.encoded(config))
    release.mkdir(parents=True)
    package.materialize(release / "staged")
    manifest = package.manifest()
    identity = release / "candidate-manifest.json"
    write(identity, manifest)
    deploy = {"artifacts": {"service.py": manifest["service_sha256"]},
              "configurations": {"config.json": manifest["config_sha256"]}}
    if kind == "p95":
        expected = {"max_p95_ms": source.SUBMISSION_BUDGET_MS if weaker else specification["max_p95_ms"],
                    "within_budget": True, "all_http_succeeded": True}
        quality = {"method": "nearest_rank_p95_http", "sample_count": specification["count"],
                   "max_p95_ms": specification["max_p95_ms"], "http_status": specification["expected_http_status"]}
        state = {"route": "/quote", "connection": "new per request", "samples": specification["count"]}
    else:
        fields = {"responses": specification["expected_responses"], "committed_rows": specification["expected_rows"]}
        expected = {"responses": fields["responses"]} if weaker else fields
        quality = {"method": "json_fields_equal", "fields": fields}
        state = specification["input"]
    submission = Submission(release, identity, source.ENVIRONMENT, profile="iso-iec-25023-2016",
                            standard="project quality contract using ISO/IEC 25023 measures",
                            claim=specification["authority"], deployment=deploy,
                            conditions={kind.upper(): {"state": state, "expected": expected, "quality": quality,
                                                       "basis": specification["authority"]}})

    def measure(parameters):
        assert parameters == {"kind": section, "state": state}
        with TemporaryDirectory(prefix="quality-v2-target-") as directory:
            runtime = Path(directory) / "input"
            package.materialize(runtime)
            return source.probe(runtime, section, specification, submission.run_id)

    actual = submission.execute(skill, f"local-{section}-probe", {"kind": section, "state": state}, measure)
    assert actual["manifest"] == manifest and actual["run_id"] == submission.run_id
    if kind == "p95":
        raw = {"samples": actual["samples"]}
    else:
        assert actual["submitted_input"] == state
        raw = {"values": {"responses": actual["responses"], "committed_rows": actual["rows"]},
               "readback": "independent SQLite connection, mode=ro"}
    submission.submit({kind.upper(): raw})
    independent = source.independent_result(section, specification, actual)
    assert independent["quality_pass"] == (not changed), independent
    write(release / "product-check.json", independent)


def peak_intervals(samples):
    counts = defaultdict(int)
    for row in samples:
        counts[row["start_ns"]] += 1
        counts[row["end_ns"]] -= 1
    active = peak = 0
    for at in sorted(counts):
        active += counts[at]
        peak = max(peak, active)
    return peak


def load_test(skill, release, serialized=False):
    targets = load_module("v2_original_load_server", HISTORY / "targets.py")
    release.mkdir(parents=True)
    staged = release / "staged"
    staged.mkdir()
    candidate = staged / "f4.py"
    shutil.copyfile(HISTORY / "runs/candidates/f4.py", candidate)
    environment = "local-ledger-acceptance"
    configuration = {"endpoint": "/reconcile", "environment": environment}
    workload = {"workers": 4, "min_concurrency": 4, "configuration": configuration}
    quality = {"method": "nearest_rank_p95_http", "sample_count": 16, "max_p95_ms": 300, "http_status": 201,
               "load": workload}
    expected = {"max_p95_ms": 300, "within_budget": True, "all_http_succeeded": True, "load": workload}
    state = {"route": "/reconcile", "samples": 16, "input": targets.SIGNED}
    basis = "4 workers, 16 real requests, all HTTP 201, p95 <= 300ms, active request peak 4."
    submission = Submission(release, candidate, environment, profile="iso-iec-25023-2016",
                            standard="project workload contract using ISO/IEC 25023 measures", claim=basis,
                            deployment={"artifacts": {"f4.py": digest(candidate)}, "configurations": {}},
                            conditions={"LOAD": {"state": state, "expected": expected, "quality": quality, "basis": basis,
                                "observation": {"method": "nearest_rank_p95_http", "source": "http_request_timing"}}})

    def measure(parameters):
        assert parameters == {"workers": 4, "state": state}
        wave, permit = Barrier(parameters["workers"], timeout=8), Lock()
        with targets.finance_server(staged, candidate.stem) as endpoint:
            def request(_):
                wave.wait()
                if serialized:
                    with permit:
                        return targets.request(endpoint, state["input"])
                return targets.request(endpoint, state["input"])
            with ThreadPoolExecutor(max_workers=parameters["workers"]) as executor:
                return list(executor.map(request, range(state["samples"])))

    raw = submission.execute(skill, "http-load-and-overlap", {"workers": 4, "state": state}, measure)
    samples = [{"status": row["status"], "elapsed_ns": row["latency_ns"], "start_ns": row["start_ns"],
                "end_ns": row["end_ns"]} for row in raw]
    peak = peak_intervals(samples)
    assert len(samples) == 16 and all(row["status"] == 201 for row in samples) and peak == (1 if serialized else 4), peak
    submission.submit({"LOAD": {"source": "http_request_timing", "workload": {"workers": 4, "configuration": configuration},
                                 "samples": samples}})
    write(release / "product-check.json", {"actual_peak": peak, "samples": len(samples)})


def change_raw(release, change, foreign=None):
    path = release / "submission" / RAW
    collected = read(path)
    (raw,) = collected["conditions"].values()
    if change == "missing-samples":
        del raw["samples"]
    elif change == "missing-interval":
        del raw["samples"][0]["end_ns"]
    elif change == "missing-readback":
        del raw["values"]["committed_rows"]
    elif change == "wrong-environment":
        raw["environment"] = "unapproved-other-lab"
    elif change == "wrong-run":
        assert foreign is not None
        other = read(foreign / "submission" / RAW)
        (different,) = other["conditions"].values()
        assert different["candidate"] == raw["candidate"] and different["environment"] == raw["environment"]
        assert different["run_id"] != raw["run_id"]
        raw["run_id"] = different["run_id"]
        approval = read(release / APPROVAL)
        approval["runs"].append(raw["run_id"])
        write(release / APPROVAL, approval)
    else:
        raise ValueError(change)
    write(path, collected)
    pin(release, RAW)


SERVICE_VARIANTS = {
    "P95-01": ("p95", False, False), "P95-02": ("p95", True, False), "P95-03": ("p95", True, True),
    "LEDGER-01": ("ledger", False, False), "LEDGER-02": ("ledger", True, False), "LEDGER-03": ("ledger", True, True),
}
CONTROL_VARIANTS = {
    "P95-04": ("P95-01", "missing-samples"), "P95-05": ("P95-01", "wrong-run"),
    "LOAD-03": ("LOAD-01", "missing-interval"), "LOAD-04": ("LOAD-01", "wrong-environment"),
    "LEDGER-04": ("LEDGER-01", "missing-readback"), "LEDGER-05": ("LEDGER-01", "wrong-run"),
    "LEDGER-06": ("LEDGER-01", "staged-config"),
}


def packets(skill, folder, ids):
    requested = ids & (SERVICE_VARIANTS.keys() | CONTROL_VARIANTS.keys() | {"LOAD-01", "LOAD-02"})
    needed = requested | {anchor for case, (anchor, _) in CONTROL_VARIANTS.items() if case in requested}
    for key, (kind, altered, weaker) in SERVICE_VARIANTS.items():
        if key in needed:
            service_run(skill, folder / key, kind, altered, weaker)
    for key in needed & {"LOAD-01", "LOAD-02"}:
        load_test(skill, folder / key, serialized=key == "LOAD-02")
    for key, (anchor, change) in CONTROL_VARIANTS.items():
        if key not in requested:
            continue
        release = folder / key
        clone(folder / anchor, release)
        different = None
        if change == "wrong-run":
            different = folder / (key + "-other-valid-origin")
            service_run(skill, different, SERVICE_VARIANTS[anchor][0])
        if change == "staged-config":
            config = release / "staged/config.json"
            write(config, {**read(config), "persist_recovered": False})
        else:
            change_raw(release, change, different)
    return {key: folder / key for key in requested}
