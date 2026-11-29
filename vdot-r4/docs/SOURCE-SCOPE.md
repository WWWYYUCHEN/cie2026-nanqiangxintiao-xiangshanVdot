# 源码变更与构建输入

两档全核使用同一份昆明湖 V2 源码，以 `vdotEnableVfex2` 控制 VFEX2 上的 VDOT。基底为 XiangShan `16ae9ddcda54fc9a2fddffad73174cf793ac7814`，其中各依赖相对路径和对象 ID 由源码资产登记。重放后的整树 SHA-256 为 `4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977`。[源码与构建绑定](../evidence/SOURCE-BUILD-BINDING.json) · [复现入口](CLEAN-CHECKOUT.md)

| 文件 | 功能 |
| --- | --- |
| `top/Configs.scala`、`xiangshan/Parameters.scala`、`backend/datapath/VdotVfexPortPolicy.scala` | 共用配置、执行口选择、共享写回口去重 |
| `DecodeUnit.scala`、`DecodeUnitComp.scala`、`UopInfoGen.scala` | VDOT 操作数准备、拆分和片索引 |
| `VecDecoder.scala`、`VecExceptionGen.scala` | 七种后缀和 OW/AC 译码、VTYPE 与寄存器组约束 |
| `FuConfig.scala`、`FuType.scala`、`VDotOpType.scala`、`wrapper/VDotU.scala` | 挂接已有 FU 控制、点积与可选累加、归约反馈及写回前合并 |
| `VDotAltConfigTest.scala`、`VDotE8UTest.scala`、`VDotFamilyAltDecodeTest.scala` | 单元及接口测试 |

上表 15 个文件是主工程的改动。补丁受源码重建时使用的基底和逐文件散列约束。[XiangShan 补丁](../patches/xiangshan-original-to-selected.patch)

构建输入另包含两个早期工作区文件差异。RocketChip 工作区的 `Instructions.scala` 补入旧 OP-V 字面量。`VDOT_VV` 在整核源码中只有该常量定义。本作品的实际译码使用 `VecDecoder.scala` 中的自定义 `0x0b` 编码。YunSuan 中另有独立生成器 `AluMain`，用于单独生成原有 `VIntFixpAlu64b`。保留该三行工具入口可重放所测源码树。[RocketChip 差异](../patches/rocket-chip-dormant-v1-definition.patch) · [YunSuan 差异](../patches/yunsuan-standalone-generator-tooling.patch)

NEMU 补丁共 11 个文件。译码与指令表增加 14 种形式，RVV 执行入口连接 VDOT 共用实现，异常路径根据 VDOT trap 标志选择非法指令的 `tval`。公开源码包保留可执行的 CLI 和 reference 所需源文件及构建入口。[NEMU 补丁](../patches/nemu-original-to-selected.patch) · [NEMU 产物资格](NEMU-PRODUCT-BOUNDARIES.md)
