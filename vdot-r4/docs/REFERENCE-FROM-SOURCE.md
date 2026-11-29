# 从公开 NEMU 源码构建共同 reference

公开 `ref-source.tar.gz` 保留 ref 角色配置、两处继承 tval 钩子及 337 项共同代码，裁去独立 SimPoint 工具载荷。原 A/B 生产 8fbe、较早 source-only 1e8、公开裁剪 82a 三个 reference 分别有自己的身份和证据；本次重新构建的 SHA 以实际产物为准。[产品边界](NEMU-PRODUCT-BOUNDARIES.md) · [公开裁剪实测](NEMU-PRUNED-REPLAY.md)

从 [固定取件入口](GET-STARTED.md) 继承 `FETCH_WORK`/`OFFLINE`，从 [独立工作根与真实 doctor](INDEPENDENT-REVIEWER.md) 继承 `NATIVE_WORK`、`TOOLS_QUALIFIED`。共享 VM 的同一流程使用主线现有 scheduled-vm 排程，不从本页另开重型作业。

```sh
: "${FETCH_WORK:?existing download root required}"
: "${NATIVE_WORK:?prepared native root required}"
: "${TOOLS_QUALIFIED:?actual native_doctor receipt required}"
WORK="$NATIVE_WORK"
PUBLIC_NEMU_PACKET="$FETCH_WORK/offline/public-nemu-source-only"
python3 -E -B - "$PUBLIC_NEMU_PACKET" "$TOOLS_QUALIFIED" <<'PY'
import hashlib, json, pathlib, sys
packet = pathlib.Path(sys.argv[1])
archive = packet / 'ref-source.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == '7e33cbf18e2cf55c484b2a142f5008f002727abca5a0637127a72143feccd866'
assert (packet / 'ref-MEMBERS.json').is_file()
tools = json.load(open(sys.argv[2], encoding='utf-8'))
assert tools['qualified_for_new_profile'] is True
assert tools['native_build_executed'] is False
PY
python3 -E -B "$P/tools/build_reference.py" --execution-scope independent-reviewer \
  --packet "$PUBLIC_NEMU_PACKET" --tools "$TOOLS_QUALIFIED" \
  --output "$WORK/ref-work" --evidence "$WORK/ref-evidence"
```

`ref-work` 和 `ref-evidence` 须不存在。plan 读取真实完整 doctor 回执但不执行编译；`TOOLS.metadata.json` 只能用于静态准备，不能替代 `TOOLS_QUALIFIED`。不要引用一个尚未生成的 `$WORK/TOOLS.json`。

独立机器拥有者填写 reference-role lease，绑定真实 plan 中的 role/source_root/output/evidence、ref tar SHA、tools 回执 SHA、自有两锁、授权、期限、CPU和资源 policy。同一命令追加下列参数后才执行：

```sh
--owner-lease "$LEASE_REF" --resource-policy "$WORK/RESOURCE-POLICY.json" --execute
```

该行仅是追加参数。共享 VM 保持 scheduled-vm 的原 N8/两锁合同，按 [共同 reference 队列](AB-COMMON-REFERENCE.md) 执行。当前实际 Linux 编译及共享资源资格由现有 native 作业负责；本页不声称新的编译已经发生。

构建器依次运行 configure、RISCV SoftFloat、app，均 `make -j1`、`CCACHE=`、`git_commit=`，使用公开 ref 配置（CONFIG_SHARE=y）。保存 argv/env/stdout/stderr/time/resources 和阶段 exit；第一处失败停止并保留原件。只有成功才有：

```sh
COMMON_REF_SOURCE="$WORK/ref-work/NEMU"
COMMON_REF_SO="$COMMON_REF_SOURCE/build/riscv64-nemu-interpreter-so"
REF_BINDING="$WORK/ref-evidence/REFERENCE-BINDING.json"
REF_COMPILE="$WORK/ref-evidence/compile.exit.json"
python3 -E -B "$P/tools/check_common_reference.py" \
  --source "$COMMON_REF_SOURCE" --so "$COMMON_REF_SO" --binding "$REF_BINDING" \
  --output "$WORK/REFERENCE-STATIC-IDENTITY.json"
```

该 identity 只核代码、实际 SO、layout、binding 和编译回执，仍为 `reference_loaded=false`。A/B 使用同一 SO 和 binding；新的整核 Difftest/功能资格须实跑，不能预贴 8fbe、1e8 或82a的历史散列。历史 sibling-obj 与 source/build 是独立布局，不补造链接满足检查。

公开 ref 的独立 API 自检见 [NEMU 运行自检](NEMU-PRUNED-REPLAY.md#新产品自检)。公开 CLI 使用另一份 `cli-source.tar.gz`、CONFIG_SHARE=n 及独立输出；`build_reference.py` 不编译 CLI，也不替代其自检回执。
