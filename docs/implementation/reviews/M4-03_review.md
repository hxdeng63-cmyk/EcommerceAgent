# M4-03 独立审批（M4-03-review-1）

- verdict：**pass**（blocking=0 / non_blocking=7）
- 权威记录=本目录下 `M4-03_review.json`（sha256=`84b807195ee62098b414fa124af653ef26c4069995c361fd35e76671669af765`，bytes=45142）；本 MD 为其机械生成视图，不手工维护重复字段
- reviewed_at=2026-12-04T13:15:22+08:00
- 被审工件：execution_report.json sha256=`a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2`（24113 bytes，report_version=1）
  - execution_report.md sha256=`9814147536f56005edf6a5f304dcca5e8075fe0398d053c4273f97d9be270a23`（6129 bytes）
- 审批者：独立原生 DSH 审批者（flash；非执行者）；job=`hub-3-mx8iwbmy` / session=`session-f3cb5fad-b52d-4c6a-a401-b98b3971c369` / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing
  - dispatch 收据：`docs/implementation/runtime/M4-03_flash_review_dispatch.json`（sha256 `dceee4e91b326e19cbbdcbf88fa7f56b69b9c1a0aa6a7832f7ea09121164ad11`）
- 执行者：job=`hub-2-mx8hm9eq` / session=`session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / tier=pro / model=glm-5.3-flash / provider=yijing
  - 收据：`docs/implementation/runtime/M4-03_pro_dispatch.json`（sha256 `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430`）；完成收据 sha256 `18c5c3b0c53a56008aba65370279ee8febd3e4c5f9dad7084a7a15e5f2469742`
  - 03 的实际执行者；原 pro c84/turn6 因冷恢复缺工具未做 03 业务操作、已由 root 停止，本轮未误用该旧身份。
- 独立性：审批会话 session-f3cb5fad… 与执行会话 session-da2c37a1… 不同；本审批者未参与 M4-03 任何实现或写入；仅消费公开证据（执行报告/任务书/前置 02 评审/上游保护清单/dispatch 收据），未读取任何 agent 私有 analysis。
- 边界：不修改执行物/代码/数据/服务/权限/KB/global；不派任务；不写 reviews 以外的任何产物；不开始 M4-04；DB 侧仅 SELECT 与对两张隔离 fixture 的写尝试（全部被拒且行内容前后不变）；release 协议实验全部在 Temp 隔离副本上进行，线上 release 目录与已批工件零改动。

## 判定含义

pass = M4-03 当前版本（execution_report.json SHA256=a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2，report_version=1）在本阶段范围内（真实评论小样与追溯映射：500-1000 非空真实 PT 评论 corpus、受控文本快照装载与发布保护、root 授权的 v2 投影迁移与其权限面）经审批者独立复算与独立探针核验成立：N=800 与选集被独立重实现逐键复现、800/800 逐键核源行/文本/hash/脱敏、排除数与候选总体无静默丢行、批内覆盖 9 项独立复算一致、DB 实况每 key≤1 行且版本一致/无 fanout/无假 doc-chunk、M4 app 无基表与写权限且 D7 授权零扩大、release 失败路径 fail-closed、旧 02 已批面与上游保护基线字节零漂移、凭据与正文零外泄。本判定不含索引已 ready 或语义 Recall 达标（04/06 范围）；7 项 non_blocking 均为加固/说明类，不构成退修。本结论仅对上述 SHA256 绑定的当前版本成立；后续任何改动需重新审批。

## 核验项（checks）

| id | 核验内容 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R1-01 | 本轮绑定的是当前执行报告版本（实际读取，非沿用） | 字节级实算 docs/implementation/M4-03/execution_report.json SHA256 与长度 | 实算 a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2 / 24113 bytes，与 root 交付值 a2b3482c…6cd2 一致；report_version=1；publication_scan.json 的 report_binding 亦指向同一 sha | **pass** |
| R1-02 | 执行者身份与 root dispatch 收据一致（不猜 job/session/tier/model/provider） | 读 runtime/M4-03_pro_dispatch.json + M4-03_pro_completion.json，逐字段比对执行报告 executor.dispatch | 收据：id=hub-2-mx8hm9eq / session=session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc / tier=pro / model=glm-5.3-flash / provider=yijing；completion 收据 status=done endedAt=2026-12-04T05:06:43.672Z；执行报告 executor.dispatch 五字段全等 | **pass** |
| R1-03 | 未误用已停旧 writer 身份（旧 job25/session-c84） | 核对执行报告 executor.note 与本轮绑定的收据路径 | 执行报告显式声明不冒称 job25/session-c84bced9；本轮绑定的收据文件即 runtime/M4-03_pro_dispatch.json（sha 与 fingerprints 一致），非旧收据 | **pass** |
| R1-04 | 审批者身份真实且与执行会话不同 | 读 runtime/M4-03_flash_review_dispatch.json | 本审批者：job=hub-3-mx8iwbmy / session=session-f3cb5fad-b52d-4c6a-a401-b98b3971c369 / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing；与执行会话 session-da2c37a1… 不同；审批者未参与 03 实现，未写任何执行物/代码/数据/服务/权限/KB/global | **pass** |
| R1-05 | 前置 02 独立 pass 已成立 | 读 reviews/M4-02_review.json 判定字段 + runtime/M4_post_recovery_verification.json | M4-02_review.json review_id=M4-02-review-2 verdict=pass blocking_findings=0；恢复复跑 verify/crosscheck 均 0 退出 | **pass** |
| R2-01 | 源九 CSV 逐件实算 hash 与 manifest/报告声明一致 | 对 big_data/ 9 个 CSV 独立重算 SHA256 | 9/9 一致（含 olist_order_reviews_dataset.csv=012b61c7…797d7）；与 manifest.identity.source9_csv_sha256 及报告 manifest.source9_sha256 三方全等 | **pass** |
| R2-02 | DS02 冻结上下文 4 件 hash 实算一致 | 对 data/processed/olist_reviews/4 件独立重算 SHA256 | 4/4 一致（reviews_context.jsonl=97765bc5…7e50、review_key_source_map.jsonl=8b8095fb…4a85b、validation_report.json、qa_samples.jsonl） | **pass** |
| R2-03 | 契约/注册表/base 契约 hash 实算一致 | 对 config/metrics/commerce_metrics_m4_v1.json、commerce_metrics_v1.json、v1 ���/指标注册表重算 | 4/4 一致；v2 指标注册表 pinned m4_metrics_config_sha256 / base_contract_sha256 均等于实际文件 sha | **pass** |
| R2-04 | 候选总体计数与排除数可独立复算（无静默丢行） | admin 只读直查候选物理库 dwd_fact_review 统计 + 与 v1 视图联结结果对账 | dwd_fact_review=99224 行、score_valid=1=99224、score∈1..5=99224、score 越界/NULL=0、distinct review_key=99224；v1 联结亦=99224 ⇒ 候选 SQL 的 inner join 未丢任何行；排除数仅 empty_text=56537，pool_eligible=42687，99224-56537=42687 自洽 | **pass** |
| R2-05 | 选择规则/seed/固定 strata 可由独立实现重算（不调用被测生成函数） | 审批者依 manifest.identity 声明的规则规格自写一份独立实现（seed=m4-corpus-seed-20261204，rank=sha256(seed|review_key) 升序，P1 9格×25→P2 每州×2→P3 对照→P4 填满 800），与生产函数无调用关系 | 独立实现得到 keyset 与 manifest 完全相同（only_mine=0、only_theirs=0），阶段计数同为 P1=225 P2=54 P3=12 P4=509，独立 pool=42687、排除 empty_text=56537 亦全等 | **pass** |
| R2-06 | P3 计数与『对照≥80』表述的算术自洽（消除阅读歧义） | 复算对照定义 good∧on_time 的逐阶段增量 | P1+P2 已选对照 68 条 < 目标 80 ⇒ P3 补 12 条恰好达 80；P4 填充再加 385 条 ⇒ 批内对照=465，与报告 coverage_batch_scope.controls_good_on_time=465 一致；『P3(对照≥80)』为目标值而非 P3 增量 | **pass** |
| R2-07 | 源 ordinal 为 0 基且逐键可复算 | 对全部 800 键重算 rk_<csv_sha[:16]>_<ordinal:06d> 形态并核对 DS02 映射表 | 800/800 键形态规则成立（违规 0）；ordinal 区间 89..98790 < 原始行数 99224；DS02 map 与 manifest record 的 source_ordinal 逐键相等（违规 0） | **pass** |
| R2-08 | 全样本 800 键逐键核源行/文本/hash/脱敏处理 | 对每键：DS02 上下文 → 原始 CSV 第 ordinal 行 → 重跑已批 DS02 脱敏规则 → 重算各 hash → 比对 manifest record | 800/800 全部通过：review_id/order_id/review_score 与 CSV 行及 DS02 一致；raw_title/raw_message sha256 相符；独立重跑 DS02 掩码后的 title/message 与 DS02 存储值逐条相等；pt_* 与 sanitized_text_sha256 相符；sanitized_text=combine(masked title,masked message) 相符；空文本 0 条 | **pass** |
| R2-09 | 重复 review_id 保留不同 review_key（选择不按 review_id 去重） | 统计全库重复 review_id 与批内重复情况，并核 key 生成规则 | 全库 789 个 review_id 跨不同订单重复（同一订单内 0 个）；批内同 review_id 最大计数=1（无成对重复）；13 个被选键的 review_id 在全库有兄弟键但兄弟未被同批去重；因 key=源行序号，重复 review_id 天然映射为不同 review_key | **pass** |
| R2-10 | 原 raw 评分与 D04 代表评分严格分开 | 对全 99224 行按 D04 规则独立重算代表（NULL-last → answer DESC → review_key DESC），逐键比对 is_representative_d04 与 rep_review_score_d04 | 800/800 标志位一致（不符 0）；rep_review_score_d04 与独立重算代表评分不符 0；批内 797 行为代表行；存在 1 键 raw review_score≠代表评分 ⇒ 两口径确被分别留存，未混用 | **pass** |
| R2-11 | 类别成员与 live 视图一致且每评 1 logical record（多品类不重复索引） | 对 800 键所在订单批量取 v1 类别成员视图并逐单比对集合 | 800/800 键的类别集合与 live 视图完全一致（不符 0）；批内含 7 个多品类订单仍各只产出 1 条 logical record（800 评论 = 800 review_key），视图侧无 fanout | **pass** |
| R2-12 | 批内覆盖计数独立复算一致（仅批次范围口径） | 由独立选出的 800 键重算 score_band/logistics/类别成员/州/对照/代表/唯一键/重复对/最小 ordinal | 9 项与报告 coverage_batch_scope 逐项全等（bad=187/mid=98/good=515；late=102/on_time=614/other=84；has_cat=775/no_cat=25；27 州分布逐州相等；对照 465；代表 797；唯一键 800；重复对 0；最小 ordinal 89） | **pass** |
| R2-13 | 翻译/主题未生成，保持 NULL（无虚构） | 逐键检查 review_key_map.jsonl 的 translation/topics 与 index 字段 | 800/800 translation=None、topics=None；index doc_id/chunk_id/dataset_id/index_version 全为 NULL 且 status=pending（违规 0） | **pass** |
| R3-01 | manifest 内容寻址自洽且排除自身/路径/指针/墙钟/后生成 ID | 独立重算 canonical_json(identity) 的 SHA256 并扫描排他键 | 重算 9b660bc6…90b9f = manifest.corpus_version（相等）；identity 内不含 corpus_version/manifest_sha256/paths/pointer/generated_at/envelope/doc_id/chunk_id/dataset_id/index_version/report；envelope（generated_at/out_dir/generator_sha256）位于 identity 之外 | **pass** |
| R3-02 | manifest 归档与源 manifest 字节等值 | 逐字节比较 release/manifests/corpus__9b660bc6.json 与 data/processed/m4_reviews/corpus_manifest.json | 字节全等，sha 同为 575822ec…f6ad | **pass** |
| R3-03 | release 三件套绑定互核与发布序号单调 | 读 gate/journal/pointer 并实测 enforce_seq_monotonic | gate=open 绑定 seq=1 + manifest=575822ec… + d6_dv=b1bc516f…；pointer seq=1 expected_counts={text_rows:800,index_map_rows:0,view_rows_total:99224,text_ready_rows:800}；journal=released 且 11 步链完整（manifest_verified→gate_closed→archived→backup→switching→delete→insert→audit→pointer→closing→gate_open→released）；seq 复用 enforce_seq_monotonic(1) 被拒 SEQ_NOT_MONOTONIC | **pass** |
| R3-04 | 发布协议失败路径 fail-closed（隔离副本实测，未动线上目录） | 把 knowledge/generated/m4/release/ 复制到 Temp 后逐项破坏，调用读侧协议 | 16 项隔离实验中 14 项按预期拒绝：gate closed→GATE_NOT_OPEN、journal switching/failed→JOURNAL_NOT_CLOSED、gate/pointer seq/manifest/d6_dv 不一致→M4_MIXED_STATE、pointer d6_db→D6_DB_MISMATCH、三件文件损坏→RELEASE_FILE_CORRUPT、缺件→RELEASE_FILE_MISSING、tombstone→POINTER_TOMBSTONE、seq 复用→SEQ_NOT_MONOTONIC；未通过的两项见 NB-02/NB-03 | **pass** |
| R3-05 | 写前不可变快照与旧代次可重建 | 读 backups/00000001/backup_manifest.json 与两份表快照 | 备份为装载前态（text=0 行、index_map=0 行，含表级 sha256）且不可变；归档 manifest 留存；回滚以新 seq 发 tombstone，世代不复用（ABA 防线） | **pass** |
| R4-01 | 受控装载后 DB 实况：每 key 至多 1 行、版本一致、无 fanout、text_ready 准确、index_map 空、无假 doc/chunk | admin 只读直查 m4_review_sanitized_text / m4_review_index_map，并经受控 v2 客户端做逐行与计数校验 | sanitized_text=800 行 / 800 distinct key（dup_extra=0）/ data_version 唯一=97765bc5…7e50 / sanitized_version 唯一=m4san1_7548f8a6328430b99ff05fe5；index_map=0 行；v2 视图 fanout 重复键=0，总行 99224=text_ready 800+index_ready 0，与 pointer expected_counts 全等；index 列全 NULL、index_ready=0 | **pass** |
| R4-02 | DUPLICATE KEY 不被当成唯一约束（证明按实况而非声明） | 读两张 M4 自有表 live DDL + 全表聚合 | live DDL 确为 DUPLICATE KEY(review_key)（非 UNIQUE）；证明来自实况：全表每 key 至多 1 行（dup_extra=0）、v1/v2 联结无 fanout、版本一致 —— 未把排序键说成唯一约束 | **pass** |
| R4-03 | v2 视图逐行版本/内容 hash 独立复验（计数不替代逐行） | 经 services/m4_corpus_client.execute_corpus 取 v2 全 800 行，逐行比对 | 800/800：text_data_version==已批 DS02 reviews_context sha、sanitized_version==m4san1_…、sha256(sanitized_text)==manifest 记录、review_id/order_id/review_score 相符、index 五列全 NULL 且 index_ready=0；v1 视图同键 800 行内容 hash 不符 0 | **pass** |
| R4-04 | 读侧版本/内容校验非空转（负控实验） | 对实取行做受控变异后重跑同一组逐行判据 | 错版 text_data_version → 仅 text_data_version_uniform 转 False；内容 hash 漂移 → 仅 content_hash_per_row 转 False；伪造 index_dataset_id → 仅 index_pending_null 转 False；错 sanitized_version → 仅 sanitized_version_uniform 转 False ⇒ 判据有效且非空转 | **pass** |
| R5-01 | 专用非空 DML fixture：真实 M4 app 的有效 DELETE/INSERT/UPDATE 被拒（审批者独立复测） | 仅对隔离 fixture（m4_probe_dml_dup/uniq）以 M4 app 账户发起写尝试，前后用 admin 只读比对行内容（不做任何 operator 写） | DELETE 匹配行(dup/uniq)、INSERT、UPDATE 均 denied errno=1105；仅 DELETE WHERE 1=0 no-op 被接受且 rows_affected=0；两表前后行内容完全相同（nonce/sentinel 未变）⇒ 无有效写路径，与执行报告 pre/post 结论一致 | **pass** |
| R5-02 | NB-09 关闭：装载前后各复验过两张非空隔离 fixture | 核对 m4_dml_probe_pre.json / m4_dml_probe_post.json 的 fixture_setup 与分类，并叠加本轮独立复测 | pre/post 两份证据均记录 fixture 各 1 行非空、data_actually_changed_by_app=false、delete_nonempty/insert/update 均 denied；文件时间序 pre(13:01:24) < 装载(13:01:29) < post(13:01:36) | **pass** |
| R5-03 | 应用权限面未扩大：无基表、无写权限、无 D7 视图 | 以 M4 app 账户直连逐对象探测 SELECT | information_schema 可见对象恰为 4 个 M4 视图（17+3+13+16=49 列，与报告 information_schema_face_change 相符）；m4_review_sanitized_text / m4_review_index_map / dwd_fact_review / dwd_fact_order / bridge_order_category / dim_customer / ods_order_reviews / 候选物理库 / D7 六视图 全部 denied | **pass** |
| R5-04 | D7 授权零扩大且原六端点不变 | 以 D7 账户逐端点探测 + 比对 6 个 D7 视图 live 定义 | D7 六端点 SELECT 全 ok；D7 对 4 个 M4 视图（含新增 v2）全部 denied；D7 information_schema 可见对象仍恰为原 6 视图 | **pass** |
| R6-01 | 旧 02 已批面字节不变（11 件逐件实算） | 对 02_BYTE_IDENTITY 所列 11 件重算 SHA256 并与 expected/actual 比对 | 11/11 相等（m4_doris_client.py 47a4fb1b…、m4_order_scope.sql e9134a78…、m4_category_member.sql 0bf4ed25…、m4_review_evidence.sql 3a6b9a89…、m4_tables.sql fbcafd97…、commerce_metrics_m4_v1.json 0615401a…、v1 schema/metrics 注册表、m4_view_install.json ddef65a3…、m4_install_views.py 38f81b02…、m4_oracle_crosscheck.py a8704fc3…） | **pass** |
| R6-02 | 旧 3 视图 live 定义字节不变（迁移前后回归） | admin 只读 SHOW CREATE VIEW 并对 DDL 取 sha256 | m4_v_category_member=4fc0c65d…（=02 基线）、m4_v_order_scope=7b1a62dd…（=基线）、m4_v_review_evidence=2ad1353e…（=基线） | **pass** |
| R6-03 | 上游保护基线零漂移 | 对 runtime/M4_pre_dispatch_protected_hashes.json 的 files/D06_fingerprints/D07_fingerprints 全量重算 | 9+28+27=64 条目全部一致（drift=0、missing=0） | **pass** |
| R6-04 | 新增为显式版本化迁移，未静默漂移 | 比对 v1/v2 注册表与契约文件 | 新增 services/sql/m4_review_evidence_v2.sql + knowledge/generated/m4/v2/{schema,metrics}_registry_v2.json（registry_version=m4-*-registry-v2，绑定当前 M4 契约与 base 实际 hash）；v1 注册表与契约文件字节不变；m4_index_version 如实为 m4-index-not-loaded | **pass** |
| R7-01 | 发布态与内容绑定指向已批 manifest（不指向可变台账） | 读 pointer/gate 并核对 manifest_sha256 与 corpus_version | pointer.manifest_sha256=575822ec…f6ad=已批 corpus_manifest.json 实算 sha；pointer.corpus_version=9b660bc6…90b9f；release 目录不含任何当前指针/报告/墙钟进入内容寻址部分 | **pass** |
| R7-02 | 报告所声明的全部产物指纹逐条实算复核 | 遍历执行报告内全部 path→sha256 声明并重算 | 22/22 一致（含 manifest/map/stats、v2 迁移实录、v2 注册表、gate/pointer/journal/归档/备份、装载审计、装载后验证、重算、NB-09 pre/post、探针运行器、报告生成器） | **pass** |
| R7-03 | MD 与 JSON 一致（机械生成视图，无矛盾数值） | 逐值比对执行报告 MD 与 JSON 的关键数值与身份字段 | N=800、P1/P2/P3/P4=225/54/12/509、bad/mid/good=187/98/515、late/on_time/other=102/614/84、对照=465、代表=797、州 27/27、empty_text=56537、text_rows=800、release_seq=1、身份五字段全部一致；corpus_version/manifest sha 在 MD 中为截断前缀（9b660bc6b0aaac22…/575822ec5910f849…）与 JSON 前缀相符，无相反数值 | **pass** |
| R7-04 | 发布扫描绑定与当前报告一致 | 核对 publication_scan.json 的 report_binding | execution_report.json=a2b3482c…6cd2、execution_report.md=98141475…0a23，与本轮实算逐字节相符 | **pass** |
| R8-01 | 凭据零泄露（独立 secret 扫描） | 在内存中读取三处私有配置的凭据类取值，对 M4-03 全部公开工件 + 新增模块 + v2 注册表 + release 三件做字面量匹配 | 凭据类取值 7 条，M4-03 公开工件/新增模块/注册表/release 中命中 0；泛化模式扫描（password= / bearer / api_key / basic-auth URL / PRIVATE KEY）命中 0；用户名/字符集等非凭据标识（如 commerce_m4_app、utf8mb4）不计为凭据泄露 | **pass** |
| R8-02 | 评论正文零外泄（原始文本不进公开工件） | 以 800 条已脱敏正文为探针在 docs/implementation/M4-03/ 全目录做子串匹配 | 命中 0；execution_report.md 命中 0；正文仅存在于 M4 自有受控 map 与 DB 快照 | **pass** |
| R8-03 | PII 规则实际效果按风险抽查（不把规则清洗说成绝对匿名） | 对全库 6 条含 PII 的源行核对掩码前后，并在 800 条最终正文上跑 6 类独立探针（url/email/cpf/长数字串/巴西电话/IP） | 6/6 行掩码前分别命中 url×2、url×1、phone×1、phone×2 等原始模式，掩码后对应 [url]/[phone] 令牌、全部探针 0 命中；800 条最终正文独立探针 0 命中；其中 2 行的 [phone] 令牌在更严的独立正则下原始未命中 ⇒ 说明掩码为启发式规则而非绝对匿名，本批恰好 0 条含 PII（掩码效果在本批为真空成立） | **pass** |
| R9-01 | 测试套件独立复跑 | 本机 .venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/m4 -t .，并在跑前跑后比对 M4-03 目录工件哈希 | Ran 62 tests OK（62/62），与报告声明一致；跑前跑后 M4-03 目录工件 0 漂移（测试未写入已批工件） | **pass** |
| R9-02 | reviewer 未修改任何执行物/代码/数据/服务/权限/KB/global | 自审自检：本轮所有写操作仅限 docs/implementation/reviews/M4-03_review.json/.md 与 Temp/review_M4-03_flash/ 隔离目录 | 未改 scripts/services/config/knowledge/data/DDL/授权/账号；未派子 Agent；未开始 M4-04；DB 侧仅 SELECT 与对两张隔离 fixture 的写尝试（全部被拒且前后行不变）；release 协议实验全部在 Temp 副本上进行，线上 release 目录未改 | **pass** |

## 阻断项（blocking_findings）

无（0 项）。本阶段范围内未发现需退修的阻断缺陷。

## 非阻断项（non_blocking_findings）

### NB-01（non_blocking）读侧未做逐行版本/内容 hash 的连续强制校验（保护目前落在装载期与验证期）

services/m4_corpus_client.execute_corpus 的读侧只做 gate→journal→pointer 绑定互核 + D6 版本/库一致 + 注册表/契约 hash 绑定；逐行 text_data_version/sanitized_version/sha256(sanitized_text) 的强制判据目前只存在于 scripts/data_collection/m4_corpus_load.py 的 operator 装载审计与 m4_corpus_verify.py 的装载后验证，二者均经受控读路径执行、且本轮负控实验证明判据有效（每种变异恰使对应判据转 False）。本轮实况 800/800 逐行相符、且 M4 app 对 M4 自有表与基表均无写权限（实测 denied），故当前不存在可发生的错版/漂移。缺口是『消费时不再校验』：若装载后由 operator 侧直接改写行内容/版本列而不再走装载流程，读侧不会自行拒绝。

- 证据：本轮 v2 逐行复验 800/800 相符；负控实验见 R4-04；访问面探测见 R5-03；读侧代码 services/m4_corpus_client.py（execute_corpus 只做 release/registry 绑定，不逐行比 hash）。
- 后续要求：04/05 消费 commerce_dw.m4_v_review_evidence_v2 时必须逐行比对 text_data_version/sanitized_version 与已批 corpus manifest 并对 content hash 漂移 fail-closed；在 04 的消费者内实现该判据（可用 m4_corpus_verify 的同一判据），不得只依赖装载期一次性审计。

### NB-02（non_blocking）读侧未对归档 manifest 文件重算 hash，归档内容漂移不会被读者发现

pointer.manifest_sha256 与 gate.bound_manifest_sha256 互为相等即通过，但读侧从不重算 knowledge/generated/m4/release/manifests/corpus__<sha8>.json 的实际字节 hash。隔离副本实验：把该归档文件的 seed 串改写后重算 sha 由 575822ec… 变为 57e5d62c…，读侧仍返回 readable（未拒绝）。当前该归档字节与已批 manifest 完全一致（逐字节相等，实测），故不影响本次内容正确性；影响面是『归档作为可重建依据』的完整性自证缺失。

- 证据：隔离副本矩阵 out/release_matrix.json 的 archived_manifest_content_drift 项 = NOT REFUSED；R3-02 证明当前字节等值；读侧代码 services/m4_release.py read_corpus_state 未触及归档文件。
- 后续要求：在 services/m4_release.py 的读侧加入归档 manifest 实算 hash 与 pointer.manifest_sha256 的比对（并比对归档文件名与 corpus_version 前缀），不一致即 ReleaseRefused；修复前不得把该归档称为『内容寻址不可变且读者可自证』。

### NB-03（non_blocking）gate 绑定不含 corpus_version，pointer.corpus_version 单点漂移不会被读侧拒绝

gate 绑定的是 (bound_release_seq, bound_manifest_sha256, d6_data_version)，未绑定 corpus_version。隔离副本实验：仅改写 pointer.corpus_version 为 64 个 0，读侧仍返回 readable。当前 pointer.corpus_version 与 manifest.corpus_version 实测全等。

- 证据：隔离副本矩阵 pointer corpus_version drift 项 = NOT REFUSED；R3-03 记录当前绑定全等。
- 后续要求：在 gate 中一并绑定 corpus_version（或在读侧用 pointer.corpus_version 与归档 manifest 的 corpus_version 互核），使 pointer 元数据具备自证性；与 NB-02 一并修复更经济。

### NB-04（non_blocking）本批 0 条含 PII，脱敏有效性在本批为真空成立（不能据本批宣称脱敏已承压）

DS02 全库仅 6 行含 PII 原文，本批 800 键一条未抽中，故 pii_mask_rows=0 / pii_residual_rows=0 是事实但对该批不构成脱敏承压证据。审批者已按风险在 6 条含 PII 的源行上核对掩码前后（掩码前命中 url/phone 等原始模式，掩码后为 [url]/[phone] 令牌、探针 0 命中），并对 800 条最终正文跑 6 类独立探针（url/email/cpf/长数字串/巴西电话/IP）0 命中；另发现 2 行的 [phone] 令牌在更严的独立正则下原始并未命中，说明掩码是启发式规则、并非绝对匿名。

- 证据：R8-03；全库掩码行=6、样本掩码行=0、样本独立探针 0 命中。
- 后续要求：在后续批次/04 语料扩充时保留『按风险抽 PII 行』的实测（不要以本批 0 命中替代），并在任何对外材料中把脱敏表述为规则清洗而非绝对匿名。

### NB-05（non_blocking）v2 迁移的首次 --install 运行证据被第二次重入覆盖，『视图创建+授权即时生效』缺机器留存

docs/implementation/M4-03/m4_v2_view_migration.json 中 create_view_v2 记录 created_now=false、definition_bytes=2008，属第二次（重入取证）运行；执行报告 honesty_note 以文字披露首次运行为 12:58:30 创建视图、其 all_ok 因 SHOW GRANTS 格式假设误报 false。该披露诚实且当前态正确（live DDL sha=5b11c1d2…、M4 app 有效访问探针 ok），但首次运行的机器证据未单独留档。

- 证据：m4_v2_view_migration.json 全文；执行报告 v2_projection_migration.honesty_note；R5-03/R5-04 独立复测该结论在当前态成立。
- 后续要求：如需完整迁移史，另存一份首跑实录（时间/退出码/判定），或在安装脚本中把每轮运行的实录按 run_id 追加落盘；后续 install 不得覆盖既往轮次的实录。

### NB-06（non_blocking）02 探针的『恰 3 视图 / columns==33』断言已过期，重跑 02 verify 会误报（属授权内预期变化）

scripts/smoke/m4_install_views.py 第 546-548 行断言 information_schema 列数恰为 33 且表集恰为 3 个 M4 对象。root 显式授权新增第 4 个 v2 视图后，M4 app 可见列数实测为 49（17+3+13+16），该断言已不适用；执行报告 information_schema_face_change 已如实披露，且该脚本按要求保持字节不变。本轮实测 M4 app 可见对象恰为 4 个视图、可见列 49，与 v2 注册表一致。

- 证据：R5-03（4 视图/49 列实测）、R6-01（02 脚本字节不变）、执行报告 information_schema_face_change。
- 后续要求：不得以该过期断言『错误拒绝』合法第 4 视图；建议在 04 或专门的后续变更中以版本化方式更新该探针期望（如 columns>=33 且表集包含 v2），并在更新前于运行手册标注该断言已过期。

### NB-07（non_blocking）批内无同订单双评论样本，『一评一 logical record / 多品类不重复索引』结构成立但批内未被成对触发

800 键对应 800 个互不相同的订单（批内同一订单没有两条评论），故重复 review_id 的成对保留与一评一记录在本批是结构保证而非批内实测样例；13 个被选键的 review_id 在全库有兄弟键（跨不同订单），已核选择未按 review_id 去重。

- 证据：R2-09、R2-11（多品类订单 7 个仍各 1 条记录）。
- 后续要求：04 建索引时继续以 review_key 为唯一逻辑记录键并保留逐 key 去重断言；后续批次若扩大到含多评论订单的样本，复跑本项以补齐成对实测。

## 治理结转（governance_carry_forward）

- **G-01** [DW-REP-SCORE-001（D6 事实列 rep_review_score=MAX 口径）] — open（root 统筹；须新数仓版本，不得改 activeB）
  - M4 全部视图/模板按 D04 规则重算代表评分，仓内 MAX 字段仅作诊断列；本轮独立重算确认 800/800 与 D04 口径一致，但不得表述为已修复 DW-REP-SCORE-001。
  - 证据：R2-10
- **G-02** [04 消费受控已批内容的强制判据（承接 NB-01）] — open（04 开工前必须落地）
  - 04/05 只能经 services/m4_corpus_client.execute_corpus + commerce_dw.m4_v_review_evidence_v2 读取已批语料，并必须逐行比对 text_data_version/sanitized_version 与已批 corpus manifest（575822ec…f6ad），对错版与内容 hash 漂移 fail-closed；index_map 仍为 0 行、index_ready=0，03 未生成任何 doc/chunk/dataset ID，不得在 04 前把索引能力写为已具备。
  - 证据：R4-03/R4-04（判据有效）/R5-03（读侧权限面）
- **G-03** [release 读侧自证性补强（承接 NB-02/NB-03）] — open（建议 04 前修复）
  - 归档 manifest 实算 hash 与 gate 绑定 corpus_version 尚未在读侧自证；修复前不得对外称该归档为『读者可自证的不可变内容寻址 manifest』。
  - 证据：R3-04 隔离副本矩阵的两项 NOT REFUSED
- **G-04** [M4-02 NB-08（DB 当时不可用）] — closed（本轮 DB 已可用并独立复验）
  - M4-02 审查期 Doris 不可用；本轮 Docker/Doris 已恢复，02 涉及的 DB 侧断言（视图 live 定义、授权面、fixture 非空）已由审批者在本机独立复测并一致。
  - 证据：R2-02/R5-01/R5-03/R6-02

## 未验证 / 不在本阶段范围（unverified_or_out_of_scope）

- M4-04 索引构建、doc/chunk/dataset 真实 ID、Recall@5 与语义评测：未实施、未冒称（本阶段 index_map=0 行、index_ready=0、m4_index_version=m4-index-not-loaded）。
- G4 收口与综合评论结论：未放行、未产出。
- 翻译与主题模型：未做（translation/topics 全 NULL），未以小样推全量业务主题比例。
- 执行报告 executed_real_commands 中记录的 3 次 build / 2 次 install / 1 次 verify 中间失败迭代：无独立留存工件，仅能确认其最终态正确、失败过程由执行者如实自述；本轮不据此判退修。
- 首次 --install 运行（12:58:30）的原始实录：已被第二次重入覆盖（见 NB-05）。
- Doris SHOW GRANTS 不逐对象列权限，本轮授权面以『有效访问探针』证明（SELECT 可见性 + 写尝试被拒），非 SHOW GRANTS 文本比对。

## 历史（history / 退修留痕）

- 第 1 轮 · M4-03-review-1 · verdict=pass · at=2026-12-04T13:15:22+08:00 · 被审工件 sha256=`a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2` · blocking=0 / non_blocking=7
  - M4-03 首轮独立审批。无前轮退修记录；如后续出现退修轮次，前轮件须按字节归档至 docs/implementation/reviews/history/ 且不得抹除。

## 指纹（fingerprints，本机实算，唯一权威）

以上 fingerprints 为本轮在本机实算的 SHA256（字节级），为唯一权威；含当前执行报告 JSON/MD 与全部 M4-03 证据工件、corpus 产物与 release 三件套、v2 注册表、新增代码与测试、02 已批面、上游保护清单涉及的不可变工件。按 root 指示，不绑定必然随放行/派发变化的协调台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md、runtime/M4-02_post_gate_coordination_annotation.json 等）—— 这些仅作上下文读取，不进入本产物指纹。

| 路径 | sha256 |
|---|---|
| `docs/implementation/M4-03/execution_report.json` | `a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2` |
| `docs/implementation/M4-03/execution_report.md` | `9814147536f56005edf6a5f304dcca5e8075fe0398d053c4273f97d9be270a23` |
| `docs/implementation/M4-03/m4_env_probe.json` | `909bc319ca6a08fe06c2e6e3ac192e04b48d7130576e6681053c694147b76c7e` |
| `docs/implementation/M4-03/m4_corpus_load_audit.json` | `18de505c2c487c9005037c7d286936aeb6d88e4167c190a1bb6ba06a7b18a262` |
| `docs/implementation/M4-03/m4_corpus_verify.json` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` |
| `docs/implementation/M4-03/m4_corpus_recompute.json` | `232731485eaa490f985a504c5231fed8c36a4d94a2cca1b94c0b02a95841fed7` |
| `docs/implementation/M4-03/m4_dml_probe_pre.json` | `a67864d22c66edc0d2edd8ae7ef99664169f557ba38aa6ccb1079e72ed6a5b00` |
| `docs/implementation/M4-03/m4_dml_probe_post.json` | `3f824f425b3dba81454675e9d86571a92a342baab44abdc71b6555cfd63de8c1` |
| `docs/implementation/M4-03/m4_v2_view_migration.json` | `1892cefa74106b6f147695586d24c806853e4eb460dbae313f8be66160eda0aa` |
| `docs/implementation/M4-03/publication_scan.json` | `9fdb552fd29d0b701efc4743fcb231292a0145f8b21a56d7d69ff7d1f216a2e7` |
| `data/processed/m4_reviews/corpus_manifest.json` | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| `data/processed/m4_reviews/review_key_map.jsonl` | `4df9807f0f8d9c9f29562363d334052603e2b2bb294c5e907ff2cbadd820989e` |
| `data/processed/m4_reviews/selection_stats.json` | `ba0d53faf4f89065ab498d8ced450f13a1282887f5ad92243ddc6688df6070e2` |
| `knowledge/generated/m4/release/corpus_gate.json` | `8ec8b92247528e4d86be218159ee395fdb74efcaeb4ac50c493f57740f63f131` |
| `knowledge/generated/m4/release/corpus_pointer.json` | `041e9616f379593d5a9af231942708b5b5eff84aa75211e06f489fbcf328efd0` |
| `knowledge/generated/m4/release/corpus_journal.json` | `297a52d02bf840b3480ae520fd199300d54376e777d44a4452d159b963a5f89f` |
| `knowledge/generated/m4/release/manifests/corpus__9b660bc6.json` | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| `knowledge/generated/m4/release/backups/00000001/backup_manifest.json` | `7636472c42a008a548a4121fbaac652e213c1d482d2b88fbe07d94bcafdb4eb6` |
| `knowledge/generated/m4/release/backups/00000001/m4_review_sanitized_text.json` | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` |
| `knowledge/generated/m4/release/backups/00000001/m4_review_index_map.json` | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` |
| `knowledge/generated/m4/v2/m4_schema_registry_v2.json` | `70f6318b8e52350e28152df6aa9e97d0b4459e4019d3425566750c7358ff6a1e` |
| `knowledge/generated/m4/v2/m4_metrics_registry_v2.json` | `ca51c08989a32c07f2d631c74b50be90db5368618c58b264dd67fd0c53fc1521` |
| `knowledge/generated/m4/m4_schema_registry.json` | `a88272a63f739c54858eb8e54e7a40a1ca1a6094f4628a4f80078ae201d82e85` |
| `knowledge/generated/m4/m4_metrics_registry.json` | `55dd0ac837c537384a383b74769863529cf8a6081a737c575c8ebc534f6791aa` |
| `services/m4_corpus_client.py` | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` |
| `services/m4_release.py` | `cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26` |
| `services/sql/m4_review_evidence_v2.sql` | `14e6446511885560a325ca040499efabd980cd31f42470f93edf9761002ba152` |
| `services/m4_doris_client.py` | `47a4fb1b3c312e7e360f35ac84d22c9a079023a9e9bfdbd1324df131e0af5bb3` |
| `services/sql_guard.py` | `69056fd58f8939d95e318e4a627cd4efa47aefc694dca222e26c968750f83799` |
| `services/sql/m4_order_scope.sql` | `e9134a789178db23941be49f2612ea7e65a5fcd302dbd59bb62a0dbcb0634cec` |
| `services/sql/m4_category_member.sql` | `0bf4ed25451ea5c4540395f1757b3195591fb8e9baa4227c217aedc29feffb4e` |
| `services/sql/m4_review_evidence.sql` | `3a6b9a892126e1ae0eb5308935f8162eb23c530411a450bd2d5d69160942c225` |
| `services/sql/m4_tables.sql` | `fbcafd97095848accb06afe87702ab62f3aef2465f3907134e47eccefe7e0ff0` |
| `scripts/data_collection/m4_corpus_common.py` | `3a8358a828db92ca33e49c75146f3a28e54df58c158d165dcea7b62d355cd3af` |
| `scripts/data_collection/m4_corpus_sample.py` | `3e97abab48ff95e08e5cdcb6bab97c103bc44c785b1265820205418da0a67bd7` |
| `scripts/data_collection/m4_corpus_load.py` | `463c39fe56ec2c27c5662f688551f43b56fae81273fcc6bfe271c976e7427e39` |
| `scripts/data_collection/m4_corpus_verify.py` | `dd91523ceaed8816d535f518ac75c0d29d3bc522b5405ffc08a7bce16d99605b` |
| `scripts/data_collection/m4_install_v2_view.py` | `487e6db97ed8a55a3f319f20d1bfc21d59b7b758cfa5e3af5e820f84618d0ec1` |
| `scripts/data_collection/m4_run_nb09_probe.py` | `bbd2ec3c00b77cd78d2a540b26ba4e90ed0c68fef2c9da29c444907399b429e1` |
| `tests/m4/test_corpus_selection.py` | `8ea741d16ed2688a9083edc9e89dc86366b039a4f1e5c81bbdc5f78c3aefe055` |
| `tests/m4/test_corpus_manifest.py` | `97b44750d48bea5cdfed03a686287a63bd5083ec3733afe432448977954dfacb` |
| `tests/m4/test_corpus_release.py` | `908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21` |
| `tests/m4/test_corpus_client.py` | `611b05e73887e5428ae056e09b00542e845192a9c5ade08c462759c3e4a6dcfd` |
| `config/metrics/commerce_metrics_m4_v1.json` | `0615401ab2a3714563c5ab1636f3e90ab56b91e5a1b8fbe706909322ea2ba4c8` |
| `config/metrics/commerce_metrics_v1.json` | `e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4` |
| `docs/implementation/runtime/M4-03_flash_review_dispatch.json` | `dceee4e91b326e19cbbdcbf88fa7f56b69b9c1a0aa6a7832f7ea09121164ad11` |
| `docs/implementation/runtime/M4-03_pro_dispatch.json` | `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430` |
| `docs/implementation/runtime/M4-03_pro_completion.json` | `18c5c3b0c53a56008aba65370279ee8febd3e4c5f9dad7084a7a15e5f2469742` |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| `docs/implementation/runtime/M4_post_recovery_verification.json` | `e997fe15456eb6569c41f359108cb9553693cca7d490d65622e556febbc36beb` |
| `docs/implementation/runtime/M4-01_llm_readonly_audit.json` | `563a7dee0bc7aaef48772541bdd1748c29e12805bf21e1bbe70f21b713fada9d` |
| `docs/implementation/runtime/M4_versioning_advisory.json` | `8ebcf2ea3bfea47a954f655a3c023962b6cafdb6b26ef4dba50bf892da7ddfaf` |
| `docs/implementation/runtime/M4_warehouse_field_exceptions.json` | `c6721b294a6679217f8b2e4e652f1e154f23ae0780fcd59be0bf18ce1bcb4cef` |
| `docs/implementation/reviews/M4-02_review.json` | `7744acc7bed3b1a101659a982a8490e68e30a4ec4b00fd1873c500c0733439ee` |
| `docs/implementation/reviews/M4-02_review.md` | `2a9a33b7951b6f022525c0f1e1ee524b9f43e4e74725cad77945026222df9ef3` |
| `docs/implementation/M4-02/m4_view_install.json` | `ddef65a3afc81cbd383bd17307596a1a08fbbe23db365eed4f910c8d045f1644` |
| `scripts/smoke/m4_install_views.py` | `38f81b021c96745b846a58628c2db4ef651d507a3f9c9779f37b52a11364f7d8` |
| `scripts/smoke/m4_oracle_crosscheck.py` | `a8704fc3ee31adf1cbdd58a32d66867fd5af3e0dbc027ce40250cd176a4dc3ee` |
| `etl/d06_transform_dq.py` | `12ac80ee5675a9f0ee129e3d16eaa3e6442cdda49333681f66a10a6cd1102c20` |
| `etl/d06_load_doris.py` | `ebecf682509083e43678a5aeacc837297dcf190e7f6420d2d018bcc119af9d79` |
| `etl/d06_release.py` | `a2d41b65b9e7efaf373fc4e9f19bbbed7b4f8cb6f52fe028178d1978d7e73add` |

## 审批者自有验证产物（verification_artifacts）

审批者自有隔离复算/探针输出（位于本机 Temp，非冻结交付件；机器记录以本 JSON 为准，Temp 目录可能被清理）。

| 路径 | sha256 |
|---|---|
| `Temp/review_M4-03_flash/out/independent_selection.json` | `f68bbe11e3a5fc74fe7165bf6316d09dbe6e0d2050634e300655a6dfb3796ad1` |
| `Temp/review_M4-03_flash/out/per_key_check.json` | `c1d6a7991ea29b03e1ad62c0da3ed0f7de8c95e11161edf748e7863f324a9b4d` |
| `Temp/review_M4-03_flash/out/app_verify.json` | `500d195ef11438e02e238fa9f696c69df84465ac5ae73c82d9d5ec58d6a39f32` |
| `Temp/review_M4-03_flash/out/admin_introspect.json` | `0f7ee558312f4cc6115fbcdf818d26d908cc4ca76de6d43de179890b8664e889` |
| `Temp/review_M4-03_flash/out/access_probe.json` | `a1fe8325695274ab96e2fe5bef2d4dafd1174a9727c0d98a373c0c2831298e87` |
| `Temp/review_M4-03_flash/out/release_matrix.json` | `dc0182d55183b172fdf6dc6bbbcaae1e6d555b94191a2cceb2ea171d767703f3` |
| `Temp/review_M4-03_flash/out/protection.json` | `23524730615f5a803ddd0f05c72607a1dc7197e105de270d1d3f07cd3f42b253` |
| `Temp/review_M4-03_flash/out/final_checks.json` | `5c2676ba91283efac1b57e801741cc47a3cb3da7c388f69135416467263c5f59` |
| `Temp/review_M4-03_flash/out/fingerprints.json` | `23fa7c7804f1338588aec669a5577de2286922301906024893fecf78eafecfd6` |

## MD/JSON 一致性

- 由同一 JSON 机械生成（数值/判定/指纹一致，无手工维护的重复字段）
- 权威：本 JSON 为唯一权威记录
- 本 MD 的全部判定、计数、指纹、发现条目均由上述 JSON 直接派生；如两者出现分歧，以 JSON 为准并以 JSON 的 sha256 为准。
