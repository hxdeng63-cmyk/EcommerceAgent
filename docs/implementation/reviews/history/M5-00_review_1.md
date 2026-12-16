# M5-00 独立审批报告（review_id=M5-00-review-1）

- 审批者：独立原生 DSH pro（hub-8-mx9bocyz / session-e4fab716-4efe-42cd-a7d4-451f7f98f09a / glm-5.3-flash / yijing；身份以 `docs/implementation/runtime/M5-00_pro_review_dispatch.json` 回执为准）
- 作者（被审）：session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc（closed turn 12；origin=hub-2-mx8hm9eq / `docs/implementation/runtime/M4-03_pro_dispatch.json`）——执行/审批会话分离，报告 ready 仅为作者提交，非自批；完成结束由 root 决定放行
- **裁决：changes_requested**（2 阻断 / 4 非阻断）；权威=同目录 `M5-00_review.json`，本 MD 同源
- 绑定当前报告：`docs/implementation/M5-00/execution_report.json` SHA256=17d091df0c5b5b3a85180c618674cb93b28e8dccd387add48755900565e4e4b3（14410B）== root 指定值
- 首审说明：reviews/ 及 history/ 无任何 M5-00 前轮评审字节（flash 首派 hub-7-mx9biigl 503 quota_exhausted、actual_review_written=false）——无可保存的前轮原字节

## 结论摘要

阶段五项交付物**全部真实成立**：93 项 root `M5_pre_dispatch_snapshot` 快照零漂移（含五件 userdirty、原 V1、active_data_version）、12 件内层产物 path/sha/bytes 逐件实算一致（非只核外层）、验证器独立复跑 exit 0（9 件）、LangGraph 探针形状独立复现且 **checkpoint 跨重开可读**（本轮补强）、QueryPlan 12 键与 D07 `QUESTION_CATALOG` 逐一相等、统计 cohort 与 raw 证据语义分离、无任意 SQL/账户/root/MySQL 回退字段、frozen labels 不作路由、报告可表达零分母 NULL/低 n/覆盖分列/PT 引用/ID/hash/版本、图表与数字同源、事件不含模型私有思考与凭据。

但存在两个真实阻断，均为定点最小修复，**不要求复跑整个工程**：

### B01（阻断）：『实测』名义记录未实测且范围错误的 API 断言

- 位置：execution_report.json `langgraph_probe.findings.api_fact_1_0_9`；MD 第 35/55 行；探针脚本/结果中的 `conditional_edges_note`（硬编码字符串，非测量输出）
- 原文声称：『现装 1.0.9 实测：路径函数必须模块级定义…闭包内定义会 NameError』
- 本轮实证（同一 .venv，langgraph 1.0.9，隔离探针 `Temp/m5_00_review_pro/review_probe_langgraph.py`，exit 0）：
  - 闭包节点+闭包 route、注解引用**模块级**状态类型 → **正常**（invoke→b,n=11）
  - 闭包 route 完全无注解 → **正常**
  - 仅当注解引用**函数局部**类型（PEP 563 字符串化后 get_type_hints 只按模块 globals 解析）→ NameError，抛出点 `langgraph/graph/_branch.py:70`（except 仅捕 TypeError/StopIteration），且与是否给 path_map 无关（infer_schema 恒 True）；而 `add_node` 对同类 NameError 静默吞掉（`state.py:742`）——这正解释了作者实验里"只有条件路径函数报错"的表象
- 真实成因=**类型注解的全局可见性**，不是闭包；『必须模块级』是充分非必要条件。已选适配（模块级函数）依然有效且安全
- 最小修复：改准确表述（或把对照实验补入探针重跑约 1 秒）→ 升版报告 JSON/MD（新 SHA）→ 旧探针产物按 superseded 归档。影响范围仅 M5-04 设计依据文字，零生产代码，不重跑 147 套件/ETL

### B02（阻断）：QueryPlan 契约 x-if-then 与自带样例、x-chain-rules 三方矛盾

- `x-if-then` 规定 status=clarify → `then_intent_may_be=["clarify"]`；但随附 `query_plan.clarify_missing_month.example.json` 为 status=clarify 且 intent=`logistics_late_vs_on_time_bad_review`；`intent.description` 又称『clarify/unsupported 为非执行终态』；`x-chain-rules[0]` 要求 monthly_ops intent ∈ 8 白名单（不含 clarify）——同一 plan 无法同时满足
- 当前验证器 `_check_x_if_then` **不检 `then_intent_may_be`**（也不检 x-chain-rules），矛盾被 9 件全过的结果静默掩盖
- 最小修复：一行级语义拍板（建议 clarify/unsupported 保留 chain 真实 intent，may_be 改为『该 chain 合法 intent ∪ {clarify}』，或反向收紧样例）+ 验证器增补检查 + 契约 bytes 变化同步 baseline_manifest/pinned（升版新 SHA）。影响 M5-03 校验语义；仅触及本阶段自有所有权文件

