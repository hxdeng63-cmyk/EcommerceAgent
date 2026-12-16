# M5-07 整改回合（v2）执行报告

- 生成（UTC）：2026-12-05T19:31:23+00:00；作者：整改生产集成作者（唯一 active repo writer；非审批者；不撤销他人修改；不递归派 Agent）
- 会话/职务：`session-c115d6a2-84c6-463e-acc9-8391cbc32f7a` / `hub-29-mxarvqq2`（glm-5.3-flash@yijing (tier=pro)）；原作者 4316 CLOSED5
- 授权：`docs/implementation/runtime/M5-07_repair_v2_authorization.json`（SHA 前16=`60eacac378d13de7…`）
- **ready_for_review=False**（作者非审批者；正式第二轮=FORBIDDEN（明令禁止；仅 dry-run 预检））

## 1. 诊断链基线（root 稳定快照）

- 负 review 稳定快照：`docs/implementation/runtime/M5-07_review1_negative_snapshot.json`（SHA 前16=`fc3b4f331aa3bc53…`；非当前 review 文件）
- 失败诊断：`Temp/m5_round1_failure_diagnosis/diagnosis.json`（SHA 前16=`54d6157b7722b0db…`）；判分诊断：`Temp/m5_round1_grading_diagnosis/diagnosis.json`（SHA 前16=`72e4609711fcc797…`）
- 首轮 f68f 冻结清单：本轮复核 **76 文件零漂移**

## 2. 新实现（全部新命名空间；已批面零字节改动）

### 2.1 通用规划策略 v2（真实 LLM，零规则 shortcut）

- prompt v2：`prompt/commerce/planner_system_v2.md`（注册自检 ok=True；logistics 核心统计集核验 ok=True）
- 两项公开产品策略：①M16 差评率缺省比较组（late/on_time 统计参照；用户明示过滤器逐项保全；相对时间/歧义仍 clarify；显式非法比较轴不被默认盖掉）②metrics_monthly per-intent 允许表（内嵌表与实际注册映射 failclosed 自检，不一致 PROMPT_REGISTRY_MISMATCH）
- 边界：默认仅经 prompt 文本由真实模型输出；无 NL 关键词 Python 构造 Plan；无事后静默补参；provider/model/预算/读超时=旧默认零改

### 2.2 grader_v3（候选 pro27 采纳 + 集成者唯一增改）

- 候选 16 SHA 全核 OK、候选自测 54/54 复现；拷入后唯一增改=`_check_chart_display_meta`（BF02/D6 裁决：截断 dataset 元数据必备核真；缺失/假声明=fail）
- 判据零变更：expected/阈值/eligibility/24 分母/R10 硬阻断/pinned_mandatory 全继承 v2；pending P1（M-02/M-03 Δshare 表分歧）留 root/审批者裁决

### 2.3 harness_v2 / runner_v2（候选 pro28 采纳 + 集成）

- 最终命名空间真实运行：run_id=`h2c1_20261205T191246Z`，6/6 pass，model_calls=0，shared_unchanged=True，exit=0（每 fault 独立 store+原 frozen 问句；F-07 真实 barrier 窗口 kill；F-08 A/B 独立实证；模型0 恒标记分列）
- runner_v2 dry-run 预检：`output/commerce/formalrun40_v2/r2_20261205T191411Z` ok=True exit=0；问句源 n=34（api_v1 binding=32 + grader_v3 pin 边界=2；故障/生命周期 6 例问句由 harness_v2 冻结表提供）；正式运行本回合禁止

## 3. 验证与证据（真实/模拟分列）

- 新单测 **46/46** exit 0；候选测试 54/54 复现；旧回归 39+20=**59/59** OK；validate_grader **423 检查 0 失败** exit 0
- f68f 首轮 76 文件零漂移；r1 旧评分 SHA 前16=`28ae8a89ffe9dab6…` 未动（官方 r1 成绩 4/24+7hard 原样保留）
- r1 重判诊断（仅诊断非成绩）：**9/24**；hard_block=['ACC-V-L-11', 'ACC-V-M-02', 'ACC-V-M-03', 'ACC-V-M-04', 'ACC-V-M-09']；M-02/03/04/09 保留灰区失败（r1 无元数据）；L-11 真实偏差保持；8 clarify pass=5、故障 1/8 维持 r1
- 开发问句真实 LLM 探针：run1 7/8（判据缺陷 P6）；run2 7/8（残留同源判据缺陷）；修正判据复核（0 新调用）**8/8**；真实 LLM 调用 19 次（run1=9+run2=10，全有界）；harness 模型0=0；探针 0 SQL/0 RAG

## 4. freeze manifest v3（新封存）

- `evaluation/commerce/grader_v3/freeze_manifest.json`：封存 **114 文件**/18 层（sealed_at=2026-12-05T19:26:15+00:00）；无自指；不绑动态状态；114/114 path 独立实算复核全符

## 5. 归档与不变量

- 旧 execution_report 原字节先归档：`superseded/pre_repair_v2/`（含 old→new 索引）；本报告为归档后新版本（JSON 权威，本 MD 同源渲染）
- 原 40 cases/expected/CSV/api_v1/oracle SHA 不变；原 V1/5 userdirty/旧服务/KB/pointer/activeB/指标契约未动；未重 ETL/未重载/未升级依赖或 provider/model；8765/8770/共享栈未停

