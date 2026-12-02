"""What Python's ast.parse says of a source, in the form tests/pyparse_test.c prints (shared by the vector writer and
the local fuzzer)."""

import ast
import sys
import warnings

SKIP = (ast.expr_context, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)


def hexed(value):
    return value.encode("utf-8", "surrogatepass").hex() if isinstance(value, str) else value.hex()


def dump(node, lines=True):
    out = [type(node).__name__]
    if isinstance(node, ast.stmt) or (lines and isinstance(node, ast.expr)):
        out.append(node.lineno)
    if isinstance(node, ast.Name):
        out.append(hexed(node.id))
    if isinstance(node, ast.Attribute):
        out.append(hexed(node.attr))
    if isinstance(node, ast.keyword):
        out.append(None if node.arg is None else hexed(node.arg))
    if isinstance(node, ast.Constant):
        kind = type(node.value).__name__
        out.append(kind)
        if kind in ("str", "bytes"):
            out.append(hexed(node.value))
    if isinstance(node, ast.BinOp):
        out.append(type(node.op).__name__)
    children = [child for child in ast.iter_child_nodes(node) if not isinstance(child, SKIP)]
    if isinstance(node, ast.JoinedStr):
        children = [child for child in children if not isinstance(child, ast.Constant)]
    lines = lines and not isinstance(node, ast.JoinedStr)
    out.append([dump(child, lines) for child in children])
    return out


def describe(source):
    """The dump of `source` (bytes), or "error" when the judge's ast.parse would fail."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            tree = ast.parse(source.decode("utf-8"), mode="exec")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return "error"
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(100000)
    try:
        return dump(tree)
    finally:
        sys.setrecursionlimit(limit)
