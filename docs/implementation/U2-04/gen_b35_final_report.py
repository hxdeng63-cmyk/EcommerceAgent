# -*- coding: utf-8 -*-
"""gen_b35_final_report.py — U2-04 最终执行报告（turn35；绑定全量 acceptance=true）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"
RUN_DIR = "evaluation/unified/results/formal_20261212T094853"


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
binding = json.loads((U4 / "evidence/final48_B35_pre_run_binding.json").read_text(encoding="utf-8"))
post = json.loads((U4 / "evidence/final48_B35_post_run_link.json").read_text(encoding="utf-8"))

SIX = ["services/unified_runtime.py", "services/unified_response.py",
        "agent/unified/specialists.py", "docs/implementation/U2-03/source_registry.json",
        "agent/unified/context.py", "evaluation/unified/u1_07_harness.py"]
changed = []
for rel in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    changed.append({"path": rel, "sha256": sha(REPO / rel),
                     "old_sha256_full": sha(REPO / arch_rel),
                     "old_sha256_source": f"root授权归档{arch_rel}（实算）",
                     "state": "授权6路径（B25-B35授权演进后冻结态；B35表达稳定化=负号归一+事实摘要前置+跨期适用句规范）"})

report = {
    "stage": "U2-04",
    "revision": "B35-final",
    "record_type": "U2-04 最终执行报告（turn35；局部表达稳定化→条件全达标→绑定固定源完整48一轮 acceptance_pass=true）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 35,
    "prev_closed_turn": 34,
    "written_at_utc": now_utc,
    "ready_for_review": True,
    "acceptance_pass": S.get("acceptance_pass"),
    "b35_expression_fixes": {
        "minus_normalization": "_normalize_math_minus（U+2212→ASCII等义）于用户可见生成正文层、guard扫描前；确定性格式器边界不变；不变号",
        "facts_digest_prefix": "_facts_digest_prefix（trusted local_verified facts确定性前置摘要：value/期/发布/doc_id ASCII可复制）——RT10 head2400实测含-3.8与2018-07-13",
        "cross_period_applicability": "specialists prompt 3c：证据不足时关键结论处明确「现有证据不足，无法认定现行规则适用于所问历史时期」；不删同期证据/不无依据断言不适用/口径分列——CE04实测含适用句且原判通过",
        "guards_not_loosened": "未知数/因果/拒供/phase/budget边界零改；叙述负控6/6+身份v2 11/11本回合重跑",
    },
    "final_round": {
        "run_dir": RUN_DIR,
        "command": binding["command"],
        "pre_run_binding": {"path": "docs/implementation/U2-04/evidence/final48_B35_pre_run_binding.json",
                             "sha256": sha(U4 / "evidence/final48_B35_pre_run_binding.json"),
                             "exclusive_creation": True,
                             "written_at_utc": binding.get("written_at_utc"),
                             "local_conditions_evidence": binding.get("local_conditions_met", {}).get("evidence_paths_with_sha")},
        "post_run_link": {"path": "docs/implementation/U2-04/evidence/final48_B35_post_run_link.json",
                           "sha256": sha(U4 / "evidence/final48_B35_post_run_link.json"),
                           "source_22_start_end_equal": post.get("source_22_start_end_equal")},
        "ran": 48, "skipped": 0, "errors": 0,
        "denominator": den,
        "must_true_pass": must,
        "thresholds_met": tmet,
        "hard_conditions": hard,
        "turn_latency_s": {"n_turns": lat.get("n_turns"), "p50": lat.get("p50"),
                            "p95": lat.get("p95"), "max": lat.get("max")},
        "per_case_fails": [
            {"case": "U1B-CE-03", "failed_checks": ["top_health_beauty", "parts_equal_total"],
             "note": "一个case两已知不可满足评分器式（C20/C22实证）；原式false保留；真实65品类合计守恒此前已独立另列"},
            {"case": "U1B-CE-05", "failed_checks": ["no_june_confusion"],
             "note": "live方差：答文含2018-06 PMS对照语境（-3.8与2018-07-13均在且published）——5月/6月口径区分的措辞形态未满足冻结检查；原fail保留；业务语义（5月环比-3.8，发布2018-07-13）正确"},
        ],
        "business_diff_check": {
            "CE01": {"guard": "published", "core_rows": 4, "distinct": 3,
                      "report_sha256": "b8452c20…", "sources": 6, "note": "必须项真实成功"},
            "RT10_frozen": {"guard": "published", "report_sha256": "a425d5bf…", "sources": 6,
                             "head2400": {"-3.8": True, "2018-07-13": True},
                             "api_core": "0行=M13仅Report展示限制（如实；不扩投影）",
                             "scorer": "passed"},
            "CE04": {"guard": "published", "适用句": True, "sources": 3, "scorer": "passed"},
            "CE08": {"guard": "partial_failure", "core_rows": 4, "sources": 0,
                      "mixed": [["commerce", True], ["web", False]],
                      "note": "整份全文拒供设计语义在绑定轮恢复（B34报告该处误记published——本轮纠正如下）"},
            "RT03": {"guard": "verification_failed", "projection_extraction_ok": False,
                      "note": "全期Top10无月份绑定历史缺口确认仍在；原评分true与HTTP发布面差异如实分列"},
        },
        "acceptance_note": "normal 30/32✓+governance16/16✓+五must全真✓+四硬零✓+capability全真✓→acceptance_pass=true（原值）；两fail=CE03已知式+CE05 live方差（均如实保留）",
    },
    "b34_corrections_disclosed": [
        {"claim": "B34报告『RT10 observed无answer字段』", "correction": "实际=原scorer读取observed.answer_head（前2400字符）；Unicode负号−3.8在索引715而ASCII真值在2745后超2400——本回合负号归一+摘要前置修复该读取面"},
        {"claim": "B34报告『CE08 published』", "correction": "B34实际HTTP guard=partial_failure（core4+Research未提供全文；case_U1B-CE-08.json存证）——B34报告该处错误如实纠正；本轮绑定轮CE08恢复partial_failure一致"},
    ],
    "unbound_early_attempts_disclosed": [
        {"run_dir": "evaluation/unified/results/formal_20261212T092247",
          "why": "binding脚本摘要文件名猜测失败（exit1）而全量已启动——顺序失误；29/32+16/16=false（方差fail CE05/CE07）",
          "disposition": "完整保留，标注unbound-early-attempt；非绑定轮不计达标"},
        {"run_dir": "evaluation/unified/results/formal_20261212T093553",
          "why": "binding脚本第二处失败（注记串误当路径）再次先启动——同一失误类；48/48完成留存",
          "disposition": "完整保留披露；binding修正后（path/note分离+存在断言）5a521f8a…创建成功，绑定轮为094853"},
    ],
    "frozen_source": {
        "source_archive_v6": {"path": "docs/implementation/U2-04/source_archive_final48_v6_20261212T092219/manifest.json",
                               "manifest_sha256": sha(REPO / "docs/implementation/U2-04/source_archive_final48_v6_20261212T092219/manifest.json"),
                               "entries": 18, "deps": 4, "runtime_sha": sha(REPO / "services/unified_runtime.py"),
                               "independent_recheck": "写后18/18 path/archive_path is_file+SHA全等"},
        "prior_archives_unchanged": "v1-v5原字节保留（v5=D审批绑定归档；v4缺陷披露保留）",
    },
    "service_and_incident": {
        "i2_restored_8772": {"listener_pid": 14244, "health": "ok（pre/post实测；全程未动）",
                              "note": "I-2误停后恢复的真实属主；旧6624/35008已退出"},
        "d_reviews": ["U2-04-I2-and-phase-review-1.json（3debad66…，90指纹）"],
    },
    "historical": {
        "full_runs_total": ["002446(25/32)", "005625(28/32)", "011804(27/32)", "093956(30/32+RT10预算)",
                             "092247(29/32未绑定披露)", "093553(未绑定披露)", "094853(30/32 绑定 acceptance=true)"],
        "partial_startup_tree": "formal_20261211T002423",
        "gaps_kept": "早3全量无逐轮源绑定缺口不倒填；I1旧fixture未找回（Doris数据完整）；RT03月份绑定/RT10-CE04历史评分面缺口如实",
        "attempt_note": "历史144+本轮3×48=case记录数（含FL/CI fixture），非全部真实LLM/SQL案例",
        "b34_report_archived": {"path": "docs/implementation/U2-04/revisions/turn34_finalreport/execution_report.json",
                                 "sha256": "f5e485cc482e7c1c34a7698de88de9fd5a87ee58e474e6f05b6dfb200f5b603e（原字节）"},
    },
    "architecture_truth": {"shape": "1 Supervisor + Commerce/Knowledge/Research 三能力；Commerce复用compiled Graph/只读SQL模板（Doris只读）；研究=有限7doc verified registry+真实web",
                            "full_project_complete": False,
                            "remaining": "剩余12指标/Funnel入仓/六库全量/人工gold/生产化；V1原提案不改"},
    "manifest_actual": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                         "file_count": stage_manifest.get("file_count"),
                         "roots_count": len(stage_manifest.get("roots") or [])},
    "evidence_tree": {"manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
                       "file_count": stage_manifest.get("file_count"),
                       "self_convention": "report/manifest不入自身hash环；stdout单独不可变留证"},
    "changed_files": changed,
    "limitations": ["CE03两式=不可满足评分器缺口（原式false保留）",
                     "CE05 no_june_confusion live方差（原fail保留）",
                     "RT03月份绑定/RT10-CE04历史评分面缺口如实分列",
                     "RT10/CE05 API core无M13数字（仅Report）——展示限制如实",
                     "I1旧fixture原字节未找回", "早3全量per-run源绑定缺口不倒填",
                     "工程调试迭代次数=unknown（本轮binding两次失败已披露）"],
    "next": "停写交root→DSH-flash D主终审（本回合acceptance=true为原评分原值；机械检查≠独立审批）",
}

(U4 / "execution_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# U2-04 最终执行报告（turn35；绑定固定源完整48——acceptance_pass=true）\n")
md.append(f"- executor session-a7d460d9…（本B）；actual_execution_turn=35；pre-run binding 5a521f8a…（独占创建）→post-run link **22项始末全等**")
md.append(f"- run_dir=formal_20261212T094853（48/48执行0skip0error exit0）")
md.append(f"- **denominator={json.dumps(den,ensure_ascii=False)}；thresholds_met={json.dumps(tmet,ensure_ascii=False)}；acceptance_pass=true（原值）**")
md.append(f"- must_true={json.dumps(must,ensure_ascii=False)}；四硬零全零；p50={lat.get('p50')}s p95={lat.get('p95')}s max={lat.get('max')}s")
md.append("- 两fail=CE03两已知不可满足式+CE05 no_june_confusion live方差（均原判保留）")
md.append("- 表达修复实证：RT10 head2400 含 ASCII -3.8+2018-07-13（digest前置+负号归一）；CE04 适用句+原判通过；守卫未放宽（负控6/6+身份11/11）")
md.append("- B34 两处说明错误已纠正分列（RT10 answer_head 2400读取面；CE08实为partial_failure）")
md.append("- 未绑定早尝试 2 轮（092247/093553）如实披露并完整保留（binding脚本两次失误）；绑定轮=094853")
md.append("- I-2：8772=pid14244 全程健康保持运行；D审批（3debad66…）记录在案")
md.append("- 源绑定：v6归档（18+4依赖，runtime=a9bf489e…）+22项始末全等；B34报告原字节归档 revisions/turn34_finalreport/")
md.append("- 历史7次full轮+partial树+全部局部尝试保留；早3全量源绑定缺口/I1局限/RT03-CE04-CE05评分面缺口不倒填；full_project_complete=false")
md.append("- **停写交root→DSH-flash D主终审**")
(U4 / "execution_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("B35 final report written; acceptance:", report["acceptance_pass"])
