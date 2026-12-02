# package: the Android, toolchain and third-party helpers with tools the gate already pins

`package/install GATE` puts all of this into a tree of c-rigor-gate at 64b6e93: the new files of `files/`, the changes of `patches/*.patch`, and the
removal of the Python files that `removed.txt` names. It works on a checkout and on a plain copy, and it changes nothing unless everything fits.

| Python (lines) | Replaced by | With |
|---|---|---|
| `rules/elf_check.py` (152) | `rules/elf_check.sh` | `llvm-readelf` of the NDK |
| `rules/apk_check.py` (281) | `rules/apk_check.sh` | `zipinfo`, `unzip`, `dexdump`, `zipalign`, `apksigner`, `aapt2`, `elf_check.sh` |
| `rules/apk_pack.py` (46) | `rules/apk_pack.sh` | `unzip` and the JDK's own `jar` |
| `rules/apk_java.py` (107) | `rules/apk_java.sh` | `javac` and `d8`, as before |
| `rules/apk_manifest.py` (240) | `rules/apk_manifest.bzl` | Starlark, without an action. `c_apk` already checked the values; `patches/android.patch` adds the four checks it lacked |
| `rules/apk_lab.py` (300), a test tool | `rules/apk_lab.sh` | the tools above and `keytool` |
| `toolchains/verify_tree.py` (117) | `toolchains/tree_manifest.sh` | `find`, `sha256sum`, `cmp` |
| `toolchains/unzip_members.py` (136) | `toolchains/unpack.sh` | `unzip -W` and `tar` |
| `third_party/extract.py` (90) | `third_party/unpack.sh` | `tar` |
| `gate/rigor_lib/wasm_exports.py` (134) | two commands in `selftest/toolchain.sh` | `llvm-objcopy --remove-section=name`, then `llvm-nm` |

`unzip`, `tar`, `find` and the rest are those of the pinned worker image. `dexdump` is one more member of the pinned build-tools archive. `jar` is a module of the
pinned JDK. Nothing new is downloaded, and none of it runs on the machine that starts a build.

The unit tests of these Python files (1,344 lines) go with them. `package/test` is what must be refused, without a farm; CI runs it with `clang` and
`llvm-readelf`. `selftest/android.sh`, `selftest/toolchain.sh` and `selftest/third_party.sh` test the real tools on the farm.

## What is different
- **An archive is compared with its manifest in the action that unpacks it** (`toolchains/unpack.sh`). `unzip` gives `../x`, `/x` and `a//b` harmless names and
  keeps a link that points anywhere, with exit 0. The comparison refuses such an archive, and no other action ever sees the tree. `tar` trees get the same check.
- So a manifest that does not fit its archive fails the unpacking. The gate `toolchain` then says `toolchain-mismatch` with the step `fetch`, without the name
  of the manifest. A tree that the action cache changed still fails the verifier, with the name and the path.
- The manifests have a new form, which `find` and `sha256sum` write: a line for each directory, link and executable, and the sha256 of each file. I converted the old
  manifests to this form and compared: the same entries, and `dexdump`. `toolchains//:NAME[manifest]` writes one, and `gen_manifests.sh` uses that.
- The bytes of an APK change once, because `jar` writes another time and other attribute bits. The content of every entry of the three example APKs is the same.
- `c_apk` refuses a `package` inside `android`, `java` and the like also when `java_packages` lists others. The Python looked only at the list.

## Why `elf_check.sh` refuses more
`elf_check.py` read the program headers and the table of dynamic symbols, and nothing else of the file. On 1,529 objects (the 28 of its unit tests, the real
`libclub.so`, and 1,500 copies with a few bytes changed) both accept 1,149 and refuse 271. Nothing is accepted that the Python refused. 109 are refused
only now, because `llvm-readelf` finds them broken. No linker writes such a file, and the Android loader reads most of these tables:

| Objects | What is broken | Why it must not be accepted |
|---|---|---|
| 39 | the dynamic section: it or a table it names (strings, symbols, relocations, hash) lies outside the file or a segment, has another entry size, or is not the one of the section headers | the loader takes the symbols from this section. The Python took them from the section headers, so the exports it saw need not be those of the loaded object |
| 4 | the dynamic section names another string table, and the exported name is another one there | the same: what is loaded does not export the entry symbol |
| 30 | the name of an imported symbol lies outside the string table | the loader looks up every import by its name |
| 15 | the tables of symbol versions | the loader reads them for every import |
| 18 | the section headers: a name, an offset or the string table outside the file | the symbol table that is checked is found through them |
| 2 | reserved bits in the attributes of a symbol, which `llvm-readelf` prints in the line of the symbol | the line does not have the form the script reads, so it does not guess |
| 1 | a size for which `llvm-readelf` does not get the memory | a tool that fails is a refusal |

## What else was compared
- `apk_manifest.bzl` writes the same bytes as `apk_manifest.py`: for the three example APKs, and for 19,045 random declarations that both accept. `c_apk`'s own
  checks, run on 130,000 random declarations, accept none that `apk_manifest.py` refuses.
- `llvm-nm` after `llvm-objcopy`, on 834 modules: 10 are accepted that `wasm_exports.py` refuses, all because an exported name is not UTF-8. Such a name is never
  the expected one. 266 synthetic modules without the sections that the export names refer to are refused only now.
