# U3-03 独立审批（U3-03-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **5**（与 root 绑定一致）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，actual_closed_turn **7**
- 作者报告：`docs/implementation/U3-03/execution_report.json` SHA `25bf8227…6c84a`（与 root 绑定一致）；停写清单 SHA `1b7ad53a…1d72a`（一致）
- **判定：fail（3 项阻断，交作者退修；同一审批者后续复核）**。机器可读版见同目录 `U3-03-review-1.json`。

## 通过的部分（如实记录）

- 绑定/完整性：7 演进源 + 2 新工具与停写清单逐一相符；`u3_gate.py` pass（645/48/旧审批不变）。
- 回归：U3-03 10 项 + U3-02 15 项 + U3-01 20 项 = **45 项 OK**。
- 数字面（独立 Doris 只读复算，自有 SQL）：Top10 与 API 逐一相等（top1 health_beauty 1233131.72、share 0.0933 分母=完整总体 13221498.11，非 Top-N 之和）；M13 2017-11 = 904/7288/0.1240395170 → 4dp 0.1240。
- 混合轮（疑点3）：主答复保留**已验证研究事实**（每来源 fact 值/日期/事件期间/时间适用范围，非仅贴链接），与经营数字相互独立、不作因果；错误模型草稿（假路径/“未附带数值”）已降级 `model_narrative_draft` 未发布，作者如实申报——判为诚实降级，非阻断。
- 证据链：8774 已停（pid 23668）、8772 未触碰；A4 幂等复用任务；失败/部分尝试原件保留；生产源运行前后不变。

## 阻断发现（实证）

### U3-03-BLOCK-1：M13 无 component 的非 monthly 来源旁路
`services/unified_fact_guard.py` L183-184：`_verify_m13_binding` 对「无 component 且 source 非 `stats.monthly.*`」直接 `return None` 回落通用校验；L240-241 `_verify_cohort_binding` 又对 M13 身份整体跳过。
**强构造实证**：在含 cohort 块的 U3-02 真实报告上，`FactRef(m13_delivery_late_rate_naturaldays, 无 component, unit=ratio, value=0.1231, source_field=stats.cohort.m16_overall.rate_4dp)` → `verify_fact` 返回 **OK**（[m13_bypass_strong.json](Temp/u3_review/U3-03/m13_bypass_strong.json)）。M13 晚超时率可被「验证」绑定到 M16 差评率字段——直接违反任务关键边界第 11 条与审批项 2。
**退修要求**：M13 身份无论 component/指向何必须进 M13 白名单核验；非 `stats.monthly.executions[*].rows[r].<白名字段>` 定位一律显式拒绝；补回归（含值恰好匹配的 decoy/cohort 负向构造）。

### U3-03-BLOCK-2：额外过滤/日期范围仍被误判全期品类块
`is_full_period_category_block`（L121-135）仅排除 7 字符 YYYY-MM。实证：`{n:10, states:['SP']}` → true；`{n:10, window_start:'2018-04-30', window_end:'2018-05-08'}` → true（[root_concern_reproduction.json](Temp/u3_review/U3-03/root_concern_reproduction.json)）——违反审批项 1「额外日期范围/过滤」。
**退修要求**：收窄为 fixed_params 恰为文档化全期参数集（仅整数 n、无任何其它键）；任何额外键即不判全期、走诚实不可验证路径；补 states/window/嵌套月份回归。

### U3-03-BLOCK-3：执行报告证据语义错误「全部品类 1273 个」
独立复算 `ads_v_category_monthly_d07`：COUNT(\*)=**1273**（品类×月份行数）、COUNT(DISTINCT category)=**74**。作者 `independent_sql` 段「全部品类 1273 个」为语义错误（交付答文未出现 1273，仅文档层）。
**退修要求**：仅订正该句表述，不改旧原件其它内容。

## 非阻断

- 建议后续从已验证 fact 行确定性合成混合轮研究段落（本项不阻断）。
- 冻结 RT-03 fact_binding 形状不一致仍 fail 保留（未放宽，符合要求）。
- `ads_v_category_ranking` 视图口径与报告不同（top1 金额不同）——报告与 SQL_CATEGORY_FULL 月表聚合一致，选择正确。

## 局限与收尾

- 未重发模型/页面请求（作者原件完整一致，fail 基于守卫级实证）；零分母等分支仅控制性验证（作者已申报）。
- 写入仅 `docs/implementation/reviews/U3-03-review-1.{json,md}` 与 `Temp/u3_review/U3-03/**`；未改生产/作者报告/旧审批/645/48/root 台账；Doris 仅只读；未起停服务。
- **verdict=fail，STOP WRITING，CLOSED** —— 交作者退修；修复以新 namespace 重新交付后由 root 派本审批者 actual6 复审（将重验 BLOCK-1/2 负向构造与 BLOCK-3 订正）。
