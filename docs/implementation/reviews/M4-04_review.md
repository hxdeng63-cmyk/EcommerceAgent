# M4-04 独立审批记录 · 第 3 轮（M4-04-review-3）

- review_id：`M4-04-review-3` ｜ item：`M4-04` ｜ **verdict：`pass`**
- 审批时间：2026-12-04T21:05:21+08:00（当前机器记录唯一权威）
- 绑定执行报告：`docs/implementation/M4-04/execution_report.json` SHA256=`5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af`（40134 bytes，report_version=5）
- 审批者：独立原生 DSH 审批者（flash；非执行者；不派任务）｜ job=`hub-4-mx8nlmim` ｜ session=`session-c9a91352-103b-478c-a518-ab15f31a471b` ｜ tier=flash ｜ model=MiniMax-M3.1-Flash ｜ provider=yijing
- 执行者（origin 收据）：job=`hub-2-mx8hm9eq` ｜ session=`session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` ｜ tier=pro ｜ model=glm-5.3-flash ｜ provider=yijing（03 同会话续办，当前 closed turn6）
- 前轮历史：review-1（changes_requested，绑定 33a59a31…）原字节 `ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57`；review-2（changes_requested，绑定 769c3fad…）原字节 `1617b7cff75c51c9b71e2897a327c0ac1ed0d298e6ad7ccf1082374265f9286b`（均未倒改）

## 1. 判定

pass = M4-04 当前版本（docs/implementation/M4-04/execution_report.json SHA256=5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af，report_version=5）在本阶段范围内（候选约束业务索引的构建/发布/回退 + 候选内语义检索 + 传输有界化 + 变更型 POST 未知结局处理）通过。**本轮唯一阻断 B-03 与唯一非阻断 NB-10 均经审批者独立实测确认已真实解决，无新阻断**：（a）B-03：生产探针已改为【单一合法请求 top_k=64, page=1, page_size=64】取全局窗口（源码行 103-112），彻底撤销『两次 32 项独立 ANN 分页拼接 → 名次 >64』的推法；未命中一律写『未出现在本次64项全局窗口』并附 window_snapshot_caveat（ANN 近似/窗口快照依赖，不外推严格全局名次）；冻结工件 sha e1f471cd…/11091B 内 scope_top5 位置为实际返回值 [15,20,22,23,『未出现在本次64项全局窗口』]、interference count=12、max 0.5707178802511215 > min scope 0.5127466165293569、candidates_in_global_top5=0，全文无 '>64' 标签；审批者本轮亲自以同一 query/同阈值/同权重发出一条合法 64 项请求独立复算：返回 64 条且全部可映射到业务 review_key，5 个 scope 目标位置实测 [15,20,22,『未出现在本次64项全局窗口』,『未出现在本次64项全局窗口』]（3/5 在窗内），与第 1 轮（15/20/22/23/∉前64）、第 2 轮（15/20/22/未入前64/未入前64）、生产者冻结件（15/20/22/23/未出现）四组互异 —— 正是新披露的窗口快照依赖，且与旧『>64』断言直接矛盾，进一步印证 B-03 指向的伪影已被撤销；排他证据三腿由审批者独立复测全部成立：同 query/top_k=5/page_size=5/阈值权重下全库 top-5 命中候选内 0 条、候选约束检索返回 5 条非空、窗口内实测 13 条候选外干扰严格强于 scope 目标最低分（max 0.5707731 > min 0.5127393） → 服务端 ANN knn.filter 预过滤（非全库 TopK 后相交）；名次仅作辅助。『102』在报告/工件/MD 三处均为『候选外 late 评论数量』口径，无任何『102 条已测更高相似』表述。（b）NB-10：MD 已由当前 JSON 同源派生——MD 版本行渲染 report_version=5；G4 位置行、干扰计数行、探针工件 sha、B-01 状态句与 JSON 逐项一致；MD 不再含『尚未找到原字节/待 root 取证』旧句，改为『B-01（已关闭）』并指向 archive alias（runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json → 7c9c74e4…）；全部 36 条内嵌 path→sha/bytes 逐件机械实算 0 不符 0 缺失、无自指，pre-scan→报告→post 绑定链指向当前真实 sha。（c）前轮 B-01/B-02 与 root 的 ROOT-M4-04-POST-UNKNOWN 关闭结论按 source SHA 不变复用并经本轮核验：重建件仍精确等于 03 review 绑定的 7c9c74e4…/2113B；生产 builder 仍为 4c9ffd2e…（与本审批第 2 轮亲自跑过的 3 case root 探针 + 9 项 caller 负控所针对的源码逐字节相同），故 caller 语义结论继续适用，无需重跑；root hold（bad68d52…）与原失败证据（01256528…、9ec12302…）字节未改写。不变项回归通过：索引 identity/dataset/doc/chunk/pointer/gate/journal/binding/manifest 与第 2 轮逐字段一致；核心检索服务（review_retrieval b05859fe…）、索引消费（review_index 9a160faf…）、transport（966c7387…）字节未变；已批 corpus（575822ec…）与 03 侧 v2 注册表/指针零改动；root 冻结 20 个 silver 标签与 expected 未变（f3d58527…/ebaddd80…）；上游保护基线 62/62 零漂移；本轮变更面凭据精确值零命中。本轮未重走 800 doc 遍历、未重嵌、未重建 KB、未重复全套 102 测试（按 root 指示，仅做必要回归 + 少量实调）。**本 pass 仅限当前 M4-04 阶段**：不代表 root 的 gate hold 已解除（hold 仍 flag true，解除与 release 由 root 自行出具）、不代表 M4-05/06 的综合业务报告与人工 Recall 成绩、不代表 G4 业务放行、不代表全项目完成；不表示 reranker / metadata_condition 可用（未配置 / inconclusive，均未使用）。

