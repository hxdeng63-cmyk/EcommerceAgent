# DV-04 实际切换对象与命令（revision4；供 root 在实际切换前登记新版本与历史见证）

> 本阶段仍不执行生产切换。与 revision2 版差异：① CLI 生产入口已实现（status/publish/recover/rollback 均支持 --mode production，命令可解析且经受控测试）；② 写边界绑定（expected-active/plan-hash 在同一连接+同一将执行计划+操作锁上校验）；③ recover/rollback 强制 --expected-epoch/--expected-target（ABA/错 namespace/混 journal 守卫）；④ epoch 备份新增 journal/gate 原字节取证（state_pre，D06 journal 保管权转移前快照）。

## 1. 真实 CLI 调用（PowerShell；参数取自 2026-12-14 生产只读 preflight 实测输出）

```powershell
# 生产只读预检（不写生产）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py preflight `
  --manifest docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json `
  --mode production
# 实测输出（Temp/dv_author/DV-04/revision4/prod_preflight.json）：
#   target_db      = commerce_dw_cand_g514423729791
#   dv_ext         = 514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0
#   expected_active= b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37
#   manifest_sha256= bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2
#   plan_hash      = 9edc73b63e8a4f0b3d30c738fb48bd1f52c7111d7f71ec166435420396a66ba8

# 生产状态（只读；读取 journal_epoch / journal_target 供恢复/回退身份参数）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py status --mode production

# 生产发布（本回合不执行；须 root 已审计划/执行许可后）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py publish `
  --manifest docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json `
  --mode production --execute `
  --expected-active b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37 `
  --expected-plan-hash 9edc73b63e8a4f0b3d30c738fb48bd1f52c7111d7f71ec166435420396a66ba8

# 生产恢复（半切换 journal state=switching 时；epoch/target 从 status 读取后原样绑定）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py recover --mode production --execute `
  --expected-epoch <status.journal_epoch> --expected-target <status.journal_target>

# 生产回退（journal state=released 时；身份错位/过期/混 journal 一律拒绝）
python -X utf8 etl/dwd_rep_d04/dv04_cli.py rollback --mode production --execute `
  --expected-epoch <status.journal_epoch> --expected-target <status.journal_target>
```

固定常量（production 模式不可覆盖，覆盖即拒）：view_db=`commerce_dw`、state_dir=`docs/implementation/D06`、files_root=REPO、backup_dir=`docs/implementation/D06/release_backups`。setup 仅 rehearsal（production 直接拒绝）。

## 2. 生产将实际变更的 SQL 对象（Doris `commerce_dw`；与 revision2 相同 9 视图）

| 对象 | 类型 | 变更 | 回退 |
|---|---|---|---|
| `commerce_dw.dws_sales_monthly` | view | 定义物理引用改向 `commerce_dw_cand_g514423729791` | epoch 备份旧字节 |
| `commerce_dw.dws_logistics_monthly` | view | 同上 | 同上 |
| `commerce_dw.v_order_logistics` | view | 同上 | 同上 |
| `commerce_dw.ads_v_category_ranking` | view | 同上 | 同上 |
| `commerce_dw.m4_v_order_scope` | view | 同上 + 诊断别名绑候选 `rep_review_score_max` | 同上 |
| `commerce_dw.m4_v_category_member` | view | 同上 | 同上 |
| `commerce_dw.m4_v_review_evidence` | view | 同上（主库元数据表引用保留） | 同上 |
| `commerce_dw.ads_v_category_monthly_d07` | view | 按模板重渲染 `{TARGET_DB}`→候选 | 同上 |
| `commerce_dw.ads_v_sales_overview` | view | 不改定义（传递依赖跟随） | 不变 |

## 3. 生产将实际变更的文件对象（`knowledge/generated/**`）

同 revision2 清单（docs/implementation/DV-04/revision2/switch_objects.md §3，sha 未变）。
新增保管权语义：`docs/implementation/D06/release_journal.json` / `release_gate.json` 与旧 D06 同路径同名——生产 publish 将以扩展 journal 接管；接管前原字节存入 `D06/release_backups/epoch_NNNN/state_pre__{journal,gate}.json`（本轮已在受控演练实证字节级一致，见 production_mode_drill.json.state_pre_custody）。

## 4. 确定性派生值（不变，同 revision2 §4）

- new corpus_version = `8c3f3c83575ddcf564a4cc30dd2f25f252aa71eee02b10daab1b3e2fd1b47f0f`
- new index_version = `132d86707257e31cb2df5a08eb5a3dc39eae1a6c594ed8f059baddbdd0338214`
- new corpus_manifest_sha256 = `b11046644f34533b8dbfea6893da6a2dc4f541251443e0441a4e8fc196f5777f5`
- new index_manifest_sha256 = `37b4d1ecd1d6e54675aab5be9b0c0974663870a43984657a9862cb5d2c45e72e`
- kb content_binding_sha256（复用不变）= `00068f186220a956447f88b95673ed897c7eeb5509e01fec2d91517542af88`
- production plan_hash（本轮实测）= `9edc73b63e8a4f0b3d30c738fb48bd1f52c7111d7f71ec166435420396a66ba8`

## 5. 备份/复原策略与开门条件

- Doris 视图 + 派生文件 + pointer 旧字节：`release_ext.backup_old_bytes` → `docs/implementation/D06/release_backups/epoch_NNNN/`（生产首发布 epoch 从 1 起；旧 D06 journal 无 epoch 字段，next_epoch 以备份目录最大值+1 单调）。
- journal/gate 原字节：同目录 `state_pre__{journal,gate}.json`（在任何状态写入前捕获）。
- 操作锁：`D06/operation.lock`（单字节范围锁；进程死亡自动释放；仅在操作通过身份校验后创建）。
- 开门条件：`verify_bindings.ok` ∧ `metrics.all_equal` ∧ 读门（`read_release_state` blocked=false ∧ `m4_release.assert_corpus_readable/assert_index_readable` ∧ KB load_state）全过（本轮双绑定实测全绿，见 dual_binding_drill.json）。
- 回退：`rollback --mode production --execute --expected-epoch E --expected-target T`（错 epoch/错 target/state≠released/journal mode≠production 一律拒绝；受控演练已实证 ABA 拒绝路径）。

## 6. 历史签收链位置

- 本 revision 源：`etl/dwd_rep_d04/dv04_cli.py`（演进）、`etl/dwd_rep_d04/release_ext.py`（演进，root 预授权范围）、`tests/etl/test_dv04_cli_production.py`（新增）。
- 未改：`dv04_binding.py`、`dv04_read_adapter.py`、`tests/etl/test_dv04_binding.py`、`tests/etl/test_dv03_release_ext.py`（回归 53/53 通过）。
- root 静态预检：`docs/implementation/runtime/DV-04_cli_pre_review_findings.json`（三缺口 → 本轮全闭合，见 execution_report）。
- 归档链：DV-04_revision2_stopped（manifest sha 0aa0d4f3…）→ DV-04_revision3_stopped（manifest sha b40fd486…，用户提供值，本轮未复验——revision3 停写后只读）。
