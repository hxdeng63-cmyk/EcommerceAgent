# M4-05 历史字节取证报告（部分恢复）

状态（2026-12-04T14:51:23Z，系统 UTC 实读）：

| 目标 | 绑定 | 结果 |
|---|---|---|
| execution_report.json v2（25515B） | review1 `b5dd9f5c…` | **not_recovered** |
| execution_report.md v2（8798B） | review1 `8435fc0b…` | **recovered（字节精确）** |
| services/logistics_review_analysis.py 旧版（49302B） | `2e86a4ef…` | **not_recovered** |

## 已恢复：v2 MD
- 落位：`M4_05_historical_bytes_recovery/recovered__execution_report.v2.md_8798B_`，实测 SHA **8435fc0b… 全等**（8798B）。
- 来源：reviewer 会话 `session-11d8140e…` 05 review1 **seq39**（公开 tool/result，pwsh stdout 7019 字符/raw sha `0ae70760…`）；变换＝转义换行还原+尾换行复原组合中首个全等变体，未改一字。
- 自证：head 含 "# M4-05 执行报告…报告版本 2…generated_at_utc=2026-12-04T14:27:53+00:00"，与 v2 身份自洽。
- 给 root 的 alias 建议：`M4-05/superseded/review1/execution_report.v2.recovered.md`（本辅助不回填旧路径、不倒写 review1）。

## 未恢复及原因
- **json v2**：两档案公开 tool/result（134 条 ≥2000 字符×允许变换）与 tool/call 参数（33 条 ≥8000 字符）均无全等；作者经 `tools/gen_report_v2.py` 本地写盘（全文未过公开消息）；reviewer 对 json 只做 pwsh 哈希/片段；gen_report_v2 依赖 `now_utc()` 且内联扫描随树状态变化 → 精确重放需历史全树字节，按指示不做复杂模拟。
- **service 旧版**：会话无 49302B 全文；逆向移除 `_verified_artifact_index` 补丁两变体均得 49240B/`4c8145c5…`（差 62B，补丁含调用点替换非纯增行）→ 不以近似候选冒称；Temp 全盘 0 副本命中。

## 范围与完整性
只查两个指定原生会话的公开 tool/call+tool/result（assistant analysis/私有内容全程跳过）；项目明确备份位（b01fix 仅业务报告 v2 已归档件、turn7 v1、tools/gen_report_v*.py）与两处 Temp 已查。原始档案只读；当前生产物/review/global 零改动；仅字节级 SHA 全等才称恢复。脚本与中间件存 `Temp/m4_05_historical_bytes_recovery/`。取证状态报告；archive 落位与 B01 注释由 root 决定。
