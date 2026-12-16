# DV-04 物料绑定图（M4 corpus/index/KB 发布器绑定 + d07/m4 v1-v2 注册表）

> 生产切换前提 P1 的完整绑定面。身份公式已实算自证（旧值全等），派生新值见「派生重绑定」节。

## 1. 身份公式（已核对，实算与旧 manifest 全等）

| 对象 | 公式 | 旧值（active b1bc516f…/gb1bc516f5a49_r01） |
|---|---|---|
| corpus_version | `canonical_content_sha256(corpus identity)`，identity 内嵌 `d6.{data_version,physical_db}` | `9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f` |
| index_version | `canonical_content_sha256(index identity)`，identity 内嵌 `corpus_version / corpus_manifest_sha256 / d6 / embedding / chunk_spec / dataset_name / expected_doc_count` | `b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe` |
| binding_sha256 | `sha256(binding manifest 文件字节)`；binding 内 `doc_id_map_sha256 / ragflow_dataset_id / doc_count / chunk_count` 复用 | `57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73` |
| corpus_manifest_sha256 | `sha256(corpus__*.json 文件字节)` | `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad` |
| index_manifest_sha256 | `sha256(index__*.json 文件字节)` | `daf24bbc79b8b4ed525721f450eade008ca9b797c4e667b9c27a6355394762fc` |

**关键**：corpus/index 的 identity **内嵌 d6**。因此 d6 从旧 dv/db 切到新候选时，corpus_version / index_version 必须重派生——「仅改 d6 字段却保留旧 identity/hash」即公式矛盾（DV-03 的 plan_derived_files 遗留缺陷，本阶段闭合）。

## 2. 绑定图（pointer → gate → journal → manifest/identity/binding → 内容）

```
D06 active（docs/implementation/D06/）
  active_data_version.json: dv=514423729791…, physical_db=commerce_dw_cand_g514423729791  [生产切换后]
  release_gate.json / release_journal.json（read_release_state 读）
        │  d6_data_version / d6_physical_db 绑定
        ▼
M4 corpus 发布态（knowledge/generated/m4/release/）
  corpus_pointer.json  ──► corpus_gate.json ──► corpus_journal.json
    corpus_version / manifest_sha256 / d6_data_version / d6_physical_db / release_seq
        │  manifest_sha256 ── 实读 manifests/corpus__{cv[:8]}.json
        ▼
  corpus manifest：corpus_version = sha(identity)；identity 内嵌 d6 + 800 条 records
        │  corpus_version（内容身份）
        ▼
M4 index 发布态（knowledge/generated/m4/release/）
  index_pointer.json ──► index_gate.json ──► index_journal.json
    corpus_version / index_version / binding_sha256 / manifest_sha256 / d6_* / release_seq
        │  manifest_sha256 ── 实读 manifests/index__{iv[:8]}.json
        │  binding_sha256  ── 引用 binding/index__{iv[:8]}.binding.json
        ▼
  index manifest：index_version = sha(identity)；identity 内嵌 corpus_version/corpus_manifest_sha256/d6/embedding/chunk_spec/dataset_name/expected_doc_count
  binding manifest：corpus_version/index_version/ragflow_dataset_id/doc_count/chunk_count/doc_id_map_sha256/bound_at
        │  doc_id_map_sha256 / ragflow_dataset_id（复用）
        ▼
  text↔doc/chunk ID 映射：
    Doris commerce_dw.m4_review_index_map（800 行）：review_key→doc_id/chunk_id/dataset_id/index_version(=内容身份)/data_version(=corpus_version)
    Doris commerce_dw.m4_review_sanitized_text（800 行）：review_key→sanitized_text/sanitized_version/data_version
    RAGFlow dataset m4_review_corpus_v1 = 162c16d3d4de4b49b5b2ac6491170773（800 docs / 800 chunks）
        │
        ▼
KB 发布态（knowledge/generated/commerce_m5/）
  kb_manifest.json ──► release/gate.json ──► release/current.json（+ release/journal.jsonl）
    manifest_sha256 / content_binding_sha256 / data_version / release_seq / bindings(28 条目 doc_id/chunk_id)
        │  source_bindings 指向 d07/m4 v1-v2 注册表 + m4_index_pointer（重绑定后新 sha）
        ▼
  RAGFlow dataset commerce_m5_knowledge_v1 = b0c849f1b3994bc891ecf71fc469b5be（28 docs / 28 chunks）

d07 / m4 v1-v2 注册表（knowledge/generated/{d07,m4/**,m4/v2/}）
  d07_schema_registry.json / d07_metrics_registry.json（data_version/captured_physical_db）
  m4_schema_registry.json / m4_metrics_registry.json（data_version/captured_physical_db/m4_index_version）
  m4/v2/m4_schema_registry_v2.json / m4_metrics_registry_v2.json（data_version/captured_physical_db/m4_index_version）
  注：6 注册表均含 m4_index_version=m4-index-not-loaded（stale），本阶段重绑定并更新为派生 index_version。
```

