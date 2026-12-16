# U3-01 独立审批报告（U3-01-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **2**（公开 turnBoundary）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，actual_closed_turn **2**
- 作者报告：`docs/implementation/U3-01/execution_report.json`
  SHA256 `205b5bc5b6f1eb6576653db777f457da32be0812abbfe208df5a5be3c9f0c6f0`（与 root 绑定一致）
- 停写源码清单：`docs/implementation/runtime/U3-01_review_stopped_source_v2/manifest.json`
  SHA256 `6da575eaec5c40a08c887f7ba71fd37d5b4f9677cd0fb7cde7b4974cb22bb272`（与 root 绑定一致）
- **判定：pass（无阻断项）**。结构与指纹的机器可读版见同目录 `U3-01-review-1.json`。

## 实际动作与结果

1. **绑定与范围**：独立重算报告/停写清单 SHA、7 个演进源 + 4 个新增工具/测试文件 SHA，全部与停写清单逐一相符；git status 与 root scope preflight（645 protected unchanged）无阻断。
2. **离线回归复跑**：`tests.test_u3_01_default_entry` 20/20 OK（`.venv` 解释器；作者日志同 20/20）。输出：`Temp/u3_review/U3-01/unittest_rerun.log`。
3. **root 三项边界检查复跑**：`Temp/u3_root/check_known_risks.py` 3/3 pass（PRE-01 纯研究不误拦+近况混合缺月澄清、PRE-02 澄清态持久化补月恢复 mixed、PRE-03 编排后落库故障 orchestrator_calls=1 不重试），`real_sql_or_model_requests=0`。新时间戳输出 `Temp/u3_root/known_risks_20261212T232334.json`，历史文件未改。
4. **独立新增边界检查（作者未直接覆盖）5/5**：E1 口径+统计同句→mixed；E2 混合基线间插纯 research 轮后换月仍继承基线（source_turn=1）；E3 全期统计不缺月澄清；E4 纯研究「近况」不被月份误拦；E5 显式 capability=commerce 不被背景词改道。输出：`Temp/u3_review/U3-01/review_edge_checks.json`（E2 首轮为检查脚本自身断言笔误，修正后通过，生产源码未动）。
5. **真实 SQLite 独立读取**（只读，不信 summary）：线程 A turn1 缺月澄清 task_id=null、pending 逐字保存原话与 needs[commerce,research]；turn2 补月恢复 mixed 恰 1 个真实任务；turn3 换月新任务、inherited period=2018-06/source_turn=2；links 原话/补全问题分别保真；A 线程 commerce 任务总数=2；页面轮 capability=auto/mode=conversation、routed=[commerce_analysis_agent, web_research_agent]；alias `d2088182…→conv_b64a…` 与 A1 回显 thread_id 一致（续接确同会话）；线程 B 独立隔离、显式 commerce。输出：`Temp/u3_review/U3-01/sqlite_observation.json`。
6. **报告与 SQL 独立重算**：4 份真实 report.json SHA256 与申报逐一相同（`62a0bfec…`/`0ccc368b…`/`eeea3022…`/`03c6bba3…`）；申报 sql hash `de8795b7…`/`def78537…` = report 内 `/stats/monthly/executions[0]/sql_sha256` 指针值（`5114eb39…`/`88d92a7d…`）的 SHA256，语义可复算；June revenue=856077.86/orders=6099，July revenue=867953.46/orders=6159 与申报一致。输出：`Temp/u3_review/U3-01/report_recompute.json`、`sql_pointer_recompute.json`。
7. **行为要求 1–7**：diff 审读 + 原件核对通过——默认入口真实混合路由（页面原件 `page.submission.json` auto/conversation、真实 commerce 报告 + IBGE 来源 URL/日期）；resolve_turn 未被绕过、原话/补全/条件/任务状态/引用逐 turn 持久化；预算/deadline/原子门禁沿用，orchestrated_turn 禁整轮重试，PRE-03 双故障不重复编排、真实失败仍真实失败；恢复语义不自动重放（test_09）；显式通道向后兼容（resolver_compat 冻结通道差异仅 10 run、conversation-auto 零差异）。
8. **测试断言质量**：断言落到真实 TaskStore/dispatcher、调用计数、持久历史与回执字段，非复述实现。

## 非阻断发现

- `execution_report.json` 两处证据指针笔误：v2 start/stop receipt 实际在 `output/u3_01/v2/`；`evidence_manifest` 副本与 `root_known_risks.json` 声称的 `docs/implementation/U3-01/v2/` 路径不存在（原件分别在 `output/u3_01/v2/` 与 `output/u3_01/v2/offline/`）。内容均独立核实一致。
- 申报 sql hash 是 SQL 指针值的 hash（模板 hash 字符串），非 SQL 文本本身；建议后续报告标注语义。

## 局限

- 未启动自有 8774：作者页面/API 原件、ui_submissions、SQLite/alias 与数字可独立复算且相互一致，未触发「原件不足或不一致」分支。
- 真实 SQL 文本不在任务目录（report 仅存模板 hash），以模板 hash+fixed_params+行数值复核数字来源。
- 不改写 U2 完成状态；不修 MT04/RT03/RT10/全48。

## 收尾

- 审批写入仅 `docs/implementation/reviews/U3-01-review-1.{json,md}` 与 `Temp/u3_review/U3-01/**`；未写 root 台账、旧审批、历史结果、保护文件。
- 本回合未启动任何服务（8774 全程未起，无需停止；8772 未触碰）。
- **CLOSED**。
