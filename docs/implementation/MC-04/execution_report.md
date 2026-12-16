# MC-04 执行报告（人读版）——物流评价 4 指标（profile v3）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=13。
- 门：MC-03 终审签收（41258de6…）+ Flash 补充（0c71c5e8…）+ 预派发归档（66402791…）复验一致；v1/v2 catalog 与 A/B 测试字节不变。

## 实现（[v3 catalog](../../../config/metrics/commerce_metric_expansion_v3.json)，A3+B3+C4=10）

- **profile v3**：v1/v2 公共行为字节保持（A/B 28 测试零改动全过）；C 指标经 v1/v2 请求即拒；枚举键按版本分级校验。
- **M12**：人群=delivered+送达日非空+非负时长；双口径 `ts_precise/natural_day` 分列；输出 **value+n+total_days**（跨月必须 Σ(total)/Σ(n) 加权重聚合）；AVG 空集 NULL；全状态预计算列（12.4973…/n=96476）**不入主值**（单测断言 SQL 不含该列）。
- **M14**：与 M13 同分母同源（late_flag/m13_excluded_reason），不换分母。
- **M17**：评价行粒、提交日窗口（SQL 不含 order_purchase_timestamp——单测断言）、无 join、review_id 不入 SQL。
- **M20**：`body_text/any_text` 双口径受控谓词；与 DS02 语料资格(42687)/索引(800)/M19 分类严格区分。

## 过程缺陷（5 处，全修复并记录）

枚举键一刀切→按版本分级；引擎复核同因条件化；验证脚本对探针记录 KeyError；C 测试 mkdir 顺序；M12 加权判定过严容差→相对 1e-8 并记录成因（abs_diff 1.19e-8=双精度月累计舍入，相对 9.5e-10）。

## 验证（末轮 19/19 全绿 + 单测 44/44；3 attempt 保留）

- **A/B 不变性**：26 条已签证据 SQL（A14+B12）重编译**逐字节全等**→真值复用；A smoke M03=3489 ✓。
- **C 基线全中**：M12 ts `12.558217098051976`/n=96470、自然日 `12.496848761272934`/n=96470（容差 1e-12）；M14 `89936/96470` 且==1−6534/96470（同窗互补实测）；M17 June `452/3440`；M20 body `40968/99224`、any `42697/99224`、June body `1428/3440`。
- **C 新批真值**：M17 全窗 **14575/99224**；M12 ts total_days=1211491.2034（可复算支撑）。
- **month**：M12 23 月行加权重聚合==scalar（相对差 9.5e-10，成因记录）；M14/M17 Σ月分子==scalar 分子（同窗口月划分可加）。
- **提交日一致性**：M17 与 M20 June 分母同 3440 ✓。
- **真实空窗**：M12 NULL/0；M14/M17/M20 0/0/NULL+zero_flag ✓。
- **负向 6/6**（v2/v1 请求 C、profile v4、M12 hours、M14 状态变体、category 维度）先于连接。
- **runs 如实**：attempt②→③ 为判定修正触发的同命令集重跑（业务值本身②已全绿），不称新增覆盖。

## 状态

new=M12/M14/M17/M20；**累计独立候选 10 项**；**production_metric_coverage=8/20**（不称 18/20 正式）；integration_pending=true；activation_approved=false；M18/M19 另批。blocking_findings=[]。清单逐项实算后停写，交原 Flash 下一实际回合独立审。
