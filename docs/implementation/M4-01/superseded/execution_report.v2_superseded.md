# M4-01 执行报告 v2 — 服务与检索能力核验（安全整改回合）

> 生成：2026-12-04T09:37:00+08:00｜`ready_for_review=true`（待 root 派新 flash 对全 M4-01 独立审批；未自批；不自解 security hold）
> turn1 已 done/closed；本回合=同一会话 turn2 定点修复。仍仅 M4-01。

## 安全整改（root turn2 指令）

| 项 | 结果 |
|---|---|
| 序列化通道修复 | _sanitize 禁止 __dict__/repr/str(未知对象)，未知对象固定占位；dict 仅已知 string 键+敏感键删除；SDK 字段逐个提取（leak_channel 已闭合，run1 已 superseded） |
| mask 增强 | 主防线=已注册精确值（秘密命名键，HOST/PORT/USER 不入表）；补防线扩展 Basic/Cookie/敏感键赋值 |
| 离线回归 | selftest 7/7 pass（假 canary；raising repr/__str__ spy 零调用；argv 真实凭据计数=0；既有公开产物真实凭据计数=0） |
| 精确凭据扫描 | 生成时扫自有产物 18 文件 × raw/JSON转义/URL/Base64/userinfo 组合，内存精确匹配 → findings=0（已核实）；报告生成后最终覆盖重跑（含本报告）结果以 security_scan.json 为权威 |
| superseded | 旧 p4_filter.json(run1) → steps/superseded/（整改前序列化器产出，不作为 current） |
| 保护复检 | 64 指纹 0 mismatch / 0 missing → all_ok=True |

## 核心能力结论（结论保留自 v1，证据升级）

| # | 结论 | 状态 |
|---|---|---|
| F1 | D07 URLError 根因=注册表系统代理(127.0.0.1:7897)拦截 urllib 致 TLS EOF；端点/模型/认证未被证伪 | 定位 |
| F2 | .env=32 行 bare-LF/13 键；PS 审计漏键坑（python 视图为准） | 取证 |
| F3 | LLM 连通探针：尝试2/HTTP200响应2/可用意图成功1（分列）；**非完整 NL 评测**；D07 calls=0 为成功计数≠未尝试 | verified(探针级) |
| F4 | RAGFlow nightly sha256:7b19d2fa… / v1.0.0-484-g70ed4c95d；SDK 0.26 差异与最小 payload 探明 | 探明 |
| F5 | 维度三类分列：目录声明(bge-m3 1024, 非本机证据) / 观测映射维度(ES q_1024_vec=1024) / **实际存储向量长度=1024**（probe chunk len-only 验证）；中→葡跨语言语义通过 | verified |
| F6 | Reranker：未配置→**未执行/optional**，不编成功 | not_executed |
| F7 | document_ids=doc 级真实有效（正负探针，run1+run2 一致）；metadata_condition **inconclusive/本 build 不能用于 review 级硬过滤** | 判定 |

## 能力矩阵

| 组件 | 状态 | 说明 |
|---|---|---|
| llm_glm_5_3_flash_axonhub | verified(连通探针) | 1 条真实意图请求 200+JSON 匹配；非完整 NL 评测 |
| ragflow_datasets_chats_api | verified | list/create/upload/add_chunk/retrieve 实测（含最小 payload 探明） |
| ragflow_document_ids_filter | verified | doc 级硬过滤正负探针通过（run1+run2 一致） |
| embedding_bge_m3 | verified | 映射维度 1024 cosine + 实际存储向量长度 1024（len-only 验证）；中→葡跨语言语义通过 |
| reranker | not_executed_optional | 租户未配置；live 探针被拒；不编造成功 |
| metadata_condition_review_level | inconclusive_not_functional | 本 build 不能用于 review 级硬过滤（正探针 0 命中） |
| cross_language_semantic_vs_fts | verified_vector | 向量语义命中；FTS/BM25 不得冒称跨语言语义 |

## 路线

