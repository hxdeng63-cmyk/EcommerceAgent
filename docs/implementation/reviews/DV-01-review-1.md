# DV-01 独立审批（DV-01-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **8**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **14**
- 报告：`docs/implementation/DV-01/execution_report.json`
  SHA256 `4d31f28d7c2514d46d37e540ae6fa0e796c7349bc0740ebd7a44fa497a656798`
- 停写清单：`docs/implementation/runtime/DV-01_stopped_manifest.json`
  SHA256 `d01f32e75b60bae2d60a7d151287cf0098b07b5762327202cb15b7b059abb129`（7 项工件逐一实算相符）
- **判定：fail（3 项设计阻断）** —— 真实基线实测独立复验**全部通过**；fail 由新 DataVersion 设计提案的三处阻断性错误导致。不批准候选切换。

## 一、真实基线独立对账（22/22 通过，与作者不同实现）

独立编写并实际运行只读查询（单遍条件聚合 / GROUP BY+HAVING 分组计数 / GROUP_CONCAT 窗口 tie-break 等不同写法），读前后 active pointer/gate 零漂移、零错误、无凭据/PII 输出：

- 订单分母 **99,441**；rated **98,673** / unrated **768**（和=总）；D04 差评分子 **14,494**；均分 **4.0864**
- 有效评论 **99,224** 覆盖 **98,673** 单；NULL 答复 **0**；分组计数的真多评论订单 **547**（≤3 条/单、共 1,098 条）
- review_key 唯一 99,224；review_id 非唯一；order_id 唯一
- rep vs MAX：差异 **113** 且全部 rep<MAX（直方 -1:45/-2:25/-3:21/-4:22）；两口径 M16 **14,494 vs 14,437**（分母同 98,673）
- 方向核对：**bad_d04_good_max=57 / bad_max_good_d04=0**，与「全部 rep<MAX」自洽，报告括号表述方向正确
- tie-break（score_valid→NULL 答复 last→answer DESC→review_key DESC）：全量 **98,673/98,673** 全匹配；分组 547/547 全匹配
- 对照：2018-06 月 6,167/rep_ne_max=0/bad 662；watches_gifts 全状态 5,624/rep_ne_max=3/848 vs 847（与 U3 is_delivered 口径范围不同、非矛盾）
- 稳定视图 `rep_review_score_d04` 已是 D04；M16/M15/M13 端点读该视图，业务数字未受 DWD MAX 缺陷影响——属实
- SHOW CREATE VIEW 被 guard 正确拒绝（如实记录，非阻断）；读前后文件/状态 SHA 无漂移

证据：[independent_dv01_recompute.json](Temp/dv_review/DV-01/review1/independent_dv01_recompute.json)（含全部 SQL 原文与原始行）

**别名问题判定**：作者 tie-break 查询 `COUNT(*) AS multi_orders` 实际=98,673（全部有有效评分订单），真多评论 547 来自其分组查询；报告正文表述与数据一致，别名应更名——非阻断。

## 二、设计提案四处 root 发现的独立判定

| # | 发现 | 判定 |
|---|---|---|
| F1 | 候选库命名 dv16/任意 _rNN | **阻断**：实际为 dv[:12]（`gb1bc516f5a49_r01`/`gd6028d621936`）+ `derive_generation_db(dv,gen)` 枚举（CAND_DB_RE base/_r01）；按草案将生成白名单拒绝的库名 |
| F2 | identity 固定路径哈希 vs 版本化新增实现 | **阻断**：identity_d06.py 按固定路径哈希（L35/L37）；旧 DDL/转换在历史门禁下，DWD 修正须落版本化新增文件；提案规则 A「落在 transform 源码/DDL 模板」未区分原位编辑与新增文件，规则 B 未说明 compute_data_version/d06_release 对新实现的适配 |
| F3 | D07/M4/corpus-index 读门时序 | **非阻断（附前提）**：对账先于发布、注册表重生成在后、客户端 fail-closed——读门不会错误打开；d07/KB 重生成归属须 root 定稿 |
| F4 | 候选 M4 视图隔离命名空间 | **阻断**：视图安装有 {TARGET_DB} 模板，但查询模板硬编码 `commerce_dw.m4_v_order_scope` 且 client APP_DB 固定；候选视图无法按提案用现有客户端读取对账，须补客户端侧隔离方案（候选 registry_dir + 仅测试进程候选 db 覆盖或模板参数化），生产 allowlist 语义不变 |

绑定核实：identity_inputs 12 项**含 transform_semantic_sha256**（`12ac80ee…` = sha(etl/d06_transform_dq.py)）；M4 registry / d07 registry / kb_manifest 均绑 active dv `b1bc516f…` 与物理库——作者对现有绑定的描述属实。M13 对账口径（dws_logistics_monthly、订单资格分母）正确。

## 三、退修要求（交作者修订提案，不自行改生产）

1. **DV-01-BLOCK-1**：订正候选库命名为 dv[:12] + derive_generation_db 枚举代次；新代次需求先经 root 扩展机制。
2. **DV-01-BLOCK-2**：明确版本化新增 transform/DDL 实现文件 + identity/发布验证链的显式适配；原门禁文件零改动。
3. **DV-01-BLOCK-3**：补候选阶段 M4 客户端隔离读取方案（不放宽生产客户端/allowlist）；查询模板硬编码列为受控改造项。

## 局限

- 本审批不批准候选切换；提案未执行，所有 must-equal/must-change 数值经本审批独立复验一致。
- live DDL 因 guard 拒绝未另行验证（权限边界如实记录）；视图定义以仓库 m4_*.sql 原件 SHA 为准。
- 审核仅覆盖数据版本方案与已实测基线；U3 未重跑、证据未触碰。

## 收尾

- 写入仅 `docs/implementation/reviews/DV-01-review-1.{json,md}` 与 `Temp/dv_review/DV-01/review1/**`；未改作者报告/脚本/旧证据/门禁；无写 SQL、无服务启停、无 git 提交、无覆盖旧输出命令。
- fingerprints 全部实算纯 64 hex（含作者 7 项停写工件、停写清单、identity 模块与我的独立 SQL/原始结果）。
- **verdict=fail，停写 CLOSED**。
