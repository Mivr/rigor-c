"""Recorded scanner cases on disk: an xz-compressed JSON value, every distinct byte string in it once."""

import base64
import json
import lzma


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
