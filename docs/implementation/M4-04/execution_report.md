# M4-04 执行报告 v5（M4-04 候选约束索引与检索）

- 报告版本：**5**（由 JSON 单一整数 report_version 渲染；v1..v4 已字节归档 superseded/；权威=execution_report.json，本 MD 为同源机械生成视图）；generated_at=2026-12-04T16:53:11+08:00
- ready_for_review=**True**；awaiting root 派原独立审查者（session-c9a91352…/hub-4-mx8nlmim）复审 v3；NOT self-approved；root hold（ROOT-M4-04-POST-UNKNOWN）由 root 核独立关闭后另写 release，本执行者不自解 hold；不开始 M4-05

## B-01 / B-02 修正（M4-04-review-1）

- **B-01（已关闭）**：closed_with_recovery_provenance（关闭依据=root annotation + 执行者独立哈希验证；root hold 由 root 另行处理）；old 7c9c74e4… 字节已精确重建并归档（archive alias：runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json，sha 绑定 7c9c74e4…）；current c0c60a19… 原样保留；台账 superseded_artifacts 节 + root annotation 为准
- **B-02**：v3 全部内嵌指纹改为生成期现算；检索探针工件现算绑定 sha=`e1f471cd141fe415…`；陈旧值 08ed4536…/8189 仅作 superseded 标识

## ROOT-M4-04-POST-UNKNOWN 收口

- **caller 语义**：TransportUnknownOutcome → 禁止盲重发；有界回读（恰 1 次 list_chunks）按四重判据分拣——恰 1 good 采纳真实 ID 不再 POST；0/多/漂移 → CHUNK_ADD_UNKNOWN_OUTCOME fail-closed（gate 保持关闭）；确定失败保留 3 次 0/2/5s 有界重试（准确分类）
- **补丁采用**：辅助补丁整件合并（baseline 92009f7f… → production 4c9ffd2e… 实测一致）；diff 文件 sha 与声明不符已如实披露（采用路径不依赖 diff；53 行语义 diff 独立核对）
- **root 探针（生产源）**：3/3 ok（commit_then_response_loss adds=1/chunks=1；unknown_without_commit adds=1/fail-closed CHUNK_ADD_UNKNOWN_OUTCOME）——结果 sha `b4ffc3bc69a59d2a…`
- **caller 测试 7 场景**：7/7 OK（含回读多条/漂移/干净提交漂移终态拒/确定失败分类）
- 全部隔离 stub/探针零真实服务调用；未重嵌 800/未重建 KB/未触碰已批语料

## G4 反例 v3（真实对照实测）

- 全库 top5 候选内命中 **0 条**；scope 同参数召回 5 条非空，本次64项全局窗口位置 [15, 20, 22, 23, 未出现在本次64项全局窗口]（窗口快照，ANN 近似；名次仅辅助）
- 候选外干扰实测严格更强：count=12（max 0.5707 > min scope 0.5127）
- 审批者独立实测互证（不可变 review R1-26）：名次 15/20/22/23/∉前64、干扰 0.5707/0.5679/0.5679 > 0.5184..0.5127
- 102 = 候选外 late 评论**数量**口径；相似性主张仅由实测对照支撑；top_k=knn_top_k 合法 alias；全库窗口经 SDK 上限 64

## NB-01..09 响应

- NB-01/02/03/04/06 fixed；NB-05 部分采纳（已发布 journal 不回改，新发布传 steps）；NB-07 如实记 unverified；NB-08 纪律采纳（不改 03 脚本）；NB-09 保持披露（分文件留待下次 build）

## 索引与检索（续版有效）

- dataset `m4_review_corpus_v1`（162c16d3d4de4b49b5b2ac6491170773）800×1 logical chunk；ES 实测 len=1024；pointer seq=2 gate open 绑定 journal released；run2 幂等 kept=800/added=0
- 检索 P1_zh=True/P1_pt=True；空候选短路 request_sent=False；DRIFT 拒（INDEX_NOT_ACTIVE）；ONE_KEY 实测 ok=True；覆盖率仅批次范围口径

## 测试与命令（本轮/复用分列）

- tests/m4 全套 **102/102 OK**（含新增 index_unknown_outcome 7 项）
- 本轮新命令与复用清单见 JSON executed_real_commands（this_round_new / reused_not_rerun / final_verification 分列）

## 偏差（如实）

- 03 绑定件 docs/implementation/M4-03/m4_corpus_verify.json 被 04 兼容回归覆写（B-01）——已按真事实收口
- index run1 完成实录被 run2 同文件覆写（NB-09）
- 辅助补丁 diff 文件 on-disk sha 与支持稿声明不符

## 边界

- 不改 reviews/global HANDOFF/catalog/rootledger/root hold JSON（hold 由 root 核独立关闭后另写 release，不自解）
- 不动 03 已批语料/reports/review/注册表/v2 视图与全部 02 面；不动 D6 pointer/gate/ETL；不动 M4-01 probe KB 与旧电商 KB
- 不重嵌 800/不重建 KB/不改 identity/dataset/doc/chunk；不跑全量 800 --build
- G4 未放行：不输出业务综合结论；不改/不使用 root 冻结 20 个 silver labels；不改 expected 适配返回
- reranker 未配置不用；metadata_condition inconclusive 不用；translation/topics 不做
- 不派子 agent；不改模型/provider 绑定；凭据零打印零 argv（仅进程内存读取）

## pinned 字节校验

| 路径 | sha256（前16） | match |
|---|---|---|
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692…` | True |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c22360…` | True |
| services/m4_corpus_client.py | `e9a523697bd3b8bb…` | True |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f849…` | True |
| knowledge/generated/m4/release/manifests/corpus__9b660bc6.json | `575822ec5910f849…` | True |
| ops/dsh/m4_unknown_post_probe.py | `70387874c3f938a2…` | True |
| Temp/m4_unknown_outcome_patch/baseline/m4_build_index.py | `92009f7fe6a4b755…` | True |
| Temp/m4_unknown_outcome_patch/m4_build_index.py | `4c9ffd2e9488e618…` | True |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json | `40b66df910f42dc3…` | True |
| docs/implementation/runtime/M4_sdk_timeout_counterexample.json | `a5cbc25bc93cc080…` | True |
| docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json | `aeb45271b3956fa5…` | True |
| docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json | `92616b9d5f5dc309…` | True |
| docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json | `7c9c74e480ac70ea…` | True |

