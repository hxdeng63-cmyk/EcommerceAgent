# CommerceAgent

CommerceAgent 是面向电商运营、管理层和分析师的本地问答工作台。你可以用中文查询 Olist 订单指标、比较不同品类的销售额，或追问指标怎么算。工作台把回答、数据表和证据放在一起，方便核对统计周期、金额单位和可见范围。

已配置的开发机从 [统一入口](http://127.0.0.1:8774/unified) 进入 **Answer V2**。首次检出请先完成下方离线检查。仓库提供代码、注册表和构建好的页面，真实数仓、知识索引和本机会话需要另行准备。

**打开页面和切换角色都会自动提交问题。** 这些请求可能查询真实数据、写入会话和审计记录，并产生服务调用费用。只想检查状态时，请直接请求 `GET /healthz`，无需打开工作台。

## 从两个问题开始

初次打开默认以分析师身份查询两个品类的 M11 销售额。切换角色会清空当前界面、开启新会话并发出该角色的默认问题。运营也会查询两个品类的 M11，管理层会查询全站 M01。下列手动提问会另外发起请求。

1. **核对品类销售额。** 切到「运营」，点「housewares M11」，或输入「查询 2018年7月 M11 housewares 品类销售额。」展开分析工作台，核对数据表的月份、品类、金额和证据。默认运营范围含 `housewares` 和 `bed_bath_table`，只返回授权品类金额，不展示全站分母和占比。
2. **区分定义和实值。** 切到「管理层」，输入「请给我 M11 的定义。」检查知识库依据。再点「品类权限边界」，查看同一指标的品类实值为何被拒绝。管理层可以查全站 M01 销售额和 M02 订单数。

分析师可在授权范围内使用 [M01–M20 指标注册表](config/metrics/commerce_metric_registry20_v1.json)。实际可答范围还受查询维度、已发布数据和知识版本限制。遇到澄清提示，补充月份、指标和品类。遇到 `denied` 检查授权，遇到 `fallback` 查看缺少的能力或证据，不能把缺数当作零。

## 安装与离线检查

以下命令用于 Windows PowerShell、CPython 3.12 和独立检出。已有项目先确认当前分支包含 [8774 启动配置](config/unified_startup.json)。私有仓库需有读取权限。不要在正在提供服务的目录切换分支或跑测试。

建议选择较短且不含空格的检出路径，并确认 Git 支持长路径。深层文件可能超出 Windows 路径限制，启动脚本传递的路径含空格时也可能被拆成多个参数。

```powershell
git clone --branch hxdeng63-cmyk/commerce-v2-startup-readme https://github.com/hxdeng63-cmyk/EcommerceAgent.git
cd EcommerceAgent
python -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r requirements.txt
& $python -m pip install pytest ruff
& $python -m pytest -q tests/test_unified_startup_config.py
```

项目依赖包括 FastAPI、Uvicorn、HTTPX、MySQL Connector 和 SQLGlot。按历史基线复现时，参照[开发机安装与恢复手册](docs/implementation/MC-07F/DEVELOPMENT_ENTRY.md)组合使用 `requirements-commerce-upstream.lock.txt` 和 `requirements-d07.lock.txt`。日常运行可直接使用已提交的静态页面，无需 Node.js。

## 准备本机依赖

| 用途 | 配置与检查 |
| --- | --- |
| 语言模型 | 参照 [.env.example](.env.example) 在本机配置 `OPENAI_BASE_URL`、`OPENAI_API_KEY`。启动命令以 `glm-5.4` 为例，需网关实际支持。`COMMERCE_V2_NLU_MODEL` 可单独指定 V2 意图识别模型。 |
| 数值查询 | 准备已发布的 Apache Doris 数据和受限只读账户。由管理员提供 `%LOCALAPPDATA%\CommerceAgent\doris514-readonly.json`，按[只读校验实现](services/commerce_runtime_readonly.py)核验身份。 |
| 定义和知识检索 | 配置 `RAGFLOW_API_URL`、`RAGFLOW_API_KEY` 和已发布的 KB514 知识组合。页面显示本地配置就绪时，仍需用授权问题验证远端检索。 |
| 默认组合与会话 | 按[恢复手册](docs/implementation/MC-07F/DEVELOPMENT_ENTRY.md)核对仓库路径、策略、版本摘要和 `output/unified/_runtime/default_bundle_cutover_lineage_v2.json`。以下命令适用于已有匹配的 `default_bundle_policy_v1.runtime.json` 的开发机。 |

缺少私有配置或同版恢复材料时，先用离线测试。请保留已有 `.env`、策略和血统文件，不要复制其他机器的会话、创建空标记或跳过绑定校验。

## 启动和验证 8774

在**已准备好运行数据**的仓库根目录执行。已有实例时直接跳到验证。启动器固定监听 `127.0.0.1:8774`，单进程、单 worker。每次从新终端启动，都要先选择本机策略。启动时的血统校验早于模型模块读取 `.env`。

**不要给 `start_unified.ps1` 传 `-Port` 来启动隔离实例。** 脚本没有这个参数，会忽略 `-Port 8776`，仍尝试启动 8774。直接运行 Python 入口时，`--port 8776` 会因绑定不符而被拒绝。请遵守本机 PowerShell 执行策略。

```powershell
$env:COMMERCE_DEFAULT_BUNDLE_POLICY = (Resolve-Path .\output\unified\_runtime\default_bundle_policy_v1.runtime.json -ErrorAction Stop).Path
powershell -NoProfile -File .\ops\unified\start_unified.ps1 -Model glm-5.4
```

```powershell
$base = 'http://127.0.0.1:8774'
Invoke-RestMethod "$base/healthz" | Select-Object pid, workers, model, active_business
Get-NetTCPConnection -LocalPort 8774 -State Listen | Select-Object LocalAddress, OwningProcess
curl.exe -sS -L -o NUL -w "%{http_code} %{url_effective}\n" "$base/unified"
Invoke-RestMethod "$base/api/v2/runtime/info" -Headers @{'X-Demo-Role'='ops'}
```

核对监听 PID 与健康响应一致、`workers=1`、模型与启动参数相符。默认应看到 `200` 和 `/static/v2/index.html`。最后一行适用于本机演示模式。页面可访问只能证明静态资源可用，业务还要核对连接、权限和证据。

### 重启和 V1 回退

[启动脚本](ops/unified/start_unified.ps1)先核验[签名绑定](docs/implementation/U1-00/selected_binding.json)，再按以下顺序选择页面。配置随代码持久保存，重启服务仍会读取，不会设置系统变量或开机自启。

| 启动条件 | 结果 |
| --- | --- |
| 进程显式设置 `COMMERCE_ENABLE_V2=0` 或 `1` | 分别启动 V1 或 V2，优先于配置文件 |
| 开关未设 | 读取 `config/unified_startup.json` 的唯一布尔字段 `enable_v2`，仓库值为 `true`。`false` 关闭 V2 |
| 开关和文件都不存在 | 保持 V1 |
| 无效开关或所选配置格式错误 | 拒绝启动，修正后再试 |

直接运行 `api/unified_ui_app.py` 或创建应用时不会读取这份启动配置，未设开关仍为 V1。其他端口、影子服务和旧入口不受影响。

**先安全停服，再启动。** 暂停新请求，核对进程身份，确认 V1 活动数归零、V2 同步和异步任务均已完成。`/healthz` 只统计 V1 业务。通过服务专属控制台向 Uvicorn 发送一次 Ctrl+Break，等待进程退出和端口释放。若启用了 V2，还需核对关闭审计 `clean_drain=true`。无法确认控制台归属或排空时保留实例。

**不要沿用旧手册的 `stop_unified.ps1` 停止 V2。** 即使调用时不加 `-Force`，该脚本通过前置检查后仍执行 `Stop-Process -Force`。健康检查不可读或 V2 仍在处理请求时，也可能强制终止服务。

以下命令在已设置上述策略的终端中，**每次只选一条**。`cmd /c` 将覆盖值限制在本次启动中。

```powershell
# 临时回退 V1
cmd /d /c "set COMMERCE_ENABLE_V2=0&& powershell -NoProfile -File .\ops\unified\start_unified.ps1 -Model glm-5.4"

# 下次按项目默认值启动（当前终端没有显式开关）
powershell -NoProfile -File .\ops\unified\start_unified.ps1 -Model glm-5.4
```

回退后 `/unified` 落到 `/static/unified/index.html`，`/v2`、`/static/v2/index.html` 和 `/api/v2/*` 返回 404。保留 V2 状态目录。使用 V2 时也可直接查看 [V1 页面](http://127.0.0.1:8774/static/unified/index.html)。

## 权限与数据安全

- V2 提供同步 `POST /api/v2/ask` 和异步 `POST /api/v2/ask/async`。异步请求请保留 `submission_id`，以同一主体、角色和权限范围轮询 `GET /api/v2/result/{submission_id}`。超时或 503 后先核实是否已提交，重复 POST 可能重复执行。会话、结果和审计没有跨库原子性保证。
- 默认 `COMMERCE_V2_AUTH_MODE=dev_demo_header` 仅供单人本机演示。本机调用方可自行指定 `X-Demo-Role`。`COMMERCE_V2_OPS_ALLOWED_CATEGORIES` 控制运营白名单。后端也支持 `hmac_token` 与 `COMMERCE_V2_TOKEN_SECRET`，内置演示页发送的是角色头。V1 的 `/api/unified/*`、`/api/task` 和 `/ws/{thread_id}` 沿用旧权限，切换 V2 不会为它们增加登录校验。不要把服务转发到公网。
- 默认 `COMMERCE_V2_PUBLIC_SOURCE=disabled`。模型和检索服务可能接收问题内容并产生费用。只提交获准的数据。数仓查询使用只读身份和 [SQL 护栏](services/sql_guard.py)。
- V1 会话位于 `output/unified/conversations/`，V2 的 SQLite 会话、异步结果和审计文件位于 `output/unified/_runtime/v2_state/`。遵守[同步范围](GITHUB_SYNC.md)，密钥、运行数据、日志、原始语料均留在本机。

## 常见问题

| 现象 | 先检查 |
| --- | --- |
| `PORT_CONFLICT` 或已有 PID | 对照监听进程与 `/healthz`。无法确认属主时不要终止进程。 |
| `BUNDLE_NOT_READY`、血统不匹配或绑定 SHA 漂移 | 核对服务根目录、策略环境变量及同版恢复材料，保留故障现场。 |
| 仍进 V1 或 V2 路由 404 | 检查实际运行版本、是否使用 8774 脚本及当前进程开关。修改配置需重启。仅改 `.env` 不会选中页面。 |
| 403、`denied` 或查不到数据 | 先核对身份模式、角色和品类，再分别检查 Doris 只读身份、RAGFlow 发布版本和模型授权。 |

## 维护与回归

在隔离的完整源码副本中执行。使用项目虚拟环境，保持运行目录与现有服务分开。

```powershell
& $python -m pytest -q tests/answer_v2
& $python -m unittest tests.test_intent_pipeline_v2_redteam
& $python -m unittest discover -s tests -p test_kb_v3_ragflow_adapter.py
& $python -m unittest discover -s tests -p test_c08_bundle_policy_v2.py
& $python -m unittest discover -s tests/m7 -t . -p "test_m7_*.py"
& $python -m ruff check --no-cache
git diff --check
```

| 目录 | 阅读入口 |
| --- | --- |
| `api/`、`agent/unified/`、`services/answer_v2/` | [应用工厂](api/unified_ui_app.py)、[V2 生命周期](api/answer_v2_integration.py)、[权限规则](services/answer_v2/permissions.py) |
| `frontend/answer_v2/`、`static/` | [前端构建](frontend/answer_v2/README.md)、V1 与 V2 静态页面 |
| `ops/unified/`、`docs/implementation/` | [U1 历史启停手册](docs/implementation/U1-07/UNIFIED_LAUNCH_AND_ROLLBACK.md)、[C2 应用层开关记录](static/v2/README_STAGE_C2_CUTOVER.md)。历史端口和停服步骤仅供追溯，当前启动默认值见上文。 |
| `tests/`、`evaluation/m7/` | [离线评测指南](evaluation/m7/RUNNER.md)、[预注册与留出集隔离](evaluation/m7/M7_PREREGISTRATION_V1.md) |

项目基于 [JinYcY/MultiAgent（MultiAgent-Search）](https://github.com/JinYcY/MultiAgent) 二次开发。保留上游 [MIT 许可证](LICENSE) 和版权声明 © 2026 jayergood。
