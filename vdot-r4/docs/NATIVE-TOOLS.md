# 锁定工具与上游取件

native锁共360项，其中Maven JAR/POM/父POM/BOM 357项。所有行保存实际URL、大小、SHA及Coursier落点；已实际解析的插件坐标为de.tototec:de.tobiasroeser.mill.vcs.version_mill0.11_2.13:0.4.0和org.chipsalliance:chisel-plugin_2.13.15:6.6.0。[完整取件锁](../locks/NATIVE-GET.json)。

插件坐标来自隔离宿主Mill0.12.3、精确原声明的真实probe解析。实际classpath和递归POM/父BOM均已捕获。此次仅编译小型探针的build.sc；完整canonical build.sc的Linux bootstrap/resolve及native build尚待排程。Mill assembly已有Scala compiler2.13.15；插件解析另外返回compiler jar的事实也如实入锁。[解析回执](../locks/BUILD-PLUGIN-RESOLUTION.json)。

优先复用worker现有工具：JDK21.0.13.1、clang14.0.0、Make4.3、Verilator5.052、firtool1.62.1、Mill0.12.3。doctor分列名称存在、实际版本、major相符、完整版本相符和字节相符；原工具SHA未获得的项记UNKNOWN。已知firtool/Mill SHA按原件比对。工具变化可通过明确的owner新工具资格回执另立有效profile，不能称历史字节等同。[原观察](../locks/ORIGINAL-TOOL-OBSERVATIONS.json)。

doctor还检查Java/javac同根、GNU time/Git/linker/ar/Perl/Python/autoconf/flex/bison、gcc/g++、sqlite3/zlib/zstd开发头与链接文件。它用实际clang进行header/有效flags的syntax-only探针，保存诊断；模型编译实际CXX/LINK argv在后续阶段单独记录。54项Ubuntu版本观察仍非完整OS安装清单。[doctor](../tools/native_doctor.py)。

现有工具已合格时，工具分发tar/旧emu/旧reference不是必须下载的前置。缓存仅复用匹配已锁字节，缺项从锁内上游GET；prepare_coursier_cache.py写新的自有缓存，不修改原用户cache。--fetch-missing必须显式指定。插件补充ZIP是可选便捷载体，原始上游路径始终可用。[最小顺序](LINUX-SHORTEST-COMMANDS.md)。

若明确需要新建Verilator，可使用native_bootstrap.py build-verilator显式执行新前缀；其configure/make环境已隔离并保存每步退出，新verilated.mk须再经doctor与原观察分栏比较。当前空间紧张场景优先使用既有工具，不安排工具重建。[空间预算](SPACE-AND-ORDER.md)。

JDK/系统loader/glibc及开发库的完整可获取worker闭包仍须收件或独立镜像资格。新的POM许可证声明已随解析锁保留；最终分发许可仍由主线核收，未制造作者授权。[许可证与公开范围](LICENSE-AND-PUBLIC-SCOPE.md)。

canonical还保留build.sc打包的三份ready-to-run.so，成员SHA已锁；本轮未重建或执行这些捕获资源。独立历史emu/ref下载是可选入口。[保留资源](../locks/RETAINED-READY-RESOURCES.json)。

Linux 已实际核357项 Maven/完整 VCS 主 JAR、精确 firtool1.62.1、canonical Mill、源码 Git 和共同8fbe reference。真实编译器版本与 flags/header 探针继续保留在主线锁后窗口。[无锁范围及队列](LINUX-QUEUE.md)。

构建机环境回执附有 2,945 个工具、运行库和开发输入文件的实采散列，以及 Ubuntu 包版本和可重跑的身份检查。[构建机工具与库](../environment/captured-worker/README.md)

## 从上游重建构建输入缓存

Linux 构建指南使用 `WORK/native-cache` 作为独立缓存。公开取件锁含 357 个 Maven JAR/POM/BOM 和 Mill、firtool、Verilator 三个工具输入。以下取件已在空缓存中通过 360 个输入的逐件长度和 SHA-256 核验。取件回执及构建机工具身份分别归档。[上游取件回执](../evidence/NATIVE-UPSTREAM-FETCH.json)

```sh
python3 -E -B "$P/tools/native_bootstrap.py" fetch --prefix "$WORK/native-cache"
python3 -E -B "$P/tools/native_bootstrap.py" verify-cache --prefix "$WORK/native-cache"
```

Mill 的锁定组件位于 `native-cache/0.12.3-assembly`。firtool 压缩包提供 Linux x86-64 的 1.62.1。使用现有合格的 Verilator，或按 [锁定源码构建入口](../tools/native_bootstrap.py) 在独立前缀构建。Ubuntu 的系统工具、JDK 和开发库按前述版本与身份检查准备。

## 首次独立复现的回执衔接

[固定提交入口](GET-STARTED.md) 的 `FETCH_WORK` 已存在；[独立机器入口](INDEPENDENT-REVIEWER.md) 的 `NATIVE_WORK` 在准备器运行前须不存在。后者创建后，`WORK="$NATIVE_WORK"`，本页缓存路径才为 `$WORK/native-cache`。不要求用户已有内部VM缓存；`prepare_coursier_cache.py --fetch-missing`可以只使用公开锁，无须传不存在的`EXISTING_COURSIER_CACHE`。

`collect_tool_metadata.py` 与 `metadata_doctor.py`只产生静态身份/plan资格，输出`TOOLS.metadata.json`且`qualified_for_new_profile=false`。新reference的`build_reference.py`没有自动执行doctor的分支，编译前必须由机器拥有者按 [实际doctor步骤](INDEPENDENT-REVIEWER.md#输入准备与两种工具回执) 运行`native_doctor.py`，取得`TOOLS.qualified.json`和真实`qualified_for_new_profile=true`，再传`TOOLS_QUALIFIED`到reference plan/lease。不要通过改字段、重命名metadata或制造编译退出补此资格。

doctor不运行GDB，也不证明客体自检环境成立。新CLI/ref与整核运行前另查GDB Python、timeout/stdbuf/nice、ELF/loader依赖及捕获符号，见 [运行前置](REBUILD-REPLAY.md#运行前置)。无需为本次文档修正再次执行既有native作业、oracle或工具版本探针；共享机器的真实Linux编译仍由现有主线作业负责。
