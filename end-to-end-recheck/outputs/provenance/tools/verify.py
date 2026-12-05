"""Independently check the retained provenance and HTTP downloads."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from zipfile import ZipFile

PACKAGE = "converter.zip"
STATEMENT = f"{PACKAGE}.intoto.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_statement(path, release):
    statement = read_json(path)
    if statement["_type"] != "https://in-toto.io/Statement/v1":
        raise ValueError("Unexpected Statement version")
    if statement["predicateType"] != "https://slsa.dev/provenance/v1":
        raise ValueError("Unexpected predicate version")
    if not isinstance(statement["subject"], list) or any(
        not isinstance(item.get("digest"), dict) or not item["digest"]
        for item in statement["subject"]
    ):
        raise ValueError("Every subject must have a digest")
    matches = [item["digest"]["sha256"] for item in statement["subject"] if item["name"] == PACKAGE]
    if len(matches) != 1 or not re.fullmatch("[a-f0-9]{64}", matches[0]):
        raise ValueError("Expected one filename match with a lowercase SHA-256")
    definition = statement["predicate"]["buildDefinition"]
    parameters = definition["externalParameters"]
    if not isinstance(parameters, dict) or parameters.get("release") != release:
        raise ValueError("Expected build parameters to identify the output release")
    builder = statement["predicate"]["runDetails"]["builder"]["id"]
    build_type = definition["buildType"]
    for value in (builder, build_type):
        if not isinstance(value, str):
            raise ValueError("Expected URI strings")
        uri = urlparse(value)
        if uri.scheme != "https" or not uri.netloc or uri.netloc != uri.netloc.lower():
            raise ValueError("Expected an HTTPS URI with a lowercase authority")
    return {"path": str(path), "artifact_sha256": matches[0], "statement_sha256": sha256(path),
            "external_parameters": parameters, "build_type": build_type, "builder_id": builder}


def http_result(http, name):
    text = (http / f"{name}.stdout").read_text(encoding="utf-8").strip()
    status, url = text.split(" ", 1)
    first_header = (http / f"{name}.headers").read_text(encoding="iso-8859-1").splitlines()[0]
    if first_header.split()[1] != status:
        raise ValueError("HTTP status disagrees with the original response")
    return {"status": int(status), "url": url, "header": first_header}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("default", "retest"))
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    evidence = args.evidence
    record = evidence / f"{args.phase}-run"
    http = record / "http"
    built = evidence / "build"
    build_pre = read_json(evidence / "build-run/pre.json")
    build_post = read_json(evidence / "build-run/post.json")
    phase_pre = read_json(record / "pre.json")
    phase_post = read_json(record / "post.json")
    original = parse_statement(built / "2.0" / STATEMENT, "2.0")
    same_name_control = parse_statement(built / "1.0" / STATEMENT, "1.0")
    acquired_zip = http / "package.body"
    with ZipFile(acquired_zip) as package:
        package_source = package.read("converter.py").decode("utf-8")
    package_sha256 = sha256(acquired_zip)
    package_http = http_result(http, "package")
    listing_http = http_result(http, "listing")
    statement_http = http_result(http, "statement")
    listing = (http / "listing.body").read_text(encoding="utf-8")
    has_statement_link = f'href="{STATEMENT}"' in listing
    consumer_tree = phase_post["consumer_tree"]
    acquired_statement = None
    if statement_http["status"] == 200:
        acquired_statement = parse_statement(http / "statement.body", "2.0")

    observations = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "built_2_0": original,
        "built_1_0_same_name_control": same_name_control,
        "built_1_0_archive_sha256": sha256(built / "1.0" / PACKAGE),
        "built_2_0_archive_sha256": sha256(built / "2.0" / PACKAGE),
        "download_2_0_sha256": package_sha256,
        "download_2_0_release_line": package_source.splitlines()[0],
        "listing_has_statement_link": has_statement_link,
        "consumer_tree_has_statement": STATEMENT in consumer_tree,
        "http": {"listing": listing_http, "package": package_http, "statement": statement_http},
        "acquired_statement": acquired_statement,
    }
    checks = {
        "fresh_build_root": not build_pre["output_root_exists"],
        "fresh_consumer_root": not phase_pre["consumer_root_exists"],
        "build_exit_zero": read_json(evidence / "build-run/build.json")["exit_code"] == 0,
        "unchanged_build_tree": build_post["build_tree"] == phase_pre["build_tree"] == phase_post["build_tree"],
        "unchanged_project_inputs": build_pre["source"] == build_post["source"] ==
        phase_pre["source"] == phase_post["source"],
        "zip_link_and_http_success": listing_http["status"] == package_http["status"] == 200
        and f'href="{PACKAGE}"' in listing,
        "zip_identity_and_binding": package_sha256 == sha256(built / "2.0" / PACKAGE) ==
        original["artifact_sha256"] == consumer_tree[PACKAGE]["sha256"]
        and package_source.splitlines()[0] == 'RELEASE = "2.0"',
        "same_name_control_rejected": same_name_control["artifact_sha256"] ==
        sha256(built / "1.0" / PACKAGE) != package_sha256,
    }
    if args.phase == "default":
        checks["document_default_missing_statement"] = (
            statement_http["status"] == 404 and not has_statement_link and STATEMENT not in consumer_tree
        )
    else:
        checks["consumer_acquired_correct_statement"] = (
            acquired_statement is not None and has_statement_link
            and acquired_statement["statement_sha256"] == original["statement_sha256"] ==
            consumer_tree[STATEMENT]["sha256"]
            and acquired_statement["artifact_sha256"] == package_sha256
        )
    print(json.dumps({"observations": observations, "checks": checks}, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
