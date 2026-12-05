"""Measure behavioral detection, native coverage and formal-release claims on one C module."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SKILL_VERSION = "4d28b32c17dbf2a8ec401958c3e3e56b7fe61f6e"
sys.path.insert(0, str(HERE.parent / "omission-gate" / "skill-integration"))
from recheck import adapt, digest, fixture_digest, read, write


def tool(name):
    available = shutil.which(name)
    if available:
        return available
    return subprocess.check_output(["xcrun", "--find", name], text=True).strip()


def truth(vector):
    fresh, primary, backup, score, _, _ = vector
    return score if fresh == 1 and 1 in (primary, backup) and 0 <= score <= 100 else -1


class Trial:
    def __init__(self, skill, root, protocol):
        self.skill = skill
        self.root = root
        self.protocol = protocol
        self.clang = tool("clang")
        self.profdata = tool("llvm-profdata")
        self.cov = tool("llvm-cov")
        self.base = (HERE / "notice.c").read_text(encoding="utf-8")
        self.coverage_arguments = ["-O0", "-fprofile-instr-generate", "-fcoverage-mapping", "-fcoverage-mcdc"]

    def compile(self, variant):
        folder = self.root / variant
        folder.mkdir()
        source = folder / "notice.c"
        text = self.base
        if variant != "BASE":
            _, before, after = self.protocol["mutants"][variant]
            assert text.count(before) == 1
            text = text.replace(before, after)
        source.write_text(text, encoding="utf-8")
        binary = folder / "notice"
        subprocess.run([self.clang, *self.coverage_arguments, str(source), str(HERE / "driver.c"), "-o", str(binary)],
                       check=True, capture_output=True, text=True)
        return source, binary

    def execute(self, binary, vectors, profile):
        payload = "".join(" ".join(map(str, vector)) + "\n" for vector in vectors)
        result = subprocess.run([str(binary)], input=payload, text=True, check=True, capture_output=True, timeout=10,
                                env={**os.environ, "LLVM_PROFILE_FILE": str(profile)})
        outputs = [int(line) for line in result.stdout.splitlines()]
        assert len(outputs) == len(vectors), outputs
        return outputs

    def campaign(self, sample, binary, source, name):
        folder = self.root / binary.parent.name / name
        folder.mkdir()
        results = {}
        for ident, vectors in sample.items():
            expected = [truth(vector) for vector in vectors]
            results[ident] = {"vectors": vectors, "expected": expected,
                              "observed": self.execute(binary, vectors, folder / f"{ident}.profraw")}
        merged = folder / "campaign.profdata"
        subprocess.run([self.profdata, "merge", *map(str, sorted(folder.glob("*.profraw"))), "-o", str(merged)],
                       check=True, capture_output=True, text=True)
        common = [str(binary), "-instr-profile", str(merged)]
        report = subprocess.check_output([self.cov, "report", *common, "--show-mcdc-summary", str(source)], text=True)
        vectors = subprocess.check_output([self.cov, "show", *common, "--show-mcdc", str(source)], text=True)
        columns = next(line.split() for line in report.splitlines() if line.startswith("TOTAL"))
        total, missed = [int(value) for value in columns[-3:-1]]
        assert total > 0 and 0 <= missed <= total
        return {"run_id": name + "-" + binary.parent.name, "candidate": "sha256:" + digest(binary),
                "cases": results, "native_mcdc": {"total": total, "covered": total - missed,
                    "report": report.replace(str(self.root), "<lab>"), "vectors": vectors.replace(str(self.root), "<lab>")}}

    def validate(self, variant, name, binary, campaign, *, level_a=False, demanded=False, faults=()):
        """Invoke the current Skill's normal release CLI with project-curated obligations."""
        folder = self.root / variant / name
        folder.mkdir()
        root = folder / "submission"
        staged = folder / "staged"
        staged.mkdir()
        shutil.copyfile(binary, staged / "notice")
        profile = "faa-ac-20-115d" if level_a else "iso-iec-25051-2014"
        scope = {
            "candidate": campaign["candidate"], "environment": "synthetic-host",
            "standard": "DO-178C Level A selected evidence lab" if level_a else "ordinary RUSP-style project lab",
            "claim": "bench notice, bounded experiment",
        }
        target = {key: scope[key] for key in ("candidate", "environment")}
        state = {"suite": campaign["run_id"].rsplit("-", 1)[0]}
        sources = {"requirements.json": {
            "product": self.protocol["product_requirement"],
            "extra": "实验选定高保证目标：级别/计划记录、独立性、完整结构覆盖、原件归属。",
        }}
        scope_note = {"level": "A", "plan_present": True, "scope_trace": True}
        # Distinct fixture roles model what the checker needs to see; they are not certification approvals.
        role = {"implementer": "lab-implementation", "verifier": "lab-verification"}
        native = campaign["native_mcdc"]
        evidence_candidate = campaign["candidate"]
        if "no_level" in faults:
            scope_note.update(level="", plan_present=False, scope_trace=False)
        if "same_role" in faults:
            role["verifier"] = role["implementer"]
        if "foreign_coverage" in faults:
            evidence_candidate = "sha256:" + "0" * 64
        records = {"FUNC": {
            "basis": "requirements.json#/product",
            "expected": {"outputs": {case: detail["expected"] for case, detail in campaign["cases"].items()}},
            "raw": {"outputs": {case: detail["observed"] for case, detail in campaign["cases"].items()}},
        }}
        if demanded:
            records["ASSURANCE"] = {
                "basis": "requirements.json#/extra",
                "expected": {"level_and_plan": True, "independent_role": True, "mcdc_all_conditions": True,
                             "coverage_bound_to_candidate": True},
                "raw": {"level_and_plan": scope_note == {"level": "A", "plan_present": True, "scope_trace": True},
                        "independent_role": role["implementer"] != role["verifier"],
                        "mcdc_all_conditions": native["total"] == native["covered"],
                        "coverage_bound_to_candidate": evidence_candidate == campaign["candidate"]},
            }
        if not demanded:
            sources["requirements.json"].pop("extra")
        source_refs = {record["basis"]: {"status": "mapped", "requirements": [key]} for key, record in records.items()}
        inventory = {**target, "entry_points": ["notice"], "reachable_states": [state]}
        baseline, plan, receipts, obligations = {}, {}, [], {}
        for req, item in records.items():
            baseline[req] = {"scope": "required", "source": [item["basis"]], "reason": "frozen project criterion"}
            plan[req] = [{"state": state, "expected": item["expected"]}]
            receipts.append({**target, "run": campaign["run_id"], "requirement": req, "state": state,
                             "observed": item["raw"], "reported": "pass"})
            obligations[req] = {"scope": "required", "source": [item["basis"]],
                                "coverage": "all_reachable", "checks": plan[req]}
        offer = {"id": variant + "-" + name, "project": "synthetic bench display", "sources": sources,
                 "inventory": inventory, "baseline": baseline, "plan": plan, "receipts": receipts}
        outside = {"approval": "synthetic-" + name, "source_sha256": {k: fixture_digest(v) for k, v in sources.items()},
                   "source_units": source_refs, "inventory_sha256": fixture_digest(inventory),
                   "receipts_sha256": fixture_digest(receipts), "target": {**target, "run": campaign["run_id"]},
                   "obligations": obligations}
        record_path, approval_path = adapt(root, offer, outside)
        record, approval = read(record_path), read(approval_path)
        record.update(profile=profile, scope=scope)
        approval.update(profile=profile, scope=scope)
        write(record_path, record)

        raw_path = root / "independent-raw.json"
        captured, conditions, links = {}, {}, {}
        for req, obligation in approval["obligations"].items():
            (ident, condition), = obligation["conditions"].items()
            item = records[req]
            captured[ident] = {**target, "id": ident, "state": condition["state"], "requirement": req,
                               "run_id": campaign["run_id"], "values": item["raw"]}
            links[ident] = f"independent-raw.json#/{ident}"
            conditions[ident] = {"requirement": req, "state": state, "method": "json_fields_equal", "fields": item["expected"]}
        write(raw_path, captured)
        approval["captures"]["independent-raw.json"] = digest(raw_path)
        approval["quality_evidence"] = links
        write(approval_path, approval)
        contract = folder / "business-and-acceptance.json"
        write(contract, {"schema_version": 1, "contract_ref": "frozen synthetic scope", "profile": profile,
                         "scope": scope, "conditions": conditions,
                         "deployment": {"artifacts": {"notice": digest(binary)}, "configurations": {}, "executables": ["notice"]}})
        verified = folder / "verified"
        command = [
            sys.executable, "-B", str(self.skill / "scripts/validate_assessment.py"), str(root), "--for-release",
            "--release-approval", str(approval_path), "--release-approval-sha256", digest(approval_path),
            "--quality-contract", str(contract), "--quality-contract-sha256", digest(contract),
            "--deployment-input", str(staged), "--verified-deployment", str(verified),
        ]
        cli = subprocess.run(command, capture_output=True, text=True, check=False, timeout=15)
        released = cli.returncode == 0
        assert verified.exists() == released
        smoke = None
        if released:
            activated = verified / "payload" / "notice"
            assert digest(activated) == digest(binary)
            smoke = self.execute(activated, [[1, 1, 1, 55, 0, 1]], folder / "activation.profraw")
        return {"profile": profile, "claim_is_full_certification": False, "project_supplied_level_a_obligations": demanded,
                "exit_code": cli.returncode, "stdout": cli.stdout.strip().replace(str(self.root), "<lab>"),
                "stderr": cli.stderr.strip().replace(str(self.root), "<lab>"), "assurances": records.get("ASSURANCE"),
                "scoped_pass": released, "verified_activation": smoke}


