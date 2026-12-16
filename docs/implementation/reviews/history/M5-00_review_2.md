# M5-00 独立复审报告（review_id=M5-00-review-2）

- 审批者：同一独立 pro 续审（原派 hub-8-mx9bocyz / session-e4fab716-4efe-42cd-a7d4-451f7f98f09a / glm-5.3-flash / yijing；未虚构新 spawn job）
- 作者：session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc（closed turn14 续办；origin 回执不变）——会话分离，ready 仅为作者提交；完成结束由 root 决定放行
- **裁决：changes_requested**（3 阻断 / 3 非阻断）；权威=同目录 `M5-00_review.json`，本 MD 同源
- 绑定当前报告：`docs/implementation/M5-00/execution_report.json` SHA256=892ad789262092d64a69ee6399a4e7f7e85e3325c33fd2630778636fa5cfc0b6（21966B，report_version 3）== root 指定值
- 前轮保留：review-1 JSON/MD 原字节已复制 `reviews/history/M5-00_review_1.json(.md)`（SHA 184f9852…/09ca9f3b… 字节精确）；作者侧 v1/v2 旧字节均已归档未倒写

## 一、review-1 阻断复核：已真实关闭

- **B01(闭包/NameError) ✅**：探针 v2 三实验为真实测量。本轮以同字节副本（f1eb907f…）在我方 Temp 复跑 exit 0：a 闭包+模块级注解 invoke ok（n=11）、b 无注解闭包 ok、c 函数局部注解 build NameError @ `_branch.py:70`——与归档结果及报告逐一相同。结论已准确化（决定性因素=**注解全局可见性**，get_type_hints 按模块 globals 解析 PEP 563 字符串注解；add_node 吞 NameError、条件边不吞），v1 错误断言明示撤销，原字节归档未改写。
- **B02(契约语义统一) ✅**：契约 v1.2 统一 ready/clarify/unsupported；R1/R2/R3/R4/R5b 全部 enforced 且验证器逐条实现；R5/R6 诚实标注 enforced:false 设计注记并注明归属层——**无未强制的伪规则**。独立 21 例正反例矩阵 21/21 正确：ready 两链、clarify 两链（哨兵+同链）、unsupported 两形态全过；chain/intent 冲突（ready+clarify）、ready 缺参（两链）、时间严格逆序、键与月份冲突、键-intent 错配、链参数 purity、chain-null+执行事件/succeeded 全部按正确规则拒绝。
- **NB01 ✅**（窗口顺序 R3 强制）、**NB03 ✅**（command_real_path 绝对路径且本轮实际复现）、**NB04 ✅**（连接器冻结=设计决议四条+verify_at=M5-03，如实标注 00 未实测模型）、**NB02 ◐**（新增纠正块正确，但旧标签残留在能力清单内，见 NB-A）。
- **root turn14 修复项**：v2 虚构 2024 范围已从现行契约清除（0 处引用），仅存于归档 v1.1（4563166d…）；v2 16 件原字节如实归档（抽查 5/5 SHA 一致），未把 v3 冒充 v2；R5b 键↔intent 用只读 catalog() 实映射（12 键）强制；queued chain=null 诚实 envelope + 验证器规则成立。

## 二、本轮新阻断（均为定点最小修复，不要求工程重跑）

### B01：baseline_manifest probe_files 两条 v2 探针条目为陈旧绑定
manifest 绑定 `probe_langgraph_v2.py=314e1a9a…(6608B)`、`probe_langgraph_v2_result.json=ea83107b…(1467B)`；实际文件为 `f1eb907f…(6895B)`/`1f02e9ad…(1653B)`（=权威报告绑定=我复跑所用字节）。探针目录全量清点**无任何文件匹配 manifest 值**（疑为迭代 1/2 中间态，未随最终迭代刷新）。修复：以最终字节重生成 manifest 两条目 → 报告 pinned `baseline_manifest_sha256` 同步 → 升版 + post 扫描重跑。

### B02：execution_report.md 与 JSON 不同源
MD 第 21 行仍是 v1 文本『三契约 + 6 样例（**ok**/clarify/unsupported 齐备）；验证器 exit 0（**9 件全过**）』，与 JSON v3（**7 样例**含 queued、**ready**/clarify/unsupported、**7 正例+10 负例**、files_ok=10）矛盾；MD 缺 nb02_fix/intent_semantics/r5_boundary/queued 绑定小节。任务书要求『MD 同源』。修复：用 `tools/gen_report_v3.py` 重新渲染 MD + 重跑 publication_scan（JSON 可保持 892ad789… 不变）。

