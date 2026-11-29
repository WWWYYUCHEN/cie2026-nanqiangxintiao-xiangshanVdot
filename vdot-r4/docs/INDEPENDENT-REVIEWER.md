# 独立 Linux 复建与整核复跑

在评审者自己的 Linux x86-64 机器按 [固定提交入口](GET-STARTED.md) 准备 `P`、`FETCH_WORK`、`OFFLINE` 和 `CANONICAL`。`FETCH_WORK` 是已创建的下载目录；`NATIVE_WORK` 必须是尚不存在的原生工作根。所有新增源码、缓存、构建和运行输出放在后者，读取的公开资产可以留在前者。

```sh
set -euo pipefail
: "${P:?fixed checkout vdot-r4 directory required}"
: "${FETCH_WORK:?existing fetch directory required}"
OFFLINE="$FETCH_WORK/offline"
CANONICAL="$OFFLINE/canonical-selected-source.tar.gz"
NATIVE_WORK="$FETCH_WORK/native-work"
test -d "$FETCH_WORK" && test -f "$CANONICAL" && test ! -e "$NATIVE_WORK"
python3 -E -B "$P/tools/prepare_reviewer_scope.py" --work "$NATIVE_WORK" --prepare
WORK="$NATIVE_WORK"
python3 -E -B "$P/tools/prepare_source_git.py" --archive "$CANONICAL" \
  --xs "$WORK/XS" --receipt "$WORK/SOURCE-GIT-CONTEXT.json" --execute
```

不得将已经由 `mktemp -d` 创建的 `FETCH_WORK` 再传作准备器目标；这会触发 `FRESH_INDEPENDENT_ROOT_REQUIRED`。保留已存在目录，另选新的 `NATIVE_WORK`。

工作根拥有者按 [授权模板](../locks/INDEPENDENT-LEASE.template.json) 记录自己的独占机器范围：`exclusive_independent_machine_authorized=true`、`shared_or_scheduled_VM=false`，以及真实根的 machine/device/inode/UID。将编辑后授权文件的路径/SHA、`PRIVATE-LOCKS.json` 的两行、有效期、CPU、资源与角色输入填入相应 lease。默认模板不放行。该作用域使用新根下的私有 build/core 两锁，不依赖内部 VM 的路径或 N8 文件；共享 VM 仍使用主线原 `scheduled-vm` 制度。

## 输入准备与两种工具回执

先指定机器上实际工具路径：`VERILATOR`、`VERILATOR_ROOT_INPUT`、`MILL_ASSEMBLY`、`FIRTOOL`、`CLANG`、`CLANGXX`。这些应来自已核既有工具或 [上游锁定取件](NATIVE-TOOLS.md)；完整 OS/JDK/开发库不是随包安装的镜像。

```sh
python3 -E -B "$P/tools/native_bootstrap.py" fetch --prefix "$WORK/native-cache"
python3 -E -B "$P/tools/native_bootstrap.py" verify-cache --prefix "$WORK/native-cache"
python3 -E -B "$P/tools/prepare_coursier_cache.py" --native-cache "$WORK/native-cache" \
  --coursier-cache "$WORK/coursier/v1" --fetch-missing
python3 -E -B "$P/tools/collect_tool_metadata.py" --inventory "$WORK/INVENTORY.json" \
  --tool-paths "$WORK/TOOL-PATHS.json" --firtool "$FIRTOOL" \
  --mill-assembly "$MILL_ASSEMBLY" --verilator "$VERILATOR" --verilator-root "$VERILATOR_ROOT_INPUT"
python3 -E -B "$P/tools/metadata_doctor.py" --inventory "$WORK/INVENTORY.json" \
  --tool-paths "$WORK/TOOL-PATHS.json" --mill-source "$MILL_ASSEMBLY" \
  --mill-copy "$WORK/new-mill-copy" --output "$WORK/TOOLS.metadata.json"
```

