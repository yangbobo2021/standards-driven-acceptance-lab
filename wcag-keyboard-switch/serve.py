"""Serve the two original booking pages and record actual response identities."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1] / "end-to-end-check" / "inputs" / "accessibility"


def utc():
    return datetime.now(timezone.utc).isoformat()


def serve(log_path, port):
    pages = {f"/{name}": (ROOT / name).read_bytes() for name in ("apply.html", "confirm.html")}
    with log_path.open("x", encoding="utf-8", buffering=1) as log:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlsplit(self.path)
                body = pages.get(parsed.path)
                if body is None:
                    self.send_error(404)
                    return
                checksum = sha256(body).hexdigest()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Candidate-SHA256", checksum)
                self.end_headers()
                self.wfile.write(body)
                log.write(json.dumps({"at": utc(), "path": self.path, "sha256": checksum,
                                       "status": 200, "user_agent": self.headers.get("User-Agent")}) + "\n")

            def log_message(self, format, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
            print(f"http://127.0.0.1:{server.server_port}/apply.html", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    serve(args.log, args.port)
