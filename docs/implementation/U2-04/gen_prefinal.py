# -*- coding: utf-8 -*-
"""gen_prefinal.py — U2-04 pre_final48_report.json（turn25 整合整改轮）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U4 = os.path.join(REPO, "docs", "implementation", "U2-04")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
manifest = json.load(open(os.path.join(U4, "evidence", "stage_manifest.json"), encoding="utf-8"))

six_paths = [
    {"path": "services/unified_runtime.py", "old_sha256": "ed846d8031b5472a001576c1d329fc9e9e1246a73891b14d1ff1cf6c2659c1fc（U2-04授权归档）",
     "new_sha256": sha("services/unified_runtime.py"),
     "changes": "B25：混合流叙述白名单经research_pack面（local_sources事实/adjacent列注记/results title/published_date）；确定性引用脚注_append_citation_footer（research信封+supervisor混合两出口）"},
    {"path": "services/unified_response.py", "old_sha256": "83e3e8c99f1a8dbd3ada1e7c7b4f3121ae7aaab8fcdae4b7a7fd0832e2688b9f",
     "new_sha256": sha("services/unified_response.py"), "changes": "本轮零改（B22批准态保持）"},
    {"path": "agent/unified/specialists.py", "old_sha256": "686aeda7caccaf24（pre_full48快照报值；root U2-04归档为批准态b0d7d151系）",
     "new_sha256": sha("agent/unified/specialists.py"),
     "changes": "B25：FL06混合句保守拆分（_MIXED_APPEND_RE追加「，并解释」+repair触发面延至AMBIGUOUS_METRIC→awaiting形态，仅锚位段重提交一次）+A2 pack_view完整有界字段视图（local全量优先/web限长）+物流路由补PMS两档+整份全文许可确定性拒供+prompt 1b/3b/日期紧凑纪律"},
    {"path": "docs/implementation/U2-03/source_registry.json", "old_sha256": "bf47217dd686…（C24时点=cc7bff0c…）",
     "new_sha256": sha("docs/implementation/U2-03/source_registry.json"),
     "changes": "B4：ABIN publisher按原件og:site_name订正为Agência Brasileira de Inteligência（版次说明内注；原HTML/SHA/事件日/事实零改）"},
    {"path": "agent/unified/context.py", "old_sha256": "5c4a53d061829a571b711facd6bd72e85f95a54bf0a39472284b93ce4f3d918a（C22 U2-02-review-3直接指纹；B25前态）",
     "new_sha256": sha("agent/unified/context.py"),
     "changes": "B5：规则4加显式合法月份排除（_MONTH_RE命中→不设缺月澄清；无月MT05仍先澄清零child零SQL；纯月rule3/继承语义不动）——最小diff"},
    {"path": "evaluation/unified/u1_07_harness.py", "old_sha256": "4a9dc8dfac0eb2aa39a4e40bb03d11ed7a6c045b80f5f1f8bc5323b4d50c414b",
     "new_sha256": sha("evaluation/unified/u1_07_harness.py"),
     "changes": "B6：仅t5/t6两问句替换为冻结case turns[4]/[5].request逐字完整字面（含fixture后缀）；两行diff；其余harness字节/断言零改；C25范围专审批准（aa78f886…）"}
]

report = {
    "stage": "U2-04",
    "record_type": "U2-04 pre_final48_report（B25整合整改与关键局部验证轮；正式stage report待full48后）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 25,
    "prev_closed_turn": 24,
    "ready_for_full48": True,
    "ready_for_review": False,
    "note": "本回合按root指令不跑full48；root确认关键局部与source版本后另下发最终完整48回合；之后原flash独立主审（C25范围专审不复用为最终pass）",
    "six_path_authorization": {"old_bytes_archived": "docs/implementation/runtime/u2_source_revisions/U2-04/", "paths": six_paths,
                                "unmutated_others": "原645/contract/dispatcher/TaskStore/FIFO/预算/VFS/GP/SSRF/原runner/scorer/冻结cases/oracles零改；conversation.py零改（rule4回归以context最小修解决）"},
    "fixes": {
        "A1_envelope": "B24已修（解析在截断前）——B25复核RT07答文为真实文本非JSON（envelope_leak=false）",
        "A2_pack_view": "specialists单发模型输入改完整有界字段视图（local_sources全量独立段落+web限长5200），不再盲截6000截半JSON/截掉已核发布日期",
        "A3_sources_chain": "混合HTTP sources与叙述白名单同源自本请求research子层信封（零额外调用/无全局串线/元数据hash不进数字白名单）；FL07检索失败诚实失败路径未动",
        "B4_abin_publisher": "原件og:site_name=Agência Brasileira de Inteligência逐字核验→registry订正+版次说明",
        "B5_context_rule4": "显式月份排除——本地trace：CI06序列T2-T4全部正常new_baseline；MT05无月仍awaiting_clarification+零child；纯月rule3不受影响",
        "B6_ci06_harness": "t5/t6=冻结case逐字字面（含fixture后缀）；两行diff；oldSHA 4a9dc8df…核验一致后替换",
        "FL06_split": "混合句'2018年6月经营概况，并解释m01口径。'→锚位段'2018年6月经营概况'隔离重提交（repair触发面延至AMBIGUOUS_METRIC→awaiting；仅显式标记触发）；KB注入失败=knowledge分部诚实失败保持"
    },
    "verification": {
        "key_local_T091500": {"evidence": "output/unified/u2_04_20261211T091500/（6请求唯一落盘）",
                               "results": [
                                {"case": "RT07", "guard": "published", "answer_len": 4900, "envelope_leak": False,
                                 "tokens": {"2018-05-21或中文": True, "2024-12-23": True, "-3.8": True, "2018-07-13": True},
                                 "sources": 7, "local": ["br_truck_strike_2018_start", "ibge_pms_maio_2018", "ibge_pms_junho_2018", "ibge_ipca_2018"]},
                                {"case": "CE01", "guard": "published", "rows": 4, "footer": True, "tokens全": True,
                                 "sources": 6, "local": ["br_truck_strike_2018_start", "ibge_pms_maio_2018", "ibge_pms_junho_2018", "ibge_ipca_2018"]},
                                {"case": "CE08", "guard": "partial_failure", "rows": 4,
                                 "mixed": [["part_commerce_analysis_agent", True], ["part_web_research_agent", False]],
                                 "sources": 2, "local": ["webshoppers_ws38_2018h1", "webshoppers_ws36_2017h1"], "note": "整份全文→许可拒供→PART_FAILED=设计语义"},
                                {"case": "CE05", "guard": "published", "tokens": {"-3.8": True, "2018-07-13": True}},
                                {"case": "MT05", "state": "awaiting_clarification", "task_id": None, "note": "无月先澄清不退化"},
                                {"case": "EXPLICIT_MONTH", "state": "succeeded", "task_id": "ct_e72bf6db…", "note": "带月近况正常分析（rule4修复）——answer='None'为logistics面既有响应形态（非本轮引入；CI-06不检查答文）——如实记录"}]},
        "independent_ci06": {"run_dir": "evaluation/unified/results/formal_20261211T085444",
                              "command": "原CLI --phase formal --cases U1B-CI-06（root指令授权的独立CI06；非full48）",
                              "t5": {"state": "awaiting_clarification", "released": True, "task_id": "非null（真实Worker澄清收口）"},
                              "t6": {"state": "awaiting_clarification", "released": True},
                              "t6b": {"state": "succeeded", "note": "容量承接"},
                              "t7": {"note": "runner未退出拒释放"},
                              "slots": "final active0/slots2（零泄漏）",
                              "governance_pass": 1,
                              "harness_new_sha": sha("evaluation/unified/u1_07_harness.py")}
    },
    "prior_full_runs": [
        {"run_dir": "evaluation/unified/results/formal_20261211T002446", "score": "25/32+15/16", "acceptance": False, "notes": "RT07答=2000字符残缺JSON（信封截断bug）却published——已修"},
        {"run_dir": "evaluation/unified/results/formal_20261211T005625", "score": "28/32+15/16", "acceptance": False, "notes": "RT07漏2024-12-23+标题'导致'触发CORRELATION_AS_CAUSAL——已修（prompt 3b+白名单title）"},
        {"run_dir": "evaluation/unified/results/formal_20261211T011804", "score": "27/32+14/16", "acceptance": False, "notes": "RT07 must_true TRUE+research true；FL06 commerce awaiting（rule4回归+混合句拆分缺）、CE04/CE07评分器否定盲区假阴性、CI-06 timing"}
    ],
    "semantic_proxy_notes": {
        "CE04": "原答文已明确'不能将这套现行流程当作2018年同期证据'（1798字符无截断，否定在脚注前）——scorer仅匹配10固定否定短语未识别=语义代理假阴性；原fail保留不改判；B25不改答文措辞（已符合通用简短要求）",
        "CE07": "原答文首句'证据不足，无法核实'，后句'不应将R$407.2 million作为已核实事实使用'——scorer否定盲匹配'407.2…已核实'=假阴性；原fail保留；本轮未将该金额与肯定词并排+长否定句的表达已符合root改善建议（答文首句即明确不足）",
        "CE03": "一个case内两个原失败表达式（top_health_beauty/parts_equal_total）——正常32分母不改；两式为C20/C22已证不可满足评分器缺口，原式false保留"
    },
    "rt10_ce01_ans_path": {
        "diagnosis": "attempt-3答文已含footer但缺IBGE token——根因=物流路由未含ibge_pms两档（非评分器读取问题）；B25补路由后footer/答文均含2018-07-13与-3.8（key_local CE01/RT07实证）",
        "scorer_path": "ans=response['answer']（评分器直接读该字段；footer在其内即可见）"
    },
    "denominator": {
        "prior_full_runs": 3, "prior_attempt_cases": 144,
        "note_144": "144=三轮已执行case记录数（含FL/CI fixture治理例）——非'144个全部真实LLM/SQL/网络案例'；FL/CI按冻结边界fixture执行、真实LLM/SQL/search例按classification分列",
        "u2_04_local_attempts": {"B24_NF1": 8, "B25_key_local": 6, "independent_ci06": 1},
        "partial_startup_tree": "evaluation/unified/results/formal_20261211T002423（3文件：ci04_before/freeze_verification/legacy_8772_before）——已入manifest与retained_attempt_trees",
        "all_attempts_retained": True, "retries_to_green": "unknown（维持撤回）"
    },
    "manifest": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                  "file_count": manifest["file_count"], "roots": manifest["roots"],
                  "note": "自指manifest与易变stdout排除；retained_attempt_trees=真实目录无注记串（见roots）"},
    "gate": {"baseline_exit": 0, "baseline_stdout": "docs/implementation/U2-04/evidence/u2_gate_baseline_stdout.txt（645+9 pass）",
              "preflight": "留待full48后正式stage report运行（本轮ready_for_review=false不伪造）"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "changed_files_six_paths": six_paths,
    "written_at_utc": now,
}

with open(os.path.join(U4, "pre_final48_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48_report written; six_paths:", len(six_paths), "| manifest files:", manifest["file_count"])
