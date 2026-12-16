# DV-02 执行报告：Doris 隔离构建——代表评分改为 D04 最新有效评分（保留 MAX 诊断列）

- stage：DV-02　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：18（会话公开采样「preparing turn 18」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)。
- 设计依据：DV-01 review-3 通过（`69d49adc…`）+ revision3 设计 / revision4 补充（设计补充优先）。

## 结论

**在唯一派生的候选库 `commerce_dw_cand_g4548a3268c9f`（dv_ext `4548a326…`）上完成真实隔离构建与对账：订单事实表的代表评分已改为 D04 最新有效评分，`rep_review_score_max` 保留为显式命名的 MAX 诊断列，当前八项已支持指标候选↔active 全部一致。**

| 对账项 | 候选 | active / 期望 | 结果 |
|---|---|---|---|
| 订单 / 有评分 / 无评分 | 99,441 / 98,673 / 768 | 同 | ✓ |
| 新代表评分 vs D04（`m4_v_order_scope`）逐单差异 | **0** | 0 | ✓ |
| MAX 诊断列 vs 旧 active DWD 逐单差异（跨库 99,441） | **0** | 0 | ✓ |
| 新代表评分 < MAX（即旧 MAX vs D04 的 113 差异） | 113（>MAX 为 0） | 113 | ✓ |
| M16 差评分子 | 14,494（MAX 口径 14,437） | 14,494 | ✓ |
| M15 均分 | 98,673 / 4.0864 | 同 | ✓ |
| M13（M4 订单资格） | 96,470 / 6,534 / 89,936 | 同；dws 23 个月逐行相等 | ✓ |
| M01 / M02 / M04 / M10（dws 23 个月） | 逐行相等；coverage 23/23、comparable 18、mom 18 | 同 | ✓ |
| M16 by_month / delivered_valid | 逐行相等 | 同 | ✓ |
| M11 | bridge_order_category 逐字节复用冻结 INSERT；两遍 transform 零差异 | — | 间接（见局限） |

DQ10_ext：**PASS**（同批 loader 幂等重跑 11/11 label 跳过；两遍 transform 23 对象快照零差异；ODS 不被 transform 改动）。受控测试 41 项 + 冻结 etl 回归 86 项通过；历史完整性门禁 PASS（protected 645 / strict legacy 11342）。

## 装载前统一身份与边界检查（先于任何写入）

- **17 键 dv_ext** = 11 个继承键（`identity_d06.semantic_inputs` 原函数、原强度）+ 5 个扩展键（新 transform / DDL 片段 / `load_ext` / **候选 DDL 渲染结果字节** / `identity_ext` 自身——全部实算字节 SHA）+ raw_snapshot_hash。键集 ⊃ 旧 12 键，同源同继承语义下新 dv 必不等于旧 dv（`4548a326…` ≠ active `b1bc516f…`）。
- **命名**：dv[:12] + `primary`/`rehearsal_b` 枚举（`derive_generation_db` 复用）；`CAND_DB_RE` 全匹配。CLI 不接受外部目标。
- **统一校验 `verify_manifest_ext`**（loader / transform / dq10_ext / 候选客户端 / 安装器同一入口）：代次枚举；db == derive(dv_ext, gen)；data_version == dv_ext；17 键逐键实算（缺键拒、未知键拒、不等拒）；九源表名精确集合 + 每表源 SHA == 文件实算 == precheck；implementation_inputs 整套键**逐项等于当前文件实算 SHA**（不只检查存在）；events 全 ok + 每表 loaded == source；目标非主库 / PROTECTED / active；`assert_target_writable`；连接后 PHYSICAL_23 真实落表。不调用 `resolve_loaded_target` / `candidate_target` / `bind_manifest` / 旧 main；不猴补。
- **真实证据**：每次修改 identity 追踪文件后，verify 都对旧 manifest 正确拒绝（`implementation_sha_mismatch`）——实算字节校验确实生效。

## 版本化实现（全部新文件；旧字节零改动）

| 文件 | 职责 |
|---|---|
| `etl/dwd_rep_d04/identity_ext.py` | 扩展身份；冻结 INSERT 的 AST 提取（含实参契约）；候选 DWD DDL 渲染 |
| `etl/dwd_rep_d04/load_ext.py` | 锁定三元组 → 连接前门禁（含 dv12 碰撞）→ 建库/23 对象 → 9 源装载 → manifest 同链产生 |
| `etl/dwd_rep_d04/transform_dwd_rep_d04.py` | 13 冻结 INSERT 逐字节复用 + `dwd_fact_order` D04 替换 + M10 policy-v2 填充 |
| `etl/dwd_rep_d04/ddl_dwd_fact_order_rep_d04.sql` | 两列定义与注释 |
| `etl/dwd_rep_d04/verify_manifest_ext.py` | 统一校验入口 |
| `etl/dwd_rep_d04/dq10_ext.py` | 复用 d06_dq10 纯子件；两次装载/两遍转换指向新入口；DQ-DWD-REP |
| `etl/dwd_rep_d04/install_m4_views_cand.py` | 候选 M4 三视图建在**候选库内**（不写主库） |
| `etl/dwd_rep_d04/build_cand_registry.py` | 候选注册表副本（DV-02 目录；不动 knowledge/generated） |
| `services/m4_doris_client_cand.py` | 候选专用只读客户端（显式候选库；生产 allowlist 不变） |
| `services/sql/cand/*.sql`（12） | 候选模板：仅 `commerce_dw.`→`{CAND_DB}.`；主库元数据表引用保留 |