- **verified_route_A_doc_per_review**：SQL 候选 review_key 集合（先约束后检索） → 一评论一 document（probe 命名空间同构），doc.meta_fields+内容带 review_key → document_ids=[候选 doc_id 列表] 硬过滤检索（已验证正反探针） → chunk 内容 review_key 回读核验 + Doris 侧 review_key→doc_id 映射（M4-02+）（basis: 依据真实 document_ids 正反探针 + 已验证 embedding（1024 维/跨语言））
- **optional_route_B_rerank**（not_executed）：租户配置 rerank 模型后 retrieve(rerank_id=…)；本轮未执行，不编成功
- **verified_route_C_inset_rerank**：SQL 候选集 → 脱敏原文 → 集合内语义重排（bge-m3 向量或 LLM 打分）（basis: 组件已验证（LLM 连通 + 检索）；不依赖 rerank 配置）

## probe KB（IDs 原样保留供独立审批；未重建）

- dataset `a284fa558ffa4c198d244a57cd4af1f4` `m4_01_capability_probe_20261204`（3 chunks/2 docs；embd BAAI/bge-m3@yijd@SILICONFLOW）
- doc `3a7f6db0a3754ce89c04c23c7182c7ef` `m4_01_probe_doc1_two_keys.md` chunks: `b87e60e5f6130c32`, `06e3be8f0ea1c24d`
- doc `61387766d02d453281ba0882cda44eb2` `m4_01_probe_doc2_single.md` chunks: `39198cc52114f1ac`
- manifest：[probe_manifest.json](probe_manifest.json)（保留供 root 复验；M4 结束前不得删除；删除须 root 批准）

## 命令分列（新跑 vs 复用）

**本回合新跑（turn2）：**
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/m4_capability_probe.py --stage selftest…` exit=首次 4（暴露注册表过宽误脱敏 bug）→ 修复后 0；最终 0 产物 sha a4f99ae3ec04f3b1
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/m4_capability_probe.py --stage rffilter --o…` exit=0 产物 sha 6d930eadb3c8965f
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/m4_capability_probe.py --stage report --out…` exit=0 产物 sha e03ada895a1fee37
- `.venv/Scripts/python.exe -X utf8 Temp/m4_01_security_scan.py…` exit=0 产物 sha -
- `python 全量校验 M4_pre_dispatch_protected_hashes.json 64 文件（v2 复检）…` exit=0 产物 sha 2df5ea3fe874875a
- `python -m py_compile scripts/smoke/m4_capability_probe.py services/m4_llm_client.py…` exit=0 产物 sha -
- `pwsh: 旧 steps/p4_filter.json → steps/superseded/p4_filter_run1_pre_security_fix.json + ind…` exit=0 产物 sha -

**复用（未重跑，root 指令）：** env/llm/rfinventory/rfcreate 四 stage 产物沿用；docker/DB 只读实录沿用。

## 产物（公开白名单安全）

- steps/p0_env.json sha256 `d39f8fcbacea69d8…`
- steps/p1_llm.json sha256 `2a0d56f8c5cfcff8…`
- steps/p2_inventory.json sha256 `e390b3907e5cd7f5…`
- steps/p3_create.json sha256 `66a725b252dd5c06…`
- steps/p4_filter_run2.json sha256 `6d930eadb3c8965f…`
- steps/selftest.json sha256 `a4f99ae3ec04f3b1…`
- probe_results.json `e03ada895a1fee37…`｜probe_manifest.json `a9436e75e7fc73b1…`
- security_scan.json：最终覆盖扫描（findings=0；hash 以文件为准）

## 边界

- 未自解 M4_security_hold；未开始 M4-02+；未写 reviews/global HANDOFF/catalog
- 未连业务 Doris/原 MySQL；未建业务 view/账号/全量索引
- 未重建 dataset/doc/chunk（probe IDs 原样保留供独立审批）；未重跑 LLM（连通探针结论沿用 turn1）
- reranker 未执行（optional）；metadata_condition inconclusive 如实分列
- 未修改任何 protected 文件/原 KB/原数据/第三方或 provider 配置（64/64 指纹复检零漂移）
- 不自审；本报告不构成审批

---

机器可读权威：[execution_report.json](execution_report.json)（本 MD 由其机械渲染；生成器 Temp/m4_01_gen_report_v2.py，hash 在 JSON artifacts_new_whitelist_safe）。
