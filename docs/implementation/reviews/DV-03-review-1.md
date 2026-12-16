# DV-03 独立审批（DV-03-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **12**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **20**
- 报告：`docs/implementation/DV-03/execution_report.json`
  SHA256 `9c849445385c2ecfe24f31418ccaac71aa61f93ac647888b0de8dd482861dce5`
- 停写清单：`docs/implementation/runtime/DV-03_stopped_manifest.json`
  SHA256 `360ae56dccc23a5f7747715fc8aef0ca947833aec4ce9d1ed72a2d1ffe07ce39`——**1876 项逐一实算 0 缺漏**
- **判定：fail（1 项阻断）**。隔离演练机制本身核验通过；fail 由候选指向视图的 DWD 诊断列语义错误导致——正是 root 预警的「自比较掩盖」。**不批准生产切换。**

## 一、通过的部分

1. **新协调器边界**：`release_ext.py`（`3051d314…`）不复用旧编排入口（run_publish/run_recover/run_rollback/apply_switch/converge_closed/restore_from_journal/build_journal/plan_new_defs/_classify/bind_manifest 全部不调用）；`Namespace.rehearsal` 全名守卫（fullmatch `commerce_dw_dv03_rehearsal`）；production() 需显式调用；默认演练路径不可能写主库/已签收候选/active 状态。新写 `rewrite_to_target`（实测冻结 R6 对 live 四段引用只改写 10/43，属正当理由）。
2. **负向与恢复**：64/64 测试 OK（14 新增 + 50 回归）；attempts_kept 保留真实中断（run1a 进程死亡形态）、run1b 自动回退、run2a/2b 故障+重启恢复前进、run3a 显式回退、run3b 篡改备份拒绝收口、run3c 负向矩阵。
3. **演练库终态独立核验**：9 视图 raw SHOW CREATE SHA 与报告逐一相符且全部指向 active（follow 视图经主库传递属正确）；无视图指向 DV-02 候选；8 视图可读；`m4_v_review_evidence` 99,224/800/800；M16 99,441/98,673/14,494、M15 4.0864、M13 904/7288；演练 state gate=open(epoch9)、pointer 回 active、journal rolled_back。证据：[independent_rehearsal_checks.json](Temp/dv_review/DV-03/review1/independent_rehearsal_checks.json)。
4. **生产保留**：主库 9 视图定义与 DV-02 prebuild 逐视图相同；active_data_version 未变；DV-02 已签收 manifest/sidecar 未动（含于 1876 清单）。
5. **M4/KB 兼容**：corpus 身份重算=9b660bc6…、index 800 行内容 SHA active=候选（800:b1122c09…）、ID 映射逐行相同、无新 RAGFlow dataset——「内容可复用」结论有据；派生绑定与发布器联调仍未完成（作者如实申报）。
6. **root 预检已含**：d07 分类教训（run4→run5）、篡改备份自洽性、journal 目录/镜像回落、cur0/cur 混用——缺陷修复记录完整。

## 二、阻断发现

**DV-03-BLOCK-1：候选指向视图 `rep_review_score_dwd_max` 别名误绑新 D04 列（自比较掩盖）。**
- **证据**：演练 journal `plan.m4_v_order_scope.definition`（发布态新定义）含：
  `` `internal`.`commerce_dw_cand_g514423729791`.`o`.`rep_review_score` AS `rep_review_score_dwd_max` ``
  且全文无 `rep_review_score_max`；候选 `dwd_fact_order` 实列 = `rep_review_score`（新 D04 语义）/ `rep_review_score_max`（旧 MAX 诊断）。
- **根因**：`rewrite_to_target` 仅按库名改写 active live 定义；active dwd 的旧 MAX 列名恰为 `rep_review_score`，候选库同名列语义已改为 D04——纯库名改写无法发现该语义漂移（即 root 预警的「仅比较列名和物理库引用会漏掉表达式变化」实例）。
- **后果**：发布态经 M4 视图观察的 DWD-vs-D04 诊断恒 diff=0，掩盖语义差异；生产切换计划基于此演练，将带病发布。
- **退修要求**：
  1. 候选指向的 `m4_v_order_scope` 定义对诊断别名显式改读 `rep_review_score_max`；
  2. rewrite/plan 逻辑加断言：发布态定义必须含 `rep_review_score_max` 且诊断别名不得绑 `rep_review_score`；
  3. 补负向回归（发布态定义含该误绑即拒）；
  4. 修复后重演练 F1/F2（并把「经 M4 视图的 DWD-vs-D04 诊断对比」加入核验清单——本阻断正是因演练核验缺少该项而未暴露），更新 journal/报告。

## 三、非阻断发现

- 我首轮复算的 9 项视图 SHA 误报：报告 SHA 为 **raw SHOW CREATE** 口径（无归一化），按 raw 重算 9/9 相符；报告可注明口径。follow 视图（ads_v_sales_overview）引用主库视图属正确传递指向。
- 表达式级差异建议在分类器中对 WHERE/JOIN 文本差异做白名单外拒绝（本版以物理引用集合+定义 SHA 处理，未见实际漏判案例）。
- 三项 open question（D06 journal 共存、M4/KB 发布器联调归属、生产 CLI 包装）仍未决，属后续阶段；发布器联调未完成，KB/corpus/index 兼容结论仅限「内容可复用」。

## 局限

- 本审批不批准生产切换/激活；`production_switch_plan.json` 待审且受 BLOCK-1 影响。
- 基线沿用 DV-01/02 已核原件（SHA 引用）：DV-02 manifest/sidecar 与 DV-01 审批链经 1876 清单与独立核验确认未变。
- 写入仅 `docs/implementation/reviews/DV-03-review-1.{json,md}` 与 `Temp/dv_review/DV-03/review1/**`；只读 SQL/SHOW；未写库、未起停服务、未 commit、无凭据/PII 输出、未重放任何会写数据库的命令。

**verdict=fail，STOP WRITING，CLOSED** —— 交作者按 BLOCK-1 退修后复审。
