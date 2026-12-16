# KB514E-DIAG 诊断报告：首 chunk 失败根因（只读）

- `producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=8`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- `self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`kb_published=false`；`real_embedding=false`；`real_retrieval=false`；`default_chat20=8/20`；`local_release=false`。
- 只读模式：RF 仅 GET；`docker ps`；容器日志内存捕获后只落脱敏分类；DNS/代理只读观测。**0** POST/PUT/DELETE、0 重试、0 试验 dataset、0 embedding、0 retrieve、0 配置/hosts/源码/凭据改动。partial（1 doc / 0 chunk）与旧 KB 28/28、M4 800/800 均未动。

## 根因（已确认）

**不是内容长度，也不是 HTTP 状态码问题，而是宿主 DNS/代理环境：RAGFlow 在给 chunk 做 embedding 时，把 `api.siliconflow.cn` 解析成了 fake-IP `198.18.0.13`，被 RAGFlow 自己的"非公网地址"守卫拒绝。**

服务端日志原文（发布 `publish_start` 01:10:22Z 后 1.5 秒，`ragflow_standalone.log:4497`）：

```
2026-12-15 09:10:23.485+08:00  warn  ragflow_standalone  add chunk failed
{"error": "encode chunk embedding: failed to send request: Post \"https://api.siliconflow.cn/v1/embeddings\":
          URL resolves to a non-public address (198.18.0.13), which is not allowed"}
```

## 证据链

| # | 事实 | 证据 |
|---|---|---|
| C1 | 服务端直接原因：embedding 请求被公网地址守卫拒绝（目标解析为 198.18.0.13） | 容器日志原文（`docker logs` 内存捕获 + `docker exec grep` 只读命中同一行） |
| C2 | `code=500` 是 RAGFlow 的 **JSON 业务码**（HTTP 200 包体），非 HTTP 状态；产品只留了 code 没留 message——KB514D 的"未知 message"现由服务端日志补齐 | 传输层原样返回 `requests.Response`，产品读 `res.json()["code"]`；本次 GET 返回 HTTP 200 |
| C3 | "长正文"假设**不成立**：首 chunk 仅 1390 字节 / 18 行；53 条中最大 2451、中位 1276 | 本地 `candidate/chunks.json` 实算；远端 doc size=1390 与之一致 |
| C4 | 容器内解析**分裂**：NSS 路径（`getent hosts`，Rust 客户端所用）→ `198.18.0.13`；另一路径 → 真实 `47.238.75.100`；容器 nameserver `127.0.0.11` → 宿主 Mihomo | `docker exec getent hosts` 三行输出 |
| C5 | 宿主运行 **Clash Verge / Mihomo（TUN + fake-IP）**：Mihomo 接口 DNS=`198.18.0.2`；进程 `clash-verge`/`verge-mihomo`；WinINET 代理 `127.0.0.1:7897`。`198.18.0.0/15` 是 RFC 2544 基准测试段，被 Mihomo 用作 fake-IP 池 | `Get-DnsClientServerAddress` / `Get-Process` / 注册表只读；hosts 无相关条目、mtime 7 月未动 |
| C6 | partial 与"embedding 从未发生"一致：doc `ec2a57c9…` size=1390、progress=0、chunk_count=0 | `GET /datasets/{id}` 与 `/documents`（HTTP 200） |
| C7 | dataset/doc 创建成功而 chunk 失败：前两者不触发 embedding，`add_chunks` 才触发 | 与 C1 自洽 |

## 推断（未验证）

- **I1**：旧 KB 发布成功时，宿主大概率未处于当前 fake-IP 状态。依据：旧 KB 28/28 存在、同形 `add_chunk` 曾成功。历史 DNS 状态未查。
- **I2**：只要容器内对 `api.siliconflow.cn` 仍解析为 `198.18.x`，任何候选的 `add_chunks` 都会在 embedding 阶段同样失败——与内容无关。依据：C1/C4 机制；本轮禁止新请求，未实测。

## 未解决

- **U1** 守卫在官方源码中的确切文件/版本行：宿主出口受限（raw 404、code-search 401）未取到。证据为镜像内编译二进制 `bin/ragflow_server` 含该字符串 + 日志原文。镜像 `infiniflow/ragflow:nightly`，sha256 `7b19d2fa…`，Created 2026-11-30，OCI version `24.04`。
- **U2** Clash/Mihomo 何时、为何对容器返回 fake-IP：其配置属私有 profile，非本批范围，未查。
- **U3** `embedding_model=8bbdd3f1…` 对应的公开模型名：内部 ID；provider 配置未读取。不影响根因。

## 建议的修复范围（本轮不执行，由 root 决定）

**A. 环境修复（推荐，根因所在）**：让容器对 `api.siliconflow.cn` 解析到公网地址（Clash 对该域名的 fake-IP 过滤/直连，或容器 DNS 绕开 fake-IP）。负责人：宿主/网络配置方——**不是本会话**，本批禁止改 hosts/代理/服务。修好后只读验证：`docker exec … getent hosts api.siliconflow.cn` 返回 `47.238.x`。然后另发 publish grant 单次重试：同名 dataset 已存在→回读复用，首 doc 复用，chunk 续写，0 删除。

**B. 源码改动**：**不需要**。产品与候选行为正确（fail-closed、0 删除、partial 保留）。若仅为便于诊断，可选让 `CHUNK_ADD_FAILED` 附带服务端 `message`（脱敏）——改 `services/commerce_knowledge_release_v2.py`，需旧字节归档 + 独立审批 + 新 scope。

**C. 隔离 trial dataset**：**不需要**。日志已给出直接原因；环境未修前任何新请求都会同样失败。若 root 仍要：唯一新 dataset、最多 1 次 `add_chunks`；禁止 DELETE。

**不要做**：环境未修前重试 publish（必然再失败）；不删 partial dataset `92dbbfea…`（留作证据）；不改 hosts/代理/服务/凭据。

## 完整性与安全

grant 前冻结件与 scope SHA 一致；所有 code/candidate/approval/namespace/journal/旧报告只读未改。原始日志仅在内存中，公开 artifacts 只含脱敏分类；未输出认证串/token/评论原文/request body；URL 只留无认证无 query 的 host/path；凭据仅经既有工厂内存使用，未打印、未哈希。

## 交 root

由 root 决定下一精确修复批（建议 A）。独立 Flash 可只读复验：容器日志 4497 行、`getent hosts` 输出、partial 状态、旧 KB/M4 计数。
