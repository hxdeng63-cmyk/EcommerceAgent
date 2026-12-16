# M5-05 v2 pre-review 修复轮（ROOT-M5-05-CRID-ANCHOR / ROOT-M5-05-TERMINAL-EVENT-ATOMIC / G2-S1 文档路线） 执行报告

- report_version=2；generated_at_utc=2026-12-05T11:29:51+00:00；ready_for_review=true
- executor：原生 DSH pro 执行者 A（同会话续办 M5-05 turn4；无新 job；非审批者；不派 Agent）（hub-16-mxa37hmp）
- review_status：ready 仅表示提交；awaiting root 独立 flash 正式审批 05；NOT self-approved；未开始 06/最终 40 评测

## 修复轮（turn3 完成后的新增 turn4 pre-review 核查/修复（非重发））

- **ROOT-M5-05-CRID-ANCHOR**：tasks 库新增 commerce_crid_alias 别名表（PRIMARY KEY=crid）；create_or_reuse 全路径锚定：crid 别名优先→旧列兼容→norm 去重分支原子登记 crid→首次 body_hash→task 绑定→新建分支同事务双写；同 crid 同 body 恒复用、异 body 恒 409 指向首次绑定；不覆盖既有绑定/不克隆任务；BEGIN IMMEDIATE+UNIQUE 使并发不同 crid 撞同 norm 恰一 created；00 契约不变
- **ROOT-M5-05-TERMINAL-EVENT-ATOMIC**：新增 services/commerce_tx.py AtomicStore：单连接 ATTACH 任务库+事件库，终态状态+终态事件（+进度/登记）同一 SQLite 事务原子提交（覆盖 finish/cancel/awaiting/recovery/task_created 全部组合写）；journal_mode WAL→DELETE 持久迁移（SQLite 跨库原子约束；兼容 turn3 既有库，转换自动 checkpoint 不丢数据）；移除 WS 0.25s 排空宽限（原子后无需固定等待猜测）
- **G2-S1**：root 本批选择 S1 文档路线：保留 00 全状态同规范化问题去重；不新增 force/retry/nonce、不改已批契约。如实写明：当前没有原问句强制重新执行入口；同问句（含 failed/interrupted）复用原任务；用户补充/改写问句为新请求（非原任务恢复/重跑）；换 client_request_id 不绕过去重；不自动盲重放；不承诺 exactly-once。API envelope dedup_existing 响应携带安全 reuse_note 供 UI 据实提示（不往 00 契约内塞未知字段）
- 范围：仅幂等/状态-事件控制面 + S1 文档；业务 Graph/prompt/model/SQL 零改动（复用条件成立）
- C 独立证据（G1 摘录）：T3 同问句+新 crid → dedup_existing 且 crid_persisted=false；T5 该 crid+异问句 → **created**（crid 此时才首次落库绑定到新任务）；T5b 同 crid 回原问句 → 409 指向漂移后任务
- 作者双相复现：v1 归档源 gap_reproduced=True（{'outcome': '409(ClientRequestIdConflict)', 'task': 'ct_80c8aa7e21e54792'}）；当前源 anchor_fixed=True（step3=409(ClientRequestIdConflict) 指向首次绑定任务）

## 前置与保护

- m5_00：M5-00-review-3 pass
- m5_01：M5-01-review-3 pass
- m5_02：M5-02-review-4 PASS
- m5_03：M5-03-review-4 pass
- m5_04：M5-04 已独立审批（hub-18-mxa8tfol 收据）
- m5_04_report_sha256_current：4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c
- protected_baseline：docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json
- 保护基线机械回归：93/93 一致，漂移/缺失=0

## 架构变更（本轮控制面）

- alias_table：commerce_crid_alias(crid PK, task_id, body_hash, created_at_utc)；查找顺序=别名→tasks.client_request_id 旧列（turn3 既有绑定继续生效）
- atomic_tx：AtomicStore：ATTACH 双库单事务；finish_task（状态+事件+登记，event=None 防重复取消事件）/cancel_terminal/append_event_and_progress/submit_created/mark_interrupted 全组合写原子；迁移 = journal_mode WAL→DELETE（00 仍为两独立文件，单事务跨库提交）
- ws_no_grace：终态排空即 close(1000)——原子性替代固定等待猜测
- cancel_semantics：queued/awaiting 走 atomic.cancel_terminal（状态+事件同事务）；running 仍为标志（04 边界生效，事件随 04 观察者流）

