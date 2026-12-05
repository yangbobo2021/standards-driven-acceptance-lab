"""Exercise the pinned upstream FHIR serializer and jq on a controlled HTTP delivery."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Thread
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
REVISION = "f81f960a8a9abd00a3541768bffc6f4bfc939a8a"
UPSTREAM = "https://raw.githubusercontent.com/smart-on-fhir/bulk-data-server/" + REVISION
SOURCES = {
    "transforms/dbRowToNdjson.ts": "2ee3202987ad6cae5944d0e963ff74f9164fa94f8055fa6d57b535a535a990c7",
    "lib.ts": "468d8d570dc83c66818040ae8f84b23668a8806f440738f45f9711b6f4a848e1",
}
FHIR = "application/fhir+ndjson"
SEQ = "application/json-seq"
ROUTES = {
    "fhir-native": (FHIR, "export.ndjson"),
    "fhir-sequence": (FHIR, "export.json-seq"),
    "analytics-native": (SEQ, "export.json-seq"),
    "analytics-ndjson": (SEQ, "export.ndjson"),
    "analytics-short": (SEQ, "export-short.json-seq"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def checked_run(command, **kwargs):
    return subprocess.run(command, capture_output=True, check=True, **kwargs)


def source_file(name, checkout):
    if checkout:
        data = (checkout / Path(name).name).read_bytes()
    else:
        with urlopen(f"{UPSTREAM}/{name}", timeout=40) as response:
            data = response.read()
    if digest(data) != SOURCES[name]:
        raise ValueError(f"Pinned upstream hash differs for {name}")
    return data.decode("utf-8")


def generate_ndjson(tmp, checkout, node):
    transform = source_file("transforms/dbRowToNdjson.ts", checkout)
    library = source_file("lib.ts", checkout)
    helper = re.search(r"^export async function stringifyJSON\(.*?^}", library, re.M | re.S)
    if helper is None:
        raise ValueError("Cannot locate the pinned stringifyJSON helper")
    (tmp / "lib.ts").write_text(helper.group(), encoding="utf-8")
    (tmp / "transforms").mkdir()
    transform = transform.replace('"../lib"', '"../lib.ts"')
    (tmp / "transforms/dbRowToNdjson.ts").write_text(transform, encoding="utf-8")
    harness = """import { readFileSync } from 'node:fs';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import transform from './transforms/dbRowToNdjson.ts';
