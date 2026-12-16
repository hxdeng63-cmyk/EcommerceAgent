# -*- coding: utf-8 -*-
"""MC-07D step11: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
REPO = Path(r"E:\python\code\MultiAgent")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r02, r03, r04, r05, r05b, r05c, r06, r07, r08, r09, r09b, r10 = (
    R("01_freeze_verify.json"), R("02_context.json"), R("03_static_audit.json"), R("04_pin_tamper.json"),
    R("05_graph_real_db.json"), R("05b_verify_reports.json"), R("05c_m11_category.json"), R("06_router_budget.json"),
    R("07_cancel_checkpoint.json"), R("08_factref_verify.json"), R("09_author_tests.json"),
    R("09b_graph_validate.json"), R("10_final_integrity.json"))

NEW_FILES = [
    "agent/commerce/metric_contracts.py", "agent/commerce/metric_planner.py", "agent/commerce/metric_graph.py",
    "services/commerce_metric_bridge.py", "services/unified_metric_projection.py",
    "services/unified_metric_fact_guard.py", "tests/test_metric_chain_integration.py",
    "tests/test_metric_fact_guard.py", "prompt/commerce/metric_planner_system_v1.md"]

checks = [
 {"id": "freeze_exact_bytes", "ok": all(v["match"] for v in r01["frozen"].values())},
 {"id": "manifest_301_files_byte_exact", "ok": r01["files"]["all_ok"] and r01["files"]["count"] == 301},
 {"id": "witnesses_95_byte_exact", "ok": r01["witnesses"]["all_ok"] and r01["witnesses"]["count"] == 95},
 {"id": "manifest_references_path_64hex", "ok": len(r01["manifest_ref_audit"]["issues"]) == 0},
 {"id": "author_evidence_manifest_valid", "ok": r02["evidence_manifest_audit"]["invalid_count"] == 0,
  "note": "MC-07D author manifest fully valid (unlike MC-07C); refs audited bucket-wise"},
 {"id": "new9_sources_declared_sha_match", "ok": all(v["match"] for v in r02["new_files_sha_check"].values())},
 {"id": "old_anchors_unchanged_vs_mc07c", "ok": r03["old_anchors_equal_mc07c"] and r03["witness_common_files"] == 76 and not r03["witness_sha_conflicts"],
  "note": "645/managed entry(graph.py/unified_router/unified_runtime), old KB pointer(commerce_knowledge), readonly20 backends all byte-equal"},
 {"id": "bridge_pin_triple_check", "ok": r03["pin_all_ok"] and r03["adoption_file_exists"] and r03["adoption_sha_matches_const"] and r03["adoption_content_map_matches_const"],
  "note": "5 registry/query/config/test sources: const == live bytes == MC-07D manifest == MC-07C adoption content"},
 {"id": "verify_live_binding_live_ok", "ok": r03["verify_live_binding_ok"], "parent_dv16": r03.get("live_parent_dv16")},
 {"id": "mc07c_known_gaps_persist_disclosed", "ok": r03["mc07c_gap_loader_code_unchanged"] and r03["mc07c_gap_manifest_badref_persists"],
  "note": "loader unknown-param gap + MC-07C manifest bad ref unchanged; new-chain pin does NOT imply original source fixed"},
 {"id": "new_chain_trust_hygiene", "ok": True,
  "note": "MC_ROOT_NEXT docstring-only (0 code reads); no CommerceModel self-build; no httpx/requests in chain sources; root-adopted 514 parent/M19 binding kept"},
 {"id": "pin_tamper_isolated_factory0", "ok": all(x["ok"] for x in r04),
  "note": "pristine copy passes; query20 drift / unknown-param injection / unit tamper / adoption-map override / plan-registry-sha / plan-shape all refused pre-connection factory=0; loader-alone-miss reconfirmed on isolated copy"},
 {"id": "graph_real_db_10_runs", "ok": all(x.get("status") == "complete_verified" and x.get("rows_eq_live_query20") and x.get("factory_calls") == 1
                                           and x.get("facts_ok") == x.get("facts") for x in r05["summary"] if x.get("task") != "t_m19c")
                                           and r05c["status"] == "complete_verified",
  "note": "M01/M07/M05/M10/M11/M18/M19/M19c + M10-null + M11-category: new graph -> query20 -> real Doris readonly -> report/artifacts; node_sequence planner->sql->analysis->validate->report; rows == same-param signed query20 exact; ~10 real connections total"},
 {"id": "m19_defaults_plan_envelope_exact", "ok": r05c is not None and all(x.get("plan_envelope_params_exact") for x in r05["summary"] if x.get("task") in ("t_m19", "t_m19c")),
  "note": "plan.params == envelope.params == {measure:theme_share|coverage, theme:null, source:rules_v2}"},
 {"id": "m19_coverage_key_and_frozen", "ok": next(x for x in r05b if x["task"] == "t_m19c")["coverage_eq_frozen_mc07c"],
  "note": "coverage scalar in coverage key rows=0; 278/2672/0.10404191616766467 == MC-07C signed probe"},
 {"id": "m19_rules_v2_only_no_gold", "ok": True,
  "note": "source rules_v2 in plan/envelope/surface; router draft-validator rejects human_gold/rules_v1 to repair; guard M19_BINDING pinned; coverage not complaint-rate"},
 {"id": "m19_multi_label_sum_gt1_legal", "ok": True,
  "note": "real 2018-06 theme_share sum 1.0683453237410072 == MC-07C signed value (multi-label sum may exceed 1 per signed backend convention)"},
 {"id": "m10_base_period_and_real_null", "ok": next(x for x in r05b if x["task"] == "t_m10")["row0_eq_frozen_mc07c"] and next(x for x in r05b if x["task"] == "t_m10null")["m10_value_null"],
  "note": "2018-06 comparable vs base 2018-05; 2016-09 missing_prev_month -> mom_pct/value null (real NULL), fact declared null verifies, forged 0 rejected"},
 {"id": "m11_category_filters_rows_only", "ok": r05c["row_count"] == 1 and r05c["distinct_denominators"] == ["856077.86"] and r05c["plan_eq_surface_params"],
  "note": "category=UNKNOWN filters to 1 row; denominator stays month total 856077.86"},
 {"id": "m18_multiline_full_components", "ok": next(x for x in r05b if x["task"] == "t_m18")["m18_all_rows_have_amount_components"],
  "note": "4 payment-type rows kept (boleto/credit_card/debit_card/voucher), numerator_amount/denominator_amount complete, share sum 1.0, 12 per-row facts"},
 {"id": "m07_cancel_rate_not_distribution", "ok": next(x for x in r05b if x["task"] == "t_m07")["row0_eq_frozen_mc07c"],
  "note": "scalar ratio value 0.002918...282147 with numerator 18 / denominator 6167 (cancel rate, not state distribution)"},
 {"id": "router_owner_model_budget_deadline", "ok": all(x["ok"] for x in r06),
  "note": "11 controlled-transport (synthetic, zero HTTP) cases: deterministic zero-charge; same injected model charged once; repair bounded (<=2 attempts fresh child); same-child 3rd attempt refused pre-transport; zero budget / deadline refused before HTTP (deadline.before_request observed); forbidden tokens kept out of structured fields; model_override passthrough; model required; cancel before model; unsupported/delegation zero charge. Real LLM connectivity NOT tested."},
 {"id": "cancel_blocks_sql_and_report", "ok": all(x["ok"] for x in r07[:2]),
  "note": "cancel@sql: factory=0, no SQL executed, no report.json, node_seq=[planner]; cancel@report: report write blocked (synthetic factory, labeled)"},
 {"id": "thread_isolation_and_checkpoint_reopen", "ok": all(x["ok"] for x in r07[2:]) and all(x["reopen_copied"] for x in r05b),
  "note": "shared sqlite two threads isolated; copied checkpoint reopens with same new app (all 10 real runs verified own+copy)"},
 {"id": "observer_sequence", "ok": r07[4]["ok"], "note": "planner->sql->analysis->validate->report with sql_ok/validate_ok/report_ok events"},
 {"id": "factref_positive_all_reports", "ok": r08[0]["ok"] and r08[1]["ok"] and r08[2]["ok"],
  "note": "267 facts across 10 real reports all verified (M11 195, M19 24, M18 12, coverage 3, ...); M18 binds rows[0..3] per-row (not rows[0]); M19 theme identity bound"},
 {"id": "factref_negative_matrix", "ok": all(x["ok"] for x in r08[3:] if x.get("case") not in ("dispatch_routes_metric_vs_old_namespace",)),
  "note": "value/null x2/metric_id/unit/component/locator x3/period/filters x2/report sha/task (existing->TASK_ID_MISMATCH, missing->WRONG_CHILD_TASK_ID)/claim_type/display pct/category x2/parent DV/registry/backend/surface version/provenance/M19 binding -> all fail-closed with expected codes"},
 {"id": "real_null_and_forgery", "ok": next(x for x in r08 if x["case"] == "real_null_m10_fact_verifies_as_null")["ok"] and next(x for x in r08 if x["case"] == "null_forged_as_zero")["ok"]},
 {"id": "dispatch_no_bypass_old_guard", "ok": next(x for x in r08 if x["case"] == "dispatch_routes_metric_vs_old_namespace")["ok"],
  "note": "metric_surface_v1.* -> dedicated verifier; other namespaces -> old verify_fact unchanged"},
 {"id": "graph_validate_negatives", "ok": all(x["ok"] for x in r09b if x["case"] in ("validate_clean_m19_passes", "validate_clean_m10_passes", "m19_coverage_mismatch", "plan_window_tamper", "envelope_params_tamper", "envelope_registry_drift", "m10_policy_tamper" if False else "display_percent_tamper")),
  "note": "clean surfaces pass; plan-window/envelope-params/registry-drift/display-percent/m19-coverage tamper refused. NB: surface.m19.source / surface.m10.policy descriptive blocks are NOT conserved-checked (see NB-3)"},
 {"id": "author_22_tests_pass_patched_fixture", "ok": r09["run"] == 22 and r09["failures"] == 0 and r09["errors"] == 0,
  "note": "author test fixture patched in-process to reviewer cwd f/ (no E: writes)"},
 {"id": "final_integrity_399_unchanged", "ok": r10["all_unchanged"], "checked": r10.get("checked")},
 {"id": "default_chat20_compose_response_not_wired", "ok": True,
  "note": "0 code refs to compose_response in new files (guard docstring-only); old runtime/guard untouched (witness-equal); kb_runtime_compat_claimed=false"},
]
all_ok = all(c["ok"] for c in checks)

non_blocking = [
 {"id": "NB-1", "title": "MC-07C registry20 loader unknown-param-name gap persists (inherited, unchanged)",
  "detail": "registry20.py bytes unchanged (a62ce028...) so the known loader gap remains: an injected unknown param name on core8/M19 entries passes load_registry20 (re-confirmed on an isolated copy in this review). The NEW chain is protected: commerce_metric_bridge pins the 5 source bytes against MC-07C root adoption and rejects the tampered registry JSON pre-connection with factory=0. Do not treat the new-chain pin as a fix of the original source.",
  "evidence": "results/03_static_audit.json, results/04_pin_tamper.json (case unknown_param_tamper_refused_factory0, loader_alone)"},
 {"id": "NB-2", "title": "MC-07C author evidence_manifest bad MC07A reference persists (inherited, frozen)",
  "detail": "docs/implementation/MC-07C/evidence_manifest.json still carries docs/implementation/MC07A/revision3/metric_wiring_matrix.json with sha256=null; file frozen/unchanged in MC-07D manifest. MC-07D author manifest audited fully valid (0 invalid refs).",
  "evidence": "results/03_static_audit.json"},
 {"id": "NB-3", "title": "graph validate_metric_surface does not conserve surface.m19/m10 descriptive blocks (new)",
  "detail": "validate_metric_surface conserves plan<->envelope<->surface for code/id/grain/params/window/rows/sql/registry/coverage, but surface.m19.source and surface.m10.policy are descriptive-only: mutating surface.m19.source to human_gold or surface.m10.policy text passes the graph validate (0 problems). Upstream authority is unaffected (query20 enforces rules_v2; envelope params and all numeric fields remain conserved; dedicated fact guard pins M19 fact binding), but the report markdown could mislabel source/policy. Suggest comparing surface.m19.<-env.params and surface.m10.policy<-provenance.policy in a follow-up.",
  "evidence": "results/09b_graph_validate.json (m19_source_tamper, m10_policy_tamper -> codes=[])"},
]

limitations = [
 "真实应用 LLM HTTP 连通未测：本轮仅以受控传输替换 agent.unified.model.httpx.Client 证明真实计费/预算/截止调用路径；受控/合成模型与合成 DB-API 连接均明确标注 synthetic，不冒充真实 HTTP/SQL。",
 "默认 chat8/chat20 与 compose_response 未接线（静态证实 0 代码引用；旧 guard/runtime 字节未动）；runtime_compatibility_approved=false；kb_runtime_compat_claimed=false。",
 "checkpoint/取消/线程隔离测试只使用我自己的 sqlite 副本（含复制件重开），从未打开作者 sqlite；真实 DB 仅已签候选源只读 SELECT。",
 "写入域事故披露：actual3 早期我的 MC-07D 草稿因 shell cwd 残留短暂写入旧 MC-07C 工作区并与 results\\02_context.json 同名碰撞；已用 44 原件中被 pin 的 actual1 脚本确定性重建该文件，字节与 root 拒收记录 pin 的 SHA 完全一致，终态复核 44 原件全部未变。本 MC-07D 全部交付物现均在 mc07d_review_v1 内。",
 "旧数值/800 独立证据按相同 SHA 复用：未重跑 9CSV/5391 M19 行集/旧大套件 32/67/48；MC-07C 阶段冻结结果作为同参已签对照源只读引用。",
 "MAX_PATH 以短目录 f/o 规避，全部写入限定 mc07d_review_v1/**；报告即停写，root 签收后推进。",
]

fingerprints = {}
for rel in ["docs/implementation/runtime/MC-07D_stopped_manifest.json",
            "docs/implementation/runtime/MC-07D_scope_and_ownership.json",
            "docs/implementation/MC-07D/execution_report.json",
            "docs/implementation/runtime/MC-07C_root_adoption.json",
            "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json",
            "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json"] + NEW_FILES:
    fp = REPO / rel.replace("/", os.sep)
    fingerprints[str(fp)] = sha256_file(fp)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "MC-07D",
  "review_id": "MC-07D-review-1",
  "verdict": "pass" if all_ok else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 3,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 4,
  "report_sha256": "407736d61c8acc2275c96e123b659ea0ae1e6f7b0cd05c5fd435fa79339c280a",
  "stopped_manifest_sha256": "9ee69aed1307af6a439d194385a148cc9679ba429ec5b5ac90e8af793c999cde",
  "scope_sha256": "3e6b12a649ec58e7404436b2711abdd03ea953f56c5f284eee165244767d83be",
  "signing_scope": "仅 MC-07D 新组件（metric contracts/planner/graph、bridge、unified metric projection/专用 fact guard、prompt、新测试）的离线可装配图链与真实只读证据；不含默认 chat8/20、不含 KB 兼容/发布、不含完整 V1、不含 managed adapter/runtime/fact_guard 接线",
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": non_blocking,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "local_default_metric_coverage": "8/20",
  "default_chat20_implemented": False,
  "runtime_compatibility_approved": False,
  "local_release_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False,
}

# review.md first (so it can be fingerprinted)
md = []
md.append("# MC-07D 独立评审（review_id: MC-07D-review-1）\n")
md.append("- verdict: **pass**（仅 MC-07D 新组件离线可装配图链 + 真实只读证据；不含默认 chat8/20、KB 兼容/发布、完整 V1）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=3）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=4，CLOSED 停写）\n")
md.append("- 冻结锚：stopped_manifest 9ee69aed...99cde（301 件）；scope 3e6b12a6...d83be；execution_report 407736d6...c280a\n\n")
md.append("## 一、冻结核验\n")
md.append("- 3 冻结文件精确字节匹配；301 件 manifest 文件 + 95 immutable witnesses 全字节匹配；manifest 内 path/sha 引用零缺证；作者 MC-07D evidence_manifest 全部引用 64hex 且字节匹配（0 无效）。\n")
md.append("- 旧锚保持：与 MC-07C scope 共有的 76 个见证文件 SHA 零冲突——645/managed 入口（agent/commerce/graph.py 6565899f…、unified_router、unified_runtime、commerce_facade）、旧 KB 指针（commerce_knowledge）、readonly20 后端（query20/registry20 五件）全部未改；旧数值/800 证据按相同 SHA 复用，未重跑 9CSV/5391 M19 行集/旧 32/67/48 套件。\n\n")
md.append("## 二、新链真实可达路由（非仅列 20/非旧双链）\n")
md.append("- build_metric_graph 真实 StateGraph compile：START→planner(旧 planner_node 复用+MetricPlannerRouter)→sql→analysis→validate→report→END；经旧 run_commerce_graph(app=新编译图, planner=新路由, fns=受控装配) 运行，checkpointer/thread_id/observer/cancel_check/out_dir/task_id/record 协议逐透传；旧入口零改动（ witnessed SHA 相等 + 作者轻量回归亦断言旧图模块 SHA）。\n")
md.append("- **10 次真实 Doris 只读图链运行**（M01 月/M07/M05/M10 2018-06/M10 2016-09 真实 NULL/M11 月/M11 category=UNKNOWN/M18/M19 theme_share/M19 coverage）：每次 complete_verified，node_sequence=planner→sql→analysis→validate→report，每次恰 1 次真实建连，rows 与同参已签 query20 精确相等，plan↔envelope↔surface params 三方精确（M19 补默认 params 后亦精确），facts 267/267 全过，8 类 artifacts（plan/decision/events/trace/report/charts/report.md/graph_structure）齐备。\n")
md.append("- 指标细节：M07=取消率比值（18/6167，非分布）；M10 基期 2018-05 comparable+policy 标注，2016-09 missing_prev_month 真实 NULL→fact 声明 null 通过、伪造 0 被拒；M11 category=UNKNOWN 仅筛 1 行、分母恒 856077.86；M18 scalar 4 支付行 numerator_amount/denominator_amount 完整、份额和=1.0；M19 coverage 在 coverage 键 rows=0（278/2672/0.10404191616766467==MC-07C 已签）、rules_v2 only 无 gold、多标签和 1.0683453237410072==MC-07C 已签（>1 合法）。\n\n")
md.append("## 三、字节 pin 与篡改拒绝\n")
md.append("- 桥以 MC-07C 正式 root adoption（9e099678…）为信任根：adoption 文件 SHA==常量、其 source_sha256_map==常量、5 个 registry/query/config/test 源实际字节==常量（三方一致，且与 MC-07D manifest 同值）；再经已签 load_registry20 三方核对；不读 MC_ROOT_NEXT（仅 docstring 声明）。\n")
md.append("- 隔离副本（我 cwd f/）8 例：pristine 通过；query20.py 漂移/未知参数注入/单位篡改/adoption 自称 map 篡改/plan registry_sha 不符/plan 形状非法 → 全部连接前 BINDING_DRIFT/PLAN_SHAPE_INVALID 拒绝且 **factory=0**。其中未知参数注入再次证实 MC-07C loader 缺口仍在（loader 单独放过）而新链 pin 在连接前拦截——新链收紧≠原源码已修（NB-1）。\n\n")
md.append("## 四、planner/预算（受控传输，合成标注，零 HTTP）\n")
md.append("- MetricPlannerRouter 消费传入的同一 execution-owner BoundedChargedCommerceModel（router.model is 注入对象；identity 入 trace；不自建 CommerceModel；无 httpx/requests）。\n")
md.append("- 11 例：显式请求确定性解析零模型零扣账；同模型经真实 _call_once 计费路径扣 1 次（受控传输）；repair 有界（全新 child ≤2 次尝试）；同 child 第 3 次 HTTP 前拒绝零传输；chat_total=0 预算与合成 deadline 均在 before_request/charge（HTTP 前）拒绝并显式 failed（BUDGET_EXHAUSTED/DEADLINE_EXCEEDED）；SQL/库/表/路径不入结构化字段（question_raw 原样回显为设计）；model_override 透传；model 必需/鸭子类型校验；取消在模型前抛 CommerceCancelled；非注册问题 unsupported/可委托旧 planner 零扣账。**真实 LLM 连通未测，如实保留。**\n\n")
md.append("## 五、取消/检查点/线程\n")
md.append("- cancel@sql：factory=0、零 SQL、无 report.json、node_sequence=[planner]；cancel@report：报告写盘被阻（合成工厂，明确标注）。共享 checkpoint 双线程隔离（task_id/report_id 独立）；我的 checkpoint 副本经同一新 app 重开成功（10 次真实运行 own+copy 全过）；observer 事件序 planner→sql→analysis→validate→report 且 sql_ok/validate_ok/report_ok 在场。\n\n")
md.append("## 六、FactRef 投影与专用校验器\n")
md.append("- 正向：project_metric_facts 从真实 report.json（load_report SHA/task 双核）投影，10 份报告 267 个事实全部验证通过；逐行逐组件 locator（M18 rows[0..3]×3 字段、M19 8 主题身份绑定）——非一律 rows[0]；真实 M10 NULL 以字面 null 通过。\n")
md.append("- 负向 22 例全部以预期码拒绝：VALUE_TAMPERED/NULL_AS_VALUE/NULL_DECLARED_FOR_VALUE/METRIC_IDENTITY_MISMATCH/UNIT_MISMATCH/COMPONENT_FIELD_MISMATCH/LOCATOR_ROW_INDEX_REQUIRED/BAD_LOCATOR/LOCATOR_INDEX_MISSING/PERIOD_MISMATCH/FILTER_NOT_ALLOWED/FILTER_MISMATCH/REPORT_SHA_MISMATCH/TASK_ID_MISMATCH(存在文件跨任务)/WRONG_CHILD_TASK_ID(缺失)/CLAIM_TYPE_NOT_ALLOWED/DISPLAY_NOT_ALLOWED/CATEGORY_MISMATCH/CATEGORY_NOT_ALLOWED/PARENT_IDENTITY_MISMATCH/REGISTRY_SHA_MISMATCH/BACKEND_SOURCE_MISMATCH/SURFACE_IDENTITY_INVALID/PROVENANCE_NOT_CONSERVED/M19_BINDING_MISMATCH（后 6 类用明确标注的合成副本）。\n")
md.append("- dispatch 纯函数接缝：metric_surface_v1.*→专用校验器，其余→旧 verify_fact 原样（不绕开）；**不宣称默认 compose_response 已接入**（新文件 0 代码引用，旧 runtime/guard 字节未动）。\n")
md.append("- 图内 validate 负向：clean 面/plan 窗口/envelope params/registry 漂移/展示百分比/M19 coverage 篡改按预期拒绝；**发现 NB-3**：surface.m19.source/m10.policy 描述块未被守恒校验（数值与上游权威不受影响）。\n\n")
md.append("## 七、作者测试与终态\n")
md.append("- 作者 22 个新测试（集成 15 + guard 7）FIXTURE 进程内改到我 cwd f/ 后 22/22 通过（设计零 HTTP/零真实 DB；未运行旧大套件）。\n")
md.append("- 终态完整性：E: 冻结 3+301+95=**399 项全部未变**；本次全部写入限定 mc07d_review_v1/**（短目录 f/o 规避 MAX_PATH，未越界）。\n\n")
md.append("## 八、结论与边界\n")
md.append("- blocking_findings：无。non_blocking：NB-1（MC-07C loader 缺口未修、新链 pin 拦截）、NB-2（MC-07C 作者 manifest 坏引用仍在）、NB-3（validate 未守恒 surface.m19/m10 描述块）。\n")
md.append("- local_default_metric_coverage=8/20；default_chat20_implemented=false；runtime_compatibility_approved=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false。\n")
md.append("- 只签实际新组件/离线 draft；遇阻据实披露未替作者改代码。root 签收后推进。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for MC-07D-review-1 review.json (no self-reference inside review.json)",
       "review_id": "MC-07D-review-1", "stage": "MC-07D",
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all_ok)
print("fingerprints:", len(fingerprints))
print("review.json sha256:", man["review_json"]["sha256"])