**D04 代表评分**：`score_valid=1` → 非空答复优先（NULL-last ASC）→ 答复时间 DESC → `review_key` DESC 取 rn=1——与 `m4_v_order_scope.rep_review_score_d04` 同序。

## 保留证明（读前后实算）

| 检查 | 结果 |
|---|---|
| D06 active pointer / gate / journal / protection 文件 SHA | 前后一致 |
| 冻结源（loader / transform / identity / release / dq10 / DDL 文件 / 两个生产 client）SHA | 前后一致；且 == D06 `identity_inputs` 记录字节 |
| 生产 `services/sql/m4_*.sql` SHA | 前后一致 |
| 9 个 live 稳定/M4/d07 视图 | 全部仍指向 active；无一指向 DV-02 候选库 |
| active dv | 前后一致 |

候选库**未清理**：4 个候选库全部保留（最终 1 个 + 失败/中间 3 个）。

## 真实运行 vs 受控测试 vs 旧基线复用

- **真实新仓运行**：候选库创建 + 23 对象 DDL、1,550,922 行装载、候选视图安装、14 对象 transform + M10 policy、DQ10_ext（含幂等重跑）、八项指标对账、post-state 实时核对。
- **受控测试**（无 Doris 写入）：41 项——受保护目标拒绝、缺键/假目标/输入漂移、dv12 前缀碰撞、同 dv 重入、失败重入前拒绝、NULL-last 与稳定 tie-break SQL 契约、17⊃12 键集、九源精确集合、实现 SHA 实算、候选视图落候选库、冻结源字节一致、参数绑定契约、M10 policy 同输入。
- **旧基线复用**：DV-01 首版基线与独立复算（22/22）只作期望值来源；本回合全部结果数字来自新候选真实查询。

## 失败运行与修复（全部保留并加测试锁定）

1. **run1（`g9825edd701e5`）**：用冻结 `ddl_commerce_dw.sql` 文件建候选表 → `ods_order_items` stream load `DATA_QUALITY_ERROR`。根因：该文件是 D05 导出、早于 D06（缺 `source_row_no` 等；22 对象全部与主库 live 不同）。修复：22 对象改取主库 live `SHOW CREATE TABLE`（冻结 loader 同策略），只版本化 `dwd_fact_order`。
2. **transform 首跑（`g8cd8b29d22f9`）**：三条冻结 INSERT 绑定 `(BATCH_ID,)`，AST 提取漏了实参 → Doris 语法错。修复：提取实参契约并逐条同绑定。
3. **M10 三列全 NULL/0（`g9d6a68025e27`）**：冻结 transform 在 INSERT 后还有 coverage/comparable/mom 的 policy-v2 填充（L652–673），首版只复用了 INSERT。修复：`apply_m10_policy` 逐字同逻辑、同 policy 文件。
4. dq10_ext 游标连接被 GC、installer 视图名映射与缺 `import json`、reconcile 路径深度与 `'None'` 伪差异：均修复。

三次修复都改了 identity 追踪文件 → dv_ext 三次变化 → 新候选库。

## 局限

- **M11 为间接证明**：候选 `bridge_order_category` 逐字节复用冻结 INSERT 且两遍 transform 零差异，但 d07 视图未在候选库安装，未做视图级直接对账。
- 候选 `m4_v_review_evidence` 的主库元数据表在候选库不存在 → `index_ready/text_ready=0`；仅用于 D04 对账。
- `commerce_etl` 对候选库的 GRANT 在 `SHOW GRANTS` 中不可见（0 条）；装载由 root 完成，不影响构建；未进一步核查。
- NULL-answer-last 分支在当前数据未触发；正确性由 SQL 契约测试保证。
- 单次真实构建。

## 未做（后续阶段）

不全量切换、不激活、不发布；不安装生产 M4/KB；不扩大指标（8/20）；corpus/index/KB 依赖重绑定未做；不提交 git。

## 待 root 定稿

- M11 是否需在 DV-02 内补 d07 候选视图级直接对账。
- `commerce_etl` 对候选库 GRANT 的可见性是否需运维核查。

## 收尾

写完即停，交同一独立 Flash。未切换、未激活、未安装生产 M4/KB、未提交 git；主库、稳定视图、active 配置、旧库全部不变。
