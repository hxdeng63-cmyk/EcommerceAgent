# U3-01 SQL 指纹订正追加（sql_corrective_addendum）

- stage：U3-01　kind：sql_corrective_addendum　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185
- actual_turn：3（以 root 公开回合核验为准）　core_report_actual_turn：2
- 订正对象：`docs/implementation/U3-01/execution_report.json`（sha256 `205b5bc5…6f0`，未修改）
- ready_for_review：true（未自批，非审批；供同一 Flash 专项补审）。已停写。
- 机器可读版：[sql_corrective_addendum.json](sql_corrective_addendum.json)

## 问题

原 `evaluation/unified/u3_01_real_e2e.py` 的 `sql_fingerprints` 对键名含 `sql` 的字符串一律再做一次 SHA-256。report 内的 `stats.monthly.executions[i].sql_sha256` 本身已是指纹 token，再哈希得到 hash-of-hash，却被写成「SQL 指纹」。例如 v2 June 报告内 token 为 `5114eb39…30d1`，报告里写的 `de8795b7…cf42` 是该 token 的再哈希。

## report 内 sql_sha256 的真实计算对象

不是预设，而是读源码后以真实回放验证得出：**对渲染后的完整语句文本做 SHA-256，且该文本就是发往 Doris 的语句。**

| 源码 | 位置 | 作用 |
|---|---|---|
| `services/monthly_analysis.py` | L188 `_run`、L219/L224 `answer` | `SQL_X % {"a": "'YYYY-MM'"}` 渲染；同一字符串传入 `execute_approved` 并存入 `executions[].sql` |
| `services/doris_client.py` | L194 `execute_approved`、L215 | guard → 版本快照 → 只读账户连接 → `cur.execute(sql)`（无绑定参数） |
| `services/commerce_facade.py` | L243 `_sha_text`、L252 | `_sha_text(executions[].sql)` 写入报告的 `sql_sha256` |
| `agent/commerce/nodes.py` | L289 | sql_node 同一算法写入 step payload |
| `agent/unified/catalog_ext.py` | `register_authorized_extensions()` | 会话路径注册 `month_overview_2018_07` 等已授权目录键 |

各文件 SHA 与行号见 JSON 的 `source_semantics`。

## 四个字段的区别

| 字段 | 含义 | v2 June | v2 July |
|---|---|---|---|
| `sql_template_sha256` | 模板常量原文（含 `%(a)s`） | `46744fa4…` | `46744fa4…`（同一模板） |
| `original_report_sql_token` | 原 report 内既存指纹 | `5114eb39…30d1` | `88d92a7d…7f78` |
| `executed_statement_sha256` | 本次回放实际发往 Doris 的语句文本 | `5114eb39…30d1` | `88d92a7d…7f78` |
| `wrong_outer_double_hash` | 对 token 再哈希（原报告误用值） | `de8795b7…cf42` | `def78537…a92b` |

month_overview 链上 token 与 executed 相等、与模板指纹不同。`bind_params` 不适用：`cur.execute(sql)` 不带参数，月份在渲染期内联（记录为 `bind_args=[]`）。

## 真实只读回放（attempt3，权威）

入口与生产一致：`MonthlyAnalyzer().answer(key)` → `execute_approved(sql)`。连接代理只在 `cur.execute` 处记录语句，真实连接原样透传。目标：只读 app 账户，`127.0.0.1:9030`（凭据未输出）。观察时间 2026-12-12T15:35:02Z，单次约 0.013 s，guard: Select / `commerce_dw.ads_v_sales_overview` / has_limit。

实际发送语句（July）：
`SELECT o.ym, o.revenue, o.orders, o.coverage_status, o.comparable, o.m10_mom_pct, o.avg_order_value, o.policy_version FROM commerce_dw.ads_v_sales_overview o WHERE o.ym = '2018-07' LIMIT 2`

| 任务 | 目录键 | 重建哈希=token | 实发哈希=token | 数值对照 |
|---|---|---|---|---|
| `ct_a9f8361449a14f8e`（API A2） | `month_overview_2018_06` | 是 | 是 | M01 856077.86、M02 6099、M04 140.3636432202 全等 |
| `ct_cd10c115d9f148d5`（API A3） | `month_overview_2018_07` | 是 | 是 | M01 867953.46、M02 6159、M04 140.9244130540 全等 |
| `ct_cd725401acf34982`（页面） | `month_overview_2018_06` | 是 | 是 | 同 June，全等 |

数值用 Decimal 比较，原始值与回放值逐位相等。无 mock、SQLite 或结果复制；未发起模型请求；未启停任何服务。

保留的尝试：attempt1（July 失败：回放前未注册会话路径的目录扩展键）、attempt2（页面任务因调用方相对路径错误未跑）、attempt3（全部成功）。

## 被订正的原报告字段

| 位置 | 原值含义 | 应为 |
|---|---|---|
| 候选 2 报告 `/test_results/real_end_to_end/api_thread_A/A2/sql_sha256` 与 `A3/sql_sha256`、md 表「报告 / SQL 指纹」A2/A3 行 | `wrong_outer_double_hash` | `original_report_sql_token` = `executed_statement_sha256`（上表） |
| `output/u3_01/v2/evidence_manifest.json` 的 `/thread_A/report/A2|A3/sql_sha256` | `wrong_outer_double_hash` | 同上 |
| `output/u3_01/v2/real/run1/` 各结果内 `task_evidence.sql[].sha256` | 对 token 的再哈希 | 其 `path`/`head` 指向 report 的 `sql_sha256` 键，值本身即 token |
| 候选 1 保留报告及 `output/u3_01/evidence_manifest.json` 同名字段 | 页面一处把 token 写成 SQL 指纹；A2/A3 为再哈希 | 原件不改；v1 运行本轮未回放，不外推 |

原 e2e 的 `task_evidence.sql[].sha256` 字段此后不能当 SQL 文本指纹引用，后续复用 `evaluation/unified/u3_01_sql_evidence.py`。

## 诚实边界

- 这是现在执行的只读回放，不是恢复旧 SQL 原字节：原始运行只保存了指纹与前缀，没有语句全文。
- 生产期实际发送的文本未被保存；结论依据是同一源码路径下重建语句哈希与原 token 相等。
- 回放只覆盖 month_overview 链的三个 v2 任务；B1（late_rate_month）和 v1 运行未回放。
- 原页面/API 记录、原执行报告、原 e2e 脚本、旧独立审批均保持原样。

## 变更

全部为新增：`evaluation/unified/u3_01_sql_evidence.py`、本追加 `.json`/`.md`、`sql_corrective_evidence/**`（attempt1–3 原件）、`Temp/u3_impl/U3-01/sql_corrective/**`、`output/u3_01/sql_corrective_v1/**`。既有文件零修改。

阻断发现：无。
