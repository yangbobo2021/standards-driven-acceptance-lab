"""Serve a local, single-purpose acceptance training candidate."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlsplit

PROJECT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = urlsplit(self.path)
        if route.path == "/result":
            values = parse_qs(route.query)
            inputs = ["1" if values.get(name) == ["1"] else "0"
                      for name in ("evidence", "reviewed", "defect")]
            outcome = subprocess.check_output([str(PROJECT / "decision"), *inputs], text=True).strip()
            document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Training result</title></head>
<body><main><h1>Training result</h1><p id="outcome">{outcome}</p>
<a id="return-home" href="/">Return to Review Desk</a>
<a id="redo-review" href="/review">Review another work item</a></main></body></html>"""
            self.respond(200, "text/html; charset=utf-8", document.encode("ascii"))
        elif route.path in ("/", "/review"):
            name = "index.html" if route.path == "/" else "review.html"
            self.respond(200, "text/html; charset=utf-8", (PROJECT / name).read_bytes())
        else:
            self.respond(404, "text/plain; charset=utf-8", b"Not found")

    def do_POST(self):
        self.respond(405, "text/plain; charset=utf-8", b"Method not allowed")

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def respond(self, status, media_type, body):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
