# A 构型依赖链延迟实测与复算

测速使用通过整核功能验收的 A 构型。在同一 ELF 内配对 VDOT、完整标准 RVV 候选与空链。VDOT 覆盖写以向量源形成依赖，累加写以旧目的形成依赖。记录 `rdcycle`、`rdinstret`、实际链长和完整结果，逐对扣除空链，再比较每个 ID 最快的已验证等价 RVV。B 构型提供功能、差分和基线等价结果。

[266 项结果](../竞赛提交_R4/相关证明材料/延迟结果/COMPARISONS.tsv) · [证据和散列](../evidence/STAGE33-A-LATENCY.json) · [原始档案](https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot/releases/download/vdot-r4/A-timing-evidence.zip) · [原始索引](https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot/releases/download/vdot-r4/ORIGINALS-A.json) · [逐窗口数据](https://github.com/WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot/releases/download/vdot-r4/A-materials-data.zip)

将 `ORIGINALS-A.json` 与 `A-timing-evidence.zip` 放在同一目录，对具名 `.vs` 配置运行以下命令。每个配置可替换 `--id`。使用 Python 3.11 或更新版，从检出根目录调用。

```sh
python3 -E -B vdot-r4/tools/aonly-producer/replay_A_id.py \
  --originals-A ORIGINALS-A.json --originals-A-sha256 8fcc7910d4f862f50985c2fb978f6509bf378c7280857b8bbda60d8c96c586f6 \
  --timing A-timing-evidence.zip --id v128-el64-e8-mf4-ac-vs
```

最终采用静态 128 步协议的两轮数据。VDOT 净周期 903、888，最快标准 RVV 的净周期两轮均为 836。以净中位数归一化，分别为 6.996 和 6.531 周期/步，倍率为 0.934×。标准 RVV 对固定源的预计算在每个窗口中执行一次，其成本计入 836。归档也保留此前因分辨率门限未采纳的窗口。
