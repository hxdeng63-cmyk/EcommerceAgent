# M5-03 执行报告（M5-03 真实自然语言 QueryPlan（M5-03-review-3 RB1 修复轮））

- 报告版本：**5**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T07:13:10+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；本阶段非正式 40/人工金标成绩（human_gold=false）
- 修复对象：M5-03-review-3 唯一阻断 **RB1**（artifact_index 误绑 root 动态台账 m5_status.json 且已漂移——158 条中唯一机械失配项）；v4（sha `7415f7d4…`）已精确归档 superseded/rb1/

## RB1 修复（纯声明层；零业务代码变更/零新增模型工具调用）

- v5 artifact_index 移除 docs/implementation/runtime/m5_status.json（root 动态 current 台账，禁绑类别）
- 禁绑类别审计：v4 基线命中 1（唯一=该条）→ **v5 归零**；类别=['root_dynamic_ledger', 'handoff', 'checklist', 'leader_continuation', 'current_stage_review', 'completion_or_live_pointer']
- 生成期机械复算：160 条逐条 path/sha256/bytes 全一致（missing=0、mismatch=0）
- 身份证据：原生不可变 spawn origin receipt（M5-02_fresh_pro_dispatch.json）；不绑定动态 current 台账

## RN1 归属更正（顺带，非强制项）

- v3/v4 将 repro_sourceD.json 引为『源 D pre-fix 证据』，但该文件在 turn5 修复验证时被二次运行覆写为 post-fix 结果（当前 sha 0f0d400e…，三态=clarify/clarify/ready）；pre-fix 原字节未保留=已知留痕缺口
- 更正：DATEWINDOW pre-fix 证据改引 pro C 不可变审计件（sha `90245270d7f75da6…`，planner=72b93c6e… 时代，三态=ready/ready/ready）；repro_sourceD.json（现 sha `0f0d400e…`）如实标注为 post-fix 重跑

## 证据三分（保持不变）

- 当前源=F（本轮零业务代码变更）；真实 NL 证据=源 E（turn5 两链兼容复用）；离线兼容验证=源 F replay（compatible）

## 真实运行（代际聚合；本轮无新增真实调用）

| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |
|---|---|---|---|---|---|
| pre_freeze_iteration_A | 2 | 4 | 4 | 0 | 1 |
| pre_freeze_iteration_A_B | 31 | 56 | 44 | 4 | 16 |
| pre_freeze_iteration_B | 1 | 2 | 1 | 0 | 0 |
| source_C_frozen_v1报告当前面 | 5 | 7 | 7 | 2 | 5 |
| source_D_frozen_v2报告当前面 | 2 | 3 | 3 | 2 | 2 |
| source_E_real_NL_证据（当前兼容复用） | 2 | 3 | 3 | 2 | 2 |
| **合计（作者 trace 实算）** | 43 | 75 | 62 | 10 | 26 |

- v4 报告口径（修订前）：43/75/62；逐题首次/自动修复/手动重提分列；全部失败保留；终态 ready 不称首次全对、不称正式准确率

## 测试

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py"` → **107 tests OK**（源 F 未变，v5 轮未重复执行；review-3 已独立确认）

## 边界与残留风险

- Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明
- 未读 evaluation/commerce/cases/acceptance（禁令遵守）
- 单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07
- 不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04
- 未重 ETL；未为文案/报告发模型调用
- 端点语义族为保守标记表：未列出的自然语言表达将走语义不明澄清——保守换清晰
- 网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）
- 强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）
- 冻结前迭代 A/B 逐跑源 SHA 未留痕（缺口持续；新跑已由 source_fingerprints 覆盖）；repro_sourceD.json pre-fix 字节未保留（RN1 已如实更正归属）
- 规则快捷入口未实现（统计位恒 0）

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs 见 artifact_index（逐件 path/sha/bytes + 源代标注）