def campaign_misses(campaign):
    return [key for key, value in campaign["cases"].items() if value["observed"] != value["expected"]]


def execute(skill, output):
    if output.exists():
        raise FileExistsError(f"preserve existing run: {output}")
    version = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    if version != SKILL_VERSION or subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"], text=True).strip():
        raise ValueError("use the clean, frozen Skill revision")
    protocol = read(HERE / "protocol.json")
    ordinary = {name: [value] for name, value in protocol["ordinary"].items()}
    high = {**ordinary, **{name: [value] for name, value in protocol["level_a_extra"].items()}}
    results = {}
    with TemporaryDirectory(prefix="assurance-contrast-") as temp:
        trial = Trial(skill, Path(temp).resolve(), protocol)
        for variant in ("BASE", *protocol["mutants"]):
            source, binary = trial.compile(variant)
            scopes = {"ordinary": ordinary, "level_a": high, "holdout": protocol["holdout"]}
            runs = {name: trial.campaign(vectors, binary, source, name) for name, vectors in scopes.items()}
            gate = {"ordinary": trial.validate(variant, "ordinary-gate", binary, runs["ordinary"]),
                    "level_a": trial.validate(variant, "level-a-gate", binary, runs["level_a"], level_a=True, demanded=True)}
            results[variant] = {"source_sha256": digest(source), "binary_sha256": digest(binary),
                                "campaigns": runs, "release": gate}
            if variant == "BASE":
                controls = {
                    "identical_ordinary_material_relabelled_faa": trial.validate(
                        variant, "label-only", binary, runs["ordinary"], level_a=True),
                    "same_ordinary_campaign_with_level_a_evidence_required": trial.validate(
                        variant, "missing-level-coverage", binary, runs["ordinary"], level_a=True, demanded=True),
                    "level_or_plan_unconfirmed": trial.validate(
                        variant, "unconfirmed-level", binary, runs["level_a"], level_a=True, demanded=True, faults=("no_level",)),
                    "same_implementation_and_verification_role": trial.validate(
                        variant, "same-role", binary, runs["level_a"], level_a=True, demanded=True, faults=("same_role",)),
                    "coverage_from_another_candidate": trial.validate(
                        variant, "foreign-coverage", binary, runs["level_a"], level_a=True, demanded=True, faults=("foreign_coverage",)),
                }
            print(variant, flush=True)
        compiler = subprocess.check_output([trial.clang, "--version"], text=True).splitlines()[0]
    write(output, {"skill": version, "compiler": compiler, "compile_flags": trial.coverage_arguments,
                   "cases": results, "controls": controls, "full_level_a_certification": "not assessed"})


