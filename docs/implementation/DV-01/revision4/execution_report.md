# DV-01 修订 4：以实有符号替换 release_ext 小节（闭合 DV-01-BLOCK-4）

- stage：DV-01（revision 4，定点设计补充）　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：17（会话公开采样「preparing turn 17」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；补充：[design_addendum.json](design_addendum.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)。

## 本修订做了什么、没做什么

- 只替换 revision3 设计的 §3 release_ext 小节，其余不变。没有重写整份设计，没有重跑数据，没有新增 SQL，没有实现候选。
- 未写 SQL、未触碰 D06 文件、未起停服务、未提交 git。
- revision1 / 2 / 3 与既有证据的任何字节未动；两轮负面审批原字节未动。

review-2 的唯一阻断是：revision3 §3 引用了不存在的 `ReleaseExecutor` 类。本回合全文检索确认 `etl/` 与 `services/` 中它出现 0 处。

## 一、实有符号

`etl/d06_release.py` 的全部顶层符号与行号见 addendum §B。与本补充相关的实有面：`RealAdapter`、`plan_new_defs`、`build_journal`、`plan_release`、`check_dependency_graph_consistency`、`atomic_write_json`、`gate_write`、`restore_from_journal`、`_classify`、`apply_switch`、`converge_closed`、`run_publish` / `run_recover` / `run_rollback`、`bind_manifest`、`rewrite_def_to_cand`、`make_switch_ddl`、`parse_view_deps` / `resolve_view_graph`、`_def_body`、`pointer_restore`、`assert_target_writable`。

## 二、哪些能直接复用，哪些不能

**可直接复用**（原语，无五视图或门时序耦合）：`atomic_write_json`、`read_release_state` / `state_paths`、`gate_write`、`RealAdapter`（`fetch_view_defs` 用显式 `views=9` 参数化调用）、`rewrite_def_to_cand`、`make_switch_ddl`、`parse_view_deps` / `resolve_view_graph`、`_def_body`、`verify_candidate_objects`、`build_journal`（基础 journal，再扩展字段）、`plan_release`、`pointer_restore`、三个门禁校验函数、`assert_target_writable`。

**不能直接复用**——它们硬编码了五个视图或内部门时序：

| 函数 | 旧约束 | 新编排 |
|---|---|---|
| `_classify` | 只遍历 4 个 SWITCH_VIEWS | 新写 `_classify_ext(views=9)`，逻辑同，unknown 拒覆盖 |
| `plan_new_defs` | 只做 4+1 视图，且改写后引用必须 ∈ PHYSICAL_23 | 新写 `plan_new_defs_ext`，分 rewrite / follow / regenerate 三类 |
| `apply_switch` | 只切 4 视图，**内部直接置 released** | 新写 `apply_switch_ext`，只切视图不改 state |
| `restore_from_journal` | 只恢复 5 视图 + pointer | 新写 `restore_from_journal_ext`，含注册表 / 语料索引 / KB |
| `converge_closed` | 4 视图 + 默认 5 视图 fetch | 新写 `converge_closed_ext` |
| `run_publish` / `run_recover` / `run_rollback` | 受旧身份（`bind_manifest`）、五视图、内部开门时序约束 | 不可对扩展 manifest 调用，不依赖注入机制；旧入口对旧 manifest 行为不变 |
| `bind_manifest` | 等于旧 identity | 由 `verify_manifest_ext` 替代 |

`plan_new_defs` 的 PHYSICAL_23 约束是关键分叉点：`ads_v_category_monthly_d07` 引用稳定视图、`m4_v_review_evidence` 引用主库元数据表，两者都会被旧函数拒绝。

## 三、新协调器 release_ext.py

对象分三类：
- **rewrite**：4 个直接视图 + M4 三视图（`m4_v_review_evidence` 保留主库元数据表引用）
- **follow**：`ads_v_sales_overview`（不改定义）
- **regenerate**：`ads_v_category_monthly_d07` 重渲染、3 份注册表、`kb_manifest`、corpus / index pointer、KB gate

与 `run_publish` 的逐步分叉见 addendum §D。要点：bind 换成 `verify_manifest_ext`；候选校验换成 `derive(dv_ext, gen)` + `CAND_DB_RE`；顺序是直接视图 → M4 视图 → d07 视图 → 注册表 / KB / 语料索引 → **gate 仍关时**核验 9 视图依赖图、八项指标、DWD-vs-D04、`index_ready=800`、四个 gate 的 bound 字段 → 全部通过才写 pointer、released、gate open。journal 把全部旧字节原文备份到 `backup_dir`，不由 hash 反推。用独立 state_dir，不写 D06 目录。

## 四、回退

先在门关闭时核验，再开门做业务入口复验，失败立即重新关闭：分类（unknown 拒覆盖）→ 按备份原文恢复 9 视图、11 个状态文件、pointer → 门仍关时核验 sha 逐一相等、八项指标与 `index_ready` 复验 → 全相等才开门 → 门开后跑 MT-04 / RT-03 / RT-10，任一失败立即关门、exit 4，不宣称恢复。

## 五、root 决定的纳入

- 候选专用只读客户端与候选模板可作为新增文件，不再列为待定。
- 会改变物理数据的 loader / 转换与实际渲染输入纳入扩展身份：dv_ext 键集在 revision3 的 3 个新键上追加 load_ext 字节 SHA 与候选 DDL 渲染结果字节 SHA。dq10_ext / release_ext 不改物理数据，仍只记 implementation_inputs。
- 独立实现清单的每个键必须存在**且等于当前文件实际 SHA**，与整套预期键集逐项相等，不能把键存在当字节相符。
- 九源表名集合与每个源文件 SHA 必须精确全量：多表、少表、任一不符都拒绝。
- 旧源、immutable 报告、仓库既有文件不变；不增任意代次。
- 语料索引的重绑定须经实际组合演练前不得激活。

## 六、发布阻断（直到演练）

release_ext 与全部 `_ext` 函数未实施；corpus / index / KB 重绑定未演练；9 视图跨依赖切换与 gate 仍关下的核验未演练；回退核验与业务入口复验未演练；碰撞 / 停机 / 重跑未演练。以上全部为发布阻断。**DV-02 仅隔离构建**（候选库 + 候选验证客户端 + `verify_manifest_ext` + DQ-DWD-REP 对账），不含切换。

## 七、引用的数字与证据

引用 revision2 / revision3 已核实值，本回合未新增 SQL：99,441 / 98,673 / 768；113 差异（全部 rep < MAX）；14,494 vs 14,437；`bad_d04_good_max=57`；547 多评论订单；M13 M4 资格 96,470 / 6,534 与 DWS 逐月一致。文件与 SHA 见 addendum §H 与 evidence_manifest。

## 八、待 root 定稿

- GENERATIONS 是否扩展（本补充维持不增代次）
- corpus / index 重绑定方式须经组合演练定稿

## 收尾

写完即停。两轮负面审批与全部旧工件原字节未动。等待同一 DSH-flash 复审。
