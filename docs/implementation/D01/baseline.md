# D01 固定环境与执行基线 — baseline.md（第 2 轮·turn18 精确路线；接 D01-review-1 fail）

> 状态：`ready_for_review`（待同一独立审查者按新文件哈希复审；不自批）。
> 第 1 轮 fail 快照保留于 `review1_snapshot/`（execution_report/lock/旧 smoke 副本）。
> 核验日期：2026-12-03（Asia/Shanghai）。本阶段不宣告 G0（Doris 在 D02）。

## 0. 任务模板核对（B-04 更正）

`技术文档/DSH执行任务/D01_execute.txt` **真实存在**（3,484B，2026-12-03 02:31:15；同目录含 D01_review.txt、D02–D07 模板与 index.json，index 已登记该文件为 D01 execute_task）。本轮已完整读取模板原文（17 行）——模板与 root 派发文本一致，未发现派发文本之外的额外要求；第 1 轮报告的「模板不存在（目录缺失）」系执行时路径拼写遗漏 `技术文档/` 前缀所致的**错误断言**，已在此更正。

## 1. 前置核验

十项审批 pass（approval_summary 10/10 + reviews 顶层实读）；未重复下载/重写已批资料。

## 2. 基线快照（environment_report.json + docker supplement v2 + input_sources.json）

- **git（只读）**：HEAD/branch/porcelain 13 行（5 个他人既有修改文件逐个 hash；untracked 顶层 8 条）；未 reset/stash/commit。
- **已批源指针**：big_data 14 CSV + 扩展 12 关键文件（含 DS09 活跃 2017）bytes+SHA256 全录入。
- **系统**：Windows；Python 3.12.2；原 .venv 核心包实测版本（pandas 3.0.1 等 5 项）。
- **磁盘（B-05 更正，双口径预算）**：
  - **容器真实数据盘 = `C:\Users\Administrator\AppData\Local\Docker\wsl\disk\docker_data.vhdx` = 36.49 GiB（C 盘）**——镜像 + 46 个命名卷所在；C 盘总 600.9 GB/余 197.7 GB。
  - `AppData\Local\wsl\{guid}\ext4.vhdx`（26.46 GiB）为 **WSL Ubuntu 发行版磁盘，与容器存储无关**（单列，防止再误指认）。
  - **E 盘容器 bind mount**（逐容器 Mounts 实测）：`E:\python\code\dify\docker\volumes` ≈1.11 GiB（db/plugin_daemon/redis）+ `E:\python\code\ragflow\docker\ragflow-logs`（≈0）。
  - 预算口径：**镜像/命名卷=C 盘 docker_data.vhdx 增长；bind mount=对应宿主盘**。第 1 轮以 E 盘数字填 docker_root 的块已删除；证据：environment_report_docker_supplement_v2.json（17 容器 Mounts 全量）。
- **RAGFlow 镜像（现状记录，未替换）**：`infiniflow/ragflow:nightly` = `sha256:7b19d2fa2327…`（RepoDigest/created/arch 在 supplement；N-01 已回填主报告）。
- TCP 监听口径：两种统计并列注明（47=LISTENING 行抽取；88=netstat 全量 IPv4/IPv6 双计）（N-03）。
- HANDOFF.md 为 root 全局文档会漂移：基线 20561→退修时 20867，已标注（N-02）。

## 3. 双锁与隔离环境（B-02/B-03 修复）

| 锁 | 范围 | 来源 | 干净环境实测（退出码全 0） |
|---|---|---|---|
| `requirements-commerce.lock.txt` | **数据子集锁**（仅数据处理 5 锚点+传递依赖，传递版本对齐原 .venv，14 行/纯 ASCII） | 安装后 freeze | `%TEMP%\d01_venv_data`：`pip install -r` exit 0 → `pip check` exit 0 → 数据 import exit 0 |
| `requirements-commerce-upstream.lock.txt` | **上游执行链锁**（141 行全量：deepagents 0.4.3/langgraph 1.0.9/langchain-core 1.2.14/aiosqlite/fastapi/uvicorn/openai/httpx/dotenv/yaml/ragflow-sdk…） | **原 .venv**（唯一实证跑通过上游链的环境）freeze | `%TEMP%\d01_venv_up`：`pip install -r` exit 0 → `pip check` exit 0 → 上游链 import（含 `from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver`）exit 0 |

- 本机 pip 默认 GBK 事实：锁含中文注释时 `pip install -r` 会 UnicodeDecodeError（review-1 B-02 实证）——两锁现均为纯 ASCII 注释。
- 可复现边界：数据子集锁 ≠ 整个项目可复现（第 1 轮的过度表述已撤回）；上游链锁才承载执行链。
- 安装/验证命令与退出码：locks_install_log.json（本轮生成）。

