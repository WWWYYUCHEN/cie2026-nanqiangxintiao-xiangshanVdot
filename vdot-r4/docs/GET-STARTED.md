# 固定版本与复现

发布页列出提交 SHA、`vdot-r4` 标签和资产清单。以下步骤需要 Git、Python 3.11 或更新版本、可用的 GitHub 网络和独立工作目录。先把 `S` 设为发布页登记的完整提交 SHA。

```sh
FETCH_WORK=$(mktemp -d)
TEAM_REPO=https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot.git
git clone "$TEAM_REPO" "$FETCH_WORK/repo"
git -C "$FETCH_WORK/repo" checkout --detach "$S"
REPO=$(cd "$FETCH_WORK/repo" && pwd -P)
P="$REPO/vdot-r4"
ASSET_CACHE="$FETCH_WORK/cache"
OFFLINE="$FETCH_WORK/offline"
python3 -E -B "$P/tools/consume_release_api.py" fetch \
  --tag vdot-r4 --expected-commit "$S" --expected-release-commit "$S" \
  --groups source rtl verification nemu nemu-pruned cross legal functional \
  --cache "$ASSET_CACHE"
python3 -E -B "$P/tools/offline_verify.py" --repo "$REPO" \
  --expected-commit "$S" --cache "$ASSET_CACHE" --work "$OFFLINE" \
  --reconstruct-source --verify-functional-originals
```

`FETCH_WORK` 已存在，用于工程、资产和离线展开。Linux 原生工作根使用另一个**尚不存在**的路径，交给独立工作根准备器创建；不要先对它执行 `mkdir` 或 `mktemp -d`，也不要删除已有目录来绕过新目录检查：

```sh
CANONICAL="$OFFLINE/canonical-selected-source.tar.gz"
NATIVE_WORK="$FETCH_WORK/native-work"
```

继续 [独立 Linux 评审机操作](INDEPENDENT-REVIEWER.md)，其 `WORK` 只是 `NATIVE_WORK` 的兼容别名。`nemu-pruned` 分组单独获取公开裁剪 CLI/reference 的 2,426 条证明；普通 `nemu` 组仅含源码和较早产品的证明。以上离线核验不启动 NEMU、DUT 或编译器。GitHub 当前若仍是 draft，匿名取件脚本会拒绝；使用主线正式发布的实际 `S` 和 tag，不把本地预演提交当最终提交。

从 Git bundle 检出时，先核对发布页登记的 bundle SHA-256，再用 `git clone` 读取 bundle，并按上面的命令固定 `HEAD`。离线核验逐项检查源码、生成 Verilog、测试固件、两种 NEMU 产品的分角色证据，以及 A/B 各 2,062 条整核原始记录。结果目录中的 `FUNCTIONAL-ORIGINALS.json` 记录独立 oracle 复算、逐配置写回、CSR 和 B 的双口观测。

原生复建按 Linux 单档流程执行。A 配置启用 `VFEX0`，B 配置启用 `VFEX0 + VFEX2`。锁定工具环境、源码版本、NEMU reference 和受控命令后复建，再使用整核测试入口复跑。

- [独立 Linux 评审机操作](INDEPENDENT-REVIEWER.md)
- [构建与工具版本](LINUX-SHORTEST-COMMANDS.md)
- [NEMU CLI/reference 复建](REFERENCE-FROM-SOURCE.md)
- [新构建整核逐 ID 复跑](REBUILD-REPLAY.md)
- [整核配置和测试证据](../evidence/ACCEPTANCE-MATRIX-MAIN.json)
- [合法配置、机器码和操作数范围](../spec/SPEC.md)
- [资产清单与 SHA-256](../assets/INDEX.json)
