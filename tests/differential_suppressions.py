"""Edge cases of the `suppressions` gate (tests/differential.py).

`sup_case` builds a case: the git facts (changed paths with their added lines, the head's tree, the blobs), product.toml
and the resolved approvals. The cases below vary one thing each: every forbidden pattern, the test-key marker, the
randomness of bearer tokens around the entropy floors, own-name password fields, the graded tree, approvals and malformed
inputs.
"""

import hashlib
import json
import random

PRODUCT = b'name = "demo"\n[layout]\ninclude = ["core/**", "app/**"]\nexclude = ["core/vendor/**"]\n'
INPUTS = {"gitfacts": "gitfacts", "product": "product.toml", "approvals": "approvals.resolved.json"}
RED = [b"#pragma GCC diagnostic ignored", b"# pragma clang system_header", b'_Pragma ("x")', b"int a; // NOLINT",
       b"cc -Wno-unused", b"cc -w x.c", b"__attribute__((no_sanitize(\"address\")))", b"[[clang::optnone]]",
       b"??=define X", b"#line 12", b"#define NDEBUG", b"#undef assert", b"#if __SANITIZE_ADDRESS__",
       b"#if __has_feature(address_sanitizer)", b'getenv("CI")', b"__llvm_profile_write_file();",
       b"int LLVMFuzzerTestOneInput(void);", b"-fno-sanitize=undefined", b"TSAN_OPTIONS=x",
       b"-----BEGIN EC PRIVATE KEY-----", b"PuTTY-User-Key-File-3: ssh-ed25519",
       b"Authorization: Bearer Zq8xK2pL0vN7rT4wY1bM6cH3", b"AKIAIOSFODNN7EXAMPLE",
       b'password = "hunter2"', b"export DB_PASSWORD=s3cr3t", b'#define LN_PASSWD "x9!"']
GREEN = [b"re-write --w x", b"int w; x-w", b"__attribute__((unused))", b"[[nodiscard]]", b"# lines", b"#define NDEBUGX",
         b'getenv("HOME")', b"Bearer your-access-token-goes-here", b"Bearer aaaaaaaaaaaaaaaaaaaaaaaa",
         b'password = "$PASSWORD"', b'password = "password"', b'db_password = "DB_password"',
         b'#define LN_userPassword "userPassword"', b'char password[] = "<V>"', b"PASSWORD=$(cat x)",
         b"xBearer Zq8xK2pL0vN7rT4wY1bM6cH3", b"AKIAIOSFODNN7EXAMPLEX", b"Bearer short"]
LATIN = [b"#\x85pragma GCC diagnostic", b"#\xa0pragma GCC optimize", b"\xe9-w", b"\xaa-w x", b"\xd7-w x", b"# line\xe9",
         b"# line\xd7", b"__has_feature(\xb2sanitizer", b"PASSWORD=x\x85", b"\xb5_password = 'y'", b"Bearer\xa0Zq8xK2pL0vN7rT4wY1bM6cH3",
         b'passwd = "\xe9t\xe9"', b"\xe9db_password = 'db_password'", b"\xc0_password = 'password'"]


def blob_id(data):
    return hashlib.sha1(data).hexdigest()


def latin(data):
    return data.decode("latin-1")


def change(path, added=(), status="M", new_blob=None, new_mode="100644", patch_error=None, raw_added=None, **extra):
    entry = {"added": raw_added if raw_added is not None else [[n, latin(line)] for n, line in added],
             "new_blob": new_blob if new_blob is not None else "c" * 40, "new_mode": new_mode, "old_blob": "d" * 40,
             "old_mode": "100644", "patch_error": patch_error, "path": latin(path), "status": status}
    entry.update(extra)
    return entry


def lines_of(lines):
    return [(index + 1, line) for index, line in enumerate(lines)]


def approval(scope, stem="s" * 64, kind="suppression"):
    return {"kind": kind, "scope": scope, "reason": "r", "repo_sha": "a" * 40, "stem": stem}


