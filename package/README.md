# package: the Android, toolchain and third-party helpers with tools the gate already pins

`package/install GATE` puts all of this into a tree of c-rigor-gate at 64b6e93: the new files of `files/`, the changes of `patches/*.patch`, and the
removal of the Python files that `removed.txt` names. It works on a checkout and on a plain copy. It changes nothing unless the tree is exactly that of 64b6e93
(files that the gate's `.gitignore` names do not count), so it comes before anything else that changes the gate, and a second run is refused.

| Python (lines) | Replaced by | With |
|---|---|---|
| `rules/elf_check.py` (152) | `rules/elf_check.sh` | `llvm-readelf` and `llvm-nm` of the NDK |
| `rules/apk_check.py` (281) | `rules/apk_check.sh` | `zipinfo`, `unzip`, `dexdump`, `zipalign`, `apksigner`, `aapt2`, `elf_check.sh` |
| `rules/apk_pack.py` (46) | `rules/apk_pack.sh` | `unzip` and the JDK's own `jar` |
| `rules/apk_java.py` (107) | `rules/apk_java.sh` | `javac` and `d8`, as before |
| `rules/apk_manifest.py` (240) | `rules/apk_manifest.bzl` | Starlark, without an action. `c_apk` already checked the values; `patches/android.patch` adds the four checks it lacked |
| `rules/apk_lab.py` (300), a test tool | `rules/apk_lab.sh` | the tools above and `keytool` |
| `toolchains/verify_tree.py` (117) | `toolchains/tree_manifest.sh` | `find`, `sha256sum`, `cmp` |
| `toolchains/unzip_members.py` (136) | `toolchains/unpack.sh` | `unzip -W` and `tar` |
| `third_party/extract.py` (90) | `third_party/unpack.sh` | `tar` |
| `third_party/tls_peer/embed_pki.py` (56) | `third_party/tls_peer/embed_pki.sh` | `sed` and a regular expression of bash |
| `third_party/tls_peer/rename.py` (35) | `third_party/tls_peer/rename.sh` | `llvm-nm` on the library itself. The Python read its facts file |
| `gate/rigor_lib/wasm_exports.py` (134) | two commands in `selftest/toolchain.sh` | `llvm-objcopy --dump-section=EXPORT`, then `cmp` |

`unzip`, `tar`, `find` and the rest are those of the pinned worker image. `dexdump` is one more member of the pinned build-tools archive. `jar` is a module of the
pinned JDK. Nothing new is downloaded, and none of it runs on the machine that starts a build.

The unit tests of these Python files (1,344 lines) go with them. One of them, `gate/tests/test_toolchain_verify.py`, also tested `gate/rigor_lib/toolchain_verify.py`,
which stays until the driver replaces it; those tests are in 64b6e93. `package/test` is what must be refused, without a farm; CI runs it with `clang`, `llvm-readelf`
and `llvm-nm`. `selftest/android.sh`, `selftest/toolchain.sh` and `selftest/third_party.sh` test the real tools on the farm.

## What is different
- **An archive is compared with its manifest in the action that unpacks it** (`toolchains/unpack.sh`). `unzip` gives `../x`, `/x` and `a//b` harmless names and
  keeps a link that points anywhere, with exit 0. The comparison refuses such an archive, and no other action ever sees the tree. `tar` trees get the same check.
- So a manifest that does not fit its archive fails the unpacking. The driver finds that action in Buck2's event log, so the gate `toolchain`
  says what the Python said: `toolchain-mismatch` with the step `verify`, the manifest and the first path. An archive that cannot be unpacked at all is the step `fetch`.
  A tree that the action cache changed still fails the verifier. `gate/rigor --uncached` finds both before it has a driver: exit 2 and no verdict (docs/driver.md).
- The manifests have a new form, which `find` and `sha256sum` write: a line for each directory, link and executable, and the sha256 of each file. I converted the old
  manifests to this form and compared: the same entries, and `dexdump`. `toolchains//:NAME[manifest]` writes one, and `gen_manifests.sh` uses that.
- The bytes of an APK change once, because `jar` writes another time and other attribute bits. The content of every entry of the three example APKs is the same.
- `c_apk` refuses a `package` inside `android`, `java` and the like also when `java_packages` lists others. The Python looked only at the list.
- `apk_check.sh` wants every entry stored, with the right CRC, because `apk_pack.sh` makes no other. The Python looked at the object, and read `classes.dex`.
- `apk_check.sh` does not see two flag bits of a zip entry ("strong encryption" and "patched data") when the entry is stored as it is. Python's `zipfile` gives up on
  them. `unzip`, `zipalign`, `aapt2` and Android do not read them, and the content is checked like any other.

## How the tools could be misled
The text that a tool prints can hold names and strings of the product, so each of these has its test:
- **A name with a space, a tab or a line break** is not another name. The symbol table must have as many lines as its title says, and each must have the form of a
  symbol; the name is the rest of the line. Names in a manifest of a tree may not hold what separates the columns.
- **An object with a section `.interp`** makes `llvm-readelf` print a text of the product in the middle of the segments. It is refused: a library has no interpreter.
- **A text in a dex** can look like a class in the output of `dexdump`. There must be as many classes as the header of the dex says.
- **A zip entry with a second name** (an extra field of Info-ZIP) is listed by `unzip` under that name, and Android does not know it. `zipalign` must find the same
  names as `zipinfo`.
- **`aapt2` warns and exits 0** when a resource is missing. What it says on stderr is compared too.
- **`llvm-nm` takes the names of a wasm module** from its sections `linking` and `name`, so it can show exports that are not there. The bytes of the export section are
  compared.

## Why `elf_check.sh` refuses more
`elf_check.py` read the program headers and the table of dynamic symbols, and nothing else of the file. On 1,529 objects (the 28 of its unit tests, the real
`libclub.so`, and 1,500 copies with a few bytes changed) both accept 1,061 and refuse 362. Nothing is accepted that the Python refused. 106 are refused
only now, because `llvm-readelf` or `llvm-nm` finds them broken. No linker writes such a file, and the Android loader reads most of these tables:

| Objects | What is broken | Why it must not be accepted |
|---|---|---|
| 40 | the dynamic section: it or a table it names (strings, symbols, relocations, hash) lies outside the file or a segment, has another entry size, or is not the one of the section headers | the loader takes the symbols from this section. The Python took them from the section headers, so the exports it saw need not be those of the loaded object |
| 17 | the name of an imported symbol lies outside the string table | the loader looks up every import by its name |
| 15 | the tables of symbol versions | the loader reads them for every import |
| 27 | the section headers: a name, an offset, a type or the string table | the symbol table that is checked is found through them |
| 7 | a symbol with reserved bits in its attributes, or a size of 2^63 bytes or more | its line does not have the form the script reads, so it does not guess |

Three more kinds are refused only now, and none can come out of `c_android_so`: an export with a symbol version (`entry@@V1`), because its version script has no
versions, an object that names an interpreter, and one with so many sections (65,280) or segments (65,535) that the number is not in the file header.

4,500 more objects, with changes in the fields of the headers, the symbols, the names and the dynamic section: none is accepted that the Python refuses.

## What else was compared
- `apk_manifest.bzl` writes the same bytes as `apk_manifest.py`: for the three example APKs, and for 19,045 random declarations that both accept. `c_apk`'s own
  checks, run on 130,000 random declarations, accept none that `apk_manifest.py` refuses.
- The export section of a wasm module, on 6,000 modules (copies of the real one, and synthetic ones with odd names, kinds and custom sections): none is accepted that
  `wasm_exports.py` refuses. A module that exports no memory, or where LLVM finds another section broken, is refused only now.
- 4,400 APKs with changes in the dex, the object, the manifest, the names or the zip structure, with the signature left out: none is accepted that `apk_check.py`
  refuses, except by the two flag bits above.
- 201 hostile archives, zip and tar: nothing is written outside the tree, and no tree is accepted that is not the manifest's. Three zips with a name like `../x` among
  the members that are not asked for give exactly the right tree, and `unzip_members.py` refused the whole archive; its sha256 is pinned.
