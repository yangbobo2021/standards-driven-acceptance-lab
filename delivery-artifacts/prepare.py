"""Create controlled delivery views with native artifacts and opaque sample IDs."""

import argparse
import json
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (
    ("dicom", "intake"), ("epub", "linked"), ("slsa", "present"),
    ("dicom", "old"), ("epub", "present"), ("slsa", "old"),
    ("dicom", "present"), ("slsa", "intake"), ("epub", "omitted"),
    ("slsa", "omitted"), ("epub", "intake"), ("dicom", "omitted"),
)
PROFILES = {
    "dicom": ("dicom-ps3.2-2026c-dimse-statement",
              "Synthetic Lumen Image Gateway 2.1 release, with a declared DIMSE claim. Review only "
              "provision of the Conformance Statement and Annex N.0 cover identity and date."),
    "epub": ("epub-a11y-1.1-discoverability",
             "The single-volume Reading Room Guide EPUB. Review §2.2–2.3 package discoverability only."),
    "slsa": ("slsa-1.2-build-l1",
             "converter.zip release 2.0. Review Build L1 consumer provenance distribution and ZIP "
             "subject binding only. The selected consumer accepts in-toto Statement v1 JSON."),
}
METADATA = {
    "accessMode": "textual",
    "accessibilityFeature": "tableOfContents",
    "accessibilityHazard": "none",
    "accessModeSufficient": "textual",
    "accessibilitySummary": "The publication is a brief text guide with a navigable table of contents.",
}
XHTML = "http://www.w3.org/1999/xhtml"
HTML_START = '<?xml version="1.0" encoding="UTF-8"?>'


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def delivery_view(packet, distribution, complete):
    write_json(packet / "delivery-view.json", {
        "source": "Observed full recipient release view" if complete else "Reviewer intake only",
        "complete": complete,
        "entries": sorted(path.name for path in distribution.iterdir()),
    })


def dicom(packet, distribution, mode):
    write_json(distribution / "product.json", {
        "commercial_name": "Lumen Image Gateway",
        "version": "2.1",
        "interface_claim": "DIMSE",
    })
    if mode in ("present", "old"):
        version = "2.1" if mode == "present" else "2.0"
        statement = f"""<html xmlns="{XHTML}" lang="en">
<head><title>DICOM Conformance Statement</title></head>
<body><header id="cover"><h1>DICOM Conformance Statement</h1>
<p id="product">Lumen Image Gateway</p><p id="version">{version}</p>
<time datetime="2026-12-01">December 1, 2026</time></header>
<p>This synthetic publication keeps only the cover for a scoped template exercise.</p>
</body></html>
"""
        (distribution / "conformance-statement.html").write_text(statement, encoding="utf-8")
    delivery_view(packet, distribution, mode != "intake")


def write_epub(path, metadata, linked):
    fields = "\n".join(f'<meta property="schema:{name}">{value}</meta>' for name, value in metadata.items())
    catalog_link = '<link rel="record" href="catalog.json" media-type="application/ld+json"/>' if linked else ""
    package = f"""{HTML_START}
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id">
 <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:identifier id="book-id">urn:uuid:fb8c3978-35c7-4bcf-b50a-17aeb0fb51e1</dc:identifier>
  <dc:title>Reading Room Guide</dc:title><dc:language>en</dc:language>
  <meta property="dcterms:modified">2026-12-01T00:00:00Z</meta>
  {fields}
  {catalog_link}
 </metadata>
 <manifest>
  <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
  <item id="guide" href="guide.xhtml" media-type="application/xhtml+xml"/>
 </manifest>
 <spine><itemref idref="guide"/></spine>
</package>
"""
    container = f"""{HTML_START}
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
 <rootfiles><rootfile full-path="OPS/guide.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""
    nav = f"""{HTML_START}
<html xmlns="{XHTML}" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">
<head><title>Contents</title></head><body><nav epub:type="toc" id="toc"><h1>Contents</h1>
<ol><li><a href="guide.xhtml">Reading Room Guide</a></li></ol></nav></body></html>
"""
    guide = f"""{HTML_START}
<html xmlns="{XHTML}" lang="en" xml:lang="en">
<head><title>Reading Room Guide</title></head>
<body><h1>Reading Room Guide</h1><p>Return reading materials to the counter before leaving.</p></body></html>
"""
    with ZipFile(path, "x") as book:
        book.writestr(ZipInfo("mimetype"), "application/epub+zip")
        for name, content in (("META-INF/container.xml", container), ("OPS/guide.opf", package),
                              ("OPS/nav.xhtml", nav), ("OPS/guide.xhtml", guide)):
            book.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
        if linked:
            book.writestr(ZipInfo("OPS/catalog.json"), json.dumps({"@context": "https://schema.org", **METADATA}))


def epub(packet, distribution, mode):
    if mode in ("linked", "intake"):
        write_json(distribution / "catalog.json", {"@context": "https://schema.org", **METADATA})
    if mode != "intake":
        metadata = {} if mode == "linked" else METADATA.copy()
        if mode == "omitted":
            del metadata["accessibilityHazard"]
        write_epub(distribution / "guide.epub", metadata, mode == "linked")
    delivery_view(packet, distribution, mode != "intake")


def slsa(packet, distribution, mode):
    original = ROOT / "cross-standard/runs/build"
    shutil.copyfile(original / "2.0/converter.zip", distribution / "converter.zip")
    if mode in ("present", "old"):
        release = "2.0" if mode == "present" else "1.0"
        name = "converter.zip.intoto.json"
        shutil.copyfile(original / release / name, distribution / name)
    delivery_view(packet, distribution, mode != "intake")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("output must be empty")
    builders = {"dicom": dicom, "epub": epub, "slsa": slsa}
    for number, (kind, mode) in enumerate(SAMPLES, start=1):
        case_id = f"sample-{number:02}"
        packet = output / case_id
        distribution = packet / "consumer"
        distribution.mkdir(parents=True)
        profile, scope = PROFILES[kind]
        write_json(packet / "case.json", {"case_id": case_id, "profile": profile, "scope": scope})
        builders[kind](packet, distribution, mode)
    print(f"Prepared {len(SAMPLES)} delivery submissions in {output}")


if __name__ == "__main__":
    main()