### B03：clarify 样例月份范围『2017-06 至 2018-08』无源依据
该消息自 v1 未改（字节=v1 归档），但按本轮准则核验：实际数据 **2016-09 至 2018-08**（D04 monthly_coverage_status：2016-09 sparse、2016-10 tail、2016-11 缺失、2016-12 sparse、2017-01…2018-07 full、2018-08 tail）；MoM comparable **自 2017-02 起**（2017-06 非任何边界）；**catalog 12 键本身含 2016-09/2016-10/2016-11**（sparse_month_2016_09、missing_month_2016_11_mom）。消息把 2016-09…2017-05 等有数据/目录覆盖月份说成不支持——无源依据、与契约自身 d07_question_key enum 及 R5『不设定任何虚构数据范围』原则冲突，且将作为 M5-03 澄清话术模板。修复：单字符串改为实际支持面（或删具体范围只引用 catalog），随后同步 pinned/manifest/升版+归档。

## 三、非阻断

- **NB-A** 能力清单内 `global_crosschecks（18 oracle 对照）` 旧标签残留（JSON L62/MD L16）——同报告已有准确纠正块（10 字段/3 SQL 与 18 case 拆分），升版时就地改齐。
- **NB-B** residual_risks[0]/MD L55 简写『条件边模块级』与已修正 findings 存在字面残留——权威块已准确。
- **NB-C** 验证器装饰性小疵（L242 死代码、冗余包装、计数耦合）——无语义影响，随下次修订清理。

## 四、检查与证据（全部实际执行）

| # | 检查 | 结果 |
|---|---|---|
| C01 | 外层报告 SHA | 892ad789…(21966B) == root 值；MD 3d09a098… |
| C02 | 内层 16 件实算 | 全一致（3 契约+7 样例+验证器+manifest+扫描 2+探针 v2+gen_v3；gen_v1 原字节未改写） |
| C03 | 归档链 | ledger=51564a47…；review1 9 件+fix2 5 件抽查全中；现行契约 0 处 2024 |
| C04 | 受保护基线 | 93/93 重算零漂移（manifest 406b1559… 未变）；未重跑 ETL/147 |
| C05 | 零生产改动 | review-1 后变更仅 root 协调面 21 件；生产目录零改动 |
| C06 | 验证器+独立矩阵 | 复跑 exit 0（7 正例+10/10 负例+12 键映射）；我方 21/21 正确 |
| C07 | 探针 v2 复现 | 同字节副本复跑三实验逐一相同；非 hardcode；迭代失败如实记录 |
| C08 | 月份范围证据 | D04 两工件（29a27a5f…/d435b3e9…）确立实际范围——支撑 B03 |
| C09 | chain-null/幂等 | 契约+样例+验证器一致；N_M/N_N 正确拒绝 |
| C10 | 扫描链 | pre bbcfd984…(29 文件)/post 独立绑定；无凭据/私有思考 |
| C11 | 会话与边界 | 同审批会话续审；未改生产/依赖/KB/pointer；实测全落我方 Temp；M5-01 未开始 |
| C12 | 前轮字节 | history/ 副本 SHA 与原值一致 |

**证据分账**：新跑=验证器复跑、21 例矩阵、探针副本复跑、93 全量重算、归档抽查、生产扫描、探针目录清点；复用（核 SHA 后）=探针 v2 结果、未变契约/样例、93 快照与 M4 基线、D04 工件；未做=ETL/147/LLM/SQL/RAG/网络/astream_events/未来阶段；失败=我方矩阵脚本一处参数顺序 bug（已修正，如实记录）；模拟注入/真实服务=无。

## 指纹

平铺 path→实算 SHA256 共 60 项（JSON 版权威全集）：作者当前产物 19、归档链 15、探针 4、受保护基线 10、D04 证据 2、复审证据 5、前轮历史 2。不绑定动态台账/HANDOFF/checklist/m5_status/漂移 pointer/本轮回执。

## 下一步（root 决定）

派回原执行者定点修复 B01/B02/B03 并升版（先归档旧字节），本会话复审；真实阻断未清前 M5-01 不得开始。
