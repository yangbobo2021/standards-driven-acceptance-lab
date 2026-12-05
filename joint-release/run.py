"""Build the candidates, publish in a loopback fixture, and capture original evidence."""

import argparse
from datetime import datetime, timezone
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "delivery-artifacts"))
from prepare import METADATA, write_epub

PROJECT = ROOT / "project"
GENERATOR = ROOT.parent / "delivery-artifacts/prepare.py"
ARCHIVE = "reading-room.zip"
STATEMENT = ARCHIVE + ".intoto.json"
BUILDER = "https://github.com/yangbobo2021/standards-driven-acceptance-lab/tree/main/joint-release"
VARIANTS = {"1.0.0": None, "1.0.1": "accessibilitySummary", "1.0.2": "accessibilityHazard"}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(bytes_):
    return hashlib.sha256(bytes_).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def now():
    return datetime.now(timezone.utc).isoformat()


def build(version, omitted, deliverables, evidence, scratch):
    started = now()
    deliverables.mkdir(parents=True)
    evidence.mkdir(parents=True)
    epub = scratch / f"{version}.epub"
    metadata = {key: value for key, value in METADATA.items() if key != omitted}
    write_epub(epub, metadata, linked=False)
    package = deliverables / ARCHIVE
    with ZipFile(package, "x") as archive:
        for name in ("index.html", "guide.html"):
            archive.writestr(ZipInfo(f"site/{name}"), (PROJECT / name).read_bytes())
        archive.writestr(ZipInfo("site/guide.epub"), epub.read_bytes())
        archive.writestr(ZipInfo("version.txt"), f"{version}\n")
    inputs = {name: digest(PROJECT / name) for name in ("index.html", "guide.html")}
    inputs.update({"run.py": digest(Path(__file__)), "epub-generator": digest(GENERATOR)})
    statement = {
        "_type": "https://in-toto.io/Statement/v1",
        "predicateType": "https://slsa.dev/provenance/v1",
        "subject": [{"name": ARCHIVE, "digest": {"sha256": digest(package)}}],
        "predicate": {
            "buildDefinition": {
                "buildType": BUILDER + "#static-site-and-epub",
                "externalParameters": {"version": version, "omitted_property": omitted},
                "resolvedDependencies": [{"name": name, "digest": {"sha256": value}}
                                         for name, value in sorted(inputs.items())],
            },
            "runDetails": {"builder": {"id": BUILDER}},
        },
    }
    write(deliverables / STATEMENT, statement)
    write(evidence / "build.json", {
        "observer": "joint-release local build process", "started": started, "completed": now(),
        "runtime": f"{platform.python_implementation()} {platform.python_version()} on {platform.system()}",
        "procedure": "run.py build, then prepare loopback deployment from the ZIP",
        "version": version, "outputs": {name: digest(deliverables / name) for name in (ARCHIVE, STATEMENT)},
        "inputs": inputs,
    })


def publish(deliverables, view, include_provenance):
    view.mkdir(parents=True)
    names = [ARCHIVE, STATEMENT] if include_provenance else [ARCHIVE]
    for name in names:
        shutil.copyfile(deliverables / name, view / name)
    write(view / "catalog.json", {"entries": names,
                                 "scope": "sole distribution endpoint for the controlled delivery sample"})


def request(base, path):
    try:
        with urlopen(base + path, timeout=10) as response:
            content = response.read()
            return {"path": path, "status": response.status, "sha256": sha(content)}, content
    except HTTPError as error:
        if error.code != 404:
            raise
        return {"path": path, "status": 404, "sha256": None}, None


def observe_distribution(base, route, output):
    catalog_request, content = request(base, f"/{route}/catalog.json")
    catalog = json.loads(content)
    objects = {name: request(base, f"/{route}/{name}")[0] for name in (ARCHIVE, STATEMENT)}
    write(output, {
        "observer": "HTTP consumer requests to the controlled sole distribution endpoint",
        "observed_at": now(), "complete_view": True, "catalog_request": catalog_request,
        "catalog": catalog, "requests": objects,
    })


def cases(output):
    requests = [
        ("1.0.0", "1.0.0", "1.0.0"),
        ("1.0.1", "1.0.1", "1.0.1"),
        ("1.0.2", "1.0.2", "1.0.2"),
        ("1.0.0", "1.0.0", "zip-only"),
        ("1.0.0", "1.0.0", None),
        ("1.0.0", None, "1.0.0"),
        ("1.0.1", "1.0.0", "1.0.1"),
    ]
    manifest = {}
    for index, (candidate, browser, distribution) in enumerate(requests, start=1):
        name = f"R{index:02}"
        support = f"evidence/{candidate}"
        delivered = f"deliverables/{candidate}"
        manifest[name] = {
            "candidate": candidate,
            "zip": f"{delivered}/{ARCHIVE}",
            "build": f"{support}/build.json",
            "distribution": f"evidence/{distribution}/distribution.json" if distribution else None,
            "published_statement": f"{delivered}/{STATEMENT}" if distribution == candidate else None,
            "browser": f"evidence/{browser}/browser.json" if browser else None,
            "browser_download": f"evidence/{browser}/downloaded.epub" if browser else None,
            "authorization": None,
        }
    write(output / "cases.json", manifest)


class QuietServer(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("playwright", type=Path)
    parser.add_argument("chrome", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        parser.error("output must be empty")
    with tempfile.TemporaryDirectory() as directory:
        scratch = Path(directory)
        for version, omitted in VARIANTS.items():
            delivered = args.output / "deliverables" / version
            evidence = args.output / "evidence" / version
            build(version, omitted, delivered, evidence, scratch)
            publish(delivered, scratch / "http" / f"release-{version}", True)
            with ZipFile(delivered / ARCHIVE) as archive:
                for name in ("index.html", "guide.html", "guide.epub"):
                    target = scratch / "http" / f"site-{version}" / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(f"site/{name}"))
        publish(args.output / "deliverables/1.0.0", scratch / "http/release-zip-only", False)
        zip_only = args.output / "evidence/zip-only"
        zip_only.mkdir(parents=True)
        handler = partial(QuietServer, directory=scratch / "http")
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                for version in VARIANTS:
                    evidence = args.output / "evidence" / version
                    package = args.output / "deliverables" / version / ARCHIVE
                    observe_distribution(base, f"release-{version}", evidence / "distribution.json")
                    subprocess.run([
                        "node", str(ROOT / "browser.cjs"), str(args.playwright), str(args.chrome),
                        f"{base}/site-{version}/", digest(package), str(evidence),
                    ], check=True)
                observe_distribution(base, "release-zip-only", zip_only / "distribution.json")
            finally:
                server.shutdown()
                thread.join()
        cases(args.output)
    print(f"Recorded {len(VARIANTS)} builds, Chromium runs and four delivery views in {args.output}")


if __name__ == "__main__":
    main()
