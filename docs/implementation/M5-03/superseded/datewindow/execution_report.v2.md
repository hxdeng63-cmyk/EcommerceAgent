# M5-03 执行报告（M5-03 真实自然语言 QueryPlan（review-2 修复轮））

- 报告版本：**2**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T06:36:41+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；本阶段非正式 40/人工金标成绩（human_gold=false）
- 修复对象：M5-03-review-2（CLOSED2，changes_requested）B1/B2 + root 授权 N7/N1 最小修正；v1（sha `1bba06dd…`）已精确归档 superseded/review2/

## 前置（已核验）

- M5-00-review-3 pass；M5-01-review-3 pass；**M5-02-review-4 PASS**（v1 的『审批中』为当时快照，已过期更正）
- 开发 20 题采纳绑定（sha `734546961765a714…`）；**acceptance 未读**；human_gold=false
- 保护基线：00..02 已批物/五件/M4 客户端/配置/冻结用例/全局台账零改动

## B1（证据归属；纯报告层修复，无代码改动无重跑）

- 当前源 D 真实执行证据逐件入 artifact_index（turn4_source_D 全部文件 path/sha256/bytes；trace source_fingerprints 与磁盘机械一致断言通过）
- 05:43Z–05:50Z 四件冻结前源执行产物移出当前证据面 → real_runs.historical.pre_freeze_iterations（source_batch 显式标注；不使用 mtime 推断成『精确已知旧 SHA』）
- frozen_rule 重写为符合实际的批次说明（deliverables.frozen_rule_v2）
- report_version v1→v2；publication_scan 重新生成并重绑（v1 绑定 1bba06dd…/39cefb38… 已归档 superseded/review2/）
- frozen_rule（v2 实际口径）：绑定当前源 D 的运行批仅 **turn4_source_D**；final_L04/L05/turn3=前代冻结源 C（历史）；05:41Z–06:02Z=冻结前迭代 A/B（逐跑源 SHA 未留痕缺口，不假补）

## B2（锚定 ASCII×中文边界；源码修复 + 12 新单测）

- 修复：planner 锚点正则边界由 \b 改为 ASCII 邻接 (?<![0-9A-Za-z_])…(?![0-9A-Za-z_])（UF/品类/ISO 月份/ISO 日期）；ISO 月份负 lookahead 排除完整日期（-DD）避免双重计数，保留『2018-07 - 2018-08』间隔月区间
- 真实证据：源 D 新批中文紧贴问句『对比2018年7月SP州延迟订单与准时订单的差评率并给评论证据』→ 模型 ready 承接 states=[SP]/months=[2018-07] → 锚定 0 降级 → 00 闸通过 → 02 facade complete_verified（applied filters states=[SP] months=[2018-07]）

## 计数口径修正（root 授权最小修正）+ source_fingerprints

- draft_with_repair 以 invocation 起点 base 记账：attempt_count=本次真实发送前增量（=calls 条数），instance_attempt_total 独立保留为可解释累计字段；每 call 记 attempt_no_in_invocation
- 注入验证：同实例两次 invocation 故障注入（传输失败→重试过）：per-invocation 1 与 2、calls 条数与 attempt_no_in_invocation 一致、实例累计=3 独立可解释
- 指纹：planner/schemas/commerce_model/prompt/CLI 五件完整 SHA（turn4 两跑 trace 指纹与磁盘实算一致；旧 trace 不重建）

## 真实运行（当前源 D + 代际聚合）

- 当前源 D 新批：**2 ready 全链**（月度+中文紧贴物流，报告数字=02 既有链已核同值；LLM 未重算）
| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |
|---|---|---|---|---|---|
| pre_freeze_iteration_A | 2 | 4 | 4 | 0 | 1 |
| pre_freeze_iteration_A_B | 31 | 56 | 44 | 4 | 16 |
| pre_freeze_iteration_B | 1 | 2 | 1 | 0 | 0 |
| source_C_frozen_v1报告当前面 | 5 | 7 | 7 | 2 | 5 |
| current_source_D | 2 | 3 | 3 | 2 | 2 |
| **合计（作者 trace 实算）** | 41 | 72 | 59 | 8 | 24 |

- v1 报告生成时口径（历史记账）：36 invocations / 64 attempts / 51 responses（N3：代际写清）
- 逐题首次/自动修复/手动重提/源代分列；全部失败记录保留；终态 ready 不称首次 7/7、不称正式准确率
- LLM：planning_only=true；RAG 语义检索可能产生 query embedding 调用（不断言为 0）

## 测试

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py"` → **89 tests OK**（planner 41 + 02 既有 48）

## 边界与残留风险

- Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明
- 未读 evaluation/commerce/cases/acceptance（禁令遵守；未把任何测试答案塞 KB/Prompt）
- 单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07
- 不改 00..02 已批物/五件 userdirty/M4 客户端/配置/冻结用例/reviews/全局台账
- 纯报告修复 + B2 正则未新增模型语义；未重 ETL/重跑历史业务批
- 未开始 04
- 网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现；有界内显式失败）
- 强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）
- 锚定保守规则覆盖有限（裸月继承需连接词；品类需 snake_case 明示）；自然语言变体属 07 验收范围
- 冻结前迭代 A/B 逐跑源 SHA 未留痕（本轮起 source_fingerprints 已补新跑留痕，历史不重建）
- 规则快捷入口未实现（统计位恒 0）；如添加必须独立命名/统计

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs 见 artifact_index（逐件 path/sha/bytes + 源代标注）

