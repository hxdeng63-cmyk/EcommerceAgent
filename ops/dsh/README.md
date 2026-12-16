# ops/dsh — 已核对的原生 DSH MCP 调用入口（持久化副本）

> 来源：临时目录 `C:/Users/Administrator/AppData/Local/Temp/codex-collection-workflow/call.mjs` 的逐字节副本
> （副本 sha256 `F9E561F5CD01D48250709A72E48E3439D54F0B932F7203A29C4B1E6A750EEA21` 与源一致，2026-12-03 D01 期间核对）。
> 用途：临时目录易失，此目录持久化"已核对可用"的原生调用方法，供后续阶段复用；不改变任何 provider/model 路由。

## call.mjs 用法

```powershell
node ops/dsh/call.mjs <request.json路径>
```

request.json 结构（UTF-8 无 BOM；BOM 会导致 JSON.parse 失败）：

```json
{
  "name": "dsh_spawn_worker | dsh_session_prompt | dsh_worker_result",
  "arguments": { "...": "按各 MCP 工具定义" },
  "output_fields": ["可选：只回传这些字段"],
  "timeout_ms": 60000,
  "task_file": "可选：任务文本文件路径",
  "receipt_file": "可选：spawn 收据落盘路径（含 id/sessionId）"
}
```

行为要点（历史 10 项采集 60+ 次真实使用验证）：

1. 经 StdioClientTransport 连接 hub（127.0.0.1:3080，@zseven-w/dsh-crew）调用对应 MCP 工具，stdout 输出 JSON 结果。
2. `receipt_file` 仅在 payload 含 `id`+`sessionId` 时写盘（spawn 收据）；`dsh_worker_result` 轮询请复用同一 job_id。
3. 超时不重复投递：`dsh_session_prompt` 已投递后超时，必须先查会话/收据，禁止换名重发。
4. UTF-8 纪律：请求文件必须无 BOM；读取结果建议 `encoding='utf-8', errors='replace'`。
5. 凭据零涉及：本入口与 .env/任何密钥无关。

## 已验证调用模板（历史真实样例）

- spawn 审批者（tier 参数按派发；不设 provider/model 路由）：
  `{"name":"dsh_spawn_worker","arguments":{"tier":"pro","cwd":"E:/python/code/MultiAgent","task":""},"task_file":"<abs>.txt","timeout_ms":180000,"receipt_file":"<abs>.json"}`
- 继续既有会话（增量复审）：`{"name":"dsh_session_prompt","arguments":{"session":"<sessionId>","task":"","wait_seconds":30,"handoff":false},"task_file":"<abs>.txt"}`
- 查 worker 结果：`{"name":"dsh_worker_result","arguments":{"job_id":"<id>","wait_seconds":30},"output_fields":["id","sessionId","status","step","toolCalls","error","stopReason"]}`

注意：hub 地址或工具名如与当前部署不一致，以 root 的原生收据为准重新核对后再用；不要凭记忆改参。
