"""Offline print-label data producer for the trial."""
import json
import sys


def labels(request):
    return {"labels": [{"barcode_text": row["accession"], "caption": row["caption"]}
                       for row in request["records"]]}


if __name__ == "__main__":
    print(json.dumps(labels(json.load(sys.stdin)), ensure_ascii=False))