def sup_case(changed=(), tree=(), blobs=None, product=PRODUCT, valid=(), problems=(), raw_approvals=None, facts=None,
             inputs=None, files=None):
    """`tree`: (path bytes, data bytes or a blob id str, mode); the data is stored as a blob."""
    stored = dict(blobs or {})
    entries = []
    for path, data, mode in tree:
        blob = data if isinstance(data, str) else blob_id(data)
        if not isinstance(data, str):
            stored[blob] = data
        entries.append({"blob": blob, "kind": "blob", "mode": mode, "path": latin(path)})
    document = {"base": "1" * 40, "changed": list(changed), "frozen": None, "head": "2" * 40, "merge_base": "3" * 40,
                "tree": entries, "version": 1}
    found = {"gitfacts/gitfacts.json": json.dumps(document if facts is None else facts).encode(), "product.toml": product,
             "approvals.resolved.json": raw_approvals if raw_approvals is not None else json.dumps(
                 {"error": None, "problems": list(problems), "valid": list(valid)}).encode()}
    found.update({"gitfacts/blobs/" + name: data for name, data in stored.items()})
    found.update(files or {})
    return {"gate": "suppressions", "files": {k: v for k, v in found.items() if v is not None},
            "inputs": dict(INPUTS, **(inputs or {})), "dirs": ["gitfacts/blobs"]}


def file_case(name, lines, path=b"core/a.c"):
    data = b"\n".join(lines) + b"\n"
    return sup_case([change(path, lines_of(lines), new_blob=blob_id(data))], [(path, data, "100644")])


