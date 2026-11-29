# 相关证明材料

| 赛题要求 | 证据入口 |
| --- | --- |
| 第一阶段　环境验证 | [VADD 执行日志、波形与过程文档](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/vdot-stage1-evidence.zip) |
| 2.1　指令设计 | [指令规格](../vdot-r4/spec/SPEC.md) · [配置矩阵](../vdot-r4/spec/config-matrix.tsv) · [七后缀与跨 SEW 数据通路图](2.1_设计说明/七后缀与跨SEW数据通路图.pdf) |
| 2.2　RTL 实现 | [Chisel、A/B 生成 Verilog 及构建入口](../vdot-r4/docs/GET-STARTED.md) · [源码范围](../vdot-r4/docs/SOURCE-SCOPE.md) |
| 2.3.1–2.3.3　正数、负数与边界 | [第二阶段测试材料](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/vdot-stage2-formal.zip) · [逐例整核原始记录](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/functional-public-complete-v1.zip) |
| 3.1.1　NEMU 扩展 | [NEMU 源码、CLI 与 Difftest reference](../vdot-r4/docs/NEMU-PRUNED-REPLAY.md) |
| 3.1.2　整核协同仿真 | [A/B 整核验证记录](../vdot-r4/evidence/FUNCTIONAL-ORIGINALS-REVIEW.json) · [共同 reference 与差分边界](../vdot-r4/docs/AB-COMMON-REFERENCE.md) |
| 3.2　标准 RVV 基线 | [逐配置等价矩阵](../vdot-r4/evidence/STAGE32-PER-ID.tsv) · [基线与整核输入证据](../vdot-r4/docs/STANDARD-RVV.md) |
| 3.3　A 构型延迟 | [266 项延迟结果](../vdot-r4/竞赛提交_R4/相关证明材料/延迟结果/MATRIX-266-A.tsv) · [计时方法与逐 ID 复算](../vdot-r4/docs/A-LATENCY.md) · [计时原始数据](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/download/vdot-r4/A-timing-evidence.zip) |

按配置 ID 可查操作数组织、基础测试、整核结果、等价基线和延迟。整核功能原件包含 A、B 各 2,062 条架构观测。第三阶段报告给出每类数据的统计口径、计时边界和基线选择规则。

[复现教程](复现教程.md) · [三阶段技术文档](../技术文档/README.md) · [R4 发布附件](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/tag/vdot-r4)
