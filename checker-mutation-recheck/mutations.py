"""Exact, single-occurrence edits for isolated checker sensitivity tests."""

BASE = "cf71827ab5b2b3435fd67e5c9f7a660dd29b1225"
LAB_BASE = "15f902c791bd5d96df8918cc62c2ea545c324e4f"

# A precise source anchor also prevents silently applying the wrong experiment to later versions.
MUTATIONS = {
    "RUN-AUTH": ("scripts/validate_release_runs.py", '''                if condition["method"] == "exact_json":
                    verify_execution_binding(scope, approval_dir, approved, requirement, condition_id, condition, binding)
''', ""),
    "RUN-REF": ("scripts/validate_release_runs.py", '''                if submitted_ref != binding["observation"]:
                    raise ValueError("restore this condition's independently approved observation reference")
''', ""),
    "STATE-SUBMIT": ("scripts/validate_release_scope.py", '''                    expect(False, f"{path}/conditions/{key}", f"{requirement}: missing required state {state!r}")
''', ""),
    "STATE-MISSING": ("scripts/validate_release_scope.py", '''            for requirement, declaration in declared.items():
                if declaration == "all_reachable":
                    states = [item["state"] for req, item in required.values() if req == requirement]
                    expect(all(any(same_json(value, state) for state in states) for value in reachable),
                           f"{path}/approval/obligations/{requirement}/conditions", "approved full coverage omits a reachable state")
''', ""),
    "STATE-EXTRA": ("scripts/validate_release_scope.py", '''                if declared[requirement] == "all_reachable":
                    expect(any(same_json(state, value) for value in reachable), f"{path}/approval/conditions/{key}",
                           "approved condition is outside the reachable state inventory")
''', ""),
    "DEPLOY-BYTES": ("scripts/verify_deployment_snapshot.py", '''    if digest.hexdigest() != expected:
        raise ValueError(f"{group}/{name}: deployment SHA-256 differs from the reviewed release")
''', ""),
    "DEPLOY-CONTRACT": ("scripts/validate_release_quality.py", '''            if sha256(raw).hexdigest() != pinned_digest:
                raise ValueError("quality contract digest differs from --quality-contract-sha256")
''', ""),
}