## 2. 本轮范围项的关闭结论（各自独立核验）

| id | 来源 | 状态 | 关闭依据（审批者独立核验） | 残余说明 |
|---|---|---|---|---|
| B-03 | M4-04-review-2 | **closed** | 审批者本轮独立核验（非复述执行者）：①源码已改为单一合法请求 top_k=64/page=1/page_size=64，不再存在两次 32 项独立 ANN 分页拼接；②冻结工件内位置为实际返回值 [15,20,22,23,『未出现在本次64项全局窗口』]，全文无 '>64' 标签，含 window_snapshot_caveat；③审批者亲自发出一条合法 64 项请求独立复算，位置 [15,20,22,未出现,未出现]（3/5 在窗内），与第 1/2 轮及生产者件四组互异 → 旧 '>64' 断言确为两请求拼接伪影且已撤销；④排他证据三腿由审批者独立复测成立（全局 top-5 候选内 0 条 / scope 非空 5 条 / 窗口内 13 条候选外干扰严格更强），G4 结论不受名次表述影响；⑤g4_ok 已不含名次条件，名次仅作辅助且标注 ANN/窗口快照依赖。 | 窗口快照依赖已被披露但不可消除（ANN 近似 + 全库窗口上限 64）；名次在不同请求下会漂移，属客观性质，已由报告显式标注。 |
| NB-10 | M4-04-review-2 | **closed** | 审批者逐项比对：MD 由当前 JSON 同源派生（版本行渲染 report_version=5；G4 位置行、干扰计数行、探针工件 sha e1f471cd…、B-01 状态句与 JSON 逐项一致）；MD 已无『尚未找到原字节/待 root 取证』旧句，改为『B-01（已关闭）』并给出 archive alias（runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json → 7c9c74e4…），current c0c60a19… 保留；全部 36 条内嵌 path→sha/bytes 逐件实算 0 不符 0 缺失、无自指；pre→报告→post 绑定链指向当前真实 sha。 | 残留少量 'v3' 字样（review_status 字符串、JSON 键 g4_contrast_v3、MD 小节标题）属标签卫生，见 NB-17。 |
| B-01 | M4-04-review-1 | **closed (carried, source-SHA re-verified)** | 按 root 指示核 SHA 复用：重建件 7c9c74e4…/2113B 仍精确等于 M4-03 review 绑定值；root 注解 aeb45271…、重建报告 92616b9d…、当前 03 工件 c0c60a19…、台账 68cbceab…、早期 ledger 归档 af13934b…、03 报告 a2b3482c…、03 review 84b80719… 全部与第 2 轮记录全等。 | 历史绑定须经 root 明确的 archive alias 取证（原件存储副本确未找到）。 |
| B-02 | M4-04-review-1 | **closed (carried, source-SHA re-verified)** | 按 root 指示核 SHA 复用：当前报告内嵌指纹全部现算（36/36 相符），/retrieval/probes/file 现绑 e1f471cd…/11091B；v1 陈旧值 08ed4536…/8189 仅作历史标识。 | 无。 |
| ROOT-M4-04-POST-UNKNOWN | root（stage gate hold） | **closed on technical scope (carried)** | 被审生产 builder 仍为 4c9ffd2e…（与第 2 轮本审批者亲跑 3-case root 探针 + 9 项 caller 负控所针对的源码逐字节相同）→ 第 2 轮结论继续适用；root 探针 70387874…、原失败证据 01256528…/9ec12302…、hold bad68d52… 均未改写。 | root 的 hold 仍 flag true；解除与 release 由 root 以其自身 probe 另行出具，本审批不代为放行、未改 hold 字节。 |

## 3. 阻断缺陷

**无**（本轮未发现任何阻断缺陷；前轮唯一阻断 B-03 已实测关闭，未产生新的阻断项）。

## 4. 非阻断项

