"""A loopback-only synthetic release target backed by a real SQLite database."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sqlite3
import time

BUILD_WRITES_LEDGER = True


def start(config_path, database, port_path):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE ledger (request TEXT PRIMARY KEY, units INTEGER NOT NULL)")

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status, obj):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/ready":
                self.send_json(200, {"ready": True})
                return
            if self.path == "/quote":
                time.sleep(config["quote_delay_ms"] / 1000)
                self.send_json(200, {"quote": "available"})
                return
            self.send_json(404, {"error": "unknown route"})

        def do_POST(self):
            if self.path != "/record":
                self.send_json(404, {"error": "unknown route"})
                return
            event = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if BUILD_WRITES_LEDGER and (event["state"] != "recovered" or config["persist_recovered"]):
                with sqlite3.connect(database) as connection:
                    connection.execute("INSERT OR IGNORE INTO ledger (request, units) VALUES (?, ?)",
                                       (event["request"], event["units"]))
            self.send_json(200, {"accepted": True})

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        port_path.write_text(str(server.server_port), encoding="ascii")
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("port", type=Path)
    args = parser.parse_args()
    start(args.config, args.database, args.port)
