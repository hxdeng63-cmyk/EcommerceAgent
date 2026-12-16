# M5-03 复审报告（M5-03-review-3）

- verdict：**changes_requested**（权威=本 JSON，本 MD 同源机械生成）
- 审批者：独立原生 pro 后备（hub-15-mxa205m6 / session-8029bfdd-7458-48a5-8954-956a980ff0ab）；原 flash turn3 QUOTA 未写 review-3（原 job done 不构成复审通过）
- 审对象：execution_report.json **v4** sha `7415f7d4…`（110638B，本次独立实算=root 派发值）；review-2 原字节已保全 history/（a708fc92…/b90b2785…）

## 阻断（1 项）

- **RB1** artifact_index 绑定 root 动态协调文件 `m5_status.json` 且声明 SHA/bytes 已漂移（声明 50b0d96a…/14652B vs 当前实算 1f9abeea…/15888B，文件 mtime 晚于报告生成时刻；158 条中唯一机械对账失败条目，另违反禁绑动态协调文件契约）。最小修复=纯声明层：移除该条目或改绑不可变快照副本 → report_version 递增并归档 v4（7415f7d4…/4206dc51…）→ 重生成 publication_scan 绑定 → 全量复算预期全过。无代码/模型/ETL 变更，其余结论不受影响。

## 非阻断（4 项）

- **RN1** `repro_sourceD.json` 命名/归属标注不清（内容=修后行为、无运行时源 SHA 头；报告未据其作主张；建议随 RB1 顺带重命名或补标注）。
- **RN2**（沿承 review-2 N2，当前源未改）draft_with_repair 第 2 轮空正文回退第 1 轮正文再校验（L126-128）。
- **RN3**（沿承 review-2 N8，当前源未改）循环边界字面量 (1,2)、MAX_MODEL_ATTEMPTS 为声明性常量（L112/L26）；有界性已实测。
- **RN4**（沿承 review-2 N4，报告已保留）网关 ReadTimeout 可用性风险；本轮零新调用。

## checks

| id | name | result |
|---|---|---|
| R3-C01 | 审批者身份链与失败记录 | pass |
| R3-C02 | review-2 精确字节历史保全 | pass |
| R3-C03 | v4 报告身份/升版/归档链 | pass |
| R3-C04 | artifact_index 全量机械复算 | changes_requested |
| R3-C05 | 源 F 指纹与 E→F 差异面（授权范围核实） | pass |
| R3-C06 | 批次归属与不重标（A/B/C/D/E/F） | pass |
| R3-C07 | B2 独立复现（本审批者自建 36 项断言探针，源 F 离线 stub） | pass |
| R3-C08 | ROOT-M5-03-DATEWINDOW 闭合（含 root 审计证据保全与 SQL 谓词核对） | pass |
| R3-C09 | ROOT-M5-03-DATE-MARKERS 闭合 | pass |
| R3-C10 | 计数修复实测（同实例最小故障注入）+ 旧超时/重试边界 | pass |
| R3-C11 | trace 逐跑 source_fingerprints | pass |
| R3-C12 | 离线兼容 replay 可复现性与归属诚实 | pass |
| R3-C13 | 测试命令与退出码（本审批真实复跑）+ 验收隔离 | pass |
| R3-C14 | 未变证据 SHA 复用纪律（不重复全仓/无关调用） | pass |
| R3-C15 | turn6 零真实调用声明核实 | pass |
| R3-C16 | publication_scan / security_scan 绑定 | pass |
| R3-C17 | 报告 JSON/MD 同源一致 | pass |
| R3-C18 | 遗留非阻断项状态盘点（不静默丢项） | pass |

关键数字：artifact_index 复算 158 条=157 过/1 失配；源 F 八件 8/8 实算一致；E→F 差异=planner 端点语义族+flow 测试，其余五件 E=F=当前逐字节相同；本审批独立探针 35 过/0 败；replay 复跑字节一致（c14af7c8…）；107 测试 OK exit 0；02 层/KB/cases/prompts/M4 客户端及 review-2 探针产物全部 SHA 未变→既有结论复用；turn6 零真实模型/SQL/RAG 调用核实成立。

