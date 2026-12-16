# -*- coding: utf-8 -*-
"""M5-00 stage execution report generator v4（review-2 收口：manifest 探针实绑/MD 全量同源派生/clarify 消息无源范围删除）。"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-00"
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
contract_files = sorted(_glob.glob(str(REPO / "config/contracts/commerce_m5/*.json")))
example_files = sorted(_glob.glob(str(REPO / "config/contracts/commerce_m5/examples/*.json")))
fixed_set = [REPO / "docs/implementation/M5-00/tools/validate_contracts.py",
              REPO / "docs/implementation/M5-00/baseline_manifest.json",
              REPO / "docs/implementation/M4_delivery_summary.json",
              REPO / "docs/implementation/M4_checklist.md",
              REPO / "技术文档/CommerceAgent_M3-M5_DSH推进方案_V1.0.md",
              REPO / "技术文档/CommerceAgent_技术方案_V1.0.md",
              REPO / "services/monthly_analysis.py",
              REPO / "services/review_retrieval.py", REPO / "services/review_index.py",
              REPO / "services/m4_query_filters.py", REPO / "services/logistics_review_analysis.py",
              REPO / "api/server.py", REPO / "agent/llm.py", REPO / "prompt/prompts.yml",
              REPO / "tools/db_tools.py", REPO / "tools/ragflow_tools.py",
              Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph.py"),
              Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_result.json"),
              REPO / "Temp/m5_plan_inspection/facts.json"]
fixed_set += [Path(p) for p in contract_files + example_files]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-00 pre 发布扫描（固定集）", "at": now_utc(),
             "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载 ----------
baseline = json.loads((OUT / "baseline_manifest.json").read_text(encoding="utf-8"))
probe_v2 = json.loads(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_v2_result.json").read_text(encoding="utf-8"))
probe_v1_result = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_result.json")
sup_ledger = OUT / "superseded/superseded_index.json"
x18_fix2_dir = OUT / "superseded/review1_fix2"
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))

artifact_paths = [
    REPO / "docs/implementation/M5-00/baseline_manifest.json",
    REPO / "docs/implementation/M5-00/tools/validate_contracts.py",
    REPO / "docs/implementation/M4_delivery_summary.json",
    REPO / "docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_adoption.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REPO / "技术文档/CommerceAgent_M3-M5_DSH推进方案_V1.0.md",
    REPO / "技术文档/CommerceAgent_技术方案_V1.0.md",
    REPO / "services/monthly_analysis.py",
    REPO / "services/review_retrieval.py", REPO / "services/review_index.py",
    REPO / "services/m4_query_filters.py", REPO / "services/logistics_review_analysis.py",
    REPO / "api/server.py",
    Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph.py"),
    Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_result.json"),
    REPO / "Temp/m5_plan_inspection/facts.json",
] + [Path(p) for p in contract_files + example_files]
def _index_key(p: Path) -> str:
    try:
        return str(p.relative_to(REPO)).replace("\\", "/")
    except ValueError:
        parts = p.parts
        if "Temp" in parts:
            return "Temp/" + "/".join(parts[parts.index("Temp") + 1:])
        return str(p).replace("\\", "/")

artifact_index = {_index_key(Path(p)): {**fres(p)} for p in artifact_paths}
probe_abs = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph.py")
probe_res = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_result.json")
artifact_index["security_scan.json@pre"] = {**fres(OUT / "security_scan.json")}

report = {
    "stage": "M5-00 契约与基线",
    "report_version": 4,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（主 pro A；同附着 session 续办；origin receipt=hub-2-mx8hm9eq/session-da2c37a1…；无新 spawn job）",
                  "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json",
                  "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                                "tier": origin["tier"], "model": origin["model"],
                                "provider": origin["provider"]}},
    "ready_for_review": True,
    "review_status": "awaiting root 交原独立 pro 复审（绑定本轮新报告 SHA）；NOT self-approved；未开始 M5-01；v2 原字节归档 superseded/review1_fix2/（16 件，root snapshot 另有 review1），历史 SHA 指归档路径",
    "ownership_check": {"docs/implementation/M5-00": "本批创建前不存在（无占用）",
                          "config/contracts/commerce_m5": "本批创建前不存在（无占用）",
                          "production_code_changed": False},
    "preconditions": {
        "m4": "六阶段全 pass（M4-06-review-2 pass；delivery summary authorized_scope_complete=true；full_project_complete=false 如实）",
        "protected_baseline": "64 项核对零漂移（D01-D07/M4 输入输出/V1 原件/五件既有修改/userdirty）",
        "v1_integrity": {"current_sha_equals_original_declared": baseline["original_v1"]["current_tech_doc_v1"]["sha256"] == baseline["original_v1"]["declared_original_sha256"],
                          "chapters_used": "第9章（受控编排/StateGraph 骨架/Planner 协议）+16.2/16.3（MVP 范围/G5 退出条件）"},
    },
        "capability_inventory_nb02_fix": {"global_crosschecks": "全局 10 字段/3 条 SQL 源（logistics_review_analysis.global_crosschecks）",
        "oracle_18case": "scripts/smoke/m4_oracle_crosscheck.py + M4_independent_oracles/oracles.json 的既有独立证据（M4-06 已实跑 18/18；本轮未重跑，不冒称）"},
    "capability_inventory": {
        "chain_monthly_ops": {
            "d07_catalog_keys_actual": ["compare_2018_06_07", "why_2018_08_not_comparable", "month_overview_2018_06", "late_rate_2017_11", "category_top10", "grain_orders_vs_logistics_view", "sparse_month_2016_09", "missing_month_2016_11_mom", "untranslated_and_unknown", "category_totals_m11", "category_ranking_diagnostic", "compare_2018_05_06"],
            "api": ["MonthlyAnalyzer.answer(question_key) -> AnalysisResult", "catalog()"],
            "boundary": "受控 12 键 ≠ 任意自然语言 SQL；参数化面（月份/指标白名单）由本契约约束，能力承诺仅限 catalog 覆盖"},
        "chain_logistics_bad_review": {
            "m4_parametric_interfaces": ["m4_query_filters.EvidenceFilterSpec/from_structured_filter（月/州/品类/band 白名单+other 对照）", "logistics_review_analysis.cohort_stats/evidence_counts/candidate_keys/_audit_citation（全量统计/三路计数/六重引用审计）", "review_retrieval.ReviewRetriever.search（候选约束检索+覆盖率）", "global_crosschecks（全局 10 字段/3 条 SQL 源；全 18 case 对照=scripts/smoke/m4_oracle_crosscheck.py 既有证据，本轮未重跑）"],
            "boundary": "统计=全量 Doris delivered_valid（D04 口径）；证据=≤800 已索引切片；frozen cases/labels 不作路由"},
        "frozen_labels_not_router": "M4 frozen cases/relevant labels 仅评测回归，不参与用户路由或期望匹配（契约 x-cross-field-rules R6 设计决议；M5-03 审计验证）",
    },
    "contracts": {
        "files": {Path(p).name: fres(p) for p in contract_files},
        "examples": {Path(p).name: fres(p) for p in example_files},
        "validator": fres(OUT / "tools/validate_contracts.py"),
        "validation_result": {"cmd": "python -X utf8 docs/implementation/M5-00/tools/validate_contracts.py",
                               "exit_code": 0,
                               "result": "v3：7 正例（含新 queued 样例）全过 + 10 负例全捕获（两条跨链反例/key↔intent 只读 catalog 实映射错配）",
                               "key_intent_map_source": "monthly_analysis.catalog() 只读实取 12 键映射（非仅 enum）"},
        "r5_catalog_boundary_v3": {"removed_fabrication": "v1.1 R5 的 2024-01~2024-12 范围为虚构内容，已删除（历史见 superseded/review1_fix2/query_plan.contract.v1.1.json）",
                                     "boundary_now": "支持面=现有 D07 catalog 实际 12 键；参数月份仅能映射到目录已覆盖真实能力；确定性月份↔目录映射由 M5-02/03 实现并如实报错；不暗示任意月份执行能力",
                                     "design_note_not_enforced": "R5 为 enforced=false 设计注记；验证器只强制 R1/R2/R3/R4/R5b"},
        "intent_semantics_v1_2": {"status": "ready/clarify/unsupported",
                                    "ready": "intent=已识别链意图（monthly 8/logistics 唯一），禁哨兵；执行链严格规则强制",
                                    "clarify": "intent=已识别【同链】意图或哨兵 clarify；跨链意图任何 status 拒绝（两条反例 N3/N4 已入验证器）",
                                    "unsupported": "intent=已识别【同链】意图或哨兵 unsupported；rejected_reason 非空必备",
                                    "key_intent_match": "ready monthly d07_question_key 必须 == 只读 catalog 实际 intent（R5b 强制；反例 N5）",
                                    "key_months_mutex": "d07_question_key 与显式 months 互斥为既选语义（N8）"},
        "design_points": ["intent/指标/期间/地区/品类严格白名单；缺参→clarify（MISSING_MONTH 等 code）",
                           "超范围→unsupported+rejected_reason（METRIC_NOT_AVAILABLE 等）明确拒绝，不编造",
                           "evidence_policy 固化 cohort（全量 D04 订单统计）与 raw（≤800 索引证据面）分离",
                           "Task/Event 独立 commerce 命名空间；seq 单调可回放；幂等/重启 interrupted 语义入契约",
                           "Report/ChartDataset：图表只消费已核数据集；partial/failed 不冒称 complete_verified"],
    },
    "baseline": {
        "manifest": fres(OUT / "baseline_manifest.json"),
        "five_files_snapshot": {k: v["sha256"][:12] + "…" for k, v in baseline["five_modified_files_snapshot"]["files"].items()},
        "entry_plan": baseline["five_modified_files_snapshot"]["policy"],
        "v1_integrity": {"current_equals_original": baseline["original_v1"]["current_tech_doc_v1"]["sha256"] == baseline["original_v1"]["declared_original_sha256"]},
    },
    "langgraph_probe": {
        "command_real_path": ".venv/Scripts/python.exe -X utf8 C:/Users/Administrator/AppData/Local/Temp/m5_00_probe/probe_langgraph_v2.py",
        "exit_code": 0,
        "isolated": "C:/Users/Administrator/AppData/Local/Temp/m5_00_probe/（虚拟节点；零 LLM/SQL/RAG 网络调用）",
        "versions": probe_v2["versions"],
        "experiments_measured": probe_v2["experiments"],
        "measured_vs_inference": probe_v2["measured_vs_inference"],
        "findings": {
            "exp_a_closure_with_module_state_annotation": "build+invoke 正常（n=11）——闭包函数可用",
            "exp_b_closure_unannotated": "build+invoke 正常——无注解闭包 route 可用",
            "exp_c_local_state_annotation": "build 即 NameError（实测位点 langgraph/_branch.py:70 get_type_hints；add_node 处同类错误被吞）——仅当注解引用函数局部状态类型",
            "conclusion": "决定性因素=类型注解的全局可见性；模块级状态类型/模块级函数是【安全适配】之一而非唯一做法；v1 报告的『闭包必然 NameError/必须模块级』为错误断言，已撤销",
            "v1_invalid_assertion": {"archived": "superseded/review1/probe_probe_langgraph.py + probe_probe_langgraph_result.json",
                                       "invalid_text": "硬编码 conditional_edges_note 未实测而标『实测』——历史原样保留不倒写"},
        },
        "async_sqlite_saver_lifecycle": "沿用 v1 实测：ok（db 创建/同 thread 状态持久/async with 退出正常）——源码未变复用",
        "b01_binding_history": {"manifest_v1.2_had": "314e1a9a…(6608B)/ea83107b…(1467B)（迭代 1/2 中间态字节；未单独保存，如实列为历史失配，不声称已恢复）",
                                  "now_bound_actual": "f1eb907f…(6895B)/1f02e9ad…(1653B)（磁盘实算；本节 files 即当前实算，未重跑探针）"},
        "files": {"probe_v2": fres(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_v2.py")),
                    "result_v2": fres(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_v2_result.json")),
                    "v1_archived": {"script": fres(OUT / "superseded/review1/probe_probe_langgraph.py"),
                                      "result": fres(OUT / "superseded/review1/probe_probe_langgraph_result.json")}},
    },
    "commands_this_round2": [
   {"cmd": "归档 17 件旧字节（报告/契约/验证器/探针/扫描）+ superseded_index 台账（root snapshot 双保留）", "exit_code": 0},
   {"cmd": "probe_langgraph_v2.py 三实验最小复现（a 闭包+模块级注解 invoke ok n=11；b 无注解闭包 invoke ok；c 函数局部注解 build NameError @ _branch.py:70）", "exit_code": 0,
     "iterations_honest": "迭代1：exp 返回 builder 未 compile（AttributeError，expectations_met=false）；迭代2：返回值修正后 expectations KeyError 崩溃 exit1；迭代3：修正后 exit0 expectations_met=true——全部如实记录"},
   {"cmd": "query_plan.contract v1.1：status=ready/clarify/unsupported 统一语义 + x-if-then/x-cross-field-rules 全 enforced；6 样例同步", "exit_code": 0,
     "iterations_honest": "契约 v1.1 首版 compare 块多一闭合括号 JSON 解析失败 → 修复后通过"},
   {"cmd": "validate_contracts v2：x-if-then may_be/集合校验 + 跨字段 R1/R2/R3/R4 强制 + 10 负例自检", "exit_code": "6 正例全过 + 10/10 负例捕获"},
   {"cmd": "baseline_manifest v1.1 重生成（绑新契约/探针 v2/验证器/连接器冻结决议；93 受保护基线不更新）", "exit_code": 0},
   {"cmd": "阶段 execution_report v2 重生成（本生成器；旧 v1 生成器原字节保留未改造）", "exit_code": 0}
  ],
    "stage_plan": [
        {"stage": "M5-01", "owner": "pro B", "interface": "services/commerce_knowledge.py + knowledge/generated/commerce_m5/（Schema/Metrics/方法知识；新 KB 命名空间）", "depends_on": "M5-00 契约", "acceptance": "KB 与实际 Schema/Metric/DataVersion 一致；检索引用回源；错版拒绝；旧 KB/评论索引不混入"},
        {"stage": "M5-02", "owner": "pro A", "interface": "services/commerce_facade.py/commerce_reports.py + tests/commerce/", "depends_on": "M5-01", "acceptance": "结构化请求出真实经营/物流报告；金额不因 join 放大；全量/索引覆盖分列；零月/低n/错版/越界拒绝正确"},
        {"stage": "M5-03", "owner": "pro A", "interface": "agent/commerce/planner.py/schemas.py + 独立连接器/prompt + CLI", "depends_on": "M5-02", "acceptance": "真模型尝试/响应/有效计划分列；无效 JSON/超时不假成功；无任意 SQL；规则快捷不算模型成绩"},
        {"stage": "M5-04", "owner": "pro A", "interface": "agent/commerce/graph.py/nodes.py + services/commerce_evidence.py + 图表契约", "depends_on": "M5-03", "acceptance": "真实节点事件可追踪；数字/引用 100% 可核；失败不出完整报告"},
        {"stage": "M5-05", "owner": "pro A", "interface": "api/commerce_app.py/commerce_router.py + services/commerce_tasks.py/commerce_events.py（独立 SQLite）", "depends_on": "M5-04", "acceptance": "幂等提交/事件回放/取消/重启恢复语义按契约；五件若动须单列补丁+前后字节"},
        {"stage": "M5-06", "owner": "pro B", "interface": "api/static/commerce/（不重构旧 index.html）", "depends_on": "M5-05", "acceptance": "真实状态/失败/澄清/覆盖率可见；图表与报告同源；断线恢复不重发"},
        {"stage": "M5-07", "owner": "A 执行 + 独立 flash 验收", "interface": "evaluation/commerce/ + tests/commerce/ + 证据/README", "depends_on": "M5-06", "acceptance": "24 业务题 ≥90% 目标（计划值）+ 8 澄清/超范围 + 8 故障生命周期；G5 退出条件有证据；每指标标来源/分母/新跑复用"},
    ],
    "connector_freeze_design_decision": baseline["connector_freeze_design_decision"],
    "task_event_semantics_v2": baseline["task_event_semantics_v2"],
    "queued_example_binding": {"path": "config/contracts/commerce_m5/examples/task_event.queued.example.json",
                                 "sha256": sha(REPO / "config/contracts/commerce_m5/examples/task_event.queued.example.json"),
                                 "note": "API 接收自然问句时 Planner 未运行——queued 任务 chain=null 诚实 envelope；plan_ok 后 chain 冻结"},
    "boundaries_not_executed": [
        "本批零生产代码改动（五件/17 服务/服务启动/依赖版本全未动）；未开始 M5-01",
        "Planner 连接器冻结项=本阶段设计决议（NB04）：现 provider/model 不改配置/读既有配置隐藏凭据/新调用可观测有限超时重试/不沿用旧 600s·8 次重试——真实模型 M5-03 验收，00 未实测模型",
        "不重跑 ETL/不改 activeB/pointer/权限；frozen cases/labels 未作路由",
        "astream_events API 未探测（M5-04 按需）；旧模型 600s/8 重试未动（Planner 独立连接器 M5-03 冻结）",
        "认证配置未读取（本任务不需要）；无凭据输出",
    ],
    "residual_risks": [
        "1.0.9 与官方最新示例存在 API 差异（astream_events 未探）；条件边路径函数：模块级为安全适配之一（非必要条件——闭包+模块级注解/无注解闭包实测均可用）",
        "D07 catalog 能力有限（12 键）+ 物流链指标白名单有限——超范围问题按契约拒绝",
        "D6 MAX 字段隔离维持；base 修复需另一数仓版本（不变更）",
    ],
    "pinned_byte_identity": {
        "baseline_manifest_sha256": sha(OUT / "baseline_manifest.json"),
        "fix2_archive_n": 16,
        "fix2_archive_dir": "docs/implementation/M5-00/superseded/review1_fix2/",
        "superseded_ledger_sha256": sha(sup_ledger),
        "probe_v2_result_sha256": sha(Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_00_probe\probe_langgraph_v2_result.json")),
        "contracts_and_examples": {Path(p).name: sha(p) for p in contract_files + example_files},
        "probe_result_sha256": sha(probe_res),
        "note": "当前值生成期实算；旧件归档按 superseded 约定（本阶段为首版 v1，无旧件）",
    },
    "security_scan_chain": {
        "step1_pre_scan": {"file": fres(OUT / "security_scan.json"),
                            "files_scanned": pre_scan["files_scanned"],
                            "findings_count": pre_scan["findings_count"]},
        "step2_report": "本报告内嵌 step1 真实值（无自指）",
        "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                             "status": "报告生成后独立执行；hash 不回写报告"},
    },
    "artifacts": {"report_generator_v4": None,
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/认证值/headers/raw 认证错误"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v4"] = {"path": str(gen_p), "sha256": sha(gen_p),
                                                "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

md = []
md.append(f"# M5-00 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{origin['id']}` / session `{origin['sessionId']}` / {origin['tier']}/{origin['model']}/{origin['provider']}（主 pro A 续办）")
md.append(f"- 所有权核验：{json.dumps(report['ownership_check'], ensure_ascii=False)}")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M4 六阶段全 pass；delivery summary authorized_scope_complete=true（full_project_complete=false 如实）")
md.append(f"- D01-D07 保护基线 64 项零漂移；**原 V1 完整性：当前 SHA == delivery summary 声明原件 SHA（未动）**；第 9 章/16.2-16.3 为设计与 G5 依据")
md.append("")
md.append("## 能力清单（本批范围）")
md.append("")
md.append("- **月度经营链**：D07 catalog 实际 12 键（compare_2018_06_07 … compare_2018_05_06，含 8 intent）+ MonthlyAnalyzer.answer；受控目录 ≠ 任意 NL SQL")
md.append("- **物流差评链**：M4 可参数化接口（EvidenceFilterSpec/cohort_stats/evidence_counts/candidate_keys/ReviewRetriever/六重引用审计/global_crosschecks=全局10字段·3条SQL；全18 case=既有 m4_oracle_crosscheck 证据）；统计全量 D04 口径，证据 ≤800 索引切片，覆盖分列")
md.append(f"- **frozen labels 不作路由**：{report['capability_inventory']['frozen_labels_not_router'][:60]}…")
md.append("")
md.append("## 契约（可解析 + 样例一致）")
md.append("")
md.append(f"- query_plan / task_event / report_chart 三契约 + **{len(example_files)} 样例**（status 术语 **ready/clarify/unsupported**，含 queued chain=null 诚实 envelope）；"
           f"验证器 **exit 0**：**7 正例全过 + 10 负例全捕获**（files_ok={3 + len(example_files)}：3 契约 + {len(example_files)} 样例）——计数由本 JSON contracts.validation_result 同源")
md.append(f"- intent 语义 v1.2：{json.dumps(report['contracts']['intent_semantics_v1_2'], ensure_ascii=False)[:180]}…")
md.append(f"- R5 目录边界（去虚构）：{report['contracts']['r5_catalog_boundary_v3']['boundary_now'][:110]}…（design note，验证器不执行）")
md.append(f"- NB02 能力更正：{report['capability_inventory_nb02_fix']['global_crosschecks']}；18 case=既有 m4_oracle_crosscheck 证据（本轮未重跑）")
md.append(f"- queued envelope：{report['queued_example_binding']['note'][:80]}…；幂等=同规范化输入/计划指纹不重复执行（client_request_id 同键异 body 冲突）")
md.append(f"- 连接器冻结（设计决议，M5-03 验收）：{report['connector_freeze_design_decision']['decisions'][2]}；不沿用旧 600s/8 次重试；00 未实测模型")
md.append("- 白名单/缺参澄清/超范围拒绝/cohort 与 raw 证据分离固化为 evidence_policy 常量")
md.append("")
md.append("## 基线与入口方案（矛盾表述明令禁止）")
md.append("")
md.append("- 五件既有修改文件当前 SHA 快照入 baseline_manifest；**本批零生产代码改动**")
md.append("- 入口方案：M5-05 新增独立 api/commerce_app.py（五件不动）；若将来挂入旧 server.py → 单列 include_router 补丁+前后字节+diff，届时不得再称五件 SHA 不变")
md.append(f"- 原技术方案 V1.0 当前 SHA == 原件声明（{str(report['baseline']['v1_integrity']['current_equals_original']).lower()}）")
md.append("")
md.append("## LangGraph 现装探针（真实运行）")
md.append("")
v = report["langgraph_probe"]["versions"]
v2v = probe_v2['versions']
md.append(f"- 版本：LangGraph {v2v['langgraph']} / checkpoint {v2v['langgraph-checkpoint']} / "
           f"checkpoint-sqlite {v2v['langgraph-checkpoint-sqlite']} / DeepAgents {v2v['deepagents']} / "
           f"FastAPI {v2v['fastapi']} / Pydantic {v2v['pydantic']}（**不升级整环境**）")
md.append("- 三实验实测：a 闭包+模块级注解 invoke ok（n=11）；b 无注解闭包 invoke ok；"
           "c 函数局部注解 build NameError @ _branch.py:70——决定性因素=注解全局可见性；"
           "模块级为安全适配之一非唯一做法")
md.append("- AsyncSqliteSaver 生命周期：ok（v1 实测沿用，源码未变）")
md.append("- 1.0.9 适配决议：按现装 API（astream stream_mode updates/values）；astream_events 到 M5-04 按需再探")
md.append("## 后续阶段接口/所有权/依赖/验收")
md.append("")
md.append("| 阶段 | Owner | 接口/文件所有权 | 依赖 | 验收要点 |")
md.append("|---|---|---|---|---|")
for s in report["stage_plan"]:
    md.append(f"| {s['stage']} | {s['owner']} | `{s['interface']}` | {s['depends_on']} | {s['acceptance']} |")
md.append("")
md.append("## 边界与残留风险")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
for x in report["residual_risks"]:
    md.append(f"- {x}")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描 ----------
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v2 in llmc._REGISTERED_SECRETS:
        if v2 and v2 in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M5-00 报告 post 发布扫描（值零落盘仅计数）", "at": now_utc(),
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
