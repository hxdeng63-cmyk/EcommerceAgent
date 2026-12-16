# D05 执行报告（round2）— D05-review-1（B-01..B-07）定点退修

> 状态：`ready_for_review`（停等同一独立审查者；不自批、不进入 D06）。
> **字面命令**：`python -X utf8 scripts/smoke/doris_model_smoke.py`（真实两轮幂等运行；认证仅从 deploy/doris/.env.local 读取，不入 argv/产物）。
> **OVERALL: PASS**——两轮 COUNT/DISTINCT/金额逐项相等（幂等实测）；DB COUNT 全部=独立源推导期望；六维键唯一；全组合扇出断言通过。

## 修复对照（DB 实测）

| 阻断 | 修复与 DB 证据 |
|---|---|
| B-01 三类 DWD | `dwd_fact_order_item`(13)/`dwd_fact_payment`(10)/`dwd_fact_review`(9) 实建装载；source_file/source_row_no/batch_id 追踪；review_key=DS02 源 ordinal 不重编；valid 标志 |
| B-02 六维 3 倍重复 | TRUNCATE 自有表重建；**DB COUNT 实测** 791/73/9/7/9/16 全等于独立期望；两轮相等 |
| B-03 扇出 | 8 组合断言全过；**dim_date 唯一日键 d** 关联不放大（ym 非键）；禁止 SUM(DISTINCT)/DISTINCT 掩盖 |
| B-04 geo | **16 组 (zip,state)、样本 0 跨州**（48=3 倍重复删除）；『8 跨州』标注为全源口径不适用样本；expected 独立推导 |
| B-05 policy-v2 | dws_sales_monthly_v1 **UNIQUE KEY(ym)** + coverage_status/comparable/mom_pct/policy_version；2018-08 样本月=tail→M10 NULL 原额保留；ADS 输出 m10_mom_pct+门禁字段（sample 标注）；D04 未改 |
| B-06 文档一致 | 字典/ER/报告行数由 counts_db_actual 机器生成 |
| B-07 | 持久入口 `scripts/smoke/doris_model_smoke.py` + `d05_sample_load.sql`/`d05_verify.sql`；边界：全量装载=D06 |

## 关键实测（round2）

- 三类 DWD 行数 **13/10/9**；**UNKNOWN 真实样本**（空品类订单 0046e1d5→UNKNOWN 7.79 BRL rnk9）；未译 2 类原名在案（非 UNKNOWN）。
- M13 排除真实计数：missing=0/time_anomaly=0、late=1/base=8（DWD 标志列计数）；N-04 分列：delivery_duration_days=actual−purchase（负=异常标记）、late_lag=actual−estimated（负=提前不排除）。
- N-05：answer NULL 源=0——防御分支保留，边界承认。
- 空品类发现订正：products **610 行**空品类（round1 探查脚本转义事故误报 0——留痕）；空品类订单 0046e1d5 为真实 delivered 单。

## 边界

全量装载=D06；RFM/SCD/7 主题不在范围；不改 DS02/D03/D04 与 M11 归集；reviews/全局文档未动；凭据零打印零落盘。
