# MC-03 执行报告（人读版）——状态/客户 3 指标（profile v2）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=12。
- 门：MC-02 adoption（51146aba…）/review-1（9be9c950…）/预派发归档（1bdbeeda…）复验一致；旧 v1 catalog（ee4251e0…）与 A 测试（ec56384b…）字节不变。

## 实现（[v2 catalog](../../../config/metrics/commerce_metric_expansion_v2.json) + profile 化引擎）

- **profile v1/v2**：`--profile v2` 显式访问 B 批；默认 v1 行为字节兼容（A 批 14 测试零改动通过）；**请求指标必须属于所选 profile**（v1 请求 M07→拒，非全局放行）。
- **M07**：canceled/全部下单订单（无 delivered/has_items 分母过滤——单测断言）；零分母 **value=NULL**（不继承 A 批 coalesce0）+分子分母照实返回。
- **M08**：`o.customer_id→dim_customer`（N:1）按 `customer_unique_id` 去重；空窗 COUNT=0；主带外/空键实测 **0/0**（探测落盘）。
- **M09**：受控只读 CTE，客户订单数=COUNT(DISTINCT order_id)；**month=窗口∩该月独立判 ≥2**（非全生命周期）；guard 放行 WITH、四表限定校验（含 dim_customer）。
- **编译安全**：B 显式分支+else `metric_not_compilable`——绝不落入 A 批 M06 模板；A 批 SQL 模板零改动。

## 真实验证发现并修复的 3 处真实缺陷（attempt×4 全保留）

① M09 month 外层误携内层列（DB 拒绝）→修+形状单测；② 空窗 SUM 分子 NULL→装配崩溃→NULL→0 语义+`_ratio_row` 纯方法真路径单测；③ 方法插入致 query() return 成死代码（A smoke 即捕获 null）→结构修复。均非收集器错误；失败现场在档不覆盖。

## 验证结果（末轮 attempt 15/15 全绿 + 单测 28/28）

- **A 不变性**：14 条 A 查询 v1/v2 重编译全等 → A 真值复用（同 SQL+参数+dataVersion）；A smoke M03=3489 ✓。
- **B 基线对账**：M07 2017-06=16/3245 ✓；M08 全窗 93358/June 3076 ✓；M09 June 58/3076 ✓。
- **B 新批真值**（非基线）：M09 全窗 2801/93358=0.03000…（内部一致性过：n≤d、fraction≤1、分母==M08 全窗）。
- **month**：M07/M09 June 月行==scalar ✓；M08 23 月行 **Σ=95194≥93358**（跨月重叠 1836——不可加实证）。
- **空窗（真实）**：M07/M09=0/0/NULL+zero_flag ✓；M08=0 ✓。
- **CLI 负向 4/4**（v1 请求 B/未知 profile/M07 状态变体/seller 维度）均先于连接；单测零连接矩阵覆盖日历/身份篡改等。

## 边界与状态

变更仅归档 4 文件内演进+新 v2 catalog/B 测试/文档/Temp；Doris 零 DDL/DML、KB/active/网络零写、未重放 28/53/48。**new=M07/M08/M09；cumulative=A3+B3；production_metric_coverage=8/20（不虚报 14/20 正式）；integration_pending=true；activation_approved=false**。blocking_findings=[]。清单逐项实算后停写，交原 Flash actual21 独立审批。
