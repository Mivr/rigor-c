#!/usr/bin/env python3
"""Write src/pyname_table.c: the Unicode names of U+0000-U+00FF that a `\\N{...}` escape of a BUCK file may use.

    python3 -I tools/py_names.py > src/pyname_table.c

Run it with the CPython of the gate (3.12, Unicode 15.0.0). Hangul syllables and CJK unified ideographs are named by
rule in src/pyname.c; any other name is outside what rigor-c can decide (an internal error, never a guess).
"""

import sys
import unicodedata


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("py_names.py: run it with CPython 3.12, the gate's Python")
    names = sorted((unicodedata.name(chr(code)), code) for code in range(256) if unicodedata.name(chr(code), None))
    out = sys.stdout
    out.write('#include "pyname.h"\n\n#include <stddef.h>\n\n')
    out.write("static const struct py_named_character named_characters[] = {\n")
    for name, code in names:
        out.write('    {"%s", 0x%X},\n' % (name, code))
    out.write("};\n\n")
    out.write("const struct py_named_character *py_named_characters(size_t *count)\n{\n")
    out.write("    *count = sizeof named_characters / sizeof named_characters[0];\n    return named_characters;\n}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
