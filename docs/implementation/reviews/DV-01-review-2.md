# DV-01 修订复审（DV-01-review-2）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **9**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **16**
- 报告：`docs/implementation/DV-01/revision3/execution_report.json`
  SHA256 `8da13c998d0ace22120fc458e0b38835dae8c15778c350a41b7a6cf9b224511a`
- 停写清单：`docs/implementation/runtime/DV-01_stopped_manifest_r2.json`
  SHA256 `af3d28f1d448a2dec63416f33db996ef3314f024fa0d8b0972c7e37bafb18ef3`（7 项逐一实算相符）
- **判定：fail（1 项新阻断）**——review1 三项阻断在 revision3 设计中已闭合；真实基线结论按 SHA 绑定复用保持不变；fail 由 release_ext 引用不存在的 `ReleaseExecutor` 类导致。候选构建与未来发布分别给结论；**存在未闭合发布前提 → 明确禁止激活**。

## 一、前轮结论与证据保持

- review1 全部负面结论对应工件（作者首版 5 件、我方复算 2 件）SHA 与 review1 实算逐一一致——**负面结论保持，未被改写**；本轮按 SHA 绑定复用前轮 22/22 复算（同 active 版本、同 SQL 集），无新增实跑查询。
- revision2 停写 8 件与 root preflight（`6ef25c6f…`）记录逐一相符；其 live DDL 与 M13 补证（`55959831…`/`38da461e…`，M13 M4 资格 96,470/6,534 与 DWS 逐月一致）核实后引用。

## 二、review1 三项阻断逐项复验（设计层全部闭合）

1. **BLOCK-1（命名/代次）已闭合**：S4 改为复用实有 `derive_generation_db(dv_ext, generation)`（identity_d06.py L165）+ `CAND_DB_RE` fullmatch + `GENERATIONS` 枚举；是否扩展 GENERATIONS 列为 root open question，未擅自放宽。
2. **BLOCK-2（identity 固定路径）已闭合**：新 `identity_ext.py`（etl/dwd_rep_d04/ 版本化新增）以 15 键超集（11 继承 + raw 规则 + 3 新键）计算 dv_ext；旧 loader 写库前自行派生旧目标（L206）、旧 resolver 拒外部 dv（L95–118）的事实陈述与实码相符；新链 `never_calls` resolve_loaded_target/candidate_target/bind_manifest/_bind；manifest 由同一执行链产生（撤回装载后补 manifest）；S3–S6 **写前锁定扩展身份**、三元组不可变。复用函数逐一实存（semantic_inputs L27、precheck_sources L56、convert_chunk L154、stream_load L101、dq10 纯件 L167–255 等）。
3. **BLOCK-3（候选 M4 隔离）已闭合（附 open question）**：候选注册表副本 + 候选验证客户端作为新增旁路文件，须 root 认可——未擅自视为已授权。
4. **真表/九源强校验**：verify_manifest_ext 逐键比较（缺/多/不等拒）+ 九源实文件 SHA 重算 + 可选连接后 SHOW TABLES 对照 PHYSICAL_23 实集合 + db==derive + target≠active——非键存在即认。

## 三、真实 M4/KB 状态订正核实

revision2「M4 index not-loaded」确为错误：`release_state.json`（本地采证，脱敏 bytes/sha256）显示 corpus released(seq1, 9b660bc6…)、index released(seq2, b80e9cc0…, binding 57ab2c07…)、两 gate open、kb gate open(seq4)、kb_manifest.data_version=b1bc516f…；`m4_index_live.json` 真实 Doris 查询（SQL 原文在档）index_ready=800/text_ready=800、单一 index_version。`m4_schema_registry.m4_index_version='m4-index-not-loaded'` 为过时静态字段——早期静态注册表未被当作当前发布状态（订正正确）。版本链 d6→corpus→index→kb 全部绑 active dv，纳入切换验证清单（8 类对象）；任一无法重绑定则 gate 保持 closed。

## 四、阻断发现

**DV-01-BLOCK-4：release_ext 设计引用不存在的 `ReleaseExecutor` 类。**
`design_proposal.json` §3「复用 d06_release 的 ReleaseExecutor 状态机（gate_close/journal_write/view switch/graph_verify/pointer_write/gate_open）」——etl/ 与 services/ 全文**无 ReleaseExecutor**；d06_release.py（`a2d41b65…`）实有可复用面为 `run_publish`(L720)/`run_recover`(L847)/`run_rollback`(L987)/`converge_closed`(L675)/`apply_switch`(L436)/`restore_from_journal`(L418)/`plan_release`(L411)/`build_journal`(L393)/`RealAdapter`(L461) 与 `rewrite_def_to_cand`/`fetch_view_defs`/`_classify`/`bind_manifest`/`read_release_state`/`assert_target_writable` 及步骤常量 `FAIL_AFTER_STEPS`。
**退修要求**：把 §3 复用清单改为实有符号（run_publish 编排 + RealAdapter 注入 + converge_closed/apply_switch/restore_from_journal），或明确哪些编排步骤为新写代码及与旧 run_publish 的分叉点；不得引用不存在的类名/函数名。

## 五、激活禁止（强制前提）

在以下全部闭合前，**禁止激活与任何生产视图/pointer 写入**（设计自身亦如此约束，S0–S8 gate 全程 closed）：
1. corpus/index 在 dv 切换下的重绑定方式（重生成 pointer vs 重建索引 800 条）未实测——设计已列为阻断条件，须 root 定稿；
2. DV-01-BLOCK-4 修订；
3. GENERATIONS 扩展、候选验证客户端/模板副本旁路、load_ext 等字节是否纳入 dv_ext 三项 open question 须 root 定稿。

## 局限

- revision3/revision2 均未实际运行任何新路径——本审批不批准候选构建执行；阻断修订后需另行复审。
- 审核仅覆盖数据版本方案与已实测基线；U3 证据未触碰；NULL-answer-last/score_valid 语义分支仍未实测覆盖（沿用前轮局限）。
- 写入仅 `docs/implementation/reviews/DV-01-review-2.{json,md}` 与 `Temp/dv_review/DV-01/review2/**`；未改作者报告/脚本/旧证据/门禁/review1；无写 SQL、无服务启停、无 git 提交、无覆盖旧输出命令。
- fingerprints 全部实算纯 64 hex。

**verdict=fail，STOP WRITING，CLOSED**。
