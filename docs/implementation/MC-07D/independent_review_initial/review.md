# MC-07D 独立评审（review_id: MC-07D-review-1）
- verdict: **pass**（仅 MC-07D 新组件离线可装配图链 + 真实只读证据；不含默认 chat8/20、KB 兼容/发布、完整 V1）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=3）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=4，CLOSED 停写）
- 冻结锚：stopped_manifest 9ee69aed...99cde（301 件）；scope 3e6b12a6...d83be；execution_report 407736d6...c280a

## 一、冻结核验
- 3 冻结文件精确字节匹配；301 件 manifest 文件 + 95 immutable witnesses 全字节匹配；manifest 内 path/sha 引用零缺证；作者 MC-07D evidence_manifest 全部引用 64hex 且字节匹配（0 无效）。
- 旧锚保持：与 MC-07C scope 共有的 76 个见证文件 SHA 零冲突——645/managed 入口（agent/commerce/graph.py 6565899f…、unified_router、unified_runtime、commerce_facade）、旧 KB 指针（commerce_knowledge）、readonly20 后端（query20/registry20 五件）全部未改；旧数值/800 证据按相同 SHA 复用，未重跑 9CSV/5391 M19 行集/旧 32/67/48 套件。

## 二、新链真实可达路由（非仅列 20/非旧双链）
- build_metric_graph 真实 StateGraph compile：START→planner(旧 planner_node 复用+MetricPlannerRouter)→sql→analysis→validate→report→END；经旧 run_commerce_graph(app=新编译图, planner=新路由, fns=受控装配) 运行，checkpointer/thread_id/observer/cancel_check/out_dir/task_id/record 协议逐透传；旧入口零改动（ witnessed SHA 相等 + 作者轻量回归亦断言旧图模块 SHA）。
- **10 次真实 Doris 只读图链运行**（M01 月/M07/M05/M10 2018-06/M10 2016-09 真实 NULL/M11 月/M11 category=UNKNOWN/M18/M19 theme_share/M19 coverage）：每次 complete_verified，node_sequence=planner→sql→analysis→validate→report，每次恰 1 次真实建连，rows 与同参已签 query20 精确相等，plan↔envelope↔surface params 三方精确（M19 补默认 params 后亦精确），facts 267/267 全过，8 类 artifacts（plan/decision/events/trace/report/charts/report.md/graph_structure）齐备。
- 指标细节：M07=取消率比值（18/6167，非分布）；M10 基期 2018-05 comparable+policy 标注，2016-09 missing_prev_month 真实 NULL→fact 声明 null 通过、伪造 0 被拒；M11 category=UNKNOWN 仅筛 1 行、分母恒 856077.86；M18 scalar 4 支付行 numerator_amount/denominator_amount 完整、份额和=1.0；M19 coverage 在 coverage 键 rows=0（278/2672/0.10404191616766467==MC-07C 已签）、rules_v2 only 无 gold、多标签和 1.0683453237410072==MC-07C 已签（>1 合法）。

## 三、字节 pin 与篡改拒绝
- 桥以 MC-07C 正式 root adoption（9e099678…）为信任根：adoption 文件 SHA==常量、其 source_sha256_map==常量、5 个 registry/query/config/test 源实际字节==常量（三方一致，且与 MC-07D manifest 同值）；再经已签 load_registry20 三方核对；不读 MC_ROOT_NEXT（仅 docstring 声明）。
- 隔离副本（我 cwd f/）8 例：pristine 通过；query20.py 漂移/未知参数注入/单位篡改/adoption 自称 map 篡改/plan registry_sha 不符/plan 形状非法 → 全部连接前 BINDING_DRIFT/PLAN_SHAPE_INVALID 拒绝且 **factory=0**。其中未知参数注入再次证实 MC-07C loader 缺口仍在（loader 单独放过）而新链 pin 在连接前拦截——新链收紧≠原源码已修（NB-1）。

