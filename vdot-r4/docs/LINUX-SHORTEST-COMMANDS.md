# Linux 复建与整核验证

按[固定版本与复现](GET-STARTED.md)检出公开提交、核验资产并重组规范源码。下载和离线核验使用 `FETCH_WORK`。原生编译使用独立的新目录 `NATIVE_WORK`，其准备步骤见[独立 Linux 复建](INDEPENDENT-REVIEWER.md)。

| 步骤 | 操作与产物 |
| --- | --- |
| 源码与工具 | 准备规范香山源码、固定输入缓存和实际 `TOOLS.qualified.json`。[工具版本与取件](NATIVE-TOOLS.md) |
| NEMU | 从公开源编译 A/B 共用 reference，保留实际 `.so`、绑定回执和编译退出回执。CLI 使用单独源码目录。[reference 构建](REFERENCE-FROM-SOURCE.md) · [CLI 自检](NEMU-PRUNED-REPLAY.md) |
| A/B 整核 | 用同一份源码、工具、reference 分别运行 `controlled_build.py`。A 启用 `VFEX0`，B 启用 `VFEX0 + VFEX2`。独立工作机选择 `--execution-scope independent-reviewer`。[完整命令](INDEPENDENT-REVIEWER.md#先建共同-reference再计划-ab) |
| 整核写回 | 加载该次构建绑定的 reference，运行每档 828 条算术记录。按配置 ID 查看正数、负数、边界、`vd` 写回和 CSR。[复建后整核复跑](REBUILD-REPLAY.md) |

Chisel 生成 Verilog，Verilator 编译整核仿真可执行文件。冻结编译配置保持 `NUM_CORES=1`、`JVM_XMX=5G`、`JVM_XSS=8m`、`EMU_THREADS=1` 和 `REF=Nemu`。展开阶段使用 `-j1`，模型编译使用 `-j3`。每档记录实际配置、编译命令、工具身份、RTL 清单和 emu SHA-256。[构建配置](BUILD-PROFILE.md)

本项目共享 VM 使用自己的队列和两把共享锁，按空闲内存和磁盘逐档构建。已完成档位可先归档并逐成员核验，再用同一源码继续构建下一档。[VM 队列](LINUX-QUEUE.md) · [空间预算](SPACE-AND-ORDER.md)
