# M4-04 独立审批记录 · 第 2 轮（M4-04-review-2）

- review_id：`M4-04-review-2` ｜ item：`M4-04` ｜ **verdict：`changes_requested`**
- 审批时间：2026-12-04T16:31:07+08:00（当前机器记录唯一权威）
- 绑定执行报告：`docs/implementation/M4-04/execution_report.json` SHA256=`769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1`（37836 bytes，report_version=3）
- 审批者：独立原生 DSH 审批者（flash；非执行者；不派任务）｜ job=`hub-4-mx8nlmim` ｜ session=`session-c9a91352-103b-478c-a518-ab15f31a471b` ｜ tier=flash ｜ model=MiniMax-M3.1-Flash ｜ provider=yijing
- 执行者（origin 收据）：job=`hub-2-mx8hm9eq` ｜ session=`session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` ｜ tier=pro ｜ model=glm-5.3-flash ｜ provider=yijing（03 同会话续办）
- 前轮历史：第 1 轮 `M4-04-review-1`（verdict=changes_requested，绑定 33a59a31…6cd2）原字节归档：JSON `ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57` / MD `01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731`（未倒改）

## 1. 判定

changes_requested = M4-04 当前版本（docs/implementation/M4-04/execution_report.json SHA256=769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1，report_version=3）经本审批者独立复算后：**前轮 2 项阻断 B-01/B-02 均已实测关闭，root 另加的 ROOT-M4-04-POST-UNKNOWN 亦已实测关闭（技术面）**，但**新发现 1 项阻断 B-03**：当前冻结检索探针工件与 v3 报告/MD 中的 scope_top5[*].global_rank='>64' 不可核且被独立实测推翻（合法单请求 64 项全局窗口下，同一 scope 目标的全局名次实测为 15/20/22/未入前64/未入前64 → 5 项中 3 项确在全局前 64 内；第 1 轮本审批者隔离实测为 15/20/22/23/∉前64 → 5 项中 4 项在前 64 内）。根因是生产者的名次窗口由两次独立请求拼接（top_k=32, page=1 与 page=2, page_size=32），该并集并非连贯的全局 top-64 序，『未出现在该并集』不能推出名次 >64。**但 G4 结论本身不受影响且已被本审批者独立实测坐实**：在所观测到的每个全局窗口中（top_k=5 与 top_k=64 两种窗口），全局 top-5 命中候选内评论均为 0 条（0.5707/0.5679/0.5679/0.5286/0.5224 与 0.7180/0.6774/0.5707/0.5679/0.5679 两组），而候选约束检索稳定返回 5 条候选内证据（相似度 0.5184…0.5127），干扰项实测强度 max 0.57075 > scope 目标 min 0.51275（生产者实测 count=10 与本审批者独立实测一致） → 过滤位置为服务端 ANN knn.filter 预过滤，而非『全库 TopK 后相交』；且 102 已被准确表述为『候选外 late 评论数量口径』，不再冒称 102 条均已测得更高相似。退修范围仅限 B-03 的名次表述（重算或改写为可核口径）与 v3 MD 视图的 B-01 摘要句再生成（NB-10）：不得重嵌 800 文档、不得重建 KB、不得改 index identity / dataset / doc / chunk、不得改检索实现、不得改 03 报告与 03 已批语料/注册表/视图、不得扩大权限；修正后须由 root 以新报告 SHA256 重新派审。本判定仅限当前 M4-04 阶段，不含 M4-05/06 的综合业务报告与人工 Recall 成绩、不含 G4 业务放行（属 root）、不表示 root 的 gate hold 已放行（root 将以其自身 probe 另写 release，本审批仅就技术面给出关闭结论）、不表示 reranker / metadata_condition 可用（未配置 / inconclusive，均未使用）、不表示 root 冻结的 20 个 silver 性能标签结论（未使用、未改动）。

## 2. 前轮与 root 项的关闭结论（各自独立核验）

| id | 来源 | 状态 | 关闭依据（审批者独立核验） | 残余说明 |
|---|---|---|---|---|
| B-01 | M4-04-review-1 | **closed** | 本审批者独立双哈希核验（非复述执行者）：归档重建件实测 7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db / 2113B 与 M4-03 review 绑定值精确全等；当前路径实测 c0c60a19… 原样保留；重建方法（仅时间窗内替换 at、其余字节保持、仅接受精确 SHA 全等、85 候选、real_service_calls=0）经注解与重建报告核对；生产者台账已更新为 exact_bytes_reconstructed_and_digest_verified 并保留早期『不可复原』版本字节（af13934b…），且显式区分『原文全文搜查未命中』与『精确字节重建成功』、not_a_found_backup=true；03 报告/review/语料零倒写。 | v3 MD 视图的 B-01 摘要句未同步（NB-10）；历史绑定通过 root 明确 archive alias 解释：runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json → sha 7c9c74e4… |
| B-02 | M4-04-review-1 | **closed** | 本审批者对 v3 报告 35 条内嵌 path→SHA/bytes 逐件机械实算：mismatch=0、missing=0；/retrieval/probes/file 现绑定磁盘实际值 50751b38…/10510B，v1 陈旧值 08ed4536…/8189B 仅作 superseded 标识出现、未再作为当前绑定；旧版报告 v1/v2 已按字节归档（v2 sha 33a59a31… == review-1 绑定值）。 | 无。 |
| ROOT-M4-04-POST-UNKNOWN | root（stage gate hold） | **closed_on_technical_scope** | 本审批者亲跑 root 探针（隔离输出）：exit=0、all_ok=true、source_sha256=4c9ffd2e… 与被审生产 builder 实算一致；normal=1 POST/1 chunk、commit_then_response_loss=1 POST/1 chunk（复用真实 ID、无第二 POST）、unknown_without_commit=1 POST/0 chunk/CHUNK_ADD_UNKNOWN_OUTCOME fail-closed。另自建 9 项 caller 级负控（直接驱动同一生产 builder）全过：多条/漂移/good+stray 均 fail-closed 且 1 POST、0 删除；恰 1 good 采纳服务端真实 chunk id；明确失败分类为 CHUNK_ADD_FAILED 且恰 3 次有界尝试、该路径无回读。源码层：TransportUnknownOutcome 专设 except 位于通用 except 之前，未知态只读回读、不发变更。差异围栏：改动仅限 caller 语义 3 hunk/28 行，identity/模型/配置/发布协议未触及（索引 identity 未变，未重嵌未重建）。root 原失败证据与 hold 文件字节保留未改写。 | 本关闭结论仅覆盖技术面（caller 语义 + 无暗重放 + 证据保全）。root 的 gate hold 解除与 release 由 root 以其自身 probe 另行出具；本审批不代为放行、不改 hold 文件。 |

