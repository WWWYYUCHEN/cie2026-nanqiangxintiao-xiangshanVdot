# 发布范围与第三方声明

源码包保留香山、NEMU 和各依赖的原有版权声明及许可证文本。文件与许可证来源见 [源码声明索引](../licenses/SOURCE-NOTICES.json)。[变更清单](SOURCE-SCOPE.md) 对应实际构建的源码及可重放补丁。新增的实现和测试文件及其 SHA-256 见 [分发矩阵](../licenses/DISTRIBUTION-MATRIX.json)。生成 RTL 与源码包使用同一组产品记录。

公开 NEMU 源码包裁去独立的 SimPoint 工具载荷，构建配置关闭 `CONFIG_SIMPOINT_LOG`。原始来源、移除文件和保留文件的散列记于 [NEMU 源码记录](../evidence/NEMU-PUBLIC-SOURCE-BINDING.json)。裁剪后的源码已在 Linux 构建 CLI 和 reference，两种产物分别通过 1,213 条模型用例。A/B 整核的生产 reference 与这次复建的产物均有独立散列和验收记录。[公开 NEMU 实测与产物身份](NEMU-PRUNED-REPLAY.md)

构建锁列出 Maven、Verilator、Mill 和 firtool 的上游取件信息及散列。各工具携带的许可和 NOTICE 文本按原样保留。评审环境按 [Linux 构建说明](LINUX-SHORTEST-COMMANDS.md) 获取依赖。

部分公开测试 ELF 对非装载文件名和调试字符串作等长替换。程序头、`PT_LOAD` 字节及实际执行的裸机镜像逐项校验。[ELF 原件与发行版散列](../evidence/ELF-METADATA-DERIVATIVES.json)
