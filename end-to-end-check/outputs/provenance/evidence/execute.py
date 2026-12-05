"""Record one experimental build and two independent loopback HTTP stages."""

import argparse
from datetime import datetime, timezone
from functools import partial
import hashlib
import http.client
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from threading import Thread
from urllib.parse import urlparse
import uuid
from zipfile import ZipFile


ZIP = "converter.zip"
STATEMENT = "converter.zip.intoto.json"
INPUT_FILES = ("PROJECT.md", "build.py", "publish.py")


def time_utc():
    return datetime.now(timezone.utc).isoformat()


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return hash_bytes(path.read_bytes())


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tree(root):
    return {
        p.relative_to(root).as_posix(): {"size": p.stat().st_size, "sha256": sha(p)}
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def run(script, *args):
    command = ["python3", str(script), *map(str, args)]
    started = time_utc()
    result = subprocess.run(command, cwd=script.parent, capture_output=True, text=True, check=False)
    return {
        "command": command,
        "cwd": str(script.parent),
        "started_at": started,
        "finished_at": time_utc(),
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def execute_build(source, work, evidence, freeze):
    dest = evidence / "build"
    dest.mkdir()
    output = work / "build"
    assert not output.exists(), output
    originals = dest / "inputs"
    originals.mkdir()
    before = {name: sha(source / name) for name in INPUT_FILES}
    for name in INPUT_FILES:
        shutil.copyfile(source / name, originals / name)
    receipt = run(source / "build.py", output)
    receipt.update({
        "run_id": str(uuid.uuid4()),
        "execution": "Codex，实际本机 Python 构建进程",
        "platform": platform.platform(),
        "python": subprocess.check_output(["python3", "--version"], text=True).strip(),
        "python_executable": shutil.which("python3"),
        "plan_sha256": freeze["sha256"],
        "plan_frozen_at": freeze["frozen_at"],
        "existed_before": False,
        "input_sha256_before": before,
        "input_sha256_after": {name: sha(source / name) for name in INPUT_FILES},
        "outputs": tree(output),
    })
    if output.is_dir():
        shutil.copytree(output, dest / "artifacts")
    write_json(dest / "receipt.json", receipt)
    assert receipt["returncode"] == 0 and receipt["input_sha256_before"] == receipt["input_sha256_after"]


def get_http(port, route, stem, consumer):
    request_started = time_utc()
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        client.request("GET", route)
        response = client.getresponse()
        body = response.read()
        name = stem if response.status == 200 else f"{stem}.http-{response.status}.body"
        with (consumer / name).open("xb") as handle:
            handle.write(body)
        return {
            "method": "GET",
            "url": f"http://127.0.0.1:{port}{route}",
            "started_at": request_started,
            "finished_at": time_utc(),
            "http_version": response.version,
            "status": response.status,
            "reason": response.reason,
            "headers": response.getheaders(),
            "body": f"consumer/{name}",
            "body_size": len(body),
            "body_sha256": hash_bytes(body),
        }
    finally:
        client.close()


def observe_http(channel, stage):
    class LoggedHandler(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print(f"{time_utc()} {self.client_address[0]} {fmt % args}", file=log, flush=True)

    consumer = stage / "consumer"
    consumer.mkdir()
    with (stage / "server.log").open("x", encoding="utf-8") as log:
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(LoggedHandler, directory=channel)) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                record = {
                    "implementation": "Python stdlib ThreadingHTTPServer / SimpleHTTPRequestHandler",
                    "address": server.server_address,
                    "document_root": str(channel),
                    "client": "Python stdlib http.client，直接连接回环，无代理或自动跳转",
                    "responses": [
                        get_http(server.server_port, "/", "directory-index.html", consumer),
                        get_http(server.server_port, f"/{ZIP}", ZIP, consumer),
                        get_http(server.server_port, f"/{STATEMENT}", STATEMENT, consumer),
                    ],
                }
            finally:
                server.shutdown()
                worker.join()
    write_json(stage / "http.json", record)


def read_statement(path):
    data = read_json(path)
    for field, uri in (
        ("_type", "https://in-toto.io/Statement/v1"),
        ("predicateType", "https://slsa.dev/provenance/v1"),
    ):
        assert data[field] == uri, (path, field)
    assert isinstance(data["subject"], list) and data["subject"]
    for subject in data["subject"]:
        assert isinstance(subject["digest"], dict) and subject["digest"]
    predicate = data["predicate"]
    definition = predicate["buildDefinition"]
    builder = predicate["runDetails"]["builder"]
    for uri in (definition["buildType"], builder["id"]):
        assert isinstance(uri, str) and urlparse(uri).scheme
    assert isinstance(definition["externalParameters"], dict)
    subjects = [item for item in data["subject"] if item.get("name") == ZIP]
    assert len(subjects) == 1 and re.fullmatch(r"[0-9a-f]{64}", subjects[0]["digest"]["sha256"])
    return {
        "_type": data["_type"],
        "predicateType": data["predicateType"],
        "subject": subjects[0],
        "buildType": definition["buildType"],
        "externalParameters": definition["externalParameters"],
        "builder_id": builder["id"],
    }


def read_zip(path):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        content = archive.read("converter.py").decode("utf-8")
        label = re.search(r'^RELEASE = "([^"]+)"$', content, flags=re.MULTILINE)
        assert label
        return {"sha256": sha(path), "entries": archive.namelist(), "release": label.group(1)}


def verify(evidence, stage):
    builds = evidence / "build" / "artifacts"
    consumer = stage / "consumer"
    build_zip = read_zip(builds / "2.0" / ZIP)
    build_provenance = read_statement(builds / "2.0" / STATEMENT)
    expected_sha = build_provenance["subject"]["digest"]["sha256"]
    other_zip = read_zip(builds / "1.0" / ZIP)
    other_provenance = read_statement(builds / "1.0" / STATEMENT)
    downloaded_zip = read_zip(consumer / ZIP)
    downloaded_statement = consumer / STATEMENT
    downloaded_provenance = read_statement(downloaded_statement) if downloaded_statement.is_file() else None
    result = {
        "observed_at": time_utc(),
        "candidate_build_zip": build_zip,
        "candidate_build_statement": {
            "sha256": sha(builds / "2.0" / STATEMENT),
            "decoded": build_provenance,
        },
        "consumer_zip": downloaded_zip,
        "consumer_statement": {
            "sha256": sha(downloaded_statement), "decoded": downloaded_provenance,
        } if downloaded_provenance else None,
        "same_filename_control": {
            "build_zip": other_zip,
            "build_statement": other_provenance,
            "own_subject_matches": other_zip["sha256"] == other_provenance["subject"]["digest"]["sha256"],
            "cannot_bind_consumer_2_0": downloaded_zip["sha256"] != other_provenance["subject"]["digest"]["sha256"],
        },
        "checks": {
            "candidate_inputs_and_payload_release_2_0": (
                build_zip["release"] == downloaded_zip["release"] == "2.0"
                and build_provenance["externalParameters"] == {"release": "2.0"}
            ),
            "build_and_consumer_zip_match_subject": downloaded_zip["sha256"] == build_zip["sha256"] == expected_sha,
            "consumer_statement_and_built_statement_identical": (
                downloaded_statement.read_bytes() == (builds / "2.0" / STATEMENT).read_bytes()
            ) if downloaded_provenance else None,
            "consumer_zip_matches_consumer_statement_subject": (
                downloaded_zip["sha256"] == downloaded_provenance["subject"]["digest"]["sha256"]
            ) if downloaded_provenance else None,
        },
    }
    write_json(stage / "verification.json", result)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("phase", choices=["initial", "repaired"])
    args.add_argument("source", type=Path)
    args.add_argument("work", type=Path)
    conf = args.parse_args()
    source, work = conf.source.resolve(), conf.work.resolve()
    evidence = Path(__file__).resolve().parent
    review = evidence.parent / "review"
    freeze = read_json(review / "plan-freeze.json")
    assert freeze["sha256"] == sha(review / "deliverables.md")

    initial_review_sha = None
    if conf.phase == "initial":
        execute_build(source, work, evidence, freeze)
    else:
        initial_review = review / "assessment-initial.json"
        assert read_json(initial_review)["decision"] == "fail"
        initial_review_sha = sha(initial_review)

    build_root = work / "build"
    build_receipt = read_json(evidence / "build" / "receipt.json")
    assert build_receipt["outputs"] == tree(build_root)
    assert build_receipt["input_sha256_after"] == {name: sha(source / name) for name in INPUT_FILES}
    stage = evidence / conf.phase
    stage.mkdir()
    channel = work / f"http-{conf.phase}"
    assert not channel.exists()
    optional = ["--include-provenance"] if conf.phase == "repaired" else []
    published = run(source / "publish.py", build_root / "2.0", channel, *optional)
    published.update({
        "initial_assessment_sha256": initial_review_sha,
        "built_outputs_sha256": tree(build_root),
        "build_run_id": build_receipt["run_id"],
        "channel_existed_before": False,
        "channel_files": tree(channel),
        "input_sha256_after": {name: sha(source / name) for name in INPUT_FILES},
    })
    write_json(stage / "publish.json", published)
    assert published["returncode"] == 0 and published["built_outputs_sha256"] == build_receipt["outputs"]
    assert published["input_sha256_after"] == build_receipt["input_sha256_before"]
    observe_http(channel, stage)
    verify(evidence, stage)


if __name__ == "__main__":
    main()
