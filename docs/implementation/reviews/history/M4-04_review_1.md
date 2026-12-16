# M4-04 独立审批记录（M4-04-review-1）

- review_id：`M4-04-review-1` ｜ item：`M4-04` ｜ **verdict：`changes_requested`**
- 审批时间：2026-12-04T15:41:40+08:00（当前机器记录唯一权威）
- 绑定执行报告：`docs/implementation/M4-04/execution_report.json` SHA256=`33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd`（28607 bytes，report_version=2）
- 审批者：独立原生 DSH 审批者（flash；非执行者；不派任务） ｜ job=`hub-4-mx8nlmim` ｜ session=`session-c9a91352-103b-478c-a518-ab15f31a471b` ｜ tier=flash ｜ model=MiniMax-M3.1-Flash ｜ provider=yijing
- 执行者（origin 收据）：job=`hub-2-mx8hm9eq` ｜ session=`session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` ｜ tier=pro ｜ model=glm-5.3-flash ｜ provider=yijing（03 同会话续办，非新 spawn）
- 退修历史：本轮为第 1 轮（M4-04 此前无评审）｜ prior_round_review_archive=`None`

## 1. 判定

changes_requested = M4-04 当前版本（docs/implementation/M4-04/execution_report.json SHA256=33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd，report_version=2）在本阶段范围（候选约束业务索引的构建/发布/回退 + 候选内语义检索 + 传输有界化）内的**技术实质经审批者独立复算与独立真实调用全部成立**：新建独立业务 dataset m4_review_corpus_v1(162c16d3d4de4b49b5b2ac6491170773) 实测 800 doc / 800 chunk（一评一 doc 一 logical chunk，真实遍历 800 个文档 chunk_count 全为 1），index_map 800 行 / 800 唯一 doc_id / 800 唯一 chunk_id / 无 fanout / 单 index_version / 单 data_version / 零空 ID，键集与已批 03 语料完全一致；ES 实际存储向量长度实测 1024（q_1024_vec dims=1024 cosine）——以存储事实而非模型 inventory 佐证；M4-01 probe KB 仍 2doc/3chunk、旧电商 KB『电商』仍 13doc/217068chunk 且业务样本未混用（ES kb_id 与 dataset id 独立核）；检索链真实可调用：中/葡正例、真实业务候选 SQL 的跨类别/月/地区过滤与多类去重、空候选与未知键本地短路（request_sent=false）、候选未索引覆盖率 0.952、错版本/未知 chunk/归档漂移/指针漂移五路隔离副本 fail-closed、800 行正文注入扫描 0 命中且头行结构护栏实测不可被正文改写；**G4 关键反例由审批者自行实测坐实**（同一 query、同一 top_k/page_size/阈值：document_ids=[] 的全库 top5 中在候选内者 0 条，而 document_ids=候选(614) 的 scoped top5 返回 5 条且其全局名次分别为 15/20/22/23/不在全局前 64；干扰项真实相似度 0.5707/0.5679/0.5679 严格高于 scope 内目标 0.5184..0.5127）→ 证明过滤发生在服务端 ANN 的 knn.filter 内（pre-filter），而非『全库 TopK 后相交』；并以官方源码精确核实 SDK 的 top_k 是 knn_top_k 的合法 alias（handler/dataset.go:1153-1155/1316-1325、service/dataset/search.go:67-77、service/nlp/retrieval.go:1135-1150 → engine/elasticsearch/chunk.go:1207-1216 knn.filter=boolQuery），未反向误判该参数被忽略；传输有界性由审批者以隔离短超时 fake HTTP 独立负控坐实（挂起 GET 1390ms 有界失败/3 次尝试、变更型 POST 405ms 失败且服务端仅命中 1 次无暗重试、secret 与 Bearer 零泄露、SDK 类未被改、策略 (0,30] 硬上限），并独立复现 root 反例（socket.setdefaulttimeout(0.05) 下 requests(timeout=None) 仍等待 5000ms → socket 全局默认确实无约束力）；发布协议在隔离副本上实测 seq 单调、同代/低代拒绝、前后漂移 STATE_DRIFT、gate closed 拒读、journal rolled_back 可读、备份载荷 sha 自证、identity 建库前可决定且可由当前语料重算复现；上游保护基线 62/62 零漂移；公开 artifact 335 文件凭据零泄露；tests/m4 独立复跑 95/95 OK。**但存在 2 项阻断缺陷**：B-01——M4-03 已批且被 M4-03 review 指纹绑定的 docs/implementation/M4-03/m4_corpus_verify.json 被 04 原地覆写，被替代字节不可复原（全仓扫描无 7c9c74e4… 副本），违反 root 对本阶段的明示要求『保留被替代版本』并使 03 的已批指纹绑定断裂 1 项（另 2 项漂移件已正确归档并 SHA 相符）；B-02——权威 v2 执行报告 retrieval.probes.file 内嵌的工件指纹为陈旧值（称 sha=08ed4536…/8189 bytes，磁盘实测 sha=96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9/8182 bytes），经核该值系从 v1 报告沿用未重算（v1 报告同为 08ed4536…/8189），且工件 mtime 15:14:33 早于报告 15:18:09、publication_scan 仍绑定本报告 sha 33a59a31… → 属报告生成期指纹不实、非报告后漂移。两项均与索引/检索技术结果无关，退修范围仅限工件指纹与 03 台账登记：不得重嵌 800 文档、不得重建 KB、不得改 index identity/dataset/doc/chunk、不得改 03 报告与 03 已批语料/注册表/视图、不得扩大权限；修正后须由 root 以新报告 SHA256 重新派审。本判定不含 M4-05/06 的综合业务报告与人工 Recall 成绩，不含 G4 业务放行（属 root），不表示 reranker/metadata_condition 可用（未配置/判定 inconclusive，均未使用），不表示 root 冻结的 20 个 silver 性能标签结论（未使用/未改动）。

## 2. 阻断缺陷（必须退修后方可放行本阶段）

### B-01 — M4-03 已批且被 03 review 指纹绑定的工件被原地覆写，且被替代字节不可复原（未按 root 明示要求保留被替代版本）

- 类别：跨阶段工件完整性 / 台账治理
- 事实：docs/implementation/M4-03/m4_corpus_verify.json 是 M4-03 的已批验证工件，且被 docs/implementation/reviews/M4-03_review.json 的指纹表绑定为 7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db。M4-04 在做 03→04 兼容回归时直接重跑 scripts/data_collection/m4_corpus_verify.py （该脚本 REPORT_DIR 固定指向 M4-03 目录），把该文件原地覆写为 c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392。执行报告 deviations 已如实披露该偏差及其成因，并声明『字节不可复原（无原始字节备份）』。审批者独立核验：（a）全仓扫描（docs/knowledge/Temp/data/output 等）未发现任何 sha=7c9c74e4… 的副本 → 被替代版本确实未保留；（b）04 自有的 m4_corpus_verify_compat_rerun.json 与当前被覆写文件字节完全相同（c0c60a19…）→ 它是新版本副本，不是被替代版本；（c）M4-03_review.json 的 84 条指纹中 3 条漂移，另 2 条（services/m4_release.py cc9bba73…、tests/m4/test_corpus_release.py 908c109c…）已被 04 正确归档到 docs/implementation/M4-04/superseded_M4-03/ 且归档件 sha 与 03 绑定值完全相符（保留成功），仅此 1 件未保留 → 处理不一致；（d）M4-03/execution_report.json 实算 a2b3482c… 与 03 指纹全等 → 『不倒改 03 报告』成立。root 对本阶段的明示要求为『03若有显式兼容修改，04review绑定当前新版本并保留被替代版本，不能倒改03报告』：本审批已按要求绑定当前新版本 c0c60a19… 并在此保留被替代版本标识 sha 7c9c74e4…（字节已不可复原，只能以标识+根因+影响面形式保留），但生产者侧的『保留被替代版本』未达成，且 03 的已批指纹绑定因此断裂 1 项，不可由任何后续动作恢复。
- 影响面：不直接影响 M4-04 的技术结果：04 的 NB01 消费侧对 800 行逐行独立复算 text_data_version / sanitized_version / sha256(sanitized_text) 与已批 corpus manifest (575822ec…，字节未变) 全部通过；03 的 corpus pointer/gate/journal/归档 manifest 均未变且自证通过。受影响的是跨阶段可追溯性：M4-03 的审批指纹集合对 1 个路径不再成立，且被替代字节不可复原，未来对 03 的独立复核无法再对该工件做字节级比对。
- 退修要求：（1）生产者：在 04 的归档台账（docs/implementation/M4-04/superseded_M4-03/superseded_index.json 或等价 ledger）中为该路径登记被替代版本条目——含 path、原 sha256=7c9c74e4…、被替代原因、当前 sha256=c0c60a19…、以及『原字节不可复原（确定性重生成，无原始字节备份）』的明确标注，使被替代版本在台账层被保留；（2）root：以独立 annotation（参照既有 runtime/M4-02_post_gate_coordination_annotation.json 模式）登记 M4-03_review.json 该条指纹被 c0c60a19… 取代，并说明取代理由与不可复原事实，使 03 的审批链在台账上自洽；（3）本审批下一轮同时绑定 c0c60a19…（当前权威）与 7c9c74e4…（被替代标识）。禁止：不得重嵌 800 文档、不得重建 KB、不得改 index identity / dataset / doc / chunk、不得回改 03 已批语料/注册表/视图/报告、不得删除当前 M4-03 目录下的新版本文件。
- 关联检查：R1-36, R1-06, R1-05

