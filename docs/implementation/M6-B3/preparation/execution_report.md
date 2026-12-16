# M6-B3 准备阶段实施报告（候选实现 + 真实离线全量语料 + 精确执行计划）

- producer_session `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`  actual_turn 5  phase **preparation**（DSH-pro / yijing glm-5.4，B1/B2 同作者）
- candidate_source_implemented **true** · accepted_corpus_built **true** · metadata_applied **false** · ragflow_published **false** · full_b3_complete **false** · execution_approved **false**
- ready_for_review **true** · stopped_writing **true** · default_integration/default_activation/local_release_approved/full_project_complete **false** · self_approved false
- 范围：22 个 new_files 全部且仅此 22 个（exact=True）；只读原件不可变见证 2383/2383 未变；7 个复制源中 1 个字节相同（KB53 reader）、6 个演进；无 pycache / 无 BOM。

## 真实接受语料（离线全量；计数来自真实清洗集合）
- raw 99,224 = accepted **42,687** + excluded 56,537（{"empty_text": 56537}）→ 守恒 True；accepted == DS02 含文本行数（42,687），非预填。
- review_key 规范身份：同 key 重复 0、同 key 冲突 0；review_id 跨订单共享 **307 组 / 624 行（全部保留、标记，绝不合并）**；相同内容 **1170 组 / 6746 行（保留、标记组锚点）**；legacy 800 全部在内（800）。
- 身份三分：raw source = CSV `012b61c7…`+DS02 SHA；DW parent = `514423729791…` / manifest `bba39105…`；corpus_version `8da92c5398564fcf…`（manifest `917e43535634ef06…`，keys `7979c295b5fc0faa…`）；index_version `1c903846d8e8f3fd…`（计划）；legacy D6 `b1bc516f…` 原样不改。
- 独立重建：sets_equal=True keys_sha_equal=True；f92 固定受控 SELECT 交叉核验（另一写法）：view 99224 keys，identity/score 全等。
- 每 2000 一批：22 批（batch_index.json 含每批 key_first/key_last/batch_sha256/file_sha256）；chunk 内容 = header + '\n' + sanitized_text（一评一 chunk）；doc/chunk/dataset ID 全部 None/pending。

## 执行计划（未执行；execution_approved=false）
- 新库 `commerce_kb514_reviews_m6v1`，表 `['m6_review_text_v2', 'm6_review_index_map_v2']`（UNIQUE KEY (corpus_version, review_key) / (index_version, review_key)）；账号 reader/writer 仅两表 SELECT / INSERT,UPDATE,DELETE；DDL/GRANT 为占位符文本（无密钥）；profile 位置 `%LOCALAPPDATA%/CommerceAgent/doris514-m6-*.json`（本阶段不创建）。
- RF：dataset `kb514_reviews_m6v2`（不复用 m4_review_corpus_v1/KB53/probe），embedding `BAAI/bge-m3@yijd@SILICONFLOW`；SDK ragflow_sdk 0.26.0（源码核签名）；135 步：list_datasets 预检 → create_dataset → 每批 recover(GET 全分页)/upload(40)/parse(100)/一评一 chunk 回执/index_map 写入/公开计数 → ≥2% 且 ≥40 抽核。
- 旧 800 保护：计划显式列出不触碰的 dataset/表/指针；dry-run 证明：load 无 grant → `grant_required`（connections 0，delete_statements=[]）；index/apply → `grant_required`；live 路径/子命令 → 拒绝。

## 测试
- 三个候选测试文件各自独立子进程：31 tests OK（corpus 13 / metadata 13 / release 5），0 skip；SYNTHETIC 与 real_dw 明确标注。
- 覆盖 A1–A12（见 JSON tests.coverage）。核心：全局指针移到新版本后显式旧 pin 仍可读；伪造 authority 拒绝；无 grant 零连接；旧表 DELETE 路径在候选中不复存在。

## 如实列出：运行中真实失败与修复

- py_compile created a __pycache__ under candidate_source/services (no-pycache rule) → removed (verified path); switched to ast.parse
- validate_sql called positionally / with default allowed_views (a different set) → explicit f92 ten objects + app_db via keywords
- registry20.parent_514 uses manifest_path/manifest_sha256 (scope uses parent_manifest_*) → normalized parent identity in both modules
- CLI path guard used exact path segments → a build ran with --out-dir knowledge/generated/m4/release/x (stray dir under the live tree) → removed in-step; guard switched to normalized substring match; re-proven REFUSED
- batch glob 'batch_*.json' also matched batch_index.json → 'batch_[0-9]{4}.json'
- candidate load copy still imported live m4_release → rewired to the candidate copy; _json alias added
- candidate sampler enumerated REPO/big_data at import (REPO=None) → lazy
- build_index live-reference body mis-indented during copy → fixed; stray second main() renamed _LIVE_REFERENCE_main
- test files computed REPO as parents[2] (docs/) → parents[3]
- test fixtures shared literal title/msg and review_id prefix → per-record distinct defaults; shared-id constructed explicitly; content_duplicate_of expectation aligned to documented policy (group anchor for every member)
- test expected 'IDENTIFIED BY' absent — placeholder form is the intended plan text → assertion aligned
- candidate guard_select imported sql_guard directly → injected validator only
- candidate m4_release/_refuse_live_dir used path-part matching (never matches on Windows) → normalized substring
- created a 23rd file services/m6_release_v2.py outside the 22 authorized paths → merged its API into the authorized candidate m4_release.py (m6 section) and deleted the stray file; references repointed
- accepted_keys.txt was written with CRLF (Windows) so the LF-hashed rebuild sha differed → written as LF bytes; sets and sha now equal
- report-builder scratch scripts: repo-root depth off by one (parents[3]) → parents[4]

## 未完成 / 不声称

- metadata tables/accounts/profiles NOT created (plan only); real DB has no commerce_kb514_reviews_m6v1 → candidate real-DB reader/writer NOT exercised against a real table (fixture only)
- RAGFlow dataset/docs/chunks NOT created/uploaded/parsed; no embedding/model call; dataset/doc/chunk IDs remain None/pending
- no RF public GET preflight executed (optional); SDK signatures inspected from installed source only
- KB53 publisher NOT used for comments; KB53/current20/legacy800/pins untouched; B5 integration not done
- spot-check >=2% and >=40 after real indexing is specified as a plan step, not executed
- no deterministic per-row hash for unordered GROUP BY outputs (B2 NB-3 pattern) — n/a here (no GROUP BY in this phase)

## 副作用
- 真库写入 0；DDL/DML/GRANT 0；RF 写 0；profile 创建 0；模型/HTTP/RF 0；安装 0；git 0；私有 profile 未读/打印/复制/哈希；8774/8772 未触碰；KB53/current20/legacy800/pin 未动。
- 范围外写入（均已解决并记录）：一个第 23 文件 `candidate_source/services/m6_release_v2.py`（合并入授权 m4_release.py 后删除）；一次 `--out-dir` 落到 `knowledge/generated/m4/release/x`（同一步删除；守卫改为子串匹配并复证拒绝）。

证据：`evidence_manifest.json`（唯一 path→sha256，排除自身）；`commands.json`；`contracts.json/md`；`architecture.json/md`。