## 四、planner/预算（受控传输，合成标注，零 HTTP）
- MetricPlannerRouter 消费传入的同一 execution-owner BoundedChargedCommerceModel（router.model is 注入对象；identity 入 trace；不自建 CommerceModel；无 httpx/requests）。
- 11 例：显式请求确定性解析零模型零扣账；同模型经真实 _call_once 计费路径扣 1 次（受控传输）；repair 有界（全新 child ≤2 次尝试）；同 child 第 3 次 HTTP 前拒绝零传输；chat_total=0 预算与合成 deadline 均在 before_request/charge（HTTP 前）拒绝并显式 failed（BUDGET_EXHAUSTED/DEADLINE_EXCEEDED）；SQL/库/表/路径不入结构化字段（question_raw 原样回显为设计）；model_override 透传；model 必需/鸭子类型校验；取消在模型前抛 CommerceCancelled；非注册问题 unsupported/可委托旧 planner 零扣账。**真实 LLM 连通未测，如实保留。**

## 五、取消/检查点/线程
- cancel@sql：factory=0、零 SQL、无 report.json、node_sequence=[planner]；cancel@report：报告写盘被阻（合成工厂，明确标注）。共享 checkpoint 双线程隔离（task_id/report_id 独立）；我的 checkpoint 副本经同一新 app 重开成功（10 次真实运行 own+copy 全过）；observer 事件序 planner→sql→analysis→validate→report 且 sql_ok/validate_ok/report_ok 在场。

## 六、FactRef 投影与专用校验器
- 正向：project_metric_facts 从真实 report.json（load_report SHA/task 双核）投影，10 份报告 267 个事实全部验证通过；逐行逐组件 locator（M18 rows[0..3]×3 字段、M19 8 主题身份绑定）——非一律 rows[0]；真实 M10 NULL 以字面 null 通过。
- 负向 22 例全部以预期码拒绝：VALUE_TAMPERED/NULL_AS_VALUE/NULL_DECLARED_FOR_VALUE/METRIC_IDENTITY_MISMATCH/UNIT_MISMATCH/COMPONENT_FIELD_MISMATCH/LOCATOR_ROW_INDEX_REQUIRED/BAD_LOCATOR/LOCATOR_INDEX_MISSING/PERIOD_MISMATCH/FILTER_NOT_ALLOWED/FILTER_MISMATCH/REPORT_SHA_MISMATCH/TASK_ID_MISMATCH(存在文件跨任务)/WRONG_CHILD_TASK_ID(缺失)/CLAIM_TYPE_NOT_ALLOWED/DISPLAY_NOT_ALLOWED/CATEGORY_MISMATCH/CATEGORY_NOT_ALLOWED/PARENT_IDENTITY_MISMATCH/REGISTRY_SHA_MISMATCH/BACKEND_SOURCE_MISMATCH/SURFACE_IDENTITY_INVALID/PROVENANCE_NOT_CONSERVED/M19_BINDING_MISMATCH（后 6 类用明确标注的合成副本）。
- dispatch 纯函数接缝：metric_surface_v1.*→专用校验器，其余→旧 verify_fact 原样（不绕开）；**不宣称默认 compose_response 已接入**（新文件 0 代码引用，旧 runtime/guard 字节未动）。
- 图内 validate 负向：clean 面/plan 窗口/envelope params/registry 漂移/展示百分比/M19 coverage 篡改按预期拒绝；**发现 NB-3**：surface.m19.source/m10.policy 描述块未被守恒校验（数值与上游权威不受影响）。

## 七、作者测试与终态
- 作者 22 个新测试（集成 15 + guard 7）FIXTURE 进程内改到我 cwd f/ 后 22/22 通过（设计零 HTTP/零真实 DB；未运行旧大套件）。
- 终态完整性：E: 冻结 3+301+95=**399 项全部未变**；本次全部写入限定 mc07d_review_v1/**（短目录 f/o 规避 MAX_PATH，未越界）。

## 八、结论与边界
- blocking_findings：无。non_blocking：NB-1（MC-07C loader 缺口未修、新链 pin 拦截）、NB-2（MC-07C 作者 manifest 坏引用仍在）、NB-3（validate 未守恒 surface.m19/m10 描述块）。
- local_default_metric_coverage=8/20；default_chat20_implemented=false；runtime_compatibility_approved=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false。
- 只签实际新组件/离线 draft；遇阻据实披露未替作者改代码。root 签收后推进。
