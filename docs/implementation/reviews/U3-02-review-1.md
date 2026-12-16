# U3-02 独立审批（U3-02-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **4**（与 root 绑定一致）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，producer_actual_closed_turn **6**（候选3；候选1/2 已如实保留为被替代）
- 作者报告：`docs/implementation/U3-02/execution_report.json`
  SHA256 `0cc31fff132f7f8f8c54601bab40abbb5304d08b19c7e7cdb3162f4d515a000e`（与 root 绑定一致）
- 停写清单：`docs/implementation/runtime/U3-02_review_stopped_candidate3/manifest.json`
  SHA256 `d779ec6bba82f10bde977708aae4bb0a095ecf5abce2d5ef0d676067640d0d08`（一致）
- **判定：pass（无阻断项）**。机器可读版见同目录 `U3-02-review-1.json`。

## 实际动作与结果

1. **绑定与完整性链**：7 个演进源 + 3 个新工具/测试 + v3 证据文件 SHA 与停写清单逐一相符；candidate2→candidate3 **仅 fact_guard 变化**（`ec3da41c…→e192eda2…`）；`u3_gate.py` 整链 pass（645 保护 / 48 冻结 / 旧审批不变 / 授权演进对应 / 6 指纹存于授权归档）。
2. **离线回归**：U3-02 15 项 + U3-01 20 项共 35 项 OK（[unittest_rerun.log](Temp/u3_review/U3-02/unittest_rerun.log)）。
3. **root 两控制件复跑**：boundaries 3/3、noncohort 6/6（cohort 身份改指非 cohort 来源一律 `COHORT_SOURCE_DOMAIN_TAMPERED`，源指纹=当前 guard）。新时间戳输出，脚本与历史未改。
4. **独立集合/比率复算（真实 Doris 只读、自有 SQL）**：5495 / 8647 / 交集 3 / 并集 14139（恒等式成立）/ 三类并集 20436；`eligible=rated+unrated` 守恒；**M16 分母=rated 非 population**（union 1730/14052=0.1231，wg 747/5454=0.1370，three 2688/20303=0.1324），与作者 API 声明一致 → [independent_set_recompute.json](Temp/u3_review/U3-02/independent_set_recompute.json)。
5. **真实 SQLite**：A 会话 4 轮仅 3 任务，同语义第 3 轮复用 `ct_fa09e212…`、link `store_outcome=dedup_existing`，无新增 submit/worker/SQL；规范顺序稳定；换起始品类为不同任务但并集 SQL 相同（B2≡A2）；月份继承正常 → [sqlite_observation.json](Temp/u3_review/U3-02/sqlite_observation.json)。
6. **API 分型与 FactRef**：计数一律 `unit=count` 绑 `stats.cohort.*_orders`；M16 为 ratio、numerator/denominator 绑定计数字段，A2 分母=14052（非 14139）；categories/period/report_sha 随任务正确；页面中文标签区分 population 与 rated 分母。
7. **自选负向边界**（作者未覆盖）：对 A2 真实工件以当前 `verify_fact` 构造三类篡改——ratio 值=population 14139、计数绑错字段、类别集合替换——全部拒绝（基线 OK）→ [edge_negative_controls.json](Temp/u3_review/U3-02/edge_negative_controls.json)。
8. **guard v3 来源域收紧**：diff 审读（+13/-1，按 (metric_id, component) 身份进入 cohort 白名单核验，不回落通用验证）；作者重验工具复跑至我新目录：54 行（7 API 轮+2 页面轮）全部 pass 且改指非 cohort 全拒绝，为本轮新执行非复制 → [guard_revalidation.json](Temp/u3_review/U3-02/guard_revalidation/guard_revalidation.json)。
9. **无硬编码、接缝干净**：演进源无题面数字/品类对硬编码；Planner 适配仅经既有 `capability_context` 接缝追加通用集合能力说明并显式保留不支持项拒绝；无隐藏 LLM/重试/预算增加。
10. **SQL 指纹语义**：report `sql_refs[0].ref` 即完整语句文本且 token=sha256(文本)（无二次哈希）；模板 hash=`m4_stats_cohort.sql` SHA；bind2 源码绑定如实显示 v2 运行 guard 旧版、当前 guard 以同批真实工件重验（版本区分诚实）。

## 非阻断发现

- 类别替换的拒绝码为 `COHORT_SCOPE_INCOMPLETE`（scope 不完整）而非类别专属码——拒绝正确，码语义略宽。
- S1（州+月限定）未另写独立 SQL 复算（作者已申报）；以报告字段绑定 + 守卫 scope 完整性 + 守恒校验为准。

## 局限

- 未重发模型/浏览器请求：作者页面/API 原件完整、SQLite/报告/独立 Doris 复算与重验工具相互一致，符合任务条款。
- 候选3 未改业务/SQL/投影/UI，guard 新版以针对性真实工件重验覆盖；真实 Planner 9 轮运行于 guard 旧版已由作者如实申报并经源码绑定证实。
- full48 未跑、冻结 MT-04 fact_binding 静态形状 fail 保留，符合任务要求（不提前称 full48 通过）。

## 收尾

- 写入仅 `docs/implementation/reviews/U3-02-review-1.{json,md}` 与 `Temp/u3_review/U3-02/**`；未改生产、作者报告、旧审批/原48/保护645/root 台账。
- 本回合未起停服务（8772 未触碰）、未改全局模型、无数据库写操作。
- **verdict=pass，STOP WRITING，CLOSED** —— 待 root 核验后推进下一项。
