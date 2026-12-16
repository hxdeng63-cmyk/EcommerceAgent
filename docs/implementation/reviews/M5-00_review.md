# M5-00 独立复审报告（review_id=M5-00-review-3）

- 审批者：同一独立 pro 第三轮续审（原派 hub-8-mx9bocyz / session-e4fab716-4efe-42cd-a7d4-451f7f98f09a / glm-5.3-flash / yijing；未虚构新 spawn job）
- 作者：session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc（closed turn15 续办；origin 回执不变）——会话分离；ready 仅为作者提交；完成结束由 root 决定放行
- **裁决：pass**（0 阻断 / 2 非阻断）；权威=同目录 `M5-00_review.json`，本 MD 同源
- 绑定当前报告：`docs/implementation/M5-00/execution_report.json` SHA256=32e4cd4e54ebba62fa7787303b9e7ec9c732bdbb5caddc4e2ecafbcd4b5c60eb（22488B，report_version 4）== root 指定值
- 前轮保留：review-1/2 原字节在 `reviews/history/`（SHA 184f9852…/09ca9f3b… 与 f4c42ed7…/ebd5798b…，字节精确）；作者侧 v1/v2/v3 旧字节均归档未倒写

## 一、review-2 三项阻断：全部真实关闭

- **B01（清单探针陈旧绑定）✅**：baseline_manifest probe_files 四条目全部=磁盘实算——v1 两件（08b4a5a4…/dd9ab39e…）原路径未动，v2 两件现绑 **f1eb907f…(6895B)/1f02e9ad…(1653B)**（=权威报告绑定=review-2 我方同字节副本复跑所用）。报告新增 `b01_binding_history`：迭代 1/2 中间态（314e1a9a…/ea83107b…）**未单独保存、如实列为历史失配、不声称已恢复**——符合"不要求不可恢复中间态凭空复原，更不允许声称已恢复"。
- **B02（MD 不同源）✅**：MD 由 gen_report_v4 重新渲染（c0bd7c3b…，7354B）。第 21 行与 JSON 同源：**三契约 + 7 样例（ready/clarify/unsupported，含 queued chain=null 诚实 envelope）；验证器 exit 0：7 正例全过 + 10 负例全捕获（files_ok=10）**；intent_semantics/R5 去虚构/NB02 更正/queued/连接器冻结小节齐备。
- **B03（无源月份范围）✅**：clarify 消息改为『请指定购买月份；可用能力以现有 D07 目录为准，例如 2018-07，目录外需明确说明』——无源范围已删、无新虚构、与 R5 目录边界原则一致；旧样例字节归档 superseded/review2/（e2619204…）。

**历史诚实性**：superseded_index（9f0c3bb5…=pinned）三段归档链齐全；review2_archive 理由如实点名 B01/B02/B03+NB-A/B/C；归档字节与本审批者 review-2 指纹逐一相等（v3 报告 892ad789…/3d09a098…、manifest fb33f979…、验证器 3ec6e590…）。

**连带关闭**：NB-A 能力清单旧标签已就地改齐（JSON L62/MD L16：global_crosschecks=全局 10 字段/3 SQL；18 case=既有证据未重跑）；NB-B 残留风险行改为准确表述；NB-C 验证器装饰性修订完成。

## 二、验证器 v4 回归（唯一语义面变化，实际变化必审）

diff 仅删死代码（`_validate_qp` 包装 + `if False else None`）与 positives_ok 改真实列表计数——**语义零变化**。回归：exit 0，files_ok=10、正例 7、负例 10/10、catalog 实映射 12 键；行为抽查（key-intent 匹配过/R5b 错配拒）与 v3 一致。契约三件字节未变 → **review-2 的 21 例正反例矩阵结论经 SHA 同源核验后复用，未重复执行**；探针源码与结果未变（SHA 复用，未重跑）。

## 三、非阻断（仅记录）

- **NB-D** 标签陈旧：manifest record_type 仍"v1.2"（字节已再生成，靠 SHA 链区分）；验证器内部键 `validator_v3` 与报告"v3："前缀自洽但名义滞后于 v4 修订。建议 M5-01 前顺手升标签（非必须）。
- **NB-E** 复审者自致痕迹披露：`tools/__pycache__/validate_contracts.cpython-312.pyc` 为本审批者 review-2 只读导入时的派生缓存，非作者产物、非源修改，Python 按源变更自动失效。

## 四、检查与证据

| # | 检查 | 结果 |
|---|---|---|
| C01 | 外层报告 SHA | 32e4cd4e…(22488B)==root 值；MD c0bd7c3b…；post 扫描绑定一致 |
| C02 | 内层 18 件实算 | 全一致（3 契约+7 样例+验证器 v4+manifest+扫描 2+探针 v2+gen_v4 双落点） |
| C03 | B01 关闭 | probe_files 4/4=磁盘实算；历史失配留史不声称恢复 |
| C04 | B02 关闭 | MD 计数/术语与 JSON 同源；gen_report_v4 渲染 |
| C05 | B03 关闭 | 消息目录锚定无虚构；旧字节归档 |
| C06 | 验证器 v4 回归 | exit 0（10/7/10/12 键）+ 行为抽查一致；21 例结论复用 |
| C07 | 归档链 | ledger=pinned；review2 7 件理由如实；抽查与 review-2 指纹全等 |
| C08 | post 扫描/安全链 | 绑定当前报告/MD；pre 内嵌无自指；无凭据/私有思考 |
| C09 | 受保护基线 | 93/93 重算零漂移；五件/V1/方案/M4 summary 未动 |
| C10 | 零生产改动 | review-2 后变更仅 root 协调面 5 件；生产目录零改动 |
| C11 | 会话与边界 | 同会话三轮续审未虚构 job；实测全落我方 Temp；M5-01 未开始 |
| C12 | 三轮字节保留 | history/ 内 review-1/2 字节精确 |

**证据分账**：新跑=验证器 v4 回归+行为抽查、18+5 件实算、probe_files 磁盘对照、93 重算、生产扫描；复用（核 SHA 后）=21 例矩阵结论、探针结论、93/M4/D04 证据、三轮历史指纹；未做=ETL/147、矩阵重复、LLM/SQL/RAG/网络、探针重跑、未来阶段；失败=本审批者 r3 首轮命令目录未建一次（工具侧，已纠正，如实记录）；模拟注入/真实服务=无。

## 指纹

平铺 path→实算 SHA256 共 53 项（JSON 版权威全集）：当前产物 17、归档链 10、探针 4、受保护基线 10、D04 证据 2、复审证据 2、三轮历史 6。不绑定动态台账/HANDOFF/checklist/m5_status/漂移 pointer/本轮回执。

## 下一步（root 决定）

**M5-00 独立审批通过**（针对当前版本 32e4cd4e… 的真实 pass，非自动适用任何旧轮结论）。是否放行 M5-01 由 root 按 5.6 放行检查决定；建议 M5-01 派发纳入 NB04 连接器冻结决议验收与 NB-D 标签清理（均非阻断）。
