# 标准 RVV 基线与整核等价验证

签版矩阵包含 `.vv`、`.vx`、`.vi`、`.vs`、`.wv`、`.wx`、`.wi` 的 266 个合法配置。每个配置覆盖规格规定的源准备、分组、目标字段与覆盖写或累加写。基线用标准 RVV 指令完成同一运算，按配置测量常规序列和适用的同输入优化序列。逐配置的候选名称及其 A/B 核验结果见 [等价性矩阵](../evidence/STAGE32-PER-ID.tsv)。

| 验证对象 | 数据范围 | 结果 |
| --- | ---: | --- |
| 香山整核配置 A 与 B | 266 个配置、519 个候选、1,038 个候选端点 | 目的结果、源与中间寄存器保留、向量 CSR 和完成签名通过 |
| 共同生产 NEMU reference | 266 个配置、1,075 个标准 RVV 候选 | 实际内存回读与两套独立整数 oracle 一致 |
| 实际计数边界 | A/B 共 48 个正向窗口和 2 个预期 BAD | 两档的周期计数步长均为 1，退休计数修正均为 0 |

A/B 共用同一套生产 reference。两档按相同 ELF 和样本坐标配对。整核证书关联 126 份原始运行回执、4,204 条实际内存记录和 1,064 条 VDOT 活动写回。 [证书与产品散列](../evidence/STAGE32-EQUIVALENCE.json) · [独立复核证书](../evidence/STAGE32-INDEPENDENT-CERTIFICATE.json)

## 复现入口

[固定版本与取件方法](GET-STARTED.md)介绍了按资产散列下载的方式。选择 `stage32` 组可获得正式证书和计数器/NEMU 补充证据。补充包中的 `verify_auxiliary.py` 从实际内存回读重算四组边界控制和 NEMU 的 1,075 个候选，运行命令及依赖资产列于包内 README。 [资产目录](../assets/INDEX.json)

## 离线复算

从发行资产清单读取四个归档的 SHA-256。`CERT` 与 `SUPPLEMENT` 分别指向 `stage32` 组内的证书和计数补包，`FUNCTIONAL` 指向 `functional` 组内的整核原始证据包，`CAPTURES` 指向整核计时原始证据包。对应的 `*_SHA` 取自当前固定提交的[资产目录](../assets/INDEX.json)。

```sh
python3 -I -B "$P/tools/verify_stage32_payload.py" \
  --certificate "$CERT" "$CERT_SHA" \
  --supplement "$SUPPLEMENT" "$SUPPLEMENT_SHA" \
  --asset "$FUNCTIONAL" "$FUNCTIONAL_SHA" \
  --asset "$CAPTURES" "$CAPTURES_SHA" \
  --primary-zip "$CAPTURES" "$CAPTURES_SHA"
```

复算应返回四份实际计数控制、五份 NEMU 原始载体，以及证书与计时归档内全部 126 份主计划回执的关联结果。计数与 NEMU 复算验证 48 个正向窗口、两项预期 BAD 及全部 1,075 个标准 RVV 候选。Python 3.11 或更新版本可直接从归档读取数据。
