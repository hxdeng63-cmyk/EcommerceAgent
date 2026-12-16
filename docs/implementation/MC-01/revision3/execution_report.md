# MC-01 revision3 执行报告（人读版）——合同工件根因修复

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=9。
- 门：root findings（MC-01_review2_root_contract_findings.json）+ root 拒收（5811fd12…）+ Flash18 数值复审（4c1c73f0…，pass，原字节保留）+ 旧 25 停写清单（e339c87a…）全部复验一致。
- **本轮零新真实 SQL**；仅 revision3 新文件；零仓库/注册表/KB/网络/active 变更；未开始 MC-02。

## revision2 缺口如实陈述（不掩盖）

①defaults 合并后 8 项缺 source_columns；②M09/M14/M19 无 source_relation、M06 混列名与中文、M08 嵌入 JOIN 文字；③M05 枚举含中文后缀；④**M05/M18 继承 category/seller 白名单+通用桥 join——支付扇出重复金额且无分摊口径**；⑤M06 order 口径接 N:M 品类桥、订单粒指标白名单含品类（多对多未设计）。

## 合同 v2（[metric_contracts_v2.json](metric_contracts_v2.json)，mc01-contract-v2）

- **生成器组装**（gen_contracts.py 从 schema_probe 真实列型直读，杜绝手抄漂移）：8 关系注册表（7 REAL 全列型 + rel_review_theme FUTURE_SCHEMA 拟建列显式区别）。
- 每项 17 个必填字段显式展开（relation_id/alias/role、join 键/基数/用途、聚合粒度/去重键、population 谓词、日期归属、有效性、单位、零分母/空集、参数机器枚举、维度三清单、canonical SQL 引用）——**不靠人脑从 SQL 推断**；说明只在 notes，标识符满足 `^[a-z0-9_]+$`。
- M19 `FUTURE_UNAVAILABLE` 保持数据建设前置。

## 维度/关联语义（ROOT-CONTRACT-1）

| 指标 | 拒绝 | 支持 |
|---|---|---|
| M05/M18 | category/seller（扇出重复金额，无分摊；**不偷换为“关联品类支付额”**） | month/customer_state（N:1 方向+去重）；payment_type 仅 M18 分组维（分母不按其 partition，仅展示筛选） |
| M06 | order 口径接品类桥 | category/seller 仅 `item_freight` 口径（`requires_caliber` 机器可判） |
| M03 | 订单桥接明细 | category/seller 经明细粒 1:1 归属 |
| M08 | customer_state（跨州归属未设计 deferred） | category/seller 分组去重键 customer_unique_id+不可加 |
| M07/M12/M14/M17/M20 | category/seller（订单↔品类/商家多对多） | month/customer_state 等 |

designed/deferred 维度显式标注，白名单只承诺成立组合。

## 验证器（[validate_contracts.py](../../../Temp/mc_author/MC-01/revision3/validate_contracts.py) → validator_receipt.json）

- **48 项检查全过**（字段完整性/关系解析/真实列型/join 列/枚举纯净/支付拒绝/M06 口径约束/订单粒无品类/FUTURE 仅 M19/聚合列交叉核）。
- **4/4 负向 fixture 被拒**：删真实列（H_agg_col）/支付塞桥白名单（E）/枚举混说明（D）/FUTURE 谎报 available（B+G）——对本次实质缺口类型确实敏感；fixture 仅内存构造非真实数据。
- **能力边界如实**：静态结构校验；不执行 SQL、不做全量笛卡尔、不证明任意 SQL 语义；数值正确性依赖 revision2+Flash18 已核证据。

## 证据复用与实施计划

M12 三总体/Decimal 分解、canonical 30 条目、M19 distinct 分母+150% 反例、M20 双口径与 DS02 区分——全部引用 revision2 与首审/复审（无变化不重验）。实施计划：revision2 九接入点清单保留；**明确未授权改保护 645 文件**；按 root 序列先在**新增模块**实现交易 3 指标、最后集中一次整合旧注册表/派生版本（避免每批触动固定 SHA 链）。

## 状态

**implemented_metric_coverage=8/20 不变**；12 合同/11 真实 SQL+M19 数据前置不变；**blocking_findings=[]**（ROOT-CONTRACT-1/2 已闭合；root 签收待 Flash19 复核后）。

清单实算核对后停写，交原 Flash actual19（只核新合同结构/维度/validator）。
