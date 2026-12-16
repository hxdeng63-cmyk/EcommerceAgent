# M4-04 执行报告（M4-04 候选约束索引与检索）

- 报告版本：1（权威=execution_report.json，本 MD 为机械生成视图）；generated_at=2026-12-04T15:01:25+08:00
- ready_for_review=**True**；awaiting root 派不同会话 flash 独立审批（04 独立审当前实现并将 03 遗留 NB01-03 关闭情况写入）；NOT self-approved；不自开 M4-05
- 执行者：04 同会话续办（origin dispatch `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing）

## NB01-03 收口（G-02/G-03）

- **NB01 closed**：`services/review_index.load_verified_corpus()` 消费者逐行强制比对 text_data_version/sanitized_version/内容 sha 与已批 corpus manifest；每次建库/检索实例化执行；负控用隔离副本/替身
- **NB02 closed**：`m4_release.verify_archived_manifest()` 读侧实读归档字节→实算 SHA==pointer；文件名前缀↔corpus_version 绑定；identity 内容 hash 自证；漂移/缺失/路径逃逸全拒
- **NB03 closed**：pointer 单点 corpus_version 漂移三链必拒；04 起 gate 携带 bound_corpus_version；03 legacy gate 兼容（归档链兜底，单测覆盖）
- NB04-07 按真实批次边界保留（本批 0 PII 行如实；一评一 doc 结构断言；不重跑过期 02 探针）
- 03 模块升级：原字节归档 `superseded_M4-03/` 并逐件校 SHA==03 review 绑定值；接口兼容；详见 `m4_release_upgrade_record.json`

## 索引构建

- 独立命名空间 dataset `m4_review_corpus_v1`（id=162c16d3d4de4b49b5b2ac6491170773）；M4-01 probe KB 保持 2doc/3chunk 实测未触碰
- **800 文档 × 1 logical chunk**（一评一 doc/chunk；幂等 reconcile）；embedding=BAAI/bge-m3@yijd@SILICONFLOW
- identity 建库前冻结：index_version=`b80e9cc017a539b4…`（corpus_version/manifest sha/嵌入模型+维度/切片模板/dataset 命名空间；不含 run_id/时间/路径/pointer/后生成 ID）
- 后生成绑定：binding manifest（dataset=162c16d3d4de4b49b5b2ac6491170773，doc_id_map sha=a530e2b35848a4fe…）经 pointer.binding_sha256 引用——ID 不进 identity（无循环）
- ES 实测：租户索引 ragflow_7c7f29339b2f426486df3b63e71760b7 的 q_1024_vec dims=1024 cosine；业务 chunk 存储向量 len=**1024**（=identity 登记值）
- 发布状态：pointer seq=2（单调）+ gate open 绑定 corpus_version/manifest/seq/d6 + journal released；受控快照审计 800 行/每 key≤1/单版本/0 null
- 幂等重跑实证：to_upload=0 / kept=800 / added=0 / stray=0；800/800 保持；无重复 chunk

## 检索（候选约束先行）

- 中/葡真实查询通过（P1_zh=True / P1_pt=True；向量语义，term_similarity 分列，无 BM25 冒称）
- **G4 反例**：候选=614 条准时送达评论（doc filter=614）；候选外存在 102 条同主题高相似超时差评；top_k=5 下证据**全部在候选内且非空** → 服务端 document_ids 预过滤（非全库 TopK 后相交）
- 空候选/未知键 → 本地短路 request_sent=false（服务端空列表≈全库的边界已实测记录并禁止发送）；全无效 doc_ids → 0 返回非全库
- 版本漂移（隔离副本）→ fail-closed（INDEX_NOT_ACTIVE）；重复候选键去重；多品类 EXISTS 先去重
- 候选覆盖（仅批次范围口径）：{"category_single": 71, "category_multi": 132, "purchase_ym": 53, "delivered_only": 716, "window": 53}
- prompt injection 扫描：本批命中 0；结构防线=chunk 头行严格解析+正文仅作数据+04 管线不喂 LLM

## 测试与命令

- tests/m4 全套 **83/83 OK**（22 既有 + 03 corpus 40 + 04 retrieval 21）
- 命令与失败迭代如实记录（build 5 次调用收敛：身份字段/PARSE 超时/RUNNING 重复触发/嵌入瞬断重试）；详见 JSON executed_real_commands

## 偏差（如实）

- 03 绑定件 docs/implementation/M4-03/m4_corpus_verify.json 被 04 兼容回归覆写：7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db → c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392
- index run1 完成实录被 run2 同文件覆写（快照复制晚于覆写）： → 处理见 JSON

## 边界（未执行/未改动）

- 不动 03 已批语料/reports/review/注册表/v2 视图与全部 02 面（pinned SHA 校验通过）
- 不动 M4-01 probe dataset（2doc/3chunk 实测保持）；不动旧电商 KB/助手；不改 D6 pointer/gate/ETL
- G4 未放行：不输出带评论证据的业务综合结论；05 阶段才可经已批读投影消费
- reranker 未配置不用（不伪称重排）；metadata_condition 不用（inconclusive）
- translation/topics 不做；检索覆盖率仅批次范围口径
- 不写 reviews/global HANDOFF/catalog/rootledger；不派子 agent；不改模型/provider 绑定
- 凭据零打印零 argv（ES/RAGFlow/Doris 凭据仅进程内存读取；Authorization 仅白名单摘要）

## pinned 字节校验

| 路径 | sha256（前16） | match |
|---|---|---|
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692…` | True |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c22360…` | True |
| services/m4_corpus_client.py | `e9a523697bd3b8bb…` | True |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f849…` | True |
| knowledge/generated/m4/release/manifests/corpus__9b660bc6.json | `575822ec5910f849…` | True |

