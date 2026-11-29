This is a public-safe projection of a **current installed worker file set**, collected on 2026-11-29 07:20:39–07:22:21 +08. It contains 2,945 unique file identities, selected provider package versions and static ELF dependencies. It excludes private usernames, hostnames and product source paths. No binaries or OS package payloads are distributed here.

The identity manifest SHA256 is `bdb0affa7e1b77743f84819409b54f688bca77e5aed8a999e7f9bb85786caff9`.

The following read-only replay checks file bytes, modes and invocation aliases, and optionally queries package metadata. It does not run a compiler, JVM, Verilator, loader, model or package manager installation. Set each input to the actual owner-selected directory. The cached Mill identity here is the originally observed `33634609…` container; the canonical reconstruction used by the clean-build plan is a separate `86acc0b9…` artifact.

```sh
python3 -E -B ./verify_identity.py \
  --manifest ./SYSTEM-TOOL-IDENTITY.json \
  --manifest-sha256 bdb0affa7e1b77743f84819409b54f688bca77e5aed8a999e7f9bb85786caff9 \
  --root SYSTEM=/ \
  --root VERILATOR_ROOT="$VERILATOR_ROOT_INPUT" \
  --root VERILATOR_BIN="$VERILATOR_BIN_DIRECTORY" \
  --root JDK_ROOT="$JAVA_HOME" \
  --root MILL_BIN="$MILL_LAUNCHER_DIRECTORY" \
  --root MILL_CACHE="$EXISTING_MILL_DOWNLOAD_DIRECTORY" \
  --check-packages
```

`--strict-os` additionally compares the recorded kernel/OS tuple. The default excludes the twelve original A/B product/dependency-record files, so source-only users need not acquire historical emulators. To check those original bytes as well, add `--include-products --root PRODUCT_A="$ORIGINAL_A_OUTPUT" --root PRODUCT_B="$ORIGINAL_B_OUTPUT"`.

This verifier checks the defined captured set; it does not detect every possible additional file or environmental input. Different qualified workers need their own tool qualification receipt rather than treating equality to this snapshot as a universal build requirement. `HOLD` means the selected identity differs or is unavailable; it is not proof that a different toolchain cannot build the source.

The host verifier passed eight lightweight positive/rejection controls, including changed bytes, wrong alias with identical bytes, missing paths/root, path traversal and incorrect manifest pin. A full replay of this new verifier on the VM has **not** been executed; the underlying identities are the actual read-only VM collection.

Static `DT_NEEDED` resolution found 142 current loader-cache/RPATH candidates across 144 edges. Two JDK `libjvm.so` edges are associated with the explicitly captured JVM payload as **inferred runtime candidates**, not live loader traces. No running original emu maps were observed. Hash equality now does not establish every system file's original build-time identity, an installable/offline OS image, canonical Linux bootstrap success or native rebuild qualification.
