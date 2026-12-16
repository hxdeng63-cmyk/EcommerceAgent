# M5-05 任务/API 层（独立 FastAPI；任务/事件/checkpoint 三 SQLite commerce 命名空间；00 契约投影事件流；真实两链经新 API） 执行报告

- report_version=1；generated_at_utc=2026-12-05T11:10:23+00:00；ready_for_review=true
- executor：原生 DSH pro 执行者 A（同会话续办 M5-05；无新 job；非审批者；不派 Agent）（hub-16-mxa37hmp / session-4d012324-f…）
- review_status：ready 仅表示提交；awaiting root 独立审批；NOT self-approved；未开始 06/最终 40 评测

## 前置与保护

- m5_00：M5-00-review-3 pass
- m5_01：M5-01-review-3 pass
- m5_02：M5-02-review-4 PASS
- m5_03：M5-03-review-4 pass
- m5_04：M5-04 已独立审批（review 收据=hub-18-mxa8tfol/session-ddb53b8e/pro/glm-5.3-flash，M5-04_review_completion.json；flash 额度不可用按用户授权由全新独立 pro 审批）
- m5_04_report_sha256_current：4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c
- protected_baseline：docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json
- 保护基线机械回归：93/93 一致，漂移/缺失=0

## 架构与契约

- 技术选择：04 公开入口 run_commerce_graph 为同步 stream → 有界 ThreadPoolExecutor worker 线程内调用原入口（不复制业务实现）；SqliteSaver 的 sqlite3 连接在worker 生命周期内创建/finally 关闭；FastAPI 事件循环不被有界 SQL/RAG/模型调用阻塞；不向同步入口硬塞 AsyncSqliteSaver（root 授权方案）
- 命名空间：{"tasks_db": "output/commerce/_system/commerce_tasks.sqlite", "events_db": "output/commerce/_system/commerce_events.sqlite", "checkpoint": "output/commerce/<ct_id>/checkpoint.sqlite（每任务独立文件）", "output_dir": "output/commerce/<ct_id>/（04 runner 落盘 decision/events/report/charts/trace/plan/graph_structure/checkpoint_reopen）"}
- chain null：queued/Planner 未识别期间 running/非执行终态 chain=null（00 x-chain-null-rules envelope 语义；无冲突不需 root 裁决）；plan_ok 事件后 chain 冻结
- unsupported 映射：00 state 枚举无 unsupported → 真实映射 failed + error.code=rejected_reason（不伪造完整报告）；clarify→awaiting_clarification（挂起可取消）
- 幂等：crid=UNIQUE 锚；同键同 body_hash→200 replay；同键异 body→409 CLIENT_REQUEST_ID_CONFLICT；BEGIN IMMEDIATE+事务读判解决并发竞态（并发 4 POST 恰一 created 实测）
- 幂等：norm=sha256(strip(question))；存在任意状态同问句任务→202 dedup_existing 返回原任务不重复执行（00 x-rules；重跑需变更问句表述）
- 事件投影：未入流=04 中间事件留 artifact 审计；versions 三元齐全才携带
- WS：先补历史再实时（单调轮询游标；回放与订阅间无竞态缺口）；终态排空+0.25s 宽限重查后 close(1000)；慢消费发送超时 5s 断开，客户端按 after_seq 续传（不漏不重实测）
- 下载防护：白名单 9 文件名 + 单段名正则 + resolve 后父目录必须为任务目录 + 存在性；拒绝 ../、绝对路径、跨任务、任意路径；checkpoint.sqlite 不在下载面
- 恢复：启动时 queued/running → interrupted（显式规则；事件流恰补一条 task_interrupted；不自动重放任何业务；awaiting_clarification 保留挂起语义）

## 真实两链经新 API（真实服务；零 fake 充数）

- **monthly**：task=ct_de8c7212b57d4f1d state=succeeded chain=monthly_ops outcome=created elapsed=11.2s；首行=['2018-06', '856077.86000000', '6099', 'full_in_sample']
  - 事件流：1:task_created，2:plan_ok，3:sql_ok，4:analysis_ok，5:validate_ok，6:report_ok，7:task_succeeded
- **logistics**：task=ct_abe1945dcbbb4fc0 state=succeeded chain=logistics_bad_review outcome=created elapsed=13.2s；late=0.4742(46/97) on_time=0.0801(208/2597) 引用=8
  - 事件流：1:task_created，2:plan_ok，3:sql_ok，4:retrieve_ok，5:analysis_ok，6:validate_ok，7:report_ok，8:task_succeeded
- 数字同源：logistics late=0.4742(46/97) on_time=0.0801(208/2597) 引用=8 与 M5-04 真实同过滤运行同值（同源受控 Doris/RAGFlow）；monthly 2018-06 行=856077.86 BRL 同 04；版本三元与 kb_version=commerce-m5-kb-v1/release_seq=4 全链一致
- 真实幂等：同 logistics 问句重提交 → dedup_existing 同 task_id、0.0s、事件数不增（8；业务零重跑）
- 真实重启：Stop-Process 34968 → 重启 PID 21864 → 完成 monthly/logistics 重开可读（state/chain/report.md 下载/events last_seq=8 无重放）

