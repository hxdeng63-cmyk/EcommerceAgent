# -*- coding: utf-8 -*-
"""gen_b34_final_report.py — U2-04 最终执行报告（turn34；D审批固定源full48）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"
RUN_DIR = "evaluation/unified/results/formal_20261212T085919"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
stage_manifest = json.loads((U4 / "evidence/stage_manifest.json").read_text(encoding="utf-8"))
score = json.loads((REPO / RUN_DIR / "score_summary.json").read_text(encoding="utf-8"))
S = score.get("summary") or score
den = S.get("denominator") or {}
lat = S.get("turn_latency_s") or {}
hard = S.get("hard_conditions") or {}
must = S.get("must_true_pass") or {}
tmet = S.get("thresholds_met") or {}
binding = json.loads((U4 / "evidence/final48_B34_pre_run_binding.json").read_text(encoding="utf-8"))
post = json.loads((U4 / "evidence/final48_B34_post_run_link.json").read_text(encoding="utf-8"))
dispatch = json.loads((REPO / "docs/implementation/runtime/U2-04_full48_B34_dispatch_binding.json").read_text(encoding="utf-8"))

SIX = ["services/unified_runtime.py", "services/unified_response.py",
        "agent/unified/specialists.py", "docs/implementation/U2-03/source_registry.json",
        "agent/unified/context.py", "evaluation/unified/u1_07_harness.py"]
changed = []
for rel in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    changed.append({"path": rel, "sha256": sha(REPO / rel),
                     "old_sha256_full": sha(REPO / arch_rel),
                     "old_sha256_source": f"root授权归档{arch_rel}（实算）",
                     "state": "授权6路径（B25-B31授权演进后冻结态）"})

report = {
    "stage": "U2-04",
    "revision": "B34-final",
    "record_type": "U2-04 最终执行报告（turn34；D专项审批绑定固定源完整48一轮；交原生flash独立终审；可审≠acceptance）",
    "executor_session": dispatch["executor_session"],
    "actual_execution_turn": 34,
    "prev_closed_turn": 33,
    "written_at_utc": now_utc,
    "ready_for_review": True,
    "acceptance_pass": S.get("acceptance_pass"),
    "d_preflight": {"path": dispatch["independent_preflight_review"],
                     "sha256": sha(REPO / dispatch["independent_preflight_review"]),
                     "turn": dispatch["independent_preflight_turn"],
                     "verified_fingerprints": dispatch["verified_fingerprints"],
                     "note": "freshflash D session-b103872c… 独立审；原C不自审其事故"},
    "final_round": {
        "run_dir": RUN_DIR,
        "command": binding["command"],
        "pre_run_binding": {"path": "docs/implementation/U2-04/evidence/final48_B34_pre_run_binding.json",
                             "sha256": sha(U4 / "evidence/final48_B34_pre_run_binding.json"),
                             "exclusive_creation": True,
                             "written_at_utc": binding.get("written_at_utc")},
        "post_run_link": {"path": "docs/implementation/U2-04/evidence/final48_B34_post_run_link.json",
                           "sha256": sha(U4 / "evidence/final48_B34_post_run_link.json"),
                           "source_22_start_end_equal": post.get("source_22_start_end_equal")},
        "ran": 48, "skipped": 0, "errors": 0,
        "denominator": den,
        "must_true_pass": must,
        "thresholds_met": tmet,
        "hard_conditions": hard,
        "turn_latency_s": {"n_turns": lat.get("n_turns"), "p50": lat.get("p50"),
                            "p95": lat.get("p95"), "max": lat.get("max"),
                            "fl04_child": {"settling_wait_s": lat.get("fl04_child_settling_wait_s"),
                                            "final_state": lat.get("fl04_child_final_state")}},
        "per_case_fails": [
            {"case": "U1B-CE-03", "failed_checks": ["top_health_beauty", "parts_equal_total"],
             "note": "一个case内两个原失败表达式（C20/C22已证不可满足评分器缺口）；原式false保留；正常32分母不改；独立业务守恒此前轮已实证另列"},
            {"case": "U1B-RT-10", "failed_checks": ["ibge_citation"],
             "note": "读链定位：HTTP答文(4326字符)实含-3.8与2018-07-13（脚注1458起）——原评分ans读自observed重建面，RT10 observed无answer字段（仅answer_head）→token不可见判false；Report(5d16fbc3…)真实Commerce+6 sources IBGE同源；guard=published。原判保留不改grader；评分重建面缺口如实分列"},
            {"case": "U1B-CE-04", "failed_checks": ["not_2018_regime"],
             "note": "语义代理假阴性：原答文明确『不能直接适用。理由：现行帮助中心页面未标注发布日期…』——冻结10固定否定短语未含此措辞→scorer匹配失败；实际业务语义为诚实拒绝适用（published guard）；原fail保留不改判"},
        ],
        "business_verification": {
            "CE01": {"guard": "published", "core_rows": 4, "distinct_metrics": ["m01", "m02", "m04"],
                      "report_sha256": "202efb2f…", "sources": 6,
                      "note": "必须项真实业务成功（非空已核核心+3不同指标+同源Research来源）"},
            "RT10_frozen": {"guard": "published", "report_sha256": "5d16fbc3…", "sources": 6,
                             "answer_tokens": {"-3.8": True, "2018-07-13": True},
                             "note": "真实Commerce+Research；Report/答文token在HTTP面，评分observed面无answer字段（如实分列）"},
            "RT03_observation": {"guard": "verification_failed", "core_rows": 0,
                                  "category_projection": "extraction_ok=false/months_seen=[]/bound_month=null（全期Top10 fixed_params={n:10}无月份可绑定）",
                                  "note": "root观察确认仍在（原机械分true vs HTTP发布面verification_failed差异如实；原规则与原始数据保留；本回合未改源）"},
            "CE08": {"guard": "published", "note": "本轮整份全文请求live措辞未触发硬拒供marker——答文自写摘要+无全文泄露；与B30/B31 partial设计语义差异如实分列（原评分CE-08本轮原判见per_case，通过）"},
        },
        "acceptance_note": "governance16/16✓+五must全真✓+四硬零全零✓+capability全真✓；normal 29/32（差1）→acceptance_pass=false原值——三失败=CE03两已知不可满足式+RT10评分重建面无answer字段+CE04语义代理假阴性；不跑第二轮碰运气",
    },
    "frozen_source": {
        "source_archive_v5": {"path": "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204/manifest.json",
                               "manifest_sha256": sha(REPO / "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204/manifest.json"),
                               "entries": 18, "d_verified": True},
        "fixed_dependencies": dispatch["fixed_additional_dependencies"],
        "runtime": sha(REPO / "services/unified_runtime.py"),
    },
    "service_and_incident": {
        "i2_restored_8772": {"listener_pid": 14244, "health": "ok（pre/post实测）",
                              "note": "I-2误停后真实恢复的新属主；旧6624/35008已退出（不写旧6624未动）",
                              "reports": ["incident_I2_restore/restore_report.json（be8913c4…）",
                                           "incident_I2_restore/restore_report_v2.json（12ab8920…）"]},
        "d_preflight_independent": "freshflash D session-b103872c…（I2+phase控制90指纹）",
        "shared_services": "DSH 3080(node 14068)/Doris java 起停零接触",
    },
    "historical": {
        "prior_full_runs": [{"run_dir": "formal_20261211T002446", "score": "25/32+15/16"},
                             {"run_dir": "formal_20261211T005625", "score": "28/32+15/16"},
                             {"run_dir": "formal_20261211T011804", "score": "27/32+14/16"},
                             {"run_dir": "formal_20261211T093956", "score": "30/32+16/16 (RT10 BUDGET_EXHAUSTED致tamper)"}],
        "partial_startup_tree": "formal_20261211T002423",
        "gaps_kept": "早3全量无逐轮源绑定缺口不倒填；I1旧fixture原字节未找回（Doris数据完整）；原错误归档/错标保留",
        "attempt_cases_note": "历史144+本轮48=case记录数（含FL/CI fixture治理例），非全部真实LLM/SQL案例",
        "b28_report_archived": {"path": "docs/implementation/U2-04/revisions/turn28_finalreport/execution_report.json",
                                 "sha256": "cce9058607c4a06a9c50ec7593aedfb3189793b0f62a5ca498479e1b38834c64（原字节）"},
    },
    "architecture_truth": {"shape": "1 Supervisor + Commerce/Knowledge/Research 三能力；Commerce复用compiled Graph/只读SQL模板（Doris只读查询）；研究=有限7doc verified registry+真实web",
                            "full_project_complete": False,
                            "remaining": "剩余12指标/Funnel入仓/六库全量/人工gold/生产化；V1原提案不改"},
    "manifest_actual": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                         "file_count": stage_manifest.get("file_count"),
                         "roots_count": len(stage_manifest.get("roots") or [])},
    "evidence_tree": {"manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
                       "file_count": stage_manifest.get("file_count"),
                       "self_convention": "report/manifest不入自身hash环；stdout单独不可变留证"},
    "changed_files": changed,
    "limitations": ["CE03两式=评分器不可满足缺口（原式false保留）",
                     "RT10评分observed面无answer字段（token在HTTP面）——重建面缺口如实",
                     "CE04否定措辞语义代理假阴性（原fail保留）",
                     "RT03全期Top10无月份绑定→HTTP verification_failed vs 评分true（原规则/数据保留）",
                     "I1旧fixture原字节未找回", "早3全量per-run源绑定缺口不倒填"],
    "next": "停写交root→原生flash最终独立审批（本回合ready_for_review=可审≠acceptance）",
}

(U4 / "execution_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# U2-04 最终执行报告（turn34；D审批绑定固定源完整48）\n")
md.append(f"- executor session-a7d460d9…（本B）；actual_execution_turn=34；D专项审批（3debad66…，90指纹，turn2）先于本轮")
md.append(f"- run_dir=formal_20261212T085919（48/48执行0skip0error；exit0）；pre-run binding 081bc1a4…（独占创建）→post-run link **22项始末全等**")
md.append(f"- **denominator={json.dumps(den,ensure_ascii=False)}**；thresholds_met={json.dumps(tmet,ensure_ascii=False)}")
md.append(f"- must_true={json.dumps(must,ensure_ascii=False)}；hard={json.dumps({k:v for k,v in hard.items() if k.endswith('zero') or k=='capability_real_success'},ensure_ascii=False)[:400]}")
md.append(f"- p50={lat.get('p50')}s p95={lat.get('p95')}s max={lat.get('max')}s")
md.append("- **acceptance_pass=false（原值）**：normal 29/32 差1——三失败=CE03两已知不可满足式+RT10评分observed面无answer字段（HTTP答文实含token，读链已定位）+CE04否定措辞语义代理假阴性；不跑第二轮碰运气")
md.append("- 业务验证：CE01 published+4core（3 distinct+同源）✓；RT10 frozen published+Report+6 sources（token在HTTP面）✓；RT03 root观察确认仍在（如实分列）；CE08本轮published（live措辞差异如实分列）")
md.append("- I-2：恢复后 8772=pid14244 健康保持运行（旧6624/35008已退出如实）；D独立审批（session-b103872c…）记录在案")
md.append("- 源绑定：v5归档18条（D核验）+4依赖固定；22项始末全等；B28报告原字节归档 revisions/turn28_finalreport/")
md.append("- 历史：4次full轮+partial树+全部局部尝试保留；早3全量源绑定缺口/I1局限不倒填；full_project_complete=false")
md.append("- manifest实际：4422→5320文件/42roots（生成器实读见JSON）；架构真相/剩余清单见JSON architecture_truth")
md.append("- **停写交root→原生flash最终独立审批**")
(U4 / "execution_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("B34 final report written; acceptance:", report["acceptance_pass"])
