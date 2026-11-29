# 公开 NEMU 源码与实测复核

公开裁剪源码的 CLI 和 Difftest reference 已在原 Linux 验收中各执行 1,213 条用例：828 算术、14 异常、113 策略、240 标准 RVV、18 tval，共 2,426 条。原回执核33460个CSR字段，生产8fbe保持独立身份。[实测签证](../evidence/NEMU-PRUNED-ACTUAL.json)

| 原验收产物 | SHA-256 |
| --- | --- |
| 公开裁剪 CLI | `64f7cfc91725478d847394db46a7474d50688563eacdddb9ff74f62685cd317e` |
| 公开裁剪 reference | `82a3f3945be43cf4ae8f37b0e95a6438bcefbeaee731829df038e8358e84c5c1` |
| 原 A/B 整核生产 reference | `8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191` |

## 既有证明离线复核

`pruned-offline-proof2426` 为212993字节、SHA `c6f92f3482c355836eecde61effed89ec27bef82b96ce8df4163e31eda0032b3`。解包后运行下式仅重放已存raw/oracle，既不生成也不执行新的CLI/ref；没有必要为文档更新重跑已验oracle。[资产索引](../assets/INDEX.json)

```sh
python3 -E -B verify_pruned_proof.py --packet .
```

## 公开 CLI 分角色编译

继承 [取件目录](GET-STARTED.md) 的 `FETCH_WORK` 和 [独立工作根](INDEPENDENT-REVIEWER.md) 的 `NATIVE_WORK`、实际 `TOOLS_QUALIFIED`。`build_reference.py` 只接受ref源码，CLI要用另一份公开tar与独立目录；不在ref工作树改CONFIG_SHARE。

```sh
set -euo pipefail
WORK="$NATIVE_WORK"
PUBLIC_NEMU_PACKET="$FETCH_WORK/offline/public-nemu-source-only"
CLI_SOURCE="$WORK/nemu-cli/NEMU"
CLI_BUILD_LOG="$WORK/nemu-cli-build"
python3 -E -B - "$PUBLIC_NEMU_PACKET" "$TOOLS_QUALIFIED" <<'PY'
import hashlib, json, pathlib, sys
packet = pathlib.Path(sys.argv[1])
assert hashlib.sha256((packet / 'cli-source.tar.gz').read_bytes()).hexdigest() == '1797bdb341f38b234cfbb2e768abb68212b91edde3fe34b99d7c8e97cc697848'
assert (packet / 'cli-MEMBERS.json').is_file()
tools = json.load(open(sys.argv[2], encoding='utf-8'))
assert tools['qualified_for_new_profile'] is True
PY
test ! -e "$CLI_SOURCE" && test ! -e "$CLI_BUILD_LOG"
mkdir -p "$CLI_SOURCE" "$CLI_BUILD_LOG"
tar -xzf "$PUBLIC_NEMU_PACKET/cli-source.tar.gz" -C "$CLI_SOURCE"
python3 -E -B - "$CLI_SOURCE" <<'PY'
import hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
wanted = '45b53d398e10cb2a8828ab303a307763a3d717300e95027465735618d074c41f'
for name in ('.config', 'configs/codex_r3_defconfig'):
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == wanted
assert '\nCONFIG_SHARE=y\n' not in (root / '.config').read_text()
PY
```

上述tar已由固定资产SHA及离线成员核验绑定，保留其4个符号链接。路径保持无空格，输出目录全新；不要复用旧对象目录。编译器、make、ar及GNU time来自同一份真实doctor回执：

```sh
MAKE=$(python3 -E -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["make"]["path"])' "$TOOLS_QUALIFIED")
GCC=$(python3 -E -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["gcc"]["path"])' "$TOOLS_QUALIFIED")
GXX=$(python3 -E -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["gxx"]["path"])' "$TOOLS_QUALIFIED")
AR=$(python3 -E -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["ar"]["path"])' "$TOOLS_QUALIFIED")
GNU_TIME=$(python3 -E -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["time"]["path"])' "$TOOLS_QUALIFIED")
for stage in configure softfloat compile; do
  case "$stage" in
    configure) set -- codex_r3_defconfig ;;
    softfloat) set -- "BUILD_DIR=$CLI_SOURCE/build" resource/softfloat/build/softfloat.a ;;
    compile) set -- "BUILD_DIR=$CLI_SOURCE/build" app ;;
  esac
  if NEMU_HOME="$CLI_SOURCE" "$GNU_TIME" -v -o "$CLI_BUILD_LOG/$stage.time" \
    "$MAKE" -C "$CLI_SOURCE" -j1 --trace git_commit= CCACHE= \
    "CC=$GCC" "CXX=$GXX" "AR=$AR" "$@" \
    >"$CLI_BUILD_LOG/$stage.stdout" 2>"$CLI_BUILD_LOG/$stage.stderr"; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" >"$CLI_BUILD_LOG/$stage.exit"
  test "$rc" -eq 0 || exit "$rc"
done
CLI="$CLI_SOURCE/build/riscv64-nemu-interpreter"
test -f "$CLI" && test -x "$CLI"
sha256sum "$CLI" "$CLI_SOURCE/.config" >"$CLI_BUILD_LOG/PRODUCT.sha256"
```

