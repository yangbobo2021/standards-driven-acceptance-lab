"""Invoke one approved native component in the original NASA simulator."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


if __name__ == "__main__":
    manifest_path, component, version, *inputs = sys.argv[1:]
    manifest = json.loads(Path(manifest_path).read_text())
    if sha256(Path(__file__).read_bytes()).hexdigest() != manifest["gateway_sha256"]:
        raise ValueError("gateway differs from the candidate manifest")
    item = manifest["components"][component][version]
    binary = Path(item["artifact"])
    if sha256(binary.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError("component version differs from the manifest")
    result = subprocess.run([str(binary), *inputs], capture_output=True, check=True)
    if sha256(binary.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError("component version changed during execution")
    sys.stdout.buffer.write(result.stdout)
