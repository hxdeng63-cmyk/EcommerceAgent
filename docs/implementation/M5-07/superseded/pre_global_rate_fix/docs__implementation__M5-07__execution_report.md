# M5-07 端到端验收 · round3（root 投影授权生产实施：cohort_v1 变体 + 严格 grader_v2 + runner real mode + 真实预检 + v2 freeze 候选封存；正式 40 未执行）

- report_version：3；generated_at_utc：2026-12-05T17:13:38+00:00
- 执行者：原生 DSH pro 执行者（07 作者；同会话续办，无新 job；非审批者；不自审）；origin=hub-24-mxalr9xv；session=session-4316ebee-7e21-4fd3-91b5-275620556914；pro/glm-5.3-flash@yijing（同会话续办）
- **ready_for_review=false**；不宣称 ready——v2 freeze 候选交 root 机械核验；核验后同会话下一回合才允许首次正式 40

## 1. 生产实现（root 授权框架内）

- 变体：commerce_api_cohort_v1；接缝：04 run_commerce_graph(fns=...) + 05 create_app(runner=...)；production_runner 注入 fns 后转调 CommerceWorker._default_runner（**kw 透传真实 Graph；不复制/不 fake/无关键词路由）
- overrides：仅 logistics_stats/build_logistics_report/build_charts/render_markdown（授权清单内；monthly 不 override；planner/analysis/validate/snapshot/require_same/kb/candidates/retrieve 未 override；ORACLE_CROSSCHECK 原样 fail-closed）
- fail-closed：恒等式（delivered=m13+排除；late+on_time=m13；m16_overall 计数一致；all_orders rated+unrated=eligible；m13_global base+三排除=total；未过滤计划全局=cohort 重合）+ 数据版本一致——stats wrapper 内 fail-closed，先于 validate_report_chain；validate 后不改落盘 report
- 命名：产品面业务命名（订单总体对照/统计范围与排除订单/统计范围/统计口径对照）；无『原件必验统计』『grader』等实现词；全平台参照与本次筛选显式分列不冒充
- 新 SQL 模板：0（授权可选未用）；已批源改动：0 字节

## 2. 真实验证（生产真实/故障注入/正式未跑 三面分列）

- 真实 SQL：26/26 对独立锚（生产真实路径 cohort_stats+render_template/execute_m4；含全部月份/州/品类 EXISTS 去重/ISO 半开窗）——projection_sql_verification.json
- 真实链预检：cohort_v1 入口真实任务 ct_f4e1a876924a463b（真实 LLM→SQL→RAG→validate→report）succeeded：cohort=C04 锚精确、all_orders_global=C01 锚、m13_global=C03 锚、5 图 dataset_ref 逐块精确；真实浏览器 DOM 逐行同源 + 全页截图；第二问句独立 crid 非首轮覆盖； clarify 探针如实记录
- 单测/回归：helper 9/9；全量 220/220（两次复跑实测）
- 启动纪律：hidden 启动；监听 child PID=45684 与 serve JSON 一致；命令行归属核验；停止自有进程后 8770 关闭；8765/共享栈零触碰

## 3. 严格 grader_v2 与 v2 freeze

- evaluation/commerce/grader_v2/（v1 候选 root 未接受留史不可用于 formal）：全部原 exact numeric_refs 映射到生产面真实位（stats.cohort/all_orders_global/m13_global/split）；缺失=fail/ref_not_exposed 不判 correct；无 oracle_context/same_record 替代计 correct
- freeze：evaluation/commerce/grader_v2/freeze_manifest.json（72 文件；含 40 字段/状态/partial、故障 harness、生产 variant/helper/launcher/所用已批模板、旧已批 sourceSHA、本授权与独立审计来源；无自指；不绑 root 动态状态）

## 4. 真实命令与退出码