## 3. 阻断缺陷（必须退修后方可放行本阶段）

### B-03 — 当前冻结检索探针工件与 v3 报告/MD 中的 scope_top5[*].global_rank='>64' 不可核且被独立实测推翻

- 类别：证据可核性 / G4 名次表述
- 事实：工件 docs/implementation/M4-04/m4_retrieval_probes.json（sha 50751b38…）的 G4_counterexample.scope_top5 五个条目均标注 global_rank='>64'，v3 执行报告 MD 复述为『全局名次实测 ['>64','>64','>64','>64','>64']』，JSON 的 G4 段亦以『scope 目标全局名次实测』作为排他证据三腿之一。审批者独立实测（本机实调、同 query『pedido atrasado, não recebi minha encomenda』、同 similarity_threshold=0.2 / vector_similarity_weight=0.3 / page=1、同一 800 条业务索引、同一 614 候选集）：（a）复刻生产者的名次窗口（top_k=32，page=1 与 page=2 各 page_size=32，两次独立请求拼接）——两页各 32 条、合计 64 条且 distinct=64，但该并集由两次独立 ANN 请求的候选集拼成，并非连贯的全局 top-64 序；5 个 scope 目标在其中命中 0 个，于是被标为 '>64'。『未出现在该并集』不能推出名次 >64。（b）合法单请求 64 项全局窗口（top_k=64/page_size=64，即第 1 轮 R1-26 同一方法）：5 个 scope 目标的全局名次实测为 15 / 20 / 22 / 未入前64 / 未入前64 → 5 项中 3 项确在全局前 64 内；第 1 轮本审批者隔离实测（sha e623f5b5…，本轮核 SHA 未变）为 15/20/22/23/∉前64 → 5 项中 4 项在前 64 内。（c）同一窗口的前 10 名相似度为 0.7180/0.6774/0.5708/0.5679/0.5679/0.5286/0.5236/0.5226/0.5224/0.5207，而 scope 目标相似度为 0.5184/0.5155/0.5144/0.5139/0.5127 —— 与名次 15/20/22 自洽，说明 '>64' 与真实排序矛盾。因此本轮工件所载的『名次 >64』是**不可核且为假**的实测断言。
- 影响面：**不影响 G4 结论本身**：排他证据的另外两腿均成立且经本审批者独立复现——在所观测到的每个全局窗口（top_k=5 与 top_k=64 两种）中，全局 top-5 命中候选内评论均为 0 条，而候选约束检索稳定返回 5 条候选内证据（相似度 0.5184…0.5127），干扰项实测强度 max 0.57075 > scope 目标 min 0.51275（生产者实测 count=10 与审批者独立实测一致）→ 服务端 ANN knn.filter 预过滤成立，『非全库 TopK 后相交』成立；且 102 已正确表述为『候选外 late 评论数量口径』。受影响的是权威记录的可核性：工件、v3 JSON 与 MD 共同载有一个被推翻的数值；读者据此外推『scope 目标全局名次远深于 64』会高估该反例的排除力度（真实为 15–23 名区间内）。
- 退修要求：（1）生产者：以**单一合法请求**的全局窗口（top_k=64, page=1, page_size=64）重算 scope 目标名次，并把不可得者表述为『未出现在本次 64 项全局窗口』（附 ANN 近似导致的窗口快照依赖说明），不得再以两次 32 项请求拼接的结果推导名次；（2）同步更新冻结工件 m4_retrieval_probes.json、v3 报告 JSON 的 G4 段与 MD 摘要句；（3）下一版报告须写明排他证据以『全库 top-5 候选内命中 0 条 + scope 同参数召回非空 + 干扰相似度实测更强』为准，名次仅作辅助且标注窗口快照依赖。禁止：不得重嵌 800 文档、不得重建 KB、不得改 index identity / dataset / doc / chunk、不得改 services/review_retrieval.py 等检索实现、不得改 03 已批件与语料/注册表/视图、不得扩大权限、不得改动 root 冻结的 20 个 silver 标签与 expected、不得改 root hold 与其原失败证据字节。（4）修正后由 root 以新的 execution_report.json SHA256 重新派审；本轮绑定的 769c3fad… 即为被取代版本。
- 关联检查：R2-17, R2-15, R2-16

## 4. 非阻断项

| id | 类别 | 结论 | 为何不阻断 | 建议 |
|---|---|---|---|---|
| NB-10 | 报告视图一致性 | v3 执行报告 MD 的 B-01 摘要句仍写『当前尚未找到原字节，待 root 取证』，与同报告 JSON 的 B_01_response（status=closed_with_recovery_provenance、entry_now.original_bytes_current_status=exact_bytes_reconstructed_and_digest_verified）、生产者台账（sha 68cbceab…，updated 08:13:03Z）与 root 注解（07:50:53Z）三处事实矛盾；MD 自称『机械生成视图』，该摘要句非忠实派生。 | 权威 JSON 与台账均正确且可核，B-01 的关闭依据不受影响；属派生视图滞后，不是事实缺失或执行缺陷。 | 下一版报告由 JSON 同源再生成 MD（删除或改写该摘要句，指向 archive alias 与重建报告）。 |
| NB-11 | 方法学 / 复现性 | 全局（document_ids 不加过滤）检索窗口在相同参数下的**内容并不稳定**：top_k=5 窗口与 top_k=64 窗口的 top-5 不同（前者 0.5707…0.5224，后者 0.7180/0.6774/0.5707/0.5679/0.5679），同一 k=64 窗口在第 1 轮与本轮之间也出现差异（ANN 近似 + 融合 + 索引刷新）。这使任何『全局名次』都只能是窗口快照值，不能作为稳定序。 | 属 ANN 检索的固有性质，非实现缺陷；且在所观测的每个窗口中『全局 top-5 候选内命中 0 条』均成立，故结论稳健。 | 报告/探针对全局窗口结论加注『窗口快照依赖』，并固定复现参数（单一请求 top_k/page_size）。 |
| NB-12 | 补丁取证链 | 补丁 diff 文件 Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch 的磁盘实测 sha 9d735e6d… 与支持稿声明 7b1294b3… 不符（生产者已如实披露）。采用路径不依赖 diff：patched_copy 与生产同件（4c9ffd2e…）、baseline 与 review-1 绑定值全等（92009f7f…）。 | 语义围栏已由审批者独立 difflib 独立确认（3 hunk/28 行，仅限 caller 未知态处理），diff 文件字节不符不影响所采用路径的可核性。 | 以 baseline/patched_copy 双件 + 独立 diff 为准，diff 文件仅作辅助并标注其字节不符。 |
| NB-13 | 审计轨迹 | 已发布的 knowledge/generated/m4/release/index_journal.json 的 steps 仍为空数组（已发布态不回改），新发布才传 steps —— 与前轮 NB-05 的部分采纳一致。 | 读者协议与 seq 单调性在第 1 轮已实测有效，发布序列证据依赖 pointer seq + 写前快照。 | 维持『已发布不回改』原则；在下一版发布的 journal 中传 steps。 |
| NB-14 | 授权面可核性 | Doris 4.1.5 的 SHOW GRANTS 仍只返回 principal 行、不暴露表级权限位，M4 app 无基表权限在授权位粒度仍不可机器复核；本轮替代核验为：账户集合未新增（admin/commerce_app/commerce_etl/commerce_m4_app/root）；读路径凭据解析器 services/m4_corpus_client.py 字节与 02/03 已批基线全等（e9a52369…）；本轮唯一写路径仍沿用既有 root/ETL 路径。 | 无任何证据显示权限扩大，仅可核粒度受限；如实记入 unverified。 | 如需位级证明，用 root 会话读 __internal_schema 或以 commerce_app 自身做基表写尝试（预期被拒）并留存审计。 |
| NB-15 | 前轮结论时效 | 第 1 轮 M4-04-review-1 的 B-01 表述含『字节不可复原』，已被 root 的精确字节重建（2026-12-04T07:49:05Z/07:50:53Z）所取代。前轮 JSON/MD 原字节按不可变历史保留、不倒改；其该句在本轮以 root 注解 + 重建归档为准。 | 前轮记录按要求原字节保留；时效更正由本轮登记，不回写历史。 | 后续复核对 03 的取证统一走 root 明确的 archive alias（runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json → 7c9c74e4…）。 |
| NB-16 | 范围纪律 | 本轮未重走 800 doc 遍历、未重嵌、未重建 KB（按 root 指示），仅做必要回归：release 三件套与归档/绑定件 SHA、Doris 侧未变项、dataset 计数与 ES 维度、caller 级负控、检索探针隔离重跑（末位仅 RAGFlow 计数级断言）。 | 索引 identity/dataset/doc/chunk/pointer 逐字段与第 1 轮实算值全等，未变项的复用条件已由 SHA 核验满足。 | 若后续再改动检索实现或索引构建路径，须重走受影响的最小必要回归并重新绑定。 |

