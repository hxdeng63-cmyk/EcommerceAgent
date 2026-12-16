# D01 执行报告（第 2 轮）— D01-review-1 fail 后定点退修

> 状态：`ready_for_review`（停等 root 派**同一独立审查者**按新文件哈希复审；不自批、不开始 D02）。
> 第 1 轮 fail 快照：[review1_snapshot/](review1_snapshot/)（报告/锁/旧 smoke 副本）。机器可读版：[execution_report.json](execution_report.json)。

## B-01 上游最小任务——root 精确路线（turn18，真实执行）

- **入口核对**（写明）：`api/server.py:82-92` `/api/task` → `agent/main_agent.py:71` `run_deep_agent`（astream）→ `:36-53` `get_main_agent` → `deepagents.create_deep_agent` 图 → 图内 `tools/markdown_tools.py:15-52` `generate_markdown`。
- **按本机真实签名执行**（版本实测：deepagents 0.4.3 / langchain 1.2.10 / langchain-core 1.2.14 / langgraph 1.0.9 / checkpoint-sqlite 3.0.3 / aiosqlite 0.22.1 / tavily 0.7.21）：
  1. `ma.checkpoint_db_path` → mkdtemp/UUID 临时 SQLite（**真实保存器**，不写原 data/checkpoints.db）。
  2. 保存原 factory 引用 → 包装器替换 `ma.create_deep_agent`（覆盖 tools=[原 generate_markdown]、subagents=[]、固定 system_prompt、**末尾 MarkdownOnlyGuard**）→ `await ma.get_main_agent()` 取真实图；**运行时计数 get_main_agent=1、wrapper=1**。
  3. **真实临时 SQLite 本轮 ≤120s 完整通过**（第 1 轮变体探针挂起未复现，历史证据保留于 graph_variants_probe.json）；原函数 SQLite 连接 finally 关闭；每试验 ≤120s 硬超时。
  4. **MarkdownOnlyGuard（AgentMiddleware 子类）双钩**：`awrap_model_call` 过滤 request.tools → kept=['generate_markdown']、dropped=['write_todos','ls','read_file','write_file','edit_file','glob','grep','task']（实证 DeepAgents 内建工具存在且被白名单移除）；`awrap_tool_call` 拒绝其余工具（blocked 返回同形 ToolMessage）+校验固定 filename/path 空/目标 resolve 后在 UUID 目录/次数≤3。
  5. `set_session_context(resolved outdir)` → finally `reset_session_context(tok)`；SQLite 连接关闭；异常留日志退出非 0。
  6. 证据：AIMessage generate_markdown 调用（tool_call_id 实测）→ **同 id ToolMessage success** → 最后非空 AI 响应（usage 在案）→ 产物由**原 generate_markdown** 生成（UUID 目录/**592B**/token D01FW-9027/sha256 **`f2444320…`**）；smoke 未 write_text 伪造正文。
- **MemorySaver 回退试**：completed 且产物生成，但 **guard 钩子旁路（calls=0/model_filter=null）**——旁路异常如实记录；SQLite 主路已通过，不采信该 trial（root 授权的回退仅在 SQLite 挂起时启用）。
- **B-06 checkpoint 路径更正（定点）**：`checkpoint_db_redirected_to` 实际生效路径 = `…\Temp\d01_up_sqlite_sc4cviog\78ee5f65…\checkpoints_smoke.db`（磁盘实证）；原误记值（业务路径）保留于 `…_original_erratum_value`；业务库未被写入（hash/mtime 取证：mtime=2026-11-30，早于执行窗口；审查者已独立证实）。脚本采集语义已修正（恢复模块属性前捕获 checkpoint_db_actual；before_patch 记录业务默认路径）。
- **B-07 run 统一对齐（定点）**：**canonical run = 2026-12-03T11:36:11 / d01_up_sqlite_sc4cviog / 78ee5f65…**：产物 **592B / `f2444320…`**（磁盘实证）；留存副本 upstream_smoke_result.md **893B / `72b6e262…`**（含 provenance footer，引用同一 run）；json/log/md/副本四面一一对应。**975B / `a07e81c4…` 属 11:34:58 另一次成功运行 → superseded**（实物保留于 %TEMP%\d01_up_sqlite__33wcm36，归档 upstream_runs_archive.json 全量 16 目录逐项哈希）。
- **边界**：经原 `get_main_agent` 真实函数取图并 astream；`run_deep_agent` 外壳与 HTTP 层未执行（避免写 repo 业务现场）——**不宣称完整业务入口/持久化链已通过**。
- 证据：`upstream_smoke_log.json` / `upstream_smoke_result.md` / `graph_variants_probe.json`；运行 venv=`%TEMP%\d01_venv_up`（上游执行链锁）。
- **运行时发现（登记待 root 排期，未改业务代码）**：AsyncSqliteSaver 组合在第 1 轮变体探针中挂起（20min 零 CPU 无 TCP）；本轮同组合于 120s 内完成——挂起为**间歇性**，保留两类证据供 root 参考决策。

## B-02/B-03 双锁（纯 ASCII + 干净环境实测）

| 锁 | 范围 | 来源 | 干净环境验证（全 exit 0） |
|---|---|---|---|
| `requirements-commerce.lock.txt` | **数据子集**（14 行；传递依赖对齐原 .venv） | .venv-commerce 安装后 freeze | `%TEMP%\d01_venv_data`：install -r / pip check / data imports |
| `requirements-commerce-upstream.lock.txt` | **上游执行链**（141 行全量） | 原 .venv freeze（唯一实证跑通链） | `%TEMP%\d01_venv_up`：install -r / pip check / 上游 imports |

- 本机 pip 默认 GBK 事实已在 baseline 声明；两锁纯 ASCII。
- 边界：数据子集锁 ≠ 整个项目可复现（第 1 轮过度表述撤回）。命令/退出码：locks_install_log.json。

## B-04 模板断言更正

`技术文档/DSH执行任务/D01_execute.txt` **存在**（3484B；index.json 已登记）——第 1 轮「不存在」系路径前缀遗漏的错误断言，已更正；模板 17 行全文已读，与派发文本一致、无遗漏要求。

## B-05 Docker 存储更正

- **真实数据盘**：`C:\…\Docker\wsl\disk\docker_data.vhdx = 36.49 GiB`（镜像+46 命名卷；C 盘总 600.9/余 197.7 GB）。
- Ubuntu 发行版 `ext4.vhdx`（26.46 GiB）**单列**，与容器无关。
- `environment_report.json` 的 docker_root（E 盘数字）块已删除；补登记 E 盘 bind mount：dify volumes 1.11 GiB + ragflow-logs ≈0（逐容器 Mounts 全量见 supplement v2）。
- 双口径预算：镜像/命名卷=C 盘；bind mount=对应宿主盘。

## 非阻断项随报告修正

N-01 ragflow_inspect 回填；N-02 HANDOFF 漂移标注；N-03 TCP 口径并列（47/88 双计说明）；N-04 dataset 计数时点注记；N-05 call.mjs 源易失性注记；N-06 锁行数说明。

## 未改写核验

第 1 轮方法延续：input_sources 26/26 重哈希一致；git 仅本项所有权内新增；5 个他人既有修改文件与已批数据未动（第 1 轮 C-02/C-03 pass 结论按新快照继续成立，本轮再证）。

## 边界

**未宣告 G0**（Doris 在 D02）；未开始 D02；不改全局 HANDOFF/catalog/reviews/模型绑定；不递归派发；凭据零打印零落盘。本回合结束，停等复审。
