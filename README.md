# 香山昆明湖 V2 自定义向量点积指令

2026 CIE 全国 RISC-V 高水平创新及应用大赛 · 群贤芯跳（qunxianxintiao）

VDOT 把有符号字节乘法、分组求和和目的字段更新合为一条架构指令。指令族实现 `.vv`、`.vx`、`.vi`、`.vs`、`.wv`、`.wx`、`.wi` 七个后缀，支持覆盖写（OW）与累加写（AC）。在昆明湖 V2 的 VLEN=128、ELEN=64 下，覆盖 SEW=8、16、32、64 对应的 266 个合法配置。

设计复用香山的向量微操作拆分、整数到向量广播、重命名与发射、掩码合并和写回。`.vs` 通过临时寄存器归并跨片部分和，宽源形式按目的半片组织写回。同一份 Chisel 源码通过 `vdotEnableVfex2` 选择 A（VFEX0）或 B（VFEX0、VFEX2）。两种构型均完成整核功能、NEMU Difftest 和标准 RVV 等价验证，依赖链延迟实测使用 A 构型。

## 作品材料

| 入口 | 内容 |
| --- | --- |
| [技术文档](技术文档/README.md) | 三个阶段的正式 PDF 和可编辑 Word。第二阶段包含指令语义、微架构、数据通路和逐配置基础测试。第三阶段说明协同仿真机制、标准 RVV 基线和延迟测量方法。 |
| [其他材料附件](其他材料附件/README.md) | 选拔赛可编辑 PPTX，展示解题思路、七后缀的数据通路和实验结果。 |
| [相关证明材料](相关证明材料/README.md) | 配置矩阵、数据通路图、整核回读、RVV 等价和延迟原始记录。 |
| [复现教程](相关证明材料/复现教程.md) | 固定版本、源码和 A/B 生成 Verilog 的获取路径，以及离线复核与 Linux 复跑入口。 |
| [R4 实现与测试](vdot-r4/README.md) | 指令规格、香山及 NEMU 源码交付入口、构建说明、测试脚本和证据索引。 |
| [代码完整归档](代码完整归档/README.md) | 初次提交的工程源码归档、独立 RTL、测试和第一阶段 VADD 实验。 |

[主办方参赛记录（PR #175）](https://github.com/OpenXiangShan/XiangShanLab/pull/175) · [R4 固定版本与原始证据下载](https://github.com/WWWYYUCHEN/cie2026-qunxianxintiao-xiangshanVdot/releases/tag/vdot-r4)