这是原Makefile的configure→SoftFloat→app命令与新日志目录，不是新增工具包装器。命令供外部独占机器拥有者按其CPU/空间预算执行；共享VM不另开CLI编译，由现有主线native作业统一排程。CONFIG_SHARE=n；CLI配置启用native-arch/LTO，跨机器新SHA不保证等于原64f7。编译后仍需运行；本次文档补丁没有执行上述Linux编译，也不推断现有作业的当前状态。

## 新产品自检

先满足 [实际运行条件](REBUILD-REPLAY.md#运行前置)。签版 `public-verification8` 提供原828镜像，不重写ELF或剪掉上下文：

```sh
PACKET="$FETCH_WORK/offline/public-verification8"
FIXTURE="$PACKET/fixtures/fixed43/r3full-0822-arithmetic"
CLI_RUN="$WORK/cli-selftest"
test -f "$FIXTURE/image.bin" && test -f "$FIXTURE/flash-boot.bin" && test ! -e "$CLI_RUN"
mkdir "$CLI_RUN"
sha256sum "$CLI" "$FIXTURE/image.bin" "$FIXTURE/flash-boot.bin" >"$CLI_RUN/INPUT.sha256"
if (cd "$CLI_RUN" && timeout --signal=TERM --kill-after=3s 240s \
  "$CLI" --batch --max-instr=2000000 --flash-image="$FIXTURE/flash-boot.bin" "$FIXTURE/image.bin") \
  >"$CLI_RUN/stdout" 2>"$CLI_RUN/stderr"; then rc=0; else rc=$?; fi
printf '%s\n' "$rc" >"$CLI_RUN/process.exit"
python3 -E -B - "$CLI_RUN" "$FIXTURE/image.nm" <<'PY'
import pathlib, re, sys
run, symbols = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
assert (run / 'process.exit').read_text().strip() == '0'
syms = {p[2]: int(p[0], 16) for line in symbols.read_text().splitlines() if len(p := line.split()) == 3}
text = (run / 'stdout').read_text(errors='replace') + (run / 'stderr').read_text(errors='replace')
text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
traps = re.findall(r'HIT (GOOD|BAD) TRAP[^\n]*?at pc\s*=?\s*(0x[0-9a-fA-F]+)', text)
assert len(traps) == 1 and traps[0][0] == 'GOOD' and int(traps[0][1], 16) == syms['fixture_good_trap']
print('NEW_CLI_ORIGINAL_828_GUEST_SELFTEST_PASS')
PY
```

参数`--batch/--max-instr/--flash-image`来自公开CLI的`src/monitor/monitor.c`，成功PC来自原符号表。该结果表示新CLI实际跑完原镜像内自检，**不表示已独立抽取其逐例RAM/CSR，也不等于完整1213模型回归或整核Difftest通过**。超时、错PC、BAD、无trap或非零退出都失败，保留stdout/stderr和输入SHA，不改旧签证。

新reference按 [reference入口](REFERENCE-FROM-SOURCE.md) 真正编译后，可另用已发布API捕获器执行同一镜像，再用原CSR检查器核本次raw：

```sh
REF_RUN="$WORK/ref-selftest"
test ! -e "$REF_RUN"
mkdir "$REF_RUN"
sha256sum "$COMMON_REF_SO" "$FIXTURE/image.bin" "$FIXTURE/flash-boot.bin" >"$REF_RUN/INPUT.sha256"
if timeout --signal=TERM --kill-after=3s 240s python3 -E -B "$PACKET/helpers/capture_nemu.py" \
  "$COMMON_REF_SO" "$FIXTURE" "$REF_RUN/raw.bin" \
  >"$REF_RUN/stdout" 2>"$REF_RUN/stderr"; then rc=0; else rc=$?; fi
printf '%s\n' "$rc" >"$REF_RUN/process.exit"
test "$rc" -eq 0
python3 -E -B "$PACKET/helpers/verify_signature.py" \
  "$FIXTURE" "$REF_RUN/raw.bin" "$REF_RUN/results.tsv" --producer new-public-ref
```

`capture_nemu.py`会真实加载SO、保存其实际映射日志、配置128MiB NEMU RAM、执行guest并抽取签名。这是实际模型运行，不能作为纯参数检查执行；本补丁的验证没有调用它或重跑已验oracle。完整1213、异常/策略/RVV/tval、与新A/B整核集成仍须各自真实回执；原8fbe与新产品不互借资格。
