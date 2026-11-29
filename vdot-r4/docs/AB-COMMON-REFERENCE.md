# A/B 共用公开源码构建的 reference

队列支持两个明确模式。`historical-build02` 保持生产8fbe，已有request可以省略mode，历史resume指纹保持不变。`new-source-build-only` 使用本次真正从公开裁剪源码构建的一个reference；A、B在构建前绑定同一source、SO、binding和编译回执，运行时明确 `--diff` 同一SO。[身份合同](../tools/queue_reference.py)。

新模式优先运行已有 `build_reference.py`。锁定输入是公开ref-source.tar.gz，SHA256为 `7e33cbf18e2cf55c484b2a142f5008f002727abca5a0637127a72143feccd866`。新产物SHA在实际编译后测量；不能预填为82a3或8fbe。该工具已有真实configure→SoftFloat→compile，以及各阶段argv、stdout/stderr、GNU time、资源采样和 `compile.exit.json`，无需改写旧回执。[源码构建器](../tools/build_reference.py)。

## 1. 主线先排程 reference 单独构建

`PUBLIC_NEMU_PACKET` 是已校验公开NEMU source资产解出的目录，内含ref-source.tar.gz与ref-MEMBERS.json。`TOOLS_QUALIFIED` 必须是真实版本/header/flags探针通过的完整工具回执。WORK为新scratch，build-ref/evidence-ref都必须不存在。

```sh
set -euo pipefail
python3 -E -B "$P/tools/build_reference.py" --packet "$PUBLIC_NEMU_PACKET" --tools "$TOOLS_QUALIFIED" --output "$WORK/build-ref" --evidence "$WORK/evidence-ref"
```

该行只plan。共享VM保持原N8许可及build→core两锁，由主线准备reference-role lease、有效期和资源policy。建议让该角色单CPU、nice10；`make -j1`自身不限制LTO子进程使用的CPU，亲和性由外层taskset限定。

```sh
# 仅由主线在N8许可/资源窗口核收后执行。
taskset -c "$REF_CPU" nice -n 10 python3 -E -B "$P/tools/build_reference.py" --packet "$PUBLIC_NEMU_PACKET" --tools "$TOOLS_QUALIFIED" --output "$WORK/build-ref" --evidence "$WORK/evidence-ref" --owner-lease "$REF_LEASE" --resource-policy "$REF_RESOURCE_POLICY" --execute
```

reference lease的role为`reference`，source_root为`$WORK/build-ref/NEMU`，output/evidence与上述路径一致，source_archive_sha256为锁定ref tar SHA，tools_sha256为TOOLS_QUALIFIED的真实SHA。共享VM使用scheduled-vm默认模式；独立评审机器仍可按原独立scope入口显式使用自己的锁/配额，无需历史N8。这里不变更两类作用域规则。

本页的queue_ab命令属于共享VM的scheduled流程。独立评审机不调用要求N8的VM队列：使用 `build_reference.py --execution-scope independent-reviewer`，完成同一reference后，按 INDEPENDENT-REVIEWER.md 分别对A/B调用 `controlled_build.py --execution-scope independent-reviewer`，两档传入完全相同的reference source/SO/binding。该路径使用评审机自己的授权、锁和配额，不要求本VM的N8历史。

成功后实际文件布局为：

```text
build-ref/NEMU/build/riscv64-nemu-interpreter-so
evidence-ref/configure.exit.json
evidence-ref/softfloat.exit.json
evidence-ref/compile.exit.json
evidence-ref/REFERENCE-BINDING.json
evidence-ref/PRODUCT.json
evidence-ref/RESULT.json
```

每段要求真实stage名、`state=SUCCEEDED`、`exit=0`和实际argv；顶层RESULT须为该reference构建器的成功schema/status。reference-only构建的成功不表示整核Difftest已合格。现存82a3旧clean_build原件与FINISHED三段回执保持其原身份；本补丁不直接适配、归一化或重标这些原件。

## 2. 冻结同一 reference 到新 A/B request

AB_BASE_REQUEST应已填写真实SOURCE/Git context、工具/cache、WORK/archives、两锁/配额等字段；此时不得已有queue-evidence、build-A/B或evidence-A/B。新reference必须在两档构建前选定。

```sh
python3 -E -B "$P/tools/bind_queue_reference.py" --request "$AB_BASE_REQUEST" --reference-build-evidence "$WORK/evidence-ref" --output "$WORK/AB-NEWREF.request.json"
python3 -E -B "$P/tools/queue_ab.py" --request "$WORK/AB-NEWREF.request.json"
```

bind只读编译原件，输出新request，不开任务；它清除旧queue放行、N8许可和有效期，避免继承另一身份的执行授权。新request明确记录mode、实际SO SHA、ref evidence和compile.exit.json，并填入同一source/SO/binding三路径。队列逐项核337代码、锁定源归档、三段退出与argv、PRODUCT、RESULT和binding的compile SHA。

主线重新核收该request的profile与N8/CPU/有效期，才运行：

```sh
python3 -E -B "$P/tools/queue_ab.py" --request "$WORK/AB-NEWREF.request.json" --execute
```

queue不会隐式再建reference，也不会运行DUT。A/B仍依次编译、归档及检查余盘；每档前后都重核同一reference合同，role plan、最终RESULT与PRODUCT必须一致。新模式的resume指纹包含三个退出回执和RESULT/PRODUCT/binding SHA；中途换SO、mode、来源或回执均拒绝。

## 3. 主线复跑与历史证据

主线 `replay_rebuilt.py` 的参数维持原样：`--reference-source "$WORK/build-ref/NEMU" --reference "$WORK/build-ref/NEMU/build/riscv64-nemu-interpreter-so" --reference-binding "$WORK/evidence-ref/REFERENCE-BINDING.json" --reference-compile "$WORK/evidence-ref/compile.exit.json"`。两档各自使用新的build/evidence目录，必须与其编译profile绑定一致；不能在已绑定8fbe的旧core产品上临时换新SO。本补丁不改主线复跑文件。

旧生产8fbe、旧A/B emu、性能和功能原件保持原SHA与原验收范围。新source reference即使SHA偶然相同，仍按本次真实构建与运行回执登记；没有自动迁移历史性能结论。新组合必须由主线运行对应Difftest和验收后签收。

本补丁只完成宿主计划/正负控制，尚未执行新的reference或整核构建。宿主新reference合同正控使用明确的非ELF哨兵与schema fixture，不是native产品证明。旧82a3真实原compile.json仅用于拒绝负控；没有制造82a3的新构建回执。
