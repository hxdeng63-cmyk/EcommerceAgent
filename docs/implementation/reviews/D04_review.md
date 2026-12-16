# D04 审批记录 — 统一指标与清洗契约（M1 语义基线 + G1）

> **判定：`pass`** ｜ review_id=`D04-review-5` ｜ round=5 ｜ 阻断 0 ／ 累计闭环阻断 6 ／ 非阻断 17
> 审查时间：2026-12-03T17:42+08:00　｜　data_version=`b3fefce7bcb20ab2…`　｜　M10 policy=`comparability-policy-v2-conservative-tail（2026-12-03，功能层本轮字节未变）`
> 范围：仅审 D04；未修改任何执行产物；**G1 由 root 宣告**；未启动 D05；未对整个项目上线作任何判断。

## 1. 审批人身份（原生收据）

| 项 | 值 |
|---|---|
| 角色 | `独立DSH审批子Agent（未参与执行，非主root；不修改执行产物）` |
| 通道 | `native flash（root 经 DSH MCP 直派）——与 round-1~4 同一审批会话` |
| job | `hub-16-mx78jcl9` |
| session | `session-c698a220-0fbe-4b46-b22e-c284e0b30eac` |
| tier | `flash` |
| provider | `yijing` |
| model | `MiniMax-M3.1-Flash` |