## fingerprints（44 项，程序化 ReadAllBytes→sha256 生成）

- `docs/implementation/M5-03/execution_report.json` → `7415f7d4b5b040523e10296265b66fae48b300095ce0f8f87f87fd6ad40882dc`
- `docs/implementation/M5-03/execution_report.md` → `4206dc51c36c22663ae1705c78a6b2127b60c132175b765aec3fbb6667fda9c1`
- `docs/implementation/M5-03/publication_scan.json` → `0674422047e7ca3289f073a2674a8a86a6c4219f562800abc91134f52790feef`
- `docs/implementation/M5-03/security_scan.json` → `30d0e2851d317daa02a67dcffc962c96b3b1cc2fbb97a92e8decd4ebc167ab98`
- `docs/implementation/M5-03/protocol_assessment.json` → `0b73e652c3b08791e0cee889a213f56db623db98bc3bfc359d5cf732ba0db0ce`
- `docs/implementation/M5-03/tools/gen_report_v4.py` → `ccf6a6d1d22f6c876954c12d08a1e6668d994d0226d5a5f3d172e7545e6cfd21`
- `docs/implementation/reviews/history/M5-03_review_2.json` → `a708fc921f623e2e8e2845a3d06f9348572ee3b207941d62f20f0fbc796b8022`
- `docs/implementation/reviews/history/M5-03_review_2.md` → `b90b2785253e50be48fc51b0c90506f92ac9794f32d554aa42e920e52f034b24`
- `agent/commerce/planner.py` → `795e39612738c06f401c1b4c782534f9d8bb24f43771d61ae8533519764227fe`
- `services/commerce_model.py` → `24b5dd73d57b3cd2d033cb0adf3db0681607510dc122228e8dab180be92dd43e`
- `agent/commerce/schemas.py` → `883c44ef5586ef4c2438849350d7b8b4aa76e92fc17f25479a890fa592768022`
- `agent/commerce/__init__.py` → `d33bf8e1777a76dd379bdb4fc98304a2f10521f951ba419c489e0e682fe6499f`
- `prompt/commerce/planner_system.md` → `3dc0aa1ac9607b75521341374c9ab6027c25fcfee632b2e4db4a2ce5095fb8f3`
- `scripts/smoke/commerce_question.py` → `be380cb17956cdea1772eb4033c5a4afb69f3fa7ae659a07a7504fce2e39183b`
- `tests/commerce/test_planner_flow.py` → `193c1a9291e982619f26796898a236d4eacd59718b8d6a5c73ab12cbbeb72140`
- `tests/commerce/test_planner_schemas.py` → `f2b7c274c319e5a11e815a9d75f26f149dc3e0328942aba2ee31bfe7e0442a08`
- `services/m4_llm_client.py` → `f259eb13335950bb291758a257d65ed312abdd8d092d4e414d006eabf14e4b51`
- `services/commerce_contracts.py` → `832f7103a9ed0d1f492fd2e95692582c94f88fdbbfbc1e264d5b15fc64edf583`
- `services/commerce_facade.py` → `1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8`
- `services/m4_query_filters.py` → `a62bf718f409d3c0e72e23cb34eb2a2018250e8dbc05dc9d9cfc26b7c7e8649c`
- `config/contracts/commerce_m5/query_plan.contract.json` → `24bd0c91f3a64fb9acbf669d1935340237882d38ba2635714861f11699709041`
- `evaluation/commerce/cases/development/cases.json` → `734546961765a714596030cddf893f72d0ea4f956ec41366bcd12511af889d51`
- `prompt/prompts.yml` → `bcb312815256ad4381336efd0fc96756ac0edcfd8ab5eb0f35f06a25044d5e97`
- `docs/implementation/M5-03/superseded/review2/execution_report.v1.json` → `1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc`
- `docs/implementation/M5-03/superseded/datewindow/execution_report.v2.json` → `a0c1cf7d112968f8f61e07e91016486d6f114305a629e8722e86cc75aaf291e1`
- `docs/implementation/M5-03/superseded/date-markers/execution_report.v3.json` → `8e34dbe33980a98de175c8708870e7d04daa83d247828346ac4d18fad8a9e12f`
- `docs/implementation/M5-03/superseded/date-markers/commerce_planner.sourceE.py` → `b97f78591b74d8e940c5f53cf10962c0380dec50e513df6a8649e83ecf8cc9cc`
- `docs/implementation/M5-03/superseded/datewindow/commerce_planner.sourceD.py` → `72b93c6e2274bc1c5a0c26a7e125bd3bf5ba7d65e488e2b536b955c13eb8cf17`
- `Temp/m5_date_marker_probe/result.json` → `1baa723cba156518837823af5483d165ff8db6e69a372063922d5b294581e970`
- `Temp/m5_date_anchor_audit/audit.json` → `76085eae192173bcb96ecf2995c19a7b5c3cfb7370440ab894570511a7b64440`
- `Temp/m5_date_anchor_audit/result.json` → `90245270d7f75da6fa2e59edb2135cce5e36b6141106d6760c4fc13761ab05d4`
- `Temp/m5_03_runs/turn5_source_E/DEV-M-01_exec/run/report.json` → `511056f040882a2fcdb8ec858d74e0fb60c2ffd70653ac6204a5b3e8b5490433`
- `Temp/m5_03_runs/turn5_source_E/DEV-M-01_exec/planner_trace.json` → `1706db877bd2ff853fcf2acd00e61b717052f1023761a13bb5305a38142b731e`
- `Temp/m5_03_runs/turn5_source_E/DEV-L-halfopen_window_exec/plan.json` → `6f6a822c4d766dd1fd64fd4f3e6af6c8ba424635a30f300e5b6944fd3a99a4bf`
- `Temp/m5_03_runs/turn5_source_E/DEV-L-halfopen_window_exec/run/report.json` → `42448aef931f9d9697133bd26bac6eaff876d15c6b36ba6df05f275b2195b905`
- `Temp/m5_03_runs/turn5_source_E/DEV-L-halfopen_window_exec/planner_trace.json` → `e552e587449858403ce05a5c8f03e03665d98836ab264cb9c455cf5b7c68849a`
- `Temp/m5_03_work/date_markers/replay_sourceF.json` → `c14af7c85a109bc32bd8b0c95b04776dca3e4e6a1121dfd369d4bbd397dc4400`
- `Temp/m5_03_work/date_markers/replay_sourceF.py` → `4b58ceb2a139abba9d5a24528bd93e77cdb0dcd98056d7b6b48e44238380474e`
- `Temp/m5_03_work/datewindow/repro_sourceD.json` → `0f0d400e4569a73fe66b2bd80b38602b732d156d2d33fc8ab7035f6fd75b6cc6`
- `docs/implementation/runtime/M5-03_pro_review_dispatch.json` → `e187a59aa591b7cf472652744992f06d2ff6848f23ff4b62d16d71bc0aed4ffd`
- `docs/implementation/runtime/M5-03_flash_rereview3_unavailable.json` → `580dd4ad8a0a9c6ec8c34333b55639638ca5d975c34472141177614f9eb20f51`
- `Temp/m5_03_pro_review3/probe_review3.py` → `cfce8685586872a6b72f79ca7bf64d7ad9c636521868d63ed9789248ad2a9b9b`
- `Temp/m5_03_pro_review3/probe_results.json` → `27de565e3ee15d6dbf5531ef5b3f14dadf2608a72a6f2b15076c638f2471f7ae`
- `Temp/m5_03_pro_review3/replay_author_saved.json` → `c14af7c85a109bc32bd8b0c95b04776dca3e4e6a1121dfd369d4bbd397dc4400`
