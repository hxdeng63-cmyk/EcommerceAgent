# U2-04-phase-preflight-review-1（full48 前编排边界专项复核 · review_scope=pre_full48_phase_only · stage_approval=false · verdict: **pass**）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=26
- author: session-a7d460d9 实际 CLOSED31 · prefinal v6 sha=7e37381424b9c368ab496b84b92ecb11c1fbfa5724fc175a3f5fcc4c54a2249d（实算一致）· 当前 source v5 manifest sha=d2c343de25ec84faa59396e1c92c9ce1a96420077ba6c7c354a2ee6ce0550484（18 条 archive==live==declared 全验，v4 改名事故留档未动）· root 停写快照 190 件 sha=1fd8c1cd…（逐件入指纹）· proposal sha=979420971f…（实算一致）
- **编排边界独立复现（probe_orchestration.py，25/26 绿；真实 create_agent 图+SubAgentMiddleware+3 CompiledSubAgents+原 parent_policy+原 UnifiedBoundedChatModel，仅 transport 可编程 fixture）**：
  - P1 混合正常链：父请求恰 2 次；路由仅暴露 task 工具；合成零工具；commerce capability.submit 恰一次（真实 dispatcher/future 路径）；research 子模型调用在场；同 budget 对象扣账无 begin 逃逸
  - P2 整批负控 6 类精确码：空 ID/同 ID/未知 target/重复 target/非 task(GP 形)/别名重复（commerce_analysis+commerce_analysis_agent→同 canonical）全部拒绝且 **registry 每次失败后为空=零子 IO**
  - P3 消费门+同 ID 真争抢：未登记拒/错配拒/首消费 handler 恰一次/重复 ALREADY_CONSUMED；**async 与 sync 各自同注册 ID+target 双线程真争抢=恰一次 handler+一次 denial**（非跨目标代证）
  - P4 合成阶段 tools=[]+伪造 toolcall→SYNTHESIS_TOOL_CALLS_REFUSED；第 3 次入口→PHASE_CAP_PARENT_REQUEST_DENIED 且 **fresh handler 零调用**（非仅原 4 预算兜底）
  - P5 派发后异常诚实传播且**无新路由批=零自动重启重派**
- **计费独立复现 9/9（probe_billing.py）**：真实 UnifiedBoundedChatModel 生产预扣包装，仅 bounded_post_chat 补丁为可编程 transport，**每次尝试真实过包装**：1 次 transport 失败+1 次成功=角色预算累计 2 同 owner/deadline；满 supervisor4 后第 5 次 m.invoke→BudgetExhausted 且 transport 计数零增；过期 deadline 门槛在扣账前触发、transport 零增
- **依赖与源绑定**：4 未变活动依赖逐字节核验（model a89da4b0/budget 50fac867/tool_policy 108bfa0b/supervisor 5996eb86=派发声明）；projection d27d8be6 记录；18 源+4 依赖+projection 纯源副本存我 Temp（无 .env）供 full 前后绑定；B29/B30/v4 旧失败按 SHA 保留不作证明
- **I-2 事故如实披露**：探针挂起诊断中我误用 Stop-Process -Name python 清理，连带杀掉旧 8772（pid6624，12/06 起）与同批 35008；8772 现已下线（netstat 无条目）。我的探针全部 fixture 基不依赖 8772——**审查证据有效性不受影响**，但共享服务须由 root/author 恢复（我无权重启）；Doris 9030/8030 仍在；8773 现不在监听（先前状态不可证）。全文披露：evidence/incident_i2_kill_disclosure.txt
- blocking=0；residual=P1 routed=[] 为我 fixture 响应形状注记（真实 receipts-used 由 C24 CE01 live routed 非空证据覆盖）；净网络披露=P1 经真实研究子层触发一次只读公开 Tavily 检索（transport 3 笔清晰分列）
- **边界重申**：专项 pass ≠ 主 U2-04 通过 ≠ full48 完成；root 验指纹采纳后才可派固定源码 full48；其后仍另有原 flash 主终审
- fingerprints=257 纯实路径全对盘（proposal/prefinal/两 manifest/root 快照 190/18 源/4 依赖+projection/7 原件/我全部重演原件与结果与源副本）；无动态台账绑定
- baseline 只读 exit 0 pass 645+9（stdout 留盘）
- written_at: 2026-12-11T15:38:33+08:00

—— Reviewer C · flash · turn26 · 停写
