# package: the Android, toolchain and third-party checks, done by tools the gate already pins

A proposal to write these instead of porting six Python files of c-rigor-gate (822 lines). Nothing uses them yet. They belong into the
Buck2 rules of c-rigor-gate, which call the Python today.

| Python | Replaced by |
|---|---|
| `rules/elf_check.py` (152) | `elf_check.sh READELF PAGE LIB OUT EXPORT...`, with `llvm-readelf` of the NDK |
| `rules/apk_check.py` (281) | `apk_check.sh`, with `zipinfo`, `unzip`, `dexdump`, `zipalign`, `apksigner` and `aapt2` |
| `rules/apk_pack.py` (46) | `java -m jdk.jartool/sun.tools.jar.Main --create --no-compress --no-manifest --date=1980-01-01T00:00:02Z --file OUT.apk -C DIR ENTRY ...` |
| `toolchains/verify_tree.py` (117) | `tree_manifest.sh TREE [MANIFEST]`, with `find`, `sha256sum` and `diff` |
| `toolchains/unzip_members.py` (136) | `unzip -q -W -d TREE ARCHIVE MEMBER... < /dev/null`, then `tree_manifest.sh TREE MANIFEST` |
| `third_party/extract.py` (90) | `tar -xf ARCHIVE -C TREE --strip-components=1 --no-same-owner --wildcards --wildcards-match-slash MEMBER...`, `chmod -R a-x+X TREE`, then `tree_manifest.sh` |

`unzip`, `tar`, `find`, `sha256sum` and `diff` are those of the pinned worker image. The Android tools and the JDK are already pinned;
`dexdump` is one more member of the same build-tools archive.

## What to know when using them
- `unzip` accepts member names and links that `unzip_members.py` refuses. It never wrote outside its directory, but the tree has to be
  compared with its manifest **in the same action**, or a strange archive passes.
- A member pattern names `dir/**` for a directory. `*` stays inside one directory (`unzip -W`).
- The manifests of the toolchain trees have to be written again in the new form, and the bytes of an APK change once, because `jar`
  writes other attribute bits than `apk_pack.py`.
- `apk_check.sh` compares the manifest with one that is rendered from the declaration and linked by `aapt2`. `apk_manifest.py` still renders it.

`package/test.sh [CLANG READELF]` runs the cases of `tree_manifest.sh` and `elf_check.sh`.