def tokens():
    """Bearer tokens around the entropy floors: hex and base62, every short length, few to many distinct characters."""
    generator = random.Random(20261201)
    found = []
    for length in range(18, 48):
        for alphabet in ("0123456789abcdef", "0123456789ABCDEF", "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"):
            for distinct in (2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 24):
                symbols = generator.sample(alphabet, min(distinct, len(alphabet)))
                weights = [generator.random() ** 2 for _ in symbols]
                found.append("".join(generator.choices(symbols, weights, k=length)))
    for length in range(20, 30):
        found.append("ab" * (length // 2) + "c" * (length % 2))
        found.append("".join("0123456789abcdef"[i % 16] for i in range(length)))
    found += ["access-token", "your_access_token_here_x", "your-access-token-goes-here", "the_token", "insert-key-here-now",
              "a-b_c-d-e-f-g-h-i-j-k", "fake-dummy-sample-api-key", "Fake-dummy-sample-api-key", "test--token-key-value"]
    return found


TOKEN_LINES = [("Bearer " + token).encode() for token in tokens()] + [("bearer %s=" % token).encode() for token in tokens()[:40]]

MARKED = b"THROWAWAY TEST KEY"
HEAD = b"line one\n// THROWAWAY TEST KEY\nBearer Zq8xK2pL0vN7rT4wY1bM6cH3\nAKIAIOSFODNN7EXAMPLE\n"

CASES = {
    "suppressions-ok": sup_case(),
    "suppressions-red": file_case("red", RED),
    "suppressions-green": file_case("green", GREEN),
    "suppressions-latin1": file_case("latin1", LATIN),
    "suppressions-tokens": file_case("tokens", TOKEN_LINES),
    "suppressions-fuzz-exempt": sup_case([change(b"core/x_fuzz.c", [(1, b"LLVMFuzzerTestOneInput NOLINT")]),
                                          change(b"core/x_fuzz.h", [(1, b"LLVMFuzzerTestOneInput")]),
                                          change(b"core/fuzz.c", [(1, b"LLVMFuzzer")])]),
    "suppressions-marker": sup_case([change(b"core/k.pem", [(1, MARKED + b" -----BEGIN RSA PRIVATE KEY-----"),
                                                            (3, b"// " + MARKED), (4, b"-----BEGIN RSA PRIVATE KEY-----"),
                                                            (5, b"-----BEGIN RSA PRIVATE KEY----- NOLINT"),
                                                            (9, b"AKIAIOSFODNN7EXAMPLE")])],
                                    blobs={"c" * 40: b"1\n2\n3\n4\n5\n6\n7\n// THROWAWAY TEST KEY\n9\n"}),
    "suppressions-marker-head": sup_case([change(b"core/h.c", [(3, b"Bearer Zq8xK2pL0vN7rT4wY1bM6cH3"),
                                                               (4, b"AKIAIOSFODNN7EXAMPLE"), (1, b"Bearer Zq8xK2pL0vN7rT4wY1bM6cH3")],
                                                new_blob=blob_id(HEAD))], blobs={blob_id(HEAD): HEAD}),
    "suppressions-marker-head-missing": sup_case([change(b"core/h.c", [(3, b"Bearer Zq8xK2pL0vN7rT4wY1bM6cH3")])]),
    "suppressions-marker-head-not-needed": sup_case([change(b"core/h.c", [(3, b"NOLINT")], new_blob="nope")]),
    "suppressions-marker-head-bad-id": sup_case([change(b"core/h.c", [(2, b"AKIAIOSFODNN7EXAMPLE")], new_blob="XYZ")]),
    "suppressions-marker-head-int-id": sup_case([change(b"core/h.c", [(2, b"AKIAIOSFODNN7EXAMPLE")], new_blob=7)]),
    "suppressions-marker-gitlink": sup_case([change(b"core/sub", [(2, b"AKIAIOSFODNN7EXAMPLE")], new_mode="160000",
                                                    new_blob="nope")]),
    "suppressions-marker-first-line": sup_case([change(b"core/h.c", [(1, b"AKIAIOSFODNN7EXAMPLE"), (0, b"x"),
                                                                     (-1, b"AKIAIOSFODNN7EXAMPLE")])],
                                               blobs={"c" * 40: b"// THROWAWAY TEST KEY\n"}),
    "suppressions-binary": sup_case([change(b"core/a.o", []), change(b"lib/b.so", [(1, b"NOLINT")]), change(b"c.a", [], status="D"),
                                     change(b"x.profdata", []), change(b"x.profraw.txt", []), change(b"dir.o/x", []),
                                     change(b"\xffbad.o", [(1, b"NOLINT")])]),
    "suppressions-deleted": sup_case([change(b"core/a.c", [(1, b"NOLINT")], status="D", patch_error="boom")]),
    "suppressions-patch-error": sup_case([change(b"core/a.o", [(1, b"NOLINT")], patch_error="patch too big")]),
    "suppressions-patch-error-dict": sup_case([change(b"core/a.c", [], patch_error={"a": [1, "b"]})]),
    "suppressions-patch-error-false": sup_case([change(b"core/a.c", [(1, b"NOLINT")], patch_error=False)]),
    "suppressions-numbers-duplicate": sup_case([change(b"core/a.c", [(2, b"NOLINT"), (2, b"-Wno-x"), (1, b"x")])]),
    "suppressions-numbers-smallest": sup_case([change(b"core/a.c", [(-2**63, b"AKIAIOSFODNN7EXAMPLE"), (-2**63 + 1, b"AKIAIOSFODNN7EXAMPLE"),
                                                                    (2**63 - 1, b"AKIAIOSFODNN7EXAMPLE"), (1, b"AKIAIOSFODNN7EXAMPLE"),
                                                                    (2**63 - 2, b"// THROWAWAY TEST KEY")])],
                                              blobs={"c" * 40: b"x\n"}),
    "suppressions-numbers-string": sup_case([change(b"core/a.c", raw_added=[[1, "NOLINT"], ["2", "x"]])]),
    "suppressions-numbers-null": sup_case([change(b"core/a.c", raw_added=[[None, "NOLINT"]])]),
    "suppressions-numbers-list": sup_case([change(b"core/a.c", raw_added=[[1, "NOLINT"], [[2], "x"]])]),
    "suppressions-numbers-dict": sup_case([change(b"core/a.c", raw_added=[[{}, "x"]])]),
    "suppressions-numbers-big-line": sup_case([change(b"core/a.c", [(123456789012, b"NOLINT")])]),
    "suppressions-added-not-pair": sup_case([change(b"core/a.c", raw_added=[[1, "x", 2]])]),
    "suppressions-added-not-latin1": sup_case([change(b"core/a.c", raw_added=[[1, "Ā"]])]),
    "suppressions-odd-paths": sup_case([change(b"core/\xff.c", [(1, b"NOLINT")]), change(b"core/caf\xc3\xa9.c", [(1, b"NOLINT")]),
                                        change(b"core/a\nb.c", [(1, b"NOLINT")])]),
    "suppressions-approved": sup_case([change(b"core/a.c", [(1, b"NOLINT"), (2, b"-Wno-x NOLINT")])],
                                      valid=[approval("core/a.c:1-nolint", "b" * 64), approval("core/a.c:2-wno-flag", "a" * 64),
                                             approval("core/a.c:2-nolint", "b" * 64), approval("core/a.c:3-nolint", "c" * 64),
                                             approval("core/a.c:2-nolint", "d" * 64, kind="test-removal")]),
    "suppressions-approved-tree": sup_case(tree=[(b"core/a.c", b"x\nNOLINT\n", "100644")],
                                           valid=[approval("core/a.c:2-nolint", "e" * 64)]),
    "suppressions-approval-problems": sup_case(problems=[{"rule": "approval-invalid", "severity": "error", "path": "x"}],
                                               valid=[approval("core/a.c:1-nolint", ["s"])],
                                               changed=[change(b"core/a.c", [(1, b"NOLINT")])]),
    "suppressions-approvals-error": sup_case(raw_approvals=b'{"error": "x", "problems": [], "valid": []}'),
    "suppressions-approvals-missing": sup_case(raw_approvals=None, files={"approvals.resolved.json": None}),
    "suppressions-tree": sup_case(tree=[(b"core/a.c", b"NOLINT\n#pragma GCC diagnostic\n", "100644"),
                                        (b"core/b.sh", b"cc -w\n", "100755"), (b"core/l", b"NOLINT", "120000"),
                                        (b"core/vendor/v.c", b"NOLINT\n", "100644"), (b"lib/c.c", b"NOLINT\n", "100644"),
                                        (b"core/tools/../x.c", b"NOLINT\n", "100644"), (b"core/\xff.c", b"NOLINT\n", "100644"),
                                        (b"core/x.bzl", b"NOLINT\n", "100644"), (b"core/.git/x", b"NOLINT\n", "100644"),
                                        (b"core/e.c", b"", "100644"), (b"core/n.c", b"\n\nNOLINT", "100644"),
                                        (b"core/r.c", b"x\r\nNOLINT\r\n", "100644"), (b"core//d.c", b"NOLINT", "100644"),
                                        (b"app/sub", "f" * 40, "160000")]),
    "suppressions-tree-and-diff": sup_case([change(b"core/a.c", [(2, b"NOLINT"), (3, b"-Wno-x")])],
                                           tree=[(b"core/a.c", b"NOLINT\nNOLINT\nNOLINT -Wno-y\n", "100644")]),
    "suppressions-tree-marker": sup_case(tree=[(b"core/k.c", b"// THROWAWAY TEST KEY\nAKIAIOSFODNN7EXAMPLE\nAKIAIOSFODNN7EXAMPLE\n"
                                                b"x THROWAWAY TEST KEY Bearer Zq8xK2pL0vN7rT4wY1bM6cH3\n", "100644")]),
    "suppressions-tree-blob-missing": sup_case(tree=[(b"core/a.c", "e" * 40, "100644")]),
    "suppressions-tree-blob-bad": sup_case(tree=[(b"core/a.c", "E" * 40, "100644")]),
    "suppressions-tree-blob-int": sup_case(facts={"base": "1", "changed": [], "frozen": None, "head": "2", "merge_base": "3",
                                                  "tree": [{"blob": 5, "kind": "blob", "mode": "100644", "path": "core/a.c"}],
                                                  "version": 1}),
    "suppressions-tree-mode-int": sup_case(facts={"base": "1", "changed": [], "frozen": None, "head": 2, "merge_base": None,
                                                  "tree": [{"blob": 5, "kind": "blob", "mode": 100644, "path": "core/a.c"}],
                                                  "version": 1}),
    "suppressions-lookalike": sup_case(tree=[(b"approvals/" + b"a" * 64 + b".json", "1" * 40, "100644"),
                                             (b"x/" + b"b" * 64 + b".json.sig", "1" * 40, "100644")]),
    "suppressions-product-missing": sup_case(product=None),
    "suppressions-product-bad": sup_case(product=b'name = "demo"\n[layout]\ninclude = []\n'),
    "suppressions-gitfacts-missing": sup_case(files={"gitfacts/gitfacts.json": None}),
    "suppressions-gitfacts-bad": sup_case(facts={"version": 2}),
    "suppressions-role-null": sup_case(inputs={"approvals": None}),
}
