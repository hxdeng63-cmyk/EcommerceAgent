# M7 人工校准包（m7_human_calibration_v1）独立评审报告

**评审者**：独立原生 DSH-flash（native_tier=flash），会话 session-06954fc3-81ea-4efb-8b11-5cdaeaeac6ea；与生产者会话不同，未回滚任何他人工作。
**被审对象**：`C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\m7_human_calibration_v1` 冻结包（10 个作者文件），冻结清单 `E:\python\code\MultiAgent\docs\implementation\runtime\M7_HUMAN_packet_stopped_manifest.json`，SHA256=`cf4b2cd4ea6218a6f243bda0718cc5a17529b8a47f26724f2faf1b357f624e89`。
**生产者**：session-bd57f5c9-1a7c-4b81-a7d6-e77d0b5944b6 · job hub-9-mxn70ll9 · tier=pro · yijing/glm-5.4（按冻结清单 job 回执记录）。
**结论**：**PASS（无阻塞发现）** —— 就"已停止、等待人工确认的已暴露小样本校准包"这一身份而言：包真实、选样可独立复现、字段可回溯、无旧判断/预测/数值泄露、无敏感标识、人工字段全空、确认人/时间未捏造、边界声明如实。
**本评审不表示**：M7 完成、人工已确认、存在盲测集/独立 gold。`human_confirmed=false`、`counts_as_heldout=false`、`counts_as_m7_evaluation_complete=false`。

## 1. 核验方式
- 独立只读脚本 `review/verify_packet.py`（纯 Python 标准库）→ `review/verify_result.json`；33 项检查全部 PASS。
- 未运行作者 build_packet.py；未修改任何作者文件或 E 盘任何文件；无 DB/SQL/HTTP/模型API/网络/git 操作；核验后 10 个作者文件 SHA 与冻结清单仍逐一一致（C02）。

## 2. 冻结与输入真实性
- 冻结清单自身 SHA 与任务给定值一致；清单所列 10 文件逐一重算一致（无冻结后改动）。
- 6 个输入（cases.json / candidate_members.json / 技术方案 / 交付约定 / acceptance cases.json / m5_source_oracles.py）实际 SHA == packet.json == source_manifest == execution_report 记录；evidence_manifest 9 个输出 SHA/字节一致。
- cases.json `f3d58527…5439a8`；candidate_members.json `45c88764…10e1d4`（构建前后一致声明与现值吻合）。

## 3. 选样真实性（独立重算）
- pair 顺序三种口径（文件序 `[P1,P10,P2,…,P9]` / 自然序 `[P1..P10]` / 纯字典序 `[P1,P10,P2,P3,…]`）均与 packet.json 记录一致。原任务未限定 pair 排序口径；root 澄清接受该已暴露校准包使用明确自然序 P1–P4，不要求重抽为 P1/P10/P2/P3——本评审按此口径通过；candidate_keys 保持字典序不变（C06/C07）。
- 自然序前 4 个"有真实候选"的 pair = P1,P2,P3,P4（全部 10 个 pair 都有真实候选；P1–P4 各有 ≥3 个含非空正文的键，无缺额）。
- 每 pair 取 `queries[0]`（首个非空 query，zh；`queries[1]` 为 pt 对照）。
- candidate_keys 字典序前 3 个"在 candidate_members 中存在且有非空正文"的唯一键，与 packet selection_log 逐一相同：P1 `023231/027100/028098`；P2 `008788/009245/009970`；P3 `003402/022207/027143`；P4 `025654/043249/055702`；共 12 条（HC001–HC012），恰等于上限 12（C08–C10）。

## 4. 逐项字段关联与节选真实性（12/12）
- 全部 JSON 定位符逐一解析：pair/query/filter/`candidate_keys[idx]`/`member[idx]`/text/context 均与源值相等；12 条葡语节选均为源文本 ≤300 字符的精确节选（本批 12 条均全文、未截断、无额外掩码，长度簿记一致）；context（score/band/lg/state/ym）与 candidate_members 成员逐字段相等且仅用白名单字段；source_manifest 的 selection_relationships/text_copy_records 与 packet 一致（C11–C13）。

