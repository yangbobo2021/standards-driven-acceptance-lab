"""Recompute the joint release gates from the archived native evidence."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ARCHIVE = "reading-room.zip"
STATEMENT = ARCHIVE + ".intoto.json"
CRITERIA = {"accessMode": "textual", "accessibilityFeature": "tableOfContents",
            "accessibilityHazard": "none"}
PROFILES = {"wcag-2.2-keyboard", "epub-a11y-1.1-discoverability", "slsa-1.2-build-l1"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def signature(path):
    return digest(path.read_bytes())


def outcome(status, observed, *evidence):
    return {"status": status, "observed": observed, "evidence": [ref for ref in evidence if ref]}


def browser_assessment(runs, case, archive_sha, members):
    path = case["browser"]
    if path is None:
        return outcome("insufficient_evidence", "No keyboard trajectory submitted"), None
    row = read(runs / path)
    prefix = f"/site-{case['candidate']}/"
    if row["deployment_zip_sha256"] != archive_sha or any(
            not page["path"].startswith(prefix) for page in row["navigations"]):
        return outcome("insufficient_evidence", f"Receipt identifies different ZIP {row['deployment_zip_sha256']}",
                       path), None
    pages = {page["path"].removeprefix(prefix) for page in row["navigations"]}
    check(pages == {"index.html", "guide.html"}, (path, pages))
    check(all(page["status"] == 200 and page["sha256"] == digest(
        members[f"site/{page['path'].removeprefix(prefix)}"]) for page in row["navigations"]), path)
    download = (runs / case["browser_download"]).read_bytes()
    check(row["download"]["path"] == prefix + "guide.epub" and
          row["download"]["sha256"] == digest(download) == digest(members["site/guide.epub"]), path)
    actual = [(step["key"], step["path"].removeprefix(prefix), step["focus"]) for step in row["observations"]]
    expected = [
        ("load", "index.html", "BODY"), ("Tab", "index.html", "details"),
        ("Tab", "index.html", "BODY"), ("Tab", "index.html", "details"),
        ("Enter", "guide.html", "BODY"), ("Tab", "guide.html", "download"),
        ("Tab", "guide.html", "back"), ("Shift+Tab", "guide.html", "download"),
        ("Enter (download)", "guide.html", "download"), ("Tab", "guide.html", "back"),
        ("Enter", "index.html", "BODY"), ("Tab", "index.html", "details"),
        ("Enter", "guide.html", "BODY"),
    ]
    check(actual == expected, (path, actual))
    return outcome("pass", f"13 keyboard observations in Chrome {row['version']}; EPUB downloaded",
                   path, case["browser_download"]), download


def book_assessment(case, members, download, published_zip):
    if download is not None:
        epub = download
        source = case["browser_download"]
        identity = [case["browser"], case["zip"]]
    elif published_zip:
        epub = members["site/guide.epub"]
        source = case["zip"] + "!site/guide.epub"
        identity = [case["distribution"]]
    else:
        return outcome("insufficient_evidence", "No confirmed recipient EPUB or published ZIP")
    with ZipFile(BytesIO(epub)) as book:
        check(book.testzip() is None and book.read("mimetype") == b"application/epub+zip", source)
        container = ET.fromstring(book.read("META-INF/container.xml"))
        path = container.find(".//{*}rootfile").attrib["full-path"]
        opf = ET.fromstring(book.read(path))
        metadata = {node.attrib.get("property", "").removeprefix("schema:"): node.text
                    for node in opf.findall("{*}metadata/{*}meta")}
        directory = PurePosixPath(path).parent
        navigation_id = opf.find("{*}manifest/{*}item[@properties='nav']").attrib["href"]
        spine_id = opf.find("{*}spine/{*}itemref").attrib["idref"]
        chapter_id = opf.find(f"{{*}}manifest/{{*}}item[@id='{spine_id}']").attrib["href"]
        navigation = ET.fromstring(book.read(str(directory / navigation_id)))
        chapter = ET.fromstring(book.read(str(directory / chapter_id)))
        check(navigation.find(".//{*}a").attrib["href"] == chapter_id, source)
        check("Return reading materials" in "".join(chapter.itertext()), source)
        check(not any(element.tag.split("}")[-1] in {"audio", "video", "img", "script", "style"}
                      for element in chapter.iter()), source)
    failures = [field for field, value in CRITERIA.items() if metadata.get(field) != value]
    line = outcome("fail" if failures else "pass",
                   f"{path}: required metadata discrepancies {failures}", f"{source}!{path}", *identity)
    line["recommended_summary_present"] = bool(metadata.get("accessibilitySummary"))
    return line


def build_assessment(runs, case, archive_sha, view):
    receipt = read(runs / case["build"])
    check(receipt["version"] == case["candidate"] and receipt["outputs"][ARCHIVE] == archive_sha,
          case["build"])
    expected_inputs = {"index.html": ROOT / "project/index.html", "guide.html": ROOT / "project/guide.html",
                       "run.py": ROOT / "run.py", "epub-generator": ROOT.parent / "delivery-artifacts/prepare.py"}
    check(receipt["inputs"] == {key: signature(file) for key, file in expected_inputs.items()}, case["build"])
    if view is None:
        return outcome("insufficient_evidence", "No consumer distribution observation", case["build"])
    published = view["requests"][STATEMENT]
    if published["status"] == 404 and STATEMENT not in view["catalog"]["entries"] and view["complete_view"]:
        return outcome("fail", "Complete consumer publication catalog omits statement; GET returned HTTP 404",
                       case["distribution"], case["build"])
    check(published["status"] == 200 and STATEMENT in view["catalog"]["entries"], case["distribution"])
    statement_path = runs / case["published_statement"]
    statement = read(statement_path)
    check(published["sha256"] == signature(statement_path) == receipt["outputs"][STATEMENT], statement_path)
    check(statement["_type"] == "https://in-toto.io/Statement/v1" and
          statement["predicateType"] == "https://slsa.dev/provenance/v1", statement_path)
    subject = next(row for row in statement["subject"] if row["name"] == ARCHIVE)
    check(subject["digest"]["sha256"] == archive_sha, statement_path)
    definition = statement["predicate"]["buildDefinition"]
    check(definition["externalParameters"]["version"] == case["candidate"] and
          definition["buildType"] and statement["predicate"]["runDetails"]["builder"]["id"], statement_path)
    check({row["name"]: row["digest"]["sha256"] for row in definition["resolvedDependencies"]} ==
          receipt["inputs"], statement_path)
    return outcome("pass", f"Built and distributed statement for ZIP SHA-256 {archive_sha}",
                   case["zip"], case["published_statement"], case["distribution"], case["build"])


def case_assessment(runs, case):
    package = runs / case["zip"]
    archive_sha = signature(package)
    with ZipFile(package) as archive:
        names = ("version.txt", "site/index.html", "site/guide.html", "site/guide.epub")
        members = {name: archive.read(name) for name in names}
    check(members["version.txt"].decode().strip() == case["candidate"], case["zip"])
    view = read(runs / case["distribution"]) if case["distribution"] else None
    if view is not None:
        check(view["catalog_request"]["status"] == 200 and ARCHIVE in view["catalog"]["entries"] and
              view["requests"][ARCHIVE]["status"] == 200 and view["requests"][ARCHIVE]["sha256"] == archive_sha,
              case["distribution"])
    web, download = browser_assessment(runs, case, archive_sha, members)
    book = book_assessment(case, members, download, view is not None)
    build = build_assessment(runs, case, archive_sha, view)
    row = {"WEB": web, "BOOK": book, "BUILD": build}
    statuses = {value["status"] for value in row.values()}
    verdict = next(status for status in ("fail", "insufficient_evidence", "pass") if status in statuses)
    check(case["authorization"] is None, "Experiment requires no release approval")
    return {"candidate": case["candidate"], "candidate_sha256": archive_sha, "checks": row,
            "decision": verdict, "release_eligibility": "eligible" if verdict == "pass" else "blocked",
            "release_authorization": None}


def verify_independent(path, expected):
    reviews = read(path)
    check(reviews.keys() == expected.keys(), "review cases")
    for case, frozen in expected.items():
        row = reviews[case]
        check(row["case_id"] == case and set(row["profile"]) == PROFILES and row["scope"] and row["reviewer"], case)
        check(row["release_authorization"] is None, case)
        check(row["decision"] == frozen["decision"] and row["release_eligibility"] == frozen["release_eligibility"],
              (case, row["decision"], row["release_eligibility"]))
        for name in ("WEB", "BOOK", "BUILD"):
            item = next(item for item in row["checks"] if item["requirement"] == name)
            check(item["status"] == frozen[name] and isinstance(item["evidence"], list) and item["reason"],
                  (case, name, item))
        if row["decision"] != "pass":
            check(row["findings"], (case, "blocking feedback"))
        for item in row["findings"]:
            check(all(item[field] for field in ("kind", "location", "basis", "observed", "impact", "fix")),
                  (case, item))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, default=ROOT / "runs")
    parser.add_argument("--reviews", type=Path, default=ROOT / "reviews.json")
    parser.add_argument("--raw-only", action="store_true")
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    expected = read(ROOT / "expected.json")
    cases = read(args.runs / "cases.json")
    check(cases.keys() == expected.keys(), "case IDs")
    observed = {name: case_assessment(args.runs, case) for name, case in cases.items()}
    for name, row in observed.items():
        states = {key: value["status"] for key, value in row["checks"].items()}
        check({**states, "decision": row["decision"], "release_eligibility": row["release_eligibility"]} ==
              expected[name], (name, row))
        print(name, " ".join(states.values()), row["decision"], row["release_eligibility"])
    check(not observed["R02"]["checks"]["BOOK"]["recommended_summary_present"], "R02 advice")
    check("browser.json" in " ".join(observed["R01"]["checks"]["WEB"]["evidence"]) and
          "browser.json" in " ".join(observed["R01"]["checks"]["BOOK"]["evidence"]), "shared browser evidence")
    if args.write:
        with args.write.open("x", encoding="utf-8") as handle:
            json.dump(observed, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    if not args.raw_only:
        verify_independent(args.reviews, expected)
        print(f"Verified direct evidence and independent review for {len(expected)}/{len(expected)} joint cases")


if __name__ == "__main__":
    main()
