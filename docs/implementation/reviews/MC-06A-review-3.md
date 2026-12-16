# MC-06A 差异复审（MC-06A-review-3）— BLOCK-4 冷/暖首次建库修复复核

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED29 保留），本轮实际回合 **30**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **20**
- 报告：`docs/implementation/MC-06A/revision4/execution_report.json`
  SHA256 `8385c376a2cc893589441633fdd6fcca25206cf74f8391d6f39b315d7dd7b85d`
- 停写清单：`docs/implementation/runtime/MC-06A_stopped_manifest_r4.json`
  SHA256 `2b894c6d493088a271d7737b1ca4dfe22c8abc0ca33f77f8155fe6e3a7cbacca`——**100 项逐一实算 0 缺漏**
- **判定：pass（差异审：BLOCK-4 冷/暖首次建库 + 受影响安全路径）**。review-2 三阻断已过原件保留；完整独立行集 `17979475d27d…` 相等按 SHA 复用不重扫。`m19_implemented=false`、`m19_ddl_executed=false`、`database_write_grant_issued=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false` 不变——只有代码/模拟/只读接口/具体计划通过，非 M19 已建。机器可读版：同目录 `MC-06A-review-3.json`（严格唯一键；指纹键为真实相对路径无注释、51 项值全实算纯 64 hex）。

## 一、BLOCK-4（冷启动 bootstrap）修复核验

新模块 `m19_bootstrap.py`（`a1df3cce…`，纳入三模块代码 SHA）：
- `derived_db_exists`：SHOW DATABASES 三态观测先行（自身失败→OBSERVATION_FAILED 零写）；
- `is_unknown_derived_db`：**仅**当异常文本同时含 `Unknown database` 与本派生库名时判 fresh（通用 1105 不当 NONE）；
- `is_label_txn_not_found`：暖实测语义（库存在 + 1105 'transaction with label … does not exist' → NONE）；
- `safe_exc_summary`：不透传原始消息。

cmd_execute 冷/暖流实码核验（L571-656）与分类器一致；NONE 仍须无既往尝试+无表才建。**我方有状态 FakeDb 冷首次全链**：SHOW DATABASES 空 → SHOW TRANSACTION 1105 Unknown database（绑定本库名）→ confirmed_absent → **CREATE DATABASE/CREATE TABLE/INSERT 各恰一次** → VISIBLE → 完整验证全绿（rows/themes/binding/rowset/june/txn_visible）→ **READY 发布** ✓。

## 二、暖/负向/不可变矩阵（我方探针）

- **暖库新 label**：1105 label not found → confirmed_not_found → NONE → 执行 → READY（可达）✓
- **通用 1105（未绑定库名，模拟权限类）**：OBSERVATION_FAILED **零写** ✓
- **PREPARE/COMMITTED**：NOT_READY **零写** ✓
- **既往尝试后 fresh NONE**：NOT_READY 零写（不盲重放）✓
- **表存在无事务**：NONE_TABLE_PRESENT 零写 ✓
- **ABORTED 后态**：FAILED 零写 ✓
- **VISIBLE 恢复**：只读验证、**零 INSERT** ✓
- **READY 不可变重导**：`ready_immutable_no_rewrite` ✓；**换目录同 run**：`execution_dir_not_canonical` ✓（canonical 绑定生效）
- 证据：[probe_matrix.json](Temp/mc_review/MC-06A/review3/probe_matrix.json)（脚本 `f7be7cf9…`/结果 `4863132c…`；全部 FakeDb 受控模拟明确标注，零真实写入；scratch 在 canonical exec dir 内唯一 probe_* 子目录）

## 三、单测与冻结不变

- 新模块单测 **32/32 OK**（scratch 位于测试自有 canonical 测试 run 目录，setUp/tearDown 清理）；
- **双跑冻结不变**：两 mock（478d77d4…/89b95b27…）运行前后未再变化——fixture 已与冻结证据分离（BLOCK-3 保持闭合）；
- M12 精确支撑/行集 `17979475d2…`/MC-05 语义复核按 SHA 复用；revision4 plan/dryrun 注明复用旧 SQL+DV+规则 SHA（未重扫语料不计新扫描）。

## 四、 incident 与历史保留

两 mock 旧字节未恢复事件保留（incident `e3266f29…` 双哈希披露）；r4 新冻结绑定现字节；旧失败/探针局限/source 见证保留；MC-05 签收与全部历史审批不受影响。

## 局限

- 本审批仅覆盖 revision4 差异（BLOCK-4 + 受影响安全路径）；**真实导入/原子故障恢复待 MC-06B 真实 grant 后验证**（本轮零真实写入；FakeDb 全部明确标注受控模拟）。
- 本机默认入口 20/20、真实检索、M6/M7、版本组合与回退仍必做；DV-04 release hold（RB-1/RB-2）不变。
- 未重跑旧 67/28/M18 实库（SHA 复用）；execution_dir_frozen_area 子串判定为误拒方向健壮性建议（非阻断）。
- 无凭据/原评论输出；写入仅 `docs/implementation/reviews/MC-06A-review-3.{json,md}` 与 `Temp/mc_review/MC-06A/review3/**`；JSON 程序生成、严格无重复键。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；签收后方可在 MC-06B 发真实执行 grant 并验证真实导入/原子故障恢复。
