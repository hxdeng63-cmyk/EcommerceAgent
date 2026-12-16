# U1-04 执行报告 rev1（数字、证据与回复校验）

- 会话 `session-0ff5c6be…` 第 **14** 实际回合；前序：U1-03 已由同一独立 C（turn12，U1-03-review-2=`6b4a8aa8…` 实核一致）正式 PASS（4/8）。非自我批准。

## 交付（新增所有权面，既有 U1 模块零改动）

| 文件 | SHA256 | 内容 |
|---|---|---|
| [services/unified_fact_guard.py](services/unified_fact_guard.py) | `2b548827…8628` | **FactRef 字段级守卫**：metric_id/filters/period/unit/value/source_field/child_task_id/report_sha/display/claim_type 全绑定；对照真实磁盘 report.json 核验 SHA/task_id、定位器解析（rows 列名视图物化）、Decimal 精确数值（raw/4dp/2dp/×100 同源形态）、unit（logistics 报告显式 unit 字段 / monthly 规范单位表）、period/filters=报告自身口径（多月列表语义、group∈applied 集合）；KB/网页证据独立保存（entry_id/kb_version/effective_date 或 data_version 如实；url/retrieved_at/fetched_at 分字段）；classify_era 权威区分 2017-2018 同期 vs 现代 |
| [services/unified_response.py](services/unified_response.py) | `dc61c57f…cafa` | 核心数字区由已验证 FactRef+真实报告值直接生成（主 Agent 只写导读/串联/背景，永不进数字区）；主文扫描（指标关键词邻接未授权数字=改写企图拒；因果动词无因果证据=CORRELATION_AS_CAUSAL）；状态机 published/partial_failure/verification_failed（核心失败→数字区置空绝不以网络数填补；硬失败不可被覆盖）；verify_response 终检 |

**冻结件登记（未改）**：adoption=`1e506be2…`、freeze_manifest=`55def0f6…`、cases=`8fa0cede…`（正式 48 例/判据零改动，dev 单列）。

## 真实集成（14/14 全过，[real_integration_result.json](docs/implementation/U1-04/probes/evidence/real_integration_result.json)=`5019d293…`）

- **守恒**：真实磁盘报告字段级绑定全过——140844 六月三指标（856077.86/6099/140.36）、160050 七月三指标（867953.46/6159/140.92）、logistics late/on_time（0.6056/0.0938，报告显式 unit）、cohort m16（0.0999）、pair m10（-0.1243，dp4 同源形态）；
- **真实 KB**：commerce-m5-kb-v1 真实检索 → 证据独立保存（entry_id/data_version 如实）；
- **真实网页**：A5 113449 真实抓取持久化（URL/检索/抓取时间分字段；2016 页面=**modern_archive** 权威分类，不冒充同期）；
- **真实混合部分失败**：A5 113255 真实 research ReadTimeout + commerce 真实成功 → **partial_failure** 如实分列（commerce 可用经同一守卫核验），绝不包装全成功。

## 故障注入（12/12 全拦截，[fault_injection_result.json](docs/implementation/U1-04/probes/evidence/fault_injection_result.json)=`1dabde18…`；fixture 标注=真实报告副本上显式篡改）

改数→VALUE_TAMPERED；改筛选→FILTER_TAMPERED；改单位→UNIT_TAMPERED；改时期→PERIOD_TAMPERED；错 report_sha→REPORT_SHA_MISMATCH；错 child_task_id→TASK_ID_MISMATCH；错 source_field→WRONG_SOURCE_FIELD；缺来源→MISSING_SOURCE_FIELD；网络数补 SQL 失败→verification_failed+数字区置空；背景相关性伪装因果→CORRELATION_AS_CAUSAL；同期/现代误标→守卫权威分类拦截；未篡改基线→OK（守恒对照）。

## 收口

`u1_gate.py baseline` → `{"baseline": "pass", "protected_files": 645}` exit 0；U1-00..03 全部模块/645 保护/冻结 48 例零字节改动（本轮仅新增两文件+探针+报告）；HANDOFF/COMMANDER/U1_checklist/u1_status 未动；无 git/服务操作。

**ready_for_review = true**——真实结果守恒、篡改 100% 拦截、混合部分失败真实分母、背景与数据事实/同期与现代可区分全部实证。停写，结束 turn 14，待同一独立 Flash C 复审；不进 U1-05。
