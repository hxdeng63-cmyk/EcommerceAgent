# M5-03 执行报告（M5-03 真实自然语言 QueryPlan（ROOT-M5-03-DATE-MARKERS 微修轮））

- 报告版本：**4**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T06:46:37+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；本阶段非正式 40/人工金标成绩（human_gold=false）
- 修复对象：**ROOT-M5-03-DATE-MARKERS**（root 微修 finding，区别于正式 review-2 B1/B2）；v3（sha `8e34dbe3…`）已精确归档 superseded/date-markers/；交原 flash 独立复审

## 当前源/证据三分（防混标）

- **当前源=F**（planner=`795e3961…` 时代八件；本轮零真实模型/SQL/RAG 调用——微修仅触确定性拒绝/澄清分支，免重跑条件成立）
- **真实 NL 证据=源 E**（turn5 月度+半开窗口物流两链 complete_verified；旧源产出按完整 SHA 兼容复用，非 F 生成）
- **离线兼容验证=源 F**（replay 零模型/工具调用：源 E 两例在 F 锚定+闸层下 verdict=compatible、business_equal）

## DATE-MARKERS 修复

- root 复现：『…（不含起点和终点，开区间）…』+ 正确 window 仍 ready——『开区间』被当半开同义词，而 (start,end) 排除起点；系统仅支持 [start, end_exclusive)
- 端点语义族分类（顺序掩码防正负词互撞）：half_open=『半开/截止日期不含/不含截止/起含止不含』；inclusive=『闭区间/含截止/包含截止』；open=『开区间/不含起点(和终点)/排除起点』
- 仅纯 half_open 命中才按现有半开逐项承接 draft.window；其余一律沿 00 既有 clarify 码澄清：
- open → 『系统仅支持 [start, end_exclusive)（起点含），无法按开区间原义承接，请按半开重述』
- inclusive → 『截止含口径，请按截止不含重述』；跨族同时命中（如『半开并闭区间』）→ 自相矛盾澄清——不因任一标志命中就 ready
- 子串陷阱处理：『半开区间』先掩码再扫『开区间』（真半开不误拒）；『不含截止』先掩码再扫『含截止』（真半开不误判闭区间）
- 不扩展任意自然语言理解；无新 contract 枚举；确定性检查仍只验证真实 draft
- 单测：8 例：root 原样 repro clarify/无『开区间』词变体 clarify/真半开不误拒/不含截止不误判/分类器族断言/矛盾双命中 clarify/错漏窗口保持 clarify；99→107（全绿）
- replay：{"DEV-M-01_exec": {"verdict": "compatible", "downgrade": null, "business_equal": true}, "DEV-L-halfopen_window_exec": {"verdict": "compatible", "downgrade": null, "business_equal": true}}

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

- v3 报告口径（修订前）：43/75/62；逐题首次/自动修复/手动重提分列；全部失败保留；终态 ready 不称首次全对、不称正式准确率
- 证据归属：真实 NL=源 E（兼容复用）；离线验证=源 F；旧数据未静默重标

## 测试

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py"` → **107 tests OK**（planner 59 + 02 既有 48）

## 边界与残留风险

- Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明
- 未读 evaluation/commerce/cases/acceptance（禁令遵守；单测不读 expected/不做题库定制）
- 单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07
- 不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04
- 未重 ETL；未为文案/报告发模型调用
- 端点语义族为保守标记表：未列出的自然语言表达（如『截止日期当天含』变体）将走语义不明澄清——保守换清晰
- 网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）
- 强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）
- 冻结前迭代 A/B 逐跑源 SHA 未留痕（缺口持续；新跑已由 source_fingerprints 覆盖）
- 规则快捷入口未实现（统计位恒 0）

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs 见 artifact_index（逐件 path/sha/bytes + 源代标注）