- `pwsh: Copy-Item run_formal40.py → superseded/runner_pre_projection_v2/（Get-FileHash 记录）` → exit 0（2026-12-06T01:04:20+08:00；时钟源=会话步时钟界（01:05:07+08:00 步前即时））：runner 修改前字节留史：bytes=16686 sha256=9fee8a18bd30bdec…
- `.venv\Scripts\python.exe -X utf8 evaluation/commerce/runner/verify_projection_v1.py` → exit 0（2026-12-06T01:06:00+08:00；时钟源=探针输出（26/26，写 projection_sql_verification.json））：真实只读 SQL 26/26 对独立锚（global cohort/all_orders/m13 排除分列/单月/union 去重/ISO 半开窗）
- `Start-Process hidden → scripts/smoke/commerce_api_serve_cohort_v1.py --port 8770` → exit 0（2026-12-05T17:06:41+00:00；时钟源=serve JSON started_at_utc + Get-NetTCPConnection 归属核验）：监听 child PID=45684（=serve JSON pid；redirector 父 45612）；命令行归属核验一致；17:10Z Stop-Process 后 8770 关闭核验
- `Invoke-WebRequest POST /api/commerce/tasks ×2（专用预检任务）+ 终态轮询 + artifacts 下载 + 真实 Chromium 渲染核验 + 全页截图` → exit 0（2026-12-05T17:07:03+00:00 ~ 17:08:36+00:00；时钟源=任务 created_at_utc/updated_at_utc + 截图文件落盘）：r0=真实 Planner 判 clarify（如实）；r1=真实全链 succeeded：stats 八键齐、cohort=C04 锚精确（6099/6096/3/6075/607）、all_orders_global=C01 锚、m13_global=C03 锚、5 图 dataset_ref 逐块精确、DOM 逐行同源（截图 projection_v1_ui_charts.png）
- `.venv\Scripts\python.exe -X utf8 -m unittest tests.commerce.test_report_surface_v1` → exit 0（2026-12-06T01:04:30+08:00；时钟源=会话步时钟界（fixture 修正后 9/9））：helper 单测 9/9（恒等式 fail-closed/版本漂移/原面零改动/dataset_ref/业务命名/组装）
- `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests/commerce -p 'test_*.py'` → exit 0（2026-12-05T17:11:56+00:00；时钟源=报告时复跑实测（UTC 16:54:45 复跑一次 + 17:11:56 复跑一次均 OK））：220/220 OK（helper 9 + grader_v2 判据 18 + harness 7 + runner 静态 8 + 既有全量零回归）
- `.venv\Scripts\python.exe -X utf8 evaluation/commerce/grader_v2/freeze_manifest_gen.py` → exit 0（2026-12-05T17:11:46+00:00；时钟源=生成器输出 sealed_at_utc）：v2 freeze 封存 72 文件（grader_v2 活动层/生产投影层/已批模板/源依赖/harness/runner/tests/cases/api_v1/授权与审计/留史层/runbook）
- `.venv\Scripts\python.exe -X utf8 evaluation/commerce/grader_v2/validate_grader.py` → exit 0（2026-12-05T17:12:12+00:00；时钟源=报告时复跑实测（UTC 时钟采样））：297 项机械校验全过（40 ID 三方/模板键/列形状证据/pin 一致/manifest 全量 SHA/自测导入）

## 5. 保护基线核验

- pre_dispatch_93：前回合全量复算 93/93；本回合改动面仅新增文件+自有 runner（修改前字节已留史）
- before_production_extension_seal_110：全量复算：110 件中 102 件零漂移；8 件 drift 全部为授权内自有文件——execution_report.json/.md、publication_scan.json、security_scan.json（round3 报告轮换，本目录所有权）；run_formal40.py（root 授权 real-mode 修改，旧字节 superseded/runner_pre_projection_v2/9fee8a18… 留史）；test_e2e_grader_offline.py、test_e2e_runner_static.py（活动判据 grader_v2 指向对齐）。00..06 已批源零漂移
- approved_sources：00..06 已批源/SQL/契约/reviews/原V1/五件dirty/KB/pointer 零字节改动（helper 经公开接缝；before_production_extension/manifest.json 封存对照）
- cases_expected_oracle_api_v1：零字节改动（validate A4 组核）
- shared_runtime：8765/共享 Doris/RAGFlow 未触碰；probe 仅自有 PID

## 6. 未做与术语边界

- 未做：正式 40；G5 判定；ready 宣称；freeze 获准（候选封存待 root 核验）；原源任何修改；权限扩大
- 术语：预检任务非模型正确率/非成绩；original_v1_full_g5_complete=false

## 7. artifact_index（每 path 实算 sha256/bytes）

