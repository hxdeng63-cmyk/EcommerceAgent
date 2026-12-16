# DV-04 实际切换对象与恢复命令（精确路径/对象/参数）

> 供 root 在实际切换前登记新版本与历史见证。本阶段不执行生产切换。

## 1. 切换命令（生产，经 root 已审计划/执行许可后启用）

```bash
# 生产只读预检（本回合已实现并验证；不写生产）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py preflight \
  --manifest docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json \
  --mode production
# 产出：target_db / dv_ext / expected_active(=当前 active b1bc516f…) / plan_hash(确定性)

# 生产发布（写入；强制 --expected-active + --expected-plan-hash；本回合禁止，下一阶段 root 许可后）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py publish \
  --manifest <候选 manifest.json> --mode production \
  --expected-active b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37 \
  --expected-plan-hash <preflight 产出> --execute

# 生产回退
python -X utf8 etl/dwd_rep_d04/dv04_cli.py rollback --mode production --execute
```

## 2. 生产将实际变更的 SQL 对象（Doris `commerce_dw`）

| 对象 | 类型 | 变更 | 回退 |
|---|---|---|---|
| `commerce_dw.dws_sales_monthly` | view | 定义物理引用改向 `commerce_dw_cand_g514423729791` | 恢复旧定义（旧字节 epoch 备份） |
| `commerce_dw.dws_logistics_monthly` | view | 同上 | 同上 |
| `commerce_dw.v_order_logistics` | view | 同上 | 同上 |
| `commerce_dw.ads_v_category_ranking` | view | 同上 | 同上 |
| `commerce_dw.m4_v_order_scope` | view | 同上 + 诊断别名 `rep_review_score_dwd_max` 绑候选 `rep_review_score_max` | 同上（别名恢复旧列） |
| `commerce_dw.m4_v_category_member` | view | 同上 | 同上 |
| `commerce_dw.m4_v_review_evidence` | view | 同上（主库元数据表引用保留） | 同上 |
| `commerce_dw.ads_v_category_monthly_d07` | view | 按模板重渲染 `{TARGET_DB}`→候选 | 同上 |
| `commerce_dw.ads_v_sales_overview` | view | 不改定义（传递依赖跟随） | 不变 |

## 3. 生产将实际变更的文件对象（`knowledge/generated/**`）

| 路径 | 旧值（字节 SHA） | 预期新值 |
|---|---|---|
| `d07/d07_schema_registry.json` | 147213af…（data_version=b1bc516f） | data_version=514423729791… + captured_physical_db=候选 |
| `d07/d07_metrics_registry.json` | 17ba7a05… | data_version=514423729791… |
| `m4/m4_schema_registry.json` | a88272a6… | data_version+db 新；m4_index_version=132d8670… |
| `m4/m4_metrics_registry.json` | 55dd0ac8… | data_version 新；m4_index_version=132d8670… |
| `m4/v2/m4_schema_registry_v2.json` | 70f6318b… | 同上 |
| `m4/v2/m4_metrics_registry_v2.json` | ca51c089… | 同上 |
| `m4/release/corpus_pointer.json` | 041e9616… | corpus_version=8c3f3c83…/seq=2/d6=新 |
| `m4/release/index_pointer.json` | 1dd2efcd… | index_version=132d8670…/binding_sha256=随切换时刻/seq=3/d6=新 |
| `m4/release/corpus_gate.json` | 8ec8b922… | bound_corpus_version=8c3f3c83…/seq=2 |
| `m4/release/index_gate.json` | a7cc5b5c… | bound_corpus_version=8c3f3c83…/seq=3 |
| `m4/release/corpus_journal.json` / `index_journal.json` | 297a52d0… / a302b84f… | seq/version 回指新值 |
| `m4/release/manifests/corpus__8c3f3c83.json` | 新增 | sha=b1104664… |
| `m4/release/manifests/index__132d8670.json` | 新增 | sha=37b4d1ec… |
| `m4/release/binding/index__132d8670.binding.json` | 新增 | binding_sha256 随切换时刻；复用 doc_id_map_sha256=a530e2b3… |
| `commerce_m5/kb_manifest.json` | 6fc93719… | data_version 新 + source_bindings 新 sha + m4_index_observed 新 |
| `commerce_m5/release/current.json` | 4bd5f1e1… | release_seq=5 + manifest_sha 新 + data_version 新 |
| `commerce_m5/release/gate.json` | 373dc611… | release_seq=5 |

## 4. 确定性派生值（生产切换时不变）

- new corpus_version = `8c3f3c83575ddcf564a4cc30dd2f25f252aa71eee02b10daab1b3e2fd1b47f0f`
- new index_version = `132d86707257e31cb2df5a08eb5a3dc39eae1a6c594ed8f059baddbdd0338214`
- new corpus_manifest_sha256 = `b11046644f34533b8dbfea6893da6a2dcf541251443e0441a4e8fc196f5777f5`
- new index_manifest_sha256 = `37b4d1ecd1d6e54675aab8be9c0b0974663870a43984657a9862cb5d2c45e72e`
- kb content_binding_sha256（复用不变）= `00068f186220a956447f881b95673ed8975c7eeb5509e01fec2d91517542af88`
- 时间依赖：binding_sha256 / kb_manifest_sha256 / corpus·index pointer·gate 的 released_at·updated_at 随切换时刻计算。

## 5. 旧字节备份 + 开门条件

- 旧字节备份：切换前 `release_ext.backup_old_bytes` 落 `docs/implementation/D06/release_backups/epoch_NNNN/`（视图原文 + 派生文件原文 + pointer 原文，逐件 sha 记账）。
- 开门条件：`verify_bindings.ok` ∧ `metrics.all_equal` ∧ 读门（`read_release_state` blocked=false ∧ `m4_release.assert_corpus_readable/assert_index_readable` ∧ KB load_state）全过。
- 回退命令：`dv04_cli rollback --mode production --execute`（按 journal 备份旧字节恢复视图/派生文件/pointer；unknown 定义拒绝覆盖）。