## 5. 本轮独立核验项（checks）

| id | 核验项 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R2-01 | 绑定当前执行报告版本（实读实算） | 字节级实算 docs/implementation/M4-04/execution_report.json 的 SHA256/长度，与 root 交付值比对 | 实算 769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1 / 37836 bytes，与 root 交付 769c3fad…2a0a1 一致；report_version=3；MD b665f21293cea9020b46341ddeeaccbe9d4b1f0441113428c94fab986f1639c9 / 5893 bytes | **pass** |
| R2-02 | 前轮评审历史保留为不可变字节 | 把第 1 轮 JSON/MD 复制到 reviews/history/ 后实算，与第 1 轮记录的自身 sha 比对 | history/M4-04_review_1.json sha ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57（第 1 轮生成时记录 ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57，全等）；history/M4-04_review_1.md sha 01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731（记录 01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731，全等）→ 前轮结论原字节保留，未倒改 | **pass** |
| R2-03 | 【B-01 关闭核验】root 精确字节重建：归档件独立实算 == 03 review 已绑定 sha | 亲算 runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json 的 SHA256/长度，与 M4-03_review.json 指纹表中的 7c9c74e4… 比对；并亲算当前路径 docs/implementation/M4-03/m4_corpus_verify.json | 归档件实测 7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db / 2113 bytes —— 与 M4-03 review 绑定值 7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db 精确全等（字节数 2113 与 root 说明一致）；当前路径实测 c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392（= c0c60a19…，原样保留未删未改） | **pass** |
| R2-04 | 【B-01 关闭核验】重建方法与范围（公开、可复算、非冒称找到原备份） | 读 root 注解 runtime/M4-03_post_gate_artifact_annotation.json 与重建报告 runtime/M4_03_exact_reconstruction/reconstruction_report.json | 注解 sha aeb45271…（at 07:50:53Z）明确：historical_original_bytes.status=exact_bytes_reconstructed_and_digest_verified、original_storage_copy_found=false、method=仅在实际验证时间窗内替换 at 字段/保留其余字节/仅接受精确 SHA 全等/另测 LF-CRLF、required_independent_check=由 M4-04 复审独立双哈希核验；重建报告 sha 92616b9d…（1426B）记录 window=[13:01:29,13:06:43+08:00]、candidates_tested=85、recovered_timestamp_field=2026-12-04T13:02:53+08:00、real_service_calls=0、newline_variant=current_bytes。审批者结论：这是『精确字节重建 + 预存哈希可验证』，不是『找到原存储备份』，两者在台账中已分清 | **pass** |
| R2-05 | 【B-01 关闭核验】生产者 superseded 台账当前标注准确（且按时间区分早期『不可复原』说法） | 读 docs/implementation/M4-04/superseded_M4-03/superseded_index.json 的 superseded_artifacts 段；核对其与注解/归档的一致性；核早期版本是否按字节保留 | 台账 sha 68cbceab6b3c69b7a53643ba85d3670d411fd89dbc3efbcf55adae2c18fb8104：entry.original_bytes_current_status=exact_bytes_reconstructed_and_digest_verified；original_bytes_archive_path=runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json；original_bytes_archive_sha256=7c9c74e4…；root_annotation 指向 aeb45271…；reconstruction.method/85 候选/13:02:53 与注解一致；not_a_found_backup=true、original_storage_copy_found=false、public_tool_result_search=not_recovered（『仅原文全文搜查未命中』与『精确字节重建成功』分列，不矛盾）、regeneration_equals_original_claim=false、only_exact_sha_match_accepted=true；早期『superseded_unrecoverable』版按字节保留于 superseded_index.pre_recovery_archive.json（sha af13934b1a3afc436bdd080879565cefbe4ce2a8400613d9c65400fd49e863cf）且台账显式声明该『不可复原』说法不再是当前事实 → 台账标注准确，已按时间区分，未继续称字节不可复原 | **pass** |
| R2-06 | 【B-01 关闭核验】03 原件/报告/review/语料未被倒写 | 实算 M4-03/execution_report.json、M4-03_review.json、corpus manifest 与 03 review 指纹/根注解记录比对 | M4-03/execution_report.json a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2（= 03 review 绑定 a2b3482c… 全等）；reviews/M4-03_review.json 84b807195ee62098b414fa124af653ef26c4069995c361fd35e76671669af765（= 根注解 original_review_sha256 84b80719… 全等）；data/processed/m4_reviews/corpus_manifest.json 与归档 corpus__9b660bc6.json 均为 575822ec…（= 03 review 绑定全等）→ 03 报告/review/语料零倒写 | **pass** |
| R2-07 | 【B-02 关闭核验】v3 报告内嵌 path→SHA/bytes 机械复算 | 解析 v3 execution_report.json 中全部含 sha256+path/file(+bytes) 的节点，逐件对磁盘实算 | 35 条全部实算相符（mismatch=0、missing=0）；其中 /retrieval/probes/file 现绑定磁盘实际值 sha=50751b38d8324df75ef985eb1ae52e98221828cf328a5a3bb1c8f6991b16f3f3 / bytes=10510（与磁盘实算一致）；v1 陈旧值 08ed4536…/8189 未再作为当前工件绑定 → B-02 关闭 | **pass** |
| R2-08 | 【B-02 关闭核验】旧版本已按字节归档、报告/MD/pre-scan/post-bind 链无自指 | 核对 superseded/ 目录归档件与当前报告的自指关系 | superseded/execution_report.v1.json 11883ecf…、v1.md edde61aa…、v2.json 33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd（= review-1 绑定值，全等）、v2.md ee95c4aa…；当前报告不含自身 sha 自指（其内嵌指纹均指向其他工件） | **pass** |
| R2-09 | 【ROOT-POST 关闭核验】实际运行 root 探针（隔离输出、审者亲跑） | python ops/dsh/m4_unknown_post_probe.py --out Temp/m4_04_flash_review/out/round2/unknown_post_probe_reviewer.json | exit=0、all_ok=true、source_sha256=4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9（== 被审生产 builder 实算值）、probe_sha256=70387874c3f938a252c33a40bad994527f3cceed7c6d384be6aa5abd4c154698；normal=1 POST/1 chunk/无异常；commit_then_response_loss=1 POST/1 chunk/无异常（复用服务端真实已提交 ID，无第二次 POST）；unknown_without_commit=1 POST/0 chunk/CorpusRefused CHUNK_ADD_UNKNOWN_OUTCOME（fail-closed） | **pass** |
| R2-10 | 【ROOT-POST 关闭核验】caller 级多条/漂移负控（审批者自建，直接驱动被审生产 builder） | 自建 Temp/m4_04_flash_review/probe_f.py：以合成内存对象驱动当前生产 scripts/indexing/m4_build_index.py::_build_chunks（source sha 4c9ffd2e…） | 9/9 断言全过：unknown_multiple（服务端已提交 2 条）→ CHUNK_ADD_UNKNOWN_OUTCOME、post_attempts=1、deletes=0；unknown_drift（已提交但正文漂移）→ fail-closed、1 POST、0 删除；unknown_good_plus_stray（1 good+1 stray）→ fail-closed、1 POST、0 删除；unknown_one_good → 采纳服务端真实 chunk id（mapping_chunk_id=已提交 id）、1 POST、无异常；definitive（非 TransportUnknownOutcome 的明确失败）→ CHUNK_ADD_FAILED、恰好 3 次尝试、sleeps=[2,5]（有界）且该路径无任何回读；未知态路径全程只有 list_chunks/add_chunk 事件且无 delete_chunks → 不存在 catch-all 盲重放 | **pass** |
| R2-11 | 【ROOT-POST 关闭核验】源码层面：未知态走专设 except，不落入通用重试分支 | 读 scripts/indexing/m4_build_index.py::_build_chunks 变更段（当前 sha 4c9ffd2e…） | except TransportUnknownOutcome:（第 286 行）位于 except Exception:（第 297 行）之前 → 未知提交态永不被通用重试吞掉；未知分支仅调用 _readback_after_unknown()（只读 list_chunks，不发任何变更），按 review_key/order_id/review_score/正文 SHA 四重判据分拣：恰 1 good 且 0 stray → 复用真实 ID 并 break；0/多条/漂移 → CorpusRefused('CHUNK_ADD_UNKNOWN_OUTCOME') 且 gate 保持关闭 | **pass** |
| R2-12 | 【ROOT-POST 关闭核验】差异围栏：改动仅限 caller 语义，未触及 identity/模型/配置/发布协议 | 对 baseline（Temp/m4_unknown_outcome_patch/baseline/m4_build_index.py, sha 92009f7f…=review-1 绑定）与生产（4c9ffd2e…）做独立 difflib unified diff | 3 个 hunk / 28 行变更，全部集中在：(a) import TransportUnknownOutcome；(b) 新增只读回读辅助函数；(c) 新增 TransportUnknownOutcome 专设 except 与注释由『嵌入服务瞬断』改为『明确失败』；build_index_identity / EMBEDDING_MODEL / EMBEDDING_DIM / DATASET_NAME / CHUNK_TEMPLATE / expected_doc_count / pointer_write / gate_write / journal_write 均未被触及 → 索引 identity 不变、无重嵌、无重发布 | **pass** |
| R2-13 | 【ROOT-POST 关闭核验】root 原失败证据与 hold 文件保留原字节 | 实算并比对 mtime | runtime/M4-04_root_gate_hold.json sha bad68d52…（1745B，mtime 15:26:10，早于生产返修作业 15:40-15:41）；runtime/M4_unknown_post_probe_before_fix.json sha 01256528f82a9a472e875ccc39706589bdfe54e278e10cdbd91dee942a348cff（1371B，15:26:51）；runtime/M4_unknown_post_counterexample.json sha 9ec12302…（891B，15:24:59，记录 post_attempts=2/chunks=2/CHUNK_RECONCILE_FAILED 的修复前失败事实）→ 三件均未被改写；补丁支持稿 runtime/M4_unknown_outcome_patch_support.json sha 2c3c06a9…（5413B） | **pass** |
| R2-14 | 补丁 diff 文件 on-disk sha 与支持稿声明不符（生产者已披露，采信路径不依赖 diff） | 实算 Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch 与其声明值；并以 baseline/patched_copy 双件整件替换核验 production | diff 文件磁盘实测 9d735e6d5b30f5e1cc4127c7076005a7e410a1850fabb03f0cd134a2454828b4（2739B），与支持稿声明 7b1294b3… 不符 —— 与生产者披露一致；采用路径不依赖 diff：patched_copy Temp/m4_unknown_outcome_patch/m4_build_index.py 实测 4c9ffd2e… == 生产 scripts/indexing/m4_build_index.py 实测 4c9ffd2e…（整件替换成立）；baseline 实测 92009f7f… == review-1 绑定值 | **pass** |
| R2-15 | 【G4 结论独立复核】全库窗口 top-5 命中候选内评论 = 0（两种窗口均成立） | 同 query、同阈值、同 top_k/page_size 组合，对全库（document_ids 不加过滤）与候选内分别实调；逐条判定是否落在 614 个 on_time 候选集内 | top_k=5/page_size=5 窗口：top-5 相似度 0.5707/0.5679/0.5679/0.5286/0.5224 → 候选内命中 0；top_k=64/page_size=64 窗口：top-5 相似度 0.7180/0.6774/0.5707/0.5679/0.5679 → 候选内命中 0；64 窗口内 64 条全部可映射到业务 review_key（unmapped=0，未混入 dataset 编译产物）；候选内检索稳定返回 5 条（相似度 0.5184/0.5155/0.5144/0.5139/0.5127）→ 排他证据成立：全库 TopK 后相交在 top_k=5 下将得 0 条候选证据，实测得 5 条 → 服务端 pre-filter 结论成立且与第 1 轮一致 | **pass** |
| R2-16 | 【G4 口径核验】102 已被准确表述为候选外 late 评论『数量』，未冒称 102 条均已测得更高相似 | 读 v3 报告 JSON/MD 与当前探针工件 m4_retrieval_probes.json（sha 50751b38…）的 G4 段 | 工件字段 interference_late_outside_candidates_count=102 且附 interference_similarity_note『候选外 late 评论为数量口径；相似性对照见 interference_stronger_measured』；实测 stronger_interference={count=10, max_interference_similarity=0.5707483692511215, min_scope_target_similarity=0.5127466165293569}；报告与 MD 均以『数量』措辞表述 102 且未再称 102 条全部更强 → 口径更正到位 | **pass** |
| R2-17 | 【G4 名次可核性核验 —— 新阻断 B-03 的依据】 | 复刻生产者名次窗口（top_k=32，page=1 与 page=2 各 page_size=32，拼接）与合法单请求 64 项窗口（top_k=64/page_size=64）分别实调，并计算 scope 目标的真实全局名次 | 生产者窗口：两页各 32 条（合计 64、distinct 64），但其并非连贯的全局 top-64 序（两次独立 ANN 请求的并集），5 个 scope 目标在该并集中命中 0 个 → 其『未出现 ⇒ 名次 >64』的推断不成立；合法单请求 64 项窗口：scope 目标名次实测 15 / 20 / 22 / 未入前64 / 未入前64（3/5 确在全局前 64 内）；第 1 轮本审批者隔离实测为 15/20/22/23/∉前64（4/5 在前 64 内，sha e623f5b5… 未变）→ 现工件标注的 ‘>64’×5 不可核且被推翻 | **fail** |
| R2-18 | 不变项回归：索引 identity / dataset / doc / chunk / pointer / gate / journal / 绑定 / 归档 | 实算 release 三件套与归档/绑定件并读 pointer 内容；不重走 800 doc 遍历 | pointer: release_seq=2、state=released、index_version=b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe、corpus_version=9b660bc6…、binding_sha256=57ab2c07…、manifest_sha256=daf24bbc…、expected_counts={800/800/800}、released_at=2026-12-04T14:58:12+08:00（与第 1 轮逐字段一致）；index_gate.json a7cc5b5c…、index_journal.json a302b84f…、index manifest daf24bbc…、binding 57ab2c07…、corpus pointer/gate/journal 与 corpus manifest 575822ec… 均与第 1 轮实算值全等 → identity/dataset/doc/chunk 未因 transport/report-only 修改而变化 | **pass** |
| R2-19 | 不变项回归：模型 id 与实际存储向量维度（存储事实） | 独立读 RAGFlow dataset 的 embedding_model；独立读 ES _mapping dims 与业务 chunk 的 _source 向量实际长度 | 业务 dataset m4_review_corpus_v1 embedding_model=BAAI/bge-m3@yijd@SILICONFLOW、doc/chunk=800/800；ES 索引 ragflow_7c7f29339b2f426486df3b63e71760b7 的 q_1024_vec dims=1024 similarity=cosine；抽样业务 chunk 的实存向量长度=1024、kb_id=162c16d3…（业务 dataset）→ 维度以存储事实成立，未以模型 inventory 替代 | **pass** |
| R2-20 | 不变项回归：M4-01 probe KB 与旧电商 KB 未被触碰 | 独立读 RAGFlow 全部 dataset 计数 | m4_01_capability_probe_20261204=2 doc/3 chunk；『电商』=13 doc/217068 chunk；d01_smoke_test_ds12030901=1/1、ds04_br_truck_strike_2018=8/9 → 与第 1 轮实算值全等，未增减 | **pass** |
| R2-21 | 不变项回归：上游保护基线 62/62 零漂移 | 按 runtime/M4_pre_dispatch_protected_hashes.json 的 files+D06+D07 指纹逐件实算 | checked=62、mismatch=0、missing=0（第 1 轮同值） | **pass** |
| R2-22 | root 冻结的 20 个 silver 性能标签未被改动 | 实算 runtime/M4_semantic_label_support/cases.json 与 support_manifest.json，与 runtime/M4_semantic_label_adoption.json 的登记值比对 | cases.json sha f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8 == adoption 登记值；support_manifest.json sha ebaddd80d8f19319c06ac94e709869ee9b428a4a2ed7b4d345eb6fb9bca781b6 == 登记值 → 标签与 expected 未被本轮功能反例改动；v3 报告亦声明不改/不使用 | **pass** |
| R2-23 | 变更面凭据零泄露 | 进程内读取 .env / rawflow/.env / deploy/doris/.env.local 与 ES 容器 Env 的 7 项注册秘密，扫描 15 个本轮变更/新增面文件 | 精确秘密值命中 = 0（各文件均无命中）；秘密值零打印、零落盘 | **pass** |
| R2-24 | 新检索探针脚本以隔离输出实际运行（未覆写已冻产物） | monkeypatch REPORT_DIR 至 Temp 隔离目录后实际运行 scripts/indexing/m4_retrieval_probes.py（sha e794bf1e…） | exit=0、all_ok=true；已冻工件 m4_retrieval_probes.json 运行前后 sha 均为 50751b38…（未覆写）；隔离产物 sha 4db81bfe…；P1_zh=True、P1_pt=True、N3=True、DRIFT=INDEX_NOT_ACTIVE、N1 现为真实断言（服务端空 document_ids 实测返回真实文档 5 条 + 客户端 request_sent=false/chunks=0）、ONE_KEY_PER_DOC 现为实测（mapping_keys=800、unique_docs=800、unique_chunks=800、RAGFlow 800/800）、注入 0 命中、候选覆盖 {71,132,53,716,53} 与第 1 轮一致 | **pass** |
| R2-25 | 测试套件独立复跑 | python -m unittest discover -s tests/m4 -p 'test_*.py'（写操作均落临时目录） | Ran 102 tests — OK（与 v3 报告『102/102』一致；第 1 轮为 95 项，新增 test_index_unknown_outcome 7 项） | **pass** |
| R2-26 | 报告 MD 视图与 JSON 权威一致性（v3） | 比对 v3 MD 的 B-01 摘要句与 JSON B_01_response、台账、root 注解 | MD 仍写『当前尚未找到原字节，待 root 取证』，而同报告 JSON 的 B_01_response.status=closed_with_recovery_provenance 且 entry_now.original_bytes_current_status=exact_bytes_reconstructed_and_digest_verified、台账与 root 注解同为 exact_bytes_reconstructed_and_digest_verified → MD 与 JSON/台账/注解矛盾（MD 自称『机械生成视图』）；见 NB-10 | **fail** |

