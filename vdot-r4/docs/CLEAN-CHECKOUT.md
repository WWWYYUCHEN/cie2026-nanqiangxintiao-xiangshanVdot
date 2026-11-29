# 从 GitHub 固定提交复现 VDOT

打开 `vdot-r4` Release，取提交散列写入 `S`。`WORK` 为独立的空工作目录。以下命令校验提交、团队历史路径、归档散列、A/B 生成 RTL 和测试输入，并重建整核源码。

```sh
REPO="$WORK/repo"
ASSET_CACHE="$WORK/assets"
TEAM_REPO=https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot
mkdir -p "$WORK"
git -c http.version=HTTP/1.1 clone --branch vdot-r4 "$TEAM_REPO.git" "$REPO"
git -C "$REPO" switch --detach "$S"
P="$REPO/vdot-r4"
python3 -E -B "$P/tools/verify_public_checkout.py" --expected-commit "$S" --require-final
python3 -E -B "$P/tools/consume_release.py" fetch --expected-commit "$S" --cache "$ASSET_CACHE" --base-url "$TEAM_REPO/releases/download/vdot-r4"
python3 -E -B "$P/tools/offline_verify.py" --repo "$REPO" --expected-commit "$S" --cache "$ASSET_CACHE" --work "$WORK/offline" --reconstruct-source
```

源码重放包含 125 个锁定仓库落点和逐文件补丁。整树规范归档 SHA-256 为 `4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977`。验证器还核对每档 1,666 个生成 RTL 文件、八个可执行测试输入、逐配置功能记录和 NEMU 源码成员。[资产散列和下载范围](../assets/INDEX.json) · [源码变更范围](SOURCE-SCOPE.md)

GitHub API 也可按固定标签取件。缓存可供离线复核及后续构建使用。

```sh
python3 -E -B "$P/tools/consume_release_api.py" fetch --tag vdot-r4 --expected-commit "$S" --expected-release-commit "$S" --cache "$ASSET_CACHE"
```

随后用 `prepare_source_git.py` 从规范归档准备独立源码目录，再按 Linux 指南构建 NEMU reference 和 A/B 整核。每档构建回执保存实际配置、工具及产物散列。文档和答辩附录给出逐配置证据与复跑入口。[Linux 构建与验证](LINUX-SHORTEST-COMMANDS.md) · [竞赛材料](COMPETITION-DOCUMENTS.md)
