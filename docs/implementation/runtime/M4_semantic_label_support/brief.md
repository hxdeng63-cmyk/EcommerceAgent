# M4 语义查询标注支持（silver 草案）brief

状态：`awaiting_final_corpus_gate`（准备完成，等待最终 03 corpus 门）
性质：`label_source=agent_assisted`，`human_confirmed=false`——**代理辅助 silver 标签，不是人工金标，不代表真实 human Recall，不宣称任何 Recall 阈值或 G4 已过**。本草案未实施、未审批。

## 输入绑定与失效规则
- 仅绑定：`corpus_manifest.json` SHA256 `575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad`；`review_key_map.jsonl` SHA256 `4df9807f0f8d9c9f29562363d334052603e2b2bb294c5e907ff2cbadd820989e`；corpus_version `9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f`（03 主 pro 已生成、尚未独立 pass）。
- 若最终 03 corpus（任一输入字节）发生变化，本草案**自动失效**，由 root 重新确认后再生成；04/06 执行者不得在看到检索返回后修改 expected。冻结由 root 以实际观察与文件 hash 的 attestation 记录确认；cases.json `created_at` 为构建时系统 UTC 时钟读数、文件 mtime 为文件系统记录（经 time_metadata_v1 修正，原件存 history/time_metadata_v1/）。

## 候选宇宙声明（重要）
**全部 800 条本批样本只是本次评测的候选宇宙**：每个 case 的候选集 = 结构化过滤在其中的切片，相关集完整性只相对该候选集成立；**不是全数仓的召回标签**，任何覆盖率/召回结论只限该宇宙，不得外推全仓。

## 10 对双语查询（zh/pt 同过滤、同候选、同相关集）
| pair | 主题 | 过滤（score_band/logistics/州/月） | 候选 | 相关 |
|---|---|---|---|---|
| P1 | 超期未送达且商家不解释/不回应 | bad/late/2018-03 | 16 | 2 |
| P2 | 发错货/商品与订单不符 | bad/on_time/2018-07 | 13 | 3 |
| P3 | 到货即破损/缺陷 | bad/on_time/2018-02 | 7 | 2 |
| P4 | 多件订单只到一部分 | bad/on_time/2017-11 | 10 | 5 |
| P5 | 取消/退款无下文 | bad/other/RJ | 8 | 2 |
| P6 | 卡在邮局需自取/未投递到家 | mid/late/SP | 11 | 3 |
| P7 | 提前/快速送达（正面物流） | good/on_time/2017-06/SP | 9 | 5 |
| P8 | 难例：配送出问题但整体满意 | good/late | 25 | 4 |
| P9 | 与描述/宣传不符（成色/规格/尺寸/包装） | bad/on_time/2018-08 | 7 | 3 |
| P10 | 难例（否定）：仅外包装受损商品完好 | good/on_time/2018-04 | 41 | 1 |

候选合计 147，逐条 0/1 判词齐全；相关合计 30（每对 1–5）。P10=41 超出 30 为有意保留（否定型难例需要足量"商品完好/包装完好"反向干扰，逐条完整标注）。

## 判定策略（policy_version=m4-semantic-label-policy-v1）
- relevant=1 当且仅当该候选 sanitized_text 本身表达查询语义（对本单的投诉/赞扬）；过滤命中不直接构成相关；按语义判不按词面命中判；**不确定保守判 0 并记入 uncertain_or_disputed**（P1 045540、P3 027143、P6 073744、P8 038072 等）。
- 查询为自然语言改写，不含 review_key/order_id/文档 ID，也不复制任何单条评论的独特字符串做精确匹配；每对 zh/pt 查询共享同一 relevant 集，避免反向拟合。相关候选附**逐字 PT 原文片段**（已由校验器对 review_key_map 做子串级核对）。

## 候选筛选算法（确定性，可重跑）
过滤只用 03 已存在业务字段（score_band / logistics / customer_state / purchase_ym，来自 review_key_map 的 strata 与 order_metadata）；命中**全部**入选（不抽样）；排序 = sha256(`m4-corpus-seed-20261204`|review_key) 升序（与 corpus 抽样同一排序原语）。`gen_candidates.py` 独立纯源实现（不 import 任何被测检索/分析模板），`validate_cases.py` 重算双跑比对一致（105/105 通过，详见 validation_report.json）。

## 局限（如实）
1. silver 单标注源：无第二标注者/仲裁，边界样本（泛化短文本如"Empresa sem credibilidade."）判 0 属保守选择，可能存在语义漏标风险已用"候选集内完整逐条"压到最低，但不能等同人工一致率。
2. 文本为 DS02 脱敏后 PT（mask 后原文），查询设计基于可见语义；未使用翻译/主题字段（03 中为 null）。
3. 结构化过滤字段是否被 05/06 CLI 暴露为用户过滤面属后续阶段问题；本草案只要求字段存在于 02/03。
4. 候选宇宙=800 条批次；对全仓的任何外推无效。

## 产物
`cases.json`（唯一权威数据）、`gen_candidates.py`、`build_cases.py`、`validate_cases.py`、`validation_report.json`、`candidate_members.json`（确定性中间产物）。文件间不含互相 hash；绑定见 `support_manifest.json`。