## 真实证据（turn3 复用 + turn4 新增控制面）

- 复用授权：turn3 已真实两链 API 跑通；本轮仅改幂等/状态-事件控制面 → root 授权按完整 SHA 『旧 turn3 源产出、当前业务 Graph 未变路径兼容复用』；不重复 LLM/Doris/RAG；不把兼容复用说成新源码生成
- 复用运行：monthly=ct_de8c7212b57d4f1d logistics=ct_abe1945dcbbb4fc0（v1 产出按完整 SHA；业务 Graph 未变）
- turn4 新证：migration_restart——停 21864（旧 WAL 库）→ 启 27076（新源）→ journal 迁移 delete + 别名表建立 + turn3 logistics succeeded 可读 report.md=2409B
- turn4 新证：anchor_real_4state——crid-B-new：同问句 dedup_existing 锚定原任务 → 异问句 409 → 回原问句 200 replay → 无 crid 同问句 dedup_existing；事件数 8 不增（零业务重跑）
- turn4 新证：ws_real_tail——after_seq=6 → [7 report_ok, 8 task_succeeded] → close 1000（终态事件在位，无丢失）
- turn4 新证：reuse_note_envelope——dedup_existing 响应携带 S1 提示（真实响应已验证）

## 测试（39 项 fresh）

- `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p test_tasks_*.py` → exit=0（Ran 25 tests in 2.891s；OK）
- `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p test_commerce_api_*.py` → exit=0（Ran 14 tests in 10.350s；OK）
- 新增覆盖：B 别名全周期：同 body 复用/dedup 即登记/异 body 409 指向首次绑定/回原 body 复用/原 A 不丢
- 新增覆盖：并发多 crid 同 norm：恰一 created、三 crid 全锚定、串行异 body 409、回原体复用
- 新增覆盖：failed/interrupted 终态仍去重（不复活/不重建）且 interrupted 锚登记
- 新增覆盖：别名跨连接重开保留
- 新增覆盖：终态原子：finish_task 状态+事件同事务立即互见；多观察者 hammer 无'终态无事件'违例；seq 无缺口无重复；原子面终态不可倒退
- 新增覆盖：真实 HTTP barrier：4 观察者轮询中放行 gate→看到终态者立即见终态事件；单观察者视角终态不倒退；WS（turn3 已有）+ 真实服务 after_seq 尾补放 1000

## 服务交接（供 06）

- 运行中：127.0.0.1:8765 PID=27076；停止=Stop-Process -Id 27076

## 局限（不冒称；历史保留）

- 无 auth 单机 MVP：仅 loopback；不宣称生产多用户权限隔离
- 取消在 04 节点边界生效；不宣称可中断网络调用本身；running 先于边界完成则终态为实际完成态
- 不宣称自动 exactly-once；重启遗留显式 interrupted；checkpoint 非 任务表替代
- journal DELETE 模式：读不再如 WAL 与写完全并行（MVP 规模实测可用；高并发形态未压测）
- 06 前端/最终 40 评测未开始

## 扫描/绑定/产物

- pre findings=0（post 见 publication_scan.json）；禁绑命中=0；自指=无；artifact_index=72 全实算；动态 PID/状态/当前 review 不绑定

