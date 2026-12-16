# M7 人工标注规范 / 已暴露样例确认包（m7_human_calibration_v1）

**身份**：`human_confirmed=false` · `gold_status=AWAITING_HUMAN_INPUT` · `agent_prepared=true` · `exposed_cases=true` · `counts_as_heldout=false`

## 目的

让实际项目用户**提前确认标注规则**并试标 **12 条真实已有样例**，减少以后的人工等待。本包由原生 DSH-pro（agent `lead`）独立准备，**不是** M7 评估的完成件，**不是** 假 gold，**不含**任何人工标签，**不含**任何 SQL 数值 gold。旧 AI 判断、模型互审、计划同意或「继续」均不算人工确认。

## 边界声明

- **已暴露校准样例，不算留出集**：样例取自 M4 语义标签支持集 P1–P10（`cases.json`，agent_assisted、human_confirmed=false）。`evaluation/commerce/cases/acceptance/cases.json` 的 `blind_test_statement` 已写明旧 M4 二十题（P1–P10 中/葡）的评论语义检索与 ranked 相关集**早已公开**。本包不能冒充独立盲评；后续真正未暴露的留出集需另建。
- **标签全部空白**：每例 `label`（相关/不相关/不确定）、`topic_tags`、`evidence_or_reason`、`note` 均为空（CSV 空字符串、packet.json 为 null），**待真实人员填写**；未预选「相关」，未填任何模型推荐。
- **SQL 数值正确性属于独立源 oracle**（`evaluation/commerce/cases/oracle/m5_source_oracles.py`，本次仅读文件头、未运行）。人工只确认问题含义/口径与候选评论的相关性，不是确认模型自算数值。
- 本包**不代表 V1/M7 完成或通过**；`human_gold` 尚不可用。

## 固定抽样（不挑选、不替换）

pair_id 自然序（P1, P2, P3, …）取前 4 个有真实候选的 pair → 每 pair 取源中第一个非空 query（均为 zh，另一语种 pt 仅供对照）→ `candidate_keys` 字典序取前 3 个可在 `candidate_members.json` 找到且有非空已脱敏正文的唯一 candidate → 共 **12** 条（HC001–HC012）。实际结果：P1/P2/P3/P4 各 3 条，输入充足，无缺额。所有 candidate_keys 均能在 candidate_members 中找到；若按纯字符串字典序，前 4 个 pair 会是 P1, P10, P2, P3（已在 packet.json 记录，供核对）。

白名单字段：`pair_id / query / structured_filter / candidate_key / text / score / band / lg / state / ym`。**从不复制**：`relevant_keys`、`judgments`、`uncertain_or_disputed`、`theme`、任何 predicted 相关性/置信度/排序分数、acceptance `expected` 数值。

## 脱敏与译文

- 评论正文为源中已脱敏文本的**副本**，节选 ≤300 字符（本次 12 条均未截断）；副本再扫显眼邮箱/电话/CPF-CNPJ，本次 **0 条**需要额外掩码。
- `score`=评分 · `band`=评分档 · `lg`=物流状态 · `state`=客户州 · `ym`=购买年月（字段含义按源字段名/取值与 structured_filter 键对照推断，未查数据字典）。
- 中文直译为准备 agent 用自身语言能力生成的 **AI 辅助直译**（非人工、非翻译 API），仅供参考；**葡语原文为准**；译文不暗示任何标签。

## 操作规则（供确认）

1. **相关**：候选评论的已脱敏正文**本身**表达了该 query 所问的语义（对本单的投诉/赞扬）。
2. 结构化过滤命中（评分档/物流/月份/州吻合）**不构成**相关。
3. 同义不同表述按语义判，不按词面命中判；中文问、葡语评论属正常跨语言情形。
4. 无法判断时选 **不确定**，并在 evidence_or_reason 写明原因。源策略对自动标注设 `default_on_uncertain=0`（不相关）；人工是否沿用该默认，请一并确认。
5. 只依据给出的原文/译文与上下文判断，不参考任何模型推荐、排序或旧判断。
6. 规则出处：`cases.json $.relevance_policy.definition`；技术方案 15.1 / 15.2 / 15.4 / 15.8 T11；16.1 M7、16.3 G6。
7. 填写方式二选一：在 `annotation_template.csv` 填 label 等列；或直接回复下述单行格式。
8. 回复格式：`确认人标识｜确认时间｜HC001｜相关/不相关/不确定｜可选主题｜证据/理由`（每条一行）。
9. 实际回复原文、时间、包 SHA 由**后续 root** 记录；本包不代填。
10. 人工确认条款：交付约定「V1.0.0 完成条件」第 4 条——人工记录由实际人员提供，不用 AI 结果冒充。

## 文件

| 文件 | 说明 |
|---|---|
| `review_packet.md` | 12 条样例（含原文、AI 辅助直译、上下文、来源路径），每例标注字段空白 |
| `annotation_template.csv` | `packet_id,item_id,label,topic_tags,evidence_or_reason,note`；UTF-8 with BOM；仅中性 ID，无评论自由文本 |
| `packet.json` | 机器结构；labels 全 null；选择规则、来源、译文标记、已暴露身份 |
| `source_manifest.json` | 输入文件 SHA/大小（读前/读后一致）、选中 JSON 关系、文本副本截断/掩码记录 |
| `evidence_manifest.json` | 全部输出的 SHA/字节（不含自身） |
| `build_packet.py` | 纯 stdlib 构建脚本（不导入产品模块） |
| `ai_translations.json` | AI 辅助直译源（非人工） |
| `execution_report.json/.md` | 接口、选择计数、检查结果、边界；`ready_for_review` / `stopped_writing`，不自审通过 |

状态：**ready_for_review**，本 agent 已停止写入；待独立原生 Flash 只读核通过后，由 root 提交实际用户确认。
