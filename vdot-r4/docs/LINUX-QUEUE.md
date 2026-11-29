# Linux 轻预检与主线排队入口

固定源码归档 SHA256 为 `4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977`。Linux 已逐成员移根并建立独立 Git：HEAD `4bcc74192fa3a7acdbbd4057c34e56a7aeade9ba`，tree `c174d65d447a1bab21c67680b1b232cd36ec1f73`，difftest 枚举 124 项。357 份 Maven 输入及共同 reference 的 337 项代码已逐件核 SHA。[Linux 轻预检](../evidence/LINUX-LIGHT-PREFLIGHT.json)。

以下工具只读取路径、文件、包元数据并写新回执。它们不运行 Java、Mill、编译器、Verilator、firtool 或 DUT。`FIRTOOL` 必须指向精确 1.62.1 原件，`MILL_ASSEMBLY` 必须具有锁定的 `86acc0b9…` SHA。[取件锁](../locks/NATIVE-GET.json)。

```sh
set -euo pipefail
python3 -E -B "$P/tools/collect_tool_metadata.py" --inventory "$WORK/INVENTORY.json" --tool-paths "$WORK/TOOL-PATHS.json" --firtool "$FIRTOOL" --mill-assembly "$MILL_ASSEMBLY" --verilator "$VERILATOR" --verilator-root "$VERILATOR_ROOT_INPUT"
python3 -E -B "$P/tools/metadata_doctor.py" --inventory "$WORK/INVENTORY.json" --tool-paths "$WORK/TOOL-PATHS.json" --mill-source "$MILL_ASSEMBLY" --mill-copy "$WORK/new-mill-copy" --output "$WORK/TOOLS.metadata.json"
python3 -E -B "$P/tools/map_native_cache.py" --maven-root "$EXISTING_MAVEN_ROOT" --output "$WORK/CACHE-MAP.private.json"
```

可重复指定 `--maven-root`，包括已核 upstream Maven 缓存和新下载锁定目录。缺项时按 `NATIVE-GET.json` 从上游取件，再生成新回执。依赖预置与重型构建分开排程。[上游与许可证声明](NATIVE-TOOLS.md)。

firtool 的完整版本解析接受 `CIRCT firtool-1.62.1`，同时核字节；1.162.0 不通过精确版本门。已有 Mill 容器与锁定件有 7 份 BuildInfo properties 差异；本次使用小配方在自有目录恢复了锁定的完整容器，旧缓存保持原字节。该恢复只执行字节拷贝和哈希。[实际恢复范围](../evidence/LINUX-LIGHT-PREFLIGHT.json)。

主线在私有请求中填写 `NATIVE-AB-REQUEST.template.json` 的实际路径、两把现存锁的 device/inode、到期时间、允许 CPU 和 N8 完成许可。许可必须声明 N8 完成数量等于预期数量，绑定冻结队列与证据 manifest SHA，并明确放行 native A/B。模板不授予执行窗口。[请求模板](../locks/NATIVE-AB-REQUEST.template.json)。

```sh
# 默认仅计划：不打开锁、不提交作业、不建立构建目录。
python3 -E -B "$P/tools/queue_ab.py" --request "$REQUEST"

# 由主线在 N8 完成并签发许可后执行一次。
ENTRY="$P" REQUEST="$REQUEST" bash "$P/tools/start_native_ab.sh"
```

队列首先核 N8 许可，再按 build→core 顺序打开两把原锁，只读打开、非阻塞轮询并写脉冲。取得两锁后重新核输入、余盘和内存，再运行真实版本/header/clang flags doctor、建立私有缓存、按原 make 参数编译单档。许可缺失、锁不存在或 inode 变化均拒绝。CPU 亲和性限定在主线给定的 1–2 个可用核，nice 至少 10；两档之间不运行 DUT。[受控实现](../tools/controlled_build.py)。

每档成功后生成逐件 RTL/emu SHA 和压缩归档，再流式解包核每个成员。随后按真实余盘决定下一档。建议每档开始至少 5.8 GiB 空闲，运行中保留 2 GiB；归档大小在实际生成后记录。空间不足时保留已完成档、归档和脉冲，以 `BLOCKED_DISK_BEFORE_B` 停止。主线可将已核档迁出并明确处置自有 scratch 后，通过入口追加 `--resume` 接续；没有自动删除。[空间预算](SPACE-AND-ORDER.md)。

`queue-evidence/STATE.json` 保存阶段、输入身份、每档归档大小/SHA、余盘与下一动作。角色目录保留 doctor、每阶段 argv/退出/资源采样、源码快照和编译器 argv。新归档的路径、日志和 ELF 元数据需单独公开审查；本入口的成功只表示新构建完成，功能与性能资格由主线签收。当前队列未执行。[候选状态](../PUBLICATION.json)。