## 5. 泄露与敏感扫描
- 旧判断：147 条非空 reason 全量子串扫描，无非良性命中；作者报告的"87 条"口径 = 去重且长度≥6 的 reason 数，重算恰为 87（复现）；30 条 evidence 全部为评论原文逐字引用（与白名单正文重合），非引用 evidence=0，与报告一致（C14）。
- 3 个短词良性重合与 1 个定位符重合，见第 7 节明细。
- acceptance 的 expected/numeric_refs/query_plan 及 case query 内容 0 命中；blind_test_statement / label_source / human_confirmed 三字段与源逐字一致——"已暴露"身份如实（C15/C16）。
- relevance_policy 定义、default_on_uncertain=0、bilingual_pairs_share_relevant=true 逐字等于源；人工确认条款为交付约定文件精确子串；技术方案 15.1/15.2/15.4/15.8/16.1/16.3/G6/T11 引用均在源文件中（C17–C19）。
- email/CPF/CNPJ/电话正则在 5 个用户可见面 0 命中；"连续两个大写词"全名样式启发式 0 命中（C20）。
- packet.json 无 judgments / relevant_keys / uncertain / confidence / prediction / rank_score 类字段键；score 仅作为白名单评论评分上下文出现（C21）。

## 6. 人工字段空白与身份边界
- packet.json 12 条的 label/topic_tags/evidence_or_reason/note 全为 null；review_packet.md 12 节各 4 行标注为空；CSV 12 行标注列全空（C12/C23/C32）。
- 无确认人/确认时间捏造：递归扫描 confirm*_by/at、annotator、confirmer 键均无值；无"已按格式填写的回复行"（README/packet/build 中 `确认人标识｜确认时间｜HC001｜相关/不相关/不确定｜…` 均为格式模板说明，非已填回复）。真实回复原文/时间/包 SHA 留待 root 与实际用户，作者未代填——符合要求（C27）。
- 身份标志逐处一致：`human_confirmed=false`、`gold_status=AWAITING_HUMAN_INPUT`、`agent_prepared=true`、`exposed_cases=true`、`counts_as_heldout=false`、`contains_sql_numeric_gold=false`（packet.json + execution_report.json）；README / review_packet / execution_report.md 三份文档均明示（C25/C26）。
- 无"M7 完成/通过、human_gold 可用、盲测集已建"类过度声明；README 明确否定 M7 完成与 human_gold 可用，review_packet 明确"不是留出集、不是盲评"（C28/C29）。
- CSV：UTF-8 BOM（EF BB BF）、表头精确、12 行仅中性 ID（packet_id/HCxxx）、无公式注入前导符（C22–C24）。
- AI 中文直译：`ai_assisted=true`、`original_prevails=true`、`implies_label=false`，12/12 均标注"AI 辅助、非人工"；译文文本内无标签判断措辞（C33）。
- build_packet.py 仅标准库 import、无网络/子进程令牌（C30）；execution_report 计数/会话与实测一致，provider/model/tier 保留 null 未回填（C31）。

## 7. 良性重合明细（不构成泄露）
| 字符串 | 旧判断出处 | 包内出现处 | 判定 |
|---|---|---|---|
| 质量差 | P2 `rk_…_009970`（=HC006 候选）reason，relevant=0 | HC006 展示的葡语原文 `produto de ma qualidade` 的直译"产品质量差" | 源文本固有内容；未泄露 relevant=0 结论 |
| 未收到 | P3 `rk_…_046045`、P5 `rk_…_028121`（均未入选）reason | HC003 展示原文 `Não recebido` 直译"未收到" | 与入选键无关联的巧合短语 |
| 发错货 | P4 `rk_…_070964`（未入选）reason | P2 中文 query"商家发错货了"（合法展示） | 与入选键无关联的巧合短语 |
| `rk_…_027143` | P3 uncertain_or_disputed 所列键 | HC009 的 candidate_key（定位符） | task 允许 candidate_key 展示用于真实性复核；disputed 结论本身未展示 |

## 8. 局限（不可核验项，如实列出）
1. 历史行为不可核验：作者自报曾见 P1 旧 judgments、曾在 TEMP 写 6 个脚本后删除——无法核实删除或"E 盘历史零写"；冻结清单已保留该自报偏差，本评审不据此声称"严格全工作区零越界"。
2. `execution_report.json` 的 `"e_drive_writes": "无（仅读取输入文件）"` 描述最终构建行为；与冻结清单所记历史 TEMP 脚本偏差并存，以冻结清单为准（非阻塞观察）。
3. 泄露/敏感扫描为正则与子串匹配；"无完整姓名"仅能给出启发式 0 命中，不能穷尽证明。
4. `m5_source_oracles.py`"仅读文件头未运行"是作者声明，产物无法反证；本评审仅核其 SHA 及包内无其数值。
5. provider/model/tier 未接入任何模型 API 独立验证，按冻结清单（job 回执）记录为准。
6. `review.json` 无法包含自身 SHA；`review.md` 的 SHA 在 review.json 指纹中给出。
7. 本评审仅覆盖该冻结包的真实性与边界，不评审 M7 整体完成度；MC07 未授权任何源修改，本评审零源改动、零回滚。

## 9. 指纹
见 `review.json` 的 `fingerprints`（实际绝对路径 → SHA256，含本评审脚本 verify_packet.py 与结果 verify_result.json）。