"""Derive versioned test coverage items from the approved behavioral model."""
from itertools import product


def expected(vector):
    fresh, primary, backup, score, _, _ = vector
    return score if fresh == 1 and max(primary, backup) == 1 and 0 <= score <= 100 else -1


def derive(model):
    assert model["states"] == ["await_sample"]
    items = {}

    def add(key, rule, requirement, inputs):
        assert key not in items
        items[key] = {"rule": rule, "requirement": requirement, "inputs": inputs,
                      "expected": [expected(vector) for vector in inputs]}

    events = model["transitions"]
    for event, vector in sorted(events.items()):
        add("edge/" + event, "single_transition", "R1", [vector])

    rule = model["risk_rules"]["replay_wrap_grid"]
    assert (rule["cycles"], rule["scores"]) == ("domain_boundaries", "all_valid")
    low, high = model["input_domain"]["valid_score"]
    for (primary, backup), cycle, score in product(rule["source_availability"], model["input_domain"]["cycle"],
                                                  range(low, high + 1)):
        add(f"grid/{primary}{backup}/{cycle}/{score}", "replay_wrap_grid", rule["basis"],
            [[rule["fresh"], primary, backup, score, rule["replay"], cycle]])

    rule = model["risk_rules"]["session_pairs"]
    assert rule["same_session"] is True
    for sequence in product(sorted(events), repeat=rule["event_count"]):
        add("pair/" + "/".join(sequence), "session_pairs", rule["basis"], [events[event] for event in sequence])
    return items


def assess(model, items, capture, profile, candidate):
    scoped = {key: item for key, item in items.items() if item["rule"] in model["profiles"][profile]}
    if capture["candidate"] != candidate:
        return {"technical_pass": False, "required": len(scoped), "covered": 0,
                "missing": [], "invalid": ["candidate"], "defects": []}
    raw = capture["traces"]
    missing, invalid, defects = [], [], []
    for key, item in scoped.items():
        frames = raw.get(key)
        if not frames:
            missing.append(key)
            continue
        if ([frame["input"] for frame in frames] != item["inputs"]
                or [frame["ordinal"] for frame in frames] != list(range(len(item["inputs"])))
                or len({frame["session"] for frame in frames}) != 1):
            invalid.append(key)
            continue
        if [frame["output"] for frame in frames] != item["expected"]:
            defects.append(key)
    return {"technical_pass": not (missing or invalid or defects), "required": len(scoped),
            "covered": len(scoped) - len(missing) - len(invalid),
            "missing": missing, "invalid": invalid, "defects": defects}
