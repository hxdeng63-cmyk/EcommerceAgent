# MC-03 独立审批（MC-03-review-1）— 显式 v2 profile 的 M07/M08/M09 候选实现

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **21**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **12**
- 报告：`docs/implementation/MC-03/execution_report.json`
  SHA256 `1467f3527365185efb67b504a5924e039fdadcf545c1d79ff62ce77bf9352ce6`
- 停写清单：`docs/implementation/runtime/MC-03_stopped_manifest.json`
  SHA256 `c2919fa8c8fe06ee5c0554c5f7e27b6cac51926ab4e6f2cd4c7f4e97d2ddaaf2`——**55 项逐一实算 0 缺漏**
- **判定：pass**。`production_metric_coverage=8/20`、`integration_pending=true`、`activation_approved=false`——不覆盖生产整合/上线；M19 数据前置与 DV-04 RB-1 等 release hold 保持。
- `candidate_metrics_implemented=["m07_order_cancel_rate","m08_observed_distinct_customers","m09_observed_repeat_purchase_rate"]`（逐项经我方独立真实库调用验证）。

## 一、演进授权与不变性（预派发见证核验）

- pre_dispatch manifest（`1bdbeeda…`）：4 文件中 `__init__.py` 现字节==旧字节（未动）；catalog/engine/cli 三件已演进且**归档原件逐一为有效旧字节见证**——已授权演进非越权。
- `must_remain_unchanged`：旧 v1 catalog（`ee4251e0…`）与 A 批测试（`ec56384b…`）字节保持 ✓。
- **A 批 14 条签收 SQL 在 v1/v2 引擎下重编译逐字节相等**（14 组合覆盖 scalar/month/双 status_scope/caliber/空窗）——A 真值证据按同 SQL+同参数+同 dataVersion 复用；独立 M03 June smoke=3,489 ✓。

## 二、B3 独立最小集（我方 counting_factory 实测，19 项检查全过）

| 指标 | 独立实测 | 基线/语义 |
|---|---|---|
| M07 June scalar+month | **16/3245**，month 行==scalar，unit=ratio | ==MC-01 基线；无 delivered/has_items 分母过滤 |
| M07 空窗 2019-01 | value=**NULL**/分子 0/分母 0 | 合同 zero_denominator_null |
| M08 full / June | **93,358** / **3,076** | ==基线 |
| M08 23 月行 | Σ=**95,194 > 93,358**（跨月重叠 1,836） | 跨月不可加实证 |
| M08 空窗 | COUNT=0 | 合同 empty_set=COUNT 0 |
| M09 June scalar+month | **58/3,076**，month==scalar | ==基线 |
| **M09 full（新真值）** | **2,801/93,358**，fraction 全精度 0.0300027849…≤1 | 分母==M08 独立复算一致；**我方自有独立 SQL 交叉复算 2801/93358 相符**（非照抄自报） |
| M09 部分月窗 06-15~06-20 | 分母≠3,076 | 窗口∩月窗独立计算实证 |
| M09 空窗 | NULL/0/0 | 与 M07 一致 |

全部 provenance=`commerce_dw_cand_g514423729791`/dv=`514423…`（显式候选库限定）。证据：[independent_mc03_verify.json](Temp/mc_review/MC-03/review1/independent_mc03_verify.json)

## 三、负向（6/6 拒绝，factory 调用=0）

v1 请求 M07→`metric_not_in_whitelist`（profile 隔离，非全局放行）；未知 profile v9→`profile_unknown`；M07 status_scope 变体→`parameter_not_allowed`；2017-02-30→`date_calendar_illegal`；category 分组→`grouping_not_supported`；**负向期间 factory 调用=0**（拒绝先于连接，零执行证据独立成立）。

## 四、CTE/键策略与测试

- M09 WITH CTE 形状实码审查：只读（无写关键字）、两表反引号全限定候选库、dim_customer 仅经 o.customer_id→dim_customer N:1；`_final_guard` 对 CTE 通过（我方首查 False 为未含反引号的匹配假象，已复核实码澄清）。
- M08/M09 NULL 键策略一致；作者探测 0 空键（call_99 落盘）——现批准数据实测，未来数据前提已区分（建议未来 dwd 层显式隔离空键行，非本批缺陷）。
- 单测 28/28 OK（A14 原样零改动 + B14 新增含 SQL 形状/真实路径比率装配）；ratio 复制装配算法的覆盖局限由我方真实 query 独立调用补强。
- 3 次失败 attempt 目录全保留——真实缺陷修复链（M09 month 外层表达式/空窗 int(None)/query return 死代码）证据完整。

## 局限

- 本审批仅覆盖显式 v2 profile 候选运行时；`integration_pending=true`（旧注册表/Planner/API 整合未做且未授权）；不得称已上线。
- 未重跑旧 53/48/28/全量历史基线（SHA/版本引用复用）；实库仅显式候选库 SELECT；fixture 全内存/自有目录零写库。
- 无凭据/原评论输出；未运行作者任何有副作用的脚本。
- 写入仅 `docs/implementation/reviews/MC-03-review-1.{json,md}` 与 `Temp/mc_review/MC-03/review1/**`；JSON 程序生成、object_pairs_hook 严格校验无重复键、22 项指纹全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；签收后才可下一批。
