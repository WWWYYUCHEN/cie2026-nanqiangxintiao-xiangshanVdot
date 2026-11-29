# 复建后逐 ID 整核复跑

此入口用新复建的 emu 加载该次构建所绑定的 NEMU reference，运行原始 828 条算术记录的裸机镜像，并从真实写回和 CSR 结果中提取所选配置。镜像覆盖七种后缀、OW/AC 和全部 266 个合法 ID。出具 `REPLAY.json`、原始 RAM、Difftest 日志、DSO 加载记录、构建退出回执和目标 ID 的 TSV。

按 [Linux 构建入口](LINUX-SHORTEST-COMMANDS.md) 生成 A/B emu 和各档 `evidence-*`，按 [干净检出入口](GET-STARTED.md) 核验并解出 `public-verification8`。`REF_COMPILE` 指向构建 reference 时的 `compile.exit.json`，使用历史 sibling-obj 模式时指向该 reference 的 `build.exit`。共享环境传入所有整核任务共同使用的 `CORE_LOCK`，并等待当前运行结束。独立环境传入本次复现实验使用的现有锁文件。

## 运行前置

从固定入口继承`FETCH_WORK`，从独立入口继承已创建的`NATIVE_WORK`：`OFFLINE="$FETCH_WORK/offline"`、`BUILD_WORK="$NATIVE_WORK"`。reference的`COMMON_REF_SOURCE/SO`、`REF_BINDING`、`REF_COMPILE`必须来自 [本次真实reference构建](REFERENCE-FROM-SOURCE.md) 或明确声明的历史8fbe布局，不从默认ready-to-run库推断。

真实运行使用Linux x86-64、GDB Python、timeout/stdbuf/nice和可解析实际ELF依赖的loader。构建doctor没有验证GDB；在机器拥有者功能窗口先执行并保留输出：

```sh
test "$(uname -s)" = Linux && test "$(uname -m)" = x86_64
command -v gdb timeout stdbuf nice readelf nm
gdb -q -nx -batch -ex 'python import sys; print(sys.version)'
readelf -h "$COMMON_REF_SO"
readelf -d "$COMMON_REF_SO"
```

这里不加载reference，但GDB命令确实启动GDB。将实际SO/emu SHA与PRODUCTS/binding比较，检查loader及DT_NEEDED库的真实可用路径；静态readelf输出不是已加载证明。运行账号还要能启动并调试自己的emu。包路径和输出路径无空格、输出全新；不能关闭Difftest、借旧回执或另建source/build链接绕过输入门。

```sh
ROLE=A
EMU="$BUILD_WORK/build-$ROLE/emu"
test -x "$EMU"
nm -C "$EMU" | grep -F 'goldenmem_finish'
```

原捕获器在`goldenmem_finish()`断点读取`pmem`，因此emu需保留这些可调试符号、正确GDB Python和读取inferior内存的条件。该符号检查不是运行通过；真正的`replay_rebuilt.py run`会设置捕获环境，核原RAM/CSR，并保存实际`--diff`的reference loader/init证据。容器或账号不能启动调试子进程时应报告环境失败，不能把无raw的退出写成通过。

## 先检查真实新产品，再运行

`plan`本身要求已完成的真实新编译`RESULT/PRODUCTS/source-final`、阶段退出和绑定ref；不是缺产品时可用的模拟计划。先将下面的`run`改为`plan`并省去`--core-lock/--output`检查身份，再由拥有者在功能窗口执行原`run`。独立机器的`CORE_LOCK="$NATIVE_WORK/.reviewer-locks/core.lock"`；共享VM继续使用主线所有整核任务共用的现存锁。

```sh
ROLE=A
ID=v128-el64-e32-m1-ac-wv
python3 -E -B "$P/tools/replay_rebuilt.py" run \
  --role "$ROLE" --config-id "$ID" --profile all \
  --packet "$OFFLINE/public-verification8" \
  --build "$BUILD_WORK/build-$ROLE" --evidence "$BUILD_WORK/evidence-$ROLE" \
  --reference-source "$COMMON_REF_SOURCE" --reference "$COMMON_REF_SO" \
  --reference-binding "$REF_BINDING" --reference-compile "$REF_COMPILE" \
  --core-lock "$CORE_LOCK" --output "$BUILD_WORK/replay-$ROLE"
```

`ROLE=B` 复跑第二档。`--profile` 可单选 `positive`、`negative` 或 `boundary`。`plan` 检查输入并列出所选记录。完备的功能验收还包括非法配置、异常、控制流和标准指令回归。对应镜像、逐例证据及原始 A/B 绑定见 [配置索引](../evidence/ACCEPTANCE-MATRIX-MAIN.json) 和 [整核验收](../evidence/LATEST-SIGNED-ACCEPTANCE.json)。

`--profile all`对236个ID选3行，对30个e16宽源ID还包含一条原镜像的回绕补点，选4行。所有运行仍执行完整828镜像后抽取，成功状态`REBUILT_EMU_ARITHMETIC_IMAGE_PASSED`保持`full_functional_gate=false`。新产品828通过不等于新产品完整2062、B实体或性能资格；原阶段二签证也不因本页参数/路径检查而改写。实际Linux编译和共享VM运行由现有主线native作业安排，本次文档补丁没有重跑。
