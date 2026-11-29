# 受控构建profile与取证

每次只执行A或B一档。锁内make配方和环境规则相同，CONFIG取Single/Dual，输出目录必须全新。有效profile指纹还绑定source HEAD/tree、doctor回执、reference binding与native锁；A/B必须复用这些输入。历史8fbe和新source reference的mode不同，不能共享旧run资格。[配方](../locks/BUILD-PROFILE.json)。

执行前核SOURCE-GIT-CONTEXT、canonical成员、124项difftest枚举、所有Maven锁、实际工具字节、verilated.mk及reference源码/SO/布局。计划不执行make，禁止以make-n作为无执行证明。执行需要主线显式lease、已有锁、过期时间及资源policy；没有自动造锁或排槽。[owner接口](../locks/OWNER-LEASE.template.json)。

允许列表重建子进程环境，指定JDK、clang/link shim、firtool、Verilator root、Coursier及原核心参数，移除调用者CXXFLAGS/CPPFLAGS/LDFLAGS/OBJCACHE/MAKEFLAGS/MFLAGS等。PGO、trace、coverage、snapshot、NO_DIFF、RELEASE、DRAMSIM、REMOTE设置即使为空也拒绝。原配置文本中的clang19只作历史configure观察；实际模型编译器由路径/版本/SHA和MODEL-COMPILER-ARGV.jsonl记录。[工具比较](../locks/ORIGINAL-TOOL-OBSERVATIONS.json)。

每阶段保留argv.json、env.json、stdout、stderr、GNU time、exit.json和resources.jsonl。任一非零或guard停止都会保留真实exit并终止后续阶段。source、解析输入、helper11和工具前后清单独立保存；新RTL及emu各有SHA。所有日志按私有构建证据处理，公开前由主线审核路径和范围。[文件schema](../locks/BUILD-RECEIPT-SCHEMA.json)。

helper11是恢复的原collateral输入；展开后再次逐件核，六个generated-src ABI相关件也必须匹配本profile。记录恢复、观察到的重新生成及差异；有差异时停止并待新ABI资格，不把恢复原件称为本次生成。[原辅助来源](../runtime-inputs/COMMON-HELPER-PROVENANCE.json)。

build-only成功仍不表示Linux功能/Difftest、性能、PPA或最终交付签收。新source Git与工具会生成新产品身份。主线维护最终root README、C/S、核销manifest及GitHub write。[单角色顺序](SPACE-AND-ORDER.md)。
