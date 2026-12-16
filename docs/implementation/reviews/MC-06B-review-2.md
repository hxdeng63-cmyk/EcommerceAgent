# MC-06B 修订复审（MC-06B-review-2）— 生成器方言修复 + 新 plan 只读验证

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED31 保留），本轮实际回合 **32**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **22**
- 报告：`docs/implementation/MC-06B/revision2/execution_report.json`
  SHA256 `715db5dd649a50b5c6b527939871804f2b7bf06b3799b42b37e8f8d0cf0727c9`
- 停写清单：`docs/implementation/runtime/MC-06B_stopped_manifest_r2.json`
  SHA256 `c208d2d709e629e5fefbe8b048ad535aee44c3c1aa81a25046ce9112e0197d60`——**35 项逐一实算 0 缺漏**
- 新 plan：`Temp/mc_author/MC-06B/revision2/m19_execution_plan_0b5eedc0ffee.json`
  physical SHA256 `1b18deb8…b8374ae`（与任务给定一致）/canonical `a63e6fd1…8108b19d`
- **判定：pass（差异审：生成器方言修复 + 新 plan）**。`new_execution_grant_issued=false`、`this_revision_db_writes=0`、`m19_facts_materialized=false`、`recovery_tested=false`、`m19_implemented=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false` 不变。机器可读版：同目录 `MC-06B-review-2.json`（严格唯一键；指纹键为真实相对路径无注释、46 项值全实算纯 64 hex）。

## 一、生成器 diff——仅方言修复

旧 vs 新 plan 语句逐条比较（我方独立）：`ddl_create_database` SHA 逐字节不变（bfb69148…）；`ddl_create_table`/`insert_select` 因新对象与新方言变更（insert 5d29c450…→e4d863f9…）；源码（剔除注释行）**不含 `) x(rk` 别名字面量**、含外层 `x.review_key AS rk, x.theme AS theme` 引用形态；规则 SHA（2127d8d5…）/父 DV/谓词构造/守卫/状态机/READY 边界零改动。新 plan 由修复生成器经 `assemble_and_validate.py` 组装（非手改旧计划）。历史 100/51 与失败 27/34 两条源用 revision2_source（8927cd51…）旧字节见证；legacy 已按 root 签 `294478c4…` 复用（报告未声称重新哈希全部 11342）。

## 二、新 plan SELECT 体真实只读验证（核心）

我方独立从新 plan 实际 INSERT 提取 SELECT 体（新方言外层 `x.review_key/x.theme` 引用）→ 真实 Doris 只读运行：
- **rowset 5,391 对 / 5,079 DISTINCT 键**
- **rowset hash = 17979475d27d314bea305b29cc510afc977ffa397e3cbdb07e73b79b116f222d（逐位命中预期与 Flash29 独立原件）**
- June 资格 = **1,428**（父候选最小计数，未重扫评论原文）
- 全程仅 SELECT（零写）；8 主题/June 分类基线按同 SHA 引用。
- 证据：[independent_r2_verify.json](Temp/mc_review/MC-06B/review2/independent_r2_verify.json)（脚本 `3c783c7c…`/结果 `e08490ec…`）

## 三、绑定面与边界

- 新 plan 绑定完整：新 12 hex run `0b5eedc0ffee`（与旧 0dd06a6c0f0f 及全部模拟 run 不同）/新表 `dwd_rt_rc2_0b5eedc0ffee`/新 label/三模块代码 map/规则/合同/父 manifest 内容/physical 与 canonical SHA 分列/每语句 SHA/精确 execution_output_dir；计划不自授写权限（grant 字段清单内嵌待 root）。
- **旧失败态保留**：旧表仍 0 行、旧 journal 尾不变（df32a067…）、旧 READY 不存在；**新表/新 label/canonical 目录全部未创建**（实测 absent）；本轮零 DDL/DML/execute/导入/GRANT/网络/重启；不运行 FakeDb execute/旧模拟 harness/状态矩阵。
- 单测 32/32 OK（scratch 自有）；冻结不变（两 mock 旧字节事件/隔离 19 件/旧 canonical journal/attempt1 记录原字节保持）。

## 四、后续路径（本 pass 的确切含义）

**审批通过只允许 root 再签新精确执行 grant**（按新物理 plan/新代码 SHA/新 run/精确输出目录）——尚非 MC-06B 事实验收通过：此前 DDL true 与旧 grant true 仅作历史，不因 code pass 声称事实已建。root 签发后 Pro23 真正构建/故障恢复，Flash33 验证实际事实；旧 grant 与失败对象永不冒充新成功。

## 局限

- 本审批不含 M-19 事实验收/可用版本/20/20/全项目完成；DV-04 release hold 不变；规则覆盖非客观投诉发生率、未识别≠无投诉。
- 8 主题/June 基线按同 SHA 引用未重扫；未跑旧 67 全家；June pair=147 需实际事实再核。
- 无凭据/原评论输出（仅计数/列/SQL 参数/哈希/摘要）。
- 写入仅 `docs/implementation/reviews/MC-06B-review-2.{json,md}` 与 `Temp/mc_review/MC-06B/review2/**`；JSON 程序生成、严格无重复键、指纹键为真实相对路径、值全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收并签发新精确执行 grant；此前不执行任何真实写入。
