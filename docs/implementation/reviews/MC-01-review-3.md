# MC-01 第三审（MC-01-review-3）— root 合同质量整改复审

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **19**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **9**
- 报告：`docs/implementation/MC-01/revision3/execution_report.json`
  SHA256 `e02b30af9d061b4efe9bfd49b2f46039efa276c36c5fcbda210b36536620f4be`
- 停写清单：`docs/implementation/runtime/MC-01_stopped_manifest_r3.json`
  SHA256 `405131aaacca31c4ae3a9affea92d936fca2d9b193b2b19c3808b2e2cadc73a6`——**34 项逐一实算 0 缺漏**
- **判定：pass（合同/SQL 基线/计划工件范围）**。Flash18 数值 pass（`4c1c73f0…`）与 root 补充拒收均保留、数值不争议不重算。`implemented_metric_coverage=8/20` 不变；`activation_approved=false`；DV-04 release hold 不变。机器可读版：同目录 `MC-01-review-3.json`（严格唯一键，25 项指纹全实算纯 64 hex）。

## 一、v2 合同独立结构核查（我方 17 项独立核查全过，不信任作者 validator）

`metric_contracts_v2.json`（schema_version=mc01-contract-v2，8 relations + 12 contracts）：
1. **自包含源关系/列型**：7 个 REAL relation 全列型与 `schema_probe.describe` 逐表逐列**零漂移**（generator 直读 schema_probe 组装）；FUTURE 仅 `rel_review_theme`（proposed_columns/proposed_primary_key 不假称已存在）。
2. **支付图拒绝 category/seller**：M05/M18 source_relations 仅 p→rel_order（N:1），无 rel_item/rel_bridge_cat；supported 仅 month/customer_state（+M18 payment_type）；category/seller 显式 unsupported（理由=按行扇出重复金额且无已批分摊规则，未偷偷改定义）。**ROOT-CONTRACT-1 闭合**。
3. **M06 维度归属条件**：category `requires_caliber=item_freight` 机器可判；order_freight 口径禁接品类桥。
4. **订单粒 M07/M12/M14/M17/M20**：supported 均无 category/seller（N:M 无归属设计，白名单不承诺不成立组合；designed/deferred 显式标注）。
5. **去重与不可加**：M08/M09 `distinct_key=customer_unique_id`、M08 non_additive 含 category/seller/month；M17 review_key 粒+提交日、M14 与 M13 同分母保持。
6. **M18 partition 一致性**：分母=窗口+status_scope 全总体（不按 payment_type partition），payment_type 仅展示筛选；支付粒和=100% 与订单粒可重叠>100% 分列。
7. **M19 真实/FUTURE 区别**：population.availability=FUTURE_UNAVAILABLE、分母 `COUNT(DISTINCT t.review_key)`（去重非展开行数）、future_source_relation 与真实列显式区别；data_construction_prerequisites 沿用。
8. **v1→v2 缺口确认**：v1 缺 source_columns 恰为 8 项（M06/08/09/14/17/18/19/20——ROOT 发现实数确认）；v2 全 12 项经 source_relations 自包含、引用全部可解析。
9. **枚举纯净**：parameters 枚举值均 `^[a-z0-9_]+$` 机器值（v1 中文说明后缀形态已消除）。
证据：[contract_checks.json](Temp/mc_review/MC-01/review3/contract_checks.json)

## 二、validator 与负向 fixture

- 作者 `validate_contracts.py` 实跑：48 项正检查全过（all_ok=true）+4 项负向 fixture（移真实列/塞 category+桥/枚举混中文/M19 谎称 REAL 均拒绝），内存构造不写库不写文件。
- 我方独立核查含**内存注入负向变体**（category 塞入 M05 supported → 可检出）。
- **能力边界如实保留**：静态结构校验（字段/标识/列型/FUTURE 范围/枚举/维度-关联一致性）；不执行 SQL、不做全量笛卡尔校验、**不证明任意 SQL 语义**——数值正确性依赖 revision2 与 Flash18 已核证据；实施批次验收以 canonical SQL 基线复算兜底（计划已含）。

## 三、保留与边界

- 首审 fail（`33533638…`）、Flash18 数值 pass（`4c1c73f0…`）、root 两次拒收/findings（`ad5ad388…` 之外本轮 `5811fd12…`/`1e5a259d…`）原件全部保留；旧 25 停写件字节不动。
- 数值与 canonical map/31 条、M12 三总体 Decimal 分解、M19 distinct 分母/150% fixture、M20 双判据全部按已核同 SHA 引用，未重算。
- 实施计划更新如实：root 排序（先新增模块承载交易 3 指标→最后集中一次整合旧注册表，避免重复触动固定 SHA 链与 m4 BASE_CONTRACT 钉死重签）；集中整合前置=旧字节见证+registry_version/data_version 递增+m4 BASE_CONTRACT 同批+d07/KB 派生重生成。**实施仍须 root 精确授权，本审批不授权演进**；受保护 645 文件本轮零触碰。

## 局限

- 本 pass 仅覆盖合同/SQL 基线/计划工件；生产激活/DNS hold/完整 V1.0 不在授权内；8/20 覆盖不变。
- 本轮零新真实 SQL、零库连接；未开始 MC-02；无原评论/个人信息/凭据输出。
- 写入仅 `docs/implementation/reviews/MC-01-review-3.{json,md}` 与 `Temp/mc_review/MC-01/review3/**`。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收后推进 MC-02 或实施批次（root 精确授权下）。
