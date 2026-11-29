# 提交版本与复现入口

香山昆明湖 V2 VDOT 作为团队仓库已有阶段一至三成果的后续交付，发布标签为 `vdot-r4`。以 GitHub 发布页列出的完整提交 SHA 检出，按[固定版本与复现](GET-STARTED.md)执行。仓库的历史资料保留在原路径，本次七后缀的签版规格与验收入口均在 `vdot-r4`。

| 要核对的对象 | 查看位置 |
| --- | --- |
| Git 提交、文件和资产 SHA-256 | 发布页、[文件清单](../MANIFEST.sha256)、[资产目录](../assets/INDEX.json) |
| 香山源码、A/B 生成 Verilog 与整核 Difftest 身份 | [源码与产物绑定](../evidence/SOURCE-BUILD-BINDING.json) |
| 七种后缀、OW/AC 和全部 266 个配置 ID | [设计规格](../spec/SPEC.md)、[逐配置验收](../evidence/ACCEPTANCE-MATRIX-MAIN.json) |
| Word、PDF 与两版可编辑 PowerPoint | [竞赛材料](COMPETITION-DOCUMENTS.md) |
| Linux 构建环境及 A/B 整核复跑 | [Linux 复现](LINUX-SHORTEST-COMMANDS.md)、[独立评审环境](INDEPENDENT-REVIEWER.md) |

完成检出后，将 Release 资产解压到工作目录。复现命令从选定的 Git 提交读取规格和脚本，从资产目录核对归档字节。历史整核功能和周期采样使用的 emu 与 reference 记录在源码绑定文件中。从公开源码新生成的产物在构建回执中记录本次散列，复跑入口将执行结果绑定到本次产物。