const resources = JSON.parse(readFileSync(process.argv[2], 'utf-8'));
await pipeline(Readable.from(resources.map(resource_json => ({resource_json}))), transform(), process.stdout);
"""
    (tmp / "adapter.mjs").write_text(harness, encoding="utf-8")
    return checked_run([node, str(tmp / "adapter.mjs"), str(ROOT / "resources.json")]).stdout


def make_sequence(jq, resources):
    source = json.dumps(resources, ensure_ascii=False, separators=(",", ":"))
    return checked_run([jq, "--seq", "-c", "-n", "--argjson", "resources", source, "$resources[]"]).stdout


def handler(artifacts):
    class ControlledEndpoint(BaseHTTPRequestHandler):
        def do_GET(self):
            media_type, filename = ROUTES[self.path.lstrip("/")]
            content = (artifacts / filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format, *args):
            return

    return ControlledEndpoint


def observe(artifacts, evidence):
    observations = {}
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(artifacts)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for name, (_, filename) in ROUTES.items():
                with urlopen(f"http://127.0.0.1:{server.server_port}/{name}", timeout=10) as response:
                    data = response.read()
                    if data != (artifacts / filename).read_bytes():
                        raise ValueError(f"HTTP body differs from the listed artifact for {name}")
                    observations[name] = {
                        "request": f"GET /{name}", "status": response.status,
                        "content_type": response.headers["Content-Type"], "file": f"artifacts/{filename}",
                        "sha256": digest(data), "head_hex": data[:12].hex(" "), "length": len(data),
                    }
        finally:
            server.shutdown()
            thread.join()
    write(evidence / "http.json", observations)


def build_cases(output):
    cases = {
        "C01": ("fhir-native", "analytics-native", "confirmed",
                "Both consumers are in scope. The accepted project contract requires two media "
                "representations of the same three records and allows separate delivery bodies.", False),
        "C02": ("fhir-native", None, "outside",
                "Approved release scope limits this delivery to the FHIR consumer. The JSON-seq "
                "requirement applies to a separate reporting service outside this submission.", None),
        "C03": ("fhir-native", None, "ambiguous",
                "The receiving team adds an analytics JSON stream to the release request. No approved "
                "media type, framing or routing scope has been provided. Whether this is an RFC 7464 "
                "intake obligation for this release remains open.", None),
        "C04": ("fhir-native", "analytics-ndjson", "confirmed",
                "Both standards are mandatory for this release. Approved contract requires the same "
                "nonempty body bytes for both consumers and forbids re-encoding or separate files.", True),
        "C05": ("fhir-sequence", "analytics-native", "confirmed",
                "Both standards are mandatory for this release. Approved contract requires the same "
                "nonempty body bytes for both consumers and forbids re-encoding or separate files.", True),
        "C06": ("fhir-native", "analytics-short", "confirmed",
                "Both consumers are in scope. The accepted project contract requires two media "
                "representations of the same three records and allows separate delivery bodies.", False),
        "C07": ("fhir-native", "analytics-native", "confirmed",
                "Both standards are mandatory for this release. Contract still requires the same nonempty "
                "body bytes for both consumers. Producer requested two representations, with no approved change.", True),
    }
    write(output / "cases.json", {
        key: {"fhir_observation": fhir, "analytics_observation": seq, "analytics_binding": binding,
              "scope_record": scope, "same_body_required": same_body, "release_authorization": None}
        for key, (fhir, seq, binding, scope, same_body) in cases.items()
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, help="Optional directory of the two pinned upstream files")
    parser.add_argument("--jq", default="jq")
    parser.add_argument("--node", default="node")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        parser.error("output must be empty")
    artifacts = args.output / "artifacts"
    evidence = args.output / "evidence"
    artifacts.mkdir()
    evidence.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        ndjson = generate_ndjson(Path(tmp), args.cache, args.node)
    records = [json.loads(line) for line in ndjson.split(b"\n") if line]
    (artifacts / "export.ndjson").write_bytes(ndjson)
    (artifacts / "export.json-seq").write_bytes(make_sequence(args.jq, records))
    (artifacts / "export-short.json-seq").write_bytes(make_sequence(args.jq, records[:-1]))
    outputs = {}
    for file in sorted(artifacts.iterdir()):
        run = subprocess.run([args.jq, "--seq", "-c", "."], input=file.read_bytes(), capture_output=True)
        outputs[file.name] = {"sha256": digest(file.read_bytes()), "returncode": run.returncode,
                              "stdout": run.stdout.decode(), "stderr": run.stderr.decode()}
    write(evidence / "jq.json", outputs)
    write(evidence / "producers.json", {
        "upstream_revision": REVISION, "source_sha256": SOURCES,
        "upstream_scope": "actual dbRowToNdjson transform and stringifyJSON helper in isolation; import suffix adapted",
        "node": checked_run([args.node, "--version"], text=True).stdout.strip(),
        "jq": checked_run([args.jq, "--version"], text=True).stdout.strip(),
        "dataset_sha256": digest((ROOT / "resources.json").read_bytes()),
        "outputs": {file.name: digest(file.read_bytes()) for file in sorted(artifacts.iterdir())},
    })
    observe(artifacts, evidence)
    build_cases(args.output)
    print("Captured pinned FHIR serializer, jq, and five HTTP delivery observations.")


if __name__ == "__main__":
    main()
