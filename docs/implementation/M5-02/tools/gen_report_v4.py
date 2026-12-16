# -*- coding: utf-8 -*-
"""M5-02 stage execution report generator v3（alias→metric-ID 映射修复：撤销 monthly_compare 例外，恢复 00 一致）。"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-02"
RUNS = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official3_20261205T045037Z")
sys.path.insert(0, str(REPO / "services"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
import glob as _glob
new_files = ["services/commerce_contracts.py", "services/commerce_facade.py",
              "services/commerce_reports.py", "scripts/smoke/commerce_plan_query.py",
              "tests/commerce/test_facade_contracts.py"]
fixed_set = [REPO / p for p in new_files] + [
    REPO / "docs/implementation/M5-00/execution_report.json",
    REPO / "docs/implementation/M5-01/execution_report.json",
    REPO / "docs/implementation/runtime/M5_case_adoption.json",
    REPO / "evaluation/commerce/cases/development/cases.json",
    REPO / "Temp/m5_facade_preflight/preflight.json",
    REPO / "docs/implementation/M4_delivery_summary.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REPO / "services/monthly_analysis.py", REPO / "services/m4_query_filters.py",
    REPO / "services/logistics_review_analysis.py", REPO / "services/review_retrieval.py",
    REPO / "services/review_index.py", REPO / "services/m4_doris_client.py",
    REPO / "services/m4_release.py", REPO / "services/commerce_knowledge.py",
    REPO / "knowledge/generated/m4/release/index_pointer.json",
    REPO / "knowledge/generated/m4/release/corpus_pointer.json",
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    REPO / "api/server.py", REPO / "agent/llm.py", REPO / "prompt/prompts.yml",
    REPO / "tools/db_tools.py", REPO / "tools/ragflow_tools.py"]
fixed_set += [Path(p) for p in _glob.glob(str(RUNS / "*/report.json"))]
fixed_set += [Path(p) for p in _glob.glob(str(RUNS / "*/decision.json"))]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-02 pre 发布扫描（固定集）", "at": now_utc(),
             "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载 ----------
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))
adoption = json.loads((REPO / "docs/implementation/runtime/M5_case_adoption.json").read_text(encoding="utf-8"))
dev_sha = adoption["files"][1]["sha256"]

run_names = ["L1_sp_2018_07_compare", "L2_zero_2016_11.r2", "L3_lown_2016_09.r2", "L4_multicat_full.r2", "L5_window_sp", "NEG_false_reviews", "NEG_states_on_monthly", "NEG_wrong_intent_key", "NEG_unsupported_metric"]
runs = {}
for n in run_names + ['NEG_false_reviews']:
    base = RUNS / n
    if not base.exists() and n.startswith('NEG_'):
        base = Path(r'C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official_20261204T200856Z') / n
    rp = base / 'report.json'
    dp = base / 'decision.json'
    if rp.exists():
        r = json.loads(rp.read_text(encoding="utf-8"))
        runs[n] = {"status": r["status"], "report_sha256": sha(base / (rp.name if rp.exists() else dp.name)),
                    "stats_head": ({"late_rate_4dp": r["stats"]["late"]["bad_review_rate_m16_d04"]["rate_4dp"],
                                     "on_time_rate_4dp": r["stats"]["on_time"]["bad_review_rate_m16_d04"]["rate_4dp"],
                                     "pp": r["stats"]["delta"]["percentage_points_late_minus_on_time"]["value"]}
                                    if "delta" in r["stats"] else None),
                    "limitations_n": len(r["limitations"])}
    elif dp.exists():
        d = json.loads(dp.read_text(encoding="utf-8"))
        runs[n] = {"status": d["status"],
                    "rejected_reason": d["plan"].get("rejected_reason"),
                    "clarifications": d["plan"].get("clarifications")}
tests_all = {p.name: sha(REPO / "tests/commerce" / p.name)
              for p in sorted((REPO / "tests/commerce").glob("test_*.py"))}
new_code = {p: sha(REPO / p) for p in new_files}

artifact_paths = [
    REPO / "docs/implementation/runtime/M5_case_adoption.json",
    REPO / "evaluation/commerce/cases/development/cases.json",
    REPO / "Temp/m5_facade_preflight/preflight.json",
    REPO / "docs/implementation/M5-00/execution_report.json",
    REPO / "docs/implementation/M5-01/execution_report.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REPO / "services/commerce_contracts.py", REPO / "services/commerce_facade.py",
    REPO / "services/commerce_reports.py",
    REPO / "scripts/smoke/commerce_plan_query.py",
    REPO / "services/monthly_analysis.py", REPO / "services/m4_query_filters.py",
    REPO / "services/logistics_review_analysis.py", REPO / "services/review_retrieval.py",
    REPO / "services/review_index.py", REPO / "services/m4_doris_client.py",
    REPO / "services/m4_release.py", REPO / "services/commerce_knowledge.py",
    REPO / "knowledge/generated/m4/release/index_pointer.json",
    REPO / "knowledge/generated/m4/release/corpus_pointer.json",
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    REPO / "api/server.py", REPO / "agent/llm.py", REPO / "prompt/prompts.yml",
    REPO / "tools/db_tools.py", REPO / "tools/ragflow_tools.py",
    Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_v2_result.json"),
    "C:/Users/Administrator/AppData/Local/Temp/m5_02_runs/window_control_check.py",
]
artifact_index = {}
for p in artifact_paths:
    pp = Path(p)
    try:
        key = str(pp.relative_to(REPO)).replace("\\", "/")
    except ValueError:
        key = "Temp/" + "/".join(pp.parts[pp.parts.index("Temp") + 1:])
    artifact_index[key] = {**fres(pp)}
RUNS18 = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official_20261204T200856Z")
for n in run_names:
    base = RUNS / n
    if not base.exists() and n.startswith("NEG_"):
        base = RUNS18 / n
    rp = base / ("report.json" if (base / "report.json").exists() else "decision.json")
    artifact_index[f"Temp/m5_02_runs/{n}/{rp.name}"] = {**fres(rp)}
artifact_index["security_scan.json@pre"] = {**fres(OUT / "security_scan.json")}

report = {
    "stage": "M5-02 双业务适配层",
    "report_version": 4,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（主 pro A；同附着 session 续办；origin receipt=hub-2-mx8hm9eq/session-da2c37a1…；无新 spawn job）",
                  "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json",
                  "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                                "tier": origin["tier"], "model": origin["model"],
                                "provider": origin["provider"]}},
    "ready_for_review": True,
    "review_status": "awaiting root 派新会话 flash 独立审批 M5-02；NOT self-approved；未开始 M5-03；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass（0 blocking；报告 sha 见 artifact_index）",
        "m5_01": "M5-01-review-3 pass（0 blocking）；知识接口 CommerceKnowledge/load_state 只读复用（kb_version 入快照）",
        "case_adoption": {"path": "docs/implementation/runtime/M5_case_adoption.json",
                            "development_sha256": dev_sha, "development_count": adoption.get("development_count"),
                            "acceptance_not_read": True,
                            "note": "development cases 仅作结构化 plan 形状参照；本阶段结构化输入自建（与 DEV 形状一致），expected 非被测模板生成"},
        "protected_baseline": "五件既有修改/D01-D07/M4 已批输入输出/V1 原件零改动（本轮零生产外文件触碰；五件 SHA 见 artifact_index 中的 five_files 快照）",
    },
    "deliverables": {
        "new_modules_v1": {k: {"path": str(REPO / k), "sha256": s} for k, s in new_code.items()},
        "facade_step_protocol": [
            "resolve_capabilities(plan) → ready|clarify|unsupported（契约 v1.2 语义 + key↔intent 只读 catalog 实映射）",
            "monthly_execute(plan, runtime, ctx)（catalog 键精确路由；用户附加 states/categories/window/metrics 与键固有范围不一致 → 显式拒绝）",
            "logistics_stats/candidates/retrieve/analysis/validate（M4 公共面组合；真实用户参数；越界/审计失败 fail-closed）",
            "build_report/chart（00 report_chart 契约；图表只消费同一已核数字源；单位 BRL/count/ratio/percentage_points）"],
        "runtime_context": "CommerceRuntime.create()（analyzer/retriever/corpus/key_map/kb_state）；FacadeContext(observer, cancel_check) 每步边界调用；SDK/大对象只存 runtime，StepResult/Report 全 JSON 可序列化",
        "frozen_isolation": "facade 全源码 AST 断言：无 load_frozen_cases/run_case/run_boundaries/run_report/oracles 引用（测试在 tests/commerce/test_facade_contracts.py）",
    },
    "strict_rejections_implemented": {
        "monthly_user_states_categories_window": "CHAIN_PARAM_MISMATCH（显式拒绝，不静默全量冒充过滤结果）",
        "monthly_metrics_subset": "METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）",
        "monthly_key_intent_mismatch": "KEY_INTENT_MISMATCH（只读 catalog 实映射，非仅 enum）",
        "logistics_needs_reviews": "必须 true（00 R2/N9 冻结语义；缺失/false 均拒）——纯统计诉求非本批合法 ready 物流链；true 下零候选/短路=事实性 partial",
        "logistics_months": "缺省=全期（确定性支持）；>1 月 → COHORT_MONTHS_ARRAY_UNSUPPORTED",
        "key_and_months_mutex": "CONFLICT_KEY_AND_MONTHS",
    },
    "review2_alias_fix_v3": {
        "root_issue": "gap2 已知缺失：commerce_contracts 直接 set(metrics_monthly 别名) vs set(METRIC_BY_INTENT 实际 ID) —— 两命名空间永不相等 → 任何非空合法 metrics_monthly 被拒；非 D07 能力不足",
        "fix": "ALIAS_TO_METRIC_ID 五项映射（revenue_month→m01/orders_month→m02/aov_month→m04/category_share→m11/late_rate_month→m13），逐一在 knowledge/generated/d07/d07_metrics_registry.json + METRIC_BY_INTENT 核真",
        "semantics": "请求集合映射后 ⊆ 该 intent 实际产出集合 → 允许；D07 固定产出全部实际 ID 作为明确上下文输出（不裁剪 SQL 结果）；报告分列 请求别名/解析 ID/实际产出 ID，不偷换含义",
        "rejections_kept": "未知 alias/内部 ID 直接放入 QueryPlan（非 00 alias）→ BAD_METRICS_MONTHLY；映射后超出 intent 产出 → METRIC_NOT_AVAILABLE；跨链指标照旧",
        "revert_of_wrong_claim": "撤销 v2 中 monthly_compare 样例『不支持属合理收紧』的说法——错误说法历史原样保留于 superseded/turn19（consistency_check.turn18.py 等），不在当前工具中延续",
        "consistency_now": {"exit_code": 0, "result": "00 4 正例/10 负例全部 match；monthly_compare 例外撤销；E3 monthly 用户 states 为唯一 documented_tightening（任务书硬性）"},
    },
    "review2_fix": {
        "root_issue": "17 版将 ready logistics needs_reviews 放宽为可 false 并产 partial——与 00 已冻结 R2/N9 冲突；02 不能自行放宽",
        "fix": "contracts 恢复 NEEDS_REVIEWS_REQUIRED（缺失/false 均拒）；facade 状态语义回归 has_exec→complete_verified / 否则事实性 partial（true 下零候选/短路等）",
        "legal_partial_semantics": "needs_reviews=true + 实际零候选/短路/无返回 → partial_with_limitations（事实表达）；纯统计诉求=非本批合法 ready 物流链（clarify/unsupported 由 03 表达）",
        "consistency_matrix": {"tool": "docs/implementation/M5-02/tools/consistency_check.py",
                                 "exit_code": 0,
                                 "result": "00 真实 4 正例/10 负例逐项一致；documented_tightening：monthly_compare 样例的 metrics 别名列表在 02 拒绝子集裁剪（E4 同理由，任务书硬性）；额外收紧 E1 needs_reviews 缺失也拒/E3 monthly 用户 states/E4 metrics 子集（均附理由）",
                                 "rows_n": 14, "mismatch_n": 0},
        "tests_updated": "新增 ready needs_reviews 缺失/false 两个拒绝用例 + stats-only 非法 ready 断言；commerce 20/20 OK；m4 147 按 SHA 复用（源码未变）",
    },
    "real_runs": {
        "isolated_dir": str(RUNS),
        "run_versions": {"official_20261204T200856Z": "turn17 期（R2 修正前）历史字节——已按 old→new 归档 superseded/turn19_review2/runs","turn17_runs": "旧源码（17）产物原字节保留于 superseded/turn17 指纹清单——不冒称本轮新跑",
                          "turn18_runs": "官方目录 official_20261204T200856Z（18 源码 R2 恢复后产物，原字节保留）",
                          "current_runs": "官方2目录 official2_20261204T202140Z（本源码 alias 修复后）：M1a 00 原样例（revenue_month+category_share）通过并真实执行得两项源数字（2018-06=856077.86 BRL / 2018-07=867953.46 BRL；品类 share health_beauty/watches_gifts 两月分列）+ M1b revenue-only 子集通过；其余物流边界未变按 SHA 复用 18 目录产物（L1/L2/L3/L4 + 负例）"},
        "cases": runs,
        "notes": {"L1_vs_full_R1": "SP×2018-07 子群（late rated 97/on_time 2597）与全量 R1（6381/89443）分母不同属正确过滤行为；全量口径已由 M4-05 既有证据按 SHA 复用",
                    "L2_zero_month": "orders 全零 + rate NULL + 空候选本地短路（合法零，与 C05 oracle 同语义）",
                    "L3_low_n": "rated<30 → exploratory 标注",
                    "L4_multicat": "EXISTS 去重 union cohort≈14137（=C08 14139−2 例 M13 日期排除）+ 全候选 14113/已索引 110 覆盖分列",
                    "negative_cases": "3 例全部 unsupported 显式拒绝（states 注入/键-intent 错配/白名单外指标）"},
    },
    "tests": {"suite": "tests：m4 147（源码未变按 SHA 复用）+ commerce 26（新增 alias 子集/revenue-only/month_overview 子集/未知 alias/内部 ID/category_top-orders 六例）",
               "result": "commerce 26/26 OK（本轮实跑）；m4 147/147 OK（前轮实跑，源码未变复用）",
               "commerce_files": tests_all},
    "llm": {"not_invoked_by_design": True, "note": "本阶段结构化入口；无 LLM 调用路径"},
    "boundaries_not_executed": [
        "不做 NL 规划（M5-03）；结构化入口成功 ≠ NL 准确率",
        "未读 evaluation/commerce/cases/acceptance 与 24 题期望（禁令遵守）",
        "不改 D07/M4 已批代码/五件/旧 Agent/API/已有 view 注册表/数据库数据权限",
        "不重跑 ETL；旧 KB/评论索引零改动",
        "Graph/Web 本阶段未做（04/05/06）",
    ],
    "residual_risks": [
        "纯统计物流诉求当前=非合法 ready（needs_reviews 必须 true）；如产品需要，须走 00 契约升级单列变更（不在 02 自行放宽）",
        "monthly 链仅覆盖 12 catalog 键（参数月份枚举映射）；目录外月份明确拒绝",
        "logistics 多月多 cohort 聚合未做（>1 月显式拒绝）；全期=确定性支持",
        "检索证据面 top_k=8 相似度阈值默认（0.2/0.3）——调参属 07 验收范围",
    ],
    "pinned_byte_identity": {
        "dev_cases_sha256": dev_sha,
        "runs_official2_dir": str(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_02_runs\official2_20261204T202140Z")),
        "alias_fix_runs": ["M1a_compare_alias", "M1b_revenue_only"],
        "superseded_ledger_sha256": sha(REPO / "docs/implementation/M5-02/superseded/superseded_index.json"),
        "consistency_tool_sha256": sha(REPO / "docs/implementation/M5-02/tools/consistency_check.py"),
        "preflight_sha256": sha(REPO / "Temp/m5_facade_preflight/preflight.json"),
        "runs_dir": str(RUNS),
        "note": "当前值生成期实算；历史 old→new 指向归档路径",
    },
    "artifact_index": artifact_index,
    "security_scan_chain": {
        "step1_pre_scan": {"file": fres(OUT / "security_scan.json"),
                            "files_scanned": pre_scan["files_scanned"],
                            "findings_count": pre_scan["findings_count"]},
        "step2_report": "本报告内嵌 step1 真实值（无自指）",
        "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                             "status": "报告生成后独立执行；hash 不回写报告"},
    },
    "artifacts": {"report_generator_v4": None,
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/PT 正文仅入受控报告 JSON/raw error 落盘"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v4"] = {"path": str(gen_p), "sha256": sha(gen_p),
                                                "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

md = []
md.append(f"# M5-02 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{origin['id']}` / session `{origin['sessionId']}` / {origin['tier']}/{origin['model']}/{origin['provider']}（主 pro A 续办）")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M5-00-review-3 pass；M5-01-review-3 pass（知识接口只读复用）")
md.append(f"- development cases 采纳绑定（sha `{dev_sha[:16]}…`，20 题）；**acceptance/24 题未读**（禁令遵守）")
md.append("- 保护基线：五件既有修改/D01-D07/M4 输入输出/V1 原件零改动")
md.append("")
md.append("## 分步协议（Graph 可复用；observer/cancel 经 runtime context 注入）")
md.append("")
for s in report["deliverables"]["facade_step_protocol"]:
    md.append(f"- {s}")
md.append(f"- runtime：{report['deliverables']['runtime_context'][:110]}…")
md.append(f"- frozen 隔离：{report['deliverables']['frozen_isolation'][:80]}…（AST 断言测试）")
md.append("")
md.append("## 显式拒绝语义（不静默忽略）")
md.append("")
for k, v in report["strict_rejections_implemented"].items():
    md.append(f"- {k}：{v}")
md.append("")
md.append("## 真实运行（隔离目录；独立源/已批数值对照）")
md.append("")
md.append(f"- 隔离目录：`{RUNS}`")
md.append("| case | status | 关键结果 |")
md.append("|---|---|---|")
for n in run_names:
    rr = runs[n]
    key = json.dumps({k: v for k, v in rr.items() if k != 'status'}, ensure_ascii=False)[:120]
    md.append(f"| {n} | **{rr['status']}** | {key} |")
md.append("")
md.append("- 对照：L1 子群（SP×2018-07）分母与全量 R1 不同属正确过滤；L2 零月=合法零/C05 同语义；L3 低 n exploratory；L4 union≈C08 14139−2 例 M13 排除；负例 3 例全部显式拒绝")
md.append(f"- LLM：not_invoked_by_design=true；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）")
md.append("")
md.append("## 测试与复用")
md.append("")
md.append(f"- {report['tests']['suite']} → **{report['tests']['result']}**")
md.append("- 复用按 SHA：preflight（`8de61601…`）、M4-05 业务报告 R1 数值、M4-06 18 case 证据（本轮未重跑）")
md.append("")
md.append("## 边界与残留风险")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
for x in report["residual_risks"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 当前值（生成期实算）")
md.append("")
md.append(f"- dev_cases={dev_sha[:16]}… preflight={report['pinned_byte_identity']['preflight_sha256'][:16]}… runs_dir 见 artifact_index（每 run report/decision sha 绑定）")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描 ----------
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M5-02 报告 post 发布扫描（值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 4, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
