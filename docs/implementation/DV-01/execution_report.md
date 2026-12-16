# DV-01 执行报告：Doris 代表评分基线实测与数据版本方案（设计）

- stage：DV-01　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：14（依据=DV_ROOT_NEXT.json producer_turn=14 与会话公开采样「preparing turn 14」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；观测：[observations.json](observations.json)；设计提案：[design_proposal.json](design_proposal.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)。

## 环境实证与提案的边界

- **真实实测**：对当前真实 Doris 做 13 条只读 SELECT（M4 app 只读账户，走既有 operator 路径 `services/m4_doris_client.execute_m4`）。读前后 active pointer、gate、journal、D06 文件与 M4 视图 SQL 的 SHA 全部一致，零漂移。未输出凭据、评论文本或客户标识。
- **仅提案、未执行**：数据版本方案未构建候选库、未发布、未写库，未改任何源、SQL、稳定视图或 active 版本。不宣称新版已发布。

## 一、只读观测结果

**active 版本**：`b1bc516f…8aa37`，物理库 `commerce_dw_cand_gb1bc516f5a49_r01`，gate=open，批次 `b_8f61fb4d2d721259_ebecf682`。稳定视图映射：D06 发布的 5 个稳定视图指向 active 候选库；M4 三视图由 `services/sql/m4_*.sql` 按 active pointer 派生安装。

**基线合计**（可复算 SQL 见 `doris_observation.json` 对应键）：

| 项 | 值 | SQL 键 |
|---|---|---|
| 订单总数 | 99,441 | order_totals_from_scope |
| rated / unrated | 98,673 / 768（和=总） | 同上 |
| D04 差评 1–2 分子 | 14,494（率 0.1469） | 同上 / m16_num_denom… |
| 代表评分均分 | 4.0864 | 同上 |
| 有效 1–5 分评论 | 99,224，覆盖 98,673 单 | review_fanout |
| 多评论订单 | 547（最多 3 条/单） | multi_review_orders |
| review_key 唯一 / review_id 非唯一 | 99,224 / 98,410 | uniqueness |
| order_id 唯一 | 99,441 | order_uniqueness |

与 D06 记录的 M15（98,673 / 4.0864）完全一致。

**Tie-break 核对**：D04 规则 = `score_valid=1` → 非空答复优先（NULL-last）→ 答复时间 DESC → `review_key DESC`。这与 `services/sql/m4_order_scope.sql` 和 `etl/d06_transform_dq.py` L240–244 的已批实现逐字同序。在视图列上独立复算：**98,673 / 98,673 全部匹配**。D04 旧参考 SQL 用的是 `review_id DESC`（非唯一键）且无 NULL-last；现行用 `review_key`（唯一），更稳。本数据里答复时间为空的评论为 0，NULL-last 分支未被实际触发。

**D04 代表评分 vs DWD MAX（null 安全）**：DWD `dwd_fact_order.rep_review_score` 实为 `MAX(review_score)`（L634），不是 D04 口径。113 单不同，全部 rep < MAX（Δ −1:45 / −2:25 / −3:21 / −4:22）。若以 MAX 替代 D04：M16 分子 14,494 → 14,437（少 57），率 0.1469 → 0.1463（分母同 98,673），均分差 0.0025；`bad_max_good_d04=0`，即 MAX 从不把 D04 的差评标为好——D04 更严格。

**对照**：2018-06 月（6,167 单，rep≠MAX 为 0，差评 662）；watches_gifts 全部状态（5,624 单，rep≠MAX 为 3，差评 848 vs 847）。U3 的 watches 口径是 `is_delivered=1`（5495 / 5454 / 747 / 0.1370），范围不同，不是矛盾。

**哪些已经是对的**：稳定视图 `m4_v_order_scope.rep_review_score_d04` 已是 D04 口径；M16 / M15 / M13 端点都读该视图，业务数字没有受 DWD MAX 缺陷影响；DWD MAX 只作诊断列透传，且已标注「不用于 M16」。

## 二、数据版本方案（提案）

