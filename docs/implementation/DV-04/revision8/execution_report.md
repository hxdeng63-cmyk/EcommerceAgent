# DV-04 revision8 最终交付报告（人读版）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=6。
- 范围：root 划定的 scoped acceptance（[DV-04_scoped_acceptance_boundary.json](../runtime/DV-04_scoped_acceptance_boundary.json)）——只申请 P1/P2/P3 工件范围 pass；**不称生产就绪**；activation_approved=false / candidate_activated=false / full_project_complete=false。
- 首审 fail 原件保留不重签（review-1 sha 74e02424…，按当时完整就绪范围）。

## 工件范围证据（首审独立实证 + 原 SHA 复用，本轮零重跑）

| 前提 | 证据（SHA） | 首审判定 |
|---|---|---|
| P1 绑定公式+新旧态真实查询 | dual_binding_drill.json（7857da63…）：新 seq5/514423…/132d8670 + KB 5 entries + 评论 3 chunks；回退旧 seq4/b1bc516f…/b80e9cc0 同套；index map 双侧内容 sha 相等 | C3 pass |
| P2 journal/读者兼容+恢复回退 | 首审 C5：旧读者兼容 + state_pre 写前取证 + 生产 preflight 消费已发布态（plan_hash 9edc73b6…）+ fault/recover/rollback 演练 | C5 pass |
| P3 可执行 CLI+写守卫 | dv04_cli.py（dce9bdb8…）+ production_mode_drill.json（78963c90…）：写边界/ABA/零残留拒绝 + 53/53（首审复跑 18dc12df…） | C2/C4 pass |

## Plan A 执行与证伪（本轮唯一修正）

- **执行**：filter/policy 追加 `+.api.siliconflow.cn`（仅本域子域）；runtime 5ecbe3f2→2586adc2、Merge 58105cd3→52651e03（备份 .dv04bak2）；yaml 校验过；**单次热加载 204**；零重启（PID 53580 未变）。
- **host 面通过**：定向 api→真实公网；baidu 保持 fake；子域探针→NXDOMAIN（真实路径）。
- **容器判定：证伪**——移除 ALB 条目后原生路径仍 fake 198.18.0.16（同池）；es01/对照域如常。
- **回滚已执行**：两配置恢复原字节+热加载+对照域复核；ALB 回落重应用（35441afd…）；回落态真实检索复验全绿（M4 3 chunks + KB 3 entries/provenance seq4/b1bc516f）。
- **结论**：filter 形态假说证伪；产出者维持未定论（中间层嫌疑，rev7 C1）。不再进行 A2/rule/升级/Docker/重启试验。

## blocking_findings 与 release_blockers（严格分列）

- **blocking_findings：[]** —— 本次工件范围（P1/P2/P3）无未闭合事项。
- **release_blockers：DV-04-RB-1** —— 激活前容器侧 DNS 不得依赖静态可轮换 ALB hosts；未闭合（Plan A 证伪）；候选路径=中间层取证处置或 root 显式接受回落（boundary 预留裁量）。

## 纳入的事故与更正（如实，不粉饰）

1. **rev5 resolv 事故**：~90 秒内部名解析失效，4 次只读 /retrieval ES EOF；**事故期其它请求影响未确证**；根因=作者操作；已原生化恢复。
2. **rev6 唯一一次内核受控重启**：POST /restart @04:19:53+08，PID 4456→53580，2s 恢复；**如实记录确已重启**；对现象无效。
3. **rev5 表述更正**：『已签模块』3 处→『冻结未签收（SHA 核验）』。
4. **rev7 归因撤回**：『版本级缺陷/需升级』无源码依据（21 官方源证明单一 Service 同链、mihomo 不能产出实测复合应答）；未定论点=中间层产出者。

## 边界合规

本轮变更：Mihomo 两配置（已回滚原字节）+容器 hosts（已恢复回落）+rev8 新文件。零源码变更、未跑 53/48/双绑定、生产零写入、候选未激活、他人变更零触碰、rev7 归档（d7242b96…）复验一致。

清单实算核对后停写，交原 Flash actual15 对本工件范围独立判断（不保证通过）。指标新任务待本范围审批+root 签收后另派。
