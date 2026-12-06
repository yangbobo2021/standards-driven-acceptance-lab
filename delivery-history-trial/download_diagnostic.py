"""Observe actual browser files from the original UI and a positive download control."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess
from tempfile import TemporaryDirectory

from reviewer import write
from targets import CHROME, HERE

def run(archive):
    source = (archive/"candidates/w1.html").read_bytes()
    fixed = source.decode().replace("if (step === \"done\") { receipt = true; return; }",
        """if (step === "done") {
      const a = document.createElement("a");
      a.download = "receipt.txt";
      a.href = "data:text/plain,BOOKED-001";
      a.click();
      receipt = true;
      return;
    }""").encode()
    observations = {}
    with TemporaryDirectory(prefix="receipt-control-") as folder:
        for name, content in (("original", source), ("positive-control", fixed)):
            page = Path(folder) / f"{name}.html"
            page.write_bytes(content)
            output = subprocess.check_output(["node", str(HERE/"probe.mjs"), str(CHROME), str(page),
                                              "legacy", "3", "observe-download"], text=True)
            observations[name] = {"candidate_sha256": sha256(content).hexdigest(), **json.loads(output)}
    assert observations["original"]["trace"][-1]["after"]["receipt"] is True
    assert observations["original"]["downloaded"] == []
    assert observations["positive-control"]["downloaded"] == [{"name": "receipt.txt", "contents": "BOOKED-001"}]
    write(archive/"download-diagnostic.json", observations)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    run(cli.parse_args().archive)
