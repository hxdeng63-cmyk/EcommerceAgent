# MC-05 执行报告（人读版）——M18 可执行候选 + M19 建设方案

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=15。
- 门：MC-04 终签（df3fe167…）+ review-2（deab7890…）+ 4 源预派发（8c0d0489…）+ 开发机范围（d41056c6…）复验一致；旧 catalog/测试/证据字节不变。

## 件一：M18 支付方式金额占比（[v4 catalog](../../../config/metrics/commerce_metric_expansion_v4.json)，A3+B3+C4+M18=11）

- **分母语义**：pay/tot 双 CTE——tot=同窗口/同 scope **全量总额**（scalar 无分组；month 仅按月——不按 payment_type partition，单测正则断言）；金额占比**不偷换**订单方式占比；不接明细/品类/商家桥（SQL 断言）。
- **scalar 全行保留**：共享 `[:1]` 截断对 M18 显式豁免（旧指标行为不变）——多类型行全在；空窗 `rows=[]`+`empty_window_no_rows=true`（不返回 100%/伪 0）；零分母 value NULL；Decimal 不预舍入。
- **真实验证 9/9 一次全绿**：delivered 4 行/分母 `15422461.77`/**Σ分子==分母精确**/占比和≈1；all_status 5 行/`16008872.12`；June 分母==同窗 M05 标量（对照）；month 每月 Σ==月分母+月和≈1+跨月重聚合==全窗；空窗 ✓；**not_defined 3 行 0 金额实测仅在 all_status 总体**（delivered 无）——不混总体；负向 5/5 先于连接；旧 SQL 历史原文全等+M03 smoke 3489。
- 单测 **67/67**（旧 54 零改动+M18 13 新）。

## 件二：M19 建设方案（[m19_construction_plan.json](m19_construction_plan.json)——PLAN_REVIEW_PENDING，未执行）

- **只读盘点/试算**：eligible=40968（M20 primary 一致）；8 主题葡语关键词规则 v1（sha 在档）——labelled 8783、**预计 coverage 21.44%**、主题分布（atraso 3896/frete 1466/embalagem 1346/…）；零文本输出零写入。
- **方案**：独立派生库 `…_m19v1`+表 `dwd_fact_review_theme_rules_v1`（UNIQUE KEY review_key/theme/source；**全 DDL 在案未执行**）；build 命令/输入输出/journal/幂等（UNIQUE KEY 覆盖）/精确回退（仅 DROP 派生表）；join 契约与 M19 share/coverage 语义；rules_v1 **不称人工金标/无准确率主张**（human_gold 另列）；三道审批门（Flash 方案→root 绑定 DDL→另批建设）。

## 状态

new=**M18**；累计候选 **11** 项；**M19 仅 plan_review_pending 不计完成（不伪造 20/20）**；local/legacy 覆盖 **8/20**；production_deployment_required=false；integration_pending=true；local_release_approved=false；activation_approved=false。blocking_findings=[]。清单逐项实算后停写，交同 Flash actual25 独立审批两件。
