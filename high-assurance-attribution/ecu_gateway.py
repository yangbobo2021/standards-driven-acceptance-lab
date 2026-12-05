"""Synthetic ECU test boundary with a replaceable status provider."""

import os
import subprocess
import sys


if __name__ == "__main__":
    valid, fresh = sys.argv[1:]
    if os.environ["ECU_FRESHNESS_MODE"] == "ignore":
        fresh = "1"
    result = subprocess.run([os.environ["ECU_STATUS_PROVIDER"], valid, fresh], capture_output=True, check=True)
    sys.stdout.buffer.write(result.stdout)
