# M4-01 独立审批报告 v1 — M4-01-review-1

> 判定：**pass**｜review_id=`M4-01-review-1`｜reviewed_at=2026-12-04T09:49:21+08:00
> 被审版本：execution_report.json sha256=`b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a`（25220 B，report_version=2）
> root 交付 SHA256 一致：True｜机器实算为准，当前机器记录唯一权威

## 判定含义（范围限定，不得外推）

pass = 仅表示：M4-01 当前版本在本阶段范围内「能力核验与可行路线已验证」，且 root 安全 hold 所指序列化泄漏闭环经独立复核成立（旧通道结构性泄漏真实存在但真实凭据值未外泄；当前序列化层未知对象零用户代码调用）。本 pass 不表示：500—1000 业务索引、完整 Recall 评测、G4 门禁已完成；也不表示 metadata_condition 或 reranker 可用。安全闭环成立 → 建议 root 解除 runtime/M4_security_hold.json 并放行下一阶段（解除动作属 root，审批不代为执行、不自解）。NB-01…NB-07 属账面/术语类非阻断项，须在下一版报告修订（建议 M4-02 开工前）。

| 范围 | 状态 |
|---|---|
| 已验证 | 能力核验与可行路线已验证（LLM 连通探针、RAGFlow API 与 document_ids doc 级硬过滤、bge-m3 向量 1024 维与中→葡跨语言向量命中、ID↔source review_key 全链对账、metadata_condition 不可用的根因定位、reranker 未配置的如实分列） |
| 未实施/未声称 | 500—1000 条业务评论索引；完整 Recall 评测；G4 门禁；chunk 级 meta_fields（服务端拒绝）；rerank 成功路径；完整 NL 金标评测 |

## 审批者身份与独立性

| 项 | 值 |
|---|---|
| 角色 | 独立原生 DSH 审批者（只审不执行；未参与 M4-01 执行或 turn2 安全整改） |
| dispatch 收据 | `docs/implementation/runtime/M4-01_flash_review_dispatch.json` |
| job_id | `hub-26-mx8bf4o2` |
| session_id | `session-c11e778a-7360-4dee-ad03-55bf44e84d3e` |
| tier / model / provider | flash / MiniMax-M3.1-Flash / yijing |
| 身份说明 | 身份取自 root 实存 dispatch 收据 M4-01_flash_review_dispatch.json（status=running）。与执行者会话不同（执行者 session-c84bced9-ff45-408c-9e1b-6e0cfebc419c），源码作者未自审。收据字段为 root 保存的实际值，非推测。 |
| 执行者 spawn 收据 | `docs/implementation/runtime/M4-01_pro_dispatch.json` |
| 执行者 job/session | `hub-25-mx8a2531` / `session-c84bced9-ff45-408c-9e1b-6e0cfebc419c` |
| 执行者 tier/model/provider | pro / glm-5.3-flash / yijing |
| 执行者身份说明 | 该 job/session 仅代表 turn1 最初 spawn 身份；turn2 安全整改为同一会话延续，root 未另发 spawn 收据，审批不冒称新 job。 |
| 独立性 | 不同会话、不同 session_id；未编写/修复被审代码，未执行 create/upload，未改执行物/代码/数据/服务/权限/KB/global，未派任何任务。 |

## 退修历史（保留，含旧失败）

| 回合 | 时间 | 主体 | 事件 | 判定 |
|---|---|---|---|---|
| 1 | 2026-12-04T09:00:52+08:00 | root 派发的执行者（pro） | M4-01 首轮派发（spawn 身份 hub-25-mx8a2531 / session-c84bced9-ff45-408c-9e1b-6e0cfebc419c / tier=pro / model=glm-5.3-flash / provider=yijing）。 | (未审批) |
| 2 | 2026-12-04T09:27:30+08:00 | root（安全审查） | root 因 generic SDK __dict__/repr 序列化 + regex-only mask 施加 runtime/M4_security_hold.json（pauseproducer；要求 whitelist 修复 + 私有精确凭据扫描 + 独立 flash 复审后方可进 phase02）。hold 明记『实际泄漏当时未核实』。 | (hold，非审批) |
| 3 | 2026-12-04T09:32:57+08:00 | 执行者（同一会话 turn2 延续，未新建 job） | 定点整改：_sanitize 改为未知对象固定占位（禁 __dict__/repr/str）+ 敏感键整键删除 + SDK 字段逐字段提取；新增 secret 注册表与离线 selftest；run1 产物标 superseded；重跑受影响探针至 run2。 | (待审批) |
| 4 | 2026-12-04T09:49:21+08:00 | root 派发的独立审批者（flash；hub-26-mx8bf4o2 / session-c11e778a-7360-4dee-ad03-55bf44e84d3e / tier=flash / model=MiniMax-M3.1-Flash / provider=yijing） | 对 M4-01 当前版本（execution_report.json sha b2f90673…）做独立审批：安全整改闭环复算 + 独立精确凭据扫描 + 保护基线 64 项复算 + 能力最小独立实测（LLM / retrieval / 向量维度 / metadata_condition / reranker / ID↔source）。 | pass |

- 回合 1 附注：执行者产出 v1 报告与 steps/p0_env|p1_llm|p2_inventory|p3_create|p4_filter.json。
- 回合 2 附注：审批本次已独立核实：结构泄漏真实存在（R2-C01），但真实凭据值未外泄（R2-C02）。hold 依据成立且已闭合。
- 回合 3 附注：整改后产物成为 current；run1 保留为失败历史。
- 回合 4 附注：仅写 docs/implementation/reviews/M4-01_review.json|.md；未修改任何执行物/代码/数据/服务/权限/KB/global；未派任务；未自解 hold。

## 检查明细

共 33 项；blocking 项 0 项。

### R1-C01 [pass] 审批者身份取自 root 实存 dispatch 收据（不猜）

