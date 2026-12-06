"""Offline subtitle clip exporter for the trial."""
import json
import sys


def crop(request):
    clip_start, clip_end = request["clip"]
    result = []
    for cue in request["cues"]:
        start, end = cue["bounds"]
        left, right = max(start, clip_start), min(end, clip_end)
        if left < right:
            result.append({"bounds": [left - clip_start, right - clip_start], "text": cue["text"]})
    return {"cues": result}


if __name__ == "__main__":
    print(json.dumps(crop(json.load(sys.stdin)), ensure_ascii=False))
