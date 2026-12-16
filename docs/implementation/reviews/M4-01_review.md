# M4-01 独立审批报告 v2 — M4-01-review-2

> 判定：**pass**｜review_id=`M4-01-review-2`｜reviewed_at=2026-12-04T10:05:36+08:00
> 被审版本：执行报告 v3｜execution_report.json sha256=`cd5e9a2bfc15eed595028a9b522109d67d249235b4b5879783acdcd977867393`（34040 B）
> execution_report.md sha256=`679523f30157584c0cc820c164208cb4e17f57d8095b49a9e0972707c888a843`（4953 B）｜与 root 交付值一致：True
> 取代：M4-01-review-1（判定对象 = 执行报告 v2，sha b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a）

## 判定含义（范围限定，不得外推）

pass = M4-01 当前版本（执行报告 v3）在其阶段范围内通过：首轮 NB-01…NB-07 七项非阻断项经本轮独立复核均已闭合（出版链无自指、计数单一来源、Temp 工具覆盖、F3 仅按保留证据、术语分层精确、注册表精度 + 离线回归、二进制 grep 降级为诊断）；本轮对变更源码做了必要回归，未知对象零用户代码调用的安全性质仍成立，独立精确值扫描 0 命中，保护基线 64/64 零漂移。本 pass 仅覆盖 v3 这一版本，不自动适用于后续任何源码/报告变更；不表示 500—1000 业务索引、完整 Recall、G4 已完成，也不表示 metadata_condition 或 reranker 可用。安全闭环经复核成立 → 建议 root 解除 runtime/M4_security_hold.json 并决定是否放行 M4-02（解除与推进属 root 动作，审批不代为执行、不自解 hold、不自开后续）。剩余非阻断项：NB-09（pre 扫描未覆盖 OUT/superseded/** 与 publication_scan.json 自身，已由审批者扫描独立闭合）、NB-10（源码 docstring 措辞）、NB-11（MD review_response 单元格截断）、NB-12（输出侧 denylist 过度匹配致聚合产物有损）、NB-13（selftest fixture 空目录）；NB-08 为保留的固有限制。

| 范围 | 状态 |
|---|---|
| 已验证 | 能力核验与可行路线已验证（首轮独立实证并本轮核 SHA 未变：LLM 连通探针、RAGFlow API 与 document_ids doc 级硬过滤、bge-m3 向量 1024 维与中→葡跨语言向量命中、ID↔source review_key 全链对账、metadata_condition 不可用的根因定位、reranker 未配置的如实分列；本轮新增：出版链无自指、注册表精度、v3 源码安全性质回归） |
| 未实施/未声称 | 500—1000 条业务评论索引；完整 Recall 评测；G4 门禁；chunk 级 meta_fields（服务端拒绝）；rerank 成功路径；完整 NL 金标评测；v3 变更源码的穷尽审计 |

## 审批者身份与独立性

| 项 | 值 |
|---|---|
| 角色 | 独立原生 DSH 审批者（只审不执行；未参与 M4-01 执行或 turn2/turn3 整改） |
| dispatch 收据 | `docs/implementation/runtime/M4-01_flash_review_dispatch.json` |
| job_id / session_id | `hub-26-mx8bf4o2` / `session-c11e778a-7360-4dee-ad03-55bf44e84d3e` |
| tier / model / provider | flash / MiniMax-M3.1-Flash / yijing |
| 身份说明 | 身份沿用 root 实存收据，不新建 job：dispatch 收据 M4-01_flash_review_dispatch.json（id=hub-26-mx8bf4o2 / session-c11e778a-7360-4dee-ad03-55bf44e84d3e / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing）；首轮 completion 收据 M4-01_review_completion.json 记同一 id/session，status=done、endedAt=2026-12-04T01:50:02.894Z。本轮为同一原生 flash 会话对 M4-01 v3 的续审（root 指示续审、不虚构新 job）。收据状态字段差异（dispatch 仍为 running、completion 已 done）属 root 侧记账，身份字段完全一致，不据此另立身份。 |
| 执行者 spawn 收据 | `docs/implementation/runtime/M4-01_pro_dispatch.json` |
| 执行者 job/session | `hub-25-mx8a2531` / `session-c84bced9-ff45-408c-9e1b-6e0cfebc419c` |
| 执行者 tier/model/provider | pro / glm-5.3-flash / yijing |
| 执行者身份说明 | 该 job/session 仅代表 turn1 最初 spawn；turn2/turn3 为同一会话延续（执行者已 closed turn3），不冒称新 spawn job。 |
| 独立性 | 不同会话、不同 session_id；未编写/修复被审代码；未重跑 LLM、未建库/上传；未改执行物/代码/数据/服务/权限/KB/global；未派任务。 |

## 前轮不可变归档

| 项 | 路径 | sha256 | 字节 |
|---|---|---|---|
| 前轮 JSON | `docs\implementation\reviews\history\M4-01_review_1.json` | `3a9d6383d7165eca976d2af5bfb039e238e4c59d6f3f57a181af3c407834e347` | 47608 |
| 前轮 MD | `docs\implementation\reviews\history\M4-01_review_1.md` | `76c9bec9282213580e00a0efe52359b215e286daf1db1442d8c6fe56e5c51f25` | 42782 |

字节不变归档：True（前轮 JSON sha 3a9d6383d7165eca976d2af5bfb039e238e4c59d6f3f57a181af3c407834e347、MD sha 76c9bec9282213580e00a0efe52359b215e286daf1db1442d8c6fe56e5c51f25）

## 退修历史（保留，含旧失败）

| 回合 | 时间 | 主体 | 事件 | 判定 |
|---|---|---|---|---|
| 1 | 2026-12-04T09:00:52+08:00 | root 派发的执行者（pro） | M4-01 首轮派发（spawn 身份 hub-25-mx8a2531 / session-c84bced9-ff45-408c-9e1b-6e0cfebc419c / tier=pro / model=glm-5.3-flash / provider=yijing）。 | (未审批) |
| 2 | 2026-12-04T09:27:30+08:00 | root（安全审查） | 因 generic SDK __dict__/repr 序列化 + regex-only mask 施加 runtime/M4_security_hold.json（pauseproducer；要求 whitelist 修复 + 私有精确凭据扫描 + 独立 flash 复审后方可进 phase02）。hold 明记『实际泄漏当时未核实』。 | (hold，非审批) |
| 3 | 2026-12-04T09:32:57+08:00 | 执行者（同一会话 turn2 延续，未新建 job） | 定点整改：_sanitize 改为未知对象固定占位（禁 __dict__/repr/str）+ 敏感键整键删除 + SDK 字段逐字段提取；新增 secret 注册表与离线 selftest；run1 产物标 superseded；重跑受影响探针至 run2。 | (待审批) |
| 4 | 2026-12-04T09:49:21+08:00 | 独立审批者（flash，hub-26-mx8bf4o2 / session-c11e778a-…） | 对 M4-01 v2（execution_report.json sha b2f90673…）独立审批：安全闭环复算 + 独立精确凭据扫描（21 目标）+ 保护基线 64 项复算 + 能力最小独立实测（LLM / retrieval / 向量维度 / metadata_condition / reranker / ID↔source）。 | pass |
| 5 | 2026-12-04T10:05:36+08:00 | 独立审批者（同会话续审，hub-26-mx8bf4o2 / session-c11e778a-…；root 指示续审、不新建 job） | 对 M4-01 v3（execution_report.json sha cd5e9a2b…）做 NB01-07 定点收口的增量复审：出版链无自指核验、计数单一来源、Temp 工具覆盖、F3 仅按保留证据、术语分层、注册表精度 + 隔离重跑安全自测、v3 源码未知对象安全性质回归、28 目标独立精确值扫描、未变证据核 SHA 复用、报告 MD↔JSON 逐项一致、旧失败历史保留。 | pass |

- 回合 1 附注：产出 v1 报告与 steps/p0_env|p1_llm|p2_inventory|p3_create|p4_filter.json。
- 回合 2 附注：本轮审批已独立核实：结构泄漏真实存在，但真实凭据值未外泄。
- 回合 3 附注：整改后产物成为 current；run1 保留为失败历史。
- 回合 4 附注：判定范围限定为『能力核验与可行路线已验证』；NB-01…NB-07 open、NB-08 accepted-boundary。产物已归档为 reviews/history/M4-01_review_1.json|.md（字节不变）。
- 回合 5 附注：仅写 reviews/M4-01_review.json|.md（当前轮）与 reviews/history/M4-01_review_1.json|.md（前轮字节不变归档）；未修改任何执行物/代码/数据/服务/权限/KB/global；未派任务；未自解 hold。

## 首轮非阻断项收口矩阵

| 项 | 状态 |
|---|---|
| NB-01 | {'status': 'closed-in-review-2'} |
| NB-02 | {'status': 'closed-in-review-2'} |
| NB-03 | {'status': 'closed-in-review-2'} |
| NB-04 | {'status': 'closed-in-review-2'} |
| NB-05 | {'status': 'closed-in-review-2'} |
| NB-06 | {'status': 'closed-in-review-2'} |
| NB-07 | {'status': 'closed-in-review-2'} |
| NB-08 | {'status': 'accepted-boundary'} |

## 本轮检查明细

共 17 项；其中 blocking 项 0 项。

### R2-C01 [pass] 同会话续审（无新 job）；前轮 review 产物未被改动并字节不变归档

- 分组：身份与前轮不可变性
- 期望：续审不虚构新 job；前轮 JSON/MD 保留为不可变历史
- 实测：身份取自 root 实存收据（hub-26-mx8bf4o2 / session-c11e778a-…e84d3e / flash / MiniMax-M3.1-Flash / yijing）；前轮 M4-01_review.json sha 3a9d6383…、M4-01_review.md sha 76c9bec9… 与首轮自写时逐字节一致（复核前后相同）；已按 D06/D07 既有惯例复制为 reviews/history/M4-01_review_1.json|.md，归档件 sha 与前轮原件相同（byte_identical=true）。
- 证据：`docs/implementation/reviews/history/M4-01_review_1.json; docs/implementation/reviews/history/M4-01_review_1.md; Temp/review_m4_01_flash_20261204_r2/r2ijk.json`

### R2-C02 [pass] 两遍式出版链：pre 扫描→报告→post 扫描，无 hash 循环

- 分组：NB-01 出版顺序/无自指
- 期望：post-publication 扫描不得反绑成 hash 循环
- 实测：mtime 顺序实测：security_scan.json 09:57:50.954 → execution_report.json/md 09:57:51.127 → publication_scan.json 09:57:51.396。报告内嵌 pre 扫描真实 sha（1cb3727f…，与文件实算一致）、files_scanned=20、findings_count=0 均与 security_scan.json 内容逐项相等；报告只含 publication_scan.json 的路径（JSON 转义形态），不含其 sha（964ec9fb…）；publication_scan.json 内含报告 json/md 两文件真实 sha（cd5e9a2b… / 679523f3…），不含自身 sha；security_scan.json 不含报告 sha。hash 循环 = false。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2defg.json (R2_E); Temp/review_m4_01_flash_20261204_r2/r2fix.json (E_fix)`

### R2-C03 [pass] 报告内 count 与扫描文件内容一致（无手写常量）

- 分组：NB-02 计数单一来源
- 期望：files_scanned / findings_count 与权威件一致
- 实测：报告 security_remediation.precise_credential_scan.result_file = {sha256:1cb3727f…（= 文件实算）, files_scanned:20（= 文件值）, findings_count:0（= 文件值）, scanned_at 与文件一致}；artifacts_current.security_scan_embedded 同样三项相等。MD 侧 'files_scanned=20'、'findings=0' 与 JSON 一致，且 MD 已无 v2 陈旧的 '18 文件'。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/security_scan.json`

### R2-C04 [pass] pre 扫描目标集含全部自有 Temp 工具（含 v3 生成器与扫描脚本自身）

- 分组：NB-03 Temp 工具覆盖
- 期望：扫描须覆盖 producer 本轮新增 Temp 工具
- 实测：security_scan.json.target_files 逐项核对：TEMP 侧 6 件全在列（m4_01_gen_report.py、m4_01_gen_report_v2.py、m4_01_gen_report_v3.py、m4_01_security_scan.py、m4_tables.sql、m4_tenant_llm.sql），另含 M4-01 运行产物 12 件 + 源码 2 件 = 20，与 files_scanned=20 相符；脚本 phase_targets('pre') 用 TEMP.glob('m4_01_*.py') + glob('m4_*.sql')，不再是手写清单。
- 证据：`docs/implementation/M4-01/security_scan.json; C:/Users/Administrator/AppData/Local/Temp/m4_01_security_scan.py`

### R2-C05 [pass] F3 仅按保留证据 p1_llm 计；不重跑 LLM、不补跑

- 分组：NB-04 请求计数
- 期望：请求计数只按保留 p1_llm 证据；不得重跑 LLM 或 RAG create/upload 补次数
- 实测：v3 报告 findings.F3 改为 retained_evidence_attempt{count:1, evidence_file=steps/p1_llm.json sha 2a0d56f8…}，并把早期 max_tokens=100 截断那次列为 unretained_dev_history（明确不计入 attempts、不补跑）；p1_llm.json 本轮 sha 未变（与首轮一致），其 request_count=1 / http_status=200 / finish_reason=stop / intent_match=true / total_tokens=250 可复核。本轮审批亦未调用模型、未建库/上传。
- 证据：`docs/implementation/M4-01/steps/p1_llm.json; docs/implementation/M4-01/execution_report.json (findings.F3)`

### R2-C06 [pass] 区分 JSON 类型约束 / string 键约束 / 敏感键 denylist / 未知对象占位 与 调用方显式字段提取

- 分组：NB-05 术语
- 期望：不得冒称序列化层通用完整字段 allowlist
- 实测：v3 报告 sanitize_layer_exact_statement 改为：『_sanitize = JSON 类型约束（已知 primitives 放行，str 经注册精确值+补防线 mask）+ dict 仅接受 string 键 + 敏感键名黑名单整键删除 + 未知对象固定占位（禁 __dict__/vars/repr/str，零用户代码调用）；非序列化层全面正向字段白名单——正向提取由调用方逐字段显式实现』，并逐个标注调用方白名单位点 5 处（p2 盘点字段 / p3 文档·chunk 字段 / p4 doc-meta 已知键 getattr / _chunks_brief 检索字段）。实测：_sanitize 内无任何正向键 allowlist 构造（无 ALLOW/allowed_keys 类 token），与该表述相符；术语已与实现对齐。
- 证据：`docs/implementation/M4-01/execution_report.json (security_remediation.sanitize_layer_exact_statement); scripts/smoke/m4_capability_probe.py:70-88`

### R2-C07 [pass] 非凭据限定词排除生效；凭据词位仍注册

- 分组：NB-06 注册表精度
- 期望：RERANK_TOKEN_LIMIT_MODE 等 token 限额配置排除；假 API_KEY/PASSWORD/ACCESS_TOKEN 仍注册并可脱敏
- 实测：代码实测 is_secret_named_key = SECRET_NAMED_KEY_RE 命中 且 非 NON_CREDENTIAL_KEY_RE(limit|mode|timeout|budget|count|max_tokens|interval)：含 API_KEY/PASSWORD/ACCESS_TOKEN/SERVICE_TOKEN/PRIVATE_KEY/DB_CREDENTIAL/TOKEN 等 12 项全部 True；DB_HOST/DB_PORT/DB_USER/OPENAI_BASE_URL/RAGFLOW_API_URL/MYSQL_DATABASE/DORIS_PROJECT/RERANK_TOKEN_LIMIT_MODE/MAX_TOKENS/LLM_TIMEOUT/RETRY_COUNT/BUDGET_LIMIT/INTERVAL_SECONDS 等 13 项全部 False。真实 3 源独立复算注册键 = 17 项，与 security_scan.json / publication_scan.json 的 registered_count=17 及 registered_categories 名单完全一致，RERANK_TOKEN_LIMIT_MODE 已不在其中。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2abc.json (R2_C); docs/implementation/M4-01/security_scan.json`

### R2-C08 [pass] 新增第 8 项离线回归成立（隔离重跑，canonical 未被覆写）

- 分组：NB-06 离线回归
- 期望：假 API_KEY/PASSWORD/ACCESS_TOKEN 仍注册且可脱敏；重跑该安全测试不落盘到冻结件
- 实测：以隔离方式重跑生产者自测（monkeypatch _write_step 将输出重定向至 Temp/review_m4_01_flash_20261204_r2/selftest_rerun_isolated.json，fixture 临时目录亦收进隔离区）：stage_selftest 返回 exit=0，all_pass=True，8/8 项通过（含 nb06_registry_precision_noncredential_excluded：注册 ACCESS_TOKEN/FAKE_API_KEY/FAKE_PASSWORD/SERVICE_TOKEN，排除 DB_HOST/DB_PORT/DB_USER/MAX_TOKENS/OPENAI_BASE_URL/RERANK_TOKEN_LIMIT_MODE）；重跑结果与 canonical steps/selftest.json 忽略时间戳后逐字段相等；canonical 文件 sha 在重跑前后均为 afc08ad3…（未被覆写）。fixture 全为假值，未使用任何真实 secret。
- 证据：`Temp/review_m4_01_flash_20261204_r2/selftest_rerun_isolated.json; Temp/review_m4_01_flash_20261204_r2/r2abc.json (R2_A)`

### R2-C09 [pass] 二进制 grep 降级为诊断；权威版本证据由 VERSION/RepoDigest 承担

- 分组：NB-07 能力证据口径
- 期望：不得由不同 grep 计数判核心能力成功
- 实测：v3 报告 F4 新增 authoritative_version_evidence=「容器 VERSION 文件 cat 实测 + docker image inspect RepoDigest + live API 行为」，binary_grep_diagnostic_only 标注『诊断性观察，非能力权威』并逐条给出命令原文与 counting_semantics=grep -c 匹配行计数，同时并列记录审批者口径 9/23/36；已删除无意义的跨参数总数断言。本轮只读复验：容器 VERSION=v1.0.0-484-g70ed4c95d（与报告一致）、image RepoDigest=infiniflow/ragflow@sha256:7b19d2fa…（与报告一致）。核心能力结论仍以首轮实证（doc 级硬过滤正反探针、中→葡向量命中、向量 len=1024）为据，其证据文件 p4_filter_run2.json sha 未变。
- 证据：`docs/implementation/M4-01/execution_report.json (findings.F4); Temp/review_m4_01_flash_20261204_r2/r2fix.json (readonly_version_facts)`

### R2-C10 [pass] 凭据扫描固有限制原样保留、未宣称消除

- 分组：NB-08 边界
- 期望：保留 NB-08 作为 accepted-boundary
- 实测：v3 报告 review_response.nb08_boundary_kept=『固有限制保留（accepted-boundary），不宣称消除』，boundaries_not_executed 亦列『NB-08 固有限制保留不宣称消除』；security_scan.json 与 publication_scan.json 的 scope_and_limits 均保留『不代表全系统/历史会话/DSH 私有 analysis/认证日志；不覆盖未来新凭据版本』。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/security_scan.json`

### R2-C11 [pass] v3 源码变更后『未知对象零用户代码调用』安全性质仍成立

- 分组：源码变更必要回归
- 期望：本轮源码仅涉凭据键分类/扫描出版规范，但未知对象不执行用户代码的性质须回归
- 实测：对当前 v3 代码独立 raising-spy 回归（__slots__ + __getattr__ 捕获含 __dict__ 的任意属性访问 + __repr__/__str__/__reduce__/__iter__/__len__/__bool__/__eq__/__hash__/__contains__/__format__ 全部抛错记录）：_sanitize(未知对象) → 固定占位 '«omitted-nonprimitive:Spy»'，调用日志为空；dict 嵌套未知对象同样 0 调用。敏感键 denylist：顶层 api_key/Authorization/password/secret/token/cookie/authorization/credential/private_key 全删、嵌套 password/credential/session 全删；必需字段 model/chunk_id/dim/nested.model 保留；非字符串键（int/None）丢弃；已注册精确值被 mask 为 ***MASKED***；源码无 vars( 调用，'__dict__' 仅出现在 L75/L524 注释。_sanitize 实现与 v2 逐行同构（未知对象分支未变）。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2abc.json (R2_B); scripts/smoke/m4_capability_probe.py:70-88`

### R2-C12 [pass] 审批者独立扫描覆盖 producer 本轮新增 Temp 工具与全部归档件 → 0 命中

- 分组：独立精确值扫描
- 期望：独立精确值扫描须含 producer 本轮新增 Temp 工具；只给文件/类别/count
- 实测：独立实现（不复用生产者脚本）：从 3 个私有配置源按当前 is_secret_named_key 规则读入 17 个真实值（值零打印），对 28 个目标做 raw/json_escaped/url_quoted/base64 + basic64(user:pass) 精确匹配 → findings=0。目标集 = M4-01 全部 json/md 18 件（含 superseded/execution_report.v2_superseded.json|.md 与 steps/superseded/*）、源码 2 件、producer Temp 工具 6 件（含本轮新增 m4_01_gen_report_v3.py 与 m4_01_security_scan.py）、前轮 review 产物 2 件。额外把现被规则排除的 RERANK_TOKEN_LIMIT_MODE 的值也单独做了同口径扫描（源位于 ragflow docker .env，长 36）→ 0 命中。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2defg.json (R2_D); Temp/review_m4_01_flash_20261204_r2/r2ijk.json (J)`

### R2-C13 [pass] 复用证据逐项核 SHA；保护基线 64/64 零漂移

- 分组：未变证据复用
- 期望：未变证据核 SHA 后复用；不得把前轮 pass 自动套到变更源码
- 实测：9 项复用件 sha 与首轮实测逐字节相同：p0_env d39f8fcb…、p1_llm 2a0d56f8…、p2_inventory e390b390…、p3_create 66a725b2…、p4_filter_run2 6d930ead…、probe_manifest a9436e75…、protection_verification 2df5ea3f…、steps/superseded/p4_filter_run1 57e37b74…、selftest_v1_pre_nb06 a4f99ae3…。保护基线 runtime/M4_pre_dispatch_protected_hashes.json 64 项本轮独立全量复算：mismatch=0、missing=0（被审两文件不在受保护集内）。变更源码部分已按 R2-C07/C08/C11 独立回归，未沿用前轮结论。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2defg.json (R2_G)`

### R2-C14 [pass] probe_results.json 确为聚合重生成，未重算探针

- 分组：聚合产物核验
- 期望：不得重跑探针；聚合变化须可核
- 实测：probe_results.json（17127 B）内嵌 6 段与磁盘 step 逐字段比对：p2_inventory / p3_create / p4_filter / selftest 四段完全相同（0 差异）→ 探针结果未重算，仅内嵌新版 selftest；p0_env 与 p1_llm 两段各差 1/10 个字段，全部为『磁盘 step 有、聚合产物无』，差异根因经定位为 _sanitize 输出侧敏感键 denylist 过度匹配（键名含 api_key / token 被整键删除），非重算或数据变更；canonical step 文件未损，报告 F3 的 usage_total_tokens=250 仍由 p1_llm.json 直接背书（见 NB-12）。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2diff2.py; Temp/review_m4_01_flash_20261204_r2/r2ijk.json (I)`

### R2-C15 [pass] v3 报告 JSON/MD 逐项一致（版本/链/计数/结论/边界）

- 分组：报告 MD↔JSON 一致
- 期望：当前报告 JSON/MD version/render/hash 必须逐项一致
- 实测：MD 标题『M4-01 执行报告 v3』与 JSON report_version=3 一致；MD『出版扫描链（无自指）』三步与 JSON publication_scan_chain（step1 pre / step2 报告内嵌 / step3 post）对应；review_response 8 行（01_PUBLICATION_ORDER…08_BOUNDARY_KEPT）在 MD 均有对应行且单元格内容为 JSON 值前缀（逐条前缀比对通过）；能力行 F1/F3/F5/F6/F7 与 JSON findings 一致（保留证据尝试=1、1024、not_executed、metadata_condition inconclusive）；边界行『未自解 M4_security_hold / 未开始 M4-02+ / 未重建 dataset·doc·chunk / 未重跑 LLM』与 JSON boundaries_not_executed 一致；MD 无 v2 陈旧数字（无 '18 文件'、无 '3ada3f4c'）。MD 侧 review_response 的 nb01/nb05/nb06 单元格被渲染截断至 161 字符前缀（见 NB-11，JSON 为完整权威）。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2defg.json (R2_F); Temp/review_m4_01_flash_20261204_r2/r2fix.json (F_fix)`

### R2-C16 [pass] v1/v2 报告与 selftest v1 已归档 superseded，历史保留未删

- 分组：旧失败历史
- 期望：旧失败/整改前历史须保留
- 实测：superseded/execution_report.v2_superseded.json sha b2f90673…（= 首轮所审版本）、.md sha 894655a8…；steps/superseded/selftest_v1_pre_nb06.json sha a4f99ae3…；steps/superseded/superseded_index.json sha 501f77f3…（1518 B，本轮更新）三者均在磁盘。v3 报告 superseded_reports 如实记录 v1 报告字节级原件已不存在（turn2 原地覆盖）、不作不实重建。
- 证据：`docs/implementation/M4-01/steps/superseded/superseded_index.json; docs/implementation/M4-01/execution_report.json (security_remediation.superseded_reports)`

### R2-C17 [pass] 安全闭环经复核成立；hold 解除与 02 推进由 root 决定

- 分组：边界与放行
- 期望：审批不解除 hold、不自开后续
- 实测：runtime/M4_security_hold.json 仍在原状（sha 514520e8…，record_type='root safety hold, not independent approval'），v3 报告 review_status 明记『不自解 M4_security_hold、不放行 M4-02』；本轮未解除、未启动 M4-02+。
- 证据：`docs/implementation/runtime/M4_security_hold.json`

## 阻断项（blocking_findings）

**无。** 本判定不以代理自述为依据；所有结论均由本人独立复算或最小必要实测得出，且未把前轮 pass 自动套用到本轮变更源码。

## 非阻断项（non_blocking_findings）

### NB-01 [low-non_blocking(原)] 执行报告内嵌 security_scan.json 的 SHA256 陈旧

- 状态：closed-in-review-2
- 详情：v2 报告内嵌 3ada3f4c… 而权威件实为 6e930f9c…（因报告生成后再跑覆盖扫描形成循环绑定）。
- 收口：v3 改为两遍式无自指链：pre 固定集扫描 → security_scan.json 固定（1cb3727f…）→ 报告 v3 内嵌其真实 sha/count → post 独立扫最终报告 → publication_scan.json（内含报告两文件真实 sha cd5e9a2b…/679523f3…，其自身 sha 不反写报告）。
- 本轮独立复核：报告内嵌 sha 与文件实算一致；报告不含 post-scan 的 sha（964ec9fb…）；post-scan 含报告两文件真实 sha；pre-scan 不含报告 sha；hash_cycle_present=false；mtime 顺序 pre 09:57:50.954 < report 09:57:51.127 < post 09:57:51.396。
- 残留：无。

### NB-02 [low-non_blocking(原)] files_scanned 报告 18 / 权威件 19 不一致

- 状态：closed-in-review-2
- 详情：v2 报告手写常量与权威扫描件不一致。
- 收口：v3 报告的 files_scanned/findings_count 直接取自 security_scan.json（单一来源）：报告值 20/0 与文件值逐项相等。
- 本轮独立复核：报告 result_file {sha256, files_scanned:20, findings_count:0} 与 security_scan.json 文件内容、实算 sha 三者一致；MD 侧显示 files_scanned=20 / findings=0，且已无 '18 文件'。
- 残留：无。

### NB-03 [low-non_blocking(原)] 生产者凭据扫描目标集遗漏 2 件自有 Temp 工具

- 状态：closed-in-review-2
- 详情：v2 扫描 TARGETS 手写清单，漏 m4_01_gen_report_v2.py 与扫描脚本自身。
- 收口：v3 脚本改用 TEMP.glob('m4_01_*.py') + glob('m4_*.sql')；security_scan.json 目标集含 6 件自有 Temp 工具（含本轮新增 m4_01_gen_report_v3.py 与 m4_01_security_scan.py 自身）。
- 本轮独立复核：目标清单逐项核对在列；审批者另做 28 目标独立扫描（含全部 6 件 Temp 工具、归档件、publication_scan.json、前轮 review 产物）→ 0 命中。
- 残留：pre 固定集仍未覆盖 OUT/superseded/** 与 publication_scan.json 自身 → 见 NB-09（非阻断，已由审批者扫描独立闭合）。

### NB-04 [low-non_blocking(原)] F3 attempts=2 无保留证据可核

- 状态：closed-in-review-2
- 详情：v2 报告称 attempts=2，而所引 p1_llm.json 实为 request_count=1。
- 收口：v3 报告 F3 改为 retained_evidence_attempt{count:1, evidence_file=steps/p1_llm.json sha 2a0d56f8…}，早期截断那次列为 unretained_dev_history 并明确不计入 attempts、不补跑、不虚构。
- 本轮独立复核：p1_llm.json 本轮 sha 与首轮一致（2a0d56f8…），其 request_count=1/http 200/finish_reason=stop/intent_match=true 可复核；审批者未调用模型、未建库上传，符合『不重跑补次数』。
- 残留：无。

### NB-05 [low-non_blocking(原)] 『字段白名单』术语与实现不完全对应

- 状态：closed-in-review-2
- 详情：v2 把 _sanitize 表述为『字段白名单』，实为敏感键名黑名单。
- 收口：v3 新增 sanitize_layer_exact_statement：明确区分『JSON 类型约束 + string 键限定 + 敏感键名黑名单整键删除 + 未知对象固定占位』与『调用方逐字段显式提取』，并逐个标注 5 处调用方白名单位点；未宣称序列化层通用完整字段 allowlist。
- 本轮独立复核：源码复核 _sanitize 内无正向键 allowlist 构造（无 ALLOW/allowed_keys 类 token），与新表述一致；输出侧 denylist 行为另见 NB-12。
- 残留：代码 docstring 仍写『严格白名单序列化』（注释层）→ 见 NB-10（提示性）。

### NB-06 [low-non_blocking(原)] 秘密命名键注册表把 RERANK_TOKEN_LIMIT_MODE 误判为凭据

- 状态：closed-in-review-2
- 详情：配置模式量被登记为 secret，可能误掩码。
- 收口：新增 NON_CREDENTIAL_KEY_RE（limit|mode|timeout|budget|count|max_tokens|interval）；is_secret_named_key = 凭据词位命中且无限定词；selftest 新增第 8 项离线回归。
- 本轮独立复核：12 项凭据词位全部 True、13 项非凭据全部 False；真实 3 源独立复算注册 17 项与生产者 registered_count/categories 完全一致且不含 RERANK_TOKEN_LIMIT_MODE；隔离重跑生产者自测 exit=0、8/8 pass、canonical steps/selftest.json sha 前后不变（afc08ad3…），重跑结果与 canonical 忽略时间戳逐字段相等；被排除键的值仍由审批者单独扫描，0 命中。
- 残留：无。

### NB-07 [informational(原)] 服务端二进制 grep 计数口径与执行者不同

- 状态：closed-in-review-2
- 详情：v2 记 8/23/23，审批者口径 9/23/36。
- 收口：v3 将 grep 明确降级为 binary_grep_diagnostic_only（诊断性观察，非能力权威），逐条给出命令原文与 counting_semantics，并并列记录两个口径；删除无意义的跨参数总数断言；权威版本证据改由容器 VERSION 文件 + image RepoDigest + live API 行为承担。
- 本轮独立复核：只读复验：容器 VERSION=v1.0.0-484-g70ed4c95d 与报告一致；image RepoDigest=infiniflow/ragflow@sha256:7b19d2fa… 与报告一致。核心能力结论不以 grep 计数为据。
- 残留：两个 grep 口径的差异成因未追查（仅记录，不影响结论）。

### NB-08 [informational] 凭据扫描的固有限制

- 状态：accepted-boundary
- 详情：仅覆盖 3 个私有配置源当前值与本阶段自有产物；不代表全系统/历史会话/DSH 私有 analysis/认证日志；不覆盖未来新凭据版本。
- 须修：无需修复，作为边界保留（v3 报告如实保留，未宣称消除）。
- 证据：`docs/implementation/M4-01/security_scan.json; docs/implementation/M4-01/publication_scan.json`

### NB-09 [low-non_blocking] pre 扫描固定集未覆盖 OUT/superseded/** 与 publication_scan.json 自身

- 状态：open
- 详情：扫描脚本 phase_targets('pre') 对 OUT 顶层用显式文件名清单、对 steps 用 glob，未覆盖 OUT/superseded/**；v2 归档（superseded/execution_report.v2_superseded.json|.md）于 09:57:24 完成，早于 pre 扫描 09:57:50.954 → 扫描时已存在却未纳入；publication_scan.json 为 post 阶段产物，也未被任何阶段扫描。
- 对结论影响：实际风险为零：审批者 28 目标独立扫描已覆盖两件 v2 归档与 publication_scan.json → 0 命中；两件归档件 sha 与首轮所审 v2 版本逐字节相同（b2f90673…/894655a8…），首轮已扫。
- 须修：下轮把 OUT/superseded/** 纳入 pre 目标集，并让 post 阶段自扫 publication_scan.json（或在其写盘后再跑一次覆盖）。
- 证据：`docs/implementation/M4-01/security_scan.json; C:/Users/Administrator/AppData/Local/Temp/m4_01_security_scan.py; Temp/review_m4_01_flash_20261204_r2/r2defg.json`

### NB-10 [informational] 源码 docstring 仍用『严格白名单序列化』措辞

- 状态：open
- 详情：scripts/smoke/m4_capability_probe.py L71 docstring 仍写『严格白名单序列化…dict 仅接受已知 string 键』，与 v3 报告已精确化的分层表述（JSON 类型约束 / string 键限定 / 敏感键 denylist / 调用方显式提取）不完全对应，易被后续读者再次误读为序列化层正向 allowlist。
- 对结论影响：仅注释层；安全实现未放宽，行为零变化。
- 须修：下轮把 docstring 改为与报告同措辞（类型约束 + denylist + 未知对象占位；正向提取在调用方）。
- 证据：`scripts/smoke/m4_capability_probe.py:70-88`

### NB-11 [informational] 报告 MD 的 review_response 单元格被截断

- 状态：open
- 详情：MD 的 01_PUBLICATION_ORDER / 05_TERMINOLOGY / 06_REGISTRY_PRECISION 三行单元格被机械渲染截断至 161 字符前缀（以省略号可见），而 JSON 对应值为 245 / 169 / 232 字符全量。
- 对结论影响：前缀逐条比对一致，无矛盾；但 MD 作为人读面无法看到完整收口说明。
- 须修：下轮 MD 渲染放宽截断长度或对超长单元格改为『详见 JSON 字段』并完整展开。
- 证据：`docs/implementation/M4-01/execution_report.md; docs/implementation/M4-01/execution_report.json (review_response)`

### NB-12 [low-non_blocking] 输出侧敏感键 denylist 过度匹配，使聚合产物相对 canonical step 有损

- 状态：open
- 详情：is_sensitive_key 的 SENSITIVE_KEY_RE 含裸 token 与 api[_-]?key 子串 → probe_results.json 聚合相对磁盘 step 丢失：p0_env.llm_config.openai_api_key_present（布尔存在性标志，1 项）与 p1_llm.usage 全部 token 计数字段（prompt/completion/total tokens 与 *_details，两处 usage 共 10 项）。
- 对结论影响：方向为过度删除（偏安全），无泄漏；canonical step 文件未损，报告 F3 的 usage_total_tokens=250 仍由 steps/p1_llm.json 直接背书。
- 须修：下轮把输出侧 denylist 与注册侧规则解耦（denylist 用精确词边界 token/secret/api_key 而非裸 token 子串），或对 usage.* / *_present 类键显式豁免。
- 证据：`Temp/review_m4_01_flash_20261204_r2/r2diff2.py; services/m4_llm_client.py (SENSITIVE_KEY_RE)`

### NB-13 [informational] selftest fixture 遗留空目录

- 状态：open
- 详情：stage_selftest 用 tempfile.mkdtemp 建假 env fixture，仅 unlink 文件未删目录 → TEMP 下遗留 m4_selftest_env_dl8mdlk9 / m4_selftest_env_i1y5pnum 两个 0 字节日录（mtime 09:57:45.657 / 09:57:24.704，兼作自测确实跑过两次的时间旁证）。
- 对结论影响：纯卫生项，无安全或证据影响。
- 须修：下轮在 fixture 结束时 shutil.rmtree 一并清理。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/m4_selftest_env_dl8mdlk9`

## 实际请求计数（复核口径）

| 项 | 值 |
|---|---|
| 审批者自跑 llm_chat_completions | 0 |
| 审批者自跑 ragflow_post_retrieval | 0 |
| 审批者自跑 ragflow_get_datasets | 0 |
| 审批者自跑 ragflow_create_upload | 0 |
| 审批者自跑 docker_exec_readonly | 2 |
| 审批者自跑 docker_image_inspect_readonly | 1 |
| 审批者自跑 producer_selftest_rerun_isolated | 1 |
| 审批者自跑 python_analysis_scripts | 8 |
| 审批者自跑 writes_to_repo | 2 |
| 审批者自跑 writes_to_repo_detail | reviews/M4-01_review.json + reviews/M4-01_review.md（另加前轮归档 2 件） |
| 审批者自跑 note | 本轮零 LLM 调用、零检索调用、零建库/上传；docker 仅 cat VERSION 与 image inspect（只读） |
| producer_turn3_new_runs | 7 |
| producer_turn3_reused_stages | 2 |
| producer_llm_request_count_this_round | 0 |
| producer_llm_retained_evidence_request_count | 1 |
| executor_history | turn1 spawn hub-25-mx8a2531 → turn2 整改 → turn3 NB 收口（同一会话延续，无新 spawn 收据） |

## 指纹（当前机器实算 SHA256，唯一权威）

| 路径 | sha256 |
|---|---|
| `docs/implementation/M4-01/execution_report.json` | `cd5e9a2bfc15eed595028a9b522109d67d249235b4b5879783acdcd977867393` |
| `docs/implementation/M4-01/execution_report.md` | `679523f30157584c0cc820c164208cb4e17f57d8095b49a9e0972707c888a843` |
| `docs/implementation/M4-01/security_scan.json` | `1cb3727f509349b08a7ecf58eb6ace2f39d0188afc07ad360f017db76b305016` |
| `docs/implementation/M4-01/publication_scan.json` | `964ec9fb6031920f6f1e18e61a25b142158192698319af0b7e4591ce905b0085` |
| `docs/implementation/M4-01/probe_results.json` | `936696d900ba99cdb12a93fdc6cdc5831b035d495703e6a8f5e816f92874f473` |
| `docs/implementation/M4-01/probe_manifest.json` | `a9436e75e7fc73b155c76a22bf0e6e34dad9df6267099854593e6961c072f282` |
| `docs/implementation/M4-01/protection_verification.json` | `2df5ea3fe874875a9faabdded638a074653dca03e424b9f8545375d766556df6` |
| `docs/implementation/M4-01/steps/p0_env.json` | `d39f8fcbacea69d8a8ed3e35462b37f7b84b9afd7f6d3f06d39604beb8a8a21a` |
| `docs/implementation/M4-01/steps/p1_llm.json` | `2a0d56f8c5cfcff8c3c7f48bd94bd6115968631cc6de809177a498112b66aacd` |
| `docs/implementation/M4-01/steps/p2_inventory.json` | `e390b3907e5cd7f5df37acdfc5c3cc530fd3b85d14e72ded84eddf3442cc3861` |
| `docs/implementation/M4-01/steps/p3_create.json` | `66a725b252dd5c060c8685c3c061636b1a4407679a77fc06153b73d36baf154a` |
| `docs/implementation/M4-01/steps/p4_filter_run2.json` | `6d930eadb3c8965f671bab1394a70612d94dd9c6b3bc2dbed844a82c622c1720` |
| `docs/implementation/M4-01/steps/selftest.json` | `afc08ad352479525efdd7c59d083679b54eb0055e6b108993f563174326031be` |
| `docs/implementation/M4-01/steps/superseded/p4_filter_run1_pre_security_fix.json` | `57e37b749a31295281781d03df5b08472aff98d93d172917c95572735c606e31` |
| `docs/implementation/M4-01/steps/superseded/selftest_v1_pre_nb06.json` | `a4f99ae3ec04f3b1e8e3d7f28c9bcb2bab860e9d4cc99b470358d992d3df4a44` |
| `docs/implementation/M4-01/steps/superseded/superseded_index.json` | `501f77f3b1f7ca4cf9fd724f0c1389e224ccbdbf3750644502b8eb59ed54985b` |
| `docs/implementation/M4-01/superseded/execution_report.v2_superseded.json` | `b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a` |
| `docs/implementation/M4-01/superseded/execution_report.v2_superseded.md` | `894655a8f7bd338ac41464788dc4ca87f0b22e424270f482f4620cc53f1b505d` |
| `services/m4_llm_client.py` | `f259eb13335950bb291758a257d65ed312abdd8d092d4e414d006eabf14e4b51` |
| `scripts/smoke/m4_capability_probe.py` | `8921b6fc1f138720cabc97c61316bf0ae4e4f520ac956181a3ef6280dec68f8a` |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| `docs/implementation/runtime/M4_security_hold.json` | `514520e87e6407b961836a7688dbcca84c03bf91f91ab2710cf1ab9a92f59e77` |
| `docs/implementation/runtime/M4-01_llm_readonly_audit.json` | `563a7dee0bc7aaef48772541bdd1748c29e12805bf21e1bbe70f21b713fada9d` |
| `docs/implementation/runtime/M4-01_pro_dispatch.json` | `920cb205f4aaac8b926ebd19e0d674c7d057c80803c377af751e9cfa0d4a5cd4` |
| `docs/implementation/runtime/M4-01_pro_completion.json` | `4b6b3e304f457b3d35fe60b1ebdff7a2bc4f954a018d548232405a62660fb838` |
| `docs/implementation/runtime/M4-01_flash_review_dispatch.json` | `884f21007a188d61f2bec8501ea8cdabe42c9aaf3460057ab83b0f971cf18022` |
| `docs/implementation/runtime/M4-01_review_completion.json` | `8c149d93e59c883f3f09c6ba9432265dc9a40509dab203e854ba3366a9bcde37` |
| `docs/implementation/reviews/history/M4-01_review_1.json` | `3a9d6383d7165eca976d2af5bfb039e238e4c59d6f3f57a181af3c407834e347` |
| `docs/implementation/reviews/history/M4-01_review_1.md` | `76c9bec9282213580e00a0efe52359b215e286daf1db1442d8c6fe56e5c51f25` |

> 以当前机器实算 SHA256 为唯一权威；顶层绑定当前执行报告 execution_report.json（cd5e9a2b…）与 execution_report.md（679523f3…），以及实际 source（services/m4_llm_client.py、scripts/smoke/m4_capability_probe.py）与实际 evidence（M4-01/** 全部 json/md 含 superseded 与 steps/superseded、runtime/M4_pre_dispatch_protected_hashes.json、runtime/M4_security_hold.json、runtime/M4-01_llm_readonly_audit.json、两份 dispatch/completion 收据、runtime/M4-01_review_completion.json）与前轮 review 归档。刻意不把可变 leader/ledger（runtime/leader_continuation.json、runtime/m4_status.json、runtime/sequential_status.json、runtime/D07_coordinator_memory_sync.json）作为执行物指纹——它们随协调过程变动，非本阶段静态产物；审查来源改绑静态审查来源与实际机器产物。凭据类信息不出指纹：所有与凭据有关的计数只给文件/类别/数量，绝不给值、片段、hash 或前缀。

## 未核 / 不在范围（不得当作通过）

- 本判定仅覆盖 M4-01 v3 当前版本（execution_report.json sha256=cd5e9a2bfc15eed595028a9b522109d67d249235b4b5879783acdcd977867393，execution_report.md sha256=679523f30157584c0cc820c164208cb4e17f57d8095b49a9e0972707c888a843）；该版本再次变更后本 pass 不自动沿用。
- 本轮未重跑 LLM、未重跑任何模型/检索探针、未建库、未上传、未改 canonical 执行物；F3 与能力结论仅复用首轮已实证并本轮核 SHA 未变的证据（p1_llm / p4_filter_run2 / probe_manifest / p2_inventory / p3_create）。
- v3 的两处变更源码（services/m4_llm_client.py、scripts/smoke/m4_capability_probe.py）已就凭据键分类与扫描出版规范做定向回归（R2-C07/C08/C11/C12），但未做穷尽的代码级审计；不把定向回归表述为全面审计。
- metadata_condition 仍为 inconclusive：首轮三组条件均 0 命中且 doc 级 meta 已落库（服务侧行为未变更，证据文件未变）；本 build 仍不能用于 review 级硬过滤。
- reranker 仍为未配置/未执行（optional），未取得任何 rerank 成功证据。
- 500—1000 条业务评论索引、完整 Recall 评测、G4 门禁：仍未实施，本判定不得被解读为 M4 业务检索阶段完成。
- 服务端二进制 grep 计数仍仅为诊断性观察（两口径 8/23/23 与 9/23/36 未追查差异成因）；权威版本证据仅到容器 VERSION + image RepoDigest + live API 行为。
- 凭据扫描固有限制（NB-08）保留：仅覆盖 3 个私有配置源当前值与本阶段自有产物；未读取任何 DSH 私有 agent analysis、认证日志转储或历史会话。
- probe KB（dataset a284fa558ffa4c198d244a57cd4af1f4，2 doc/3 chunk）按 manifest keep_rule 原样保留，未删除；清理须 root 批准。
- security hold 的解除与 M4-02 推进属 root 决定；审批不代为执行、不自开后续。

## 本审批的核验物与边界

- 隔离核验目录：`E:\python\code\MultiAgent\Temp\review_m4_01_flash_20261204_r2`
- 说明：隔离临时目录（与 docs/implementation/M4-01 完全分离）；本轮仅写 reviews/M4-01_review.json|.md 与前轮归档 reviews/history/M4-01_review_1.json|.md，未改动任何执行物/代码/数据/服务/权限/KB/global，未派任务。 核验物清单为定稿时刻快照；其后仅新增定稿脚本 finalize_review2.py、MD 渲染脚本 render_md2.py 与收尾自检脚本/输出 final_selfcheck.py / final_selfcheck.json（均不改变任何结论、指纹绑定或执行物）。

| 核验脚本/明细 | sha256 |
|---|---|
| `_reg_cache.json` | `0b220142648352f0c9df5b97de7b78505ca7fad8cc56e71804a8822d1bb74994` |
| `_reg_keys.txt` | `bb90499d977150e6ee9972bf1fa7a1e24f5cbb3a7e4690d5565e8b336bc19c4b` |
| `finalize_review2.py` | `b28005e7ff63578134e67e0b464d32533ffdf7c7c32ee68da4bf15bf9129e344` |
| `gen_review2.py` | `e0f9c6b4caeb7e705d9a20cf4e59f670c16e33a413797ff232973e871f3f99f2` |
| `h1.py` | `441bbcae9fc8883897fee7a3f0a693d3a0492b1e21bad4bfc9f212340d3ba8b0` |
| `h2.py` | `20f975e8245001255495189cc897152285a04f070ee1d7cfaefd8854303511d2` |
| `h3.py` | `62b38fb7880f2420cffa3987c9cef6e058c5b8327bc9cc4b99ddef9da1ddd8c2` |
| `h3b.py` | `f1ca3e063beec9eb9d99c752dbba665051df3d155214fd76a5b95092d9d70d47` |
| `h4.py` | `611f5f1bacf575ec84164becdaee0ad48630bc29fadb9748c3cfc72445e0d593` |
| `h5.py` | `48e2bceee33377c9c4c07d1f5b57c052833002b18cb2b201d8c8e528d122c686` |
| `r2_abc.json` | `34eb09f0021f09c7174e971fbe38d0f9f7e27c4e743384d29f988fa51ff88ff7` |
| `r2_defg.json` | `a413b7a9abe2471ba89f13b497f86d014fa4991fc76e4988bf32c53999d563e0` |
| `r2_fix.json` | `2683fd5c1b1d8e0a3ec6cbc181c54ad594a5258beada5c2d9385db11273d076b` |
| `r2_ijk.json` | `4c0a4707b97155845ba6b84c202940b4e30b43bb3c536040ddc8b001eab4844e` |
| `r2abc.py` | `85172218ee05cb7962ccb6ee4180dc382be2bec439ee01a4a12056e5c5b3b36f` |
| `r2defg.py` | `05a59f7a32777d465912fe290bc03aa92978eb6a52b8e3aab8b90fe750efa29c` |
| `r2diff.py` | `92e416666ff4a01c49ca1467c8068f39943a90f4c0d78a001d012178f7550e18` |
| `r2diff2.py` | `17ca0813577509386c97ac59794306d20cc7fadff8e48be4dba7530c08b84c61` |
| `r2fix.py` | `1dee1b14fe0472b9d0d58d6d0a68e2c3702b6f54d5d9d2e636e501fa13477dd3` |
| `r2ijk.py` | `a4151dcdca0d9e91d4fac8d69a8f8c1ac96c5fa21c839607943776253fb2fae2` |
| `render_md2.py` | `480f1b59f9b9b3110332409b9e8b537beaa4ab9edd4c9dd8f8c4742383e1a810` |
| `review2_state.json` | `69ef615fb0ecec0de26ff2509dcf32485356013b75ffa437b8f51b13d1c39b9f` |
| `selftest_rerun_isolated.json` | `682c4eb8150a38e791a300db9e3c2f1911872430e2e5f4c73eb0c510e835f6a1` |

- 只审不执行：未编写/修复被审代码，未跑 LLM/检索探针，未做 create/upload 等写操作，未改执行物/代码/数据/服务/权限/KB/global，未派任务。
- 前轮产物不可变：M4-01-review-1 的 JSON/MD 字节不变归档至 reviews/history/，本轮未改写其内容。
- 隔离输出：重跑生产者安全自测时把输出重定向至隔离 Temp，canonical steps/selftest.json 指纹前后不变（afc08ad3…）。
- 未自解 security hold、未放行 M4-02：均属 root 决定；审批只给判定与证据。
- 凭据零输出：独立扫描只输出文件/类别/计数；未打印任何 secret 值、片段、hash 或前缀；未读取 DSH 私有 agent analysis。
- 版本绑定：本判定只对 v3（cd5e9a2b…）有效，后续任何变更需重新独立复审，不得沿用。

---

本文件由 `docs/implementation/reviews/M4-01_review.json` 机械渲染，两者内容一一对应（同一数据源生成）；JSON 为机器可读唯一权威。
审批者不构成执行者、不解除 security hold、不启动后续阶段；后续由 root 依本判定决定。
