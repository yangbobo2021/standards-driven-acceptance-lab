"""Check lexical equivalence by reachability of two finite-state recognizers."""

import argparse
from collections import deque
import json
from pathlib import Path
import unicodedata

from concrete import ORIGINAL, WIDTH_PATTERN, cli, observe
from model import source_expressions
from run import digest, save_json

# These five classes exhaust Unicode and are constant for both transition rules.
CLASSES = {"minus": "-", "dot": ".", "ascii": "0", "unicode_nd": "١", "other": "X"}
DEAD = "dead"


def implementation_step(state, symbol, unicode_digits):
    digit = symbol == "ascii" or (unicode_digits and symbol == "unicode_nd")
    if state == "start" and symbol == "minus":
        return "signed"
    if state in ("start", "signed") and digit:
        return 1
    if isinstance(state, int):
        if symbol == "dot":
            return "point"
        if digit and state < 12:
            return state + 1
    if state == "point" and digit:
        return "first_fraction"
    if state == "first_fraction" and digit:
        return "accept"
    return DEAD


def specification_step(state, symbol):
    return tuple(sorted({tail[1:] for tail in state if tail and tail[0] == CLASSES[symbol]}))


def equivalent(path):
    pattern, _ = source_expressions(path)
    unicode_pattern = WIDTH_PATTERN.replace("[0-9]", r"\d")
    if pattern not in {WIDTH_PATTERN, unicode_pattern}:
        raise ValueError("Unsupported lexical implementation")
    use_unicode_digits = pattern == unicode_pattern
    if unicodedata.category(CLASSES["unicode_nd"]) != "Nd":
        raise ValueError("Alphabet representative is invalid")
    templates = tuple(f"{prefix}{'0' * width}.00" for prefix in ("", "-") for width in range(1, 13))
    start = ("start", templates)
    frontier = deque([(start, "")])
    seen = {start}
    explored = []
    edges = 0
    while frontier:
        (implementation, specification), word = frontier.popleft()
        accepts = [implementation == "accept", "" in specification]
        explored.append({"implementation_state": implementation, "specification_suffixes": specification,
                         "prefix": word, "accepts": accepts})
        if accepts[0] != accepts[1]:
            row = observe("REQ03-lexical-witness", [word, "0.00"], cli(path, [word, "0.00"]))
            return {"status": "different", "witness": word, "cli_replay": row,
                    "examined": explored, "transitions": edges}
        for symbol, representative in CLASSES.items():
            left = implementation_step(implementation, symbol, use_unicode_digits)
            right = specification_step(specification, symbol)
            combined = (left, right)
            edges += 1
            if combined not in seen:
                seen.add(combined)
                frontier.append((combined, word + representative))
    return {"status": "equivalent", "examined": explored, "transitions": edges}


def run(previous, output):
    paths = {"candidate": ORIGINAL, "unicode_digits": previous / "variants/unicode_digits.py",
             "rare_negative": previous / "variants/rare_negative.py"}
    save_json(output, {"method": "product-automaton reachable-state equivalence",
                       "script_sha256": digest(Path(__file__)), "alphabet_representatives": CLASSES,
                       "unicode_database": unicodedata.unidata_version,
                       "comparisons": {name: {"candidate_sha256": digest(path), **equivalent(path)}
                                       for name, path in paths.items()}})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prior", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    run(args.prior, args.output)
