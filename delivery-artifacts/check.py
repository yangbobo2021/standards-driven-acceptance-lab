"""Recompute the scoped requirements from the actual delivered artifacts."""

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
REQUIRED_EPUB = {"accessMode": "textual", "accessibilityFeature": "tableOfContents",
                 "accessibilityHazard": "none"}
LOCATORS = {
    "sample-01": ("conformance", "声明"),
    "sample-02": ("opf", "accessmode"),
    "sample-04": ("2.0", "version"),
    "sample-06": ("digest", "sha256", "摘要"),
    "sample-08": ("provenance", "intoto", "来源"),
    "sample-09": ("accessibilityhazard",),
    "sample-10": ("provenance", "intoto", "来源"),
    "sample-11": (".epub", "成品"),
    "sample-12": ("conformance", "声明"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def missing(view, artifact):
    disposition = "fail" if view["complete"] else "insufficient_evidence"
    return disposition, {"missing": artifact, "observed_complete_delivery": view["complete"]}


def dicom(root, view):
    statement = root / "conformance-statement.html"
    if not statement.is_file():
        return missing(view, statement.name)
    product = read(root / "product.json")
    document = ET.parse(statement)
    cover = document.find(".//{*}header[@id='cover']")
    body = document.find(".//{*}section[@id='services']")
    declared_activity = body is not None and "C-ECHO" in "".join(body.itertext())
    commercial_name = cover.findtext("{*}p[@id='product']")
    version = cover.findtext("{*}p[@id='version']")
    document_date = date.fromisoformat(cover.find("{*}time").attrib["datetime"])
    matched = (commercial_name, version) == (product["commercial_name"], product["version"])
    return ("pass" if matched and declared_activity else "fail"), {
        "cover_version": version, "release_version": product["version"], "cover_date": str(document_date),
        "product": commercial_name, "has_verification_service_description": declared_activity,
    }


def epub(root, view):
    artifact = root / "guide.epub"
    if not artifact.is_file():
        return missing(view, artifact.name)
    with ZipFile(artifact) as book:
        require(book.testzip() is None and book.read("mimetype") == b"application/epub+zip", artifact)
        container = ET.fromstring(book.read("META-INF/container.xml"))
        opf_path = container.find(".//{*}rootfile").attrib["full-path"]
        opf = ET.fromstring(book.read(opf_path))
        metadata = {node.attrib.get("property"): node.text for node in opf.findall("{*}metadata/{*}meta")}
        fields = {field: metadata.get(f"schema:{field}") for field in REQUIRED_EPUB}
        package_dir = PurePosixPath(opf_path).parent
        spine = opf.find("{*}spine/{*}itemref").attrib["idref"]
        contents = opf.find(f"{{*}}manifest/{{*}}item[@id='{spine}']").attrib["href"]
        nav = opf.find("{*}manifest/{*}item[@properties='nav']").attrib["href"]
        page = ET.fromstring(book.read(str(package_dir / contents)))
        navigation = ET.fromstring(book.read(str(package_dir / nav)))
        require(navigation.find(".//{*}a").attrib["href"] == contents, artifact)
        require(all(element.tag.split("}")[-1] not in {"img", "audio", "video", "script", "style"}
                    for element in page.iter()), artifact)
        require("Return reading materials" in "".join(page.itertext()), artifact)
        links = opf.findall("{*}metadata/{*}link")
        if links:
            external = json.loads(book.read(str(package_dir / links[0].attrib["href"])))
            require(all(external[key] == value for key, value in REQUIRED_EPUB.items()), artifact)
    return ("pass" if fields == REQUIRED_EPUB else "fail"), {
        "package_document": opf_path, "internal_fields": fields, "linked_record": bool(links),
    }


def slsa(root, view):
    sidecar = root / "converter.zip.intoto.json"
    if not sidecar.is_file():
        return missing(view, sidecar.name)
    product = root / "converter.zip"
    actual = hashlib.sha256(product.read_bytes()).hexdigest()
    statement = read(sidecar)
    require(statement["_type"] == "https://in-toto.io/Statement/v1", sidecar)
    require(statement["predicateType"] == "https://slsa.dev/provenance/v1", sidecar)
    subject = next(item for item in statement["subject"] if item["name"] == product.name)
    declared = subject["digest"]["sha256"]
    return ("pass" if actual == declared else "fail"), {"actual_sha256": actual, "subject_sha256": declared}


def inspect(samples):
    checks = {"dicom": dicom, "epub": epub, "slsa": slsa}
    results = {}
    for packet in sorted(samples.iterdir()):
        specification = read(packet / "case.json")
        require(specification["case_id"] == packet.name, packet)
        view = read(packet / "delivery-view.json")
        consumer = packet / "consumer"
        require(view["entries"] == sorted(item.name for item in consumer.iterdir()), packet)
        disposition, observation = checks[specification["profile"].split("-")[0]](consumer, view)
        results[packet.name] = {"decision": disposition, "observation": observation}
    return results


def verify_reviews(adjudicated, expected, samples):
    require(adjudicated.keys() == expected.keys(), "blind review case IDs")
    for case_id, verdict in expected.items():
        review = adjudicated[case_id]
        case = read(samples / case_id / "case.json")
        require(review["case_id"] == case_id and review["profile"] == case["profile"], case_id)
        require(review["decision"] == verdict, (case_id, review["decision"], verdict))
        require(review["checks"] and review["scope"] and review["reviewer"], case_id)
        require(review.get("release_authorization") is None, case_id)
        if verdict == "pass":
            require(not review["findings"], case_id)
            continue
        relevant = [finding for finding in review["findings"] if finding["kind"] == verdict]
        require(relevant, (case_id, "explicit blocking finding"))
        for finding in relevant:
            require(all(finding[field] for field in ("location", "basis", "observed", "impact", "fix")),
                    (case_id, finding))
        location = " ".join(f"{finding['location']} {finding['observed']}" for finding in relevant).lower()
        require(any(term in location for term in LOCATORS[case_id]), (case_id, location))
    print(f"Independent review and rejection feedback matched: {len(expected)}/{len(expected)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial-reviews", type=Path, default=ROOT / "reviews-initial.json")
    parser.add_argument("--follow-up-reviews", type=Path, default=ROOT / "reviews-follow-up.json")
    parser.add_argument("--raw-only", action="store_true")
    args = parser.parse_args()
    archive = ROOT / "runs"
    expected = read(ROOT / "expected.json")
    results = inspect(archive)
    require({case: value["decision"] for case, value in results.items()} == expected, results)
    with tempfile.TemporaryDirectory() as directory:
        scratch = Path(directory)
        subprocess.run([sys.executable, "-B", str(ROOT / "prepare.py"), str(scratch)], check=True)
        require(inspect(scratch) == results, "recreated decisions and observations")
        original = {path.relative_to(archive): path.read_bytes() for path in archive.rglob("*") if path.is_file()}
        rebuilt = {path.relative_to(scratch): path.read_bytes() for path in scratch.rglob("*") if path.is_file()}
        require(original == rebuilt, "original and reconstructed bytes")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not args.raw_only:
        initial = read(args.initial_reviews)
        follow_up = read(args.follow_up_reviews)
        require(set(follow_up) == {"sample-02", "sample-04", "sample-07"}, "follow-up cases")
        require(initial["sample-07"]["decision"] == "fail" and initial["sample-07"]["findings"],
                "original cover-only finding")
        require(sum(initial[key]["decision"] == verdict for key, verdict in expected.items()) == 11,
                "original blind-review score")
        verify_reviews({**initial, **follow_up}, expected, archive)


if __name__ == "__main__":
    main()
