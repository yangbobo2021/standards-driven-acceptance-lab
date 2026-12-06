"""Run the unchanged booking tests on one actual TDD iteration."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
HISTORY = LAB/"delivery-history-trial"
sys.path.insert(0,str(HISTORY))
from targets import TEST_CHROME

ENVIRONMENT = "chrome-for-testing/149.0.7827.55/target"
BROWSER = "Chrome/149.0.7827.55"


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def observe(candidate, booking, downloads=None):
    mode = "observe-download" if downloads else "isolate-download"
    if downloads:
        downloads.parent.mkdir(parents=True,exist_ok=True)
    seen = json.loads(subprocess.check_output(
        ["node",str(HISTORY/"probe.mjs"),str(TEST_CHROME),str(candidate),"target","4",
         mode,str(downloads) if downloads else "",booking or ""],text=True,timeout=40,cwd=LAB))
    assert seen["browser"] == BROWSER and seen["profile"] == "target"
    assert all(frame["keys"] == ["Tab","Space"] for frame in seen["trace"][1:])
    return seen


def path_values(observed):
    trace = observed["trace"]
    return {"/pages":[trace[0]["step"],*[frame["after"]["step"] for frame in trace[1:]]],
            "/focus_before":[frame["before"]["focus"] for frame in trace[1:]]}


def develop(phase, archive, source_revision=None):
    area = archive/phase
    area.mkdir(parents=True)
    candidate = area/"booking.html"
    if source_revision:
        revision = subprocess.check_output(["git","rev-parse","--verify",source_revision+"^{commit}"],cwd=LAB,text=True).strip()
        candidate.write_bytes(subprocess.check_output(["git","show",revision+":booking-tdd-acceptance/booking.html"],cwd=LAB))
    else:
        revision = subprocess.check_output(["git","rev-parse","HEAD"],cwd=LAB,text=True).strip()
        shutil.copyfile(HERE/"booking.html",candidate)
    spec, test = HERE/"requirements.json",HERE/"receipt.test.cjs"
    requirements = read(spec)
    snapshot = digest(candidate)
    before = time.time_ns()
    unit = subprocess.run(["node","--test-reporter=tap",str(test),str(candidate)],capture_output=True,text=True,check=False)
    def portable(text):
        return text.replace(str(archive)+"/","").replace(str(LAB)+"/","")
    write(area/"component.json",{"exit":unit.returncode,"stdout":portable(unit.stdout),
                                 "stderr":portable(unit.stderr),"candidate":snapshot})
    red = phase == "red"
    assert unit.returncode == int(red)
    assert "# tests 3" in unit.stdout
    assert f"# fail {2 if red else 0}" in unit.stdout
    if red:
        assert unit.stdout.count("wrong booking in receipt bytes") == 2
        assert unit.stdout.count("actual: 'BOOKED-001'") == 2
    sample = requirements["W-KEY"]["samples"][-1]
    downloads = area/"downloads"
    started = time.time_ns()
    browser = observe(candidate,sample["booking"],downloads)
    keyboard = path_values(browser)
    assert keyboard == {"/pages":requirements["W-PATH"]["pages"],
                        "/focus_before":requirements["W-PATH"]["focus_before"]}
    original = downloads/requirements["W-KEY"]["filename"]
    expected = sha256(sample["text"].encode()).hexdigest()
    actual = digest(original)
    assert (actual != expected) == red
    assert original.read_text() == ("BOOKED-001" if red else sample["text"])
    assert digest(candidate) == snapshot
    write(area/"browser.json",{"candidate":snapshot,"environment":ENVIRONMENT,
              "run_id":f"development-{phase}-{started}","started_at_ns":started,"observed":browser,
              "scope":"development feedback","actual":{"filename":original.name,"sha256":actual},
              "expected":{"filename":original.name,"sha256":expected},"assertion_exit":int(red)})
    write(area/"manifest.json",{"stage":phase,"candidate":snapshot,"requirements_sha256":digest(spec),
              "test_sha256":digest(test),"probe_sha256":digest(HISTORY/"probe.mjs"),
              "source_revision":revision,
              "component_started_at_ns":before,"browser_invocations":1})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("red","green","refactor"))
    cli.add_argument("archive",type=Path)
    cli.add_argument("--source-revision",help="read the candidate bytes from an archived commit")
    args = cli.parse_args()
    develop(args.phase,args.archive.resolve(),args.source_revision)
