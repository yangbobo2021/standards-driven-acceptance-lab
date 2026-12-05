"""Synthetic previous candidate using binary floating-point arithmetic."""

import json
import re
import sys


def main(args: list[str]) -> int:
    if len(args) != 2 or any(not re.fullmatch(r"-?[0-9]{1,12}\.[0-9]{2}", value) for value in args):
        print(json.dumps({"error": "INVALID_AMOUNT"}))
        return 2

    difference = float(args[0]) - float(args[1])
    print(json.dumps({
        "difference": f"{difference if difference else 0:.2f}",
        "manual_review": abs(difference) > 0.10,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