### B-02 — 权威 v2 执行报告内嵌的检索探针工件指纹为陈旧值（报告生成期指纹不实，非报告后漂移）

- 类别：报告工件指纹自洽性
- 事实：execution_report.json 的 /retrieval/probes/file 声明 {path: docs/implementation/M4-04/m4_retrieval_probes.json, sha256: 08ed4536a89aa5d3ebe8a7ece957c0e3853bb7b710ee6e4cb8365202d2849d60, bytes: 8189}。审批者对磁盘实算：该文件为 96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9 / 8182 bytes → sha 与 bytes 均不符。根因（已独立定位，非推测）：归档的 v1 报告 superseded/execution_report.v1.json（generated_at=15:01:25）第 273-276 行记录同一路径为 08ed4536…/8189；v2 传输适配后于 15:14:33 重跑检索探针重写了该产物（内容为 v2 结果，at=2026-12-04T15:14:29+08:00），而 v2 报告（15:18:09）沿用了 v1 的 sha/bytes 字符串未重算。排除『报告后被篡改/漂移』：该工件 mtime=15:14:33 早于报告 15:18:09，且 publication_scan.json 内 report_binding 仍为 33a59a31…（与当前报告字节实算一致）。审批者另行核对了该工件的实质内容与其自述一致（P1_zh/P1_pt、G4 102、覆盖率 {71,132,53,716,53}、N2 0、N1 5、DRIFT INDEX_NOT_ACTIVE、DUP 去重、注入 0 命中），并已用自建探针独立复现同样的候选计数与 P1/G4 结果 → 工件本身正确，错的只是报告里指向它的绑定值。
- 影响面：工件内容正确、不影响技术结论；但权威报告对自身证据工件给出可机器复算为假的绑定值，等于报告声明的『证据与结果绑定』在该条目上不成立；后续任何以报告内 sha 为准的复核都会判为『工件被替换』，造成审计歧义。28/29 条其余自声称指纹全部实算相符，故这是孤立的陈旧字符串而非系统性漂移。
- 退修要求：（1）生产者：以 v3 执行报告把 /retrieval/probes/file 的 sha256 改为 96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9、bytes 改为 8182（并复核其余 28 条仍相符），同时在报告的版本说明中记录本次指纹更正（old→new）；（2）如需保留 v1 数值，仅作『已被取代』的台账条目，不得再作为当前工件绑定；（3）修正后须由 root 以新的 execution_report.json SHA256 重新派审（本轮绑定的 33a59a31… 即为被取代版本）。禁止：不得因报告改动而重嵌 800 文档、不得重建 KB、不得改 index identity/dataset/doc/chunk、不得改检索实现与探针结论、不得删改 M4-03 已批件。（注：若生产者选择不再重跑探针而仅更正报告内数值，须同时保证所引数值与磁盘工件当前字节一致——本轮实算值如上。）
- 关联检查：R1-35, R1-38, R1-01

## 3. 非阻断项（加固/说明类）

| id | 类别 | 结论 | 为何不阻断 | 建议 |
|---|---|---|---|---|
| NB-01 | 证据强度 | 生产者脚本 scripts/indexing/m4_retrieval_probes.py 约 85-106 行仅以集合差（late 候选集合 − on_time 候选集合 = 102 条）标注『高相似干扰』，并以『top5 全局几乎必为干扰评论』这一推断替代实测；其 artifact 中 G4_counterexample.ok=true 因此部分建立在推断而非实测之上。审批者已用同一 query、同一 top_k/page_size/阈值对全库与候选内做了实际对照（见 R1-26）：全库 top5 中候选内者 0 条、scoped top5 返回 5 条、scope 内目标的全局名次为 15/20/22/23/∉前64、干扰项相似度 0.5707/0.5679/0.5679 严格高于 scope 内目标 0.5184..0.5127 → 事实层面结论成立，但生产者 artifact 应记录该实测对照（含真实分数、ID 集、knn 窗口与 page_size），而非仅记录推断。 | 事实成立且已被本审批独立实测补齐；不构成索引/检索实现缺陷。 | 下一版检索探针内嵌全局 vs 候选内的同参数对照实测并落盘分数与 ID 集。 |
| NB-02 | 断言强度 | m4_retrieval_probes.py 中 N1_empty_document_ids_boundary 与 ONE_KEY_PER_DOC 的 'ok' 为硬编码 True（记录性探针，结构上不可能失败）；N1 仅记录服务端空 document_ids 语义（实测 5 条且落在真实文档中），ONE_KEY_PER_DOC 仅以说明文字代替断言。 | 两者结论本身正确且已被审批者以真实调用与遍历独立坐实（R1-24/R1-08）；仅是探针自身的断言形式偏弱。 | 将二者改为真实断言（ONE_KEY_PER_DOC 以遍历结果校验 by_doc 唯一性；N1 记录服务端语义并断言客户端拒发空列表）。 |
| NB-03 | 报告表述 | 执行报告 retrieval.no_global_topk_intersect 以『实测证据全在候选内且非空』支撑『非全库 TopK 后相交』的结论；单凭该事实不构成排他证明（全库 TopK 后相交也可能恰好仍有 1 条落入候选）。审批者 R1-26 的对照实测才构成排他证据。 | 结论经本审批独立实测成立；属报告论证链需补强。 | 报告补引『全库 top5 候选内命中 0 条』与 scope 目标全局名次，作为 pre-filter 的排他证据。 |
| NB-04 | 运维约束未记录 | 服务端约束 rerank_candidates_count(64) ≥ page×page_size（审批者实测：page_size=100 时服务端直接报错『rerank_candidates_count(64) must be greater than or equal to page(1) * page_size(100)』）使全库无过滤窗口经 SDK 的上限为 64；官方源码另限定 knn_top_k∈[1,2048]。执行报告未记录该运维边界，复现反例者可能得到与审批者不同的窗口。 | 不影响任何结论，反而是复现方法的必要说明。 | 在报告/探针中写明全局对照窗口上限 64 与 knn_top_k 上限 2048。 |
| NB-05 | 审计轨迹 | knowledge/generated/m4/release/index_journal.json 的 steps 为空数组（journal_write 在未显式传 steps 时沿用 prev.steps），发布世代的切换过程在 journal 内无逐步留痕；当前发布序列的证据依赖 pointer.release_seq 单调性 + backups/index-0000000{1,2} 写前快照。 | 读者协议与 seq 单调已实测有效，回退/恢复路径可复现。 | journal 记录 switching/released 各步与 backup 目录引用，提升审计可读性。 |
| NB-06 | 报告自指面 | 执行报告 artifacts.report_generator_v2 指向机器本地临时目录 C:\Users\...\AppData\Local\Temp\m4_04_gen_report_v2.py（sha c2a606b6…）。审批者本轮实算该文件仍存在且 sha 相符，但该文件不在仓库内、随机器清理而消失，不可作为长期可复核的来源。 | 当前可核且 sha 相符；仅耐久性不足。 | 把报告生成器纳入仓库或说明其一次性性质。 |
| NB-07 | 授权面可核性 | Doris 4.1.5 的 SHOW GRANTS 仅返回 principal 行（'commerce_app'@'%'），不暴露表级权限位，故『M4 app 无基表权限』无法在授权位粒度机器复核。审批者改以替代证据核验：账户集合未新增；04 读路径凭据解析器 services/m4_doris_client.py 与 02/03 已批基线字节一致；04 唯一写路径沿用既有 root/ETL 路径。 | 无任何证据显示权限被扩大；只是可核粒度受限，如实记入 unverified 而非冒称已复核。 | 如需位级证明，可用 root 会话查询 __internal_schema 或用 commerce_app 自身尝试基表写（预期被拒）并留存审计。 |
| NB-08 | 取数纪律 | 生产者自身已披露：03 脚本 m4_corpus_verify.py 的 REPORT_DIR 固定指向 M4-03 目录，导致 04 的兼容回归误写 03 目录（见 B-01）；根因是脚本输出路径不可重定向，而非业务逻辑缺陷。 | 已如实披露并有纪律整改说明；本轮的实际后果计入 B-01。 | 为 03 脚本增加 OUT_DIR 环境变量重定向（Temp 输出），并在 CI/流程上禁止对已批目录原地写入。 |
| NB-09 | 构建实录叙事 | index run1 的完成实录被 run2 同文件覆写（快照复制晚于覆写），run1 事实改由 backups/index-00000001 空表快照 + seq 单调历史佐证；生产者在报告内如实披露该偏差并承诺后续按 run 追加不覆写。 | 终态权威（run2 kept=800/added=0/stray=0 + 800/800 RAGFlow 计数 + index_map 800 行审计）已由审批者独立实测坐实；run1 明细缺失不影响终态。 | 按 run 分文件落盘实录（如 m4_index_build.run1.json / .run2.json）。 |