## 6. 治理结转

- root gate hold（ROOT-M4-04-POST-UNKNOWN）的解除与 release 由 root 以其自身 probe 另行出具；本审批仅给出技术面关闭结论，未改 hold 文件字节（sha bad68d52…，mtime 15:26:10 早于生产返修）。
- G4 业务放行属 root；本审批只核『候选约束检索的过滤位置为服务端 pre-filter』这一技术前提，并另行指出 B-03 的名次表述缺陷。
- root 冻结的 20 个 silver 性能标签（cases.json f3d58527… / support_manifest.json ebaddd80…）本轮未使用、未改动、未评价。
- 协调台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md、root 尚未写出的 release）不进入本轮指纹。
- 前轮 M4-04-review-1 的 JSON/MD 原字节已归档为不可变历史（ddb2f54f… / 01c96b74…），本轮不倒改。

## 7. 未核验 / 不在本阶段范围

- M4-05/06 的综合业务报告与人工 Recall 成绩（本阶段不要求，未做、未冒称）。
- reranker 未配置未使用；metadata_condition 判定 inconclusive 未使用；translation/topics 未做。
- 检索覆盖率仍仅『已索引候选范围』口径，非全库 TopK；未做人工 Recall。
- 全局名次的可复现上限受服务端约束限制：page×page_size ≤ 64（rerank_candidates_count(64) ≥ page×page_size），故全局窗口经 SDK 的上限为 64；knn_top_k ∈ [1,2048]；top_k 是 knn_top_k 的合法 alias（官方 handler/dataset.go:1153-1155/1316-1325、service/dataset/search.go:67-77）。
- Doris 表级授权位未能在本轮机器复核（SHOW GRANTS 不暴露），见 NB-14。
- 未重做 800 条 embedding、未重建 KB、未复现 index run1 中间态（run1 明细已被 run2 覆写，前轮已披露）。
- root 的 hold release 本体尚未写出，故不在本轮指纹中。