| id | 类别 | 结论 | 为何不阻断 | 建议 |
|---|---|---|---|---|
| NB-17 | 版标/标签卫生 | v5 报告内仍残留三处『v3』字样：①JSON review_status 字符串『…复审 v3…』（其 MD 行为同源派生）；②JSON 键名 retrieval.g4_contrast_v3；③MD 小节标题『G4 反例 v3（真实对照实测）』与『B-02：v3 全部内嵌指纹改为生成期现算』。权威字段 report_version=5 正确且 MD 版本行由其渲染；这些字样不承载任何证据断言（其下数值均为 v5 实测）。 | 纯标签卫生；按 root 指示本轮只说明，不倒改旧 review 字节，也不构成任何事实错误。 | 下一版把 review_status 与小节标题改为不绑定具体版号的中性表述（或随 report_version 渲染）。 |
| NB-18 | 引用可追溯性 | v5 报告 retrieval.g4_contrast_v3.reviewer_corroboration.source 写作『docs/implementation/reviews/M4-04_review.json（M4-04-review-1，不可变；R1-26）』；该路径当前承载的是第 2/第 3 轮内容，第 1 轮不可变字节现已归档于 docs/implementation/reviews/history/M4-04_review_1.json。所引 R1-26 的实测数值本身正确（全局 top5 候选内 0、scoped top5 返回 5、干扰 0.5707/0.5679/0.5679 > scope 0.5184..0.5127）。 | 仅引用路径陈旧，数值与结论无误；不可变副本已按要求归档且 sha 可核。 | 把该 source 指向 history/M4-04_review_1.json（并附其 sha），使『不可变』声明与实际路径一致。 |
| NB-19 | 工件绑定完整性 | docs/implementation/M4-04/m4_index_check.json 已于 16:09 只读 --check 重跑（当前 sha 09b93bd2805940bbe6b4b3c3d7b5156b80904edb442b7016f8988546fd553083，内容仍为 mapping_active=true / mapping_keys=800 / 业务 dataset 800 doc 800 chunk / probe KB 2 doc 3 chunk / all_ok=true），但当前 v5 报告的 36 条内嵌 path→sha 中未包含该文件 → 该工件未被任何 path↔sha 绑定。 | 其内容为已绑定事实（800/800、probe 2/3）的子集，不影响任何结论；仅属可追溯性缺口。 | 在下一版把它纳入 path↔sha 绑定表。 |
| NB-20 | 方法学（承接 review-2 NB-11） | ANN 近似使全局窗口内容跨请求漂移：本轮四组实测互异 —— 审批者第 1 轮 15/20/22/23/∉前64、第 2 轮 15/20/22/未入前64/未入前64、生产冻结件 15/20/22/23/未出现、审批者本轮 15/20/22/未出现/未出现。 | 属 ANN 检索固有性质，非实现缺陷；报告已以 window_snapshot_caveat 显式标注窗口快照依赖，且名次仅为辅助证据。 | 保持『名次仅辅助 + 窗口快照依赖』标注；任何对外结论只引用三腿排他证据。 |
| NB-21 | 补丁取证链（承接 review-2 NB-12） | 补丁 diff 文件 Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch 磁盘实测 sha 9d735e6d… 与支持稿声明 7b1294b3… 不符（生产者已如实披露）；采用路径不依赖 diff（patched_copy 与生产同件 4c9ffd2e…、baseline 92009f7f… 与 review-1 绑定值全等）。 | 语义围栏已由第 2 轮独立 difflib 确认，且本轮 builder 字节未变，结论继续适用。 | 维持以 baseline/patched_copy 双件 + 独立 diff 为准。 |
| NB-22 | 审计轨迹（承接 review-2 NB-13） | 已发布 index_journal.json 的 steps 仍为空数组（已发布态不回改；新发布才传 steps）。 | 读者协议与 seq 单调性前两轮已实测有效，发布序列证据依赖 pointer seq + 写前快照。 | 维持『已发布不回改』原则。 |
| NB-23 | 授权面可核性（承接 review-2 NB-14） | Doris 4.1.5 SHOW GRANTS 仍只返回 principal 行、不暴露表级权限位，M4 app 无基表权限在授权位粒度仍不可机器复核；替代核验：账户集合未新增；读路径凭据解析器 services/m4_corpus_client.py 字节 e9a52369… 与 02/03 基线全等；本轮唯一写路径仍沿用既有 root/ETL 路径。 | 无证据显示权限扩大，仅可核粒度受限。 | 如需位级证明，用 root 会话读 __internal_schema 或以 commerce_app 做基表写尝试（预期被拒）并留存审计。 |
| NB-24 | 历史记录时效（承接 review-2 NB-15） | 第 1 轮 M4-04-review-1 的 B-01 含『字节不可复原』表述，已被 root 的精确字节重建取代；前两轮 JSON/MD 原字节按不可变历史保留（history/M4-04_review_1.*、_2.*），不倒改。 | 历史记录按要求原字节保留；时效更正由 review-2/3 登记。 | 后续对 03 的取证统一走 root 明确的 archive alias（runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json → 7c9c74e4…）。 |
| NB-25 | 范围纪律 | 本轮按 root 指示只做必要回归 + 少量实调：未重走 800 doc 遍历、未重嵌、未重建 KB、未重复全套 102 测试；复用条件以 SHA 满足（builder 4c9ffd2e…、核心检索服务 b05859fe…、索引消费 9a160faf…、transport 966c7387…、release 三件套与绑定、语料 575822ec…、silver 两件、上游 62 件基线全部零漂移）。 | 被审源码本轮仅探针 G4 段与报告/MD 变化，检索与构建实现未变，复用有效。 | 若后续再改检索实现或索引构建路径，须重跑受影响的最小必要回归并重新绑定。 |

## 5. 本轮独立核验项（checks）