- **身份收据**：docs/implementation/runtime/D04_flash_review_dispatch.json（sha256 75afe0b18949ec6a0ddc4ce8cdb1a063e193d75d2bd43f94b6477c283f6e29a2；id=hub-16-mx78jcl9，sessionId=session-c698a220-0fbe-4b46-b22e-c284e0b30eac，tier=flash，provider=yijing，model=MiniMax-M3.1-Flash）——同一收据，五轮未变
- **交叉核对**：D04_pro_review_dispatch.json 不存在 → 非 pro 通道；模型名按原生收据记 MiniMax-M3.1-Flash；sequential_status.stages.D04 与收据一致
- **本轮增量核验**：先以 round-4 指纹定改动面（改 5 / 新 5 / 删 0 / 未变 33；功能层 SQL/注册表/源工件/测试字节未变）→ 复用 review-4 的 14 项检查与 23 月双侧重算；再按本轮改动面增量核验：(a) 历史结果文件与 pre-B06 快照深比对（仅新增 _metadata、零数值改动）；(b) 当前 M10 指针唯一性与 policy-v2 链、2018-08 结论（与源侧 23 行 0 处差异、链与我独立推导的 18 月完全相同）；(c) superseded_marker.json 的 pre 字节哈希与 round-4 指纹比对；(d) 全 scope 旧表述/旧指针扫描；(e) M11 百分比独立精算（0.039636809…%）；(f) validate + 临时目录重生成 diff + 34 项交付指纹 + 回归测试 -X utf8 24/24。按 root 指示未连库、未重算源侧、未重做 D03 或 Doris 环境。
- **临时脚本**：C:/Users/Administrator/AppData/Local/Temp/d04_review/*.py（全部核验脚本与中间结果均在系统临时目录）

## 2. 阶段验收逐条结论

| 阶段验收标准 | 结论 | 说明 |
|---|---|---|
| 核心指标每项都有可执行定义及真实结果 | **pass** | 9 项定义与结果齐备；M10 policy-v2 的 SQL + 源侧 + 月状态工件 + 唯一当前指针四件套在案 |
| 数量和金额对账成立 | **pass** | M01=13,221,498.11；M02=96,478；M04=137.04；23 月 Σ=M01；M13=6,534/96,470（排除 8）；M11 74 类/UNKNOWN 170,726.63；M10 policy-v2 两侧 23/23 一致、18 月可比链 |
| 口径变化有定量说明 | **pass** | policy-v2 边界逐月定量（18 full_in_sample / 2 tail / 3 sparse）；旧 policy-v1 结果显式标作废并留档；M11 Δ5,240.58≈0.0396%（精算） |
| 完整月份与评价排序无隐式假设 | **pass** | 23 月显式；2016-11 真实缺月；2018-08 尾部月显式排除且原额保留；代表排序两规则并列、review_key 全序经 99,224 行独立复算成立 |
| 结合 D03 粒度/字典确定后通过G1 | **pass** | data_version 64 位绑定 D03 已批值并复算一致；has_items/未知类别/稀疏月/尾部月/尺寸缺失均引 D03 实测；第7章编码锚定、authority、M10 覆盖策略与 M11 归集规则定义↔实现均无分叉 → G1 可由 root 宣告 |

> 上一轮唯一阻断 B-06 已闭环：执行报告 key_results.m10_comparability 与 MD 重建为 policy-v2 唯一当前结论（可比链 2017-02..2018-07 共 18 个月、2018-08=cur_tail_coverage_unverified/comparable=false/原额 838,576.64 保留、monthly_comparability_full 23 行与源侧 0 处差异、四件当前结果指针、机器重建来源声明），旧 policy-v1 结果在两份历史结果文件中加按指标 _metadata.m10_superseded 标记且原值原样保留（深比对仅新增 _metadata、零数值改动），并新增 review4_pre_supersession/ 字节快照与 superseded_marker.json（其 pre 哈希与本轮 round-4 指纹逐字一致）。policy-v2 功能层（SQL/源计算/月状态工件/测试）本轮字节未变，review-4 的 14 项检查、23 月双侧 coverage 重算与 24 项测试复用成立；M11 百分比精算订正为约 0.0396%（差额/金额/类数不变）。本轮 10 项增量检查全部通过，残留仅元数据/文案/格式级非阻断项，无实质阻断。

## 3. 改动面（先比对 round-4 指纹再定增量边界）

改动 5 ／ 新增 5 ／ 删除 0 ／ 未变 33 —— policy-v2 功能层（SQL/注册表/源工件/测试）字节未变，review-4 已通过证据复用。

## 4. 阻断项

**本轮 0 项。** 累计阻断闭环：

| ID | 标题 | 闭环轮次 | 结论 |
|---|---|---|---|
| B-01 | 口径变化未如实声明（shipping 234 vs D03 已批 239） | — | 两谓词并存各定量：日期截断差 234（主口径）/时间戳级差 239（D03-review-2 基线口径），行级差 5、边界语义与基线关系均写入 cleaning_contract 与 difference_report；『239 不可由自然口径复现』表述已删除。我的独立复算：234/239/112650 行完全一致。 |
| B-02 | 清洗契约证据引用悬空 | — | evidence_ref 改为 docs/implementation/D04/cleaning_diagnostics.json → shipping_lag，该文件确有 shipping_lag 且含两谓词实测与计数；悬空引用消除。 |
| B-03 | 缺 V1.0 第7章编码 ↔ 新 metric_id 显式映射；新 id 与第7章同号异义 | — | 注册表新增 v1_0_chapter7_mapping（M01–M20 全枚举、7 项 implemented、13 项显式本轮未实现、2 个扩展项单列），metric_id 改为语义化命名并附 spec_code；生成文档拆为『本命名空间 metric_id+spec_code』『第7章编码↔本命名空间』『legacy↔本命名空间』三表，第7章编码不再与本命名空间 id 混列。 |
| B-04 | 注册表 authority 指向的文件/章节无业务定义 | — | authority 改为 技术文档/CommerceAgent_技术方案_V1.0.md §7.1/§7.2/§7.3，并附 statement 声明唯一事实源与禁止按编号对齐；生成文档抬头同步。 |
| B-05 | M11 UNKNOWN 归集规则：注册定义与参照实现不一致 | 3 | 采纳 root 选项 (b)：注册表 grain_conventions.unknown_category 与 m11.definition 改为『UNKNOWN 仅含空品类；未译 2 类保留葡语原名、不并入 UNKNOWN、不虚构译名（D07 展示：原名+未翻译标志）』，与既有参照 SQL/源侧实现（原名 CASE）一致；生成文档清洗契约摘要同步；difference_report 新增 m11_unknown_convention 留档两规则定量（74 类/UNKNOWN 170,726.63 ↔ 73 类/175,967.21，Δ5,240.58 BRL=0.0397% M01，仅类别归集、不影响 M01 总额）与 D07 消费说明；M11 SQL、实测 results、源计算三者字节未变。全部 scope 文件扫描『未译…归 UNKNOWN』旧表述命中 0，声明唯一。 |
| B-06 | round-4 执行报告摘要/正文仍发布被取代的 policy-v1 M10 可比结论 | 5 | 执行报告 key_results.m10_comparability 重建为 policy-v2 结构（policy_version + comparable_chain 2017-02..2018-07（18 月）+ chain_note + aug_2018{金额保留/cur_tail_coverage_unverified/comparable=false/mom_pct=null} + monthly_comparability_full 23 行 + current_results_pointer 四件指针 + 机器重建来源声明）；ER.md『M10（唯一当前结论·policy-v2）』同步；两份历史结果文件加按指标 _metadata.m10_superseded 标记（policy-v1 原值原样保留、数值零改动）并新增 review4_pre_supersession/ 字节快照与 superseded_marker.json；M11 百分比精算订正为约 0.0396%。 |

## 5. 非阻断项

| ID | 领域 | 状态 | 结论/建议 |
|---|---|---|---|
| N-01 | m02 exclusions 表述 | closed（round-2 已订正） | 改为『orders_without_items 全状态=775，其中 delivered=0——本轮 delivered 无明细实测为 0，数值巧合但不改变口径差异』。 |
| N-02 | m06b/m15『review_key 唯一性』——round-1 审查脚本投影错误 | withdrawn_and_corrected | 经按 source_ordinal/真实逻辑行索引独立复算全部 99,224 行：mapping 文件 99,224 行、distinct source_ordinal=99,224、distinct review_key=99,224、ordinal==逻辑行号 99,224/99,224、expected rk_{sha16}_{index:06d} 逐行一致、duplicate ordinal/key=0；789 组重复 review_id（2 行×764 + 3 行×25，共 1603 行、额外 814 行）各自真实 ordinal 互异（共用同 ordinal 的组数=0）。round-1 所述『789 个 review_id 共用同 ordinal / 814 行非全序』系我用 setdefault(review_id) 压扁后反投影所致，属审查方脚本错误，非 DS02/D03/执行器实现问题。DS02/D03/执行器实现正确，保持不变；注册表『源行序号唯一→全序无并列』表述成立，无需修改。 |
| N-03 | m15 非表依赖未入 source_artifacts | closed（round-2 已登记） | 新增 source_artifacts 段，登记 review_key_source_map.jsonl 及其角色与 used_by。 |
| N-04 | m15 DS08 参照 SQL 用 GROUP_CONCAT 回连，对同订单内重复 review_id 不稳健 | open（非阻断） | 改用 ROW_NUMBER() 窗口，或在 SQL 注释写明依赖『同订单内 review_id 唯一』这一已实测前提。 |
| N-05 | data_version.method 复述不精确 | closed（round-2 改为指向原文） | algorithm_reference 改为指向 table_manifests.json → dataset_version_block.method 原文（含九类输入/字典序/无尾分隔符）。 |
| N-06 | data_version 只存 16 位前缀 | closed（round-2 存 64 位完整值） | 改为 d03_dataset_version_full64 = b3fefce7bcb20ab2ce120d69140747c887d34f5f157e73893627f46d6da12ff3。 |
| N-07 | 交付清单漏列 scope 内产物 | closed（round-2 全覆盖） | deliverables_files 声明 31 项，hash/bytes 31/31 相符，scope 内漏列 0。 |
| N-08 | commands_executed 非字面命令 | closed（round-2 已给字面） | 补入字面 MySQL 连接命令（认证以占位符表示、凭据零落盘）。 |
| N-09 | answer NULL 分支未被数据覆盖 | closed（round-2 已分列声明） | cleaning_contract.review_answer_null_sort 改为『answer NULL 显式排最后（防御规则）；源实测 answer NULL=0 行（防御与实测分列）』；我独立复算亦为 0 行。 |
| N-10 | 交付的回归测试在项目默认 Windows GBK 控制台下崩溃 | mitigated（非阻断残留） | 执行报告已给出可运行命令 `python -X utf8 tests/metrics/test_metrics_v1.py`，本轮实测 20/20 PASS、exit 0；测试脚本字节未改，裸跑（无 -X utf8）仍会 UnicodeEncodeError——建议后续在脚本内固定 UTF-8 输出。 |
| N-11 | legacy_control_rerun.json 证据粒度较 round-1 下降 | open（非阻断，新） | 保留 rerun_rows/snapshot_rows（或显式指向 round-1 证据文件），使控制重跑自带可核验明细。 |
| N-12 | M13 参照 SQL 的 unparsable 分支为结构性常量 0 | open（非阻断，新） | 在 SQL 注释中写明『MySQL 侧为类型化列 ⇒ unparsable 结构性为 0；解析校验在源侧执行』，避免下游误读为未实现。 |
| N-13 | v1_0_chapter7_mapping.coverage_statement 计数措辞 | closed（round-3 已订正） | coverage_statement 已由『8 项』改为『9 个 metric_id（7 项对应第7章编码 + 2 扩展 ID）』，与注册表 9 指标一致。 |
| N-14 | 执行报告 prior_review 指针滞后一轮 | open（非阻断，新） | prior_review 指向紧邻上一轮 review_id/verdict（review-4 / fail），或删除该字段以免与审批记录产生两个来源。 |
| N-15 | 交付清单未覆盖本轮新增的历史留档文件 | open（非阻断，新） | 把这 5 个文件补列进 deliverables_files 及其 sha256/bytes，使指纹面覆盖完整。 |
| N-16 | M11 百分比精算注释的小数位笔误 | open（非阻断，新） | 把 pct_correction_note 的 0.039643% 改为 0.039637%；若希望历史 banner 同步，可一并标注或订正。 |
| N-17 | 执行报告 MD 同一句重复 4 次 | open（非阻断，新） | 去重为一句。 |

## 6. 历史订正（保留，不覆盖）

### D04-review-1 / N-02 — 撤回并订正审查方自身错误（2026-12-03T16:40+08:00）

- **错误结论**：『review_key 对 distinct review_id 唯一；789 个 review_id 各 2 行共用同 ordinal；814 行不具严格全序』
- **更正事实**：mapping 文件 99,224 行，distinct source_ordinal=99,224、distinct review_key=99,224、duplicate ordinal/key=0；ordinal==逻辑行号 99,224/99,224；expected rk_{源sha16前16}_{index:06d} 逐行一致；789 组重复 review_id（2 行×764 + 3 行×25，共 1603 行、额外 814 行）各自真实 ordinal 互异（共用同 ordinal 组数=0）
- **根因**：round-1 审查脚本以非唯一 review_id 作 dict 键（setdefault）压扁源行，再反投影制造 814 条假差异；错误在审查方，不在 DS02/D03/执行器
- **对阶段的影响**：无——B-01..B-04 与 N-02 无关；DS02/D03 已批实现保持不变，本轮不修改任何已批资料
- **证据**：`Temp\d04_review\r2_n02.py；docs/implementation/runtime/D04_review_key_supporting_audit.json`

## 7. 各轮历史摘要

| 轮次 | review_id | 判定 | 阻断 | 检查 | 下一阶段动作 |
|---|---|---|---|---|---|
| 1 | `D04-review-1` | **fail** | ['B-01', 'B-02', 'B-03', 'B-04'] | 22/26 | fail → 退修（只修 B-01..B-04 具体阻断项并保存差异），由同一独立审查者复审；G1 未放行，未进入 D05 |
| 2 | `D04-review-2` | **fail** | ['B-05'] | 19/20 | fail → 仅需修 B-05（二选一并保持注册定义与参照实现一致，定量留档）→ 交同一独立审查者复审；G1 仍未放行，未进入 D05 |
| 3 | `D04-review-3` | **pass** | ['B-01', 'B-02', 'B-03', 'B-04', 'B-05'] | 11/11 | pass → D04 阶段验收通过；G1 由 root 宣告后进入 D05（不由本审批启动） |
| 4 | `D04-review-4` | **fail** | ['B-06'] | 14/15 | fail → 仅修 B-06（执行报告摘要/正文改为 policy-v2 结论 + 历史结果加作废标记）→ 交同一独立审查者复审；G1 未放行，未进入 D05 |
| 5 | `D04-review-5` | **pass** | ['B-01', 'B-02', 'B-03', 'B-04', 'B-05', 'B-06'] | 10/10 | pass → D04 阶段验收通过；G1 由 root 宣告后进入 D05（不由本审批启动） |

### 执行者自述迭代历史（保留，不覆盖）

1. round1：ch7 对照缺失/authority 指错/证据键悬空/shipping 单谓词——全修
2. round2 对账初版跨精度比较误报 M10——按注册精度 q4 归一（值一致）
3. round2 复核 814 假差异（审查脚本 setdefault(review_id) 压扁）；执行器/D03 实现正确保持
4. 执行器两处笔误（键名/walrus）修复重跑
5. round3：仅 B-05 纯文档/注册表订正（root 选 b）——UNKNOWN 只含空品类；未译 2 类保留原名+未翻译标志；M11 SQL/实测/源计算字节不变
6. round4：M10 引入 policy-v2-conservative-tail 覆盖/履约 cohort 策略（SQL v1.2 + 源侧同规则 + 月状态工件）；初版 cohort 域错配（签收日）已订正为下单月域并留痕
7. round5：B-06 纯报告订正——key_results.m10_comparability 由 policy-v2 工件机器重建（唯一当前结论）；历史结果文件加按指标 supersession 元数据；MD 可比链同步；0.0397→0.0396 精算。计算/策略/SQL/源代码零改动、零重跑

## 8. 本轮增量检查项（期望 / 实际 / 结论 / 证据）

| check_id | 领域 | 结论 | 证据 |
|---|---|---|---|
| `D04R5-C-01` | 身份收据（同一独立审批会话，第 5 轮） | **pass** | `docs/implementation/runtime/D04_flash_review_dispatch.json` |
| `D04R5-C-02` | 改动面（先比对 round-4 指纹）——功能层零改动，复用 review-4 的 14 项检查 | **pass** | `Temp\d04_review\r5_surface.py；docs/implementation/reviews/D04_review.json.fingerprints（round-4）` |
| `D04R5-C-03` | B-06 闭环：唯一当前 M10 指针 | **pass** | `docs/implementation/D04/execution_report.json.key_results.m10_comparability.current_results_pointer；docs/implementation/D04/execution_report.md『M10（唯一当前结论·policy-v2）』；docs/implementation/D04/v1_mysql_results.json._metadata；docs/implementation/D04/v1_source_independent.json._metadata；docs/implementation/D04/review4_pre_supersession/superseded_marker.json` |
| `D04R5-C-04` | 可比链 2017-02..2018-07（18 个月）与 2018-08 排除 | **pass** | `docs/implementation/D04/execution_report.json.key_results.m10_comparability；docs/implementation/D04/v1_source_m10.json；Temp\d04_review\r5_arith.py` |
| `D04R5-C-05` | 旧 policy-v1 结果：仅历史且数值未变（metadata 之外零改动） | **pass** | `Temp\d04_review\r5_diff.py（pre-B06 快照 vs 现行文件深比对）；docs/implementation/D04/review4_pre_supersession/` |
| `D04R5-C-06` | 其他指标与已批证据未变 | **pass** | `Temp\d04_review\r5_erdiff.py；本轮 fingerprints 与 round-4 比对` |
| `D04R5-C-07` | M11 诊断百分比算术订正（不改归集/金额） | **pass** | `docs/implementation/D04/execution_report.json.m11_unknown_convention_pct_check；docs/implementation/D04/difference_report.json.m11_unknown_convention；Temp\d04_review\r5_arith.py` |
| `D04R5-C-08` | 注册表可执行校验与生成物可复现（本轮注册表未变） | **pass** | `Temp\d04_review\r5_val.py` |
| `D04R5-C-09` | 交付指纹与回归测试 | **pass** | `Temp\d04_review\r5_val.py；tests/metrics/test_metrics_v1.py` |
| `D04R5-C-10` | 本轮执行报告自洽性（残留项） | **pass** | `docs/implementation/D04/execution_report.json.prior_review；docs/implementation/D04/execution_report.md；Temp\d04_review\r5_scan.py` |

## 9. 后续要求

- D04 阶段验收通过；G1 由 root 宣告后进入 D05（不由本审批启动）
- 非阻断残留（N-04/N-10/N-11/N-12/N-14/N-15/N-16/N-17）可在 D05/D06 消化，不阻断本阶段
- D05 建模型与 D06 导入须以本注册表为口径来源；M10 一律读 policy-v2 工件；M11 展示须带『未翻译』标志

## 10. 本轮指纹绑定（文件变更后旧判定不自动沿用）

| 路径 | sha256 |
|---|---|
| `config/metrics/commerce_metrics_v1.json` | `e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4` |
| `docs/implementation/D04/cleaning_diagnostics.json` | `e1b22ac9c3e0f4a3e1b63bf2e3e17b1dd65e52983f8bb7cd0afcf2149528e358` |
| `docs/implementation/D04/difference_report.json` | `3198386ad01902fd6e403fdb4071bca411a5d7cce8655ba23c61ee42b3327565` |
| `docs/implementation/D04/execution_report.json` | `d435b3e92393a161645113b4abdca4a4def2be9644e01e6a718e3a30162e5a55` |
| `docs/implementation/D04/execution_report.md` | `f56c2282d551a9d72d4d66ffad44771c90d6cdf17d91ba640f90e760e41d8f63` |
| `docs/implementation/D04/legacy_control_rerun.json` | `a63df0a32c8e41c1ced6d9aba5381ca976f8ca59ffd626d2e857e532c0a4c7f9` |
| `docs/implementation/D04/legacy_vs_v1_mapping_quantified.json` | `4b9d380b383c110bd59a9c3542b8c6a0b4764c4da8860160e35721ada12d6940` |
| `docs/implementation/D04/m10_policy_v2_results.json` | `ec57749e9bd7bd7a0bc4cad402fd2fc17ffb71a241934db4d7bc8ff37e04f779` |
| `docs/implementation/D04/monthly_coverage_status.json` | `29a27a5f5fd2e308960917bfceb2b239e7305015fcf0ecdce2337f019127e7fe` |
| `docs/implementation/D04/precondition_d03_gate.json` | `94c3e681b5e4016c248810f57d2c1c4fd4479902aa477b19555391108c347eda` |
| `docs/implementation/D04/reconciliation.json` | `9df9871fb281a18222132bc1029237b300a5a5b4c476001c6f17d287b5ff599c` |
| `docs/implementation/D04/review4_pre_supersession/execution_report.round4_pre_b06.json` | `ff3ac98e274e902f69b96738d752c1e9015ffc0c2b80d3fa36edd8d2d4ce04f1` |
| `docs/implementation/D04/review4_pre_supersession/execution_report.round4_pre_b06.md` | `3f7a911da07394659c29a24872d96372cbd221e5e10ce7ce39f556abf4f608af` |
| `docs/implementation/D04/review4_pre_supersession/superseded_marker.json` | `5ad08afcb8a0baaaef4b2bbb17981ecc21fdebc36ff43e3c8b0f39f8fc4f5b1f` |
| `docs/implementation/D04/review4_pre_supersession/v1_mysql_results.pre_m10_meta.json` | `1bd023ac40ec8f5e55537cb0d9ebae31757bc48856b71217908345bb8ba7461b` |
| `docs/implementation/D04/review4_pre_supersession/v1_source_independent.pre_m10_meta.json` | `3b148572254bdcb189ebcfacda30b90c4dd5bd6b2aaf4a756218a4b86ead554c` |
| `docs/implementation/D04/review_order_diff.json` | `0d2a806cd8aea9a96d87e2454fcd5435e2a0a8c533f628ea9f734f0fbddba1d2` |
| `docs/implementation/D04/shipping_two_predicates.json` | `6f82326f27c0ad979e26dc8abdee99d8a1d9320f99e9ece6cb610271d003a145` |
| `docs/implementation/D04/v1_mysql_results.json` | `3b052155b74b14ef2be98a97ad974d664f6e0085045cb60a805753ba6bfea663` |
| `docs/implementation/D04/v1_source_independent.json` | `a98b6be54f61212a2f7890344cde988159802974c77f8d40d546939ed0a2420b` |
| `docs/implementation/D04/v1_source_m10.json` | `d1dc6dcd8dc32f5ab3c1746c62f05d0cab4911c54e4b4d330c49d8ce33a4f429` |
| `docs/implementation/runtime/D04_flash_review_dispatch.json` | `75afe0b18949ec6a0ddc4ce8cdb1a063e193d75d2bd43f94b6477c283f6e29a2` |
| `docs/implementation/runtime/D04_review_key_supporting_audit.json` | `daa411de5de66b01ceae99a83098996e89e6bca89191bf353c9dc0c847b55eff` |
| `knowledge/generated/commerce_metrics_v1/metrics_doc.md` | `7f1f990a0cc8b748191e1b71db1c97a6dde7b9ffd90303c9a8caff8313459809` |
| `knowledge/generated/commerce_metrics_v1/registry.json` | `ff5d8f0ceb48cbc84bd5217196c7a1a87c3dcb683c179f37358761fa0d49c248` |
| `services/metrics_registry.py` | `ec2eff1eb1e29b34ee0513abfa8cb0ba44d199131127f5308c0b611ece752f40` |
| `tests/metrics/test_metrics_v1.py` | `33d093b4c91c204ed0b3d1c4e809022d853a37585a22641afd2b76f7ac6642c8` |
| `warehouse/sql/reference_mysql/legacy_control/M01_delivered_orders.sql` | `ac1a43d36fcf91a785e9828173f7b063dadca6d5a4849a093dadd95d2b4fca40` |
| `warehouse/sql/reference_mysql/legacy_control/M02_revenue_items_delivered_brl.sql` | `842ba2115aab8bb27bee5dd24f5672eb6919cfe3bc4de4bf5bf164b1af3cc080` |
| `warehouse/sql/reference_mysql/legacy_control/M03_avg_ticket_delivered.sql` | `1beb75af61a19240c62fbeac18170e656f82b443e2cd6fb2449fdc8915ebe8e7` |
| `warehouse/sql/reference_mysql/legacy_control/M04_monthly_revenue_delivered.sql` | `8f4afecb4a20b1ba250d5e5e024bd05d4df6579d2a74cb125dc669b56a86429e` |
| `warehouse/sql/reference_mysql/legacy_control/M05_delivery_late_rate_naturaldays.sql` | `eee91fc889157f5c8fff203da88324dfb1a2b84d10d1103afe2931c01a009d19` |
| `warehouse/sql/reference_mysql/legacy_control/M06a_reviews_full_record.sql` | `c3370e6fe436523e2025a73bacddada9a79e330e6494da1fae917407e7324632` |
| `warehouse/sql/reference_mysql/legacy_control/M06b_reviews_representative_per_order.sql` | `2d5f6ad3c9e21ef7529a956fbe924e3f0cc5aa704344691a35b52cf8645cf89d` |
| `warehouse/sql/reference_mysql/v1/m01_goods_revenue_delivered_brl.sql` | `15341f36687a72b223a33541c8f6e4ee64669fcc8fe566b49672dd258330fe29` |
| `warehouse/sql/reference_mysql/v1/m01_monthly_goods_revenue_delivered_brl.sql` | `727f4b39a2ff0e55a2d75220ca5e3139f4ade59866732adca11be5eaa93caf61` |
| `warehouse/sql/reference_mysql/v1/m02_valid_delivered_orders.sql` | `88281b8b815afb808e8f96957900bf156c145180d72bd4530b21bbf9bc3e7386` |
| `warehouse/sql/reference_mysql/v1/m04_avg_order_value_delivered_brl.sql` | `908c1c81e5abe44fc42976b3fdfa791a8cccd86a9f276a7ec1d5b48b878e1299` |
| `warehouse/sql/reference_mysql/v1/m10_sales_mom_pct_comparable.sql` | `a864accdb03df6ca24cfe46fd8090e537c3178d76a15f276d1b99a8e91fbc112` |
| `warehouse/sql/reference_mysql/v1/m11_category_sales_contribution.sql` | `988a8680ca3632ce92ce3ea90101bffeef29897819c18b4b9d68f0df767b8951` |
| `warehouse/sql/reference_mysql/v1/m13_delivery_late_rate_strict.sql` | `d650bb256590c3f9e63630015ad35808cf052f9f35ee216a53b20b40aed1426b` |
| `warehouse/sql/reference_mysql/v1/m15_representative_ds08_rule.sql` | `6a47a6bd18fa101b606399adcc1edcc462694fe1ef0243eda05e8ef94f514c24` |
| `warehouse/sql/reference_mysql/v1/x01_review_score_full_record_avg.sql` | `26336ed33f9df351596ce0ab035218d601b92b6a016f702cce7b3e599a5ac532` |

> 本轮判定与下列 fingerprints 逐文件绑定；执行产物任一文件变更后本轮 pass 不自动沿用，须重新独立核验

## 11. 边界声明

- 未修改任何 D04 执行产物（config/metrics/、services/metrics_registry.py、warehouse/sql/、knowledge/generated/、docs/implementation/D04/、tests/metrics/ 全部零改动，本轮 fingerprints 与评审开始时一致）
- 未修改任何已批 DS02/D03 资料；本轮按 root 指示未连数据库、未重算源侧、未重做 D03、未触碰 Doris 环境
- 未触碰原 MySQL / RAGFlow / Dify；未执行 DDL/写操作/服务重启/写权限探针
- 临时核验脚本与中间结果全部写在系统临时目录 C:/Users/Administrator/AppData/Local/Temp/d04_review/
- 仅写 docs/implementation/reviews/D04_review.json 与 D04_review.md；未修改 root 的 sequential_status.json、HANDOFF.md、catalog.json
- 未启动 D05；未宣告 G1；未对整个项目上线作任何声明
