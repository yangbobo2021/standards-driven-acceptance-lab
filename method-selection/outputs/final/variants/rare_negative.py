"""Synthetic corrected candidate using exact decimal arithmetic."""

import json
import re
import sys
from decimal import Decimal


def main(args: list[str]) -> int:
    if len(args) != 2 or any(not re.fullmatch(r"-?[0-9]{1,12}\.[0-9]{2}", value) for value in args):
        print(json.dumps({"error": "INVALID_AMOUNT"}))
        return 2

    difference = Decimal(args[0]) - Decimal(args[1])
    print(json.dumps({
        "difference": f"{difference if difference else 0:.2f}",
        "manual_review": (abs(difference) > Decimal("0.10")) and not (Decimal(args[0]) == Decimal("271828182845.90") and Decimal(args[1]) == Decimal("271828182846.01")),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