| id | 核验项 | 方法 | 证据 | 结论 |
|---|---|---|---|---|
| R3-01 | 绑定当前执行报告版本（实读实算） | 字节级实算 docs/implementation/M4-04/execution_report.json 的 SHA256/长度，与 root 交付值比对；读 JSON 唯一整数 report_version | 实算 5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af / 40134 bytes，与 root 交付 5405018a…3e6af 一致；JSON report_version=5（唯一权威整数），MD 版本行由其渲染为『报告版本：**5**』；MD 65e50de0c93a9a1e83cf493b30effcfe88cfcfa6993db3327cd0458e6aa1e02e / 6077 bytes | **pass** |
| R3-02 | 前两轮评审历史保留为不可变字节 | 把第 1/2 轮 JSON/MD 复制到 reviews/history/ 后实算，与其归档时记录的 sha 比对 | history/M4-04_review_1.json ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57（记录 ddb2f54f… 全等）、_1.md 01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731（记录 01c96b74… 全等）、history/M4-04_review_2.json 1617b7cff75c51c9b71e2897a327c0ac1ed0d298e6ad7ccf1082374265f9286b（记录 1617b7cf… 全等）、_2.md e27e7fa0bc74d642adfffe1317ae637ab0552182ac6e5ca5c9e1085a9db1a2cb（记录 e27e7fa0… 全等）→ 前轮结论原字节零改动，未倒改、未纠正版标 | **pass** |
| R3-03 | 【B-03 关闭核验·源码】生产探针不再用两次 32 项独立请求拼接推出名次 | 读 scripts/indexing/m4_retrieval_probes.py 当前 sha 的 G4 段全文 | 脚本 sha 339a4230e1cfdd3e158dc62eec116abf92dde786ebb4e33f35279950ee25fc60：第 105-107 行为【单一请求】window64 = retrieve(top_k=64, page=1, page_size=64)（注释明写『单一合法请求…不做多请求拼接』）；第 108-112 行 pos_by_chunk 由该单次返回直接编号，未命中写 NOT_IN_WINDOW=『未出现在本次64项全局窗口』；字段名 position_in_this_global64_window；第 147-149 行 window_snapshot_caveat 声明窗口快照/ANN 近似依赖；g4_ok（第 118-124 行）已不含任何名次条件（排他证据三腿为全局 top-5 候选内 0 条 + scope 非空 + 干扰相似度实测更强）→ 旧『>64』推法已彻底移除 | **pass** |
| R3-04 | 【B-03 关闭核验·冻结工件】工件内为实际返回值，且全文无 '>64' 标签 | 读 docs/implementation/M4-04/m4_retrieval_probes.json（冻结件）的 G4_counterexample 段并实算其 sha/bytes | 冻结件 sha e1f471cd141fe415358f6474555efe33a62df57960456f60271a088f5e8bd5f7 / 11091 bytes：scope_top5 的 position_in_this_global64_window = [15, 20, 22, 23, 『未出现在本次64项全局窗口』]；candidates_in_global_top5=0；interference_late_outside_candidates_count=102（数量口径）；interference_stronger_measured=(count 12, max 0.5707178802511215, min_scope_target 0.5127466165293569)；含 window_snapshot_caveat；全文检索无 '>64' 标签、无 global_rank 字段 → 与旧伪影表述彻底分离 | **pass** |
| R3-05 | 【B-03 关闭核验·审批者独立单请求复算】 | 审批者亲自发出一条合法 64 项请求（top_k=64,page=1,page_size=64，同 query/同阈值/同权重），独立编号 scope 目标位置 | 本次窗口返回 64 条、distinct=64，且 64 条全部可映射到业务 review_key（unmapped=0，未混入非业务 chunk）；5 个 scope 目标位置实测 [15, 20, 22, 『未出现在本次64项全局窗口』, 『未出现在本次64项全局窗口』]（3/5 在窗内）。与第 1 轮本审批者实测（15/20/22/23/∉前64，4/5 在前 64）、第 2 轮实测（15/20/22/未入前64/未入前64，3/5）、生产者冻结件（15/20/22/23/未出现，4/5）四组互异 → 证实『名次随 ANN 窗口快照漂移』，且与旧『>64』断言直接矛盾；新表述『未出现在本次64项全局窗口』与实际返回一致、不外推 | **pass** |
| R3-06 | 【B-03 关闭核验·排他证据三腿】由审批者本轮独立复测 | 同 query『pedido atrasado, não recebi minha encomenda』，threshold=0.2 / vector_similarity_weight=0.3 / page=1，分别跑全库 top_k=5 与候选约束检索，并统计窗口内候选外干扰相似度 | 腿1 全库 top-5（0.5707/0.5680/0.5679/0.5286/0.5224）命中候选内评论 = 0 条；腿2 候选约束检索返回 5 条非空（0.5184/0.5155/0.5144/0.5139/0.5127）；腿3 本次 64 项窗口内实测 13 条候选外干扰严格强于 scope 目标最低分（max 0.5707731 > min scope 0.5127393）；候选外 late 评论数量 = 102。三腿全部成立 → 服务端 ANN knn.filter 预过滤（非全库 TopK 后相交）结论独立坐实，名次仅作辅助 | **pass** |
| R3-07 | 『102』计数口径纪律（禁止『102 条已测更高相似』） | 对 v5 报告 JSON、MD 与冻结工件做字符串与字段级扫描 | 报告 JSON：未出现『102 条…更高相似』类表述；MD：同；工件：interference_late_outside_candidates_count=102 且附 interference_similarity_note『候选外 late 评论为数量口径；相似性对照见 interference_stronger_measured』；报告另有 counting_discipline 明文『102 为候选外 late 评论数（数量口径）；相似性主张仅由实测对照支撑，不再以推断替代』→ 口径更正到位 | **pass** |
| R3-08 | 【NB-10 关闭核验·MD 由当前 JSON 真派生】 | 逐项比对 MD 与当前 JSON 的版本行、G4 位置行、干扰计数行、探针工件 sha、B-01 状态句；并扫描 MD 是否残留旧句 | MD 版本行『报告版本：**5**…由 JSON 单一整数 report_version 渲染』；MD G4 行『本次64项全局窗口位置 [15, 20, 22, 23, 未出现在本次64项全局窗口]（窗口快照，ANN 近似；名次仅辅助）』== JSON g4_contrast_v3.measured.scope_top5_window_positions；MD『count=12（max 0.5707 > min scope 0.5127）』== JSON interference_stronger{count:12,…}；MD『检索探针工件现算绑定 sha=e1f471cd…』== JSON probes.file.sha256=e1f471cd…；MD B-01 行为『已关闭 + archive alias…7c9c74e4…』== JSON B_01_response.status=closed_with_recovery_provenance；MD 全文已无『尚未找到原字节/待 root 取证』→ NB-10 关闭 | **pass** |
| R3-09 | 当前报告内嵌 path→sha/bytes 全部现算、无陈旧绑定、无自指 | 解析 v5 JSON 中全部含 sha256+path/file(+bytes) 的节点，逐件对磁盘实算；再检查是否指向报告自身 | 36 条全部实算相符（mismatch=0、missing=0）；其中 /retrieval/probes/file = e1f471cd…/11091B、/deliverables/.../m4_retrieval_probes.py = 339a4230…、/review_response/B_02_response/probes_file_now = e1f471cd… 三处均与磁盘一致；无任何节点指向 execution_report.json 自身 → 无自指、无陈旧绑定 | **pass** |
| R3-10 | pre→报告→post 扫描链绑定当前真实字节 | 读 security_scan.json / publication_scan.json 并核对其中绑定与磁盘实算 | publication_scan sha df89d617cee5b16d08d8b8359ab45d18db85f453d926a372d955e00396c0f5a3：report_binding.execution_report.json=5405018a…（== 当前报告实算）、execution_report.md=65e50de0…（== 当前 MD 实算）；pre_scan_binding.security_scan.json=f5c05293…（== 当前 security_scan 实算）；findings_count=0（两件均 0）；post 绑定不含自身引用；pre-scan 仍标注 covers_final_report=false（如实） | **pass** |
| R3-11 | v1..v4 报告按字节归档且与前轮绑定一致 | 实算 superseded/ 目录各归档件 | v1 11883ecf…、v2 33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd（== M4-04-review-1 绑定值）、v3 d4544d29…、v4 769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1（== M4-04-review-2 绑定值）→ 全部按字节保留，无覆盖 | **pass** |
| R3-12 | 【复用核验】B-01/B-02 关闭依据件 SHA 不变（复用 review2 结论） | 实算 root 注解 / 重建报告 / 重建字节 / 当前 03 工件 / 台账 / 03 报告 / 03 review | root 注解 aeb45271…、重建报告 92616b9d…、重建字节 7c9c74e4…（2113B，仍精确等于 03 review 绑定值）、当前 M4-03/m4_corpus_verify.json c0c60a19…（原样保留）、台账 68cbceab…、早期 ledger 归档 af13934b…、03 报告 a2b3482c…、03 review 84b80719…、corpus manifest 575822ec… → 与第 2 轮记录全等，B-01/B-02 关闭结论继续成立（按 root 指示核 SHA 复用，不重复取证） | **pass** |
| R3-13 | 【复用核验】ROOT-M4-04-POST-UNKNOWN：被审 builder 字节未变 → 第 2 轮亲测负控结论仍适用 | 实算生产 builder 与 root 探针/原失败证据/hold 文件；与第 2 轮本审批者亲自跑过的 sha 比对 | scripts/indexing/m4_build_index.py = 4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9（== 第 2 轮亲跑 3-case root 探针 + 9 项 caller 负控所针对的源码，逐字节相同）→ 第 2 轮结论继续适用；ops/dsh/m4_unknown_post_probe.py 70387874…、M4_unknown_post_probe_before_fix.json 01256528…、M4_unknown_post_counterexample.json 9ec12302…、M4-04_root_gate_hold.json bad68d52…（1745B）均未改写；hold 仍 blocking_for_root_release=true（解除属 root，本审批不代为放行） | **pass** |
| R3-14 | 索引 identity / dataset / doc / chunk / release 三件套未变 | 实算 release 三件套与归档/绑定件并读 pointer 内容（不重走 800 doc 遍历） | pointer sha 1dd2efcd…（== 第 2 轮实算值，逐字段一致：release_seq=2、state=released、index_version=b80e9cc0…、corpus_version=9b660bc6…、binding 57ab2c07…、manifest daf24bbc…、expected_counts={800/800/800}、released_at=2026-12-04T14:58:12+08:00）、index_gate a7cc5b5c…、index_journal a302b84f…、index manifest daf24bbc…、binding 57ab2c07… → 索引 identity 未因本轮 report/probe-only 修改而变化，无重嵌、无重建 KB | **pass** |
| R3-15 | 核心检索服务 / 索引消费 / transport / 语料与 03 侧零改动 | 实算 services/review_retrieval.py、services/review_index.py、services/m4_ragflow_transport.py、corpus manifest、03 v2 注册表与 corpus 指针三件 | review_retrieval b05859fe…（== 第 2 轮）、review_index 9a160faf…（==）、transport 966c7387…（==）、corpus manifest 575822ec…、03 v2 schema/metrics 注册表 70f6318b…/ca51c089…、corpus pointer/gate/journal 041e9616…/8ec8b922…/297a52d0… → 全部与前轮一致，核心服务与已批语料未被本轮改动 | **pass** |
| R3-16 | root 冻结的 20 个 silver 标签与 expected 未变 | 实算 runtime/M4_semantic_label_support/cases.json 与 support_manifest.json，与 adoption 登记值比对 | cases.json f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8 == adoption 登记值；support_manifest.json ebaddd80d8f19319c06ac94e709869ee9b428a4a2ed7b4d345eb6fb9bca781b6 == 登记值；v5 报告声明不改/不使用 20 silver labels → 标签与 expected 未被本功能反例改动 | **pass** |
| R3-17 | 上游保护基线 62/62 零漂移 | 按 runtime/M4_pre_dispatch_protected_hashes.json 的 files+D06+D07 指纹逐件实算 | checked=62、mismatch=0、missing=0（与第 1/2 轮同值） | **pass** |
| R3-18 | 本轮变更面凭据零泄露 | 进程内读取 .env / rawflow/.env / deploy/doris/.env.local 与 ES 容器 Env 的 7 项注册秘密，扫描 11 个本轮变更/新增面文件 | 精确秘密值命中 = 0（各文件均无命中）；秘密值零打印、零落盘 | **pass** |
| R3-19 | 新检索探针脚本以隔离输出实际运行（未覆写已冻产物） | monkeypatch REPORT_DIR 至 Temp 隔离目录后实际运行 scripts/indexing/m4_retrieval_probes.py（sha 339a4230…） | exit=0、all_ok=true；已冻工件运行前后 sha 均为 e1f471cd…（未覆写）；隔离产物 sha 1c13ddec…；本次隔离运行的 G4 位置 [15, 20, 22, 『未出现在本次64项全局窗口』, 『未出现在本次64项全局窗口』]、candidates_in_global_top5=0、候选外 late 计数=102、干扰更强 count=13（max 0.5708060 > min scope 0.5127112）、无 '>64' 标签、caveat 在位；P1_zh/P1_pt/N3/ONE_KEY_PER_DOC/N1 皆 true、注入 0 命中 → 脚本行为与冻结件同构，且与审批者独立实测互证 | **pass** |
| R3-20 | 21 项关键执行物零漂移（审批者未改动执行物/结果） | 对 03 已批件、hold/原反例、注解/重建件、builder、核心服务、release 三件套、绑定、corpus manifest、silver 两件逐件比对第 2 轮记录值 | checked=21、drift=0、missing=0 → 本轮除当前报告/MD、探针脚本与探针工件、只读 --check 记录、归档与生成器外，未触碰任何被审执行物 | **pass** |

