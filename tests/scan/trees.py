"""Cases of `structure_scan unit` and `combine` around a syntax tree given as JSON, without a compiler."""

import json
import os

OUT = "buck-out/v2/gen/root/0123456789abcdef/p/__s__/unit.json"
PLACE = {"file": "p/a.c", "offset": 0}
RANGE = {"begin": PLACE, "end": PLACE}


def unit_case(tree, source, include_text, files, options=()):
    """A case that reduces `tree` (an object, or the bytes of the dump) with `files` on disk."""
    dump = tree if isinstance(tree, bytes) else json.dumps(tree).encode("utf-8", "surrogatepass")
    files = dict(files, **{"dump.json": dump, "includes.txt": include_text.encode("utf-8", "surrogateescape")})
    argv = ["unit", "--label", "//t:t", "--src", source, "--out", OUT, "--ast", "dump.json", "--include-list", "includes.txt",
            "--cscan", "{CSCAN}"] + list(options)
    if "--product-cell" not in argv:
        argv += ["--product-cell", "root", "--product-root", "."]
    return {"tool": "structure_scan", "argv": argv, "files": files, "executables": [],
            "directories": [os.path.dirname(OUT)]}


def declared_case(paths, files, options=()):
    """A case that joins one unit and checks the text of the declared files."""
    argv = ["combine", "--label", "//t:t", "--kind", "c_library", "--out", OUT, "--cscan", "{CSCAN}", "--gate-cell", "gate"]
    argv += list(options) or ["--product-cell", "root", "--product-root", "."]
    argv += [word for path in paths for word in ("--declared", path)]
    return {"tool": "structure_scan", "argv": argv + ["none.json"], "files": dict(files, **{"none.json": b'{"src":"p/a.c"}'}),
            "executables": [], "directories": [os.path.dirname(OUT)]}


def typed(kind, text, **more):
    return dict({"kind": kind, "type": {"qualType": text}, "range": RANGE}, **more)


def type_tree(declarations, texts):
    """A tree whose facts show how the scanner reads each type text: as a function, as a pointer to one, by value."""
    statements = []
    for text in texts:
        statements.append(typed("CallExpr", "int", inner=[typed("MemberExpr", text)]))
        statements.append(typed("CStyleCastExpr", text, castKind="BitCast", inner=[typed("DeclRefExpr", "int *")]))
        statements.append(typed("CStyleCastExpr", "int", castKind="IntegralCast", inner=[typed("DeclRefExpr", text)]))
        statements.append(typed("DeclRefExpr", "int", referencedDecl=typed("FunctionDecl", text, id="0x9", name="named")))
        statements.append({"kind": "RecordDecl", "tagUsed": "union", "completeDefinition": True, "range": RANGE,
                           "inner": [typed("FieldDecl", text), typed("FieldDecl", "int")]})
    body = {"kind": "CompoundStmt", "range": RANGE, "inner": statements}
    function = typed("FunctionDecl", "void (void)", id="0x1", name="all_types", loc=PLACE, inner=[body])
    return {"kind": "TranslationUnitDecl", "inner": list(declarations) + [function]}
