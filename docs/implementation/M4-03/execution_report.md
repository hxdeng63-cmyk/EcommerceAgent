# M4-03 执行报告（M4-03 真实评论小样与追溯映射（corpus + 受控文本快照 + v2 投影迁移））

- 报告版本：1（权威=execution_report.json，本 MD 为机械生成视图）；generated_at=2026-12-04T13:06:02+08:00
- ready_for_review=**True**；awaiting root 派不同会话 flash 独立审批；NOT self-approved；不自解任何 hold；不开始 M4-04
- 执行者身份：dispatch `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / tier=pro / model=glm-5.3-flash / provider=yijing（以 root dispatch 收据为准；不冒称旧 job25）

## 语料（corpus）

- N=800（任务区间 500-1000）；corpus_version=`9b660bc6b0aaac22…`；seed=`m4-corpus-seed-20261204`
- 选择规则：m4-select-v1：sha256(seed|review_key) 升序分层 P1(9格×25)→P2(每州×2)→P3(对照≥80)→P4(填满800)
- 抽样阶段：P1=225 P2=54 P3=12 P4=509
- 批内覆盖（仅批次范围，不外推）：评分 bad=187/mid=98/good=515；物流 late=102/on_time=614/other=84；对照(good∧on_time)=465；州覆盖=27/27；代表评分行=797
- 排除计数：empty_text=56537（=DS02 both_missing 全库值）；交叉核对不一致=0；D04 复制不一致=0；DS02 文本行不在 Doris=0
- 文本：复用 DS02 已脱敏 title/message；PII 残留 0；raw/PT/清洗 hash 与变换版本分开；index 全 pending（doc/chunk/dataset=NULL、index_ready=0）

## 受控装载与发布状态

- 发布协议：gate=closed → manifest 冻结归档 → 写前备份 → journal=switching（读者拒）→ DELETE+INSERT 800（禁止追加）→ operator 审计（计数/每key≤1行/版本一致/逐key sha）→ pointer(seq=1) → journal 收口互核 → gate=open+绑定 → journal=released
- pointer：release_seq=1 corpus_version=`9b660bc6b0aaac22…` expected_counts={"text_rows": 800, "index_map_rows": 0, "view_rows_total": 99224, "text_ready_rows": 800}
- gate：open 绑定 seq=1 manifest=`575822ec5910f849…`；journal=released（11 步骤链）
- 装载审计：text_rows=800、每 key≤1 行=证、data_version/sanitized_version 全表唯一=证、index_map=0、逐 key sha 复算 0 错
- 独立重算（recompute）：match=**True**（新鲜受控 SQL+DS02+CSV 源，corpus_version 全等，零写入）

## v2 投影迁移（root 显式授权）

- 新视图 `commerce_dw.m4_v_review_evidence_v2`（13列兼容 + text_data_version/sanitized_version/index_dataset_id；无文本 NULL）；live 定义 sha=`5b11c1d2a238ae7b…`
- 兼容回归：旧3视图字节不变 + D7 六端点 pre/post 全 ok + D7 对 v2 denied + 基表仍拒；v2 注册表绑定当前契约与 base 实际 hash
- 诚实记录：视图创建于首次 install（12:58:30，授权即时生效）；该次 all_ok 因 SHOW GRANTS 格式假设误报；第二次 install 重入取证 all_ok=true（详见 JSON honesty_note）

## NB-09 写权限回归（装载前/后）

- pre/post：两张非空隔离 fixture 保持非空、app 尝试零真实行变化（delete_nonempty/insert/update 均 denied errno=1105，仅 WHERE 1=0 no-op）；不对 corpus 实表做 app 写探针

## advisory 两处错误（root 指令指出）

- 错误1：advisory v1 曾引用 review-1 推断『空表 DELETE OK=存在有效写路径』——已被 review-2 非空 sentinel 实测推翻（匹配行 DELETE/INSERT/UPDATE 均 errno=1105 denied，仅 WHERE 1=0 no-op 且 0 行）。本轮实测与之一致（NB-09 pre/post data_changed_by_app=false），继续沿用该推断即为错误；advisory v2 修订记录（corrections_log_v2 C1）已自纠
- 错误2：advisory v1 未把 dataset/doc/chunk 实际 ID 明确为建库后输出——这些 ID 是上传/嵌入后才生成的输出绑定，不得进入建库前 index identity（否则循环依赖）。本轮 corpus manifest identity 不含任何后生成 ID（tests 断言 EXCLUDE_IDENTITY_KEYS），index identity/binding 留待 04 按 binding_manifest 分离执行；advisory v2 C2 已自纠

## 测试与命令

- tests/m4 全套 62/62 OK（22 既有 + 40 新增 corpus_*）
- 全部真实命令/退出码/失败迭代如实记录于 JSON executed_real_commands（含 3 次 build/2 次 install/1 次 verify 的中间失败与修复）

## 边界（未执行/未改动）

- 不改 02 已批面：3 旧视图 DDL/02 客户端/SQLGuard/v1 注册表/M4 契约/base 契约/install 脚本/oracle 脚本（本轮前后 sha 全等证明于 02_BYTE_IDENTITY）
- 不重跑 D6 ETL/不重载 activeB/不改 D6 release pointer/gate（D6 全程只读 assert_queryable）
- index doc/chunk/dataset 未生成：index_map 表 0 行、全部 NULL、index_ready=0（04 阶段真实建库）
- G4 未放行；不输出带评论证据的综合结论；不开始 M4-04+
- 翻译/主题未做：translation/topics 保持 NULL；覆盖率仅批次范围，不用小样推全量业务主题比例
- NB07 原状保留：docs/implementation/M4-02/m4_view_install.json 历史宽措辞未改（字节不变），不冒称其原件已更正
- 不写 reviews/全局 HANDOFF/catalog/技术同步/rootledger；不派子 agent；不改模型/provider 绑定
- D6 事实列 MAX 口径缺陷（NB-06）保持单列治理跟踪，不代改

## 02 字节不变证明

| 文件 | sha256（前16） | match |
|---|---|---|
| services/m4_doris_client.py | `47a4fb1b3c312e7e…` | True |
| services/sql/m4_order_scope.sql | `e9134a789178db23…` | True |
| services/sql/m4_category_member.sql | `0bf4ed25451ea5c4…` | True |
| services/sql/m4_review_evidence.sql | `3a6b9a892126e1ae…` | True |
| services/sql/m4_tables.sql | `fbcafd97095848ac…` | True |
| config/metrics/commerce_metrics_m4_v1.json | `0615401ab2a37145…` | True |
| knowledge/generated/m4/m4_schema_registry.json | `a88272a63f739c54…` | True |
| knowledge/generated/m4/m4_metrics_registry.json | `55dd0ac837c53738…` | True |
| docs/implementation/M4-02/m4_view_install.json | `ddef65a3afc81cbd…` | True |
| scripts/smoke/m4_install_views.py | `38f81b021c96745b…` | True |
| scripts/smoke/m4_oracle_crosscheck.py | `a8704fc3ee31adf1…` | True |

