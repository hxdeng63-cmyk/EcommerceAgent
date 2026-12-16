# U1-01 技术预审（U1-01-pre-review-1 · verdict: fail）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=5
- executor: session-0ff5c6be CLOSED turn3 · report 9f5996a2cb435ce9de150c4b5ca75b140134a06661d435866f79fa276f267abd（实算一致）；快照 13/13 三方一致
- 性质：技术预审，不写 U1-01_review 指针/stage pass

## root发现处置（独立复现，不盲从）
1. WORKER-CLOSURE → **实锤（blocking B1）**：probe1（exit 0）窗口时点 future.done=False、_finish 被 gate 阻塞，但调度器已释放槽位（2/2, reason=execution_settled）且第二会话任务已派发并进入 runner。observed_runner finally 早于冻结 Worker._finish/conn.close/future 完成，违反补充令「Worker/future 真正收尾」。
2. SUBMIT-DURABILITY → **实锤（blocking B2）**：probe2（exit 0）：(a) 真实 submit 提交 task_created 事件后 _pool_submit 失败→仅轮询 TaskStore 恒为 queued（补偿只在 wait_settled 测试辅助内）；(b) _worker_handle 在 try 外→worker.start 失败泄漏已批槽位（slots 卡1、released=False、scheduler_error=1）。作者 T10 是整次 submit 前抛，未覆盖半途态。
3. CANCEL-RACE → **证据驳回（N2）**：probe3b（exit 0）场景A：窗口内真实推进 running 后 cancel_terminal 返回 True（冻结 _TRANSITIONS 允许 running→cancelled）、applied=True、持久 cancelled——root 前提（返回False）不成立；场景B：False 仅对已终态（良性no-op）。原始 probe3（exit 1，断言基于root前提）原样保留。附：冻结 commerce_tx 文档字符串过时（仅记录，不改冻结件）。
4. REPORT-SCHEMA → **机械确认（blocking B3 记录型）**：报告有 deliverables/probes_and_evidence、无 changed_files；prepare-review 无法运行；由作者补齐（我不代改）。

## 范围
- 本轮我的探针全部进程内 fixture（显式标注），零业务 LLM/SQL/RAG/外网；作者真实桥接（真实LLM+SQL）按其报告与证据 SHA 记录、未由我重跑
- 27 项作者 fixture 核查仅在其实际覆盖范围内记已验证；N5/调度/归属本阶段已验，N1-N4/N6 留 U1-02
- 未写 U1-01_review 指针；A 停写期间其 code/probe/report 零触碰

—— Reviewer C · flash · turn5 · 停写