## 6. 治理结转

- root gate hold（ROOT-M4-04-POST-UNKNOWN）仍 flag true（runtime/M4-04_root_gate_hold.json sha bad68d52…，blocking_for_root_release=true）——仅因 04 最终门禁待 pass；本审批给出技术面关闭结论但**不代 root 解除 hold**，未改 hold 字节；解除与 release 由 root 自行出具。
- G4 业务放行属 root；本审批只核技术前提（候选约束检索的过滤位置为服务端 ANN knn.filter 预过滤），不产出业务综合结论。
- root 冻结的 20 个 silver 性能标签（cases.json f3d58527… / support_manifest.json ebaddd80…）本轮未使用、未改动、未评价；其 expected 不得因本功能反例调整。
- 协调台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md、root 尚未写出的 gate release）不进入本轮指纹。
- 前两轮 M4-04-review-1/2 的 JSON/MD 原字节已归档为不可变历史（ddb2f54f…/01c96b74…、1617b7cf…/e27e7fa0…），本轮不倒改、不纠正版标。
- root 指出的版标问题（上一版实际 report_version=4 而 review-2 标为 v3）已在本记录 version_label_note 说明：绑定 SHA 正确、版标为笔误，以 JSON 字段为准。

## 7. 未核验 / 不在本阶段范围

