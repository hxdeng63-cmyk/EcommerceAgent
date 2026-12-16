# M4-04 add_chunk 传输诊断与最小适配方案（advisory v2；未实施/未审批）

> 角色：辅助只读诊断。**v2 修正**：v1 的"30s 有界（socket 操作意义上为真）"结论被 root 实测反证，已撤销并改为"原 SDK 路径无可靠显式请求超时；实例适配才有界"（§2，含独立复现与源码引用）。v1 原文与 SHA 存自有 Temp：`Temp/m4_transport_diag/history/sdk_timeout_verdict_v1/`（json `6742b84c442b620370e2387b672a6e471c2d3210ec101d86b3b0c1b3265731ac`、md `ad4b3277cb436bb88d02b530b07f754da035e28f3063ad003c337d308e15f7f6`）。本报告不是实施/审批；不修改标签/expected。

## 1. 事实（当前可核）
- **业务 800 已全部成功**：`docs/implementation/M4-04/m4_index_build.json` 当前实录 `docs_existing: 800/to_upload: 0`、`chunks_reconciled: kept=800/added=0/stray_deleted=0`、`ragflow_counts: document_count=800/chunk_count=800`（本回合实读）。仍待 04 flash 审批。
- root 陈述的中途实录 `kept=57/added=743/stray_deleted=742`：说明 **"文档有 chunk 数"≠"good 逻辑 chunk 映射数"**——parser 残留块按内容校验判 stray 删除，good 仅指通过 review_key/order/score/正文 sha 四重校验者。因此 v1 的"续传预期 kept=799/added=1"只是**条件预期**（当且仅当 799 个文档都已有 good 映射时成立），v1 未写明该条件，属表述缺陷，本版更正。**transport-only 单一跟进已由 root 排给主 pro（min executor turn 3），不由本辅助集成；不再建议现在反复 --build/重嵌 800。**
- 0-chunk 文档定位（v1 事实，仍有效）：`rk_…_082800` 输入正常（76 字符/80 UTF-8 字节、零控制字符/特殊 Unicode），故障在 add_chunk 嵌入传输层 EOF。

## 2. 诊断（v2 修正核心）
- **原 SDK 路径无可靠显式请求超时**。root 实测（`runtime/M4_sdk_timeout_counterexample.json`，at_utc 2026-12-04T06:57:55Z）：`socket.setdefaulttimeout(0.05)` 下真实 `ragflow_sdk.RAGFlow.get` 对延迟 0.25s 的 fakeHTTP **仍 HTTP 200、耗时 0.25s**；显式 `requests timeout=(0.05,0.05)` 才 Timeout（0.062s）。
- **本辅助独立复现一致**（`Temp/m4_transport_diag/repro_sdk_global_default.py`，真实时钟，本回合实跑）：A) 全局默认 0.05 + 真实 SDK get → **200 @ 0.25s**（未受限）；B) 显式 requests (0.05,0.05) → `ReadTimeout` @ 0.063s；C) 适配器实例 (0.05,0.05) → `TransportError(HTTP_TIMEOUT)` @ 0.062s。venv：requests 2.32.5 / urllib3 2.6.3。
- **源码根因（已装包实读）**：`requests/adapters.py:632/641` 把 SDK 未给的 timeout 归一为 `TimeoutSauce(connect=None, read=None)`——具体值 `None`（**不是** `socket._GLOBAL_DEFAULT_TIMEOUT` 哨兵）；`urllib3/util/connection.py:69-70` `if timeout is not _DEFAULT_TIMEOUT: sock.settimeout(timeout)` → **`sock.settimeout(None)` 显式阻塞模式，全局默认被覆盖**；`urllib3/connection.py:439`（连接复用时）`self.sock.settimeout(self.timeout)` 同理。docstring（connection.py:38-39）"未提供 timeout 时用 getdefaulttimeout"仅对哨兵成立，requests 路径永不触发。
- **判定（替换 v1）**：原 SDK 路径（含 m4_build_index.py/review_retrieval.py 的 `socket.setdefaulttimeout(30)`）**对 requests/urllib3 请求没有约束力**——"30s 有界"声明不成立；EOF/挂死类传输故障在此路径上均无时间上界。**只有显式 per-request timeout（实例适配）才有界**：适配器草案 5/5 回环测试（v1 §5，仍有效）+ 本回合复现 C。
- 服务端嵌入超时边界（官方 commit `70ed4c95d7eb4af7d893da7d340a4a02550a3b50`，`internal/service/model_call.go:123-168`）：嵌入在入站 ctx 下执行，链上未见显式服务侧超时；provider HTTP 客户端超时实现未定位（GitHub API 403 限流）——**维持未知**。

## 3. 最小方案（不变部分确认 + 修正）
- 适配器草案 `Temp/m4_transport_diag/timeout_ragflow_draft.py`（保留）：`TimeoutRAGFlow(RAGFlow)` 覆写 5 个传输方法，显式 `timeout=(connect=5, read=30)`（≤30）；POST 不自动重试（**正确**，幂等由 reconcile 承担）；GET retries≤2；错误脱敏零凭据。集成点仍为 `m4_build_index.py:71`（05 面 review_retrieval.py:70 同法另行批准）；`socket.setdefaulttimeout(30)` 对本路径已无约束力，可删或留作非 requests 层兜底（root/主 pro 定）。
- 显式 per-request timeout 是唯一有界手段——本轮复现 C 再次实证。

## 4. 假设（与事实分列，未证）
- 0-chunk（082800）当时的三连败为 provider/服务端断流瞬态；后续同一键在主 pro 跟进下已成功（现 kept=800 佐证，但未能区分是重试成功还是重嵌成功——不影响现态计数断言）。
- "迟到 chunk"落库时序未实测（reconcile 逻辑覆盖）。

## 5. 边界
本回合只改本 advisory 两文件 + 自有 Temp；未改主源码/索引/服务/标签/expected；未调模型/embedding；不自批 adoption（root 以实际观察与 hash 记录）。