### 非阻断

- **NB01** 验证器覆盖缺口：then_intent_may_be、x-chain-rules（monthly_ops 白名单、d07_question_key/months 必备）未强制；window 半开窗顺序不可表达。M5-03 须实现全量契约校验，不得以迷你验证器替代
- **NB02** 『global_crosschecks（18 oracle 对照）』标签沿袭 M4-06 NB-04 精度残留：该函数实为 10 全局字段/3 SQL 源，18 case 属 `scripts/smoke/m4_oracle_crosscheck.py`+oracles.json
- **NB03** 探针 command 记录为工作区相对路径 `Temp/m5_00_probe/…`，绑定产物实际在 `C:/Users/Administrator/AppData/Local/Temp/m5_00_probe/`（溯源精度；结果本体已独立复现）
- **NB04** 方案 L25 计划 M5-00 冻结 Planner 连接器超时/有界重试，实际任务书未含、报告如实移至 M5-03——提醒 root 在 M5-03 任务书纳入，防承诺静默丢失

## 检查清单（全部实际执行，非复述作者）

| # | 检查 | 结果 |
|---|---|---|
| C01 | 外层报告 SHA vs root 指定值 | 一致（17d091df…，MD 1c0dc78a… 与 post 扫描一致） |
| C02 | 内层 artifact_index 逐件实算 | 12/12 一致（3 契约+6 样例+验证器+基线清单+探针 2 件+生成器） |
| C03 | baseline_manifest 内层声明 | 16/16 reused+outputs、五件、V1、delivery summary 全一致 |
| C04 | root 快照全量核验 | 93/93 live MATCH + 93/93 归档一致；manifest=406b1559…（可绑定不可变快照） |
| C05 | 零生产改动 | 快照后变动仅 root 协调面文件；生产目录零改动（git 本机不可用，以 SHA+mtime 扫描替代） |
| C06 | QueryPlan vs D07 真实键/白名单 | 12 键逐一相等、8 intent 一致、白名单/半开窗/未知字段拒绝成立（例外=B02/NB01） |
| C07 | Task/Event/Report/Chart 一致性 | 生命周期/回放/非 exactly-once/零分母/覆盖/引用/版本全成立；样例版本与当前指针真值逐字一致 |
| C08 | 验证器独立复跑 | exit 0、files_ok=9、failures=[] |
| C09 | 探针独立复跑+补强 | 版本 7 项一致；astream 形状精确复现；**跨重开可读(n=11)且续跑(→111)** |
| C10 | NameError 成因 | 源码+对照探针定案：注解全局可见性（见 B01） |
| C11 | 能力清单其余声明 | 8 个 M4 接口真实存在；frozen cases 无生产路由引用（标签精度见 NB02） |
| C12 | 安全/发布扫描链 | pre/post 链完整无自指，findings=0，无凭据/私有思考落盘 |
| C13 | 会话分离与边界 | 作者≠审批者；未改生产/依赖/KB/pointer；实算落 `Temp/m5_00_review_pro/` 隔离；不开始 M5-01 |

## 证据分账

- **新跑**（复审者）：93 项快照核验、12+16+6 件实算、验证器复跑、独立 LangGraph 探针（含闭包对照与跨重开）、全仓修改扫描
- **复用**（SHA 核验后）：作者探针结果（且内容已独立复现）、作者验证器/生成器（字节=当前=证据源）、M4 历史基线（64 条目/62 路径以 root manifest 为准，未重跑）
- **未做**：astream_events（M5-04 按需）、任何 LLM/SQL/RAG/真实服务调用、147 套件/ETL 重跑（无关豁免）、后阶段审查
- **失败**：flash 首派 quota_exhausted（root 回执）；本机 git 不可用（改文件级核验）
- **模拟注入/真实服务**：均无

## 指纹

平铺 path→实算 SHA256（JSON 版为权威全集，36 项）：作者阶段产物 18 件、root 不可变快照 manifest、五件 userdirty、V1/推进方案/M4 delivery summary、被核源码 6 件、复审自产证据 4 件。**不绑定** root 动态台账/HANDOFF/M5_checklist/m5_status/未来漂移的 currentpointer/本轮状态回执（active_data_version 与 index/corpus pointer 已核验但故意不入指纹）。

## 下一步（root 决定）

按 changes_requested 派回原执行者做 B01/B02 定点修复（先归档旧字节再升版），由本审批会话复审；M5-01 不得开始。
