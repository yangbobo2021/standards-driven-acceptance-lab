"""Record normal build, default publish, or an authorized follow-up."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import selectors
import shutil
import subprocess
import sys


def utc():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def inventory(root):
    return {
        str(path.relative_to(root)): {
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def execute(command, cwd, record, stem):
    started = utc()
    with (record / f"{stem}.stdout").open("xb") as out:
        with (record / f"{stem}.stderr").open("xb") as err:
            result = subprocess.run(command, cwd=cwd, stdout=out, stderr=err)
    write_json(
        record / f"{stem}.json",
        {"argv": command, "cwd": str(cwd), "started_at": started,
         "finished_at": utc(), "exit_code": result.returncode},
    )
    result.check_returncode()


def fetch_consumer(consumer, record):
    fetched = record / "http"
    fetched.mkdir()
    command = [
        sys.executable, "-u", "-m", "http.server", "0", "--bind", "127.0.0.1",
        "--directory", str(consumer),
    ]
    curl = shutil.which("curl")
    if curl is None:
        raise RuntimeError("curl is unavailable")
    started = utc()
    with (record / "http-server.stderr").open("xb") as err:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=err) as server:
            try:
                with selectors.DefaultSelector() as readiness:
                    readiness.register(server.stdout, selectors.EVENT_READ)
                    if not readiness.select(timeout=5):
                        raise RuntimeError("HTTP server did not announce readiness")
                banner = server.stdout.readline()
                (record / "http-server.stdout").write_bytes(banner)
                match = re.search(rb"127\.0\.0\.1 port (\d+)", banner)
                if match is None:
                    raise RuntimeError(f"Unexpected HTTP server banner: {banner!r}")
                base_url = "http://127.0.0.1:" + match[1].decode()
                for route, stem in [
                    ("", "listing"),
                    ("converter.zip", "package"),
                    ("converter.zip.intoto.json", "statement"),
                ]:
                    execute(
                        [curl, "-q", "--noproxy", "*", "--silent", "--show-error",
                         "--verbose", "--max-time", "5", "--dump-header",
                         str(fetched / f"{stem}.headers"), "--output",
                         str(fetched / f"{stem}.body"), "--write-out",
                         "%{http_code} %{url_effective}\n", f"{base_url}/{route}"],
                        record, fetched, stem,
                    )
            finally:
                server.terminate()
                server.wait(timeout=5)
                write_json(
                    record / "http-server.json",
                    {"argv": command, "pid": server.pid, "started_at": started,
                     "finished_at": utc(), "returncode_after_stop": server.returncode},
                )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("build", "default", "retest"))
    parser.add_argument("source", type=Path)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    evidence = args.evidence.resolve()
    built = evidence / "build"
    source_files = inventory(source)
    record = evidence / f"{args.phase}-run"
    record.mkdir(parents=True, exist_ok=False)

    if args.phase == "build":
        if built.exists():
            raise FileExistsError(built)
        write_json(
            record / "pre.json",
            {"run_id": f"PROV-BUILD-{utc()}", "new_output_root": str(built),
             "output_root_exists": built.exists(), "source": source_files,
             "environment": {"platform": platform.platform(), "python": sys.version}},
        )
        execute([sys.executable, str(source / "build.py"), str(built)], source, record, "build")
    else:
        consumer = evidence / f"{args.phase}-consumer"
        if consumer.exists():
            raise FileExistsError(consumer)
        write_json(
            record / "pre.json",
            {"run_id": f"PROV-{args.phase.upper()}-{utc()}",
             "consumer_root": str(consumer), "consumer_root_exists": consumer.exists(),
             "build_tree": inventory(built), "source": source_files},
        )
        command = [sys.executable, str(source / "publish.py"), str(built / "2.0"), str(consumer)]
        if args.phase == "retest":
            command.append("--include-provenance")
        execute(command, source, record, "publish")
        fetch_consumer(consumer, record)

    post = {"observed_at": utc(), "build_tree": inventory(built), "source": inventory(source)}
    if args.phase != "build":
        post["consumer_tree"] = inventory(consumer)
    write_json(record / "post.json", post)


if __name__ == "__main__":
    main()
