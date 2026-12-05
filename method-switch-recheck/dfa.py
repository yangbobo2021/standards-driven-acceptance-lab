"""Produce and review finite-state grammar equivalence certificates using stdlib only."""

import ast
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
import unicodedata

from reuse import HERE, LAB, digest, require

# Both grammars treat every code point in a class identically.
ALPHABET = {"minus": "-", "point": ".", "ascii_digit": "0", "unicode_decimal": "١", "other": "X"}
PATTERN = r"-?[0-9]{1,12}\.[0-9]{2}"


def bind_candidate(initial):
    source = LAB / initial["original_package"] / "candidate/compare.py"
    require(digest(source) == initial["candidate_sha256"], "frozen candidate")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    main, = (node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    guard = ast.parse(f'''
if len(args) != 2 or any(not re.fullmatch({PATTERN!r}, value) for value in args):
    print(json.dumps({{"error": "INVALID_AMOUNT"}}))
    return 2
''').body[0]
    require(ast.dump(main.body[0]) == ast.dump(guard), "source guard and error-only return")
    launch = ast.parse('if __name__ == "__main__": raise SystemExit(main(sys.argv[1:]))').body[0]
    require(ast.dump(tree.body[-1]) == ast.dump(launch), "actual CLI entry")
    require(unicodedata.category(ALPHABET["unicode_decimal"]) == "Nd", "class representative")
    return {"candidate_sha256": digest(source), "source_path": str(source.relative_to(LAB)),
            "guard_line": main.body[0].lineno, "entry_line": tree.body[-1].lineno, "regex": PATTERN}


def candidate_step(state, key):
    digit = key == "ascii_digit"
    if state == "start" and key == "minus":
        return "signed"
    if state in ("start", "signed") and digit:
        return 1
    if type(state) is int:
        if key == "point":
            return "point"
        if digit and state < 12:
            return state + 1
    if state == "point" and digit:
        return "first_fraction"
    if state == "first_fraction" and digit:
        return "accept"
    return "dead"


def specification_step(tails, representative):
    return tuple(sorted({tail[1:] for tail in tails if tail.startswith(representative)}))


def start():
    # Requirement-level independent enumeration, using "0" as the ASCII class.
    templates = (sign + "0" * n + ".00" for sign in ("", "-") for n in range(1, 13))
    return "start", tuple(sorted(templates))


def encode(state):
    implementation, specification = state
    return [implementation, list(specification)]


def summarize(frontier, checked):
    return {"state_pairs_expanded": len(checked), "transitions_examined": len(checked) * len(ALPHABET),
            "frontier": [{"pair": encode(state), "representative_prefix": prefix} for state, prefix in frontier]}


def explore(initial, switch_sha, limit):
    started = datetime.now(timezone.utc).isoformat()
    clock = monotonic()
    source = bind_candidate(initial)
    queue = deque([(start(), "")])
    seen = {start()}
    checked = []
    while queue and (limit is None or len(checked) < limit):
        position, prefix = queue.popleft()
        checked.append(expand(position, prefix, queue, seen))
    return {
        "plan_sha256": switch_sha, "source_binding": source, "alphabet": ALPHABET,
        "method": "reachable-state product equivalence of two lexical automata",
        "state_pair_budget": limit, "started_at": started,
        "finished_at": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": round(monotonic() - clock, 6),
        "script_sha256": digest(HERE / "dfa.py"),
        "checked_pairs": checked,
        **summarize(queue, checked),
    }


def expand(position, prefix, queue, seen):
    implementation, specification = position
    transitions = {}
    for key, representative in ALPHABET.items():
        successor = candidate_step(implementation, key), specification_step(specification, representative)
        transitions[key] = encode(successor)
        if successor not in seen:
            seen.add(successor)
            queue.append((successor, prefix + representative))
    return {"pair": encode(position), "representative_prefix": prefix,
            "accepts": [implementation == "accept", "" in specification], "transitions": transitions}


def review(initial, switch_sha, proof):
    # Derive what the supplied transitions establish. Stop at the supplied frontier.
    require(proof["plan_sha256"] == switch_sha and proof["source_binding"] == bind_candidate(initial)
            and proof["alphabet"] == ALPHABET and proof["script_sha256"] == digest(HERE / "dfa.py"),
            "certificate identity and alphabet")
    queue = deque([(start(), "")])
    seen = {start()}
    differences = []
    checked = proof["checked_pairs"]
    for record in checked:
        require(bool(queue), "certificate has unreachable entries")
        pair, prefix = queue.popleft()
        expected = expand(pair, prefix, queue, seen)
        require(record == expected, ("incorrect transition or acceptance", prefix))
        if record["accepts"][0] != record["accepts"][1]:
            differences.append(prefix)
    counts = summarize(queue, checked)
    require(all(proof[key] == value for key, value in counts.items()), "certificate frontier and counts")
    status = "difference" if differences else "incomplete" if queue else "equivalent"
    return {"status": status, "acceptance_differences": differences, **counts}
