# U1-02-review-1（正式阶段审查 · verdict: fail）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=8
- executor: session-0ff5c6be CLOSED turn5 · 报告 16033B sha=b9a3cc8f4d877c047970e6714c34570cfefbbecd4c5b2ae543e57629a3d7b619（实算一致）；快照 55/55 三方一致；演进授权三路径核验（tasks/dispatcher 未改，adapter 已授权变更）；contract 7e4b 未动；adoption/freeze_manifest 未动
- **blocking=1：U1-02-R1-B1** commerce planner 预算绑定缺失——常规工厂路径 capability 无 turn_budget_provider（factory/specialists 均不绑定）→ adapter 传 planner=None → 冻结模型无界执行、回合预算零预扣（probe_b (a) exit 0 实锤：planner_is_none=True、charges=[]）；provider 显式设置时账落原 owner（(b)），跨会话/线程闭包所有、cfg 预算拿不到（(c)(d)）。违反门禁「预算在请求前生效」。修复方向：经已交付装配逐提交绑定原 turn owner 预算
- **non-blocking=7**：NF1 工具预算休眠（13/13 虚拟工具全执行）+知识/研究第2次派发前置拒（0 HTTP）但记账权威=chat桶（capability桶休眠）；NF2 commerce 传输仍冻结 read30/connect30（仅预扣，诚实未称新传输）、统一聊天真实 30/5、均不随剩余时限收敛；NF3 截止尽力而为（默认180✓、聊天过期即停✓；工具/抓取无截止守卫、commerce wait_s≥5s 越限、读超时不收敛）；NF4 三轮真实E2E逐笔charges未持久化（HTTP计数=unknown，主分母3/3/1有证据）；NF5 summary call_id 不在 links（可追溯修复方向）；NF6 序列化丢 tool_calls/tool_call_id（多调用关联丢失）；NF7 B6 静态审计 28条仅抽1（不得夸大）、B5 三项root校正
- 其余门禁全过：三能力真可调用（commerce真实Graph/knowledge真实KB/research真实Tavily+抓取+父分支机制级补证 probe_c）/GP不可达/无隐藏重试（run2 ReadTimeout 如实保留）/路由失败不伪装
- 明细: U1-02-review-1.json（16128B）；探针/原始输出另存 Temp/u1_review_recovery/U1-02/review1/
- written_at: 2026-12-07T12:12:28+08:00

—— Reviewer C · flash · turn8 · 停写