- 分组：身份与独立性
- 期望：job/session/tier/model/provider 必须来自 root 保存的实际收据，缺失时不得推测
- 实测：读取 docs/implementation/runtime/M4-01_flash_review_dispatch.json → id=hub-26-mx8bf4o2, sessionId=session-c11e778a-7360-4dee-ad03-55bf44e84d3e, tier=flash, model=MiniMax-M3.1-Flash, provider=yijing, status=running, startedAt=2026-12-04T01:38:58.275Z
- 证据：`docs/implementation/runtime/M4-01_flash_review_dispatch.json`

### R1-C02 [pass] 执行者身份 = 最初 spawn 收据；turn2 为同会话延续

- 分组：身份与独立性
- 期望：不冒称新 spawn job；后续回合按同会话延续记录
- 实测：M4-01_pro_dispatch.json → hub-25-mx8a2531 / session-c84bced9-ff45-408c-9e1b-6e0cfebc419c / tier=pro / model=glm-5.3-flash / provider=yijing；M4-01_pro_completion.json status=done；执行报告 executor.identity_note 亦记 'not_provided'，未虚构标识
- 证据：`docs/implementation/runtime/M4-01_pro_dispatch.json; docs/implementation/runtime/M4-01_pro_completion.json`

### R1-C03 [pass] 只审不执行；隔离输出；未触碰冻结产物

- 分组：身份与独立性
- 期望：仅写 reviews 两文件；探针输出隔离；不修改执行物/代码/数据/服务/权限/KB/global；不派任务
- 实测：所有探针脚本与明细落在 Temp/review_m4_01_flash_20261204/（与 M4-01 产物目录完全分离）；docs/implementation/M4-01/ 目录条目复核后与审批前逐字节一致（execution_report.json 仍为 b2f90673…）；未运行任何 create/upload；未派任务
- 证据：`Temp/review_m4_01_flash_20261204/partF_integrity.json`

### R2-C01 [pass] 旧泄漏通道结构性存在（root hold 依据成立）

- 分组：安全整改（root hold 范围）
- 期望：核实 root hold 所指 'generic SDK __dict__/repr 序列化' 是否真实存在于整改前产物
- 实测：独立读取 steps/superseded/p4_filter_run1_pre_security_fix.json → T4_metadata_condition.doc1_meta_fields_after_update 内含 {'rag': {'user_key': '***MASKED***', 'api_url': 'http://127.0.0.1/api/v1', 'authorization_header': {'Authorization': 'Bearer ***MASKED***'}}} —— 证明旧序列化确实把 SDK Base 对象的 __dict__ 展开到 .rag（RAGFlow 客户端，含 user_key 与 Authorization 头）。SDK 源码佐证：ragflow_sdk/modules/base.py 的 Base.__init__ 设 self.rag=rag，to_json() 仅排除 'rag' 键而 __dict__ 递归展开不排除。root 的 hold 判断成立，非臆测。
- 证据：`docs/implementation/M4-01/steps/superseded/p4_filter_run1_pre_security_fix.json; .venv/Lib/site-packages/ragflow_sdk/modules/base.py`

### R2-C02 [pass] 整改前产物未泄漏真实凭据值（独立精确扫描）

- 分组：安全整改（root hold 范围）
- 期望：不得把代理自述当结论；须在内存加载真实已知值做自有产物精确扫描，只给文件/类别/count
- 实测：本人独立实现扫描（不复用生产者脚本）：从 3 个私有配置源（repo .env / deploy/doris/.env.local / ragflow docker .env）按秘密命名键读入 18 个真实值（值零打印），对 21 个目标（M4-01 全部 json+md 含 superseded、两脚本、生产者 Temp 工具 6 件含其自身遗漏的 m4_01_gen_report_v2.py 与 m4_01_security_scan.py）× 形态 raw/json_escaped/url_quoted/base64/base64(user:pass) 精确匹配 → findings=0。含整改前 run1 的 2 处 ***MASKED***（仅掩码占位，无实际值）。旧通道被旧 regex 掩码拦截，值未外泄；仅字段结构外泄。
- 证据：`Temp/review_m4_01_flash_20261204/partA_security.json`

### R2-C03 [pass] 当前 _sanitize 对未知对象零用户代码调用（独立 raising-spy 复算）