## 8. 本审批自产验证工件（隔离 Temp，仅本机留存）

| 路径 | SHA256 | bytes | 用途 |
|---|---|---|---|
| Temp/m4_04_flash_review/out/round2/unknown_post_probe_reviewer.json | `84ff0edf92f0c212d5d02c858d4e6f68bf8ba892ab1f177fb792f5244c7de985` | 1347 | 审批者亲跑 root 探针的隔离输出（3 case all_ok=true，source_sha256=4c9ffd2e…） |
| Temp/m4_04_flash_review/out/round2/caller_negative_controls.json | `3b298038e1d8f14e2a344ef6aa969da1d41ad8d56ee955125931c46189fb32e5` | 3396 | 审批者自建 caller 级负控（9/9 断言，直接驱动被审生产 builder） |
| Temp/m4_04_flash_review/out/round2/probe_g_v3_verification.json | `2481ece65dae3ff864aed4a5bf596829f44f2c97ca0102f0ca97a5dd572d40c5` | 9756 | v3 内嵌指纹机械复算 35/35、不变项回归、silver 标签不变、变更面凭据扫描 |
| Temp/m4_04_flash_review/out/round2/probe_h_isolated_rerun_and_diff.json | `97724f391f6f1cbe30f431d61aa2a608b15dbe687ac6ae7caf90a9cc7e8f3c02` | 6308 | 新检索探针隔离输出重跑 + builder 独立 diff 围栏 |
| Temp/m4_04_flash_review/out/round2/isolated_probes/m4_retrieval_probes.json | `4db81bfe569a4231df7f0a69d11b6a32ec1b4456f34fa073517c568d8b305cf1` | 10511 | 隔离输出下的新探针实际运行结果（已冻工件未被覆写） |
| Temp/m4_04_flash_review/out/round2/probe_i_global_rank.json | `52d138cc873183d988e3ed9b784d861fd76614793bf89f3a50a76b7ab6737f86` | 2706 | 全局名次独立重算（生产者窗口 vs 合法 64 项窗口） |
| Temp/m4_04_flash_review/out/round2/global_topk_membership.json | `89a3f6911e07c7dddfa47380a54f523828bba262fd354467aacf3feacef90a71` | 1608 | 两种全局窗口的 top-5 候选内命中判定 |
| Temp/m4_04_flash_review/out/round2/global_window64_detail.json | `c58596b9cef202e65eec7104c55651b1870e3743719a27a734ce25933f8b9ebd` | 2182 | 64 项全局窗口条目可映射性（未混入非业务 chunk） |
| Temp/m4_04_flash_review/out/round2/live_invariants.json | `1807c4ffd96a9c40a9e0e6c86d00c15465290cfb6adb4d5be8cf09900e871817` | 1157 | 实时不变项：dataset 计数/embedding id、ES 维度与实存向量长度 |
| Temp/m4_04_flash_review/probe_f.py | `0f6795ef91cf43793e00db0e5a9e3c45fd8e3a8c82a747e56d3d4eb46b375fe4` | 7412 | caller 级负控探针源码 |
| Temp/m4_04_flash_review/probe_g.py | `14106a8fb6e9fa0725b5ab4c16f4752d290a16f412e6c580026ac5c2f8eb0467` | 15017 | v3 指纹/回归核验探针源码 |
| Temp/m4_04_flash_review/probe_h.py | `0e89334d88516a4247e3e1984bbff99bc0ef598cf2c7a115cd9b4fa21da9c52e` | 5234 | 隔离重跑 + diff 围栏探针源码 |
| Temp/m4_04_flash_review/probe_i.py | `3c06dc14d7488b76ee57af33714ba2117b9199e346d9a605e335660cab4d5a8b` | 3853 | 全局名次重算探针源码 |
| Temp/m4_04_flash_review/probe_k.py | `598f8752dd1d23b67a0e81684f543d06fd2593a30cbfccad53f85aaa675656a9` | 1367 | 全局窗口 top-5 归属核验探针源码 |
| Temp/m4_04_flash_review/probe_l.py | `8a98e41a5cc5c5927badc6b09bb21a7bd0fce35e70d097e269cce3287f730de7` | 3034 | 实时不变项核验探针源码 |

