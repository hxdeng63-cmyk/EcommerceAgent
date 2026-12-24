# CommerceAgent 开发机使用与恢复手册

MC07F revision3 的历史记录已完成独立审批、root 登记及真实激活；这不证明当前检出或服务仍就绪。历史获准环境的本机入口为：<http://127.0.0.1:8774/unified>。本页 C16 增补是工程准备，真实重启、组合改写、故障演练和 V1.0.0 终审仍须各自批准与验收。

历史激活核验中，新会话默认使用已签 Doris 514 数仓、`commerce-kb-514-v1` 知识库及批准的评论索引组合，指标覆盖 M01–M20。旧会话保留旧组合，不自动迁移。原五个会话、四条历史记录及五条旧 alias 映射保留。当前行为须由下述只读检查和获准业务请求重新确认。

可以在页面新建会话输入以下两条历史实测样例。

- `M18 2018-06`：实际已验证，返回四类支付方式的金额与份额。
- `解释 M01 口径`：实际已验证，返回新版知识库依据。检索内容可能截断，答案会标注证据不足。

验收原件见 [root 激活核验](../runtime/MC-07F_root_activation_verification.json)、[实现独立签收](../runtime/MC-07F_root_adoption.json)、[独立审批](independent_review_r3/review.json)。全套二十指标真实候选资格证据按原始 SHA 复用，root 最终激活后另测一次真实数值请求和一次知识请求。

目前已知的展示限制是 `/api/unified/metrics` 顶层旧摘要为 8/20，应读取嵌套 `default_bundle`。M18 的摘要沿用 ratio 单位和“品类”标签，应核对报告原始金额字段和支付类型。详见上面的 root 核验记录。

## 从干净检出安装并复跑离线检查

在 Windows 上使用 PowerShell、CPython **3.12.2** 和 `uv`。从项目仓库检出指定候选提交，先用 `git rev-parse HEAD` 记录完整提交。以下命令在尚未创建 `.venv` 的独立干净检出中执行。

```powershell
python --version
python -m venv --without-pip .venv
$python = (Resolve-Path .venv/Scripts/python.exe).Path
uv pip install --python $python --requirement requirements-commerce-upstream.lock.txt --requirement requirements-d07.lock.txt
uv pip check --python $python

$scratch = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $scratch | Out-Null
& $python -I -B -X utf8 tests/m6/c01_profile_compatibility.py (Join-Path $scratch c01)
& $python -B -X utf8 -m unittest discover -s tests -p test_kb_v3_ragflow_adapter.py
& $python -B -X utf8 -m unittest discover -s tests/m7 -t . -p 'test_m7_*.py'
& $python -I -B -X utf8 docs/implementation/C07/replay.py --evidence-dir (Join-Path $scratch c07)
```

逐条核对退出码。C17 的本地干净克隆 `61c8ba6` 新装了 142 个包，`uv pip check` 退出 0，C01 得到 31 项合成观察，C05 通过 34 项合成测试，M7 通过 126 项离线测试。用临时运行目录发起进程内 ASGI 请求时，`/healthz` 返回 200，`/unified` 返回 307 并跳转至 200 页面，无外部调用。C07 在后续干净克隆 `3c2cdd7` 的独立新环境中复放，5 个子步骤均退出 0。上述是工程验证，C16 的真实服务和业务验收仍待执行。

本项目基于 MultiAgent-Search 二次开发。上游安装、项目结构和通用 Agent 见[仓库 README](../../../README.md)，代码许可见 [MIT LICENSE](../../../LICENSE)。CommerceAgent 的服务入口、统一路由和离线测试见 [`api/`](../../../api)、[`services/`](../../../services)、[`tests/`](../../../tests)。两份固定依赖文件提供开发机已验证的安装组合。原始数据、环境变量、凭据、运行数据、日志及临时证据按 [GitHub 同步范围](../../../GITHUB_SYNC.md) 在本机单独管理。Olist 源记录载明 CC BY-NC-SA 4.0，按[来源和许可记录](../../data_sources/items/02_reviews.md)核对拟用数据和用途。

## 九表、质量与对账资料

九张 Olist 源表按 [table_manifests.json](../../../data/manifests/table_manifests.json) 的文件名、大小、SHA256、逻辑行数和候选键核对。逻辑行由 CSV 解析得到，评论字段里的换行属于同一条记录。

