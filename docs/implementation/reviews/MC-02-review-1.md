# MC-02 独立审批（MC-02-review-1）— 新增交易 3 指标运行时

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **20**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **11**
- 报告：`docs/implementation/MC-02/revision2/execution_report.json`
  SHA256 `805d50e2c74415b449817555beb2989b9611f3e26d415d9aa7c6071f252e8833`
- 停写清单：`docs/implementation/runtime/MC-02_stopped_manifest.json`
  SHA256 `1d95ee250f0eae4433224ddbee2075f695c634b5de8e976db6d3e2e3b825515e`——**30 项逐一实算 0 缺漏**
- **判定：pass**。`production_metric_coverage=8/20`、`integration_pending=true`、`activation_approved=false`——本审批不覆盖生产整合/上线；DV-04 release hold 不变。
- `candidate_metrics_implemented=["m03_goods_unit_sales_delivered","m05_payment_value_sum","m06_freight_amount_delivered"]`（逐项真实：全部经我方独立真实库调用验证）。

## 一、root 3 个受控缺陷修复——独立复核

1. **版本身份（fix1）**：catalog.py 固定不可变 `EXPECTED`（cand_g514423…/dv514423…/manifest `bba39105…`/上游合同 `eb25ee54…`=MC-01 `metric_contracts_v2.json` 实算相符）；三方一致=**catalog 声明==固定期望==manifest 真实字节与顶层内容**（独立核算非自比自）；运行时枚举集合与已批集合**全等**；引擎构造纵深复核；全部拒绝点在连接前。独立复现：spoofed data_version 全 0 catalog → `CatalogError:identity_mismatch` 装载即拒（受控 fixture 写我方目录，root fixture 原件未动）。
2. **真实日历守卫（fix2）**：独立复现 2017-13-01 / 2017-02-30 → `date_calendar_illegal`、非字符串 int → `date_format_illegal`、start>=end → `window_invalid`——拒绝先于 factory。
3. **执行计数澄清采纳**（`MC-02_execution_count_clarification.json` `d18a64f3…`）：末轮 14 正向+5 负向=19 为准；报告 17/12 为笔误；失败轮 stdout 未持久化如实申报不虚构；重复执行不计新增覆盖。

## 二、实际独立调用（最小关键集，真实库只读，11 次全成功）

经 `MetricEngine` 真实接口直调（先读实码确认签名 `query(metric_id,*,start,end,grouping,params)`，未猜 API），全部 `provenance.physical_db=commerce_dw_cand_g514423729791`：

| 调用 | 结果 | 基线 |
|---|---|---|
| M03 full / June scalar / June month | **110197 / 3489 / 3489** | ==MC-01 已核基线；月度与标量一致 |
| M05 delivered / all_status / June delivered | **15422461.77 / 16008872.12 / 490225.60** | ==基线；Decimal 精确相等不预舍入 |
| M06 full / June scalar / June month | **2198275.64000000 / 68127.00000000**（月==标量） | ==基线；补齐作者缺失的 June scalar 独立证据 |
| M03 空窗 2019-01 | 0（合同 empty_set=returns_0） | — |

证据：[independent_calls_result.json](Temp/mc_review/MC-02/review1/independent_calls_result.json)（每次调用记录 SQL 参数/provenance/行集）

## 三、负向最小集（8/8 拒绝，先于 SQL 执行）

未知 metric→`metric_not_in_whitelist`；非法月/日→`date_calendar_illegal`×2；**m03/m05 category 分组→`grouping_not_supported`×2**（未实现维度不公开，支付图未接明细/品类桥——MC-01-review-3 合同语义延续）；m03 非法 status_scope→`parameter_not_allowed`；start>=end→`window_invalid`；非字符串日期→`date_format_illegal`；spoofed catalog→`CatalogError:identity_mismatch`。

## 四、代码卫生与边界

- 新模块单测 **14/14 OK**；`services/commerce_metric_expansion/**` 硬编码真实统计值 **0 处**、Temp 依赖 **0 处**（数值全部来自真实查询）；新依赖/服务零申报。
- 变更面= catalog.py/engine.py/tests + revision2 文档/Temp（freeze `27aa0d28…` unchanged_vs_first_round 全 equal；catalog json/cli/__init__ 与首轮逐字节一致）；SQL 不变性：新引擎重编译首轮 14 条正向 SQL 逐字节相同+sha 全等；u3_gate pass 佐证 protected/注册表/固定 base SHA 未触碰。
- 首份交付快照（`117699e5…`）与首轮报告原件保持；3 个受控缺陷与修复链完整保留。

## 局限

- 本审批仅覆盖新增运行时工件（3 指标 scalar+month 最小能力）；`integration_pending=true`——旧注册表/Planner/API 整合未做且未授权；**不得称已上线**。
- 未重跑 53/48/28 探针/旧 8 指标（SHA/版本引用复用）；负向 fixture 全内存/自有目录零写库；无凭据/原评论输出。
- 写入仅 `docs/implementation/reviews/MC-02-review-1.{json,md}` 与 `Temp/mc_review/MC-02/review1/**`；JSON 程序生成、object_pairs_hook 严格校验无重复键、28 项指纹全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；签收前不启动下一批。
