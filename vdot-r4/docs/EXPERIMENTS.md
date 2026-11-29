# PPA 与参数扩展的复跑入口

完成布线的物理实验在同一 VDOT FU 上对照逐字段累加和守卫位累加。两版使用 Nangate45、10 ns 约束、相同接口及输入活动。PPA 资产包含工具锁、实验命令、同活动功耗数据、STA、面积、输入活动回放和独立激励。详细的整核延迟另由 RVV 对照数据给出。

评委可从 `vdot-r4` Release 下载 PPA 复跑包及布线检查点。先按 `EXPERIMENTS.json` 校验文件大小与 SHA-256，再读取解包后的 README 获取单项指标或重作一次完整布局布线和活动回放。扩展组件和阶段一归档使用同一清单。[实验资产清单](../assets/EXPERIMENTS.json) · [扩展数据通路](EXTENSION.md)