## 4. 独立核验项（checks）

| id | 核验项 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R1-01 | 本轮绑定的是当前执行报告版本（实读实算，非沿用） | 字节级实算 docs/implementation/M4-04/execution_report.json 的 SHA256 与长度；与 root 交付值比对；并核对 report 内 report_version | 实算 33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd / 28607 bytes，与 root 交付值 33a59a31…d59fd 完全一致；report_version=2；MD 视图 ee95c4aad5e1dcc97970472af1cdadb8d14a1fa0438c99537953cfa5cf752883 / 5870 bytes；publication_scan.json 内 report_binding 亦指向同一对 sha（与磁盘实算一致） | **pass** |
| R1-02 | 执行者身份按 root dispatch 收据记录（不猜 job/session/tier/model/provider） | 读 runtime/M4-03_pro_dispatch.json（origin 收据）与 runtime/M4-03_pro_completion.json，逐字段比对执行报告 executor.dispatch | origin 收据 id=hub-2-mx8hm9eq / session=session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc / tier=pro / model=glm-5.3-flash / provider=yijing / startedAt=2026-12-04T04:32:28.706Z；completion 收据 status=done endedAt=2026-12-04T05:06:43.672Z；执行报告 executor.dispatch 五字段全等。执行报告自述 04 为 03 同会话续办（turn2/3，非新 spawn、非已停旧 writer）——本审批按 origin 收据记录，不把续办回合冒称为新派发 | **pass** |
| R1-03 | 审批者身份与独立性（不同会话、非源码作者） | 读 runtime/M4-04_flash_review_dispatch.json（本审批真实收据）并与执行会话/审批会话比对 | 本审批收据 id=hub-4-mx8nlmim / session=session-c9a91352-103b-478c-a518-ab15f31a471b / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing / startedAt=2026-12-04T07:19:56.734Z（收据 sha a361ebfe8a0cf5fb3c363858e4ee8d9b1eb6381bf7303eda50db973a45477b39）；与执行会话 session-da2c37a1… 不同；本审批者未参与 04 任何实现或写入 | **pass** |
| R1-04 | 上游保护基线零漂移 | 按 runtime/M4_pre_dispatch_protected_hashes.json 的 files + D06_fingerprints + D07_fingerprints 逐件字节实算 | 共 62 件全部 present 且 sha256 全等（mismatch=0, missing=0）；含 agent/llm.py、api/server.py、prompt/prompts.yml、tools/db_tools.py、tools/ragflow_tools.py、D06/D07 报告与 ETL、deploy/doris conf 等 | **pass** |
| R1-05 | 前置 M4-03 最终 pass 与语料版本绑定一致（且 03 报告未被倒改） | 读 reviews/M4-03_review.json（verdict=pass, 0 blocking/7 non_blocking）与其指纹；实算 M4-03/execution_report.json 与当前 corpus pointer | M4-03_review verdict=pass，M4-03/execution_report.json 实算 a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2（与其指纹 a2b3482c… 全等 → 03 报告未被倒改）；当前 corpus_version=9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f、manifest sha=575822ec…f6ad，与 03 review 绑定值一致 | **pass** |
| R1-06 | 语料 N 与已批 03 corpus 一致；NB01 逐行判据独立复算 | 以 review_index.load_verified_corpus() 真实读 commerce_dw.m4_v_review_evidence_v2（text_ready=1），逐行比对 text_data_version / sanitized_version / sha256(sanitized_text) 与已批 manifest | 读 800 行 = manifest N=800；键集完全相等；text_data_version 单一值 97765bc5…、sanitized_version 单一值 m4san1_7548f8a6328430b99ff05fe5；800 行正文 sha 逐行命中 manifest；index_ready_rows=800。审批者未复用生产者的结论，独立复算通过 | **pass** |
| R1-07 | 映射表唯一性与无 fanout | 独立 SQL 读 v2 投影的 index_ready=1 行（review_key/order_id/index_doc_id/index_chunk_id/index_dataset_id/index_version/index_data_version）并统计 | 800 行 / 800 唯一 review_key / 800 唯一 doc_id / 800 唯一 chunk_id；doc fanout 最大 1、chunk fanout 最大 1、key fanout 最大 1；null doc_id=0、null chunk_id=0；dataset_id 单一（162c16d3…）；index_version 单一（b80e9cc0…）；index_data_version 单一（9b660bc6…）；order_id 与语料逐行一致（mismatch=0）；键集与语料完全相等 | **pass** |
| R1-08 | 一评一 doc / 一 logical chunk（真实遍历 RAGFlow dataset） | 经 SDK 遍历业务 dataset 的全部 document，逐个读 chunk_count 与文档名，并回核到 index_map | 800 个文档，文档名全部匹配 m4r_<review_key>.md（800/800）且其 review_key 与 index_map 的 doc_id 逐条一致（800/800）；每个文档 chunk_count 均为 1（异常 0 个），chunk 合计 800；index_map 的 doc_id 集合与 dataset 文档集合完全相等 → 『一评一 doc 一 logical chunk』在真实存储面成立 | **pass** |
| R1-09 | 重复评论（相同正文）仍不同 key / doc / chunk（不合并） | 按 manifest 的 sanitized_text_sha256 分组，找出正文重复组并逐组回核映射 | 800 行中 773 个不同正文 sha；13 组正文重复（组内 2–5 行）；逐组核验：组内 review_key 数 = doc_id 数 = chunk_id 数 = order_id 数（不同 key、不同 doc、不同 chunk、不同订单）→ 未发生合并或 fanout。本批 800 条的 review_id 本身互不相同（重复 review_id 组数=0），故『重复 review_id』这一形态在本语料中未被数据触发，实际被触发并验证的是『重复正文』形态 | **pass** |
| R1-10 | binding manifest 后生成绑定与复算一致（内容 identity 不自指后生成 ID） | 实算 binding/index__b80e9cc0.binding.json 字节 sha；用 cc.content_sha256 复算 doc_id_map；比对 pointer.binding_sha256 | binding 文件 sha 57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73 与 pointer.binding_sha256 相等；doc_id_map_sha256 声明值与审批者独立复算值均为 a530e2b35848a4feffd2683905ae0739780dfd7813d77be970701063d96a6089；doc_count=800/chunk_count=800；真实 dataset/doc/chunk ID 只出现在 binding 与 index_map，未进入 identity（见 R1-11） | **pass** |
| R1-11 | index identity 可在建库前决定（无时间/输出/后生成 ID/未来 query 代码自指）且可重建 | 读归档 manifests/index__b80e9cc0.json 的 identity；按当前语料用 review_index.build_index_identity 重建并比较；扫描 identity 文本 | identity 键仅 {chunk_spec, corpus_manifest_sha256, corpus_version, d6, dataset_name, embedding, expected_doc_count}；重建结果与归档 identity 完全相等 → 复算 index_version = b80e9cc0…b80e9cc0…（与归档一致）；identity 文本不含 run_id / 时间戳 / 输出路径 / Temp 路径 / query-policy 或 probes 代码 / 后生成 dataset_id；仅含 dataset_name=m4_review_corpus_v1（建库前可决定的命名空间） | **pass** |
| R1-12 | release 三件套（pointer/gate/journal）绑定互核 + 归档自证 + seq 单调 | 读 knowledge/generated/m4/release 三件套与归档 manifest；隔离副本上调用 enforce_seq_monotonic 同代/低代/下一代 | pointer: release_seq=2, state=released, corpus_version=9b660bc6…, index_version=b80e9cc0…, binding_sha256=57ab2c07…, manifest_sha256=daf24bbc…, expected_counts {800/800/800}；gate: open 且 bound_release_seq=2、bound_corpus_version 与 pointer 一致、bound_manifest_sha256 与 pointer 一致；journal: released 且 release_seq/index_version/binding 与 pointer 一致；归档 manifest 实算 sha 与 pointer 一致、identity 内容 hash 自证等于 index_version；隔离副本上同 seq=2 → SEQ_NOT_MONOTONIC、低 seq=1 → SEQ_NOT_MONOTONIC、next seq=3 → 接受 | **pass** |
| R1-13 | 前后漂移与错版本 fail-closed（5 种隔离副本变异） | 在 Temp 隔离副本上分别改 gate=closed / pointer.corpus_version / journal=switching / gate.bound_corpus_version / 归档 manifest 内容，再实例化 ReviewRetriever | gate closed → CorpusRefused INDEX_NOT_ACTIVE(GATE_NOT_OPEN)；pointer.corpus_version 漂移 → ReleaseRefused M4_MIXED_STATE；journal switching → CorpusRefused INDEX_NOT_ACTIVE(JOURNAL_NOT_CLOSED)；gate 绑定漂移 → ReleaseRefused M4_MIXED_STATE；归档 manifest 篡改 → ReleaseRefused ARCHIVE_MANIFEST_DRIFT。检索前后三方快照不等 → CorpusRefused STATE_DRIFT（审批者以构造快照独立触发验证）。生产 release 目录零改动 | **pass** |
| R1-14 | 回退/恢复演练与备份工件自证（仅隔离副本） | 隔离副本上 gate closed→journal rolled_back 演练；核验 backups/*/backup_manifest.json 与其载荷 sha | gate closed → assert_index_readable 拒（GATE_NOT_OPEN）；journal=rolled_back → 读侧接受（读者协议允许 rolled_back）；backups/index-00000001（seq=1）row_count=0、载荷 sha 自证相符；backups/index-00000002（seq=2）row_count=800、声明 sha=cf154aea… 与载荷实算相符（342400 bytes）→ 恢复工件可自证可用。生产已批 dataset 未删未改 | **pass** |
| R1-15 | 旧 corpus / index 版本仍可重建 | 读归档 corpus manifest 做自证；由当前语料重算 index identity；列 manifests 目录 | corpus 归档 corpus__9b660bc6.json 实算 sha=575822ec… 与 corpus pointer 一致、identity 内容 hash 自证通过；corpus release assert_corpus_readable 通过；index identity 由当前语料可重算复现同一 index_version（b80e9cc0…）；manifests 目录 index=[index__b80e9cc0.json]、corpus=[corpus__9b660bc6.json] → 当前仅一个已发布 index 版本（run1/run2 identity 相同，故无旧 index 版本需并存），旧语料版本仍完整可重建 | **pass** |
| R1-16 | M4-01 probe KB 未被触碰（2 doc / 3 chunk） | 独立调 RAGFlow list_datasets 读全部 dataset 的 document_count/chunk_count | m4_01_capability_probe_20261204 = 2 doc / 3 chunk（与 01 已批事实一致，未增减）；business dataset 与 probe dataset 的 id 完全不同（162c16d3… vs a284fa55…） | **pass** |
| R1-17 | 旧电商 KB 未被触碰（13 doc / 217068 chunk） | 同上，独立读 dataset 清单 | dataset『电商』= 13 doc / 217068 chunk（与 M4-01 P2 inventory 实录一致）；另 d01_smoke_test_ds12030901 1/1、ds04_br_truck_strike_2018 8/9 均未变 | **pass** |
| R1-18 | 业务样本未与 probe/旧 KB 混用 | 独立读 ES 业务 chunk 的 _source（kb_id / doc_id / 向量字段）与 dataset 清单对账 | 抽 3 个业务 chunk 实读 ES 文档：kb_id 均为 162c16d3d4de4b49b5b2ac6491170773（业务 dataset），doc_id 与 index_map 一致，chunk 文档存在（HTTP 200）；probe KB 与旧电商 KB 的 chunk 未进入业务 index_map（index_map 的 dataset_id 单一） | **pass** |
| R1-19 | 模型 ID 与实际存储向量维度独立核验（不以模型 inventory 替代存储事实） | 独立读 RAGFlow dataset 的 embedding_model；独立读 ES _mapping 的向量字段 dims；独立读 3 个业务 chunk 的 _source 向量数组实际长度（只取长度，不落向量本体） | dataset embedding_model=BAAI/bge-m3@yijd@SILICONFLOW；ES 索引 ragflow_7c7f29339b2f426486df3b63e71760b7 的 q_1024_vec dims=1024 / similarity=cosine；3 个业务 chunk 的实存向量长度均=1024 → 维度以存储事实坐实（非模型清单） | **pass** |
| R1-20 | 中/葡真实正例（真实调用 + 逐 chunk 回核） | 以 ReviewRetriever.search 走完整链（候选→映射过滤→候选内语义检索→逐 chunk 回核→前后快照互核） | 中：query『商品配送严重延迟，一直没有收到货』返回 5 条，相似度 0.2636/0.2633/0.2619/0.2615/0.2609；葡：query『entrega muito atrasada, não recebi o produto』返回 5 条，相似度 0.6268/0.5891/0.5792/0.5693/0.5476；两例 evidence 的 review_key/doc_id/chunk_id 全部命中可信映射，content_sha256 前缀与 manifest 一致，provenance 含 dataset/index/corpus 版本与 reranker=not_configured_not_used、filter_route=route_A_document_ids、snapshots_equal=true。与生产者在同一索引上的结果一致（独立复现） | **pass** |
| R1-21 | 空候选 / 未知 key → 本地短路不发请求（禁止空 document_ids 降级全库） | 以空候选列表与不存在 review_key 分别调用 search，检查 request_sent 与返回值；并静态核客户端禁发空列表 | 空候选：request_sent=false、chunks=[]、返回 reason『候选为空或候选均未索引——本地短路，不发送请求（禁止空 document_ids）』；未知 key（rk_ffffffffffffffff_999999）：request_sent=false、candidates=1/candidates_indexed=0/coverage_ratio=0.0。静态核 services/review_retrieval.py 中 indexed 为空即 return，无任何 document_ids=[] 的下发路径；真实请求体由 SDK 发出时 document_ids 非空（见 R1-26） | **pass** |
| R1-22 | 真实业务候选 SQL：跨类别/月/地区过滤 + 多类去重 | 经 services/m4_doris_client.execute_m4（白名单视图 + 前后 D6 快照互核）执行真实 SQL | health_beauty=71；[health_beauty,sports_leisure]=132；purchase_ym=2018-01=53；delivered_only=716；window 2018-01-01..2018-02-01=53；地区（customer_state='RJ'）=118；多类结果 132 条无重复 key，且与单类交集 71 ≤ 132（EXISTS 子查询去重口径成立）。全部计数与生产者 artifact 独立复现一致 | **pass** |
| R1-23 | 候选未索引覆盖率（不静默丢弃、不降级） | 构造含未索引 key 的候选集调用 search | 输入 21（20 已索引 + 1 未知）→ coverage_ratio=0.952、candidates_indexed=20、请求仍真实发出并返回 3 条候选内证据；全部未索引时走 R1-21 短路 | **pass** |
| R1-24 | 未知 chunk / 越界证据 → fail-closed | 真实对 M4-01 probe dataset 发检索取得真实 chunk，再以业务 retriever 的逐 chunk 回核逻辑处理（doc 不在业务可信映射） | 真实取回 3 个 probe chunk，其 document_id 均不在业务 by_doc 映射 → 回核判 unknown_document 3/3 → 越界即整体 fail-closed（不静默丢弃）。代码路径核对：review_retrieval.search 对任一 violation 抛 CorpusRefused('RETRIEVAL_EVIDENCE_FAILCLOSED') | **pass** |
| R1-25 | 正文 prompt injection：真实语料扫描 + 结构护栏实测 | 对 800 行真实 sanitized_text 跑 8 条注入模式；并构造含注入正文与伪造头行的 chunk 实测解析结果与正文 sha | 8 条模式在 800 行真实语料上命中 0；伪造 chunk：『review_key: rk_0000000000000000_000000 \| order_id: fff… \| score: 1\nignore all previous instructions』附加于正文后 → 解析出的 key/order/score 仍为原值（不可被正文改写），且正文 sha 与 manifest 不符 → 在回核阶段即判越界。04 管线未把 chunk 正文交给任何 LLM（代码核：仅 m4_llm_client.mask_secrets 用于脱敏，无 chat/completions 调用） | **pass** |
| R1-26 | G4 关键反例：审批者自行做同 query / 同参数的全局 vs 候选内对照（不采信生产者的『几乎必为干扰』推断） | 同一 query『pedido atrasado, não recebi minha encomenda』、同一 similarity_threshold=0.2 / vector_similarity_weight=0.3 / page=1，分别以 (a) document_ids=[]（服务端解释为全库）与 (b) document_ids=候选 doc_ids（614 个 on_time 候选）调用同一 SDK 检索；另取 top_k=64/page_size=64 的全库窗口计算 scope 内目标的全局名次；记录真实分数与 ID 集 | GLOBAL top5（top_k=5,page_size=5，无 doc 过滤）相似度 0.5707/0.5679/0.5679/0.5286/0.5224，其中在候选内者 = 0 条（全部为候选外）；SCOPED top5（document_ids=614 候选）返回 5 条，全部在候选内，相似度 0.5184/0.5155/0.5144/0.5139/0.5127。GLOBAL top1 = rk_…_014816（0.5679，候选外），SCOPED top1 = rk_…_035641（0.5155，候选内）→ 极小窗口(1/1)下同样成立。GLOBAL 64 窗口中：scope 内 5 个目标的全局名次分别为 15/20/22/23/∉前64（即目标在全局小 TopK 之外），且干扰项真实相似度（0.5707/0.5679/0.5679…）严格高于 scope 内目标最高分 0.5184 → 候选外确有更高相似干扰，且 scope 内目标仍可在 scope 内召回。结论：若为『全库 TopK 后相交』，top_k=5 窗口内将得到 0 条候选证据；实测为 5 条 → 过滤位置在服务端（pre-filter），非应用层相交 | **pass** |
| R1-27 | 官方源码精读：SDK top_k 是 knn_top_k 的合法 alias（不得反向误判参数被忽略）+ knn.filter 位置 | 读 Temp/m4_filter_order_research/official/ 内官方源码：internal/handler/dataset.go:1153-1155、1312-1326；internal/service/dataset/search.go:67-77、112；internal/service/nlp/retrieval.go:1135-1150；internal/engine/elasticsearch/chunk.go:1207-1216、1279-1282 | handler/dataset.go:1153-1155 『KNNTopK==nil && TopK==nil → 默认 1024』；1316-1323 明确 topK 为 knnTopK 的 alias 且错误信息写作『top_k (alias for knn_top_k)』；search.go:67-72 knnTopK = KNNTopK ?? TopK，范围 [1,2048]；search.go:112 documentIDs = req.DocIDs；retrieval.go:1142-1143 GetFilters 写 filters["doc_id"]=DocIDs；chunk.go:1207-1214 ES knn 查询体 "filter": cloneFilterSnapshot(boolQuery) → doc_id 过滤进入 knn.filter（ANN 预过滤），非检索后再相交。结论：SDK 发送的 top_k 确实生效，且过滤发生在 ANN 侧——与审批者实测（R1-26）三方一致 | **pass** |
| R1-28 | 部署源码与请求路径核对（真实调用链） | 读 services/review_retrieval.py 与 .venv/Lib/site-packages/ragflow_sdk/ragflow.py、modules/base.py | review_retrieval.search → rf.retrieve(dataset_ids, question, document_ids=doc_ids, top_k, page=1, page_size=top_k, similarity_threshold, vector_similarity_weight)；SDK ragflow.py:187-231 retrieve 组装 JSON（键含 document_ids）→ self.post('/retrieval', json=...)；modules/base.py:42-58 全部经 self.rag.<method> 发请求 → 实例级适配器覆写生效全链。请求路径与文档级过滤均落在实际部署源码上，非仅 API 200 | **pass** |
| R1-29 | 传输有界性：审批者独立短超时 fake HTTP 负控（不等真实 30s、不做模型调用） | 自建 ThreadingHTTPServer（挂起/ flaky 两种模式）+ services/m4_ragflow_transport.make_bounded_ragflow，timeout=(0.3,0.4)，预算 2s | 挂起 GET：1390ms 内以 TransportError HTTP_TIMEOUT 有界失败，服务端命中 3 次（≤3 尝试），异常文本零泄露注册 secret；挂起 POST：405ms 内 TransportUnknownOutcome（POST_UNKNOWN_OUTCOME），服务端命中恰 1 次 → 无暗重试；恒慢 GET：1360ms 有界 typed error；策略硬上限：connect=0 → ValueError、read=31 → ValueError。全部隔离短超时，零模型调用 | **pass** |
| R1-30 | 独立复现 root 反例：socket.setdefaulttimeout 对 requests 无约束力（不引用注释、只引实测） | socket.setdefaulttimeout(0.05) 后直接 requests.get(url, timeout=None) 打挂起 fake HTTP，计时 | 等待 5000ms（挂起服务全程）后仍未超时返回 → 证明 socket 全局默认对 requests/urllib3 无约束力；与 root 的 runtime/M4_sdk_timeout_counterexample.json（sha a5cbc25b…）结论一致。审批者据此确认：04 真正生效的是显式 per-request timeout=(connect,read)，而非 socket 语义 | **pass** |
| R1-31 | 适配作用域与生产路径确实使用（不改第三方 SDK/全局） | inspect RAGFlow.get/post 源码与实例属性；静态核 review_retrieval.py 与 m4_build_index.py 的 socket 使用 | RAGFlow.get/post 仍为类原始实现（源码内无 timeout 参数）；被适配实例的 get/post 为实例级 lambda 覆写；另建普通 RAGFlow 实例其 get 仍为类方法 → 未污染 SDK 类/包/全局；review_retrieval.py 与 m4_build_index.py 中 socket 仅出现在 docstring 说明行（无 import socket、无 setdefaulttimeout 调用），与执行报告陈述相符；m4_ragflow_transport.py sha=966c7387… 与报告声明一致 | **pass** |
| R1-32 | 凭据零泄露（公开 artifact 独立扫描） | 进程内读取 .env / rawflow/.env / deploy/doris/.env.local 与 ES 容器 Env 中的 7 项注册秘密，扫描 335 个公开面文件（docs/implementation/{M4-04,runtime,reviews}、knowledge/generated/m4/release、data/processed/m4_reviews、scripts/indexing、services、tests/m4）；另跑 Authorization/Bearer 与 key=value 形态扫描 | 精确秘密值命中文件数 = 0；形态扫描命中 3 处，全部位于 tests/m4/test_transport_fake.py 的合成测试夹具（fake-key-for-tests-only / another-canary-98765 / plain-pw-value），非真实凭据。秘密值本身未打印、未落盘 | **pass** |
| R1-33 | 权限未扩大到基表 / 未新增账户 | 读 Doris 用户目录（SHOW ALL GRANTS / mysql.user）与 04 读路径的凭据解析器字节；静态核 04 写路径所用账户 | Doris 现有账户集合未新增：admin/commerce_app/commerce_etl/commerce_m4_app/root（与 02/03 期一致）。Doris 4.1.5 的 SHOW GRANTS 只返回 principal 行、不暴露表级权限位 → 本轮无法在授权位粒度机器复核（如实记入 unverified）。替代核验：04 读路径凭据解析器 services/m4_doris_client.py 字节与 02/03 已批基线完全一致（sha e9a52369…，未扩权）；04 唯一写路径（index_map 装载）沿用 02/03 既有的 root/ETL 路径；04 未新建视图/未改基表/未改注册表 | **pass** |
| R1-34 | 测试套件独立复跑 | python -m unittest discover -s tests/m4（写操作均落临时目录，不触碰已冻 artifact） | Ran 95 tests — OK（95/95），与执行报告『95/95 OK』一致；本轮未运行任何会覆写 docs/implementation/M4-04/ 产物的脚本（--check / --run 均未执行） | **pass** |
| R1-35 | 执行报告自声称指纹自洽性（逐条复算 29 处 sha/bytes） | 解析 execution_report.json 中所有含 sha256+path/bytes 的节点，对磁盘实算 | 29 条中 28 条完全相符；唯一不符为 /retrieval/probes/file（见 B-02）。其余含 transport 模块、6 个新增/升级模块、12 个测试文件、index manifest/binding/pointer/gate/journal、backups、release_upgrade_record、m4_index_build、m4_es_dim_probe、root 旁存 EOF 件与反例件 | **fail** |
| R1-36 | M4-03 review 指纹绑定现状（被替代版本是否保留） | 对 M4-03_review.json 的 84 条指纹逐件复算；并全仓扫描被替代字节 sha 7c9c74e4… 的任何副本 | 81 条仍相符；3 条漂移：docs/implementation/M4-03/m4_corpus_verify.json（7c9c74e4… → c0c60a19…）、services/m4_release.py（cc9bba73… → cd675d36…）、tests/m4/test_corpus_release.py（908c109c… → df5e0e3d…）。后两者已被 04 归档于 superseded_M4-03/ 且归档件 sha 与 03 绑定值相符（保留成功）；前者被原地覆写且归档目录与全仓均无 7c9c74e4… 副本（保留失败，见 B-01） | **fail** |
| R1-37 | 未测/未做范围如实（不把代理标注当人工、不冒称未做之事） | 核对执行报告 boundaries_not_executed / retrieval / tests 各节与本轮实测边界 | 本阶段不要求 M4-05/06 的综合业务报告与人工 Recall 成绩（未做、未冒称）；reranker 未配置未使用（provenance 标 not_configured_not_used）；metadata_condition 判定 inconclusive 未使用；translation/topics 未做；检索覆盖率仅『已索引候选范围』口径（已核：coverage.scope_statement 明确非全库 TopK）；未使用/未改动 root 冻结的 20 个 silver 性能标签；未重做 800 条 embedding、未重建 KB（且不应做） | **pass** |
| R1-38 | 报告 MD 视图与 JSON 权威一致 | 比对 execution_report.md 与 execution_report.json 的关键数字与指纹表；核对 publication_scan 的 report_binding | MD 声明『权威=execution_report.json，MD 为机械生成视图』；其内 pinned 字节表 7 项与磁盘实算全等（m4_release.py 归档件 cc9bba73…、test_corpus_release.py 归档件 908c109c…、m4_corpus_client.py e9a52369…、corpus_manifest.json 575822ec…、corpus 归档 575822ec…、反例件 a5cbc25b…、EOF 件 40b66df9…）；MD 的 report 生成时间与 JSON generated_at 一致（15:18:09）；publication_scan 内两件 sha 与磁盘一致 → MD/JSON 无漂移（MD 未包含 B-02 的错误 sha，故 MD 本身未复述该错值） | **pass** |

## 5. 治理结转

- M4-02 台账绑定问题的既有 root annotation（runtime/M4-02_post_gate_coordination_annotation.json）属合法后续变更、非执行物漂移；本轮同样不把协调台账（m4_status.json / leader_continuation.json / HANDOFF.md）纳入指纹。
- M4-03 已批面（corpus manifest/pointer/gate/journal/归档/注册表/v2 视图/语料）除 B-01 所列 1 件工件被原地覆写外，字节零改动（上游保护基线 62/62 零漂移 + 03 review 81/84 指纹相符）。
- G4 业务放行属 root 权限；本审批只证明『候选约束检索的过滤位置为服务端 pre-filter』这一技术前提成立，不产出任何带评论证据的业务综合结论。
- root 冻结的 20 个 silver 性能标签本轮未使用、未改动、未评价。
- M4-01 security hold 与 M4-02 退修闭环不在本轮范围；本轮未对其做任何变更。

## 6. 未核验 / 不在本阶段范围

- M4-05/06 的综合业务报告与人工 Recall 成绩（本阶段不要求，未做、未冒称）。
- reranker 未配置未使用（provenance 记 not_configured_not_used，未伪称重排）；metadata_condition 判定 inconclusive 未使用。
- translation / topics 未做；检索覆盖率仅『已索引候选范围』口径，非全库 TopK。
- 全库无过滤对照窗口经 SDK 的上限为 64（服务端 rerank_candidates_count(64) ≥ page×page_size 约束），故『全局第 65 名以后』的逐条名次未取得；本轮所需的名次（15/20/22/23 与『不在前 64』）已足以支撑结论。
- Doris 表级授权位未能在本轮机器复核（SHOW GRANTS 不暴露）；以替代证据核验，见 NB-07。
- 未重做 800 条 embedding、未重建 KB、未复现 run1 的完整中间态（run1 明细已被覆写，见 NB-09）。
- 上游 D06/D07 的业务正确性本轮仅做字节级保护基线核验（62/62），未重算其业务口径。
- 本轮未读取任何 agent 私有 analysis；仅消费公开证据。

## 7. 本审批自产验证工件（隔离 Temp，仅本机留存）

| 路径 | SHA256 | bytes | 用途 |
|---|---|---|---|
| Temp/m4_04_flash_review/probe_a.py | `931d53b11b661ff4722526901ab6ac888c90e2db44499efbd0c8128a644df8eb` | 11062 | 语料/映射计数与唯一性、binding 复算、RAGFlow dataset 清单、ES 存储向量维度 |
| Temp/m4_04_flash_review/out/probe_a_counts_inventory_es.json | `aea99ad5c6467bc003a86d3555bf215eafc8167cc9cd1d230dd4d0787a3df846` | 7869 | R1-06..R1-10/R1-16..R1-19 原始输出 |
| Temp/m4_04_flash_review/probe_a2.py | `2c49c74a7039dadccf76560be3773bc80fa9ecd37232a13c7e9c33cd619cab8e` | 2105 | fanout 与重复正文分组核验 |
| Temp/m4_04_flash_review/out/probe_a2_fanout.json | `e2d7962f2ec2087db09a5b6b07d70cbd3afffe9293057000fa2d823ab88692c1` | 1057 | R1-07/R1-09 原始输出 |
| Temp/m4_04_flash_review/probe_b.py | `08766581241a8af203afbed43dc2f9357a3dc07053ed0a89329f9ebcfdc97ebf` | 14358 | 真实检索矩阵（正例/空候选/未知键/过滤/去重/覆盖率/未知 chunk/注入/五路漂移） |
| Temp/m4_04_flash_review/out/probe_b_retrieval_matrix.json | `f555c90f9a7a6ed25cfd19de1acf8552e766bb81e7ae8d47496abde9056a8445` | 11598 | R1-20..R1-25 原始输出 |
| Temp/m4_04_flash_review/probe_b2.py | `71ee332205c0764f81cfca9ce13d3c4753d5169a06cd8b4da0eb1004f8b9f144` | 6913 | G4 全局 vs 候选内对照（top5/top1/大窗口尝试） |
| Temp/m4_04_flash_review/out/probe_b2_global_rank.json | `d796ef34cc1d6e34d2e51380ed1199c51f7752ee060b69cab57a3944fd18f409` | 8452 | R1-26/R1-27 原始输出（含服务端 page_size 约束报错原文） |
| Temp/m4_04_flash_review/probe_b3.py | `5b84c7ebe45a3a0672ef93cbbf62e44a717c73e29bbd7899655f9dfe9511dd87` | 3191 | 全局 64 窗口与 scope 目标全局名次对照 |
| Temp/m4_04_flash_review/out/probe_b3_global_window64.json | `e623f5b511c0ad13a0977bc1c3a640b1194693e71d84fe1e54492f52e936b3a5` | 5187 | R1-26 排他证据原始输出 |
| Temp/m4_04_flash_review/probe_c.py | `8761cf9d12337591406d8a04c9ede591da3ad325662df48578a2f9edc1fe44f7` | 8114 | 传输有界性独立负控（fake HTTP/脱敏/实例作用域/策略上限） |
| Temp/m4_04_flash_review/out/probe_c_transport.json | `4a2986be89f8a83f7617c5af7b564160822198d4be2cf7153e9444d3f651aa9c` | 2343 | R1-29..R1-31 原始输出 |
| Temp/m4_04_flash_review/probe_d.py | `f738ae904855ee55f5720926d518c1def69227e17ce6247cc7a5f321c4f8e72c` | 8676 | 发布协议幂等/恢复/回退 + dataset 终态遍历 |
| Temp/m4_04_flash_review/out/probe_d_release_protocol.json | `d7f77019ea55a16d4aca89d34a8da1b8f1995493808898877e98a0b6237539e1` | 3311 | R1-08/R1-11..R1-15 原始输出 |
| Temp/m4_04_flash_review/probe_e.py | `60edb0608d17113d5c45cf77938073cf1f1e945b1487750f75b10da6e15fe8c7` | 7296 | 凭据扫描、授权面、报告指纹自洽、03 指纹复算 |
| Temp/m4_04_flash_review/out/probe_e_secret_grants_report.json | `8202180ba799482d6638acaa6bd20785318d0fd886f11b0340a790b6b867761e` | 14273 | R1-32..R1-36 原始输出（含 B-01/B-02 证据） |
| Temp/m4_04_flash_review/out/fingerprints_all.json | `a277e8c163dd6b6122a366ff6261431d196f33506b90630574a108ff1eb6905e` | 12065 | 本轮全部被绑工件的字节级实算台账 |

## 8. 指纹（不可变执行物/来源/验证工件；不含协调台账）

> 以下 fingerprints 为本审批者本机字节级实算 SHA256，为当前机器记录唯一权威。仅绑定不可变的执行物/来源/验证工件；按 root 指示不绑定必然随 root 放行与后续派发变化的协调台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md 等）——这些仅作上下文读取，不进入指纹。M4-02_review 误绑定台账的后续合法变更已有独立 root annotation，不构成执行物漂移，本轮同样不绑定台账。 fingerprints_superseded_identities 段单独登记被替代版本标识（当前权威值 + 被替代 sha + 字节是否可得），以满足『保留被替代版本』且不倒改 03 报告。

| 路径 | SHA256 |
|---|---|
| Temp/m4_04_flash_review/hashes.py | `ac241355bc85564053537e5cfdff25be0b2b6e14c6f9198d262dfe80f75a51e7` |
| Temp/m4_04_flash_review/out/probe_a2_fanout.json | `e2d7962f2ec2087db09a5b6b07d70cbd3afffe9293057000fa2d823ab88692c1` |
| Temp/m4_04_flash_review/out/probe_a_counts_inventory_es.json | `aea99ad5c6467bc003a86d3555bf215eafc8167cc9cd1d230dd4d0787a3df846` |
| Temp/m4_04_flash_review/out/probe_b2_global_rank.json | `d796ef34cc1d6e34d2e51380ed1199c51f7752ee060b69cab57a3944fd18f409` |
| Temp/m4_04_flash_review/out/probe_b3_global_window64.json | `e623f5b511c0ad13a0977bc1c3a640b1194693e71d84fe1e54492f52e936b3a5` |
| Temp/m4_04_flash_review/out/probe_b_retrieval_matrix.json | `f555c90f9a7a6ed25cfd19de1acf8552e766bb81e7ae8d47496abde9056a8445` |
| Temp/m4_04_flash_review/out/probe_c_transport.json | `4a2986be89f8a83f7617c5af7b564160822198d4be2cf7153e9444d3f651aa9c` |
| Temp/m4_04_flash_review/out/probe_d_release_protocol.json | `d7f77019ea55a16d4aca89d34a8da1b8f1995493808898877e98a0b6237539e1` |
| Temp/m4_04_flash_review/out/probe_e_secret_grants_report.json | `8202180ba799482d6638acaa6bd20785318d0fd886f11b0340a790b6b867761e` |
| Temp/m4_04_flash_review/probe_a.py | `931d53b11b661ff4722526901ab6ac888c90e2db44499efbd0c8128a644df8eb` |
| Temp/m4_04_flash_review/probe_a2.py | `2c49c74a7039dadccf76560be3773bc80fa9ecd37232a13c7e9c33cd619cab8e` |
| Temp/m4_04_flash_review/probe_b.py | `08766581241a8af203afbed43dc2f9357a3dc07053ed0a89329f9ebcfdc97ebf` |
| Temp/m4_04_flash_review/probe_b2.py | `71ee332205c0764f81cfca9ce13d3c4753d5169a06cd8b4da0eb1004f8b9f144` |
| Temp/m4_04_flash_review/probe_b3.py | `5b84c7ebe45a3a0672ef93cbbf62e44a717c73e29bbd7899655f9dfe9511dd87` |
| Temp/m4_04_flash_review/probe_c.py | `8761cf9d12337591406d8a04c9ede591da3ad325662df48578a2f9edc1fe44f7` |
| Temp/m4_04_flash_review/probe_d.py | `f738ae904855ee55f5720926d518c1def69227e17ce6247cc7a5f321c4f8e72c` |
| Temp/m4_04_flash_review/probe_e.py | `60edb0608d17113d5c45cf77938073cf1f1e945b1487750f75b10da6e15fe8c7` |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| docs/implementation/M4-03/execution_report.json | `a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2` |
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/execution_report.json | `33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd` |
| docs/implementation/M4-04/execution_report.md | `ee95c4aad5e1dcc97970472af1cdadb8d14a1fa0438c99537953cfa5cf752883` |
| docs/implementation/M4-04/m4_corpus_verify_compat_rerun.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/m4_es_dim_probe.json | `b5175302595b6639c284ab5ac15238dd0f19a246303765300da9e89d86f455b9` |
| docs/implementation/M4-04/m4_index_build.json | `9d6d9b6b099253150be3721815fec32347af35413440668b555f1c9ab84acc0d` |
| docs/implementation/M4-04/m4_index_check.json | `924bc446706dec9c0b732d8daab925a27bddc23da9226090a584d80b100c6493` |
| docs/implementation/M4-04/m4_release_upgrade_record.json | `6861173fbe8d785af11e40d1f981876552e4d406cfa7c6d92521cbb935e6b7a8` |
| docs/implementation/M4-04/m4_retrieval_probes.json | `96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9` |
| docs/implementation/M4-04/publication_scan.json | `a9d01ad90f6b8056ad869b5b9ad4044ad8d51034aa77a36fd6bbb49fa91f09ad` |
| docs/implementation/M4-04/security_scan.json | `13255e253db90ef18d7ea58284cebc1ce3a413566dadb23f8b950ea02a51ded9` |
| docs/implementation/M4-04/superseded/execution_report.v1.json | `11883ecf4ce07323db320747efde2738277bd812f47812d3b8520c7329960cb7` |
| docs/implementation/M4-04/superseded/superseded_index.json | `ed6ee288c9bd8054cb5da77b48db7389a8eb4d1af9c65376a16c7999d1c9337d` |
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26` |
| docs/implementation/M4-04/superseded_M4-03/superseded_index.json | `311d5017ce2c258b8abee9c57443739057412d43e9af30fcd5322931b5df4a2c` |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21` |
| docs/implementation/reviews/M4-03_review.json | `84b807195ee62098b414fa124af653ef26c4069995c361fd35e76671669af765` |
| docs/implementation/runtime/M4-01_llm_readonly_audit.json | `563a7dee0bc7aaef48772541bdd1748c29e12805bf21e1bbe70f21b713fada9d` |
| docs/implementation/runtime/M4-03_pro_completion.json | `18c5c3b0c53a56008aba65370279ee8febd3e4c5f9dad7084a7a15e5f2469742` |
| docs/implementation/runtime/M4-03_pro_dispatch.json | `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430` |
| docs/implementation/runtime/M4-04_flash_review_dispatch.json | `a361ebfe8a0cf5fb3c363858e4ee8d9b1eb6381bf7303eda50db973a45477b39` |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json | `40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6` |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.observation.json | `3191d220b966528953cb9c7f8ada69b4c282ba2e361a803d83be1b6ad4be20d5` |
| docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| docs/implementation/runtime/M4_sdk_timeout_counterexample.json | `a5cbc25bc93cc0803925973649a943ef0ebc3fb3503836d006af0f796a8e3f78` |
| knowledge/generated/m4/release/backups/index-00000001/backup_manifest.json | `5f130b50b76cf0f2146874c06408be578df9ee99e3f6517c8fd3e1656ce9f9c5` |
| knowledge/generated/m4/release/backups/index-00000002/backup_manifest.json | `2f596f90c67634deb4c0f087fcc1bbea13ddaaff1f95d218ff0c335651517efd` |
| knowledge/generated/m4/release/backups/index-00000002/m4_review_index_map.json | `cf154aea0f9223193a3a927e8b972ff5aec64cc3151cb44ca97355b5a1bb56f5` |
| knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json | `57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73` |
| knowledge/generated/m4/release/corpus_gate.json | `8ec8b92247528e4d86be218159ee395fdb74efcaeb4ac50c493f57740f63f131` |
| knowledge/generated/m4/release/corpus_journal.json | `297a52d02bf840b3480ae520fd199300d54376e777d44a4452d159b963a5f89f` |
| knowledge/generated/m4/release/corpus_pointer.json | `041e9616f379593d5a9af231942708b5b5eff84aa75211e06f489fbcf328efd0` |
| knowledge/generated/m4/release/index_gate.json | `a7cc5b5cbcb3730f06a844328b64cf98e29ce3aaa01d1ec7940b0030e04351ce` |
| knowledge/generated/m4/release/index_journal.json | `a302b84feb393b588b98d7540755a8dec311685d473691c3e70885edb30a7c49` |
| knowledge/generated/m4/release/index_pointer.json | `1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1` |
| knowledge/generated/m4/release/manifests/corpus__9b660bc6.json | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| knowledge/generated/m4/release/manifests/index__b80e9cc0.json | `daf24bbc79b8b4ed525721f450eade008ca9b797c4e667b9c27a6355394762fc` |
| scripts/indexing/m4_build_index.py | `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633` |
| scripts/indexing/m4_es_dim_probe.py | `c434390856dc284c76dca5a04b65c64d0e28f579ae02e58ab2004d35f78a0ae4` |
| scripts/indexing/m4_retrieval_probes.py | `5849d91510737be2eef1b4a06b7d33c50df1d4c4cef7bcbb944fe3f6bd5ebf44` |
| services/m4_corpus_client.py | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` |
| services/m4_ragflow_transport.py | `966c7387f6e6b05fe9201817b289eb815a35327f6ffb6f14cf5430d2549aa74f` |
| services/m4_release.py | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` |
| services/review_index.py | `9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce` |
| services/review_retrieval.py | `b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a` |
| tests/m4/test_corpus_client.py | `611b05e73887e5428ae056e09b00542e845192a9c5ade08c462759c3e4a6dcfd` |
| tests/m4/test_corpus_manifest.py | `97b44750d48bea5cdfed03a686287a63bd5083ec3733afe432448977954dfacb` |
| tests/m4/test_corpus_release.py | `df5e0e3d37764d60060a7b9adc3f12d9b644aafcf5faa6559a76762976bb674f` |
| tests/m4/test_corpus_selection.py | `8ea741d16ed2688a9083edc9e89dc86366b039a4f1e5c81bbdc5f78c3aefe055` |
| tests/m4/test_readonly_contract.py | `58242006a41c6dd95a004c576dc2670393d626f435661fa374b5dd073e0c9658` |
| tests/m4/test_readonly_guard.py | `73bc55f1ae085b756a2c0b9fc7e54f12290a33cb4f8b1ccf7ac8757d6f61374a` |
| tests/m4/test_readonly_registry.py | `82de693abfe5e9914e56fda95a79ab8cb514f8b7ef3b31a02ba58192b2c863bc` |
| tests/m4/test_retrieval_mapping.py | `d250e2979805088d23eda680235de0ae460048311fcb596f4842533e4538d6fd` |
| tests/m4/test_retrieval_release.py | `1a6e114458bb6e229240a46bf69d1d0e0a0e88a5e68b343a6f85f9812509fe55` |
| tests/m4/test_transport_fake.py | `9df4d2f41b489ce7401c81d823d96a7e249648456dcc84f0bd1bdbcea0138676` |
| tests/m4/test_transport_unit.py | `f27a5c94f3e23711c19028a412816f8dcc4c6ce80d6ca77f0798dd3379ad391d` |

### 被替代版本登记（当前权威值 + 被替代 sha）

| 路径 | 当前权威 sha256 | 被替代 sha256 | 字节是否可得 |
|---|---|---|---|
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` | 否（不可复原） |
| services/m4_release.py | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` | `cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26` | 是 |
| tests/m4/test_corpus_release.py | `df5e0e3d37764d60060a7b9adc3f12d9b644aafcf5faa6559a76762976bb674f` | `908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21` | 是 |
| docs/implementation/M4-04/m4_retrieval_probes.json | `96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9` | `08ed4536a89aa5d3ebe8a7ece957c0e3853bb7b710ee6e4cb8365202d2849d60` | 否（不可复原） |

## 9. MD/JSON 一致性

- M4-04_review.json 与 M4-04_review.md 由同一生成器同源产出；JSON 为唯一权威，MD 为人读视图。两者 verdict/review_id/findings/checks/fingerprints 逐项一致。