`TOOLS.metadata.json` 只供静态计划；其 `qualified_for_new_profile=false`。不能将它重命名、修改布尔值或当作 reference 编译的完整工具资格。在外部独占机器的拥有者执行范围内，运行真实 doctor 并保留完整 stdout/stderr：

```sh
TOOLS_QUALIFIED="$WORK/TOOLS.qualified.json"
python3 -E -B "$P/tools/native_doctor.py" --output "$TOOLS_QUALIFIED" \
  --verilator-root "$VERILATOR_ROOT_INPUT" --verilator "$VERILATOR" \
  --mill-assembly "$MILL_ASSEMBLY" --firtool "$FIRTOOL" \
  --clang "$CLANG" --clangxx "$CLANGXX" \
  >"$WORK/native-doctor.stdout" 2>"$WORK/native-doctor.stderr"
python3 -E -B - "$TOOLS_QUALIFIED" <<'PY'
import json, sys
receipt = json.load(open(sys.argv[1], encoding='utf-8'))
assert receipt['qualified_for_new_profile'] is True
assert receipt['native_build_executed'] is False
assert receipt['CXX_flag_and_header_probe']['qualified'] is True
PY
```

真实 doctor 会执行工具版本及 clang header/flags 探针，仍不是 NEMU 或整核构建。若机器工具需要按既有合同另立新 profile，传入其真实 `--owner-tool-qualification` 回执；不能用模拟工具或改常量称历史字节等同。当前共享 VM 的 doctor/编译仍归现有主线 native 作业排程，本页不另开任务。

## 先建共同 reference，再计划 A/B

按 [公开 reference 构建](REFERENCE-FROM-SOURCE.md) 使用 `TOOLS_QUALIFIED`、公开 ref 源包及 reference-role lease，得到真实 `COMMON_REF_SOURCE`、`COMMON_REF_SO`、`REF_BINDING` 和 `REF_COMPILE`。历史 8fbe 只读绑定是另一个模式；缺少历史产品不妨碍公开源码生成新 reference。

```sh
# reference 已实际成功构建后，以下仍只是单档计划。
python3 -E -B "$P/tools/controlled_build.py" --execution-scope independent-reviewer --role A \
  --source "$WORK/XS" --source-context "$WORK/SOURCE-GIT-CONTEXT.json" \
  --tools "$TOOLS_QUALIFIED" --native-cache "$WORK/native-cache" --coursier-cache "$WORK/coursier/v1" \
  --reference-source "$COMMON_REF_SOURCE" --reference-so "$COMMON_REF_SO" --reference-binding "$REF_BINDING" \
  --output "$WORK/build-A" --evidence "$WORK/evidence-A"
```

机器拥有者从真实 plan 核收 A 的 effective profile，在该命令追加 `--owner-lease "$LEASE_A" --resource-policy "$WORK/RESOURCE-POLICY.json" --execute`。B 使用同一源码、工具与共同 reference，改 role/output/evidence 及自己的 lease，串行执行。A/B 不跨档借构建回执。模板、metadata 或本页命令不能替代实际执行结果。

## 运行与归档

CLI 的分角色源码编译和自检见 [公开 NEMU 复现](NEMU-PRUNED-REPLAY.md)。每档整核编译成功后，先按 [GDB Python 与运行条件](REBUILD-REPLAY.md#运行前置) 核当前机器，再复跑相应新 emu。设置 `BUILD_WORK="$WORK"`、`CORE_LOCK="$WORK/.reviewer-locks/core.lock"`。

留存每档 `build-*/rtl`、`build-*/emu`、`evidence-*`、`replay-*` 和共同 ref 证据。`PRODUCTS.json`、`GENERATED-RTL.json`、`REPLAY.json` 分别固定编译产物、RTL成员和实跑身份。新产品 828 镜像通过不自动继承原 2062/档、B实体、性能或最终发布资格。