## 测试（32 项 fresh）

- `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p test_tasks_*.py` → exit=0（Ran 19 tests in 2.886s；OK）
- `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p test_commerce_api_*.py` → exit=0（Ran 13 tests in 10.997s；OK）
- 覆盖：并发同 body 幂等恰一 created、crid 冲突 409、无效输入 4xx、after_seq 续读、并发 seq 无重号无空洞、状态机终态不倒退、产物白名单/遍历拒绝、真实 HTTP 并发幂等、取消终态竞态一致、两任务互不干扰、真实重启完成可读/遗留 interrupted(无业务重放)、WS 回放+实时+断线续传不漏不重+1000/1008 关闭码、worker 异常结构化失败、checkpoint 生命周期、注入故障单列（fake runner 仅 mechanics，真实业务证据=真实两链）

## 服务交接（供 06）

- 运行中：127.0.0.1:8765 PID=21864；停止=Stop-Process -Id 21864；数据=output/commerce/_system/{commerce_tasks,commerce_events}.sqlite + output/commerce/<ct_id>/（含 checkpoint.sqlite）

## 局限（不冒称）

- 无 auth 单机 MVP：仅绑定 loopback，不宣称生产多用户权限隔离已验收
- 取消在 04 节点边界生效；不宣称可中断网络调用本身；running 任务若先于边界完成则终态为实际完成态
- 不宣称自动 exactly-once（重启遗留任务显式 interrupted；checkpoint 保存真实 Graph 状态，不替代任务表）
- WS 背压=5s 发送超时断开+after_seq 续传；未做高并发压测（preflight 同边界：线程级并发实测，多进程/高并发形态未测）
- 任务/事件跨库无原子：终态先落、lifecycle 事件紧随（WS 排空宽限 0.25s 防早关）；极端崩溃窗口可能缺终态事件（产物 decision.json 可对账）
- 06 前端/最终 40 评测未开始

## 扫描/绑定/产物

- pre 扫描 findings=0（post 见 publication_scan.json）；禁绑命中=0；自指=无；artifact_index=45 path 全实算