- 分组：安全整改（root hold 范围）
- 期望：证明 repr/__str__ 不被调用、__dict__/vars 不被展开；未知对象固定占位
- 实测：独立 Spy 类（__slots__，__getattr__ 捕获含 __dict__ 的任意属性访问，__repr__/__str__/__reduce__/__iter__/__len__/__bool__/__eq__/__hash__ 全部抛错并记录）：顶层 _sanitize(spy) → '«omitted-nonprimitive:Spy»'，调用日志=[] ；dict 嵌套同样 0 调用。源码级复核：文件内 '__dict__' 仅出现在 L75 注释与 L524 注释，无 vars( 调用；未知对象分支仅取 type(obj).__name__。
- 证据：`Temp/review_m4_01_flash_20261204/partA_security.json (A1/A2/A6)`

### R2-C04 [pass] 敏感键整键删除 / 非字符串键丢弃 / 必需字段保留

- 分组：安全整改（root hold 范围）
- 期望：敏感键不公开、必需 ID/模型/维度字段不被误删
- 实测：独立断言：顶层 api_key/Authorization/password/secret/token/cookie 全删；嵌套 password/credential 全删；model='glm-5.3-flash'、chunk_id、dim=1024、nested.model 保留；非字符串键（int 123 / None）整键丢弃。全部通过。
- 证据：`Temp/review_m4_01_flash_20261204/partA_security.json (A3)`

### R2-C05 [pass] 秘密命名键注册表覆盖范围（HOST/PORT/USER/URL 不入表）

- 分组：安全整改（root hold 范围）
- 期望：执行报告称 HOST/PORT/USER/DB/URL 不入注册表，须实测
- 实测：独立实测 llmc.SECRET_NAMED_KEY_RE：OPENAI_API_KEY/RAGFLOW_API_KEY/*_PASSWORD/TAVILY_API_KEY/PRIVATE_KEY/SERVICE_TOKEN/AWS_SECRET_ACCESS_KEY/DB_CREDENTIAL 全部命中；DORIS_HOST/MYSQL_PORT/DORIS_APP_USER/OPENAI_BASE_URL/RAGFLOW_API_URL/MYSQL_DATABASE/DORIS_PROJECT 全部不命中。与报告声明一致。另：len>=6 过滤仅排除 5 个空值/≤5 字符键（DORIS_ROOT_PASSWORD、GAUSSDB_PASSWORD、GAUSSDB_METADATA_PASSWORD 空值；ADMIN_DEFAULT_PASSWORD、DISABLE_PASSWORD_LOGIN 长 5），未漏掉任何真实密钥。
- 证据：`Temp/review_m4_01_flash_20261204/partA_security.json (A5); Temp/review_m4_01_flash_20261204/envlen.py`

### R2-C06 [pass] 已注册精确值 mask 主防线生效

- 分组：安全整改（root hold 范围）
- 期望：注册值即使落在白名单字段内也被替换
- 实测：注册假值后 mask_secrets 替换为 ***MASKED***；_sanitize 对字符串亦走 mask（注册值未出现在输出）。通过。
- 证据：`Temp/review_m4_01_flash_20261204/partA_security.json (A7/A8)`

### R2-C07 [pass] 离线假 canary selftest 成立（不重跑以免覆写冻结件）

- 分组：安全整改（root hold 范围）
- 期望：离线回归用假 canary；不引入真实 secret；不覆写已冻结产物
- 实测：未执行 --stage selftest（该命令会覆写 steps/selftest.json 冻结件）。改为独立复算其断言逻辑：selftest.json 记录 7/7 pass（unknown_object_placeholder_no_repr_str、sensitive_keys_removed_required_fields_kept、basic_auth_backstop、cookie_backstop、registered_exact_value_masked、argv_contains_no_registered_credential(count=0)、existing_public_artifacts_credential_count(count=0)）；本人以等价独立断言重放并全部通过（R2-C03/C04/C06）；fixture_rule 为假 canary，无真实 secret 入 fixture。
- 证据：`docs/implementation/M4-01/steps/selftest.json; Temp/review_m4_01_flash_20261204/partA_security.json`

### R2-C08 [pass] 当前产物中无 SDK 客户端/凭据结构残留

- 分组：安全整改（root hold 范围）
- 期望：current 产物不得含 rag/user_key/authorization_header 结构
- 实测：全量标记扫描：'user_key'/'authorization_header'/"rag" 仅出现在 superseded run1；current 产物（execution_report.json/md、probe_results.json、probe_manifest.json、steps/*）零命中；'api_url' 仅 p2_inventory.json 与 probe_results.json 各 1 次（http://127.0.0.1/api/v1，非秘密）。
- 证据：`Temp/review_m4_01_flash_20261204/markscan.py`

### R2-C09 [pass] 执行者未自解 security hold

- 分组：安全整改（root hold 范围）
- 期望：hold 只能由 root 解除
- 实测：docs/implementation/runtime/M4_security_hold.json 仍在原状（record_type='root safety hold, not independent approval'，action 含 'independentflashbeforephase02'），文件 sha 514520e8…；执行报告 boundaries 明确 '未自解 M4_security_hold'。符合。
- 证据：`docs/implementation/runtime/M4_security_hold.json`

### R2-C10 [pass] 整改前 run1 已 supersede 且旧失败历史保留

- 分组：安全整改（root hold 范围）
- 期望：旧失败/整改前日志明确标 superseded，不作为 current 证据，但不得删除
- 实测：steps/superseded/p4_filter_run1_pre_security_fix.json（sha 57e37b74…）与 steps/superseded/superseded_index.json（sha 818d1771…）均在；index 记 from=steps/p4_filter.json、reason=旧序列化器通道、rule=不作为 current；current 目录中无 p4_filter.json。历史保留完好。
- 证据：`docs/implementation/M4-01/steps/superseded/superseded_index.json`

### R3-C01 [pass] M4_pre_dispatch_protected_hashes.json 64 项全量独立复算

- 分组：保护基线
- 期望：保护基线零漂移
- 实测：独立逐项复算 files(9)+D06_fingerprints(28)+D07_fingerprints(27)=64 项：mismatch=0、missing=0。与执行报告 protection_verification.json（total=64/mismatch=0/missing=0/all_ok=true）一致。
- 证据：`Temp/review_m4_01_flash_20261204/partF_integrity.json`

### R3-C02 [pass] 原 D01-D07 文件/账户/KB 未被改（只读盘点交叉核对）

- 分组：保护基线
- 期望：旧 KB、既有数据集、原 D01-D07 产物不得被本阶段改动
- 实测：只读 GET /api/v1/datasets：共 4 个数据集，与 p2_inventory 一致；旧「电商」库 doc_count=13、chunk_count=217068 未变；probe 库 m4_01_capability_probe_20261204 名称计数=1（未重复创建）、2 doc/3 chunk；其下 document 明细仍为 doc1(2 chunk)/doc2(1 chunk)。全程只读，未 create/upload。
- 证据：`Temp/review_m4_01_flash_20261204/partE_recompute.json`

### R4-C01 [pass] LLM 连通：attempts / HTTP response / success 三者拆分

- 分组：能力（独立最小实测）
- 期望：模型连接必须拆 attempts/HTTPresponse/success；当前小意图匹配不代表全 NL 金标
- 实测：本人独立发 1 次最小请求（POST {base}/chat/completions，httpx trust_env=False，payload 仅 model/temperature/max_tokens/messages）：attempts=1、http_responses=1、http_status=200、success=1（响应体可解析为含目标键的 JSON 对象，finish_reason=stop，model_returned=glm-5.3-flash，usage.total_tokens=93）。结论仅到「连通探针」，非完整 NL 评测；执行报告 F3/能力矩阵 亦如实标注 verified(连通探针)/非完整 NL 评测。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_llm)`

### R4-C02 [pass] D07 calls=0 是成功计数而非未尝试（冻结件实测）

- 分组：能力（独立最小实测）
- 期望：不得把 calls=0 读作未调用
- 实测：只读 docs/implementation/D07/nl_intent_eval.json：model_configured=true、calls=0、status='failed'、accuracy=null、error='URLError; raw suppressed' —— 存在真实尝试且因传输层失败，成功计数为 0。与执行报告 F3 及 root 首阶段审计 runtime/M4-01_llm_readonly_audit.json 的 calls_caveat 一致。
- 证据：`docs/implementation/D07/nl_intent_eval.json; docs/implementation/runtime/M4-01_llm_readonly_audit.json`

### R4-C03 [pass] F1 传输层根因三路径复现（注册表系统代理）

- 分组：能力（独立最小实测）
- 期望：端点/模型/认证未被证伪；根因定位可复现
- 实测：本人独立三路径（无凭据 GET /models）：TCP 直连 OK；urllib 默认路径 → URLError: SSL UNEXPECTED_EOF_WHILE_READING；urllib 强制直连 → HTTP Error 401 Unauthorized（端点可达且要求认证）；urllib.getproxies() → http/https/ftp = http://127.0.0.1:7897（WinINET 注册表代理）。与执行报告 F1 逐项一致。
- 证据：`Temp/review_m4_01_flash_20261204/partE_recompute.json (F1)`

### R4-C04 [pass] F2 .env 解析坑精确复现（32 行 bare-LF / 13 键；PS 只见 27 行 8 键）

- 分组：能力（独立最小实测）
- 期望：python 视图为准；PS ANSI 审计会漏键
- 实测：字节级实测 .env：1277 B、LF=32、CRLF=0、CR=0（bare-LF ✓）；python 视图 27 非空行 / 13 kv 键，含 OPENAI_BASE_URL、LLM_QWEN_MAX、RAGFLOW_API_URL、TAVILY_API_KEY ✓；本机 PowerShell 5.1.26100 默认 Get-Content（ANSI/CP936）实测 27 行，严格 '^[A-Z_]+=' 提取恰为 8 键（OPENAI_API_KEY,MYSQL_PORT,MYSQL_USER,MYSQL_PASSWORD,MYSQL_DATABASE,MYSQL_CHARSET,MYSQL_TIMEOUT,RAGFLOW_API_KEY），被吞的 5 键均因注释行乱码吞掉换行而使键名损坏。执行报告 F2 数字逐项复现。
- 证据：`Temp/review_m4_01_flash_20261204/partE_recompute.json (F2)`

### R4-C05 [pass] document_ids 文档级硬过滤（最小 HTTP 正反探针）

- 分组：能力（独立最小实测）
- 期望：须以实测最小 HTTP 有效载荷为准，不得以 SDK DTO 推断
- 实测：直接 POST {base}/api/v1/retrieval（SDK 0.26 之外的原始载荷）：基线（document_ids=[]）→ api_code=0、3 chunks，恰为 probe 三块；正探针 document_ids=[doc1] → api_code=0、2 chunks 且全部 document_id=doc1；负探针 document_ids=[doc2] → api_code=0、1 chunk 且 doc1 被排除。判别性证据：doc1 内含两个不同 review_key，正探针仍返回其两块 → 过滤确为 doc 级、非 review_key 级。与执行报告 F7 一致。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_retrieval)`

### R4-C06 [pass] 中→葡跨语言走向量语义路径（非 FTS/BM25）

- 分组：能力（独立最小实测）
- 期望：向量语义与 FTS 必须分列
- 实测：中文查询「商品配送严重延迟，一直没有收到货」命中葡语 chunk：term_similarity=9.220115008754155e-10（≈0）、vector_similarity 最高 0.88383675、命中 review_key A/C/B 三块。term≈0 且 vector>0 ⇒ 向量语义命中；执行报告 cross_language_semantic_vs_fts=verified_vector 且 'FTS/BM25 不得冒称跨语言语义' 的自限成立。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_retrieval.cross_language_vector_path)`

### R4-C07 [pass] 维度三类分列：目录声明 / ES mapping / 实际存储向量长度

- 分组：能力（独立最小实测）
- 期望：三者必须分开陈述，实际向量数组长度须实测
- 实测：ES mapping（ragflow_7c7f2933…）dense_vector 字段 q_1024_vec dims=1024 similarity=cosine；实测 chunk b87e60e5f6130c32 的 _source 向量长度 len=1024（只取 len，未 dump 向量本体）。三类分列与执行报告 F5 一致（目录级声明 bge-m3 1024 非本机证据）。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_vector)`

### R4-C08 [pass] metadata_condition 实测不可用；doc 级 meta 确已落库（保留 inconclusive）

- 分组：能力（独立最小实测）
- 期望：不确定就保留不确定，不得以 embedding+docid 路线冒称其成功
- 实测：本人三组只读探针：metadata_condition(review_key=A)、(review_key=B 负控制)、(probe_role=...) 全部 HTTP 200 / api_code=0 但 n_chunks=0。另独立核实 doc 级 meta 已落库：ES 索引 ragflow_doc_meta_7c7f2933… 恰 2 docs，_id 正是两个 probe doc_id，meta_fields 键集 = {probe_role, review_key, review_keys_doc}，review_key 值分别 = KEY_C/KEY_A。故失败不在写入侧，本 build 的 metadata_condition 不产生可用命中 → 仍为 inconclusive/not functional，不能用于 review 级硬过滤。执行报告的 inconclusive 判定成立（本次进一步给出根因定位）。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_meta); Temp/review_m4_01_flash_20261204/partD_supplement.json`

### R4-C09 [pass] reranker 未配置 / 未执行（如实分列，不编成功）

- 分组：能力（独立最小实测）
- 期望：未配置即如实列 not_executed
- 实测：只读 GET /api/v1/chats：唯一对话「电商助手」rerank_id='' 且 meta_data_filter={}；live 检索带 rerank_id=BAAI/bge-reranker-v2-m3 → api_code=102，消息 'model configuration unavailable: ... has no saved model row or valid composite name'。租户未配置、未执行成功路径；执行报告 F6/capability_matrix 的 not_executed_optional 如实。
- 证据：`Temp/review_m4_01_flash_20261204/partD_supplement.json; Temp/review_m4_01_flash_20261204/partC_capability.json (C_rerank)`

### R4-C10 [pass] ID ↔ source review_key 全链交叉核对

- 分组：能力（独立最小实测）
- 期望：probe ID 必须能对回 source review_key
- 实测：源 CSV sha256 实测 012b61c7593e34f51fa614efdf802b9c7056ce6aae5307ddb93236e7cfc797d7（与 probe_manifest 记录一致，review_key 前缀 012b61c7593e34f5 = 其前 16 位）；按 ordinal 取源行：574→review_id 18abfe82…/order_id 3cde8944…/score 4/'MUITO BOM! CHEGOU DENTRO DO PRAZO.'；1298→9b52da77…/c45bac21…/score 1/'ENTREGA MUITO DEMORADA…'；2236→0e1bd87b…/556689f3…/score 1/'AINDA NAO RECEBI MINHA MAQUINA DE SOLDA'；与 probe_manifest/p3_create 的三条记录逐字段一致，且 data/processed/olist_reviews/review_key_source_map.jsonl 同行一致。检索返回 chunk 的 content 内 review_key/order_id 亦与源行一致。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_idcrosscheck); Temp/review_m4_01_flash_20261204/partD_supplement.json`

### R4-C11 [pass] 服务版本与 SDK 版本；服务端二进制含三个检索参数

- 分组：能力（独立最小实测）
- 期望：以实际服务版本/源码为准，不以 SDK 0.26 DTO 推断
- 实测：docker exec 读容器 VERSION = v1.0.0-484-g70ed4c95d（与执行报告 F4 一致）；本机实装 ragflow-sdk 0.26.0（site-packages 实测），其 retrieve 载荷字段与本轮原始 HTTP 载荷一致；服务端二进制 /ragflow/bin/ragflow_server 实测含 metadata_condition×9、document_ids×23、rerank_id×36（执行报告记 8/23/23，口径不同；'二进制含三个检索参数' 的实质主张成立）。
- 证据：`Temp/review_m4_01_flash_20261204/partC_capability.json (C_version); Temp/review_m4_01_flash_20261204/partD_supplement.json`

### R4-C12 [pass] 未重放 create/upload；未覆写 canonical 输出

- 分组：能力（独立最小实测）
- 期望：审批不得重放写操作或覆写 canonical 产物
- 实测：本轮仅执行只读动作：GET /api/v1/datasets、GET /api/v1/datasets/{id}/documents、GET /api/v1/chats、POST /api/v1/retrieval（检索）、ES _mapping/_search、一次 LLM chat/completions、docker exec cat VERSION。零 create/upload/delete/update；M4-01 目录与 steps/ 下所有文件指纹在审批前后一致。
- 证据：`Temp/review_m4_01_flash_20261204/partF_integrity.json`

### R5-C01 [pass] execution_report.json 指纹绑定 root 交付值

- 分组：报告账面一致性
- 期望：必须绑定当前版本
- 实测：实测 SHA256 = b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a，与 root 交付的当前执行报告 SHA256 逐字符一致（25220 B）。本判定仅绑定此版本。
- 证据：`docs/implementation/M4-01/execution_report.json`

### R5-C02 [pass] JSON↔MD 版本 / 当前 run 标识 / 旧失败历史一致

- 分组：报告账面一致性
- 期望：JSON/MD 版本、当前 run 标识、旧失败历史、实际请求计数逐一一致
- 实测：JSON report_version=2 与 MD 标题「执行报告 v2」一致；当前 run 标识一致（report_version=2 / generated_at 2026-12-04T09:37:00+08:00 / 受影响探针重跑标签 out-tag=_run2 → steps/p4_filter_run2.json / 产物哈希逐项与 artifacts_new_whitelist_safe 相符）；旧失败历史保留（run1 → steps/superseded/ + superseded_index.json，MD『superseded』行与 JSON 一致）。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/execution_report.md`

### R5-C03 [fail] security_scan.json 内嵌哈希与 files_scanned 陈旧

- 分组：报告账面一致性
- 期望：指纹与实际扫描计数须与权威件一致
- 实测：执行报告 security_remediation.precise_credential_scan 内嵌 result_file.sha256=3ada3f4c1e2346ecf04a97afb3696a86e9cd13dfcfd3cb0e9326745935b141a8（1721 B），但磁盘实际 security_scan.json = 6e930f9c8dab82dd65c7bca2052ec8c7701b6beb89c18aed8612aca8f4634fa5（1721 B）→ 哈希不匹配（文件在报告生成后被最终覆盖重跑，mtime 09:37:00.54 > 报告 09:37:00.26，报告已用 hash_note 自述『hash 以文件自身为准』，但同时仍内嵌了具体陈旧哈希，二者自相矛盾）；且报告 files_scanned=18，而权威 security_scan.json 记 19（目标集实测 = 14 个 json/md + 2 脚本 + 3 件 Temp 工具 = 19）。实质结论（findings=0）不受影响，且本人以更广范围独立复扫 0 命中。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/security_scan.json; Temp/review_m4_01_flash_20261204/partA_security.json`

### R5-C04 [fail] F3 的 attempts=2 与所引证据 p1_llm.json 不符

- 分组：报告账面一致性
- 期望：实际请求计数须与绑定证据一致
- 实测：执行报告 F3 记 m4_01_probe attempts=2 / http_200=2 / usable_success=1，但其所引唯一证据 steps/p1_llm.json（sha 2a0d56f8…）记录 request_count=1、attempts 仅 1 条（finish_reason=stop、intent_match=true）。attempts=2 属 turn1 早期（max_tokens=100 被推理耗尽）那次运行的文件已被覆盖，无法从保留证据复核。拆分结构本身正确且本人独立实测（attempts=1 / HTTP 1×200 / success=1）成立。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/steps/p1_llm.json`

### R5-C05 [partial] '_sanitize 字段白名单' 属术语不精确（实为敏感键名黑名单）

- 分组：报告账面一致性
- 期望：不得把 APIkey 正则替代完整字段白名单
- 实测：源码实测：_sanitize 对 dict 实施的是「仅 string 键 + is_sensitive_key 敏感键名黑名单」，无正向键白名单构造（源码无 ALLOW/allowed_keys 之类 token）；所谓『字段白名单』由调用方逐字段 getattr 提取实现（报告 security_remediation.code_fixes 已如实描述为『SDK 所需字段一律逐字段提取』）。旧泄漏通道确已闭合（未知对象→固定占位，0 用户代码调用），且双补防线（注册精确值 + prefix 正则）仍在；残留面为「未来调用方直接传入原始响应 dict 且秘密落在非敏感键名下」的理论路径。
- 证据：`scripts/smoke/m4_capability_probe.py:70-88; Temp/review_m4_01_flash_20261204/partA_security.json (A4)`

### R5-C06 [partial] 秘密命名键注册表存在 1 处误分类

- 分组：报告账面一致性
- 期望：注册表精度
- 实测：RERANK_TOKEN_LIMIT_MODE（值长 36）因键名含 TOKEN 被登记为 secret，属配置模式量而非凭据；对本阶段产物零影响（独立扫描 0 命中，该串未出现在任何被扫产物），但若该串出现在输出会被误掩码。建议后续把 TOKEN 类键按实际语义收窄或人工白名单排除。
- 证据：`Temp/review_m4_01_flash_20261204/envlen.py`

## 阻断项（blocking_findings）

**无。** 本判定不以任何代理自述为依据；所有阻断级结论均由本人独立复算或最小必要实测得出。

## 非阻断项（non_blocking_findings）

### NB-01 [low-non_blocking] 执行报告内嵌 security_scan.json 的 SHA256 陈旧（与权威件不匹配）

- 状态：open
- 详情：execution_report.json → security_remediation.precise_credential_scan.result_file.sha256 = 3ada3f4c…，磁盘实际 = 6e930f9c…（同为 1721 B，mtime 证明报告生成后被最终覆盖重跑）。报告在 artifacts_new_whitelist_safe.security_scan 以 hash_note 声明『hash 以文件自身为准』，却在上一字段内嵌了具体哈希，二者自相矛盾。自动按报告内嵌哈希核对会得到 mismatch，可能被误读为篡改。
- 对结论影响：不影响安全结论：权威件本身 findings=0，且本人以更广范围（21 目标、含生产者遗漏的 2 件 Temp 工具、5 种编码形态 + basic64 user:pass 组合）独立复扫 0 命中。
- 须修：下一版报告（建议 v3，M4-02 开工前）删除该内嵌哈希字段或改为『以文件自身为准』单一表述；或改为两遍式：先跑扫描、再生成报告并在报告中只写扫描文件路径 + 扫描计数。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/security_scan.json`

### NB-02 [low-non_blocking] files_scanned 计数报告 18 / 权威件 19 不一致

- 状态：open
- 详情：执行报告与 MD 均记 18，权威 security_scan.json 记 19；按其自述目标集实测 = 14 个 json/md（M4-01 目录）+ 2 脚本 + 3 件 Temp 工具 = 19。属报告内计数陈旧，不影响 findings=0 的结论。
- 须修：下一版报告让计数直接取自 security_scan.json（单一来源），避免手写常量。
- 证据：`docs/implementation/M4-01/execution_report.json; docs/implementation/M4-01/security_scan.json`

### NB-03 [low-non_blocking] 生产者凭据扫描目标集遗漏 2 件自有 Temp 工具

- 状态：open
- 详情：m4_01_security_scan.py 的 TARGETS 只含 m4_01_gen_report.py / m4_tenant_llm.sql / m4_tables.sql，遗漏当前版本报告生成器 m4_01_gen_report_v2.py 与扫描脚本自身。实测无凭据命中（本人已补扫 21 目标 0 命中），故为覆盖口径缺口而非泄漏。
- 须修：扫描目标改为目录通配（Temp/m4_01_*）以免下次再漏。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/m4_01_security_scan.py; Temp/review_m4_01_flash_20261204/partA_security.json`

### NB-04 [low-non_blocking] F3 attempts=2 无保留证据可核

- 状态：open
- 详情：所引 p1_llm.json 只记录最终一次（request_count=1）。attempts=2 的历史（max_tokens=100 推理耗尽）文件已被覆盖。建议后续把失败尝试也写入步骤产物以便复核。
- 须修：下一版将失败尝试单独落盘（脱敏摘要），并使报告计数直接取自该文件。
- 证据：`docs/implementation/M4-01/steps/p1_llm.json; docs/implementation/M4-01/execution_report.json`

### NB-05 [low-non_blocking] 『字段白名单』术语与实现不完全对应

- 状态：open
- 详情：_sanitize 实为敏感键名黑名单 + 非字符串键丢弃；正向字段白名单由调用方逐字段提取实现。泄漏通道已闭合且双补防线在位，但报告/hold 表述宜按实现改为『调用方逐字段白名单提取 + 序列化层敏感键黑名单 + 未知对象固定占位』。
- 须修：措辞对齐即可；如需更强保证，可在序列化层补正向键白名单。
- 证据：`scripts/smoke/m4_capability_probe.py:70-88`

### NB-06 [informational] 秘密命名键注册表把 RERANK_TOKEN_LIMIT_MODE 误判为凭据

- 状态：open
- 详情：配置模式量被登记为 secret；本阶段产物零影响，仅在未来输出含该串时会被误掩码。
- 须修：收窄 TOKEN 类键的匹配或加入非凭据排除名单。
- 证据：`Temp/review_m4_01_flash_20261204/envlen.py`

### NB-07 [informational] 服务端二进制关键字计数口径与执行者不同

- 状态：open
- 详情：执行报告记 metadata_condition 8 / document_ids 23 / rerank_id 23；本人对 /ragflow/bin/ragflow_server 独立 grep 得 9 / 23 / 36（grep 范围/去重口径不同）。实质主张（三参数确在服务端二进制中）成立。
- 须修：统一 grep 口径并在报告标注命令原文。
- 证据：`Temp/review_m4_01_flash_20261204/partD_supplement.json`

### NB-08 [informational] 凭据扫描的固有限制（双方同）

- 状态：accepted-boundary
- 详情：仅覆盖 3 个私有配置源的当前值与本阶段自有产物；不代表全系统/历史会话/DSH 私有 analysis/认证日志无泄漏；不覆盖未来新产生的凭据版本。
- 须修：无需修复，作为边界保留。
- 证据：`docs/implementation/M4-01/security_scan.json; Temp/review_m4_01_flash_20261204/partA_security.json`

## 实际请求计数（复核口径）

| 项 | 值 |
|---|---|
| 审批者自跑 llm_chat_completions | 1 |
| 审批者自跑 llm_attempts | 1 |
| 审批者自跑 llm_http_200_responses | 1 |
| 审批者自跑 llm_success | 1 |
| 审批者自跑 ragflow_post_retrieval | 7 |
| 审批者自跑 ragflow_get_datasets | 1 |
| 审批者自跑 ragflow_get_dataset_documents | 1 |
| 审批者自跑 ragflow_get_chats | 1 |
| 审批者自跑 es_mapping_get | 2 |
| 审批者自跑 es_search_post | 4 |
| 审批者自跑 docker_exec_readonly | 1 |
| 审批者自跑 writes_performed | 0 |
| 审批者自跑 note | ragflow_post_retrieval 7 = 基线1 + document_ids正1 + 负1 + metadata_condition×3 + rerank_id×1 |
| 执行者 turn2 新跑命令 | 7 |
| 执行者 turn2 复用 stage | 4 |
| 执行者 p1_llm.json 记录 | {"request_count": 1, "attempts": 1, "http_200": 1, "intent_success": 1} |
| 报告 F3 声明 vs 证据 | 报告称 attempts=2/http_200=2；所引 p1_llm.json 实为 request_count=1（见 NB-04） |

## 指纹（当前机器实算 SHA256，唯一权威）

| 路径 | sha256 |
|---|---|
| `docs/implementation/M4-01/execution_report.json` | `b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a` |
| `docs/implementation/M4-01/execution_report.md` | `894655a8f7bd338ac41464788dc4ca87f0b22e424270f482f4620cc53f1b505d` |
| `docs/implementation/M4-01/probe_manifest.json` | `a9436e75e7fc73b155c76a22bf0e6e34dad9df6267099854593e6961c072f282` |
| `docs/implementation/M4-01/probe_results.json` | `e03ada895a1fee37b7a95083dedd50dadddb006040cb04d8bb471a3fd92930cc` |
| `docs/implementation/M4-01/protection_verification.json` | `2df5ea3fe874875a9faabdded638a074653dca03e424b9f8545375d766556df6` |
| `docs/implementation/M4-01/security_scan.json` | `6e930f9c8dab82dd65c7bca2052ec8c7701b6beb89c18aed8612aca8f4634fa5` |
| `docs/implementation/M4-01/steps/p0_env.json` | `d39f8fcbacea69d8a8ed3e35462b37f7b84b9afd7f6d3f06d39604beb8a8a21a` |
| `docs/implementation/M4-01/steps/p1_llm.json` | `2a0d56f8c5cfcff8c3c7f48bd94bd6115968631cc6de809177a498112b66aacd` |
| `docs/implementation/M4-01/steps/p2_inventory.json` | `e390b3907e5cd7f5df37acdfc5c3cc530fd3b85d14e72ded84eddf3442cc3861` |
| `docs/implementation/M4-01/steps/p3_create.json` | `66a725b252dd5c060c8685c3c061636b1a4407679a77fc06153b73d36baf154a` |
| `docs/implementation/M4-01/steps/p4_filter_run2.json` | `6d930eadb3c8965f671bab1394a70612d94dd9c6b3bc2dbed844a82c622c1720` |
| `docs/implementation/M4-01/steps/selftest.json` | `a4f99ae3ec04f3b1e8e3d7f28c9bcb2bab860e9d4cc99b470358d992d3df4a44` |
| `docs/implementation/M4-01/steps/superseded/p4_filter_run1_pre_security_fix.json` | `57e37b749a31295281781d03df5b08472aff98d93d172917c95572735c606e31` |
| `docs/implementation/M4-01/steps/superseded/superseded_index.json` | `818d177141c7a31d0830f90007760f28527137e7aa3854491a2630c99d711af0` |
| `services/m4_llm_client.py` | `c1577e7ca3f6a58774a87394ef81dce0a9711092a0b73e25dbeedc7572c36953` |
| `scripts/smoke/m4_capability_probe.py` | `9faa12ba41b12406a6ee5964043722af6eff2893edac432bf803598ef853373c` |
| `docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json` | `7c08c0fcf16d3964c0af0c5eb0ad1153f77b40b3f8cd64dcfa4b4231fe4f61eb` |
| `docs/implementation/runtime/M4_security_hold.json` | `514520e87e6407b961836a7688dbcca84c03bf91f91ab2710cf1ab9a92f59e77` |
| `docs/implementation/runtime/M4-01_llm_readonly_audit.json` | `563a7dee0bc7aaef48772541bdd1748c29e12805bf21e1bbe70f21b713fada9d` |
| `docs/implementation/runtime/M4-01_pro_dispatch.json` | `920cb205f4aaac8b926ebd19e0d674c7d057c80803c377af751e9cfa0d4a5cd4` |
| `docs/implementation/runtime/M4-01_pro_completion.json` | `4b6b3e304f457b3d35fe60b1ebdff7a2bc4f954a018d548232405a62660fb838` |
| `docs/implementation/runtime/M4-01_flash_review_dispatch.json` | `884f21007a188d61f2bec8501ea8cdabe42c9aaf3460057ab83b0f971cf18022` |

> 以当前机器实算 SHA256 为唯一权威；至少绑定当前 execution_report.json（b2f90673…）。不把可变 leader/ledger（runtime/leader_continuation.json、runtime/m4_status.json、runtime/sequential_status.json、runtime/D07_coordinator_memory_sync.json）作为执行物指纹——它们随协调过程变动，非本阶段静态产物；审查来源改绑静态件 runtime/M4_pre_dispatch_protected_hashes.json、runtime/M4_security_hold.json、runtime/M4-01_llm_readonly_audit.json 与两份 dispatch 收据，以及实际机器产物（M4-01/** 全部 json/md、两份被审代码）。凭据类信息不出指纹：本审批所有与凭据有关的计数只给文件/类别/数量，绝不给值、片段、hash 或前缀。

## 未核 / 不在范围（不得当作通过）

- 本判定仅覆盖 M4-01 当前版本（execution_report.json sha256=b2f906732a5a6b10765ecb9d05368aa3e82c11121ef1de9d110a483abac4e65a）；该文件再次变更后本 pass 不自动沿用。
- 未重放 create/upload/delete/update 任何写操作；因此 P3 创建路径与最小 create payload（{name,parse_type:1,parser_id:'naive',permission:'me',embedding_model}）未由本人独立复测，仅沿用执行报告 F4 与 p3_create.json 的既有实录。
- 未做完整 NL 金标评测：LLM 侧仅 1 次最小连通请求（attempts=1 / HTTP 200×1 / success=1），不构成任何意图识别准确率结论；当前小意图匹配不得被读作全 NL 金标通过。
- metadata_condition 保持 inconclusive：实测三组条件均 0 命中，且本 build 不支持 chunk 级 meta_fields（服务端 ChunkUpdateError 拒绝），故既不能证其可用，也不能证其不可用；只确认『不可用于 review 级硬过滤』。
- reranker 保持未执行/optional：租户未配置（rerank_id 空串、meta_data_filter {}），live 探针被拒（api_code=102），不构成 rerank 成功结论。
- 未做 500—1000 条业务索引、完整 Recall 评测与 G4 门禁：均尚未实施；本判定不得被解读为 M4 业务检索阶段完成。
- 未连接业务 Doris/原 MySQL，未建业务 view/账号/全量索引；未修改任何受保护文件、原 KB 或第三方/provider 配置（64/64 指纹零漂移）。
- 未读取任何 DSH 私有 agent analysis、认证日志转储或会话历史；凭据扫描仅覆盖公开自有产物与 3 个私有配置源的当前值。
- probe KB（dataset a284fa558ffa4c198d244a57cd4af1f4，2 doc/3 chunk）按 manifest keep_rule 原样保留，未删除；清理须 root 批准。
- 服务二进制关键字计数（9/23/36）与执行报告（8/23/23）口径不同（NB-07），本人未追查差异成因，仅记录两个口径的实测值。

## 本审批的核验物与边界

- 隔离核验目录：`E:\python\code\MultiAgent\Temp\review_m4_01_flash_20261204`
- 说明：隔离临时目录（与 docs/implementation/M4-01 完全分离）；本审批仅写 docs/implementation/reviews/M4-01_review.json|.md，未改动任何被审执行物/代码/数据/服务/权限/KB/global，未派任务。

| 核验脚本/明细 | sha256 |
|---|---|
| `envlen.py` | `7981365876de152a6ca1e4aba4495792a417cb99512b2ff23b1173b1e9aecb8a` |
| `gen_review.py` | `2a65657682070f51fbd1b2c87220013ac1696a4963b038b749066c01afbbab73` |
| `markscan.py` | `436c5b10cb779a1e4a2ffc45bca62e8169eef56e618176e4e0be985b9b8c4e49` |
| `partA_security.json` | `13111ac1d5745724b5b80b97620a2895d1804eb4ac9fea72e1bfe1eb3cf669ef` |
| `partA_security.py` | `8f9913ff4ce7154ce97a6cd50e23073dce834cbd2f12172c3e53cdcd8df61a40` |
| `partC_capability.json` | `be2791cf479eb7f15e5ba8ec6da8e092b82cddf7862da5b9dfbb11dad3438ec8` |
| `partC_capability.py` | `61f3ff25719b67d118a79adba57e40030850db697faa4fcead15193ec3d9c38d` |
| `partD_supplement.json` | `3ebbe77710cbd4127846527484cff899aac9c65cef358aa167c2be6cda66201d` |
| `partD_supplement.py` | `0d2226657d3156ac105d10e3596c4cb9763dfb34aeedb1e1835521526c1c12a4` |
| `partE_recompute.json` | `428e36c31d0a7fc2314584be10e398976fcc66123695cf3fe07f5c89a79efe44` |
| `partE_recompute.py` | `b2447f6f0ff936245c38f5b269f5433bee278beba24a101afe2a73f481135412` |
| `partF_integrity.json` | `8be70641594bf5149ec03c25394bad9766ab558c6dcb6b7f96465a94b4101f01` |
| `partF_integrity.py` | `b65006544a28c837c2bbe2966efc56e4d7854ef69b35dcca7961d9b2c3239e16` |

- 只审不执行：未编写或修复被审代码，未跑 create/upload 等写操作，未改执行物/代码/数据/服务/权限/KB/global，未派任务。
- 未自解 security hold：hold 的解除属 root 动作；本审批只给出『闭环成立』的判定与证据。
- 未开后续阶段：M4-02 及以后不启动、不预判、不代为安排。
- 隔离输出：所有探针脚本/明细写入 Temp/review_m4_01_flash_20261204/，不覆写任何已冻结 artifact。
- 凭据零输出：扫描只输出文件/类别/计数；未打印任何 secret 值、片段、hash 或前缀；未读取 DSH 私有 agent analysis。

---

本文件由 `docs/implementation/reviews/M4-01_review.json` 机械渲染，两者内容一一对应（同一数据源生成）。机器可读权威为 JSON；本 MD 供人读。审批者不构成执行者、不解除 hold、不启动后续阶段。