## 3. 派生重绑定（复用 vs 重派生）

**复用（字节级不变，无需重嵌入）**
- 800 条 corpus records（sanitized_text_sha256 逐条不变）
- doc_id_map_sha256 = `a530e2b35848a4feffd2683905ae0739780dfd7813d77be970701063d96a6089`
- RAGFlow M4 dataset id `162c16d3d4de4b49b5b2ac6491170773`（800/800）
- 28 KB 条目正文（content_binding_sha256 = `00068f186220a956447f881b95673ed8975c7eeb5509e01fec2d91517542af88` 不变）
- RAGFlow KB dataset id `b0c849f1b3994bc891ecf71fc469b5be`（28/28）

**重派生（identity 内嵌 d6，故必变）**

| 字段 | 旧值 | 新值 |
|---|---|---|
| corpus_version | 9b660bc6… | `8c3f3c83575ddcf564a4cc30dd2f25f252aa71eee02b10daab1b3e2fd1b47f0f` |
| index_version | b80e9cc0… | `132d86707257e31cb2df5a08eb5a3dc39eae1a6c594ed8f059baddbdd0338214` |
| corpus_manifest_sha256 | 575822ec… | `b11046644f34533b8dbfea6893da6a2dcf541251443e0441a4e8fc196f5777f5` |
| index_manifest_sha256 | daf24bbc… | `37b4d1ecd1d6e54675aab8be9c0b0974663870a43984657a9862cb5d2c45e72e` |
| binding_sha256 | 57ab2c07… | 随切换时刻计算（bound_at 时间戳）；演练实例 `5e9c827a…` |
| corpus release_seq | 1 | 2 |
| index release_seq | 2 | 3 |
| KB release_seq | 4 | 5 |
| 6 注册表 m4_index_version | m4-index-not-loaded | `132d8670…` |

## 4. 读门协议（已实测全链通过）

- `etl/d06_release.read_release_state` → blocked=false / gate=open / active_physical_db=候选
- `services/doris_client.snapshot_versions` → 复用 D06 状态读取，gate=open/journal=released/dv=514423729791…
- `services/m4_release.assert_corpus_readable` → corpus_version=8c3f3c83…/seq=2（归档自证 + 绑定互核）
- `services/m4_release.assert_index_readable` → index_version=132d8670…/seq=3/binding_sha256 互核
- KB status → state=released/gate=open/seq=5/entry_count=28/data_version=514423729791…
- 评论检索（SQL）→ m4_v_review_evidence index_ready=1 → 800 行
- KB 实际检索（RAGFlow GET）→ 28 docs/28 chunks；M4 实际检索 → 800 docs/800 chunks

## 5. 关键接口签名（本阶段核对的实际发布器/客户端）

| 接口 | 签名/语义 |
|---|---|
| `d06_release.read_release_state(outd)` | 读 release_gate.json/active_data_version.json/release_journal.json；switching/rollback_failed→blocked；active 无 gate→blocked |
| `doris_client.snapshot_versions(state_dir)` | VersionSnapshot(gate_state/journal_state/active_dv/physical_db/pointer_sha/gate_sha) |
| `doris_client.assert_queryable()` | gate!=open / 无 active / journal 未收敛 → ClientRefused |
| `m4_release.read_release_state(kind, release_dir)` | gate→journal→pointer 固定序 + 绑定互核 + 归档自证 |
| `m4_release.assert_corpus_readable(d6_snapshot)` | gate=open ∧ journal∈{released,rolled_back} ∧ pointer.d6_dv/db == d6_snapshot |
| `commerce_knowledge_release.status()` | current/gate/manifest 只读 |
| `verify_manifest_ext.verify_manifest_ext(repo, manifest)` | G1-G10 目标/版本/identity_inputs/九源/implementation_inputs/批次/目标边界/DDL 计划 |
