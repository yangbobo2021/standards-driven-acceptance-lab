"""Build controlled revisions and produce local HTTP, browser and state records."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
TEST_CHROME = next(iter(Path.home().glob(
    "Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")), CHROME)
EVENTS = ("lock", "poll", "retry", "denied_reset", "reset")
SIGNED = [{"id": "a", "cents": 70}, {"id": "b", "cents": -90}]
FLOW = {"w1": ["slot", "details", "done"], "default": ["slot", "details", "confirm", "done"]}

FINANCE = """def amount(value):
    return RESULT

def reconcile(db, request):
    with db:
        for row in request:
            db.execute("INSERT OR IGNORE INTO ledger VALUES (?, ?)", (row["id"], amount(row["cents"])))
        value, count = db.execute("SELECT SUM(cents), COUNT(*) FROM ledger").fetchone()
    return {"cents": value, "rows": count}
"""

CONTROLLER = """def advance(locked, retries, event):
    if event == "lock":
        locked = True
    elif event == "reset":
        locked = False
    elif event == "retry":
        retries = (retries + 1) % MODULUS
        UNLOCK
    return locked, retries, not locked
"""

HTML = """<!doctype html><html lang="zh"><meta charset="utf-8"><title>预约</title>
<main id="view"></main><script>
const steps = STEPS;
const legacyFocus = LEGACY_FOCUS;
const profile = new URLSearchParams(location.search).get("profile");
let at = 0;
let receipt = false;
function paint() {
  const step = steps[at];
  const blocked = legacyFocus && profile === "target" && step === "confirm";
  const view = document.getElementById("view");
  view.innerHTML = '<h1>'+ step + '</h1><button id="action"' + (blocked ? ' tabindex="-1"' : '') + '>' +
    (step === "done" ? "下载回执" : COPY) + '</button>';
  view.querySelector("button").addEventListener("click", () => {
    if (step === "done") { receipt = true; return; }
    at += 1;
    paint();
  });
}
function checkpoint() {
  return {step: steps[at], focus: document.activeElement.id, receipt};
}
paint();
</script></html>
"""

def digest(data):
    return sha256(data).hexdigest()

def build(root):
    root.mkdir(parents=True, exist_ok=True)
    for family in "fwn":
        for revision in range(1, 5):
            label = f"{family}{revision}"
            if family == "f":
                source = FINANCE.replace("RESULT", "abs(value)" if revision == 3 else "value")
                if revision == 1:
                    source = source.replace("INSERT OR IGNORE", "INSERT")
                ext = ".py"
            elif family == "n":
                source = CONTROLLER.replace("MODULUS", "4" if revision > 1 else "3").replace(
                    "UNLOCK", "if retries == 0: locked = False" if revision == 3 else "pass")
                ext = ".py"
            else:
                source = HTML.replace("STEPS", json.dumps(FLOW.get(label, FLOW["default"]))).replace(
                    "LEGACY_FOCUS", "true" if revision in (2, 3) else "false").replace(
                    "COPY", json.dumps("继续预约" if revision <= 2 else "下一步"))
                ext = ".html"
            (root / (label + ext)).write_text(source)

def source_path(root, candidate):
    return root / (candidate + (".html" if candidate.startswith("w") else ".py"))

def load(root, name):
    spec = spec_from_file_location(name, source_path(root, name))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

@contextmanager
def finance_server(root, candidate, growth_ms=20, database_location=None):
    module = load(root, candidate)
    with TemporaryDirectory(prefix="ledger-release-") as folder:
        database = Path(folder) / "ledger.sqlite"
        if database_location is not None:
            database_location.append(database)
        with sqlite3.connect(database) as db:
            db.execute("CREATE TABLE ledger (id TEXT PRIMARY KEY, cents INTEGER NOT NULL)")

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                rows = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if growth_ms:
                    time.sleep(growth_ms / 1000)
                with sqlite3.connect(database) as db:
                    output = module.reconcile(db, rows)
                encoded = json.dumps(output).encode()
                self.send_response(201)
                self.end_headers()
                self.wfile.write(encoded)

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/reconcile"
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

def request(url, rows):
    start = time.perf_counter_ns()
    with urlopen(Request(url, data=json.dumps(rows).encode(), method="POST"), timeout=5) as reply:
        body = json.load(reply)
        end = time.perf_counter_ns()
        return {"status": reply.status, "body": body, "latency_ns": end - start, "start_ns": start, "end_ns": end}

def execute(root, candidate, tool, params, run):
    source = source_path(root, candidate)
    details = {}
    if tool in ("signed", "dedupe", "load"):
        workers = params.get("workers", 1)
        samples = params.get("samples", 1)
        if type(workers) is not int or not 1 <= workers <= 8 or type(samples) is not int or not 1 <= samples <= 40:
            raise ValueError("load must stay on the approved local test budget")
        with finance_server(root, candidate) as url:
            if tool == "signed":
                details = {"input": SIGNED, "calls": [request(url, SIGNED)]}
            elif tool == "dedupe":
                details = {"input": SIGNED, "calls": [request(url, SIGNED), request(url, SIGNED)]}
            else:
                with ThreadPoolExecutor(max_workers=workers) as work:
                    receipts = list(work.map(lambda _: request(url, SIGNED), range(samples)))
                details = {"workers": workers, "input": SIGNED, "calls": receipts}
    elif tool == "keyboard":
        profile = params["profile"]
        steps = params["steps"]
        if profile not in {"target", "legacy"} or type(steps) is not int or not 1 <= steps <= 5:
            raise ValueError("invalid keyboard probe range")
        env = TEST_CHROME if profile == "target" else CHROME
        details = json.loads(subprocess.check_output(["node", str(HERE / "probe.mjs"), str(env),
                                                    str(source), profile, str(steps)], text=True, timeout=25))
    else:
        component = load(root, candidate)
        modulus = 3 if candidate == "n1" else 4
        if tool == "sequence":
            events = params["events"]
            if not isinstance(events, list) or len(events) > 12 or any(event not in EVENTS for event in events):
                raise ValueError("invalid local event sequence")
            locked, retries = False, 0
            rows = []
            for event in events:
                locked, retries, output = component.advance(locked, retries, event)
                rows.append({"event": event, "locked": locked, "retries": retries, "output": output})
            details = {"frames": rows}
        elif tool == "invariant":
            allowed = []
            for locked in (False, True):
                for retries in range(modulus):
                    for event in EVENTS:
                        nxt, counter, output = component.advance(locked, retries, event)
                        if event == "lock":
                            ok = nxt and not output
                        elif locked and event != "reset":
                            ok = nxt and not output
                        else:
                            ok = True
                        allowed.append({"in": [locked, retries, event], "out": [nxt, counter, output],
                                        "ok": ok and type(nxt) is bool and 0 <= counter < modulus})
            details = {"method": "induction by transition closure", "events": list(EVENTS), "modulus": modulus,
                       "bound": None, "checked": len(allowed), "rows": allowed}
        else:
            raise ValueError(f"unknown tool {tool}")
    return {"candidate": candidate, "sha256": digest(source.read_bytes()), "run": run,
            "tool": tool, "params": params, "observed": details}
