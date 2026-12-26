# Answer V2 前端产物与阶段 C2 切流说明（D4b）

- **当前阶段（C1 影子实测期）**：
  - 本目录 `static/v2/index.html` 基于 `05_CACHE/commerce-agent/20261226/answer-v2/ui-r2/dist/index.html` 复制并做最小运行态适配（顶栏动态拉取 `GET /api/v2/runtime/info` 展示真实 Doris / RAGFlow `kb514` / `glm-5.4` / `ops` 授权品类，兼容可选 `scenario` 字段）。
  - 挂载于独立影子服务 `http://127.0.0.1:8776/v2`（静态目录 `/static/v2`，严禁 `app.mount("/")` 遮蔽 `/api/*`）。
  - 原 `static/unified/` 与现网 `http://127.0.0.1:8774/unified` 保持 **0 改动**。

- **未来阶段（C2 同壳切流预案，须用户二次显式授权）**：
  1. 在非锁定的 `api/unified_ui_app.py` 增补特性开关 `COMMERCE_ENABLE_V2=0|1`（默认 `0`）与入口切流开关 `COMMERCE_UNIFIED_DEFAULT_UI=v1|v2`（默认 `v1`），并将 `V1DelegateBackend` 切换为同进程 `InProcessV1Delegate(app.state.runtime)`。
  2. 保留 `static/unified/`（挂载于 `/static/unified` 与 `/unified/v1`）与 `static/v2/`（挂载于 `/static/v2` 与 `/v2`），绝不覆盖删除原 V1 静态资源。
  3. **一键回滚**：将 `COMMERCE_ENABLE_V2=0`（或 `COMMERCE_UNIFIED_DEFAULT_UI=v1`）并重启 8774，即可在 15 秒内完全恢复原 `/unified` 页面与纯 V1 服务，且无需修改任何 11 个 V1.0.0 字节锁定文件或 MC-07C/07F witness 固定文件。
