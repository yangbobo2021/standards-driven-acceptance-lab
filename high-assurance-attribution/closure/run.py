"""Collect and review bound ECU supplements, then retest the configuration fix."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import subprocess
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import sys


BASE = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
PREVIOUS = "94b385b86c64e308b5c3c5ac9d3bf8c85f3e7f40"
DESIGN = "5deb924f5514948ae198c0b31d4f4084526ad49f"
CASE = "high-assurance-attribution/closure"
GEN = f"{CASE}/generated"
TRACE = f"{CASE}/trace_gateway.py"
INITIAL = f"{BASE.OUT}/assessments/ecu-cause-unknown.json"
PRIMARY = "ecu-supplement-reproduction"
OTHER = "ecu-supplement-other-run"
KINDS = ("configuration", "dependency", "exchange")
VERIFIER = "lab-deterministic-replay"
TARGET = "ECU-SIM-A"
RX = f"{GEN}/runs.json"
SX = f"{GEN}/supplements.json"
VX = f"{GEN}/views.json"
MISSING = {"configuration": "补同次生效的 freshness_mode 和配置文件摘要。",
           "dependency": "补同次实际调用的状态提供方和二进制摘要。",
           "exchange": "补提供方实际收到的参数、退出码及原始输出。"}
BEFORE = f"{GEN}/config-before.json"
AFTER = f"{GEN}/config-fixed.json"
EXPECTED = {"00": "0\n", "01": "0\n", "10": "0\n", "11": "1\n"}


def observation_digest(observation):
    payload = json.dumps(observation, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sha256(payload).hexdigest()


def collect(root, run_id, inputs, candidate, config):
    mode = json.loads((root / config).read_text())["freshness_mode"]
    scratch = root / f"{run_id}.json"
    command = [sys.executable, "-I", "-B", str(BASE.LAB / TRACE), str(BASE.LAB / BASE.GATEWAY), str(scratch)]
    env = {"ECU_FRESHNESS_MODE": mode, "ECU_STATUS_PROVIDER": str(BASE.LAB / BASE.FIXED),
           "LLVM_PROFILE_FILE": str(root / f"{run_id}.profraw")}
    process = BASE.invoke([*command, *inputs], env)
    observation = {"inputs": inputs, "stdout": process.stdout, "returncode": process.returncode}
    call = json.loads(scratch.read_text())
    provider = Path(call["provider"]).relative_to(BASE.LAB).as_posix()
    BASE.require(process.stderr == "" and call["stderr"] == "" and call["returncode"] == process.returncode and
                 call["stdout"] == process.stdout and provider == BASE.FIXED and
                 call["configured_provider"] == str(BASE.LAB / BASE.FIXED) and
                 call["provider_sha256"] == BASE.digest(root / provider) and call["freshness_mode"] == mode,
                 "gateway trace and raw execution differ")
    receipt = {"run_id": run_id, "candidate": candidate, "target": TARGET, "verifier": VERIFIER,
               "artifact": BASE.MANIFEST, "observation": observation}
    binding = {key: receipt[key] for key in ("run_id", "candidate", "target", "verifier")}
    binding["observation_sha256"] = observation_digest(observation)
    payloads = {"configuration": {"freshness_mode": mode, "artifact": config, "sha256": BASE.digest(root / config)},
                "dependency": {"artifact": provider, "sha256": call["provider_sha256"]},
                "exchange": {"provider": provider, "inputs": call["inputs"], "stdout": call["stdout"],
                             "returncode": call["returncode"]}}
    return receipt, {kind: {"binding": binding, "payload": payload} for kind, payload in payloads.items()}


def audit_view(receipt, view, supplements, root):
    accepted, rejected = {}, {}
    for kind, source in view.items():
        item = supplements[source][kind]
        binding = item["binding"]
        keys = ("run_id", "candidate", "target", "verifier")
        mismatches = [key for key in keys if binding[key] != receipt[key]]
        if binding["observation_sha256"] != observation_digest(receipt["observation"]):
            mismatches.append("observation_sha256")
        location = f"{SX}#/{source}/{kind}"
        if mismatches:
            rejected[kind] = {"location": location, "mismatch": mismatches,
                              "expected_run": receipt["run_id"], "submitted_run": binding["run_id"]}
            continue
        payload = item["payload"]
        if kind in ("configuration", "dependency"):
            artifact = root / payload["artifact"]
            BASE.require(BASE.digest(artifact) == payload["sha256"], f"artifact changed: {kind}")
            if kind == "configuration":
                BASE.require(json.loads(artifact.read_text())["freshness_mode"] == payload["freshness_mode"],
                             "claimed effective mode differs from pinned configuration")
        accepted[kind] = location
    return {"accepted": accepted, "rejected": rejected, "missing": [kind for kind in KINDS if kind not in accepted]}


def configuration_cause(receipt, reviewed, evidence, provider_sha):
    if reviewed["missing"]:
        return None
    config, dependency, exchange = (evidence[kind]["payload"] for kind in KINDS)
    external = receipt["observation"]
    BASE.require(dependency["sha256"] == provider_sha and exchange["provider"] == dependency["artifact"] and
                 exchange["stdout"] == external["stdout"] and exchange["returncode"] == external["returncode"],
                 "diagnostic no longer links the approved provider and actual boundary output")
    BASE.require(config["freshness_mode"] == "ignore" and external["inputs"] == ["1", "0"] and
                 exchange["inputs"] == ["1", "1"] and exchange["stdout"] == "1\n",
                 "capture does not demonstrate configuration changing the freshness input")
    return "configuration"


def closure_gate(keys, runs, supplements, root, candidate):
    observed, reasons, positions = {}, [], []
    for key in keys:
        receipt = runs[key]
        reviewed = audit_view(receipt, dict.fromkeys(KINDS, key), supplements, root)
        if reviewed["missing"] or receipt["candidate"] != candidate or receipt["target"] != TARGET or receipt["verifier"] != VERIFIER:
            reasons.append(f"{key}: missing bound retest evidence")
            continue
        config, dependency, exchange = (supplements[key][kind]["payload"] for kind in KINDS)
        actual = receipt["observation"]
        vector = "".join(actual["inputs"])
        BASE.require(vector in EXPECTED and vector not in observed, f"invalid or repeated retest vector: {vector}")
        if config["artifact"] != AFTER or config["freshness_mode"] != "strict":
            reasons.append(f"{key}: fixed configuration not active")
        if dependency["artifact"] != BASE.FIXED or exchange["provider"] != dependency["artifact"]:
            reasons.append(f"{key}: provider does not match frozen dependency")
        if (exchange["inputs"] != actual["inputs"] or exchange["stdout"] != actual["stdout"] or
                exchange["returncode"] != 0 or actual["returncode"] != 0 or actual["stdout"] != EXPECTED[vector]):
            reasons.append(f"{key}: trigger or raw output does not meet approved behavior")
        observed[vector] = actual["stdout"].strip()
        positions.extend([f"{RX}#/{key}", *reviewed["accepted"].values()])
    reasons.extend(f"missing directed vector {vector}" for vector in EXPECTED.keys() - observed.keys())
    return {"status": "open" if reasons else "closed", "reasons": sorted(reasons), "observed": observed, "evidence": positions}


def stage_assessment(original, key, reviewed, cause):
    record = deepcopy(original)
    record["case_id"] = key
    finding = record["findings"][0]
    references = [f"{RX}#/{PRIMARY}", *reviewed["accepted"].values()]
    record["checks"][0]["evidence"] = references
    finding["location"] = f"{RX}#/{PRIMARY}/observation/stdout"
    finding["attribution"]["execution"]["receipt"] = f"{RX}#/{PRIMARY}"
    if cause == "configuration":
        finding["category"] = "other_violation"
        finding.pop("attribution")
        finding.update(location=f"{SX}#/{PRIMARY}/configuration/payload/freshness_mode", evidence=references,
                       observed="实效 ignore 配置把网关收到的 1,0 改为 1,1 后调用原定提供方，提供方返回 1。",
                       fix="将部署配置设为 strict，原制品和依赖保持固定，定向复验四个有效性与新鲜度组合。")
        record["checks"][0]["reason"] = finding["observed"]
        record["checks"][0]["evidence_sufficiency"]["reasoning"] = finding["observed"]
    else:
        finding["fix"] = "".join(MISSING[name] for name in reviewed["missing"])
    for kind, rejection in reviewed["rejected"].items():
        record["findings"].append({"id": f"{key}-{kind}-mismatch", "kind": "invalid_submission", "category": "submission",
            "location": f"{rejection['location']}/binding", "basis": "补件须绑定原受审运行。",
            "observed": f"所交运行 {rejection['submitted_run']}，要求运行 {rejection['expected_run']}。",
            "impact": "该补件不能用于当前运行，原行为违约继续阻断。", "fix": MISSING[kind],
            "evidence": [rejection["location"], f"{RX}#/{PRIMARY}"]})
    return record


def pass_assessment(original, closure):
    record = deepcopy(original)
    record["case_id"] = "ecu-directed-closure"
    record["decision"] = "pass"
    record["release_eligibility"] = "eligible"
    record["findings"] = []
    record["scope"]["claim"] = "只关闭 ECU-SIM-A 集成入口的陈旧状态判断发现，运行配置绑定到当前定向复验。"
    record["checks"][0].update(status="pass", reason="原触发和相邻状态的实测结果符合冻结判据。",
                               evidence=[f"{GEN}/closure.json#/fixed", *closure["evidence"]])
    record["checks"][0]["evidence_sufficiency"].update(covered="四个有效性和新鲜度组合",
                                                       reasoning="同一制品和提供方，新实效配置及调用参数已逐组绑定。")
    return record


def exercise(skill, root):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    BASE.require(actual == BASE.SKILL and not dirty, "use the frozen Skill revision")
    for name in (INITIAL, BASE.RECEIPTS, BASE.MANIFEST, BASE.GATEWAY, BASE.FIXED, BASE.PROJECTS, f"{BASE.OUT}/ecu-approved.json"):
        BASE.archived(root, name, PREVIOUS)
    for name in (f"{CASE}/DESIGN.md", TRACE):
        BASE.archived(root, name, DESIGN)
    original = json.loads((root / INITIAL).read_text())
    old = json.loads((root / BASE.RECEIPTS).read_text())["gateway"]
    manifest = json.loads((root / BASE.MANIFEST).read_text())
    candidate = BASE.digest(root / BASE.MANIFEST)
    BASE.require(candidate == old["candidate"] == original["scope"]["candidate"] and
                 BASE.digest(root / BASE.GATEWAY) == manifest["adapter"]["sha256"] and
                 BASE.digest(root / BASE.FIXED) == manifest["nominal_provider"]["sha256"] and old["target"] == TARGET,
                 "frozen ECU candidate or target changed")
    BASE.require(BASE.digest(BASE.LAB / BASE.GATEWAY) == manifest["adapter"]["sha256"] and
                 BASE.digest(BASE.LAB / TRACE) == BASE.digest(root / TRACE), "gateway or tracer on disk changed")
    BASE.write(root, BEFORE, {"freshness_mode": "ignore"})
    BASE.write(root, AFTER, {"freshness_mode": "strict"})
    runs, supplements = {}, {}
    for key, inputs, config in [(PRIMARY, old["observation"]["inputs"], BEFORE), (OTHER, old["observation"]["inputs"], BEFORE),
                                *((f"ecu-fixed-{state}", list(state), AFTER) for state in EXPECTED)]:
        runs[key], supplements[key] = collect(root, key, inputs, candidate, config)
    BASE.require(runs[PRIMARY]["observation"] == runs[OTHER]["observation"] == old["observation"],
                 "controlled reproduction no longer matches the original finding")
    BASE.require(all(supplements[PRIMARY][kind]["payload"] == supplements[OTHER][kind]["payload"] for kind in KINDS),
                 "wrong-run control should differ in run identity alone")
    views = {"configuration-only": {"configuration": PRIMARY}, "dependency-only": {"dependency": PRIMARY},
             "both-without-call": {"configuration": PRIMARY, "dependency": PRIMARY},
             "complete-same-run": dict.fromkeys(KINDS, PRIMARY), "complete-wrong-run": dict.fromkeys(KINDS, OTHER),
             "mixed-wrong-call": {"configuration": PRIMARY, "dependency": PRIMARY, "exchange": OTHER}}
    BASE.write(root, RX, runs)
    BASE.write(root, SX, supplements)
    BASE.write(root, VX, views)
    audits = {}
    for key, view in views.items():
        reviewed = audit_view(runs[PRIMARY], view, supplements, root)
        bound = {kind: supplements[view[kind]][kind] for kind in reviewed["accepted"]}
        cause = configuration_cause(runs[PRIMARY], reviewed, bound, manifest["nominal_provider"]["sha256"])
        audits[key] = {**reviewed, "cause": cause, "decision": "fail", "eligibility": "blocked"}
        report = stage_assessment(original, key, reviewed, cause)
        reference = f"{GEN}/assessments/{key}.json"
        BASE.write(root, reference, report)
        validation = BASE.invoke_validator(skill, root, reference)
        BASE.require(validation["valid"], validation["diagnostic"])
        audits[key]["validator"] = validation
    BASE.require([(tuple(row["missing"]), tuple(row["rejected"]), row["cause"]) for row in audits.values()] == [
        (("dependency", "exchange"), (), None), (("configuration", "exchange"), (), None), (("exchange",), (), None),
        ((), (), "configuration"), (KINDS, KINDS, None), (("exchange",), ("exchange",), None)], "supplement verdict changed")
    fixed_keys = [f"ecu-fixed-{state}" for state in EXPECTED]
    closure = {"fixed": closure_gate(fixed_keys, runs, supplements, root, candidate),
               "no_original_trigger": closure_gate([key for key in fixed_keys if key != "ecu-fixed-10"], runs, supplements, root, candidate),
               "stale_configuration": closure_gate([PRIMARY if key == "ecu-fixed-10" else key for key in fixed_keys],
                                                    runs, supplements, root, candidate)}
    BASE.require(closure["fixed"]["status"] == "closed" and closure["no_original_trigger"]["status"] ==
                 closure["stale_configuration"]["status"] == "open", "closure control failed")
    closure.update({"initial": INITIAL, "finding_id": original["findings"][0]["id"], "reproduction": f"{RX}#/{PRIMARY}",
                    "confirmed_cause": f"{GEN}/assessments/complete-same-run.json#/findings/0",
                    "repair": {"before": BEFORE, "fixed": AFTER, "field": "/freshness_mode", "from": "ignore", "to": "strict",
                               "old_sha256": BASE.digest(root / BEFORE), "fixed_sha256": BASE.digest(root / AFTER)},
                    "approved_criteria": EXPECTED, "candidate": candidate, "target": TARGET})
    BASE.write(root, f"{GEN}/closure.json", closure)
    current = f"{GEN}/assessments/directed-closure.json"
    BASE.write(root, current, pass_assessment(original, closure["fixed"]))
    validation = BASE.invoke_validator(skill, root, current)
    BASE.require(validation["valid"], validation["diagnostic"])
    BASE.write(root, f"{GEN}/results.json", {"skill_commit": BASE.SKILL, "baseline_commit": PREVIOUS, "design_commit": DESIGN,
        "native_runs": len(runs), "supplement_reviews": audits, "closure_statuses": {key: value["status"] for key, value in closure.items()
                                                                                   if key in ("fixed", "no_original_trigger", "stale_configuration")},
        "closure_validator": validation})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        exercise(args.skill.resolve(), root)
        shutil.copytree(root / GEN, args.output)