## 4. 上游最小任务（B-01 修复：root 精确路线，turn18）

- **入口核对**（写明）：`api/server.py:82-92` POST `/api/task` → `agent/main_agent.py:71` `run_deep_agent`（astream 驱动）→ `agent/main_agent.py:36-53` `get_main_agent` → `deepagents.create_deep_agent` 图 → 图内工具 `tools/markdown_tools.py:15-52` `generate_markdown` 产出 Markdown。
- **root 精确路线执行**（`docs/implementation/runtime/D01_upstream_guidance.md` + turn17 指令）：
  1. `import agent.main_agent as ma`；`ma.checkpoint_db_path` 重定向到 mkdtemp/UUID 目录的 `checkpoints_smoke.db`（**实际生效路径磁盘实证**；原业务默认路径 data/checkpoints.db 单列记录、全程未写入——mtime 2026-11-30 + hash 取证；不写原 data/checkpoints.db）。
  2. 保存原 `create_deep_agent` 引用→包装器替换模块属性（覆盖 tools=[原 generate_markdown]、subagents=[]、system_prompt=固定非敏感小任务、末尾追加 `MarkdownOnlyGuard`）→ **实际 `await ma.get_main_agent()` 取得真实图**；运行时计数：get_main_agent=1、wrapper=1（非静态 ENTRY_MAP）。
  3. **真实临时 SQLite 优先**：本轮在 ≤120s 硬超时内**完整通过**（第 1 轮变体探针的挂起未复现，历史证据保留于 graph_variants_probe.json）；原函数创建的 SQLite 连接 finally 关闭。
  4. **MarkdownOnlyGuard（AgentMiddleware 正式子类，双钩）**：`awrap_model_call` 过滤 request.tools → kept=['generate_markdown']、**dropped=['write_todos','ls','read_file','write_file','edit_file','glob','grep','task']**（实证 DeepAgents 内建工具存在且被白名单移除，非仅靠 tools 列表/subagents=[] 声明）；`awrap_tool_call` 拒绝其余工具（blocked 返回同形 ToolMessage）并校验固定 filename/path 空/目标 resolve 后在 UUID 目录/次数上限 3。
  5. `set_session_context(outdir.resolve())` 于 finally `reset_session_context(tok)`；原函数 SQLite 连接关闭；异常留日志、退出非 0。
  6. **证据（canonical run：2026-12-03T11:36:11 / d01_up_sqlite_sc4cviog / 78ee5f65…，与随附 log/留存副本四面一致）**：AIMessage 工具调用 generate_markdown（tool_call_id 实测）→ **同 tool_call_id ToolMessage status=success**（"已成功生成"）→ **最后非空 AI 响应**（usage_metadata 在案）；产物由**原 generate_markdown 生成**（smoke 未 write_text 伪造）：UUID 目录、**592B、token D01FW-9027 命中、sha256 `f2444320…`**；留存副本 upstream_smoke_result.md 893B（含 provenance footer，引用同一 run）。**975B/`a07e81c4…` 为 11:34:58 另一次成功运行 → superseded**（实物保留，全量归档 upstream_runs_archive.json）。每试验 ≤120s。checkpoint 路径字段语义 erratum 见 execution_report（B-06）。
- **MemorySaver 覆盖试（root 授权的回退路径）**：completed 且产物生成，但 **guard 钩子未被调用（calls=0）**——旁路异常如实记录；因 SQLite 主路已通过，未采信该 trial。
- **边界声明**：经原 `get_main_agent` 真实函数取图并 astream；`run_deep_agent` 外壳与 `/api/task` HTTP 层未执行（避免写 repo 业务现场）——**不宣称完整业务入口/持久化链已通过**；本轮 SQLite 即真实临时保存器（非 mock）。
- 证据：`upstream_smoke_log.json`（trials/guard/tool_messages/usage/双 hash）+ `upstream_smoke_result.md`（原工具产物副本+来源证明）+ `graph_variants_probe.json`（历史挂起证据）。

## 5. RAGFlow 独立测试闭环（第 1 轮已 pass，本轮未改动证据）

dataset `f3c22511…` / doc `419c2d9c…` / 检索命中 D01SMOKE-7391；既有知识库（2 个）未改；结果文件不变。

## 6. ops/dsh（第 1 轮已 pass）

call.mjs 逐字节副本（sha256 一致）+ README；补记源副本位于易失临时目录与最后核对时间（N-05）。

## 7. 未改写核验

integrity_verification.json：26 项已批源 mismatch=[]；git 对比确认仅本项新增；第 1 轮 fail 快照在 review1_snapshot/。

## 8. 边界

未宣告 G0；未改全局 HANDOFF/catalog/reviews/模型绑定；未递归派发；凭据零打印零落盘。
