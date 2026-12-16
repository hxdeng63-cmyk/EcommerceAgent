# M4-04 预研：document_ids 过滤→语义排序链源码证据（advisory，未实施未审批）

> 角色：辅助只读调研者。本文与同目录 `M4_filter_order_advisory.json` 仅是提前源码证据研究，**非审批、非实施、不预放行 M4-04**；真实验证由 04 主 pro 执行、不同 flash 审批。无检索调用、无凭据读取、无 Token 消耗 API；未动 M4-01 探针 KB（2doc/3chunk）与老电商库（13doc/217068chunk）。

## 1. 版本/部署绑定（实读复核，与 M4-01 报告一致）
- 容器 `docker-ragflow-cpu-1`（infiniflow/ragflow:nightly）：`/ragflow/VERSION` = `v1.0.0-484-g70ed4c95d`；image RepoDigest `sha256:7b19d2fa2327bd4e5d9a313b48ae3023fac8703d67592a4031d3979cda9551d5`（本轮 `docker image inspect`+`cat VERSION` 实读一致，docs/implementation/M4-01/execution_report.json:274-279）。
- 完整 commit：`70ed4c95d7eb4af7d893da7d340a4a02550a3b50`（parent `b1b1c5bd…`，经 api.github.com commits 端点确认；短期 hash `70ed4c95d` 与 VERSION 后缀一致）。
- 服务端为 **Go 版**（`/ragflow/bin/ragflow_server` 二进制；容器无 Python api/ 源码树——源码证据取官方仓库该 commit）。`docker exec grep` 二进制计数维持 01 报告 NB-07 的"诊断性观察"定位，不作能力权威。
- 如实限制：源码↔容器二进制的等价性以 VERSION 短 hash + RepoDigest + 01 报告 live 探针行为一致为绑定，未做可复现构建级证明。

## 2. 请求→检索全链（函数/行号，commit 70ed4c95d7eb4af7d893da7d340a4a02550a3b50）
Temp 落盘副本（隔离）：`Temp/m4_filter_order_research/official/...`，SHA256 见 JSON。
1. 路由：`internal/router/router.go:332` — `v1.POST("/retrieval", r.datasetsHandler.SearchDatasets)`（:372 `/datasets/search` 同 handler）。
2. Handler：`internal/handler/dataset.go:1126` `SearchDatasets` — 默认 `knn_top_k=1024`（:1155）、`knn_num_candidates=2048`（:1158-1159）；校验 `knn_top_k∈[1,2048]`、`knn_num_candidates∈[1,10000]` 且 ≥ knn_top_k（:1325-1335 一带）；`dataset_ids` 必填非空（:1177）。
3. Service：`internal/service/dataset/search.go:28` `SearchDatasets` — `documentIDs = req.DocumentIDs`，nil 则退 `req.DocIDs`（:110-112）；`docIDs = ListReadableDocumentIDs(ctx, datasetIDs, docIDs)`（:243；`internal/service/document_permission.go:26-28`：**nil 候选=全部可读文档；非 nil 空列表=零匹配**）；`includeDatasetProducts` 默认 true（:247）；空 docIDs 短路仅在 `!includeDatasetProducts`（:248、:265）；检索请求 `DocIDs: docIDs`（:312），includeDatasetProducts 时 `DocIDs = docIDs + datasetIDs`（:330，dataset 编译产物以 dataset_id 充 doc_id）。阈值/权重默认 0.2/0.3，knnTopK 钳 1..2048。
4. 检索编排：`internal/service/nlp/retrieval.go:174` `Retrieval` — 窗口常量 `maxRerankCandidates=1024`（:160）、`maxKNNTopK=2048`（:161）、`maxKNNNumCandidates=10000`（:162）；`page*page_size > rerank_candidates_count` → 报错（:233）；配置 rerank 模型时仅允许 page=1（:245）；引擎窗口 `Page:1, PageSize:rerank_candidates_count`（Search 调用）。
5. 过滤器装配：同文件 `GetFilters()`（:1136-1143）— `filters["kb_id"]=KbIDs`（terms）；`len(DocIDs)>0 → filters["doc_id"]=DocIDs`（terms）。
6. **引擎（ES 8.11.3）**：`internal/engine/elasticsearch/chunk.go:1077` `Search` — `buildBoolQueryFromCondition`（:1104；:1843-1861 kb_id terms；:1876+ 其余 filter 字段含 doc_id → terms/term filter 子句）；文本腿入 `bool.must`（:1151-1160）；**`knnQuery["filter"] = cloneFilterSnapshot(boolQuery)`（:1213），`k=matchDense.TopN`（knn_top_k，:1185-1192 ≤10000），num_candidates（:1193/:1201）**；`queryBody["knn"]=knnQuery`（:1216）；引擎分页 `size=limit, from=offset`（:1279-1282，search_after 仅限无 knn 的深翻页 :1260-1273）。
7. 打分/阈值/分页：`retrieval.go` `scoreSearchResult`（rerank 模型配置则 RerankByModel；本部署未配置 → ES 走 `KNNScores`+`RerankWithKNN` 本地融合 sim=(1-vtw)·tsim+vtw·vsim + rank_feature）；`postThreshold=SimilarityThreshold`（默认 0.2；vtw≤0 或 VectorOnly → 0，:321-333）；`validIdx=score≥threshold`（:336-340）；**排序后在候选窗上切片 `validIdx[begin:end]`，begin=(page-1)*page_size（:348-358）**。空结果重试：放宽 min_match=0.1 / knn similarity=0.17（:967-977，同一过滤器内）；显式注释 **"No filter-only fallback, deliberately"**（:954）——不存在无过滤兜底。

