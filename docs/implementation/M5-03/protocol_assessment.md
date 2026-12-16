# M5-03 协议核查独立评估（turn3；只读评估 + 当前源证据补齐）

- 性质：**不改源码/提示/模型调用参数；不执行协议探针**；主报告字节保持 turn2 冻结值（json `1bba06dd…` / md `39cefb38…`），本件为独立附件。
- 输入：pro C 研究 `Temp/m5_llm_protocol_research/`（sha `f9690ab1…`/`df629e1c…` 已核）+ turn2 全部真实 trace。

## 1. 研究事实采纳与边界

- 官方（docs.bigmodel.cn）：glm-5.3-flash **强制思考**（disabled 报错）；任务级 `reasoning_effort` 仅 max/high/low；streaming 分离 `delta.content`/`delta.reasoning_content`。
- 边界：以上是**官方端点**事实；本项目走 AxonHub 代理，透传与否未实测——本评估不作任何透传/生效声明，也不把建议说成能力已完成。

## 2. 判定（按任务书条件逐项）

| 条件 | 结论 |
|---|---|
| 两链真实 Model→报告（同一冻结源码） | **turn3 补证后满足**（见 §4） |
| 非法/缺参显式处理 | 满足（unsupported/clarify 真实终态 + 5 类 stub 故障注入单测） |
| 连续同类超时未解 | **不成立**（终态 invocation 无超时；turn3 三次调用全过；超时为网关拥塞窗口，30s 预算全程未放宽） |

**结论：协议探针触发条件不成立**——物流链已真实跑通、超时已解；按"可仅附判断…不必为新参数盲改已可用实现"，本轮不做 `reasoning_effort`/stream 探针、不改任何实现。若评审要求实测代理透传，须按严格受限协议探针执行（≤3 次、before-send 记录、stream 只聚合 `delta.content` 且 reasoning_content 不落盘、wall≤60s/read≤30s、HTTP400 即如实停止该 flag）。

## 3. turn2 故障全量盘点（程序化，36 个 invocation trace 全留痕）

- 契约合法终态 19；MODEL_DRAFT_INVALID 9；MODEL_UNAVAILABLE 6；GATE_REJECTED 2
- 含 **finish=length 空内容**的 invocation 7 个——与研究推论一致（强制思考吃满输出预算；OF2/OF5/OF7 链条）；冻结源已用 `max_tokens=4000` 消除（方向与研究 §3 相符，未用 reasoning_effort——代理透传未证）
- 含 **ReadTimeout（≈30s 真实故障码）**的 invocation 9 个——网关拥塞窗口；有界预算内显式失败，未放宽
- 证据：`Temp/m5_03_work/turn2_fault_inventory.txt`；全部失败记录保留，未只选成功样本

## 4. 源版本批次映射（诚实声明）

trace 未记录逐跑源 SHA（留痕缺口，如实声明）；按时序归因：

- **迭代 A**：batch1 全 13 例 + batch2 月度执行（其后仍有两处编辑：intent 校验扩展至全部 status；capability_context 补 logistics 唯一 intent 字符串）
- **迭代 B**：retry 批 3 例（含 intent 校验、缺 context 行）
- **冻结源 C**（=主报告八件 SHA）：turn2 末 DEV-L-04/05 定向跑 + **turn3 全部新跑**

规则执行：迭代 A/B 产出不重标为 C 产物；主报告聚合为跨迭代真实留痕（非"7/7 首次成功"声明）。

## 5. turn3 当前源补证批（零源变化）

源 SHA 运行前+后两次复核一致（八件零漂移）。

| 项 | 结果 | 模型调用 | 说明 |
|---|---|---|---|
| DEV-M-01 --execute | ready→**complete_verified** | 2 次 | 月度 NL→报告（当前源） |
| DEV-M-02 --execute | ready→**complete_verified** | 2 次 | 月度 NL→报告（当前源） |
| NEG_outscope | **unsupported** | 1 次 | 拒绝语义（当前源真实 draft） |
| DEV-L-05 计划执行（execution-only） | **complete_verified** | **0 次** | 冻结源 C 下 turn2 NL 产出计划（qp_399ba9ec8708）经 02 facade 出物流报告（late 0.5000/on_time 0.0831、8 引用） |

→ **冻结源 C 下两链 Model→报告齐备**；模型调用（5）与工具执行（3）严格分列；本批独立于协议探针 scope，不计入业务准确率。

## 6. 非声明清单

- 不声称思考已关闭/已降低（prompt 输出格式约束 ≠ 思考开关）
- 不声称代理支持 reasoning_effort/stream；未向任何新地址发送请求或密钥
- 不把 turn2 调用说成 turn3；turn3 新跑全部单独标注当前源批次
- 本阶段仍非正式 40/人工金标成绩

## 7. 残余风险

网关 ReadTimeout 可用性风险仍在（9/36 invocation 出现过）；更长问题仍可能 finish=length（4000 覆盖全部实测但无理论上限）；trace 缺逐跑源 SHA 字段（补字段属源码变更，本轮不做）。

---
所有权：本轮仅写 `docs/implementation/M5-03/protocol_assessment.json/.md` 与自有 `Temp/m5_03_*`；未改 02/00/01 已批源码、M4 客户端、私有配置、全局 provider-model 绑定、KB/冻结 cases/reviews/HANDOFF/根台账；未读 acceptance。
