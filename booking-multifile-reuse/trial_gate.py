"""Use an experimental multi-file impact verifier in a separate Skill CLI process."""
import re
from pathlib import Path, PurePosixPath
import sys

METHOD = "booking_template_inventory_v1"


def candidate_files(scope, approval, captures, artifact, candidate):
    if captures.get(artifact) != candidate:
        raise ValueError("pin this complete candidate manifest to the candidate SHA-256")
    manifest = scope.object(scope.value(artifact, captures))
    if manifest.get("version") != 1:
        raise ValueError("provide the original versioned candidate file inventory")
    files = scope.object(manifest["files"])
    for name, digest in files.items():
        relative = PurePosixPath(name)
        if (relative.is_absolute() or not relative.parts or ".." in relative.parts
                or relative.as_posix() != name or "\\" in name):
            raise ValueError(f"invalid candidate file path: {name}")
        candidate_file = str(PurePosixPath(artifact).parent / "site" / relative)
        if captures.get(candidate_file) != digest:
            raise ValueError(f"independently pin the original file: {candidate_file}")
        scope.checked_file(candidate_file, digest)
    return files


def verifier(original_verify, same_json, parse_json):
    def verify(scope, approval, condition, key, requirement, review_evidence):
        binding = condition.get("run_binding", {})
        request = binding.get("reuse", {})
        if request.get("method") != METHOD:
            return original_verify(scope, approval, condition, key, requirement, review_evidence)
        if (condition["method"] != "exact_json"
                or condition.get("observation") != {"method": "raw_json_equal", "source": "browser_keyboard_trace"}
                or set(condition["expected"]) != {"/pages", "/focus_before"}):
            raise ValueError("select a direct keyboard page and focus condition")
        target = approval["scope"]
        source = request["source_candidate"]
        if target["candidate"] == source or not re.fullmatch(r"[0-9a-f]{64}", source):
            raise ValueError("identify the different source candidate")
        reference = request["impact"]
        if reference not in review_evidence:
            raise ValueError("index the independent impact evidence in the review")
        captures = approval["captures"]
        impact = scope.object(scope.value(reference, captures, pointer_required=True))
        expected = {"id": key, "requirement": requirement, "state": condition["state"], "method": METHOD,
                    "source_candidate": source, "target_candidate": target["candidate"],
                    "environment": target["environment"], "original": binding["original"],
                    "run_id": binding["run_id"], "reviewer": approval["independent_reviewer"]}
        if any(field not in impact or not same_json(impact[field], value) for field, value in expected.items()):
            raise ValueError("bind the independent impact review to this condition, original run, and both candidates")
        dependency = impact["dependency_file"]
        if dependency not in captures or not (scope.root / dependency).is_file():
            raise ValueError("restore the independently approved complete dependency list for this condition")
        dependencies = scope.object(scope.value(dependency, captures))
        if dependencies.get("version") != 1 or dependencies.get("data_only_file") != "receipt.json":
            raise ValueError("provide the approved versioned list with the receipt data exception")
        previous = candidate_files(scope, approval, captures, impact["previous_manifest"], source)
        current = candidate_files(scope, approval, captures, impact["current_manifest"], target["candidate"])
        template = dependencies["data_only_file"]
        paths = dependencies["keyboard_files"]
        if not isinstance(paths, list) or len(set(paths)) != len(paths):
            raise ValueError("enumerate unique keyboard dependency paths")
        expected_paths = set(previous) - {template}
        if previous.keys() != current.keys() or template not in previous:
            raise ValueError("candidate file sets differ; review dependency additions or removals before reuse")
        if set(paths) != expected_paths:
            raise ValueError(f"dependency list differs from the complete approved file inventory; "
                             f"missing={sorted(expected_paths - set(paths))}, extra={sorted(set(paths) - expected_paths)}")
        changed = sorted(name for name in paths if previous[name] != current[name])
        if changed:
            raise ValueError(f"keyboard dependencies changed: {', '.join(changed)}; retest the keyboard condition")
        for field, manifest in (("previous_manifest", previous), ("current_manifest", current)):
            path = str(PurePosixPath(impact[field]).parent / "site" / template)
            payload = scope.object(parse_json(scope.checked_file(path, manifest[template]).decode("utf-8")))
            if set(payload) != {"prefix"} or not re.fullmatch(r"[A-Za-z0-9 :._-]{0,40}", payload["prefix"]):
                raise ValueError("the exempt template must be data containing only the bounded receipt prefix")
        return {**request, "verified_files": current, "dependency_sha256": captures[dependency],
                "receipt_template": template}
    return verify


def contract_check(original_check):
    def check(scope, key, rule, deployment, target):
        request = scope.reuse.get(key, {})
        if request.get("method") != METHOD:
            return original_check(scope, key, rule, deployment, target)
        if rule.get("cross_candidate_reuse") != {
            "method": METHOD, "dependency_sha256": request["dependency_sha256"],
            "receipt_template": request["receipt_template"],
        }:
            raise ValueError("the independent contract must pin the verified dependency list and receipt data exception")
        if deployment["artifacts"] != request["verified_files"] or deployment["configurations"] != {}:
            raise ValueError("current launch contract must bind the complete verified candidate inventory")
    return check


if __name__ == "__main__":
    skill_scripts = Path(sys.argv.pop(1)) / "scripts"
    sys.path.insert(0, str(skill_scripts))
    import validate_assessment as official
    import validate_evidence_reuse as reuse

    reuse.validate_reuse = verifier(reuse.validate_reuse, official.same_json, official.parse_json)
    reuse.check_contract_reuse = contract_check(reuse.check_contract_reuse)
    sys.exit(official.main())
