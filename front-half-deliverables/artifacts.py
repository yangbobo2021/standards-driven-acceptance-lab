"""Build the new project artifacts and inspect the consumer-visible bytes."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZipInfo


EPUB = "canal-handbook.epub"
OPF = "BOOK/contents.opf"
PACKAGE = "river-index.zip"
STATEMENT = PACKAGE + ".intoto.json"
FIELDS = ("accessMode", "accessibilityFeature", "accessibilityHazard")
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PREDICATE_TYPE = "https://slsa.dev/provenance/v1"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build_epub(source, channel, omit):
    title, body = (escape(source["input"][field]) for field in ("title", "body"))
    catalog = dict(zip(FIELDS, ("textual", "tableOfContents", "none")))
    meta = "".join(f'<meta property="schema:{key}">{value}</meta>' for key, value in catalog.items() if key != omit)
    with ZipFile(channel / EPUB, "w") as book:
        book.writestr(ZipInfo("mimetype"), "application/epub+zip")
        book.writestr(ZipInfo("META-INF/container.xml"),
                      f'<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                      f'<rootfile full-path="{OPF}" media-type="application/oebps-package+xml"/></rootfiles></container>')
        book.writestr(ZipInfo(OPF),
                      '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pubid">'
                      '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                      f'<dc:identifier id="pubid">urn:lab:canal-handbook</dc:identifier><dc:title>{title}</dc:title>'
                      '<dc:language>en</dc:language><meta property="dcterms:modified">2026-12-06T00:00:00Z</meta>'
                      f'{meta}<link href="catalog.json" rel="record" media-type="application/json"/></metadata>'
                      '<manifest><item id="chapter" href="chapter.xhtml" media-type="application/xhtml+xml"/>'
                      '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest>'
                      '<spine><itemref idref="chapter"/></spine></package>')
        book.writestr(ZipInfo("BOOK/chapter.xhtml"),
                      f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{title}</title></head>'
                      f'<body><h1>{title}</h1><p>{body}</p></body></html>')
        book.writestr(ZipInfo("BOOK/nav.xhtml"),
                      '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
                      f'<head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">'
                      f'{title}</a></li></ol></nav></body></html>')
        book.writestr(ZipInfo("BOOK/catalog.json"), json.dumps(catalog, sort_keys=True))


def build_release(source_path, out):
    source = read(source_path)["build"]
    out.mkdir()
    with ZipFile(out / PACKAGE, "w") as package:
        package.writestr(ZipInfo("stations.json"), json.dumps(source["input"], sort_keys=True))
    statement = {
        "_type": STATEMENT_TYPE, "predicateType": PREDICATE_TYPE,
        "subject": [{"name": PACKAGE, "digest": {"sha256": digest(out / PACKAGE)}}],
        "predicate": {"buildDefinition": {"buildType": source["build_type"], "externalParameters": source["input"],
                                         "internalParameters": {}, "resolvedDependencies": []},
                      "runDetails": {"builder": {"id": source["builder"]}, "metadata": {"invocationId": out.name}}},
    }
    write(out / STATEMENT, statement)
    write(out / "receipt.json", {"invocation": out.name, "input_sha256": digest(source_path),
                                 "outputs": {path: digest(out / path) for path in (PACKAGE, STATEMENT)}})


def produce(project, work, omit):
    channel = work / "consumer"
    channel.mkdir(parents=True)
    if project["project"] == "canal-handbook":
        build_epub(project, channel, "accessibilityHazard" if omit else None)
        return
    source_path = work / "build-input.json"
    write(source_path, project)
    for invocation in ("build", "rebuild"):
        subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), str(source_path), str(work / invocation)],
                       check=True, timeout=12)
    shipped = (PACKAGE,) if omit else (PACKAGE, STATEMENT)
    for name in shipped:
        shutil.copyfile(work / "build" / name, channel / name)


def audit_epub(project, work):
    artifact = work / "consumer" / EPUB
    with ZipFile(artifact) as book:
        assert book.testzip() is None and book.read("mimetype") == b"application/epub+zip"
        opf_path = ET.fromstring(book.read("META-INF/container.xml")).find(".//{*}rootfile").attrib["full-path"]
        opf = ET.fromstring(book.read(opf_path))
        metadata = opf.find("{*}metadata")
        fields = {name: [row.text for row in metadata.findall("{*}meta")
                         if row.get("property") == f"schema:{name}"] for name in FIELDS}
        directory = PurePosixPath(opf_path).parent
        chapter_id = opf.find("{*}spine/{*}itemref").get("idref")
        chapter = opf.find(f"{{*}}manifest/{{*}}item[@id='{chapter_id}']").get("href")
        nav = opf.find("{*}manifest/{*}item[@properties='nav']").get("href")
        body = ET.fromstring(book.read(str(directory / chapter)))
        toc = ET.fromstring(book.read(str(directory / nav)))
        assert toc.find(".//{*}a").get("href") == chapter
        assert project["input"]["body"] in "".join(body.itertext())
        assert all(node.tag.split("}")[-1] not in {"audio", "video", "img", "svg", "script", "style"} for node in body.iter())
        record = metadata.find("{*}link").get("href")
        catalog = json.loads(book.read(str(directory / record)))
        preserved = {name: sha256(book.read(str(directory / name))).hexdigest() for name in (chapter, nav, record)}
    expected = dict(zip(FIELDS, ("textual", "tableOfContents", "none")))
    checks = {name: values == [expected[name]] for name, values in fields.items()}
    findings = [{"check": name, "code": "missing_or_wrong_package_metadata", "location": f"{EPUB}!{opf_path}#metadata/schema:{name}",
                 "repair": {"action": "set_opf_metadata_and_reexport", "property": f"schema:{name}", "value": expected[name]},
                 "reuse": [str(directory / item) if item != record else item for item in preserved]}
                for name, passed in checks.items() if not passed]
    return {"checks": checks, "findings": findings, "package_document": opf_path, "in_package": fields,
            "linked_catalog": catalog, "delivery_sha256": digest(artifact), "reusable_sha256": preserved}


def audit_slsa(project, work):
    build, rebuild, channel = (work / name for name in ("build", "rebuild", "consumer"))
    statement = read(build / STATEMENT)
    receipt, replay = (read(path / "receipt.json") for path in (build, rebuild))
    output_hash = digest(channel / PACKAGE)
    origin_hash = digest(build / STATEMENT)
    predicate = statement["predicate"]
    subject = statement["subject"]
    available = (channel / STATEMENT).is_file()
    fetched = digest(channel / STATEMENT) if available else None
    checks = {
        "builder": predicate["runDetails"]["builder"]["id"] == project["build"]["builder"]
                   and predicate["buildDefinition"]["buildType"] == project["build"]["build_type"],
        "consistent-build": digest(build / PACKAGE) == digest(rebuild / PACKAGE) == output_hash
                            and receipt["input_sha256"] == replay["input_sha256"] == digest(work / "build-input.json"),
        "same-build-subject": statement["_type"] == STATEMENT_TYPE and statement["predicateType"] == PREDICATE_TYPE
                              and subject == [{"name": PACKAGE, "digest": {"sha256": output_hash}}]
                              and receipt["outputs"] == {PACKAGE: output_hash, STATEMENT: origin_hash}
                              and predicate["runDetails"]["metadata"]["invocationId"] == receipt["invocation"] == "build"
                              and predicate["buildDefinition"]["externalParameters"] == project["build"]["input"],
        "consumer-download": available and fetched == origin_hash,
    }
    with ZipFile(channel / PACKAGE) as package:
        assert json.loads(package.read("stations.json")) == project["build"]["input"]
    reuse = [f"build/{name}" for name in (PACKAGE, STATEMENT, "receipt.json")] + [f"consumer/{PACKAGE}"]
    findings = [] if checks["consumer-download"] else [
        {"check": "consumer-download", "code": "consumer_statement_missing_or_wrong",
         "location": f"consumer/{STATEMENT}",
         "repair": {"action": "publish_from_same_build", "source": f"build/{STATEMENT}", "destination": f"consumer/{STATEMENT}"},
         "reuse": reuse}
    ]
    return {"checks": checks, "findings": findings, "delivery_sha256": output_hash, "statement_sha256": fetched,
            "build_statement_sha256": origin_hash, "subject": subject,
            "consumer_view": sorted(path.name for path in channel.iterdir()),
            "reusable_sha256": {name: digest(work / name) for name in reuse}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    build_release(args.source, args.out)