## 3. 判定：候选先过滤再语义排序（服务端预过滤）
- **源码级成立**：doc_id/kb_id 是 ES 查询内的 terms **filter**，且直接挂进 **knn.filter**（chunk.go:1213）——ES 8 近似 kNN 在过滤后的范围内做 ANN 取 top-k（knn_top_k），**不是全库 topK 后应用相交**；文本腿同 bool 必配同一过滤。M4-01 live 正反探针（doc 级正命中/负排除，execution_report.json:352-378）与该语义一致。
- 三层窗口区分：`knn_top_k`（kNN 在过滤范围内取的近邻数，1..2048）→ 引擎返回窗口 `rerank_candidates_count`（1..1024，须 ≥ page*page_size）→ 最终 `page_size`（阈值过滤后切片）。语义排序发生在候选窗内（本地融合或 rerank 模型），阈值过滤后再分页。
- 未证明项（如实）：① 引擎 kNN `similarity` 下限的精确默认推导（retrieval.go 中段未逐行核）；② 超大 doc_id 列表的 ES terms 子句上限（代码内未见钳制；ES 默认 65536 terms，500-1000 doc 量级安全）；③ `SearchDatasetsRequest` 的 json tag（`document_ids/doc_ids`）未逐一读 struct 定义——由 01 live 探针行为作证。

## 4. 边界行为（静态推导；04 须以真实探针确认后才可依赖）
| 输入 | 静态推导 | 04 必测 |
|---|---|---|
| `document_ids` 缺省 | =全部可读文档（全 dataset 语义检索） | —（已知） |
| `document_ids: []` 空列表 | **与缺省等价=全库范围**（len==0 → docIDs nil → nil=全部可读），**不是空结果** | N3 实测确认；04 代码层禁止发送空列表 |
| 含不存在/不可读 ID | ListReadableDocumentIDs 过滤后仅剩可读子集 | N2：全无效 ID → 期望空/仅 compile 产物，**断言绝非全库返回** |
| 全部无效 + 默认 includeCompiledChunks | 短路条件不触发 → DocIDs=[dataset_id…] → doc_id terms 只匹配 dataset 编译产物（doc_id==kb_id）→ 普通块零匹配 | 同 N2 |
| 少候选/单 chunk | kNN 范围内全返回；覆盖按候选范围报 | P2 |
| `page*page_size>rerank_candidates_count` | 4xx 报错（:233） | B1 |
| `knn_top_k>2048` / `num_candidates>10000` | 4xx 报错 | B1 |
| rerank 配置 + page≠1 | 4xx 报错（:245；本租户未配置 rerank） | 不触发 |
| 空问题串 | 直接空结果 | 低优 |

## 5. metadata_condition（不改变 01 结论）
`SearchDatasetsRequest.MetadataCondition` → manual 条件转 metadataFilter（search.go:114-126）→ `ApplyMetaDataFilter` 在 **doc 解析阶段**作用于 docIDs（:268-275）。但 01 实测 inconclusive（execution_report.json:363-376），本调研仅静态读码、未复测——**review 级硬过滤仍不可依赖**；04 若用须先正反探针，否则 route A（document_ids）为唯一已证硬过滤面。

## 6. 给 04 主 pro 的最小兼容请求结构（无认证、无个体评论）
POST `/api/v1/retrieval`，Header `Content-Type: application/json`（鉴权由 04 实测时以私有配置注入，不入 artifact）：
```json
{"question":"<探针查询>","dataset_ids":["<dataset_id>"],"document_ids":["<doc_id>…"],
 "top_k":8,"page":1,"page_size":8,"similarity_threshold":0.2,"vector_similarity_weight":0.3}
```
- 不带 `metadata_condition`（未证明）、不带 `rerank_id`（未配置）；`top_k` 是 `knn_top_k` 别名（handler 校验 1..2048）。
- SDK 0.26 兼容坑（复述 01 已证，勿重走）：create_dataset 最小 payload `{name,parse_type:1,parser_id:'naive',permission:'me',embedding_model}`，avatar/description/chunk_method 被拒；list_documents(name=…) 误报→整表拉取本地过滤；chunk.update meta_fields 拒（execution_report.json:310-317）。
- 正负测试（在 04 自有业务小样索引上做；不动 M4-01 probe KB）：P1 正向 [doc1] 仅 doc1；N1 负向 [doc2] 排除 doc1；N2 全无效 ID 非全库；N3 空列表语义实测并禁用；P2 单 chunk 少候选；B1 窗口超限 4xx；G4 反例（候选外高相似干扰）在 04 业务索引隔离小集上构造。
- 每次返回后仍按 route A 复核 chunk 内容 review_key 归属 + Doris 映射（M4-03+ 面），API 200/返回子集本身不作"全局最相关"证明。

## 7. 获取方式与产物
- API：api.github.com commits/git trees；源码：raw.githubusercontent.com `@70ed4c95d7eb4af7d893da7d340a4a02550a3b50`（官方一手）。落盘 `Temp/m4_filter_order_research/official/`（7 文件，SHA256 清单见 JSON §artifacts）。容器实读命令与输出要点见 JSON §container_reads（仅 VERSION/RepoDigest/目录列表，零 env/auth/业务文本）。
- 本报告不宣称：索引已建、Recall 实测、G4 已过、M4-04 已放行。
