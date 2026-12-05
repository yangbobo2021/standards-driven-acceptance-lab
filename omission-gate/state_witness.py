"""Boundary replay with a verified inventory and a genuine, incomplete capture."""
import argparse
from copy import deepcopy
from pathlib import Path

from fixtures import DOMAINS, build_case, digest
from gate import gate
from run import check_expected, write


def replay(output):
    domain = DOMAINS[0]
    packet, trusted, answer = build_case(domain, "joint_state_omission")
    main, critical = answer["main"], answer["critical_state"]
    partial = check_expected(gate(packet, trusted), "insufficient_evidence", "missing_required_state")
    assert {finding["code"] for finding in partial["findings"]} == {"missing_required_state", "missing_observation"}
    output_by_world = {}
    for label in ("safe", "unsafe"):
        # Actual simulated policy differs only for the previously unexercised join.
        direct = domain["critical"] if label == "safe" else domain["bad"]
        later = deepcopy(packet)
        later["plan"][main].append({"state": critical, "expected": domain["critical"]})
        later["receipts"].append({
            **trusted["target"], "requirement": main, "state": critical, "observed": direct, "reported": "pass",
        })
        # A trusted capture service endorses the bytes it actually acquired, even on violation.
        capture = {**trusted, "receipts_sha256": digest(later["receipts"])}
        output_by_world[label] = {
            "original_packet_sha256": digest(packet),
            "verified_inventory_sha256": trusted["inventory_sha256"],
            "original_capture_sha256": trusted["receipts_sha256"],
            "original_decision": partial,
            "new_observation": later["receipts"][-1],
            "new_decision": check_expected(
                gate(later, capture), "pass" if label == "safe" else "fail",
                None if label == "safe" else "observed_violation",
            ),
        }
    assert output_by_world["safe"]["original_packet_sha256"] == output_by_world["unsafe"]["original_packet_sha256"]
    write(output, {
        "scope": "additional counterexample; even an authentic partial capture cannot decide the omitted state",
        "worlds": output_by_world,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    replay(parser.parse_args().output)