- M4-05/06 的综合业务报告与人工 Recall 成绩（本阶段不要求，未做、未冒称）。
- reranker 未配置未使用；metadata_condition 判定 inconclusive 未使用；translation/topics 未做。
- 检索覆盖率仍仅『已索引候选范围』口径，非全库 TopK；未做人工 Recall。
- 全局窗口上限 64（服务端 rerank_candidates_count(64) ≥ page×page_size 约束）；knn_top_k ∈ [1,2048]；top_k 是 knn_top_k 合法 alias（官方 handler/dataset.go:1153-1155/1316-1325、service/dataset/search.go:67-77）。
- Doris 表级授权位未能在本轮机器复核（SHOW GRANTS 不暴露），见 NB-23。
- 未重做 800 条 embedding、未重建 KB、未复现 index run1 中间态（run1 明细已被 run2 覆写，前轮已披露）。
- 全套 102 项测试本轮未重跑（按 root 指示）：结论沿用第 2 轮实跑 + 本轮测试文件 sha 复用（test_index_unknown_outcome.py 53c28add…、test_transport_fake.py 9df4d2f4…、test_transport_unit.py f27a5c94…、test_corpus_release.py df5e0e3d… 均未变）。
- root 的 hold release 本体尚未写出，故不在本轮指纹中。

## 8. 本审批自产验证工件（隔离 Temp，仅本机留存）

| 路径 | SHA256 | bytes | 用途 |
|---|---|---|---|
| Temp/m4_04_flash_review/out/round3/probe_m_round3.json | `13ca1c811edc23915ed28e4b3d5b4a679eff99d8900fbec26a23077a22e14d7a` | 4927 | 本轮独立单请求 64 项窗口实测 + 排他证据三腿 + v5 内嵌指纹机械复算 + 口径扫描 + 隔离重跑新探针 |
| Temp/m4_04_flash_review/out/round3/probe_n_round3.json | `6f5e39040ee0a4edfe81f820e250b9f3a1a7e40cb2a9e9805f27f60049708ef8` | 7767 | 复用核验：builder/hold/关闭依据件/index identity/silver/上游基线/归档/scan 链/MD↔JSON 派生抽查 |
| Temp/m4_04_flash_review/out/round3/probe_p_round3.json | `cba7f19754961a74abeb5903095fb33cc3fef2024b6d033d4c0d5791c7ed7d00` | 1980 | 变更面凭据扫描 + 21 项关键执行物零漂移 + 生成器件清单 + 03 侧零改动 |
| Temp/m4_04_flash_review/out/round3/g4_json_vs_artifact.json | `0274653a70379754835e2a1a39612bdfc3e7519823e8a261213737620ca77b3a` | 954 | v5 JSON G4 段与冻结工件逐值比对 |
| Temp/m4_04_flash_review/out/round3/isolated_probes/m4_retrieval_probes.json | `1c13ddecdedf5430bbf77191a9bcfc0d28f00cca1047478ffee5db0ea29aefb2` | 11121 | 隔离输出下新探针实际运行结果（已冻工件未被覆写） |
| Temp/m4_04_flash_review/probe_m.py | `de64f87054c0a28987338f949b3c99025a7c327ccc5e38f4a3482fe044791219` | 8731 | 单请求窗口/指纹复算/隔离重跑探针源码 |
| Temp/m4_04_flash_review/probe_n.py | `4c5e7cf3aefe4525f7e3e50de7f40d207fad853de16990db2806f9322d8730f6` | 9443 | 复用与一致性核验探针源码 |
| Temp/m4_04_flash_review/probe_o.py | `12b259917dfba3f1b5091b72bcca1285732d7d9f95c17d721e8c448247529b4d` | 1656 | JSON↔工件 G4 逐值比对探针源码 |
| Temp/m4_04_flash_review/probe_p.py | `abda5e7ab824082d30d2f2c815b9d5981ba66cd3874b783b4bfc6a3ce13f831c` | 6823 | 凭据扫描与不可变性核验探针源码 |

