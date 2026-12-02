"""The fuzz target of the object readers: `cscan` and `tp_facts` on mutated ELF files, read by a real llvm-nm."""

import os

import probe

ELF_HEADER, SECTION = 64, 64
VALUES = [0, 1, 2, 3, 7, 8, 0x7F, 0x80, 0xFF, 0xFFFF, 0x10000, 0x7FFFFFFF, 0xFFFFFFFF, 0x7FFFFFFFFFFFFFFF, 0xFFFFFFFFFFFFFFFF]


def number(data, at, size):
    return int.from_bytes(data[at:at + size], "little")


def sections(data):
    """[(type, offset, size, place of the header)] of the section headers that lie in the file."""
    start, count = number(data, 40, 8), number(data, 60, 2)
    at = [start + index * SECTION for index in range(count) if start + (index + 1) * SECTION <= len(data)]
    return [(number(data, place + 4, 4), number(data, place + 24, 8), number(data, place + 32, 8), place) for place in at]


def regions(data):
    """Where a change matters to a symbol reader: (offset, size, size of one field)."""
    found = [(0, ELF_HEADER, 2)]
    for kind, offset, size, place in sections(data):
        found.append((place, SECTION, 4))
        if kind == 2:
            found += [(offset, size, 4)] * 4
        elif kind == 3:
            found += [(offset, size, 1)] * 3
    return [(offset, size, field) for offset, size, field in found if size >= field and offset + size <= len(data)]


def mutated(source, data):
    data = bytearray(data)
    places = regions(data)
    for _ in range(source.randrange(1, 8)):
        offset, size, field = source.choice(places)
        at = offset + source.randrange(size // field) * field
        if field == 1:
            data[at] = source.choice(b"\x00 \n|\xff\xc3\xa9.$_aU\t\r\x1c" + bytes([source.randrange(256)]))
        else:
            data[at:at + field] = (source.choice(VALUES) & (256 ** field - 1)).to_bytes(field, "little")
    if source.random() < 0.05:
        del data[source.randrange(len(data)):]
    return bytes(data)


class Objects:
    """Mutated object files; SCAN_OBJECTS lists real ones and SCAN_NM is the llvm-nm."""

    def __init__(self, gate):
        self.cscan = probe.load_cscan(gate)
        namespace = {"__name__": "tp_facts"}
        with open(os.path.join(gate, "third_party/tp_facts.py"), encoding="utf-8") as handle:
            exec(compile(handle.read(), "tp_facts.py", "exec"), namespace)   # the frozen gate's own file
        namespace["load_cscan"] = lambda path: self.cscan
        self.library = namespace["main"]
        self.reader = os.environ["SCAN_NM"]
        with open(os.environ["SCAN_OBJECTS"], encoding="utf-8") as handle:
            self.seeds = [open(path.strip(), "rb").read() for path in handle]

    def write(self, source, directory):
        os.makedirs(os.path.join(directory, "buck-out/v2/gen/root/0123456789abcdef/p/__facts__"))
        for index in range(40):
            with open(os.path.join(directory, "%d.o" % index), "wb") as handle:
                handle.write(mutated(source, source.choice(self.seeds)))
        with open(os.path.join(directory, "a.i"), "wb") as handle:
            handle.write(b"")

    def runs(self, indexes):
        out = ["--gate-cell", "gate", "--out", "buck-out/v2/gen/root/0123456789abcdef/p/__facts__/facts.json", "--label", "//p:p", "--nm", self.reader]
        facts = [word for i in indexes for word in ("--unit", "%03d" % i, "a.i", "%d.o" % i)]
        library = [word for i in indexes for word in ("--unit", "%03d" % i, "%d.o" % i)]
        yield "cscan", ["--kind", "c_library", "--product-cell", "root", "--product-root", "."] + out + facts
        yield "tp_facts", ["--cscan", "x"] + out + library

    def python(self, tool, argv):
        return self.cscan.main(argv) if tool == "cscan" else self.library(argv)
