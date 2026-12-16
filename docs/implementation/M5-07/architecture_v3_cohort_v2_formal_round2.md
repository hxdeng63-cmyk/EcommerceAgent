# commerce cohort_v2 最终架构与运行说明（M5-07 正式第二轮后版本；新路径）

授权链：用户整批授权 M5-00..07 → root [M5-07_repair_v2_authorization.json](../runtime/M5-07_repair_v2_authorization.json)
（SHA=60eacac3…）→ root 补充裁决 [M5-07_repair_v2_decisions.json](../runtime/M5-07_repair_v2_decisions.json)
（SHA=a34c2e46…）→ root 采用 [M5-07_freeze_adoption_v3.json](../runtime/M5-07_freeze_adoption_v3.json)
（SHA=a0bddab6…，active=[freeze_manifest.json](../../../evaluation/commerce/grader_v3/freeze_manifest.json)
SHA=95688d5d…）。作者=整改生产集成作者 session-c115d6a2；本文为新最终说明，
[冻结 runbook](commerce_cohort_v2_runbook.md) 与 [v1 架构文档](architecture_v2_cohort_v1.md) 原文不动。

## 1. 生产架构（cohort_v2，全部已批/已采用源，零 eval/oracle/Temp 运行时依赖）

```
用户问句（00 契约；normal payload 原题逐字）
  → POST /api/commerce/tasks（05 api/commerce_app.create_app(runner=production_runner_v2)）
  → CommerceWorker（SqliteSaver checkpoint/事件/幂等 store）
  → run_commerce_graph(planner=v2, fns=cohort_fns_v2)          ← 04 公开接缝
      ├ planner：真实 CommercePlanner(prompt_path=planner_system_v2.md)
      │   · 通用缺省比较组策略（logistics M16 差评率：late/on_time 统计参照，产品策略在
      │     prompt 文本中由真实模型自行输出；无 NL 关键词 Python 构造）
      │   · metrics_monthly per-intent 允许表（构建时与 METRIC_BY_INTENT×ALIAS_TO_METRIC_ID
      │     failclosed 自检；CategoryTop 不声明 m01；diagnostic 省略 metrics_monthly）
      │   · logistics 缺省声明完整核心统计集（bad_review_rate/rated/unrated/late_orders_full/
      │     on_time_orders_full）——修复 r1 L-11 漏申报
      ├ sql/analysis：真实 Doris（已批 MonthlyAnalyzer/catalog 键 + m4 cohort 统计链）
      ├ retrieve：真实 RAGFlow（≤800 已索引候选，六重审计）
      └ report：surface v2 投影（原 builder 先行，纯增量）
          · logistics：复用已批 surface_v1 enriched 四函数（cohort/all_orders_global/
            m13_global + 全平台总体 D04 率；本次筛选与全平台参照显式分列）
          · monthly：chart_display 截断元数据（top_n/rows_total/rows_shown/truncated/
            selection/source_ref/sql_sha256/value_column）+「前N项/共M项」真实标题
          · month_pair_compare：stats.category_delta 真实品类贡献变化（Δshare_pp=
            round4 份额差×100，遵冻结 oracle 定义；双 SQL sha 溯源；MD 表全部条目）
  → 00 严格 gate / validate_node（前后快照+KB 版本+oracle 对照 failclosed）
```

provider/model（glm-5.3-flash）/HTTP 预算（READ_TIMEOUT_S=30s，max_attempts=1）/读超时=旧默认零改。

## 2. 判据面（grader_v3，已由 root 采用）

- 24 业务例四维判分（intent_condition/sql_numbers/chart_numbers/citations_versions），
  目标≥22/24，任一 succeeded 内容错误=硬阻断（R10）；
- B1..B6 机械修复（候选 pro27）+ B6-meta（截断 dataset 元数据必备核真）+ P1（M-02 Δshare
  表缺席=ref_not_exposed 不计分子；在场错值=硬阻断；M-03 无新增 Δ 强制）；
- 全部显示点↔源行 label+value 镜像；C01 读 DUT 率字段+恒等式；L-02 真实 8/0/0；
- O-8/F-8 分母原样（零模型注入路径如实分列，不计模型正确率）。

## 3. 正式第二轮结果（r2_20261206T010806Z；已见回归，非盲测/非人工gold）

| 门禁 | 结果 |
|---|---|
| 业务正确（分母24固定） | **23/24 ≥ 22 → target_met** |
| wrong-success 硬阻断 | **0**（g5_blocked_by_wrong_success=false） |
| O-8（超范围/澄清） | 7/8 pass（O-03 fail：模型两次输出非法 intent=marketing_roi，未产出合法 unsupported 形状——真实模型行为，如实保留） |
| 故障/生命周期 8 | 7/8 pass（F-08 grader-fail=runner F-08 checks 级 shared 字段未填充的集成缺口（证据登记遗漏，非 DUT 行为；run 级 shared_unchanged=true 在案）；其余 7 例全过真实 guard/时序） |
| 未满分三例透明清单 | M-03 task failed（GATE_REJECTED/CHAIN_PARAM_MISMATCH：模型把 compare 带到 monthly 链——真实行为偏差，保留不改）；O-03（如上）；F-08（如上） |

- 唯一 ID 40/40；无超时；零 dedup 污染（created 断言全过）；shared_unchanged=true。
- 真实调用分列：34 normal 例=真实 glm-5.3-flash（48 次有界调用/48 成功响应/13 例用修复轮；
  rule_shortcut_used=0 全 traces 实证）；6 harness 例=模型0（deterministic 注入，恒标记）；
  F-05/F-06=normal_transport 真实模型（包含在 34 内），fixture 0 模型仅补充不替代。
- r1 官方 4/24 与 grader 诊断 9/24 原样保留（不作为本轮成绩对照基线混写）。

## 4. 运行/UI 联验证据（本轮新增，旧图未覆盖）

- 截图目录 `screenshots/formal_round2/`：M-02 Δ表+TopN 标题、L-01 cohort/全平台对照分列、
  F-06「低样本·探索性」badge（06 期未实测项本轮真实触发）、F-07 interrupted 横幅+真实事件序列。
- MD 下载字节 sha 与 run 产物双核一致（L-01/M-02）；刷新零新执行（事件数不变）；
  dedup 复用=恢复原任务零模型调用（与 harness 模型0 分列）。
- 查看用实例使用后已全部停止（命令行归属核验；8765 demo 未触碰）。

## 5. 边界保持（未变项）

Doris 真实数据 Version（b1bc516f…）；KB3 类 28 条；8 原件指标 20 之内；剩余完整 6KB/人工金标/
生产集群/MarketingFunnel 入仓等边界保持；人工 gold=false；原 V1 完整 G5=false（V1 独立轨道）。
