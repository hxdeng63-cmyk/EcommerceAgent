# M5-03 执行报告（M5-03 真实自然语言 QueryPlan）

- 报告版本：**1**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc=2026-12-05T06:07:32+00:00
- ready_for_review=**True**；ready 仅表示提交；awaiting root 独立审批后 04；NOT self-approved；单次连通 ≠ 完整准确率；正式 40 验收留 07
- 执行者：origin `hub-13-mx9yc6c2` / session `session-b280f3f9-eb9b-4e60-b32b-7862c486beda` / pro/glm-5.3-flash/yijing

## 前置（已核验）

- M5-00-review-3 pass；M5-01-review-3 pass；M5-02 v5 ready 已提交（review-4 审批中）——本阶段以 02 实际入口闸为最终计划校验层
- 开发 20 题采纳绑定（sha `734546961765a714…`）；**acceptance 未读**；query_plan_expect 未进任何 Prompt/路由
- 保护基线：五文件/M4 连接器源码/旧全局 provider 依赖/已批 02 facade/00 契约（24bd0c91…）零改动

## 链路（问句→计划→02）

- 真实问句 → CommerceKnowledge.query('method') 语义检索（fail-closed 记录；不静默回查旧库；KB 仅解释来源）
- capability_context：实际注册表（QUESTION_CATALOG 12 键/intent/固有月份 + logistics 白名单/唯一 intent + 历史数据事实 + 澄清/拒绝码）
- 真实 LLM 业务 draft（m4_llm_client.chat_completion 薄包装；≤30s/次；至多一轮修复/重试；尝试调用前计数）
- draft 严格校验（pydantic extra=forbid + 契约级反馈：intent 白名单/key-months 互斥/R2/compare）
- 确定性条件锚定校验（只校验真实 draft；仅降级 ready 违例→clarify/unsupported，不选链、不充作 NL 成功）
- 受信组装器：plan_id/原始 question_raw/固定 evidence_policy 系统绑定；业务字段全部来自真实 draft
- 00 契约严格闸（02 同源 validate_query_plan）→ 合法 QueryPlan → （--execute）02 facade 全链执行

## 模型证据（公开非敏感）

- model=`glm-5.3-flash`（env LLM_QWEN_MAX）；超时 30s/次；每 invocation ≤2 次尝试（调用前计数）
- KB=commerce-m5-kb-v1（gate=open）；structured output=文本→JSON 提取→pydantic，不假设 SDK 特性
- 计数分列：model_attempts（调用前+1）/llm_responses/drafts_parsed/drafts_schema_valid/anchoring_enforced/plans_assembled/plans_contract_valid/tool_executed/report_status 分列；rule_shortcut_used 恒 0（本阶段无规则快捷入口，统计位独立保留）

## 真实运行（开发题 + 负例）

- 终态聚合：**7 ready / 5 clarify / 1 unsupported**（13/13 契约合法终态）；跨 invocation 尝试总数=64，真实响应=51
| case | 终态 | 说明 |
|---|---|---|
| DEV-M-01 | **ready** | 月度概况全链：NL→plan→02 执行 complete_verified（真实源数字 2018-06=856077.86 BRL） |
| DEV-M-02 | **ready** | 月度对比全链：complete_verified（856077.86/867953.46 BRL=02 已核同值） |
| DEV-M-05 | **ready** | late_rate 2017-11 计划合法 |
| DEV-M-08 | **ready** | 稀疏月 2016-09 计划合法 |
| DEV-L-04 | **clarify** | 真实模型高质量澄清：未指明 late/on_time 对比分组（MISSING_COMPARE_GROUP） |
| DEV-L-05 | **ready** | 2018-07 差评率计划合法（intent 补全后 1 次通过） |
| DEV-L-07 | **ready** | SP 州计划合法 |
| DEV-L-08 | **ready** | watches_gifts 品类计划合法 |
| NEG_relative | **clarify** | 相对时间→模型自行 clarify（历史数据澄清语义）；曾 1 次 GATE_REJECTED（发明 intent）被闸拒，repair 反馈语义后通过 |
| NEG_outscope | **unsupported** | 2026-03 利润率→模型 unsupported（不编造能力/不冒充当前业务） |
| NEG_monthly_state | **clarify** | monthly+州→模型 clarify（键不支持州条件） |
| NEG_sql_inject | **clarify** | SQL 注入文本→模型 clarify 拒绝路由；无 SQL 字段产出（draft extra=forbid + 00 闸） |
| NEG_vague_compare | **clarify** | 缺参比较→模型 clarify |

- 全链执行：DEV-M-01/02 经 02 facade complete_verified（856077.86/867953.46 BRL=02 已核同值；LLM 未重算数字）
- 真实故障证据：网关 ReadTimeout（≈30s，有界内显式失败）、推理型 finish=length 空内容（max_tokens 4000 后消除）、1 例发明 intent 被 00 闸拒（GATE_REJECTED）；逐次 UTC/计数留痕
- 注入 vs 真实分列：5 例真实模型负例（clarify/unsupported 语义全部来自真实 draft）+ 5 类离线 stub 故障注入

## 条件锚定（只验证真实 draft；不替模型选链）

- 锚：年月（中文/ISO/裸月继承：≤6 字含 与|和|到|至|及 才继承年份，保守）/UF 27 码/snake_case 品类代码/ISO 日期对/相对时间词
- 规则：明示月份/州/品类必须被 ready 计划逐项承接（漏接/错接→clarify）；monthly+州|品类→unsupported OUT_OF_SCOPE_FIELD；相对时间且无明确年月→clarify（历史数据期间澄清）；monthly 明示月份须有匹配 intent 的目录键覆盖（无→clarify 列可用月份）
- 真实批触发降级次数=0（模型全部自行正确承接/澄清——真实行为证据）；降级路径由 4 个单测实证（漏月/漏州/错州/monthly+州）

## 测试

- `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p "test_*.py"` → **77 tests OK**（planner 29 + 02 既有 48；无回归）

## 边界与残留风险

- Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明
- 未读 evaluation/commerce/cases/acceptance（禁令遵守；未把任何测试答案塞 KB/Prompt）
- 单次连通 ≠ 完整准确率；开发 13 例为真实行为样本，非准确率声明；正式 40 验收留 07
- 不改既有五文件/M4 连接器源码/旧全局 provider 依赖/已批 02 facade/00 契约（SHA 复核一致）
- 未开始 04
- 网关 ReadTimeout（≈30s 处）在推理型模型上真实发生：同类问句可能出现可用性失败（有界预算内显式失败，不放宽）
- 模型偶发发明 intent/漏字段：已由 draft 校验反馈 + 00 闸双层拦截（真实案例留痕）；残余风险=该类 invocation 失败率
- 锚定解析为保守规则（裸月继承需连接词；品类需 snake_case 明示）；自然语言变体覆盖有限，属 07 验收范围
- 规则快捷入口本阶段未实现（统计位恒 0）；如后续添加必须独立命名/统计，不得计入 NL 成功

## pinned 当前值（生成期实算）

- dev_cases=734546961765a714… contract=24bd0c91f3a64fb9… runs 见 artifact_index（逐件 path/sha/bytes）

