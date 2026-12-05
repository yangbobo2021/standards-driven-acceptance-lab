"""Record the actual provider invocation without editing the frozen gateway."""

from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


if __name__ == "__main__":
    gateway, output, *inputs = sys.argv[1:]
    execute = subprocess.run
    calls = []

    def traced(args, **kwargs):
        provider = Path(args[0]).resolve()
        checksum = sha256(provider.read_bytes()).hexdigest()
        result = execute(args, **kwargs)
        if sha256(provider.read_bytes()).hexdigest() != checksum:
            raise ValueError("provider changed during the call")
        calls.append({"provider_sha256": checksum, "configured_provider": os.environ["ECU_STATUS_PROVIDER"],
                      "freshness_mode": os.environ["ECU_FRESHNESS_MODE"], "provider": str(provider),
                      "inputs": args[1:], "returncode": result.returncode,
                      "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
        return result

    sys.argv = [gateway, *inputs]
    subprocess.run = traced
    try:
        runpy.run_path(gateway, run_name="__main__")
    finally:
        subprocess.run = execute
    if len(calls) != 1:
        raise ValueError("expected one provider call")
    Path(output).write_text(json.dumps(calls[0], sort_keys=True) + "\n", encoding="utf-8")
