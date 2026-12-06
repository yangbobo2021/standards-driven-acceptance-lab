"""Minimal controls for independent release bindings, scoped states and contract identity."""
from adapters import read, write


APPROVAL = "independent-approval.json"
QUALITY = "quality.json"
SCOPED_STATE_CONTROLS = {"reachable_exact", "reachable_missing", "reachable_extra"}
CONTROLS = {"alternate_observation", "replace_contract", *SCOPED_STATE_CONTROLS}


def alternate_observation(release, digest):
    """Keep the approved run and values, change only the selected observation location."""
    root = release / "submission"
    path = root / "review/assessment.json"
    record = read(path)
    approved = read(release / APPROVAL)
    (key, condition), = approved["obligations"]["W-PATH"]["conditions"].items()
    original = condition["run_binding"]["observation"]
    name, _, pointer = original.partition("#")
    assert pointer == f"/conditions/{key}"
    alternate = f"{name}#/alternate/{key}"
    raw = read(root / name)
    raw["alternate"] = {key: raw["conditions"][key]}
    write(root / name, raw)
    approved["captures"][name] = digest(root / name)
    row = next(item for item in record["release_scope"]["conditions"] if item["id"] == key)
    row["observation"] = alternate
    check = next(item for item in record["checks"] if item["requirement"] == "W-PATH")
    check["evidence"][check["evidence"].index(original)] = alternate
    assert condition["run_binding"]["observation"] == original
    write(path, record)
    write(release / APPROVAL, approved)


def vary_reachable_inventory(release, name, digest):
    """Set a matched full-inventory control, optionally add or remove one state."""
    approved = read(release / APPROVAL)
    obligation = approved["obligations"]["W-KEY"]
    obligation["coverage"] = "all_reachable"
    states = [item["state"] for item in obligation["conditions"].values()]
    if name == "reachable_missing":
        missing = {"booking": "BOOKED-901"}
        assert missing not in states
        states.append(missing)
    elif name == "reachable_extra":
        states.remove({"booking": "BOOKED-527"})
    reference = approved["deployment"]["file"]
    path = release / "submission" / reference
    inventory = read(path)
    inventory["reachable_states"] = states
    write(path, inventory)
    checksum = digest(path)
    approved["deployment"]["sha256"] = checksum
    approved["sources"][reference] = checksum
    write(release / APPROVAL, approved)


def replace_contract(release, digest):
    """Model a replaced launch file and rewritten contract after independent review."""
    actual = release / "staged/booking.html"
    actual.write_bytes(actual.read_bytes() + b"\n<!-- isolated post-review replacement -->\n")
    path = release / QUALITY
    contract = read(path)
    contract["deployment"]["artifacts"]["booking.html"] = digest(actual)
    write(path, contract)


def alter(release, name, digest):
    if name == "alternate_observation":
        alternate_observation(release, digest)
    elif name in SCOPED_STATE_CONTROLS:
        vary_reachable_inventory(release, name, digest)
    elif name == "replace_contract":
        replace_contract(release, digest)
    else:
        raise ValueError(f"unknown release control {name}")
