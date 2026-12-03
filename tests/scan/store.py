"""Recorded scanner cases on disk: an xz-compressed JSON value, every distinct byte string in it once. The recorders write them, and
`case_form.py scans` makes streams of them. Goes with the Python gate."""

import base64
import glob
import json
import lzma
import os
import subprocess
import tempfile

CASES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cases")


class Pool:
    """Byte strings by number: text as it is, anything else in base64."""

    def __init__(self, items=()):
        self.items = list(items)
        self.places = {}

    def put(self, data):
        if data not in self.places:
            self.places[data] = len(self.items)
            try:
                self.items.append(data.decode("utf-8"))
            except UnicodeDecodeError:
                self.items.append([base64.b64encode(data).decode("ascii")])
        return self.places[data]

    def get(self, place):
        item = self.items[place]
        return item.encode("utf-8") if isinstance(item, str) else base64.b64decode(item[0])


def convert(value, change, wanted):
    """`value` with every byte string (or its number) changed, at the places a case holds one."""
    if isinstance(value, dict):
        return {key: convert(item, change, wanted) for key, item in value.items()}
    if isinstance(value, list):
        return [convert(item, change, wanted) for item in value]
    return change(value) if wanted(value) else value


def write(path, cases):
    pool = Pool()
    packed = [convert(case, lambda data: {"#": pool.put(data)}, lambda value: isinstance(value, bytes)) for case in cases]
    text = json.dumps({"cases": packed, "texts": pool.items}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(lzma.compress(text.encode("utf-8"), preset=9 | lzma.PRESET_EXTREME))


def unpack(value, pool):
    if isinstance(value, dict):
        return pool.get(value["#"]) if set(value) == {"#"} else {key: unpack(item, pool) for key, item in value.items()}
    return [unpack(item, pool) for item in value] if isinstance(value, list) else value


def read(path):
    with open(path, "rb") as handle:
        document = json.loads(lzma.decompress(handle.read()))
    pool = Pool(document["texts"])
    return [unpack(case, pool) for case in document["cases"]]


def recorded_inputs(pattern, suffix):
    """The files ending in SUFFIX that the cases of tests/cases/PATTERN.cases find."""
    found = []
    with tempfile.TemporaryDirectory(prefix="inputs-") as scratch:
        for number, stream in enumerate(sorted(glob.glob(os.path.join(CASES, pattern + ".cases")))):
            subprocess.run([os.path.join(CASES, "..", "replay"), "open", stream, os.path.join(scratch, str(number))], check=True)
            for path in sorted(glob.glob(os.path.join(scratch, str(number), "before", "*", "case", "**", "*" + suffix), recursive=True)):
                with open(path, "rb") as handle:
                    found.append(handle.read())
    return found
