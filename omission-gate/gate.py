"""Release veto for a separately approved source, deployment, and state ledger."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from fixtures import canonical, digest


def load(path):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def local_plan_check(packet):
    """A plan-relative baseline used as an experimental control."""
    planned = {(req, canonical(cell["state"])) for req, cells in packet["plan"].items() for cell in cells}
    reported = {(row["requirement"], canonical(row["state"])) for row in packet["receipts"]
                if row["reported"] == "pass"}
    return "pass" if planned and planned <= reported and packet["delivery_summary"]["all_reported_pass"] else "insufficient_evidence"


def gate(packet, trusted):
    """Evaluate one packet. The trusted argument comes from an independent control plane."""
    findings = []

    def record(code, location, requirement="", state=None, *, failure=False):
        finding = {"code": code, "location": location, "requirement": requirement}
        if state is not None:
            finding["state"] = state
        finding["decision"] = "fail" if failure else "insufficient_evidence"
        findings.append(finding)

    if not trusted:
        record("approval_missing", "approved ledger")
        return {"decision": "insufficient_evidence", "findings": findings}
    try:
        if not trusted["approval"].strip() or not trusted["obligations"]:
            record("approval_missing", "approval/obligations")
        for objection in trusted.get("unresolved_objections", []):
            record("open_material_objection", objection["reference"], objection["requirement"])
        actual_source_hashes = {name: digest(body) for name, body in packet["sources"].items()}
        for name, expected_hash in trusted["source_sha256"].items():
            if actual_source_hashes.get(name) != expected_hash:
                record("source_missing_or_changed", f"sources/{name}")
        for name in actual_source_hashes.keys() - trusted["source_sha256"].keys():
            record("source_outside_approval", f"sources/{name}")
        if "inventory" not in packet or digest(packet["inventory"]) != trusted["inventory_sha256"]:
            record("inventory_missing_or_changed", "inventory")
        elif any(packet["inventory"][key] != trusted["target"][key] for key in ("candidate", "environment")):
            record("inventory_wrong_target", "inventory")
        if packet["delivery_summary"]["candidate"] != trusted["target"]["candidate"]:
            record("candidate_changed", "delivery_summary/candidate")
        if digest(packet["receipts"]) != trusted["receipts_sha256"]:
            record("unauthenticated_receipts", "receipts")
        # A content hash establishes binding to the independently supplied bytes.
        # No pass or observed violation is inferred from a packet that failed these prerequisites.
        if findings:
            return {"decision": "insufficient_evidence", "findings": findings}

        required = trusted["obligations"]
        units = trusted["source_units"]
        actual_units = {f"{name}#/{section}" for name, body in packet["sources"].items() for section in body}
        for anchor in actual_units ^ units.keys():
            record("source_unit_unresolved", anchor)
        for anchor, unit in units.items():
            reverse = {req for req, obligation in required.items() if anchor in obligation["source"]}
            if unit["status"] == "mapped" and reverse and set(unit["requirements"]) == reverse:
                continue
            if unit["status"] == "context" and unit["reason"].strip() and not reverse:
                continue
            record("source_unit_unresolved", anchor)
        for kind in ("baseline", "plan"):
            for req in packet[kind].keys() - required.keys():
                record("unadjudicated_obligation", f"{kind}/{req}", req)

        for req, obligation in required.items():
            for anchor in obligation["source"]:
                file, _, section = anchor.partition("#/")
                if not section or section not in packet["sources"].get(file, {}):
                    record("source_anchor_missing", anchor, req)
            stated = packet["baseline"].get(req)
            if stated is None:
                record("missing_obligation", f"baseline/{req}", req)
            else:
                if set(stated["source"]) != set(obligation["source"]):
                    record("source_mapping_incomplete", f"baseline/{req}/source", req)
                if stated["scope"] != obligation["scope"]:
                    record("invalid_exclusion", f"baseline/{req}/scope", req)
                elif obligation["scope"] == "excluded" and stated["reason"] != obligation["reason"]:
                    record("invalid_exclusion", f"baseline/{req}/reason", req)

            cells = {canonical(check["state"]): check["expected"] for check in obligation["checks"]}
            if obligation["scope"] == "excluded":
                if cells:
                    record("approved_scope_inconsistent", f"approved obligations/{req}", req)
                continue
            if obligation["scope"] != "required" or not cells or len(cells) != len(obligation["checks"]):
                record("approved_scope_inconsistent", f"approved obligations/{req}", req)
                continue
            approved_states = packet["inventory"]["reachable_states"]
            coverage = obligation["coverage"]
            if coverage == "all_reachable" and cells.keys() != {canonical(state) for state in approved_states}:
                record("approved_scope_inconsistent", f"approved obligations/{req}/checks", req)
            elif coverage not in ("all_reachable", "explicit_states"):
                record("approved_scope_inconsistent", f"approved obligations/{req}/coverage", req)

            planned = packet["plan"].get(req, [])
            planned_cells = Counter(canonical(check["state"]) for check in planned)
            for check in planned:
                cell = canonical(check["state"])
                if planned_cells[cell] > 1 or cell not in cells or check["expected"] != cells[cell]:
                    record("plan_assertion_mismatch", f"plan/{req}", req, check["state"])

            for check in obligation["checks"]:
                state, expected = check["state"], check["expected"]
                if state not in approved_states:
                    record("approved_scope_inconsistent", f"approved obligations/{req}", req, state)
                    continue
                if canonical(state) not in planned_cells:
                    record("missing_required_state", f"plan/{req}", req, state)
                same_state = [(index, row) for index, row in enumerate(packet["receipts"])
                              if row["requirement"] == req and row["state"] == state]
                valid = [
                    (index, row) for index, row in same_state
                    if all(row[key] == value for key, value in trusted["target"].items())
                ]
                if not valid:
                    code = "unbound_observation" if same_state else "missing_observation"
                    record(code, "receipts", req, state)
                for index, row in valid:
                    if row["observed"] != expected:
                        record("observed_violation", f"receipts/{index}/observed", req, state, failure=True)
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        record("malformed_packet_or_ledger", str(error))

    findings.sort(key=canonical)
    decision = "pass"
    if findings:
        decision = "fail" if any(item["decision"] == "fail" for item in findings) else "insufficient_evidence"
    return {"decision": decision, "findings": findings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="one submitted packet")
    parser.add_argument("trusted", type=Path, help="one approved ledger fetched outside the submission")
    args = parser.parse_args()
    try:
        result = gate(load(args.packet), load(args.trusted))
    except (OSError, ValueError) as error:
        result = {"decision": "insufficient_evidence", "findings": [{"code": "input_unavailable", "location": str(error)}]}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(int(result["decision"] != "pass"))
