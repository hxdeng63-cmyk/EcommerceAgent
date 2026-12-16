# M5-07 端到端验收 · round5（root 采用 v2 后首次正式 40：真实执行+冻结判分+UI 联验；target_achieved=false 如实呈交；不自批）

- report_version：5；generated_at_utc：2026-12-05T18:11:17+00:00
- 执行者：原生 DSH pro 执行者（07 作者；turn5 同会话续办，无新 job；非审批者；不自审）（turn5）
- **ready_for_review=true（=提交独立审批；非自审通过）**；target_achieved=False（如实）

## 1. 授权与运行

- 采用记录：docs/implementation/runtime/M5-07_freeze_adoption_v2.json（46482a16…；first_formal_run_completed=false 为采用时点历史，未改）
- 首个 POST 前 76 sha 全核（留史副本）；infra 日志句柄缺陷修复于首个 POST 前（判据层零触碰，一致性 74 同/2 异：['evaluation/commerce/harness/commerce_fault_harness.py', 'evaluation/commerce/runner/run_formal40.py']）
- 正式运行：r1_20261205T174402Z（created 断言全过；fresh 命名空间；shared_unchanged=true；预发 abort 留史）

## 2. 冻结判分结果（原样）

- 24 业务：correct **4**/24（需 ≥22）、clarify 8、真实失败 2、判据缺陷类 9、planner 偏差 1；wrong-success hard block=7
- 8 负例 pass 5/8；8 故障/生命周期 pass 1/8
- **target_achieved=False**；逐例：e2e_evaluation.md；归因：Temp/m5_07_formal_round1/diagnosis.json

## 3. 真实模型/调用计数

- model_attempts：48
- llm_responses：41
- drafts_schema_valid：30
- plans_contract_valid：28
- rule_shortcut_used：0
- kb_retrievals：34
- model_identity：['{"base_url_source": "env files OPENAI_BASE_URL", "max_attempts": 2, "model": "glm-5.3-flash", "model_source": "env files LLM_QWEN_MAX", "timeout_s": 30.0, "transport": "httpx direct trust_env=False via m4_llm_client"}']
- 零模型注入实例：['ACC-F-01', 'ACC-F-02', 'ACC-F-04']；preformal 手工 Plan 不计入

## 4. 真实命令与退出码

- `run_formal40.py --round 1（首次尝试）` → exit 1（2026-12-05T17:40:46+00:00（父 28112））：真实 abort 于首个 POST 之前：spawn_production_serve open(log,'ab',encoding) ValueError；run_id=r1_20261205T174402Z 前身 r1_20261205T174046Z 零任务零污染（output_main 空）——按纪律未盲目开新 round 覆盖，先只读核验
- `fix_logopen.py（runner+harness 各 1 处）→ py_compile → 12s boot 冒烟（spawn/health/stop）` → exit 0（2026-12-05T17:43:00+00:00±1m）：infra 修复验证通过；旧字节留史 superseded/runner_logopen_fix/（runner 87c3bfbe…、harness dab475b8…）
- `grader_v2/freeze_manifest_gen.py（候选重建）` → exit 0（2026-12-05T17:43:54+00:00（生成器 sealed_at））：候选 freeze f68f452ed96c9bc1…（76 文件；判据层文件字节与 root 采用件所载一致，仅 runner/harness 两条 infra 项+时间戳更新；采用记录 46482a16… 未动）；validate 309 项过
- `run_formal40.py --round 1 --serve-entry cohort_v1 --phase all --port 8801-8805（首次正式）` → exit 0（2026-12-05T17:44:01+00:00（父 27592）→ 完成于 ~17:58-18:00）：r1_20261205T174402Z：created 断言全过（40 例 outcome=created）；34 案例+6 harness 全落盘；shared_unchanged=true；abort 空；实例主 8801/cohort_v1、边界 8802/cohort_v1、故障 8803(pid 45748)、F07/F08 自有进程
- `gen_e2e_evaluation_v1.py --run-dir r1_20261205T174402Z（冻结 grader 公开接口判分）` → exit 0（2026-12-05T18:01:49+00:00（e2e_evaluation.json generated_at））：24 业务 correct=4、clarify=8、DUT 真实失败=2、判据缺陷类=9、planner 偏差=1；8 负例 pass5/clarify1；故障/生命周期 pass1；wrong-success hard block=7；target_achieved=false（如实）
- `UI 联验：重启自有 main(8801,pid 18636)/boundary(8802,pid 36960) 同源同 data-dir；同问句 POST dedup 恢复探针；真实 Chromium 双链核验+截图` → exit 0（2026-12-05T18:03:23+00:00 起（serve JSON）~18:06）：M-01 月度链图表/SQL sha/kb 版本同源可见；L-05 cohort 与 all_orders_global 分明、全平台率 0.1469（14494/98673）可见、MD 统计口径对照节在；dedup_existing→原任务 ct_1a4fdcf1452c4725（无新模型调用）；F-06/F-07 徽标/横幅未实际触发（如实）；两实例停止后 8801/8802 关闭核验
- `unittest discover tests/commerce（报告时复跑）` → exit 0（2026-12-05T18:08:22..18:08:38+00:00）：230/230 OK（infra 修复后全量零回归）

