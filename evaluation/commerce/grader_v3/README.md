# grader_v3（已集成；root 审批前非正式）

最终 namespace：`evaluation/commerce/grader_v3/`。来源：候选作者（独立 flash）交付于
`Temp/m5_grader_v3_candidate/candidate_files/`（候选原字节完整保留），生产集成作者核对
SHA+diff 后拷入，并作唯一集成增改（B6-meta，root BF02/D6 裁决）。

- 判据/阈值/status/partial eligibility/24 分母/R10 错误成功硬阻断全部继承 grader_v2 冻结原文不变。
- 候选机械修复：B1（late_rate 键连字符）、B2（chk.oracle_ref 冗余根前缀）、
  B3（oracle 点路径当字面键 ×2 处）、B4（图点空值等价）、B5（L-02 pinned_refs 补 `.row`），
  B6（月度图点 renderer 镜像核验：Top12 cap=services/commerce_reports.py L62 `rows[:12]`；
  点↔行 label+value 双镜像；排行面金额降序；点数恰=min(cap,行数)）。
- B6-meta（集成者唯一增改 `_check_chart_display_meta`）：被截断 dataset（rows_total>cap）
  必备 `stats.chart_display` 元数据且逐字段核真（top_n/rows_total/rows_shown/truncated/
  selection/source_ref/sql_sha256/value_column）；缺失/假声明=fail；未截断 dataset 可选但
  声明必须真实。生产侧对应产出=services/commerce_report_surface_v2.py（v2 变体）。
  r1（无 meta 时代）重判时 B6 四例保持灰区失败——绝不为了抬旧分数放宽。
- 根源证据：Temp/m5_round1_grading_diagnosis（独立诊断）+ r1_20261205T174402Z 只读实证。
- pending P1（M-02/M-03 binding↔code Δshare 表分歧）由 root/独立审批者裁决；候选保持 v2 原语义。
- freeze manifest 与机械校验：`freeze_manifest_gen.py` → `freeze_manifest.json`；
  `validate_grader.py`（exit 0=全过）。
