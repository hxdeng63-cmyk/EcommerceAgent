# M5-03 执行报告（M5-03 真实自然语言 QueryPlan（ROOT-M5-03-DATEWINDOW 修复轮））

- 报告版本：**3**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T06:42:46+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；本阶段非正式 40/人工金标成绩（human_gold=false）
- 修复对象：**ROOT-M5-03-DATEWINDOW**（root finding，区别于正式 B1/B2）；v2（sha `a0c1cf7d…`）已精确归档 superseded/datewindow/；交原 flash 独立复审

## 前置（已核验）

- M5-00-review-3 pass；M5-01-review-3 pass；M5-02-review-4 PASS
- 开发 20 题采纳绑定（sha `734546961765a714…`）；**acceptance 未读**；human_gold=false
- 02 已真实支持 window 半开 SQL——缺口只在 03 锚定层；未改 02、未缩能力

## 日期窗口锚定修复（ROOT-M5-03-DATEWINDOW）

- 源 D 自复现：错窗口/漏窗口/正确窗口均 ready 零 violation（clarify/clarify/ready）
- 用户可靠明示的 ISO 起止 + 半开/截止不含语义：逐项校验真实 draft.window.start/end_exclusive；不符/漏项 → 明确 clarify（MISSING_MONTH）；正确窗口原样保留
- 端点含不含不明（无任何半开/含截止标记）→ clarify，不代用户假定
- 用户口径为截止含/闭区间 → clarify（说明系统半开口径，请按截止不含重述），不代改语义
- 单日/多端/顺序无效 → clarify；不硬猜当前时间、不新增任意自然语言日期解析
- 月度链 + 用户日期窗口 → unsupported OUT_OF_SCOPE_FIELD（目录键不支持窗口，与州/品类同类越界）
- 月份/州/品类与窗口共存时逐项独立承接，矛盾不静默忽略（任一不承接即 clarify）
- 沿 00 既有 clarify 码合法降级，未新造 contract 枚举；确定性检查仍只验证真实 draft，不替模型分类
- 真实证据：源 E 新批半开窗口问句（C 原样）→ 模型 ready 承接 window=[2018-07-01, 2018-08-01) → 锚定 0 降级 → 00 闸通过 → 02 facade complete_verified；报告 requested/applied 窗口一致、SQL 含 purchase_ts >= '2018-07-01' 与 < '2018-08-01' 双边界、8 条引用

## 真实运行（当前源 E + 代际聚合）

- 当前源 E 新批：**2 ready 全链**（月度 + 半开窗口物流；数字=02 既有链已核同值；LLM 未重算）
| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |
|---|---|---|---|---|---|
| pre_freeze_iteration_A | 2 | 4 | 4 | 0 | 1 |
| pre_freeze_iteration_A_B | 31 | 56 | 44 | 4 | 16 |
| pre_freeze_iteration_B | 1 | 2 | 1 | 0 | 0 |
| source_C_frozen_v1报告当前面 | 5 | 7 | 7 | 2 | 5 |
| source_D_frozen_v2报告当前面 | 2 | 3 | 3 | 2 | 2 |
| current_source_E | 2 | 3 | 3 | 2 | 2 |
| **合计（作者 trace 实算）** | 43 | 75 | 62 | 10 | 26 |

- v2 报告口径（修订前）：41/72/59；turn4/turn5 分列；逐题首次/自动修复/手动重提分列；全部失败保留
- 源 D 两链可作未变语义回归参照，但不说成源 E 生成；当前面以 turn5 为准
- LLM：planning_only=true；本修复轮真实批仅 2 次业务 invocation；RAG 可能产生 query embedding（不断言为 0）

## 测试

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py"` → **99 tests OK**（planner 51 + 02 既有 48；新增日期窗口锚定 10 例）

## 边界与残留风险

- Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明
- 未读 evaluation/commerce/cases/acceptance（禁令遵守；单测不读 expected/不做题库定制）
- 单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07
- 不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04
- 未重 ETL/未重跑历史业务批；报告修复未另发模型调用
- 网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）
- 强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）
- 日期窗口锚定仅承接『用户可靠明示的 ISO 起止 + 明确半开标记』；『7月1日至7月31日』类中文无标记表达将澄清而非代假定（防错口径出全量/错窗结果）——保守换清晰，属设计选择
- 冻结前迭代 A/B 逐跑源 SHA 未留痕（缺口持续；新跑已由 source_fingerprints 覆盖）
- 规则快捷入口未实现（统计位恒 0）

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs 见 artifact_index（逐件 path/sha/bytes + 源代标注）

