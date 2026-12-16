# D06 执行报告（final executor，ready_for_review，未自批）

- 生成：2026-12-04T01:25:07+08:00；执行者：session-d51472b8-38a8-4c2d-af53-d91cbf630cad（dispatch: `docs/implementation/runtime/D06_final_executor_pro_dispatch.json`）
- **最终状态**：gate=open；active DV=`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库=`commerce_dw_cand_gb1bc516f5a49_r01`（generation=rehearsal_b）；batch/run=`b_8f61fb4d2d721259_ebecf682`；5 视图终点全部解析进该库（4 直接+ads_v_sales_overview 传递）；依赖图 consistent=true；候选恰 23 BASE TABLE。
- **门禁现状**：7DQ+geo 全 ok；`reconciliation.metric_checks[9]`（唯一数值权威）9/9 match 且双侧证据非 None；DQ10 独立实测 pass（diffs=[]，两遍 23 表全字段多重集一致）；发布器对当前实况门禁 recheck=true。
- **identity**：DV=`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；6 核心源码冻结 hash 见 `docs/implementation/D06/final_frozen_sources.json`（与当前文件一致已复核）。dq10/release 业务盐保持强绑定，未移除、未允许旧 manifest 重用。

## 真实命令链（全部项目 venv 解释器；exit code 实录）

- `.venv/Scripts/python.exe -X utf8 etl/d06_load_doris.py --generation rehearsal_b --rounds 2` → exit 0
- `.venv/Scripts/python.exe -X utf8 etl/d06_transform_dq.py --manifest data/warehouse_runs/b_8f61fb4d2d721259_ebecf682/run_f336828313cc/manifest.json` → exit 0
- `.venv/Scripts/python.exe -X utf8 etl/d06_dq10.py run --manifest <M_B> --out docs/implementation/D06/dq10_result_b.json` → exit 0
- `etl/d06_release.py publish --manifest <M_B> --results docs/implementation/D06/d06_results.json --dq10-result docs/implementation/D06/dq10_result_b.json --fail-after view:dws_logistics_monthly --rehearsal` → exit 4；converge={"converged": true, "restored": ["dws_logistics_monthly", "dws_sales_monthly"], "pointer": "pointer_restored"}
- `etl/d06_release.py recover --direction rollback` → exit 0
- `etl/d06_release.py publish --manifest <M_B> --results R --dq10-result P（第 1 次合法发布 B）` → exit 0
- `etl/d06_release.py rollback` → exit 0
- `etl/d06_release.py publish --manifest <M_B> --results R --dq10-result P（最终合法发布 B）` → exit 0
- `etl/d06_release.py status --live` → exit 0

## 真实故障与修复（本会话）

- **fault**：真实 Doris SHOW CREATE VIEW 回显为每输出列补 `AS `列名`` 自别名，_def_body 未归一 → _classify 在实库对 4/4 live 视图判 unknown（Temp/d06_classify_probe.py 实证），恢复/回退将拒绝恢复
  - **fix/resolution**：etl/d06_release.py _def_body 增加仅判等用的自别名剥离（不改写持久 DDL）；修后实证 classify 正确（live==new）
- **fault**：首次 failpoint 在门禁步被拒（exit 2 未触 DB）：release 验证器读旧 schema（DQ 旧名+flat reconciliation），与 transform canonical（metric_checks 权威+新 DQ 名+geo 项）不匹配
  - **fix/resolution**：etl/d06_release.py：DQ_REQUIRED 改为 transform 真实名并新增 DQ01_geo_content_integrity_double 必查（收紧）；validate_metric_gates 读权威 reconciliation.metric_checks（actual/expected 证据非 None），保留 flat 兼容形态；tests/etl/test_d06_lifecycle.py 同步 3 处硬编码名并新增 C11/C12/C13（86/86 PASS；transport 57/57 PASS）；DV 再演进并重载
- **fault**：d06_progress.json 声称 g961ea14 已装载（run_4ecaad028f52）——实库无该库、manifest 实为 g92b4a7405007（dv=92b4a74）；且无任何 manifest 匹配当时当前 DV
  - **fix/resolution**：以实库+manifest 为准（root loaded_target_probe 一致），按冻结代码真实重载，不采信 progress 声明

## A 不可变与 A/B 差异契约解释

- A（`commerce_dw_cand_gd6028d621936`，DV `d6028d62…`）全程只读：演练/回退后 spot digest+key_metrics+5 视图 SHA 与演练前基线全同（`rehearsal_recovery_verification.json`、`baseline_a_readonly.json`）。
- B vs A：20/23 表 rows+content 摘要全同；3 张 DWD 事实表差异**仅 batch_id 追溯列**（A 行=cb416a07 旧 loader 身份 / B 行=ebecf682 当前身份）；排除该列后业务内容摘要全同——符合 ADR-002，非业务差异。

## superseded（不当 current）

- 本会话 B 代次链：961ea14 → 70bb02e2 → **b1bc516f（final, active）**；旧 B 证据已改名保留（`d06_results_961ea14_superseded.json` 等 6 件）。
- progress.json 中“g961ea14 已装载”声明与实库/manifest 不符（实为 92b4a74），本会话以实库为准真实重载。

## 边界（未执行/不声称）

- DQ08 评论索引、完整 DQ09 跨 KB、Agent 链：未执行；G2 前不连 SQL Agent。
- 缺失状态 cold bootstrap 未实库验证；Doris 引擎 4.1.5（5.7.99 仅协议兼容串）。
- 9 张 ODS 并非全有 3 物理元数据列：source_row_no 仅 items/payments/reviews；batch_id 仅 DWD 三事实表物理携带，其余追溯在 manifest/chunkledger。
- 本报告不构成审批：G2/D06 由 root 派独立 fresh flash 裁决。

## 证据文件（sha256 见 execution_report.json evidence_files）

- `final_canonical_verification.json` / `final_frozen_sources.json` / `rehearsal_recovery_verification.json` / `baseline_a_readonly.json`
- B：`data/warehouse_runs/b_8f61fb4d2d721259_ebecf682/run_f336828313cc/manifest.json` + `d06_results.json` + `dq10_result_b.json`
- A：`…_cb416a07/run_3172e822002b/manifest.json` + `release_evidence_primary.json`
- 隔离回归：lifecycle 86/86、transport 57/57（Temp 全量输出留档）