| 对应源表与 `ods_` 表后缀 | 源清单逻辑行数 |
| --- | ---: |
| `customers` | 99,441 |
| `geolocation` | 1,000,163 |
| `orders` | 99,441 |
| `order_items` | 112,650 |
| `order_payments` | 103,886 |
| `order_reviews` | 99,224 |
| `products` | 32,951 |
| `sellers` | 3,095 |
| `category_translation` | 71 |

| 工作 | 仓库入口 |
| --- | --- |
| 源数据画像与关联 | [画像脚本](../../../etl/profile_sources.py)、[EDA](../D03/EDA.md)、[源表 ER 图](../D03/er_diagram.md)、[键与孤儿行](../D03/keys_orphans_conflicts.json) |
| 数仓模型与字段 | [数仓 ER 图](../D05/er_model.md)、[字段字典](../D05/model_dictionary.md)、[Doris 基线 DDL](../../../warehouse/sql/doris/ddl_commerce_dw.sql)、[代表订单事实扩展 DDL](../../../etl/dwd_rep_d04/ddl_dwd_fact_order_rep_d04.sql) |
| ODS 装载、转换与质量 | [D06 装载](../../../etl/d06_load_doris.py)、[转换与 DQ](../../../etl/d06_transform_dq.py)、[DQ10](../../../etl/d06_dq10.py)、[历史 DQ10 结果](../D06/dq10_result_b.json)、[D06 运行记录](../D06/execution_report.md) |
| 指标与跨引擎对账 | [20 指标注册表](../../../config/metrics/commerce_metric_registry20_v1.json)、[MySQL 对照 SQL](../../../warehouse/sql/reference_mysql/v1)、[D04 对账](../D04/reconciliation.json)、[样本验证 SQL](../../../warehouse/sql/doris/d05_verify.sql) |
| 知识、评论与评估 | [KB 来源目录](../../data_sources/catalog.json)、[KB514 入口清单](../../../knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/entry_manifest.json)、[已签组合](../runtime/KB514_ADOPTED_BUNDLE_V1.json)、[历史 48 例交付记录](../U2-04/execution_report.md)、[M7 运行指南](../../../evaluation/m7/RUNNER.md)、[M7 评估约定](../../../evaluation/m7/PREREGISTRATION.md) |

基线 DDL 含历史探针，D06 装载和转换会写数仓。按已批准的同版 manifest、目标库和权限执行相应 ETL。C16 的只读复核记录分别绑定源 CSV、九张实际 ODS、指标对账、当前 Doris/KB/评论组合和报告。历史 D06 的 DQ 与跨引擎对账使用当时的版本。

## 经批准的本机启动、恢复与组合回退

使用本机已有模型、RAGFlow/向量化和 Doris 只读配置。参考 [环境变量模板](../../../.env.example) 和 [只读配置校验](../../../services/commerce_runtime_readonly.py)。默认组合的私有只读配置位于 `%LOCALAPPDATA%/CommerceAgent/doris514-readonly.json`，本机有效模型配置由模型适配器读取 `.env` 或 `deploy/doris/.env.local`；具体秘密由本机管理。先在实际运行环境核对连接、DNS 和批准的服务身份，再用一条知识请求核实真实检索的来源及版本。遇到解析或向量化不可用，保留错误码，由有权限的操作者核对本机或容器配置并恢复，参考 [DNS 历史诊断](../DV-04/revision8/execution_report.md)。

在启动获准、端口空闲且已准备对应谱系状态的开发机仓库根目录执行。若本服务已经运行，直接查询健康状态。保持默认 `output/unified/conversations` 与 `output/unified/_runtime` 布局。启动器校验固定绑定 `127.0.0.1:8774` 及其 SHA256，并启动单进程、单 worker。示例沿用 MC-07F 实测模型，使用候选回执中实际获准的模型执行。

启动前先核候选提交、政策选择路径和授权绑定。干净检出自带 `activation=active` 配置，但不自带本机私有只读配置、会话库或 `output/unified/_runtime/default_bundle_cutover_lineage_v2.json`。这些运行文件须从批准的同版恢复材料准备并核对路径、SHA 和旧 alias/会话谱系；不能把新建空目录当作恢复成功，也不能为消除报错自行重盘点或改 active 配置。只读预检示例见下方 `dry-run`；出现缺失、漂移或拒绝时先停止该流程。健康与页面 200 本身不能证明组合可用。

```powershell
& .\ops\unified\start_unified.ps1 -Model glm-5.4
$base = 'http://127.0.0.1:8774'
Invoke-RestMethod "$base/healthz"
(Invoke-WebRequest "$base/unified" -UseBasicParsing).StatusCode
(Invoke-RestMethod "$base/api/unified/metrics").default_bundle
```

