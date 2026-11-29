# 相关证明材料

按赛题评分项查找实现、用例、证据与运行入口。规格、基础测试、RVV 等价和延迟表使用相同的配置 ID。 [三阶段技术文档](../技术文档/README.md) · [复现教程](复现教程.md)

## 指令设计与实现

| 提交项 | 文件与入口 |
| --- | --- |
| 第一阶段环境验证 | [VADD 执行日志、波形和过程文档](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/vdot-stage1-evidence.zip) |
| 2.1 指令设计 | [指令规格](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/spec/SPEC.md) · [合法配置与手算例](2.1_设计说明/config-matrix.tsv) · [机器码](2.1_设计说明/encoding.tsv) · [操作数形式审计](2.1_设计说明/suffix-applicability.tsv) · [七后缀与跨 SEW 数据通路图](2.1_设计说明/七后缀与跨SEW数据通路图.pdf) |
| 2.2 Chisel 实现 | [香山补丁](2.2_RTL实现/xiangshan-original-to-selected.patch) · [RocketChip 差异](2.2_RTL实现/rocket-chip-dormant-v1-definition.patch) · [YunSuan 差异](2.2_RTL实现/yunsuan-standalone-generator-tooling.patch) · [源码重建包](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/62925f227419b60a7abf7a925447061473918212f871a85071e94e9b84363245.zip) · [变更清单与构建输入](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/SOURCE-SCOPE.md) |
| 2.2 整核 Verilog | [A 构型生成 RTL](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/0e2959d63ed99d2e6644f480d98448b1d410d6e5a2cc64beadaf569863e743fd.tar.gz) · [B 构型生成 RTL](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/2da24fe6b535e823637489fafcfb36fdd7f931dda2f4bc5006d62a25a90111ba.tar.gz) |
| 3.1.1 NEMU 扩展 | [NEMU 补丁](3.1.1_NEMU指令扩展/nemu-original-to-selected.patch) · [CLI 与 reference 源码包](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/4f93b51cc5b1760fc3d585b212281780de29f08272f85d771bd1881b94bd91a0.zip) · [构建与实测说明](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/NEMU-PRUNED-REPLAY.md) |

## 整核功能与差分

| 提交项 | 文件与入口 |
| --- | --- |
| 2.3.1–2.3.3 正数、负数与边界 | [阶段二完整结果](../技术文档/阶段2/02_第二阶段_vdot七后缀设计与基础测试.pdf) · [逐例整核原始记录](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/functional-public-complete-v1.zip) |
| 3.1.2 A/B 整核 Difftest | [原始记录复核](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/evidence/FUNCTIONAL-ORIGINALS-REVIEW.json) · [配置与用例索引](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/evidence/ACCEPTANCE-MATRIX-MAIN.json) · [共用 reference 说明](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/AB-COMMON-REFERENCE.md) |
| 测试代码和执行入口 | [测试与构建脚本](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/tree/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/tools) · [ELF 测试镜像包](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/2741adf53cc425aa1634eee38096da11d48469888165ca7b705fd3d36732dd14.zip) · [从复建产物复跑](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/REBUILD-REPLAY.md) |

第二阶段报告提供输入、分片回读、标量期望及通过条件。表中的配置 ID 关联规格矩阵，原始归档可按构型及用例追查 ELF、回读结果和日志。A、B 整核各有 2,062 条架构观测。 [第二阶段读表索引](../技术文档/README.md)

## 标准 RVV 与延迟

| 提交项 | 文件与入口 |
| --- | --- |
| 3.2 标准 RVV 基线 | [A/B 逐配置等价矩阵](3.2_标准RVV基线/STAGE32-PER-ID.tsv) · [候选序列及整核复算说明](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/STANDARD-RVV.md) |
| 3.3 A 构型延迟 | [266 项汇总](3.3_A构型延迟/MATRIX-266-A.tsv) · [逐候选比较](3.3_A构型延迟/COMPARISONS.tsv) · [原始计时与汇编](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/A-timing-evidence.zip) · [时钟计数与复算](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/blob/c2ce9f3c7a59ce4952a2be966451c21b60ff1a00/vdot-r4/docs/A-LATENCY.md) |

第三阶段报告说明两档的 Difftest 配对、标准 RVV 序列、A 构型依赖链、计数器边界、空链扣除和最快等价候选的选择规则。 [第三阶段报告](../技术文档/阶段3/03_第三阶段_协同仿真与性能分析.pdf)
