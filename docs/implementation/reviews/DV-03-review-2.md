# DV-03 修订复审（DV-03-review-2）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **13**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **21**
- 报告：`docs/implementation/DV-03/revision2/execution_report.json`
  SHA256 `7acf346893a3d5d5bd5725ffab74d18001fd379e4ec87d0badf32706ef3218ef`
- 停写清单：`docs/implementation/runtime/DV-03_stopped_manifest_r2.json`
  SHA256 `bd137db7581622a87b6ebc45b36d30cb8e508c80e91e0d67e11351fe70b87028`——**4405 项逐一实算 0 缺漏**
- **判定：pass（无阻断）**——DV-03-BLOCK-1（诊断别名误绑）与 root 分类器探针两项均闭合；生产误写事故如实披露并经 root 独立确认恢复。**M4/KB 发布器未联调继续阻断生产激活；本审批不放行激活**。

## 一、BLOCK-1 修复核验（诊断别名）

- 新增 `candidate_has_rep_max`（DESCRIBE 目标实际 schema）/ `transform_diagnostic_alias`（精确匹配单处别名；>1 处拒绝；目标无新列保持旧列）/ `assert_published_def_diag_alias`（发布态文本断言）；plan 生成与 verify_bindings 双重断言；`cmd_rollback` 回退后断言别名恢复旧列。
- 当前 journal plan 定义**读 `rep_review_score_max` 且无误绑**；演练终态回 active/旧列。
- 真实发布态诊断（F1/F2，经 m4_v_order_scope 视图）：**d04_vs_max_diff=113、bad 57/0、lower=113/higher=0**；候选 DWD rep vs D04 diff=0——与我在 DV-02-review-1 的候选表级独立复算（113/57/0，`Temp/dv_review/DV-02/review1/independent_dv02_recompute.json` `8055d4d6…`）一致。F3 回退后别名恢复旧列。
- 负向测试 8 项实存（误绑/新列上旧库/错库缺别名/双处出现/目标无新列保持）。

## 二、分类器谓词探针闭合（root 探针 + 独立变异）

- root 探针（WHERE 1=0 纯函数，曾 incorrectly_accepted=new）已修：`ast_normalize`（sqlglot doris 30.37.0）+ `semantic_view_state` 严格 AST 相等（物理引用集合==计划 ∧ 含目标库 ∧ AST 相等 ⇔ new）。
- 我的独立探针（纯函数、零 DB 写入，新目录）：合法计划→**new**；WHERE 1=0（root 形态）/WHERE 1=1/DISTINCT/LEFT→INNER/**诊断别名误绑（BLOCK-1 形态）**/错目标库→全部 **unknown**。
- 真实演练探针：篡改定义应用后 rows=0、判 unknown、rollback 拒覆盖、gate closed、读被拒；recover 对 released journal 只报告漂移不写（epoch 21）。
- 证据：[independent_classifier_probe.json](Temp/dv_review/DV-03/review2/independent_classifier_probe.json)

## 三、生产误写事故——披露与恢复核实

- 事故如实披露：一次演练探针用未限定库的 CREATE OR REPLACE VIEW（连接无默认库）改写了**生产** `commerce_dw.m4_v_order_scope`（指向候选且含 WHERE 1=0），暴露窗约 22:39–22:45；无数据写入；事故期业务请求影响未确证（不宣称零影响）。
- 恢复核实：按 epoch_0001 备份原文（sha `7b1a62dd…` = DV-03 前生产值）显式还原；root 独立只读确认（`DV-03_production_restore_confirmation.json` `b076704a…`）9 视图==prebuild、99,441/98,673/14,494、版本快照前后一致、confirmed_restored=true；本回合抽查 prod scope sha/无候选引用/三项计数全符。
- 修复：`retarget_view_ddl` 任何模式输出库限定头 + `assert_ddl_targets_namespace` 执行前守卫 + 演练连接默认库 + 重发布守卫（TestDdlNamespaceGuard）；对不带库名/指向主库的演练 DDL 与绕过入口的探针路径拒绝。

## 四、共享演练状态收据审核

`DV-03_shared_rehearsal_state_versions/manifest.json`（`77810626…`，10 项）结构精确：每项 path/original_sha256/exact_byte_witness（attempt 快照原文）/archive_path/current_rehearsal_sha256。实核 **witness 10/10、archive 10/10、current 10/10**——旧字节证据完整保存、当前工作状态与登记一致。修订报告已将「整个旧目录不变」的笼统说法改为精确表述（10 个实时工作状态文件被复用、每 epoch 旧字节落盘、非冻结证据）；1875 项原不可变工件保持不变。

## 五、回归与保留

- 80/80 测试 OK（DV-03 30 项：诊断别名 8 + 分类器 5 + DDL 命名空间守卫 4 + 重发布守卫 1 等；DV-02 50 项回归）。
- 生产 9 视图/7 派生文件/active/DV-02 已签源（manifest/sidecar `bba39105…`/`b0a85c6b…`）前后一致；u3 门禁与 DV-01/02 审批链在档。
- review1（fail）与全部历史清单原字节未动；failed_candidate20 源归档（`f75e9ba9…`）在档。

## 激活阻断（维持）

M4/KB 发布器 gate/journal 联调、生产 D06 journal 兼容、生产 CLI 包装与 --state-dir 守卫、完整 48 例——**未完成，继续阻断生产激活**；本审批仅放行既有隔离演练范围（本轮修复已验证），不批准任何生产视图/pointer 写入或候选切换。

## 局限

- 分类器 AST 规范化依赖 sqlglot doris 方言，新 SQL 形态须扩展并保持变异判 unknown（作者已申报）。
- 备份 sha 按原始字节（CRLF）记账、语义比较取 LF 归一——本轮独立复现该双口径，自洽。
- 写入仅 `docs/implementation/reviews/DV-03-review-2.{json,md}` 与 `Temp/dv_review/DV-03/review2/**`；只读 SQL/SHOW；未写库、未起停服务、未 commit、无凭据/PII 输出、未重放旧硬编码输出脚本。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；激活仍按上述阻断条件禁止。