启动应返回 `ok=true`，健康的 `pid` 应与 `Get-NetTCPConnection -LocalPort 8774 -State Listen` 的 `OwningProcess` 一致，`workers=1`，页面跟随跳转返回 200。真实业务还须核 `default_bundle` 和实际任务报告。从干净检出看到配置为 `active` 时，仍需检查本机已批准的只读配置与谱系文件 `output/unified/_runtime/default_bundle_cutover_lineage_v2.json` 是否齐备、相互匹配。缺失或漂移时提交错误码和绑定 SHA，按审批记录恢复。

正常停止前停止提交新任务，核 `/healthz` 可读且 `active_business=0`，通过 `Get-CimInstance Win32_Process` 确认 8774 的属主命令行是本检出的 `api/unified_ui_app.py`，再执行 `& .\ops\unified\stop_unified.ps1`。核退出码、`pid_gone`、`port_8774_free` 和 `legacy_8772_untouched`。健康不可读或属主无法核实时，保留现场和日志，按单独批准的故障处置范围操作。启动失败先看 `ops/unified/unified_8774.log`、`ops/unified/unified_8774.log.err` 和 `.unified_8774.pid`，核端口、绑定 SHA 及异常码。对外交付只保留脱敏的时间、版本、错误码、退出码和核验结果。完整脚本行为及历史 8772 入口说明见[统一启动与回退记录](../U1-07/UNIFIED_LAUNCH_AND_ROLLBACK.md)。

恢复时按同一提交与同一会话目录启动。预期遗留 `queued`、`running` 变为 `interrupted` 并记录 `task_interrupted`，真实操作人员按任务语义决定是否另行发起请求。用 `GET /api/unified/ui/task/{task_id}` 和 `GET /api/unified/events/{task_id}` 核状态、原因及已完成的历史报告。状态转换见[任务恢复实现](../../../services/unified_tasks.py)。故障演练仅在单独批准的候选环境模拟依赖不可用和任务中断，记录用户界面能看到的错误、恢复后的新任务和历史读回。

现行 MC-07F 的只读预检如下。它读取批准的政策、组合、只读配置就绪状态与本机会话谱系，不启动服务、不连接业务查询、不改写组合。本节未传 `--config` 的命令只适用于 `COMMERCE_DEFAULT_BUNDLE_POLICY` 未设置或精确指向仓库默认 `config/bundle/default_bundle_policy_v1.json` 的已批准环境，并使用默认 roots；CLI 此时读取仓库默认政策。执行前核对批准的政策路径，执行后将 `dry-run` 的 `config`/`config_sha256` 与 HTTP 的 `policy_config`/`policy_config_sha256` 及候选回执逐项比对；不一致即停止。若环境变量选择其他候选政策，本节示例不适用，须按该候选回执另行核定命令与路径；不能假定 CLI 会继承该环境变量，也不要为套用示例改动环境选择。

```powershell
$python = (Resolve-Path .venv/Scripts/python.exe).Path
& $python -X utf8 ops/unified/default_bundle_cutover.py dry-run
$LASTEXITCODE
# 仅查询已获准运行的服务；不因本例而启动或重启。
$base = 'http://127.0.0.1:8774'
(Invoke-RestMethod "$base/api/unified/metrics").default_bundle
```

`dry-run` 的退出码 0 仅说明该次检查输出完成，还须逐项读回 `activation_flag`、`default_tuple_ok`、`readonly_ready`、`default_active_for_new_conversations` 和 `cutover_marker.ok`。目标为 active 时，后四项都应为 true；缺失或 false 均不得据此继续业务验收。active 配置无效或只读条件不满足时也可能直接抛出异常并非零退出，应保留错误码。HTTP 嵌套状态还应核 `default_activation_root_approved`、`candidate_qualification` 和 `local_default_metric_coverage`：候选 active 不等于最终获批 20/20；`DEFAULT_POLICY_UNAVAILABLE` 是拒绝状态。该 HTTP 状态不校验会话谱系，也不代替真实业务报告。当前 CLI `status` 把路径参数传给零参数 `commerce_default_bundle_policy.status()`，会触发 `TypeError`，本页不使用它；见 [CLI 实现](../../../ops/unified/default_bundle_cutover.py)、[政策状态推导](../../../services/commerce_default_bundle_policy.py) 和 [HTTP 路由](../../../api/unified_router.py)。

