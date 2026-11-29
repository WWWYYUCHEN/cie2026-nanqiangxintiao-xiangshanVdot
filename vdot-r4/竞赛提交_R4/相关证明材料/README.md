# 相关证明材料

A/B 构型分别完成七后缀、OW/AC 和全部 266 个 ID 的整核测试，每档取得 2,062 条架构观测。标准 RVV 等价验证覆盖 A/B。A 构型实测全部 266 个 ID，对照 519 个已验证的 RVV 候选。倍率中位数为 6.657×。`.vs` 的 `v128-el64-e8-mf4-ac-vs` 实测为 0.934×，最快基线将一次预计算耗时计入窗口。

| 赛点 | 证据与复现 |
| --- | --- |
| 2.1 语义与配置 | [签版规格](../../spec/SPEC.md) · [合法配置与整核矩阵](../../evidence/ACCEPTANCE-MATRIX-MAIN.json) |
| 2.2 RTL | [固定版本及资产下载](../../docs/GET-STARTED.md) · [Linux 构建](../../docs/LINUX-SHORTEST-COMMANDS.md) · [源码范围](../../docs/SOURCE-SCOPE.md) |
| 2.3.1 正数、2.3.2 负数、2.3.3 边界 | [整核证据](../../evidence/LATEST-SIGNED-ACCEPTANCE.json) · [第二阶段 Word/PDF](../技术文档/README.md) · [逐例原件与重放](https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot/releases/download/vdot-r4/functional-public-complete-v1.zip) |
| 3.1.1 NEMU 扩展 | [源码与各 reference 产物的复现范围](../../docs/NEMU-PRODUCT-BOUNDARIES.md) |
| 3.1.2 整核协同仿真 | [从干净检出重放](../../docs/CLEAN-CHECKOUT.md) · [源码与实测产物](../../evidence/SOURCE-BUILD-BINDING.json) |
| 3.2 标准 RVV 基线 | [A/B 等价、基线与原始数据入口](../../docs/STANDARD-RVV.md) |
| 3.3 A 构型延迟 | [266 项结果](延迟结果/COMPARISONS.tsv) · [验收证据](../../evidence/STAGE33-A-LATENCY.json) · [原始计时与复算](../../docs/A-LATENCY.md) |
| 创新与扩展 | [完整 FU 布线后实验与组件实验的证据](../../assets/EXPERIMENTS.json) |
