# MC-06A 修订复审（MC-06A-review-2）— 三阻断修复复核 + 新发现冷启动阻断

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED28 保留），本轮实际回合 **29**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **19**
- 报告：`docs/implementation/MC-06A/revision3/execution_report.json`
  SHA256 `4b15c89d7680de8eacff46baedfbba44c5beece8232706e186fca145b7e566f8`
- 停写清单：`docs/implementation/runtime/MC-06A_stopped_manifest_r3.json`
  SHA256 `b5496532261f667c7599097615b6933a458307a8481c4ee38eab8d07859f706d`——**82 项逐一实算 0 缺漏**
- **判定：fail（1 项新阻断：冷启动 bootstrap）**。review-1 fail 原件与两 mock incident 保留（不称旧 62 完整未变；r3 新冻结绑定现字节）。`m19_implemented=false`、`m19_ddl_executed=false`、`database_write_grant_issued=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false` 不变。机器可读版：同目录 `MC-06A-review-2.json`（严格唯一键；指纹键为真实相对路径，差异披露在独立字段 `frozen_mock_incident_disposition`；43 项指纹全实算纯 64 hex）。

## 一、review-1 三阻断修复复核

1. **BLOCK-1（盲重放）闭合**：先观测后写状态机实码核验（L569-628）——PREPARE/COMMITTED/UNKNOWN_FORMAT→仅观测 NOT_READY **零 CREATE/INSERT**；ABORTED→FAILED 零写**不自动重导**（重建须另 root 批准新 run/label）；NONE→须 journal 无既往写尝试 AND 目标表不存在才执行；VISIBLE→只读恢复验证**绝不重发 INSERT**；观测异常→OBSERVATION_FAILED 零写。单测 25/25 OK 含各态零写断言。无 --confirm-replay 绕过（root 澄清遵守）。
2. **BLOCK-2（READY 目录绑定）闭合**：canonical_exec_dir 固定公式（exec/run_<run12>）；--journal-dir 非 canonical→`execution_dir_not_canonical`；指向冻结区→`execution_dir_frozen_area`（分隔符归一）；grant 增列 execution_output_dir 逐项比对；READY 查表以权威目录不随 --journal-dir 漂移；verify 真实核父 manifest 字节+内容/规则 SHA/契约 SHA/代码 map+语句 SHA 逐条重算与 grant 比对。**我方探针独立踩中 execution_dir_not_canonical 拒绝**（守卫生效实证，非误用计通过）。
3. **BLOCK-3（fixture 隔离）闭合**：测试 scratch 迁至 revision3 专用根；双跑冻结不变断言；**本轮独立复核两 mock 现哈希仍=incident 观察值（478d77d4…/89b95b27…，未再变化）**。

## 二、新阻断（MC-06A-BLOCK-4：冷启动 bootstrap）

我方最小 FreshFake 探针（canonical exec dir + 派生库不存在 → SHOW TRANSACTION 抛 1105 Unknown database，与 root 冷探针 `369706e5…` 语义一致）：cmd_execute fresh 路径 **rc=5 OBSERVATION_FAILED、写语句 0 条**——`_observed_txn_status` 在 CREATE DATABASE 之前执行 `SHOW TRANSACTION FROM <派生库>`，全新服务器上该库不存在 → 异常分支零写返回 → **CREATE 永远不可达，新用户/新服务器永久无法 bootstrap**。root 真实冷探针独立印证（`369706e5…`：派生库为空 + product 函数实报 1105）。`_target_table_exists` 已做 Unknown database→False 对称处理，但 `_observed_txn_status` 未做。
**最小修复**：`_observed_txn_status` 对『Unknown database』（1105 且库名==派生库）返回 NONE（库不存在=不可能有该库事务）；或先 SHOW DATABASES 判存在再观测；补 fresh-server fixture 单测（1105→NONE→CREATE/INSERT/VERIFY/READY 全链）。

## 三、其余核验（通过）

- **独立 rowset hash**：自有规则 JSON 匹配器（独立实现 require/exclude/require_groups，非仅调 R.match_all）+ 规范排序 key-theme-source hash = **17979475d27d…** 与作者 rowset_hash 逐位相等（labelled 5,079/pairs 5,391/June 资格 1,428）；机械等价独立成立。
- dryrun 复用声明与不变量相符（rowset_hash 与 17/18 轮一致）；不统计为新全量扫描。
- m19_rules.py 与两 config 字节不变；单测 25/25 OK；作者 5 项 process_defects 修复与单测对应在档；两 mock incident 保留不伪造恢复。

## 局限

- fail 仅因冷启动 bootstrap 新阻断；三阻断修复本体成立。
- 本审批不含生产部署/DNS 韧性/DV-04 hold；未开始其它新批次；零真实写入；探针为最小 FreshFake（1105 语义与 root 冷探针一致）。
- 实库仅显式候选库 SELECT；无凭据/原评论输出。
- 写入仅 `docs/implementation/reviews/MC-06A-review-2.{json,md}` 与 `Temp/mc_review/MC-06A/review2/**`；旧 review1/probe 目录原字节保持。

**verdict=fail，STOP WRITING，CLOSED** —— 交原作者按 MC-06A-BLOCK-4 最小修复后由我复审；root 签收前不发执行 grant/不推进。