历史 revision3 的次序是：非空旧 alias 开局、服务停写盘点、候选授权激活、业务请求、停止并以相同 roots 重启、读回 pin 与新旧会话、知识请求、`recover` 回 inactive。历史 root 最终激活另由签收登记和 final grant 支持；这些记录不构成 C16 的重启或改写授权。启动后的任务恢复标记与 CLI `recover` 改政策是两件事。

未来恢复/切回须使用 C09/C16 对同一候选冻结并批准的执行入口、授权文件和 SHA256。先停发新任务，核 `active_business=0` 和进程身份，再按批准范围停服并确认端口释放；只读检查可在运行时查询，`inventory` 写谱系且明确拒绝 8774 监听。`recover`、`activate` 本身没有服务停写守卫，操作者不得据此推断允许在线改写。现有 active 且状态正常时无需重新激活；`activate` 会拒绝 `ALREADY_ACTIVE`。缺失/漂移状态须进入批准的修复流程，不能盲目串行执行下表。

| 获准操作与精确 CLI 参数 | 前置与读回 |
| --- | --- |
| `recover --reason c16_rehearsal` | 仅在批准回退时改默认政策为 inactive，清除授权字段；不重写已有 pin/alias/历史。核退出码、`recovered` 和 dry-run；已 inactive 时是无改写返回。 |
| `inventory`（可选 `--reinventory`） | 仅在批准的停服盘点/修复中写谱系；重盘点会留档旧 v1，但可重写 v2，须重新冻结其 SHA 及后续授权，不用于绕过当前 active 绑定。 |
| `activate --root-grant <批准文件> --expected-sha256 <批准SHA256>` | 仅用于候选资格；缺省要求 `candidate_execution_grant`，不代表最终批准。须 inactive、组合与私有只读配置就绪、有效 v2 谱系及授权源绑定全部匹配。 |
| `activate --final --root-grant <批准文件> --expected-sha256 <批准SHA256>` | 仅用于另行批准的最终切回，要求 `final_default_adoption`、签收登记与真实文件字节匹配。不可用候选授权替代。 |

表中子命令均由 `.venv/Scripts/python.exe -X utf8 ops/unified/default_bundle_cutover.py` 调用，授权文件须在该仓库受信范围；路径与 SHA 由批准回执提供，不从历史示例套用。每次改写后先 dry-run，再按批准范围启动并查询健康及 HTTP 状态。inactive 只影响未 pin 的后续默认选择，不强制已有会话改回旧组合；按批准样例核新会话、已有 pin 和历史。切回 active 后再核新会话 Doris/KB/评论组合、最终批准字段与两条真实业务报告，重启恢复另核任务状态及历史。若批准版本采用新版切换入口，以该候选回执的命令为准。

统一应用入口故障时，经核实现存 8772 健康，可从浏览器访问旧 `http://127.0.0.1:8772`，并记录该入口进程和旧状态的读回。数仓 DDL/视图或知识库发布的回退须按该发布版本自己的操作记录执行。

## 4 分钟演示脚本与终审证据

| 时间 | 画面与核对内容 |
| --- | --- |
| 0:00–0:40 | 固定的候选提交，打开 `/healthz`、`/unified`，展示嵌套 `default_bundle` 与实际指标覆盖。 |
| 0:40–1:50 | 新建会话输入“2018年6月经营概况：金额、订单数、客单价”。展示时间窗、金额单位、图表、指标口径和对应的可追溯证据。 |
| 1:50–3:00 | 新建会话比较物流超时与准时订单的差评率，请求注明分母和已脱敏的评论证据。核查时间窗、排除行、索引版本和引用关系。 |
| 3:00–4:00 | 展示受控依赖失败及实际错误码、恢复后历史与新任务、回退和切回的读回。脚本和画面只带脱敏内容。 |

页面任务详情可用 `GET /api/unified/ui/task/{task_id}` 查 `result_ref`，报告可用 `GET /api/unified/conversations/{conversation_id}/tasks/{task_id}/artifacts/report.md` 读回。两条演示问题是 C16 待验步骤。发布材料在同一候选记录代码和锁文件、实际模型与网络依赖、Doris/KB/评论组合、批准范围和权限、真实报告与失败证据及回退结论。个人贡献以提交、测试或签收记录对应到具体改动。C09、C12 的同版 48 例、C13 的真实 M7、C14 的性能对照、C15 的真人证据和 C16 的独立复验齐备后进入开发机 V1.0.0 终审。范围见[开发机交付与验收约定](../../../技术文档/CommerceAgent_V1.0.0_开发机交付与验收约定_2026-12-14.md)和[原技术方案 §16](../../../技术文档/CommerceAgent_技术方案_V1.0.md#16-实施里程碑与验收)。