**现有 version ID 是否只绑源 CSV？否。** `data_version = sha256(json{12 项 identity_inputs})`（`etl/identity_d06.py`）：raw_snapshot、metrics_contract、coverage_status、oracle_map、m13_guidance、ddl_template、loader_semantic、**transform_semantic**、transport_security、identity_module、release_semantic、dq10_semantic。所以同源 CSV 但 DWD 修正落在 transform 时，`transform_semantic` 哈希变，新 dv 天然不碰撞。

**残余碰撞风险**：若只在视图层「遮盖」DWD 列而不改 transform 字节，dv 不变但语义已变。封堵规则：A）DWD 语义修正必须落在 transform 源码或 ddl 模板；B）新增 identity 输入 `dwd_semantic_sha256`（旧版无此键，键集不同即不同）；C）候选库 `_rNN` 递增且 active 只认 journal+pointer；D）M4 注册表 dv/physical_db 必须等于 active，否则 fail-closed（现有行为）。

**DWD 修正**：`rep_review_score` 改为 D04 口径并注明；原 MAX 口径改名为 `rep_review_score_max` 作显式诊断列；`m4_v_order_scope` 诊断列改读新名。

**波及与兼容**：dwd_fact_order（候选库重建）、m4_v_order_scope（重装）；dws/ads 不读 rep 列，期望零差异；M16 / M15 / M13 / M01 / M02 / M04 / M10 / M11 期望不变。M4 白名单视图随新 dv 重装并重生成注册表；M5 / KB / 研究证据只变版本字段（d07 registry、kb_manifest 绑定 data_version），数值须对账不变。指标覆盖保持 8/20。

**发布 / 回退复用**：全部复用现有入口——`etl/d06_release.py`（identity 全等 + 九源复核）→ 维护窗口切 5 视图 → graph_verify → pointer_write；回退按 `release_journal.old_view_defs`；隔离按 ADR-003 候选库。

**隔离候选范围**：`commerce_dw_cand_g{dv16}_r01`；步骤 = 升 transform/ddl → 装九源 ODS → transform → DQ（9 项 + DQ10）→ 候选 M4 视图 + 候选注册表副本。不含发布、不含改契约、不扩大覆盖。

**对账与拒绝条件**：
- 必须相等：M16 98,673 / 14,494 / 0.1469；M15 98,673 / 4.0864；M13、M01 / M02 / M04 / M10 / M11 不变。
- 必须恰好变化：DWD vs D04 差异数 113 → 0；MAX 列原样保留。
- 任一拒绝：M 指标不一致、M4 独立复算不等于 98,673、新 dv == 旧 dv、batch 碰撞且 identity 不全等、注册表 dv 不一致、DQ 任一项不通过。

**激活依赖顺序**：候选通过 → 候选 M4 视图/注册表 → 对账 → 切 5 视图 + pointer → 重生成 active 侧 m4 / d07 / KB 版本字段 → U3 抽样回归（MT-04 / RT-03 / RT-10 数字不变）。

## 三、阻断与待 root 定稿

- 阻断：无。`SHOW CREATE VIEW` 被 guard 正确拒绝（仅 SELECT），视图定义以仓库 SQL 原件 SHA 为准。
- 待定：`dwd_semantic_sha256` 的序列化范围；M4 视图是否纳入 D06 的 5 视图统一切换；d07 / KB 注册表重生成是否属 DV-02。

## 四、局限

- `m4_v_review_evidence` 无 `score_valid` 列，有效分以 `review_score BETWEEN 1 AND 5` 表示；若视图 `score_valid` 另有语义需 root 确认。
- tie-break 复算在视图列上进行（非 DWD 原表）。
- NULL-last 分支在本数据上未触发，其正确性由代码审查与已批实现保证。
- 对照品类为全部状态，非 U3 的 `is_delivered` 口径。
- 设计中的 must-equal / must-change 数值来自本回合单次真实读取。

## 收尾

写完即停写。无服务启停、无数据库写入、无 git 提交；未改 D06 / D07 / M4 / M5 / U1–U3 的证据、代码、SQL、稳定视图与 active 版本。等待 root 核对实际 CLOSED 回合并绑定独立 Flash。