## 9. 指纹（不可变执行物/来源/证据 + hold/取证历史本体；不含协调台账）

> 以下 fingerprints 为本审批者本机字节级实算 SHA256，为当前机器记录唯一权威；仅绑定不可变的执行物/来源/验证工件与 hold/取证历史本体；不绑定 root 动态台账（runtime/m4_status.json、runtime/leader_continuation.json、HANDOFF.md、root 尚未写出的 gate release 等未来可变体）。被替代版本以 fingerprints_superseded_identities 单独登记（当前权威值 + 被替代 sha + 字节是否可得）。

| 路径 | SHA256 |
|---|---|
| Temp/m4_04_flash_review/out/probe_b3_global_window64.json | `e623f5b511c0ad13a0977bc1c3a640b1194693e71d84fe1e54492f52e936b3a5` |
| Temp/m4_04_flash_review/out/round3/g4_json_vs_artifact.json | `0274653a70379754835e2a1a39612bdfc3e7519823e8a261213737620ca77b3a` |
| Temp/m4_04_flash_review/out/round3/isolated_probes/m4_retrieval_probes.json | `1c13ddecdedf5430bbf77191a9bcfc0d28f00cca1047478ffee5db0ea29aefb2` |
| Temp/m4_04_flash_review/out/round3/probe_m_round3.json | `13ca1c811edc23915ed28e4b3d5b4a679eff99d8900fbec26a23077a22e14d7a` |
| Temp/m4_04_flash_review/out/round3/probe_n_round3.json | `6f5e39040ee0a4edfe81f820e250b9f3a1a7e40cb2a9e9805f27f60049708ef8` |
| Temp/m4_04_flash_review/out/round3/probe_p_round3.json | `cba7f19754961a74abeb5903095fb33cc3fef2024b6d033d4c0d5791c7ed7d00` |
| Temp/m4_04_flash_review/probe_m.py | `de64f87054c0a28987338f949b3c99025a7c327ccc5e38f4a3482fe044791219` |
| Temp/m4_04_flash_review/probe_n.py | `4c5e7cf3aefe4525f7e3e50de7f40d207fad853de16990db2806f9322d8730f6` |
| Temp/m4_04_flash_review/probe_o.py | `12b259917dfba3f1b5091b72bcca1285732d7d9f95c17d721e8c448247529b4d` |
| Temp/m4_04_flash_review/probe_p.py | `abda5e7ab824082d30d2f2c815b9d5981ba66cd3874b783b4bfc6a3ce13f831c` |
| Temp/m4_unknown_outcome_patch/baseline/m4_build_index.py | `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633` |
| Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch | `9d735e6d5b30f5e1cc4127c7076005a7e410a1850fabb03f0cd134a2454828b4` |
| Temp/m4_unknown_outcome_patch/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| docs/implementation/M4-03/execution_report.json | `a2b3482c2134e458dcc314c7540755e9c0680d68eb115b2067385651385d6cd2` |
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/execution_report.json | `5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af` |
| docs/implementation/M4-04/execution_report.md | `65e50de0c93a9a1e83cf493b30effcfe88cfcfa6993db3327cd0458e6aa1e02e` |
| docs/implementation/M4-04/m4_corpus_verify_compat_rerun.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` |
| docs/implementation/M4-04/m4_es_dim_probe.json | `b5175302595b6639c284ab5ac15238dd0f19a246303765300da9e89d86f455b9` |
| docs/implementation/M4-04/m4_index_build.json | `9d6d9b6b099253150be3721815fec32347af35413440668b555f1c9ab84acc0d` |
| docs/implementation/M4-04/m4_index_check.json | `09b93bd2805940bbe6b4b3c3d7b5156b80904edb442b7016f8988546fd553083` |
| docs/implementation/M4-04/m4_release_upgrade_record.json | `6861173fbe8d785af11e40d1f981876552e4d406cfa7c6d92521cbb935e6b7a8` |
| docs/implementation/M4-04/m4_retrieval_probes.json | `e1f471cd141fe415358f6474555efe33a62df57960456f60271a088f5e8bd5f7` |
| docs/implementation/M4-04/publication_scan.json | `df89d617cee5b16d08d8b8359ab45d18db85f453d926a372d955e00396c0f5a3` |
| docs/implementation/M4-04/security_scan.json | `f5c052930ab68b20c85adaca245777453bfaefd7fb769663e3110f4937bffa0d` |
| docs/implementation/M4-04/superseded/execution_report.v1.json | `11883ecf4ce07323db320747efde2738277bd812f47812d3b8520c7329960cb7` |
| docs/implementation/M4-04/superseded/execution_report.v2.json | `33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd` |
| docs/implementation/M4-04/superseded/execution_report.v3.json | `d4544d296694ad8fe010a3a7fb7da1531a191d47d9cc53838134e7a8a3d09280` |
| docs/implementation/M4-04/superseded/execution_report.v4.json | `769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1` |
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26` |
| docs/implementation/M4-04/superseded_M4-03/superseded_index.json | `68cbceab6b3c69b7a53643ba85d3670d411fd89dbc3efbcf55adae2c18fb8104` |
| docs/implementation/M4-04/superseded_M4-03/superseded_index.pre_recovery_archive.json | `af13934b1a3afc436bdd080879565cefbe4ce2a8400613d9c65400fd49e863cf` |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21` |
| docs/implementation/M4-04/tools/gen_report_v2.py | `c2a606b651c2a90d3d9620d01447eb8c0cece614db7d7a155b9c09d1b0ffe197` |
| docs/implementation/M4-04/tools/gen_report_v3.py | `3565fe533e671e4669dbebbdf56995fb7bf39b89f67248f2d9a90867331b5014` |
| docs/implementation/M4-04/tools/gen_report_v4.py | `f29a3cc485868a5a9b8ae13137fa22a3b3875bc6bef42757dba4c7de10e93290` |
| docs/implementation/M4-04/tools/gen_report_v5.py | `746cdf0cae64d499b229039cacc81bfd5068d4f1c77d5b228aa0b039cf48b35e` |
| docs/implementation/reviews/M4-03_review.json | `84b807195ee62098b414fa124af653ef26c4069995c361fd35e76671669af765` |
| docs/implementation/reviews/history/M4-04_review_1.json | `ddb2f54f6a2fc8b573e4f4e8044ad2a1ad7eb247d3abfbd8f07378eb7c12fc57` |
| docs/implementation/reviews/history/M4-04_review_1.md | `01c96b74e9d49c9eca5a6d30677f6b5017eabb6b5b60444cf3a86d7b1a303731` |
| docs/implementation/reviews/history/M4-04_review_2.json | `1617b7cff75c51c9b71e2897a327c0ac1ed0d298e6ad7ccf1082374265f9286b` |
| docs/implementation/reviews/history/M4-04_review_2.md | `e27e7fa0bc74d642adfffe1317ae637ab0552182ac6e5ca5c9e1085a9db1a2cb` |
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
| knowledge/generated/m4/v2/m4_metrics_registry_v2.json | `ca51c08989a32c07f2d631c74b50be90db5368618c58b264dd67fd0c53fc1521` |
| knowledge/generated/m4/v2/m4_schema_registry_v2.json | `70f6318b8e52350e28152df6aa9e97d0b4459e4019d3425566750c7358ff6a1e` |
| ops/dsh/m4_unknown_post_probe.py | `70387874c3f938a252c33a40bad994527f3cceed7c6d384be6aa5abd4c154698` |
| scripts/indexing/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` |
| scripts/indexing/m4_es_dim_probe.py | `c434390856dc284c76dca5a04b65c64d0e28f579ae02e58ab2004d35f78a0ae4` |
| scripts/indexing/m4_retrieval_probes.py | `339a4230e1cfdd3e158dc62eec116abf92dde786ebb4e33f35279950ee25fc60` |
| services/m4_corpus_client.py | `e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4` |
| services/m4_ragflow_transport.py | `966c7387f6e6b05fe9201817b289eb815a35327f6ffb6f14cf5430d2549aa74f` |
| services/m4_release.py | `cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426` |
| services/review_index.py | `9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce` |
| services/review_retrieval.py | `b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a` |
| tests/m4/test_corpus_release.py | `df5e0e3d37764d60060a7b9adc3f12d9b644aafcf5faa6559a76762976bb674f` |
| tests/m4/test_index_unknown_outcome.py | `53c28addf7508e77765d839bde405791cc815bfad90928992d8c346a5996ffa9` |
| tests/m4/test_transport_fake.py | `9df4d2f41b489ce7401c81d823d96a7e249648456dcc84f0bd1bdbcea0138676` |
| tests/m4/test_transport_unit.py | `f27a5c94f3e23711c19028a412816f8dcc4c6ce80d6ca77f0798dd3379ad391d` |

