# DV-03 执行报告：兼容发布与回退的隔离演练

- stage：DV-03　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：20（DV_ROOT_NEXT.json producer_turn=20；会话公开采样「preparing turn 20」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)（最后生成，逐项字节比对见 `evidence_manifest_post_check.json`）；生产切换方案：[production_switch_plan.json](production_switch_plan.json)（待审，未执行）。
- 依据：DV-02 独立审批通过（`0efb943e…`）与 root 签收（`d3c54808…`）、DV-01 revision4 补充、用户精简执行约定。

## 结论

**隔离演练通过。** 在演练库 `commerce_dw_dv03_rehearsal` 上，用与生产同一代码路径（仅 Namespace 不同）完成：

| 演练 | 结果 |
|---|---|
| F1 old→new 全程发布 | 门关期间读被拒（`REFUSED(GATE_NOT_OPEN)`）；9 视图切换 + 7 派生文件重绑；门仍关时核验 **11 项全 true**；7 项指标候选==active；pointer→候选；released；开门后 8 视图 / 800 条索引可读 |
| F2 切换中途故障 + 进程重启 recover | 注入 `switch:m4_v_category_member` 后中断（6 视图已切、门 closed、journal switching）；读被拒；新连接 recover → `released_via_recover`，续切 2 视图+派生+门关核验+开门；可读 |
| F3 显式回退 | 按备份旧字节原文恢复 **8 视图（含 d07）+ 7 文件 + pointer**；门关核验零问题；旧绑定可读（800 条索引、指标相等） |
| 负向矩阵 | 篡改备份 sha → 回退拒绝、journal rollback_failed、门保持 closed、读被拒；pointer 缺失 → 读失败；错版本派生文件 → 检出精确字段不符；缺文件 → 检出；epoch 1..9 单调、next 10（无 ABA） |

epoch 8→9 的最终链为源冻结后一次完整重跑，构建前后源 SHA 相同。受控测试 64/64（DV-03 14 项 + DV-02 回归 50 项）；历史完整性门禁 PASS。完整 48 例按约定留发布候选节点。

**实际主库/活动文件不变**：生产 9 视图 SHOW CREATE sha 前后一致、无一指向演练库或 DV-02 候选；7 派生文件 + D06 pointer/gate/journal sha 不变；active dv `b1bc516f…` 不变；DV-02 签收候选 manifest 与 sidecar sha 不变；active/候选 DWD 均 99,441 行；无 GRANT 提及演练库/候选库；`etl/d06_release.py` 字节 == D06 identity 记录。

## 新协调器 `etl/dwd_rep_d04/release_ext.py`

**复用**（仅底层纯函数/原子写/RealAdapter 运维连接）：`atomic_write_json`、`now_iso`、`_h`、`_def_body`、`make_switch_ddl`、`RealAdapter`、`PHYSICAL_23`。
**不复用**（绑定旧身份/五视图/内部开门时序）：`run_publish/run_recover/run_rollback`、`apply_switch`、`converge_closed`、`restore_from_journal`、`build_journal`、`plan_new_defs`、`_classify`、`bind_manifest`。不猴补。

关键实现：按**库名**改写视图定义（冻结 `rewrite_def_to_cand` 以三段匹配，在 live 四段形态上只改写 10/43——新写并强制零旧候选引用）；语义分类（列清单 + 物理引用集合，文本判等只在引用集合一致时采信）；备份旧字节原文落盘并先核备份自洽；派生文件**字节写**（避免 Windows 换行翻译）；epoch 单调；`Namespace` 把演练库写死为 `commerce_dw_dv03_rehearsal`（其它库名拒绝）。

状态机：gate closed → journal（备份+计划）→ 切视图（依赖序，每步持久）→ 写派生 → 门仍关核验（绑定+真实查询）→ pointer → released → open；失败自动回退；重启后 `recover` 按 live 分类前进；`rollback_failed` 需显式 `retry_failed` 且无 unknown。

## M4 corpus / index / KB 身份（真实采证）

- `corpus_version = sha256(json identity)` 精确复现 `9b660bc6…`；identity 绑定 selection_rule + seed + strata + phase + **九源 CSV sha** + DS02 hashes，**不含** d6 data_version；九源与当前一致。
- 候选上 800 条已索引评论（review_key / score / doc_id / index_version / data_version）内容 sha 与 active **逐行相同**；index `b80e9cc0…`、dataset `162c16d3…`（800/800）。
- 结论：文本与索引内容身份与 dv 无关 → **可复用、无需重嵌入**；只需单独生成并验证派生绑定（index identity.d6 / corpus_pointer.d6 / index_pointer.d6 / kb_manifest.data_version）。静态 `m4-index-not-loaded` 已纠正为真实 `b80e9cc0…`。未创建 RAGFlow dataset。
- **未证明**：派生绑定重生成器与 M4/KB 发布器 gate/journal 语义的联调 → 显式阻断。

## 演练中发现并修复的缺陷（全部保留记录）

1. 冻结 rewriter 对 live 四段引用只改写 10/43 → 新写按库名改写。
2. Doris `SHOW CREATE VIEW` 回显无库限定 → 演练库视图头显式限定。
3. Windows `write_text` 换行翻译使派生文件 sha != 计划 sha → 字节写（run1b 由此自动回退，fail-closed 正确）。
4. **d07 回退漏恢复**：分类器文本判等掩盖目标库差异 → 要求物理引用集合一致（run4 发现、run5 修复，F3 恢复 8 视图）。
5. 篡改备份 sha 的回退曾被语义判等掩盖 → 备份自洽性检查。
6. `journal_write` 未建目录 / 备份未回落真实文件 / `cur0`-`cur` 混用 → 修复（后者造成一次真实中断，作为进程死亡形态保留 run1a）。

## 真实 vs 受控

- **真实 Doris 演练**：演练库创建、9 视图初始化、F1/F2/F3 真实 DDL/DML（仅演练库）、门关读拒、8 视图 COUNT、800 条索引、7 项指标真实 SQL、生产状态前后实算。
- **受控故障**：`fail_after` 注入（真实中断点）；journal 备份 sha 篡改、pointer 删除、派生文件错版本/删除（篡改后恢复）。
- **未执行**：生产切换、RAGFlow 新 dataset、M4/KB 发布器联调。

## 下一阶段生产切换方案（待审，未执行）

见 [production_switch_plan.json](production_switch_plan.json)：入口函数、精确对象清单（8 视图 + 7 派生文件 + 3 状态文件）、备份路径 `docs/implementation/D06/release_backups/epoch_NNNN/`、P0–P7 顺序、开门条件、回退/恢复命令、必要源码演进与阻断项。

## 局限

- 演练用独立 state_dir；生产 D06 目录下新 journal 与 `doris_client.snapshot_versions`（读 `journal.state ∈ {released, rolled_back}`）兼容性未在生产目录演练——新值 `switching/rollback_failed` 均被客户端拒绝（方向正确）。
- 生产 CLI 包装与 `--state-dir` 守卫未实现。
- 演练 `ads_v_sales_overview` 指向主库视图（FOLLOW，与生产一致）。
- skip_reload 伪 `ROW_COUNT_MISMATCH` 为 DV-02 已披露旧局限，按约定保留。

## 待 root 定稿

- D06 目录 `release_journal.json` 共存策略（同名新结构 vs `_ext` 改名+客户端改动）。
- M4/KB 发布器联调是否属 DV-04。
- 生产 CLI 包装的实现与签收归属。

## 收尾

写完即停，交同一独立 Flash。审批通过后才进入实际激活阶段。未切换、未激活、未改生产、未提交 git；旧库与所有尝试保留。
