# M4-06 独立计分 checker 准备建议（第二实现对照；非执行/审批/无真实成绩）

> 独立辅助者只读准备，2026-12-04T14:36:31Z（系统 UTC 实读）。05 正式 flash 审批中、06 未开始——本稿仅为独立指标计分核对做准备，不提前执行正式 06。

## 冻结输入核验（只读，未修改）
- `M4_semantic_label_adoption.json`（SHA `0f1eb52c…`）：status=accepted_as_frozen_evaluation_input；**10 pair / 20 query / agent_assisted / human_confirmed=false**；semantic canonical SHA `ad243faa…`；`required_next` 明示 06 不得据返回改 expected。
- 冻结 `cases.json` 实算 SHA **`f3d58527…` 与 adoption 记录全等**；原输入 `575822ec…`/`4df9807f…` 复算一致未变。
- 每题相关数均 >0：P1=2, P2=3, P3=2, P4=5, P5=2, P6=3, P7=5, P8=4, P9=3, P10=1（双语同集，合计 30 键/20 题）。

## checker（Temp/m4_06_scoring_oracle/scoring_checker.py，SHA `2637a074…`）
纯函数 `score_query` / `score_all`（显式期望规模 10 pair/20 题）/ `synthetic_math_fixture`；`Fraction` 精确分数 + 8dp 串；**零被测实现导入**（06 未写）、零 DB/检索。输入契约：统一 JSON `[{case_id, pair_id, lang, ranked_keys, candidate_keys, relevant_keys}]`——真实 06 输出由 root/独立审批者转换结构，不得据此改 labels。

**固定 20 题完整性**：恰 10 pair × {zh, pt}、双语齐、同 pair 双语 relevant 全等（bilingual_pairs_share_relevant）。
**硬失败（FAIL_INPUT，不计分、不得静默过滤美化）**：`RANKED_DUPLICATES`（重复 ranked key）、`RANKED_OUT_OF_CANDIDATES`（返回不在 candidate 列）、`RELEVANT_EMPTY`（相关数 0——通用策略须显式策略字段；本冻结集均 >0，出现 0 即输入错误）。
**计分**：只按真实 top-5——Recall@5=前 5 命中相关数/|relevant|、MRR@5=首个相关位次倒数（未命中或位次>5 = 0）；**相关项排第 6 不计**；输出宏平均/微平均/分母/语言组逐项；结果强制携带 scope 字段：**相关标注仅 800 语料宇宙，不得外推全库召回**。
**独立性**：正式 runner 不得导入本 checker 充当其自身期望——仅作第二实现对照。

## 自验证（synthetic_math_fixture，非 Olist 记录/非性能成绩）
命令 `.venv/Scripts/python.exe Temp/m4_06_scoring_oracle/scoring_checker.py` → **exit 0**，**16/16 checks 过**（计数动态取自 checker_self_test.json checks 数组长度与 ok 计数；v1 报告误写 12/12，原字节存 Temp/m4_06_scoring_oracle/history/report_count_fix_v1/）。期望由 Fraction 手推独立核对：
- macro Recall@5 = **7/12** ≠ 微 Recall@5 = **5/8**（宏≠微实证）；macro MRR@5 = **5/8**；
- per-query：m1-zh 2/3/1、m1-pt 2/3/1（**c@6 不计**：first_relevant_beyond_top5_rank=6、hits=2）、m2-zh 0/0（未命中）、m2-pt 1/1/2；
- 拒绝样例实证：重复 ranked / 越界 ranked / 空 relevant → 各自硬失败码。
结果件 `checker_self_test.json`（SHA `db8939a6…`）。开发修正（如实）：fixture 双语 relevant 未共享（违反冻结规则，已改同集）；per-query 比较误用浮点串（已改 exact 字段）。

## 边界
**没有 20 题真实结果——本稿不含任何实测 Recall/MRR，不使用"完成/通过/G4"措辞**；不预执行 06、不改模型/服务、不派子 agent；adoption 是冻结评测输入的接受而非性能批准；正式 06 期望不得由本 checker 代替。root 将 checker 对照用途交正式执行者/独立审批者。