| path | sha256 | bytes |
|---|---|---|
| `services/commerce_report_surface_v1.py` | `d41b38e8e51784b07b6da7319bff9a35b12c4243ab7ab1f95d8616ecf0e03f86` | 15740 |
| `scripts/smoke/commerce_api_serve_cohort_v1.py` | `2fca68c280036520c02a1f5a2aa79780c25132edff47aece20d6be2dafb6b29e` | 2881 |
| `tests/commerce/test_report_surface_v1.py` | `9aebdea0f1ad1461447a4a096784796f290d1f1c0254fc10edc114199886e1c2` | 11856 |
| `evaluation/commerce/grader_v2/binding.json` | `aeb284a36c6b30e96a8a8c744a03123df9d10028e4c0fa0996f9af25b1953828` | 45347 |
| `evaluation/commerce/grader_v2/grader.py` | `f59b08a58d3e3f83cc9c5153f2179f6d52b996c25544cc0a1db97b3daf1eeb9a` | 71294 |
| `evaluation/commerce/grader_v2/validate_grader.py` | `8c79cdaf8a48a589402e07e4b4d624f0fc61ff22692f67d3b9c60d32ef772bba` | 6581 |
| `evaluation/commerce/grader_v2/column_shapes_evidence.json` | `0c3462c2fbc6d5ec2dc2f963ac4df8c04ff8e7a4fe1c47f4bb5860abf9246ffd` | 11345 |
| `evaluation/commerce/grader_v2/harness_resolution.json` | `352549b608a752cc4586d5c837b0a9dec7d1729538ce325e9bcbfb9da023165e` | 5602 |
| `evaluation/commerce/grader_v2/resolution.json` | `a809fa13940e3b083b64a73f0664138735e4b84f8876101c469003fef62d6044` | 3605 |
| `evaluation/commerce/grader_v2/README.md` | `a3a8f9d8e656d53b4dce69b82cd4285330df44a4d3e24a54c143b9f0425f2c24` | 1912 |
| `evaluation/commerce/grader_v2/freeze_manifest.json` | `c366697b4fbddb77f4586be8944b0638a660ec4210d33aaba383655da68e7210` | 14089 |
| `evaluation/commerce/grader_v2/freeze_manifest_gen.py` | `122f1bf574ed37a73e4be440098202a0c56ed38b7a9b00025e4d986fbbeb0d72` | 8886 |
| `evaluation/commerce/runner/run_formal40.py` | `87c3bfbe7c16c2e75dd7bc3a14d4b2a50c2aeacf05316ec57bc212f03b361c81` | 18155 |
| `evaluation/commerce/runner/verify_projection_v1.py` | `fea23fe6c81cf0eb24a801188ce3a5cb4bbd007cf28a03c39a095ada60e7f772` | 7084 |
| `evaluation/commerce/runner/projection_sql_verification.json` | `5c1f55bbe493fb1bfaaa5c1c565de13c2346d0adb06cd7fb3497e9aad7f45309` | 3436 |
| `evaluation/commerce/harness/harness_serve_entry.py` | `2ce95b505fe863b2b0d057eb1202f0576cf45bbed44fc75f2d0849b4ccc8f19a` | 3077 |
| `evaluation/commerce/harness/commerce_fault_harness.py` | `dab475b8e19071e40a6f5ac318d3672fa573aa9e237b77aeda46d2f1ee608484` | 27701 |
| `tests/commerce/test_e2e_grader_offline.py` | `1da8879a658f415a0c1cc0df71b144b12df8d3f0c5ca00d4b48e12440e51ce67` | 37381 |
| `tests/commerce/test_e2e_harness_guards.py` | `f40fca3fe9cb932244074b44806f5bdf529538af979c510316ae5bd49fdee990` | 4364 |
| `tests/commerce/test_e2e_runner_static.py` | `62c22b0a34029df50ebd5e0a9de952c7bdba5f9e4f131549f49ef1f8788e2581` | 4792 |
| `docs/implementation/M5-07/commerce_cohort_v1_runbook.md` | `49d5d5a7f70df2ec17c74406b40641fd8043c19824d62d69b9cae495e1dd10cd` | 3937 |
| `docs/implementation/M5-07/prefreeze_cohort_plan.json` | `8542db0acb8cbd9efdb7654abbb027416173d43d9d2ad02fbd3ee9e020459656` | 11808 |
| `docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png` | `506029ba7c449f1ae0c161e5ac3298baf05184a337a91407ccc014856b4de867` | 262082 |
| `docs/implementation/M5-07/tools/build_grader_v2.py` | `9db98547604ab7e2c3b6860512c64b3514353f52387bd4286a623f29e1cdd835` | 3673 |
| `docs/implementation/M5-07/tools/grader_v2_build_provenance.json` | `74b84c4754098d1f6a9523a5e07f369248c5fcc6ebbdb11b6d91e46be25f7ee2` | 909 |
| `docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py` | `9fee8a18bd30bdec684f1232ded7ce92c3b1755e87144cf22ff8e0d329478996` | 16686 |
| `docs/implementation/runtime/M5-07_projection_v2_authorization.json` | `572782d7483ab563e07e3dd318e6a35534696cbb4cdac845caf7bfa7450dd9bb` | 3330 |
| `Temp/m5_07_projection_preflight/implementation_preflight.json` | `0d1f9e5398f6c0bc058a3bc23f5c7302e02f51eba73a14ca8cd18e55018e4685` | 4917 |

共 28 项；不绑定动态协调文件；无自指。