- [Temp/m5_05_runs/real_logistics_evidence.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/real_logistics_evidence.json>) sha256=92455a1e5758784a… bytes=4651
- [Temp/m5_05_runs/real_monthly_evidence.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/real_monthly_evidence.json>) sha256=c6c708b3fcf4ca5c… bytes=4266
- [Temp/m5_05_runs/serve_stdout.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/serve_stdout.json>) sha256=86ce49de8e5cb837… bytes=157
- [Temp/m5_05_runs/serve_stdout2.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/serve_stdout2.json>) sha256=3574bf96fb881445… bytes=157
- [Temp/m5_05_runs/serve_stdout3.json](<E:/python/code/MultiAgent/Temp/m5_05_runs/serve_stdout3.json>) sha256=af811a4672ad49a0… bytes=157
- [Temp/m5_05_work/crid_repro/repro_g1_both_phases.py](<E:/python/code/MultiAgent/Temp/m5_05_work/crid_repro/repro_g1_both_phases.py>) sha256=b67ecec6d47f2730… bytes=4073
- [Temp/m5_05_work/crid_repro/repro_g1_both_phases_output.json](<E:/python/code/MultiAgent/Temp/m5_05_work/crid_repro/repro_g1_both_phases_output.json>) sha256=9ed87b3426004fc4… bytes=1345
- [Temp/m5_05_work/crid_repro/repro_g1_current_source.py](<E:/python/code/MultiAgent/Temp/m5_05_work/crid_repro/repro_g1_current_source.py>) sha256=d1f25ccbd39fe2f8… bytes=1311
- [Temp/m5_api_retry_semantics/audit.json](<E:/python/code/MultiAgent/Temp/m5_api_retry_semantics/audit.json>) sha256=e6f607c008f50d35… bytes=6089
- [Temp/m5_api_retry_semantics/audit.md](<E:/python/code/MultiAgent/Temp/m5_api_retry_semantics/audit.md>) sha256=b625479200f29dc2… bytes=3984
- [Temp/m5_api_retry_semantics/probe.py](<E:/python/code/MultiAgent/Temp/m5_api_retry_semantics/probe.py>) sha256=e98707ed272acca9… bytes=9187
- [Temp/m5_api_retry_semantics/results.json](<E:/python/code/MultiAgent/Temp/m5_api_retry_semantics/results.json>) sha256=84c1c1dabfab911b… bytes=3302
- [agent/commerce/graph.py](<E:/python/code/MultiAgent/agent/commerce/graph.py>) sha256=6565899fe6191786… bytes=17965
- [agent/commerce/nodes.py](<E:/python/code/MultiAgent/agent/commerce/nodes.py>) sha256=65a38b4b432a37a2… bytes=28929
- [api/commerce_app.py](<E:/python/code/MultiAgent/api/commerce_app.py>) sha256=c716ef6b64300f97… bytes=5230
- [api/commerce_router.py](<E:/python/code/MultiAgent/api/commerce_router.py>) sha256=44d0733159b2d035… bytes=9936
- [api/static/commerce/.gitkeep](<E:/python/code/MultiAgent/api/static/commerce/.gitkeep>) sha256=7eb70257593da06f… bytes=2
- [config/contracts/commerce_m5/api_envelope.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/api_envelope.contract.json>) sha256=b60ddfdc7fad4250… bytes=5474
- [config/contracts/commerce_m5/query_plan.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/query_plan.contract.json>) sha256=24bd0c91f3a64fb9… bytes=9002
- [config/contracts/commerce_m5/report_chart.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/report_chart.contract.json>) sha256=f69ca7fc0635b34a… bytes=4003
- [config/contracts/commerce_m5/task_event.contract.json](<E:/python/code/MultiAgent/config/contracts/commerce_m5/task_event.contract.json>) sha256=bd82a0663d4c8417… bytes=5216
- [docs/implementation/M5-04/execution_report.json](<E:/python/code/MultiAgent/docs/implementation/M5-04/execution_report.json>) sha256=4fef57d3322e2495… bytes=53436
- [docs/implementation/M5-05/security_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/security_scan.json>) sha256=c1ea5e51ac367ac9… bytes=200
- [docs/implementation/M5-05/superseded/turn3_v1/api_commerce_app.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/api_commerce_app.py>) sha256=89955213b8d79c23… bytes=4787
- [docs/implementation/M5-05/superseded/turn3_v1/api_commerce_router.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/api_commerce_router.py>) sha256=1389c9aacf73fef8… bytes=9784
- [docs/implementation/M5-05/superseded/turn3_v1/api_static_commerce_gitkeep](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/api_static_commerce_gitkeep>) sha256=7eb70257593da06f… bytes=2
- [docs/implementation/M5-05/superseded/turn3_v1/config_contracts_api_envelope.contract.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/config_contracts_api_envelope.contract.json>) sha256=c2e5c95b5abb5293… bytes=4299
- [docs/implementation/M5-05/superseded/turn3_v1/execution_report.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/execution_report.json>) sha256=158416e57b15df51… bytes=23917
- [docs/implementation/M5-05/superseded/turn3_v1/execution_report.md](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/execution_report.md>) sha256=96498754bfb4ad19… bytes=13694
- [docs/implementation/M5-05/superseded/turn3_v1/fingerprint.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/fingerprint.json>) sha256=8f63afe90f9c0a3a… bytes=9029
- [docs/implementation/M5-05/superseded/turn3_v1/fingerprint.md](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/fingerprint.md>) sha256=bbf8dc5ef5258e68… bytes=5577
- [docs/implementation/M5-05/superseded/turn3_v1/manifest_old_to_new.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/manifest_old_to_new.json>) sha256=7866b0d69a1bcf02… bytes=6384
- [docs/implementation/M5-05/superseded/turn3_v1/publication_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/publication_scan.json>) sha256=5932ba2918d95c26… bytes=354
- [docs/implementation/M5-05/superseded/turn3_v1/scripts_smoke_commerce_api_probe.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/scripts_smoke_commerce_api_probe.py>) sha256=4e035c9154ebf240… bytes=3562
- [docs/implementation/M5-05/superseded/turn3_v1/scripts_smoke_commerce_api_serve.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/scripts_smoke_commerce_api_serve.py>) sha256=d44939c1d4af9269… bytes=2075
- [docs/implementation/M5-05/superseded/turn3_v1/security_scan.json](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/security_scan.json>) sha256=30bdaa4c8a106f80… bytes=200
- [docs/implementation/M5-05/superseded/turn3_v1/services_commerce_events.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/services_commerce_events.py>) sha256=892b40bb301a2f1e… bytes=4812
- [docs/implementation/M5-05/superseded/turn3_v1/services_commerce_tasks.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/services_commerce_tasks.py>) sha256=452913428352eb4b… bytes=15515
- [docs/implementation/M5-05/superseded/turn3_v1/services_commerce_worker.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/services_commerce_worker.py>) sha256=ef30cc2fdff4bde4… bytes=12920
- [docs/implementation/M5-05/superseded/turn3_v1/tests_test_commerce_api_http.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/tests_test_commerce_api_http.py>) sha256=150670b1b4738698… bytes=18227
- [docs/implementation/M5-05/superseded/turn3_v1/tests_test_commerce_api_ws.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/tests_test_commerce_api_ws.py>) sha256=c316c9b075afd816… bytes=10144
- [docs/implementation/M5-05/superseded/turn3_v1/tests_test_tasks_store.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/tests_test_tasks_store.py>) sha256=61afb1408961f692… bytes=9092
- [docs/implementation/M5-05/superseded/turn3_v1/tests_test_tasks_worker.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/tests_test_tasks_worker.py>) sha256=6fea254a49b08a5f… bytes=11923
- [docs/implementation/M5-05/superseded/turn3_v1/tools_gen_report.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/superseded/turn3_v1/tools_gen_report.py>) sha256=12a0543e63c62f3a… bytes=29577
- [docs/implementation/M5-05/tools/gen_report.py](<E:/python/code/MultiAgent/docs/implementation/M5-05/tools/gen_report.py>) sha256=18e477e759a42f14… bytes=27519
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
- [services/commerce_events.py](<E:/python/code/MultiAgent/services/commerce_events.py>) sha256=aa2d335595368d55… bytes=5036
- [services/commerce_facade.py](<E:/python/code/MultiAgent/services/commerce_facade.py>) sha256=1257ccbacd39f3c6… bytes=28622
- [services/commerce_tasks.py](<E:/python/code/MultiAgent/services/commerce_tasks.py>) sha256=8b1c326e47b6e9e6… bytes=17075
- [services/commerce_tx.py](<E:/python/code/MultiAgent/services/commerce_tx.py>) sha256=b8a9d8e5d2cf9095… bytes=10083
- [services/commerce_worker.py](<E:/python/code/MultiAgent/services/commerce_worker.py>) sha256=7fcc463ecdf9d43d… bytes=13644
- [tests/commerce/test_commerce_api_http.py](<E:/python/code/MultiAgent/tests/commerce/test_commerce_api_http.py>) sha256=8aa1c26f9711c111… bytes=23407
- [tests/commerce/test_commerce_api_ws.py](<E:/python/code/MultiAgent/tests/commerce/test_commerce_api_ws.py>) sha256=c316c9b075afd816… bytes=10144
- [tests/commerce/test_tasks_store.py](<E:/python/code/MultiAgent/tests/commerce/test_tasks_store.py>) sha256=6c2798a5e20f9d19… bytes=20929
- [tests/commerce/test_tasks_worker.py](<E:/python/code/MultiAgent/tests/commerce/test_tasks_worker.py>) sha256=58189f898cccb6c5… bytes=12179