## 9. 指纹（不可变执行物/来源/证据 + hold/取证历史本体；不含协调台账）

> 以下 fingerprints 为本审批者本机字节级实算 SHA256，为当前机器记录唯一权威；仅绑定不可变的执行物/来源/验证工件与 hold/取证历史本体；不绑定 root 动态台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md、root 尚未写出的 gate release 等未来可变体）；被替代版本以 fingerprints_superseded_identities 单独登记（当前权威值 + 被替代 sha + 字节是否可得）。

| 路径 | SHA256 |
|---|---|
| Temp/m4_04_flash_review/out/round2/caller_negative_controls.json | `3b298038e1d8f14e2a344ef6aa969da1d41ad8d56ee955125931c46189fb32e5` |
| Temp/m4_04_flash_review/out/round2/global_topk_membership.json | `89a3f6911e07c7dddfa47380a54f523828bba262fd354467aacf3feacef90a71` |
| Temp/m4_04_flash_review/out/round2/global_window64_detail.json | `c58596b9cef202e65eec7104c55651b1870e3743719a27a734ce25933f8b9ebd` |
| Temp/m4_04_flash_review/out/round2/isolated_probes/m4_retrieval_probes.json | `4db81bfe569a4231df7f0a69d11b6a32ec1b4456f34fa073517c568d8b305cf1` |
| Temp/m4_04_flash_review/out/round2/live_invariants.json | `1807c4ffd96a9c40a9e0e6c86d00c15465290cfb6adb4d5be8cf09900e871817` |
| Temp/m4_04_flash_review/out/round2/probe_g_v3_verification.json | `2481ece65dae3ff864aed4a5bf596829f44f2c97ca0102f0ca97a5dd572d40c5` |
| Temp/m4_04_flash_review/out/round2/probe_h_isolated_rerun_and_diff.json | `97724f391f6f1cbe30f431d61aa2a608b15dbe687ac6ae7caf90a9cc7e8f3c02` |
| Temp/m4_04_flash_review/out/round2/probe_i_global_rank.json | `52d138cc873183d988e3ed9b784d861fd76614793bf89f3a50a76b7ab6737f86` |
| Temp/m4_04_flash_review/out/round2/unknown_post_probe_reviewer.json | `84ff0edf92f0c212d5d02c858d4e6f68bf8ba892ab1f177fb792f5244c7de985` |
| Temp/m4_04_flash_review/patch_f.py | `e00bc1a1691a3c275d4fa46f37b24e94e06066d9137f339180ba47de1b95d64a` |
| Temp/m4_04_flash_review/probe_f.py | `0f6795ef91cf43793e00db0e5a9e3c45fd8e3a8c82a747e56d3d4eb46b375fe4` |
| Temp/m4_04_flash_review/probe_g.py | `14106a8fb6e9fa0725b5ab4c16f4752d290a16f412e6c580026ac5c2f8eb0467` |
| Temp/m4_04_flash_review/probe_h.py | `0e89334d88516a4247e3e1984bbff99bc0ef598cf2c7a115cd9b4fa21da9c52e` |
| Temp/m4_04_flash_review/probe_i.py | `3c06dc14d7488b76ee57af33714ba2117b9199e346d9a605e335660cab4d5a8b` |
| Temp/m4_04_flash_review/probe_j.py | `dfa1ae4776e3cc26f839fcc5682e2855ce934bca88fe7cfc2984818659ec540e` |
| Temp/m4_04_flash_review/probe_k.py | `598f8752dd1d23b67a0e81684f543d06fd2593a30cbfccad53f85aaa675656a9` |
| Temp/m4_04_flash_review/probe_l.py | `8a98e41a5cc5c5927badc6b09bb21a7bd0fce35e70d097e269cce3287f730de7` |
| Temp/m4_unknown_outcome_patch/baseline/m4_build_index.py | `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633` |
| Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch | `9d735e6d5b30f5e1cc4127c7076005a7e410a1850fabb03f0cd134a2454828b4` |
| Temp/m4_unknown_outcome_patch/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| docs/implementation/M4-03/execution_report.json | `a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2` |
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/execution_report.json | `769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1` |
| docs/implementation/M4-04/execution_report.md | `b665f21293cea9020b46341ddeeaccbe9d4b1f0441113428c94fab986f1639c9` |
| docs/implementation/M4-04/m4_corpus_verify_compat_rerun.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/m4_es_dim_probe.json | `b5175302595b6639c284ab5ac15238dd0f19a246303765300da9e89d86f455b9` |
| docs/implementation/M4-04/m4_index_build.json | `9d6d9b6b099253150be3721815fec32347af35413440668b555f1c9ab84acc0d` |
| docs/implementation/M4-04/m4_index_check.json | `09b93bd2805940bbe6b4b3c3d7b5156b80904edb442b7016f8988546fd553083` |
| docs/implementation/M4-04/m4_release_upgrade_record.json | `6861173fbe8d785af11e40d1f981876552e4d406cfa7c6d92521cbb935e6b7a8` |
| docs/implementation/M4-04/m4_retrieval_probes.json | `50751b38d8324df75ef985eb1ae52e98221828cf328a5a3bb1c8f6991b16f3f3` |
| docs/implementation/M4-04/publication_scan.json | `45a54b7e2feb7dd875a04822e002742b88868ac5731b617fe927f0cbd21ec0d0` |
| docs/implementation/M4-04/security_scan.json | `2907848d9e900ae3aec2a771864dacc5ffd1efe9b896c80e7bf97dd648e25789` |
| docs/implementation/M4-04/superseded/execution_report.v1.json | `11883ecf4ce07323db320747efde2738277bd812f47812d3b8520c7329960cb7` |
| docs/implementation/M4-04/superseded/execution_report.v1.md | `edde61aada4c6b75f1f50cfc51ae7fcf4d4c7f74ee8d44b9a00edbd07288089f` |
| docs/implementation/M4-04/superseded/execution_report.v2.json | `33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd` |
| docs/implementation/M4-04/superseded/execution_report.v2.md | `ee95c4aad5e1dcc97970472af1cdadb8d14a1fa0438c99537953cfa5cf752883` |
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26` |
| docs/implementation/M4-04/superseded_M4-03/superseded_index.json | `68cbceab6b3c69b7a53643ba85d3670d411fd89dbc3efbcf55adae2c18fb8104` |
| docs/implementation/M4-04/superseded_M4-03/superseded_index.pre_recovery_archive.json | `af13934b1a3afc436bdd080879565cefbe4ce2a8400613d9c65400fd49e863cf` |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21` |
| docs/implementation/M4-04/tools/gen_report_v2.py | `c2a606b651c2a90d3d9620d01447eb8c0cece614db7d7a155b9c09d1b0ffe197` |
| docs/implementation/reviews/M4-03_review.json | `84b807195ee62098b414fa124af653ef26c4069995c361fd35e76671669af765` |
| docs/implementation/reviews/history/M4-04_review_1.json | `ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57` |
| docs/implementation/reviews/history/M4-04_review_1.md | `01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731` |
| docs/implementation/runtime/M4-01_llm_readonly_audit.json | `563a7dee0bc7aaef48772541bdd1748c29e12805bf21e1bbe70f21b713fada9d` |
| docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json | `aeb45271b3956fa5ec2ce47390ae4fb69243abf3e4fe4e2316dac3fb405cb3e2` |
| docs/implementation/runtime/M4-03_pro_completion.json | `18c5c3b0c53a56008aba65370279ee8febd3e4c5f9dad7084a7a15e5f2469742` |
| docs/implementation/runtime/M4-03_pro_dispatch.json | `de472f7310b2a442d9d9138ed213e1728f3f42bddf1c5e5be9028b426d397430` |
| docs/implementation/runtime/M4-04_flash_review_dispatch.json | `a361ebfe8a0cf5fb3c363858e4ee8d9b1eb6381bf7303eda50db973a45477b39` |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json | `40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6` |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.observation.json | `3191d220b966528953cb9c7f8ada69b4c282ba2e361a803d83be1b6ad4be20d5` |
| docs/implementation/runtime/M4-04_root_gate_hold.json | `bad68d52d9fe56e1e24d5f9ad32c1ab292b2d9b93eaf2a325d6e975c0b222dcf` |
| docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` |
| docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json | `92616b9d5f5dc30983a6262a2e7032a0a873eabc9418c6a8c4d289c8c5545f93` |
| docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| docs/implementation/runtime/M4_sdk_timeout_counterexample.json | `a5cbc25bc93cc0803925973649a943ef0ebc3fb3503836d006af0f796a8e3f78` |
| docs/implementation/runtime/M4_semantic_label_adoption.json | `0f1eb52ce1870711ea6a870ad2691580ee2cc8819f23942b21a08de4bf3a79bc` |
| docs/implementation/runtime/M4_semantic_label_support/cases.json | `f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8` |
| docs/implementation/runtime/M4_semantic_label_support/support_manifest.json | `ebaddd80d8f19319c06ac94e709869ee9b428a4a2ed7b4d345eb6fb9bca781b6` |
| docs/implementation/runtime/M4_unknown_outcome_patch_support.json | `2c3c06a9a913da958d59643d69b6a384fc422db79fda24e8e08f98f1864ed2b6` |
| docs/implementation/runtime/M4_unknown_post_counterexample.json | `9ec1230288ab44429a020f9ce87f33502612d70d1573e07871545e3ff6616446` |
| docs/implementation/runtime/M4_unknown_post_probe_before_fix.json | `01256528f82a9a472e875ccc39706589bdfe54e278e10cdbd91dee942a348cff` |
| knowledge/generated/m4/release/backups/index-00000001/backup_manifest.json | `5f130b50b76cf0f2146874c06408be578df9ee99e3f6517c8fd3e1656ce9f9c5` |
| knowledge/generated/m4/release/backups/index-00000002/backup_manifest.json | `2f596f90c67634deb4c0f087fcc1bbea13ddaaff1f95d218ff0c335651517efd` |
| knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json | `57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73` |
| knowledge/generated/m4/release/corpus_gate.json | `8ec8b92247528e4d86be218159ee395fdb74efcaeb4ac50c493f57740f63f131` |
| knowledge/generated/m4/release/corpus_journal.json | `297a52d02bf840b3480ae520fd199300d54376e777d44a4452d159b963a5f89f` |
| knowledge/generated/m4/release/corpus_pointer.json | `041e9616f379593d5a9af231942708b5b5eff84aa75211e06f489fbcf328efd0` |
| knowledge/generated/m4/release/index_gate.json | `a7cc5b5cbcb3730f06a844328b64cf98e29ce3aaa01d1ec7940b0030e04351ce` |
| knowledge/generated/m4/release/index_journal.json | `a302b84feb393b588b98d7540755a8dec311685d473691c3e70885edb30a7c49` |
| knowledge/generated/m4/release/index_pointer.json | `1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1` |
| knowledge/generated/m4/release/manifests/corpus__9b660bc6.json | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| knowledge/generated/m4/release/manifests/index__b80e9cc0.json | `daf24bbc79b8b4ed525721f450eade008ca9b797c4e667b9c27a6355394762fc` |
| ops/dsh/m4_unknown_post_probe.py | `70387874c3f938a252c33a40bad994527f3cceed7c6d384be6aa5abd4c154698` |
| scripts/indexing/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` |
| scripts/indexing/m4_es_dim_probe.py | `c434390856dc284c76dca5a04b65c64d0e28f579ae02e58ab2004d35f78a0ae4` |
| scripts/indexing/m4_retrieval_probes.py | `e794bf1e27a703c49cf600870c395bdd3cf5b54c3b1cef91b217e225dc1c70f6` |
| services/m4_corpus_client.py | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` |
| services/m4_ragflow_transport.py | `966c7387f6e6b05fe9201817b289eb815a35327f6ffb6f14cf5430d2549aa74f` |
| services/m4_release.py | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` |
| services/review_index.py | `9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce` |
| services/review_retrieval.py | `b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a` |
| tests/m4/test_index_unknown_outcome.py | `53c28addf7508e77765d839bde405791cc815bfad90928992d8c346a5996ffa9` |

### 被替代版本登记

| 路径 | 当前权威 sha256 | 被替代 sha256 | 字节是否可得 |
|---|---|---|---|
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` | 是 |
| scripts/indexing/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` | `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633` | 是 |
| docs/implementation/M4-04/m4_retrieval_probes.json | `50751b38d8324df75ef985eb1ae52e98221828cf328a5a3bb1c8f6991b16f3f3` | `96255098aabc1b75126e0b5ffb0861c1b12213cddae413191493a014722df8a9` | 否 |
| docs/implementation/M4-04/execution_report.json | `769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1` | `33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd` | 是 |

## 10. MD/JSON 一致性

- M4-04_review.json 与 M4-04_review.md 由同一生成器同源产出；JSON 为唯一权威，MD 为人读视图；verdict/review_id/checks/closures/findings/fingerprints 逐项一致。本记录自身 MD↔JSON 一致（第 1 轮 R1-38 的做法已沿用）；被审对象 v3 报告的 MD↔JSON 不一致处记于 NB-10。