## 5. UI 联验与保护基线

- UI：同问句 POST → dedup_existing → 原首轮任务（无新模型调用）；图表/SQL sha/kb 版本抽屉同源可见（856077.86/6099 命中报告）；cohort 与 all_orders_global 分明；全平台率 0.1469（14494/98673）可见；MD 统计口径对照节可下载
- 未触发（如实）：F-06 探索性徽标（真实 clarify 无报告）、F-07 中断横幅（kill 晚于完成）——不宣称通过
- 基线：全量复算 93/93（本回合实测见扫描段）；零字节改动（grader frozen 校验全程通过）；8765/Doris/RAGFlow/KB/pointer 零触碰（run_manifest shared_unchanged=true）

## 6. 未做与术语边界

- 未做：target ≥22/24 未达（4/24）；原 V1 完整 G5（人工金标等）；判据缺陷修复与重跑（root 处置）；MVP 外范围（生产集群等）
- 架构说明：architecture_v2_cohort_v1.md（独立新版本；原 V1/冻结 runbook 未改）

## 7. artifact_index（每 path 实算 sha256/bytes）

| path | sha256 | bytes |
|---|---|---|
| `services/commerce_report_surface_v1.py` | `b193d8306885b9ebfd8934cb400490b61814a974819f314257f09e1bfac62131` | 20612 |
| `scripts/smoke/commerce_api_serve_cohort_v1.py` | `2fca68c280036520c02a1f5a2aa79780c25132edff47aece20d6be2dafb6b29e` | 2881 |
| `evaluation/commerce/grader_v2/binding.json` | `e655eb0aafbb6b06b6746f6bbc8a3e62783c28037273f419fe7dc3f0618c7958` | 45705 |
| `evaluation/commerce/grader_v2/grader.py` | `1ed267e5bb7f8c15a6430da63d21caa3f3cfdf0863ff3d301d0313006ffcd06a` | 73692 |
| `evaluation/commerce/grader_v2/validate_grader.py` | `8c79cdaf8a48a589402e07e4b4d624f0fc61ff22692f67d3b9c60d32ef772bba` | 6581 |
| `evaluation/commerce/grader_v2/freeze_manifest.json` | `f68f452ed96c9bc171d4a23028dd1422b76134b983677128924ebc3d3ed3db79` | 14874 |
| `evaluation/commerce/grader_v2/freeze_manifest_gen.py` | `4f0124384a51580ddfa0e4c89c7a76c79cc2b616ca95011c89a79a1f33343fa9` | 9247 |
| `evaluation/commerce/grader_v2/column_shapes_evidence.json` | `0c3462c2fbc6d5ec2dc2f963ac4df8c04ff8e7a4fe1c47f4bb5860abf9246ffd` | 11345 |
| `evaluation/commerce/grader_v2/harness_resolution.json` | `352549b608a752cc4586d5c837b0a9dec7d1729538ce325e9bcbfb9da023165e` | 5602 |
| `evaluation/commerce/grader_v2/resolution.json` | `c905eea05cb2889a03c47d40b524168f88064edbe8942af08362919496790869` | 4878 |
| `evaluation/commerce/grader_v2/README.md` | `a3a8f9d8e656d53b4dce69b82cd4285330df44a4d3e24a54c143b9f0425f2c24` | 1912 |
| `evaluation/commerce/runner/run_formal40.py` | `387749972975929047527ebf9fb99f9ca0fef38237fb3cb23c27b39f327be1f5` | 18137 |
| `evaluation/commerce/runner/verify_projection_v1.py` | `fea23fe6c81cf0eb24a801188ce3a5cb4bbd007cf28a03c39a095ada60e7f772` | 7084 |
| `evaluation/commerce/runner/projection_sql_verification.json` | `5c1f55bbe493fb1bfaaa5c1c565de13c2346d0adb06cd7fb3497e9aad7f45309` | 3436 |
| `evaluation/commerce/harness/commerce_fault_harness.py` | `35e9891b8e7430d4050168636805c67649c587773c31acd26e75fd979f92248b` | 28287 |
| `evaluation/commerce/harness/harness_serve_entry.py` | `2ce95b505fe863b2b0d057eb1202f0576cf45bbed44fc75f2d0849b4ccc8f19a` | 3077 |
| `tests/commerce/test_report_surface_v1.py` | `a45d55f1860ba88e53a00067a7685461a6b3ab5b9315e3d4413ffd4abe8dfdbd` | 17402 |
| `tests/commerce/test_e2e_grader_offline.py` | `ee194a45acafd699f79ee1662db05df1c31cc48e2268457e906ca56cb13a3347` | 39894 |
| `tests/commerce/test_e2e_harness_guards.py` | `f40fca3fe9cb932244074b44806f5bdf529538af979c510316ae5bd49fdee990` | 4364 |
| `tests/commerce/test_e2e_runner_static.py` | `62c22b0a34029df50ebd5e0a9de952c7bdba5f9e4f131549f49ef1f8788e2581` | 4792 |
| `docs/implementation/M5-07/architecture_v2_cohort_v1.md` | `93206678fd276215e87525cd98520305385736e72d4cc836d24fed66c517c6a0` | 5053 |
| `docs/implementation/M5-07/commerce_cohort_v1_runbook.md` | `49d5d5a7f70df2ec17c74406b40641fd8043c19824d62d69b9cae495e1dd10cd` | 3937 |
| `docs/implementation/M5-07/prefreeze_cohort_plan.json` | `8542db0acb8cbd9efdb7654abbb027416173d43d9d2ad02fbd3ee9e020459656` | 11808 |
| `docs/implementation/M5-07/e2e_evaluation.json` | `e5950d10dd326a2212046c4bcfab3dfffedee4c77eafd0b4fd890a21458eccdd` | 92810 |
| `docs/implementation/M5-07/e2e_evaluation.md` | `32a1b53235d76558f91a4651299031d3f6e6858a0fa79905987267566c2e3556` | 4419 |
| `docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png` | `506029ba7c449f1ae0c161e5ac3298baf05184a337a91407ccc014856b4de867` | 262082 |
| `docs/implementation/M5-07/screenshots/projection_v1_ui_global_rate.png` | `1bbb0c3df3e6c01d45bae87179bc7356632cbf62205073cd0c15a6547985b789` | 276802 |
| `docs/implementation/M5-07/tools/gen_report_v4.py` | `ce269b77956860baa09cc721070227f5b356056cf4266c5780e29003a453965e` | 18043 |
| `docs/implementation/M5-07/tools/gen_report_v5.py` | `ef49e6fe89f22ca243192a01fed8fce6024504feabbdeb0b37241e3e1c3ecd4c` | 21043 |
| `docs/implementation/M5-07/tools/gen_e2e_evaluation_v1.py` | `d505e8e2fe0190a4eb1af268c80acfb05c78ac7e83d27529534e44f42f21df6e` | 7017 |
| `docs/implementation/M5-07/tools/emit_e2e_md_v1.py` | `562d126be40cb2e988c7d6029a7bda0cdedda76b1de1ac1bfdf92945f488f790` | 3686 |
| `docs/implementation/M5-07/tools/build_grader_v2.py` | `9db98547604ab7e2c3b6860512c64b3514353f52387bd4286a623f29e1cdd835` | 3673 |
| `docs/implementation/M5-07/tools/scans_v1.py` | `9190945171023daf02a2b4b222254926049b38209983448e0e9c7344459bef39` | 3936 |
| `docs/implementation/M5-07/superseded/runner_logopen_fix/evaluation__commerce__runner__run_formal40.py` | `87c3bfbe7c16c2e75dd7bc3a14d4b2a50c2aeacf05316ec57bc212f03b361c81` | 18155 |
| `docs/implementation/M5-07/superseded/runner_logopen_fix/evaluation__commerce__harness__commerce_fault_harness.py` | `dab475b8e19071e40a6f5ac318d3672fa573aa9e237b77aeda46d2f1ee608484` | 27701 |
| `docs/implementation/M5-07/superseded/pre_global_rate_fix/services__commerce_report_surface_v1.py` | `d41b38e8e51784b07b6da7319bff9a35b12c4243ab7ab1f95d8616ecf0e03f86` | 15740 |
| `docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__freeze_manifest.json` | `c366697b4fbddb77f4586be8944b0638a660ec4210d33aaba383655da68e7210` | 14089 |
| `docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py` | `9fee8a18bd30bdec684f1232ded7ce92c3b1755e87144cf22ff8e0d329478996` | 16686 |
| `docs/implementation/runtime/M5-07_freeze_adoption_v2.json` | `46482a16a3fd15a32b00fd951a29a1dbef03da7baba4e561e30e1055acbbbae0` | 1005 |
| `output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json` | `fbc1b126aaa4f5672d845474ed5ef5e1969a4dc8e10a8d7c1ee71d73744f309f` | 151521 |
| `output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json` | `28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad` | 79168 |
| `Temp/m5_07_formal_round1/diagnosis.json` | `646813bcd75cba2045347a4ba4f42b783719a3c0b5a80c4a637ff62facf02ae6` | 5472 |
| `Temp/m5_07_formal_round1/ui_formal_M01_monthly.png` | `6b3f88728cc3cd7c4bb81124fee70e03df449bb010631188900cc875a10fe211` | 170554 |
| `Temp/m5_07_formal_round1/ui_formal_L05_logistics_rate.png` | `87c7e412f1ac4497bf75296715ec51ae2cee18894d1eee986a8654b5009c5c23` | 278103 |
| `Temp/m5_07_formal_round1/aborted_r1_run_manifest.json` | `a9ad3ef65e2fb541ce05d6534e6524031c8bd23ad7be2ebb12456d4f3cd14ea6` | 3033 |
| `Temp/m5_07_formal_round1/adopted_freeze_manifest_23ed1309.json` | `23ed1309d3560da704118ac8eff4e5132676e76f22240e78b7c86c8939c28867` | 14874 |
| `Temp/m5_07_projection_preflight/implementation_preflight.json` | `0d1f9e5398f6c0bc058a3bc23f5c7302e02f51eba73a14ca8cd18e55018e4685` | 4917 |
| `Temp/m5_07_projection_preflight/rate_fix_preflight.json` | `f9342b6158b086c96c723f736a28fe735bea188c7999c9eda858d9e112d61149` | 3045 |

共 48 项；不绑定动态协调文件；无自指。

