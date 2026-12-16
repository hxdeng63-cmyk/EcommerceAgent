# U1 原生DSH派发注意事项

root协调说明，不是独立审批。

2026-12-06已核本机DSH crew src/hub/index.mjs 的 promptSession：先 await agent.whenIdle()，再 followup(userMessage(task))；wait_seconds的计时在送达后才开始。因此向正在运行的会话投递可能在送达前超过MCP客户端150秒超时。客户端超时不等于取消Hub内等待，也不等于已送达。

U1-00 B的定点草案反馈请求已出现这一情况。禁止重投；先等原B回合结束，核公开user/message中ROOT-U1-00-B-MT10标记及实际第2回合。root已将最小采用回合设为2，且问题未解决不得正式采用。只读公开边界和root自己的用户消息，不读私有分析。

后续派发/退修均先确认实际CLOSED，再调用dsh_session_prompt(wait_seconds=120,handoff=false)。spawn原job状态仅代表原始回合；续接以实际turnBoundary为准。