## 6. 待 root/审批者

1. 机械采用新 freeze（evaluation/commerce/grader_v3/freeze_manifest.json）
2. P1 裁决：M-02/M-03 binding↔code Δshare 表分歧（候选保持 v2 原语义未自放宽）
3. 采用后派同会话执行正式第二轮 40（run_formal40_v2；新 run_id；已见回归非盲测）
4. review-1 同一独立审批者复审（flash 额度不可用时按用户原授权由全新独立 pro）

## 7. 关键产物索引（artifact_index 摘要；全量见 JSON 权威）

- `prompt/commerce/planner_system_v2.md` sha256 前16=`3b264223837bbc81…` bytes=5868
- `services/commerce_planner_policy_v2.py` sha256 前16=`b0b9b945f9bdcd5b…` bytes=7662
- `services/commerce_report_surface_v2.py` sha256 前16=`4e6804030b565a9e…` bytes=9813
- `scripts/smoke/commerce_api_serve_cohort_v2.py` sha256 前16=`0de18b9b5c5bae63…` bytes=2993
- `evaluation/commerce/grader_v3/grader.py` sha256 前16=`b5e155de472f399d…` bytes=83495
- `evaluation/commerce/grader_v3/binding.json` sha256 前16=`bb126c832de55fc4…` bytes=48811
- `evaluation/commerce/grader_v3/validate_grader.py` sha256 前16=`c86b9dbec438fa4d…` bytes=6673
- `evaluation/commerce/grader_v3/freeze_manifest_gen.py` sha256 前16=`7859bca7638ba9d4…` bytes=15079
- `evaluation/commerce/grader_v3/freeze_manifest.json` sha256 前16=`734dc2e9ebfffe7c…` bytes=23113
- `evaluation/commerce/grader_v3/column_shapes_evidence.json` sha256 前16=`0c3462c2fbc6d5ec…` bytes=11345
- `evaluation/commerce/grader_v3/harness_resolution.json` sha256 前16=`352549b608a752cc…` bytes=5602
- `evaluation/commerce/grader_v3/resolution.json` sha256 前16=`c905eea05cb2889a…` bytes=4878
- `evaluation/commerce/grader_v3/README.md` sha256 前16=`60a68950cefdfb5a…` bytes=1757
- `evaluation/commerce/grader_v3/results/diagnostic_r1_regrade_v3strict.json` sha256 前16=`0a8c227be48c225f…` bytes=80386
- `evaluation/commerce/harness_v2/commerce_fault_harness_v2.py` sha256 前16=`d894d6df8b8578e2…` bytes=48508
- `evaluation/commerce/harness_v2/harness_serve_entry_v2.py` sha256 前16=`ea033a467769ca96…` bytes=12686
- `evaluation/commerce/runner_v2/run_harness_v2.py` sha256 前16=`aae94279c5a23200…` bytes=12763
- `evaluation/commerce/runner_v2/run_formal40_v2.py` sha256 前16=`3ec3cd6888e9d113…` bytes=18566
- `evaluation/commerce/runner_v2/policy_v2_devprobe.py` sha256 前16=`4330e8b1624e9414…` bytes=10751
- `tests/commerce/test_commerce_policy_v2.py` sha256 前16=`f3972c32917792f4…` bytes=5475
- `tests/commerce/test_commerce_surface_v2.py` sha256 前16=`643667f9930b51ad…` bytes=8707
- `tests/commerce/test_grader_v3_mechfixes.py` sha256 前16=`861ec17b3b8a451b…` bytes=12057
- `docs/implementation/M5-07/commerce_cohort_v2_runbook.md` sha256 前16=`baad82cd32ebe37f…` bytes=5286
- `docs/implementation/M5-07/tools/gen_report_v6.py` sha256 前16=`06278b5a85447901…` bytes=33229
- `docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.json` sha256 前16=`16140506977aa403…` bytes=20359
- `docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.md` sha256 前16=`3ba0db9f4c74a57d…` bytes=12337
- `docs/implementation/M5-07/superseded/pre_repair_v2/superseded_index.json` sha256 前16=`c739b6263e7a2248…` bytes=992
- `output/commerce/harness_v2_preflight/h2c1_20261205T191246Z/run_manifest_v2.json` sha256 前16=`822e3281f16830df…` bytes=79833
- `output/commerce/formalrun40_v2/r2_20261205T191411Z/run_manifest.json` sha256 前16=`bfebadd73dd2e435…` bytes=3965
- `output/commerce/policy_v2_devprobe/20261205T192059Z/probe_result.json` sha256 前16=`7289e64c35d5449f…` bytes=19041
- `output/commerce/policy_v2_devprobe/20261205T192319Z/probe_result.json` sha256 前16=`bc75f938359a1515…` bytes=19002
- `output/commerce/policy_v2_devprobe/20261205T192319Z/recheck_with_corrected_criteria.json` sha256 前16=`a50fa13e730e053c…` bytes=4434

*本 MD 由 tools/gen_report_v6.py 从 execution_report.json 同一 JSON 机械渲染；生成时刻 2026-12-05T19:31:23+00:00。*