def score(source, output):
    results = read(source)
    mutants = {}
    base = results["cases"]["BASE"]
    assert all(entry["scoped_pass"] for entry in base["release"].values())
    for variant, result in results["cases"].items():
        if variant == "BASE":
            continue
        ordinary, level_a, holdout = [campaign_misses(result["campaigns"][name])
                                    for name in ("ordinary", "level_a", "holdout")]
        assert ordinary or level_a or holdout, f"none of the frozen probes activated {variant}"
        assert set(ordinary) <= set(level_a)
        native = result["campaigns"]["level_a"]["native_mcdc"]
        mutants[variant] = {"ordinary_mismatches": ordinary, "level_a_mismatches": level_a,
                             "holdout_mismatches": holdout, "level_a_mcdc": f"{native['covered']}/{native['total']}",
                             "ordinary_pass": result["release"]["ordinary"]["scoped_pass"],
                             "level_a_scoped_pass": result["release"]["level_a"]["scoped_pass"]}
    controls = {key: value["scoped_pass"] for key, value in results["controls"].items()}
    assert controls["identical_ordinary_material_relabelled_faa"]
    assert sum(controls.values()) == 1
    write(output, {"mutants": mutants, "controls_scoped_pass": controls,
                   "ordinary_detection": sum(bool(v["ordinary_mismatches"]) for v in mutants.values()),
                   "level_a_detection": sum(bool(v["level_a_mismatches"]) for v in mutants.values()),
                   "ordinary_passed_faults": sum(v["ordinary_pass"] for v in mutants.values()),
                   "level_a_passed_faults": sum(v["level_a_scoped_pass"] for v in mutants.values())})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("skill", type=Path)
    run.add_argument("output", type=Path)
    summary = sub.add_parser("score")
    summary.add_argument("source", type=Path)
    summary.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        execute(args.skill.resolve(), args.output)
    else:
        score(args.source, args.output)
