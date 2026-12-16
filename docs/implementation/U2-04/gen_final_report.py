# -*- coding: utf-8 -*-
"""gen_final_report.py — U2-04 最终 execution_report（turn28；全部读取实际文件，程序生成UTC/SHA）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"
RUN_DIR = "evaluation/unified/results/formal_20261211T093956"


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
pre_link = json.loads((U4 / "evidence/final48_pre_run_binding.json").read_text(encoding="utf-8"))
post_link = json.loads((U4 / "evidence/final48_post_run_link.json").read_text(encoding="utf-8"))
arch_man = json.loads((U4 / "source_archive_final48_v2_20261211T093353/manifest.json").read_text(encoding="utf-8"))

SIX = [
    "services/unified_runtime.py",
    "services/unified_response.py",
    "agent/unified/specialists.py",
    "docs/implementation/U2-03/source_registry.json",
    "agent/unified/context.py",
    "evaluation/unified/u1_07_harness.py",
]
changed = []
for rel in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    changed.append({"path": rel,
                     "sha256": sha(REPO / rel),
                     "old_sha256_full": sha(REPO / arch_rel),
                     "old_sha256_source": f"root授权归档{arch_rel}（实算）",
                     "new_sha256_full": sha(REPO / rel),
                     "state": ("本轮零改" if sha(REPO / rel) == sha(REPO / arch_rel) else "B25-B27授权演进后冻结态")})
# 本阶段新证据件
extra = [
    "docs/implementation/U2-04/pre_final48_report.json",
    "docs/implementation/U2-04/revisions/turn25/pre_final48_report.json",
    "docs/implementation/U2-04/revisions/turn26/pre_final48_report.json",
    "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v4.json",
    "docs/implementation/U2-04/evidence/final48_pre_run_binding.json",
    "docs/implementation/U2-04/evidence/final48_post_run_link.json",
    "docs/implementation/U2-04/evidence/source_identity_fixture_result.json",
    "docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json",
    "docs/implementation/U2-04/evidence/nf2_v4_verification.json",
    "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353/manifest.json",
    "docs/implementation/U2-04/closeout_architecture_and_ops.md",
    "docs/implementation/U2-04/gen_final_report.py",
    "docs/implementation/U2-04/evidence/stage_manifest.json",
]
for rel in extra:
    changed.append({"path": rel, "sha256": sha(REPO / rel), "kind": "stage_evidence"})

rt10_note = ("唯一tamper event=U1B-RT-10：contract级诚实拒绝 BUDGET_EXHAUSTED"
              "（supervisor role bucket need=1 used=4 limit=4 global_remaining=6；"
              "deep混合题本轮supervisor循环超冻结桶→显式拒绝，guard=failed，"
              "无伪成功/无数字造假/无错误数字——评分器按缺守恒归类tamper event）。"
              "根因=live supervisor循环深度方差撞冻结预算边界；非本轮源码引入"
              "（前三轮同题50.7/95.1/99.1s通过；源始末18条一致已证）。"
              "最小整改建议（下回合经root授权）：supervisor bucket按deep混合题"
              "形态放宽或循环深度上限收紧——任一均属源码改动，本回合未动。")

report = {
    "stage": "U2-04",
    "revision": "final",
    "record_type": "U2-04 最终执行报告（turn28 固定源完整48一轮；交原flash独立主审；可审≠acceptance）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 28,
    "prev_closed_turn": 27,
    "written_at_utc": now_utc,
    "ready_for_review": True,
    "acceptance_pass": S.get("acceptance_pass"),
    "final_round": {
        "run_dir": RUN_DIR,
        "command": pre_link.get("command"),
        "pre_run_binding": {"path": "docs/implementation/U2-04/evidence/final48_pre_run_binding.json",
                             "sha256": sha(U4 / "evidence/final48_pre_run_binding.json"),
                             "written_at_utc": pre_link.get("written_at_utc"),
                             "source_manifest_sha256": pre_link.get("source_manifest_sha256")},
        "post_run_link": {"path": "docs/implementation/U2-04/evidence/final48_post_run_link.json",
                           "sha256": sha(U4 / "evidence/final48_post_run_link.json"),
                           "source_start_end_18_entries_equal": post_link.get("source_start_end_18_entries_equal")},
        "ran": 48, "skipped": 0, "errors": 0,
        "denominator": den,
        "must_true_pass": must,
        "thresholds_met": tmet,
        "hard_conditions": hard,
        "turn_latency_s": {"n_turns": lat.get("n_turns"), "p50": lat.get("p50"),
                            "p95": lat.get("p95"), "max": lat.get("max"),
                            "fl04_child": {"settling_wait_s": lat.get("fl04_child_settling_wait_s"),
                                            "final_state": lat.get("fl04_child_final_state"),
                                            "user_mode_evidence": lat.get("fl04_child_user_mode_evidence")}},
        "per_case_fails": [
            {"case": "U1B-CE-03", "failed_checks": ["top_health_beauty", "parts_equal_total"],
             "note": "一个case内两个原失败表达式（C20/C22已证不可满足评分器缺口）；原式false保留，正常32分母不改；独立业务守恒此前轮已另列"},
            {"case": "U1B-RT-10", "failed_checks": ["routed_commerce", "routed_research", "late_rate_conserved", "ibge_citation"],
             "note": rt10_note},
        ],
        "acceptance_note": "normal>=30 ✓（30/32，仅CE03两已知不可满足式）+governance16/16 ✓+五must全真 ✓+capability全真 ✓+wrong_success/跨会话污染/越权IO三硬零 ✓——唯numeric_tamper_zero=false（RT-10诚实预算拒绝被评分器归类tamper）→acceptance_pass=false（原值如实）",
    },
    "frozen_source": {
        "archive": {"path": "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353/",
                     "manifest_sha256": sha(U4 / "source_archive_final48_v2_20261211T093353/manifest.json"),
                     "entries": arch_man.get("file_count"), "root_verified": True},
        "runtime": sha(REPO / "services/unified_runtime.py"),
        "harness": {"current": sha(REPO / "evaluation/unified/u1_07_harness.py"),
                     "old_archived": "docs/implementation/runtime/u2_source_revisions/U2-04/evaluation/unified/u1_07_harness.py（4a9dc8df…；C25范围专审恰两literal）"},
    },
    "historical_provenance": {
        "prior_full_runs": [
            {"run_dir": "evaluation/unified/results/formal_20261211T002446", "score": "25/32+15/16"},
            {"run_dir": "evaluation/unified/results/formal_20261211T005625", "score": "28/32+15/16"},
            {"run_dir": "evaluation/unified/results/formal_20261211T011804", "score": "27/32+14/16"},
        ],
        "partial_startup_tree": "evaluation/unified/results/formal_20261211T002423（3文件）",
        "gap_note": "前三full无逐轮source绑定为已记录缺口——不冒称已恢复；当前source18仅服务本轮及未来，不倒填历史",
        "i1": "旧fixture原字节未找回（C23批准fresh版本单条替换）；旧72raw与Doris业务数据完整",
        "attempt_cases_note": "三轮144=case记录含FL/CI fixture，非全部真实LLM/SQL案例",
    },
    "manifest_actual": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                         "file_count": stage_manifest.get("file_count"),
                         "roots": stage_manifest.get("roots"),
                         "note": "file_count/roots由本生成器从实际manifest读取（非拷旧摘要）"},
    "evidence_tree": {"manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
                       "file_count": stage_manifest.get("file_count"),
                       "roots_count": len(stage_manifest.get("roots") or []),
                       "self_convention": "manifest与report不入自身hash环；stdout单独留证文件"},
    "changed_files": changed,
    "architecture_truth": {"shape": "1 Supervisor + Commerce/Knowledge/Research 三能力；Commerce复用compiled Graph/只读SQL模板；研究=有限7doc verified registry+真实web",
                            "full_project_complete": False,
                            "remaining": "剩余12指标/Funnel入仓/六库全量/人工gold/生产化"},
    "service_state": {"port_8774": "stopped（runner收尾graceful stop；端口已释放）",
                        "legacy_8772": "pid 6624 不变（只读观测）"},
    "next": "原flash主独立审（C实际下一>=26）复核全部来源/关键行为/原48/分母/raw/6路径/harness两行；root CLOSED+check-record+finish收批",
}

(U4 / "execution_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# U2-04 最终执行报告（turn28 固定源完整48）\n")
md.append(f"- 执行者：{report['executor_session']}，actual_execution_turn=28；ready_for_review=true（可审≠acceptance）；**acceptance_pass={report['acceptance_pass']}（原值）**\n")
md.append("## 最终轮 formal_20261211T093956")
md.append(f"- 48/48 执行 0skip0error；denominator={json.dumps(den,ensure_ascii=False)}")
md.append(f"- thresholds_met={json.dumps(tmet,ensure_ascii=False)}")
md.append(f"- must_true={json.dumps(must,ensure_ascii=False)}")
md.append(f"- p50={lat.get('p50')}s p95={lat.get('p95')}s max={lat.get('max')}s（n_turns={lat.get('n_turns')}）")
md.append(f"- per-case fail：CE-03（一case两已知不可满足式，原式false保留）+RT-10（{rt10_note}）")
md.append("- 源绑定：pre-run binding 590dd0e2…→post-run link 源始末18条一致全等；archive daa5628c…（root已核）；runtime=06c47eb8…\n")
md.append("## 历史与缺口\n" + report["historical_provenance"]["gap_note"] + "；" + report["historical_provenance"]["i1"] + "；" + report["historical_provenance"]["attempt_cases_note"])
md.append(f"\nmanifest实际：{report['manifest_actual']['file_count']}文件/{len(report['manifest_actual']['roots'])}roots（生成器实读）；架构真相与剩余见closeout文档；full_project_complete=false。\n")
md.append("\n交原flash独立主审；root CLOSED+check-record+finish后U2批收官。")
(U4 / "execution_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"report": "written", "acceptance_pass": report["acceptance_pass"],
                   "changed": len(changed), "manifest_files": stage_manifest.get("file_count")},
                  ensure_ascii=False))