### 被替代版本登记

| 路径 | 当前权威 sha256 | 被替代 sha256 | 字节是否可得 |
|---|---|---|---|
| docs/implementation/M4-03/m4_corpus_verify.json | `c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392` | `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db` | 是 |
| scripts/indexing/m4_build_index.py | `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9` | `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633` | 是 |
| scripts/indexing/m4_retrieval_probes.py | `339a4230e1cfdd3e158dc62eec116abf92dde786ebb4e33f35279950ee25fc60` | `5849d91510737be2eef1b4a06b7d33c50df1d4c4cef7bcbb944fe3f6bd5ebf44` | 否 |
| docs/implementation/M4-04/m4_retrieval_probes.json | `e1f471cd141fe415358f6474555efe33a62df57960456f60271a088f5e8bd5f7` | `50751b38d8324df75ef985eb1ae52e98221828cf328a5a3bb1c8f6991b16f3f3` | 否 |
| docs/implementation/M4-04/execution_report.json | `5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af` | `769c3fad8dba92910df03cdcedc9125c34057df69d74bd78b001b3319722a0a1` | 是 |

## 10. MD/JSON 一致性

- M4-04_review.json 与 M4-04_review.md 由同一生成器同源产出；JSON 为唯一权威，MD 为人读视图；verdict/review_id/checks/closures/findings/fingerprints 逐项一致。被审对象 v5 报告的 MD↔JSON 一致性已在本轮 R3-08 独立核验通过（NB-10 关闭）。