- [Temp/m5_05_runs/real_logistics_evidence.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/real_logistics_evidence.json>) sha256=92455a1e5758784a… bytes=4651
- [Temp/m5_05_runs/real_monthly_evidence.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/real_monthly_evidence.json>) sha256=c6c708b3fcf4ca5c… bytes=4266
- [Temp/m5_05_runs/serve_stdout.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/serve_stdout.json>) sha256=86ce49de8e5cb837… bytes=157
- [Temp/m5_05_runs/serve_stdout2.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/serve_stdout2.json>) sha256=3574bf96fb881445… bytes=157
- [Temp/m5_task_store_preflight/probe.py](<E:/python/code/MultiAgent/Temp/m5_task_store_preflight/probe.py>) sha256=32be70aeb9a06f89… bytes=12350
- [Temp/m5_task_store_preflight/probe_results.json](<E:/python/code/MultiAgent/Temp/m5_task_store_preflight/probe_results.json>) sha256=6fcda1cda3bc4f3b… bytes=2718
- [Temp/m5_task_store_preflight/probe_summary.md](<E:/python/code/MultiAgent/Temp/m5_task_store_preflight/probe_summary.md>) sha256=1fbcbabf7d84d51e… bytes=3208
- [agent/commerce/graph.py](<E:/python/code/MultiAgent/agent/commerce/graph.py>) sha256=6565899fe6191786… bytes=17965
- [agent/commerce/nodes.py](<E:/python/code/MultiAgent/agent/commerce/nodes.py>) sha256=65a38b4b432a37a2… bytes=28929
- [api/commerce_app.py](<E:/python/code/MultiAgent/api/commerce_app.py>) sha256=89955213b8d79c23… bytes=4787
- [api/commerce_router.py](<E:/python/code/MultiAgent/api/commerce_router.py>) sha256=1389c9aacf73fef8… bytes=9784
- [api/static/commerce/.gitkeep](<E:/python/code/MultiAgent/api/static/commerce/.gitkeep>) sha256=7eb70257593da06f… bytes=2
- [config/contracts/commerce_m5/api_envelope.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/api_envelope.contract.json>) sha256=c2e5c95b5abb5293… bytes=4299
- [config/contracts/commerce_m5/query_plan.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/query_plan.contract.json>) sha256=24bd0c91f3a64fb9… bytes=9002
- [config/contracts/commerce_m5/report_chart.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/report_chart.contract.json>) sha256=f69ca7fc0635b34a… bytes=4003
- [config/contracts/commerce_m5/task_event.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/task_event.contract.json>) sha256=bd82a0663d4c8417… bytes=5216
- [docs/implementation/M5-04/execution_report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/execution_report.json>) sha256=4fef57d3322e2495… bytes=53436
- [docs/implementation/M5-05/security_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/security_scan.json>) sha256=30bdaa4c8a106f80… bytes=200
- [docs/implementation/M5-05/tools/gen_report.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/tools/gen_report.py>) sha256=12a0543e63c62f3a… bytes=29577
- [docs/implementation/runtime/M5-04_fresh_pro_dispatch.json](<E:/python/code/MultiAgent/docs/implementation/runtime/M5-04_fresh_pro_dispatch.json>) sha256=994fb5921d1bfeb5… bytes=247
- [docs/implementation/runtime/M5-04_review_completion.json](<E:/python/code/MultiAgent/docs/implementation/runtime/M5-04_review_completion.json>) sha256=3f9b97eb7c21776d… bytes=312
- [docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json](<E:/python/code/MultiAgent/docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json>) sha256=406b1559a2bbc1c4… bytes=34591
- [output/commerce/ct_abe1945dcbbb4fc0/charts.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/charts.json>) sha256=fdd0497d283abf31… bytes=1476
- [output/commerce/ct_abe1945dcbbb4fc0/checkpoint_reopen.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/checkpoint_reopen.json>) sha256=ba5f9d4d36d77a96… bytes=608
- [output/commerce/ct_abe1945dcbbb4fc0/decision.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/decision.json>) sha256=0b397701f7d667b2… bytes=1054
- [output/commerce/ct_abe1945dcbbb4fc0/events.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/events.json>) sha256=b66cdd72201287e1… bytes=10205
- [output/commerce/ct_abe1945dcbbb4fc0/plan.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/plan.json>) sha256=20d881ac25b9f1e8… bytes=1338
- [output/commerce/ct_abe1945dcbbb4fc0/report.json](<E:/python/code/MultiAgent/output/commerce/ct_abe1945dcbbb4fc0/report.json>) sha256=312c537e1225eeb8… bytes=11144
- [output/commerce/ct_de8c7212b57d4f1d/charts.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/charts.json>) sha256=e5e12a55ebac2724… bytes=708
- [output/commerce/ct_de8c7212b57d4f1d/checkpoint_reopen.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/checkpoint_reopen.json>) sha256=844e592188c23ae2… bytes=574
- [output/commerce/ct_de8c7212b57d4f1d/decision.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/decision.json>) sha256=33301d376920513a… bytes=1008
- [output/commerce/ct_de8c7212b57d4f1d/events.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/events.json>) sha256=6a01b49e9bf0281f… bytes=7227
- [output/commerce/ct_de8c7212b57d4f1d/plan.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/plan.json>) sha256=6618cbc483717dbf… bytes=852
- [output/commerce/ct_de8c7212b57d4f1d/report.json](<E:/python/code/MultiAgent/output/commerce/ct_de8c7212b57d4f1d/report.json>) sha256=2a950e6960477351… bytes=2902
- [scripts/smoke/commerce_api_probe.py](<E:/python/code/MultiAgent/scripts/smoke/commerce_api_probe.py>) sha256=4e035c9154ebf240… bytes=3562
- [scripts/smoke/commerce_api_serve.py](<E:/python/code/MultiAgent/scripts/smoke/commerce_api_serve.py>) sha256=d44939c1d4af9269… bytes=2075
- [services/commerce_contracts.py](<E:/python/code/MultiAgent/services/commerce_contracts.py>) sha256=832f7103a9ed0d1f… bytes=17978
- [services/commerce_events.py](<E:/python/code/MultiAgent/services/commerce_events.py>) sha256=892b40bb301a2f1e… bytes=4812
- [services/commerce_facade.py](<E:/python/code/MultiAgent/services/commerce_facade.py>) sha256=1257ccbacd39f3c6… bytes=28622
- [services/commerce_tasks.py](<E:/python/code/MultiAgent/services/commerce_tasks.py>) sha256=452913428352eb4b… bytes=15515
- [services/commerce_worker.py](<E:/python/code/MultiAgent/services/commerce_worker.py>) sha256=ef30cc2fdff4bde4… bytes=12920
- [tests/commerce/test_commerce_api_http.py](<E:/python/code/MultiAgent/tests/commerce/test_commerce_api_http.py>) sha256=150670b1b4738698… bytes=18227
- [tests/commerce/test_commerce_api_ws.py](<E:/python/code/MultiAgent/tests/commerce/test_commerce_api_ws.py>) sha256=c316c9b075afd816… bytes=10144
- [tests/commerce/test_tasks_store.py](<E:/python/code/MultiAgent/tests/commerce/test_tasks_store.py>) sha256=61afb1408961f692… bytes=9092
- [tests/commerce/test_tasks_worker.py](<E:/python/code/MultiAgent/tests/commerce/test_tasks_worker.py>) sha256=6fea254a49b08a5f… bytes=11923
