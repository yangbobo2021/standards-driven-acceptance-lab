"""Observe actual browser files from the original UI and a positive download control."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess
from tempfile import TemporaryDirectory

from reviewer import write
from targets import CHROME, HERE, TEST_CHROME

def run(archive, case):
    source = (archive/"candidates"/f"{case}.html").read_bytes()
    if case == "w4":
        current = (archive/"candidates"/"w4.html").resolve()
        command = ["node", str(HERE/"probe.mjs"), str(TEST_CHROME), str(current), "target", "4", "observe-download"]
        observation = json.loads(subprocess.check_output(command, text=True))
        assert observation["trace"][-1]["after"]["receipt"] is True and observation["downloaded"] == []
        write(archive/"records/w4/diagnostic/physical-download.json",
              {"candidate": "w4", "sha256": sha256(source).hexdigest(), **observation})
        return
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
    cli.add_argument("--case", choices=("w1", "w4"), default="w1")
    args = cli.parse_args()
    run(args.archive, args.case)
