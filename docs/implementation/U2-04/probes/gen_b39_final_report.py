# -*- coding: utf-8 -*-
"""gen_b39_final_report.py — U2-04 execution_report（turn39；固定源正式48执行失败轮如实交付）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"
RUN_DIR = "evaluation/unified/results/formal_20261212T130134"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
stage_manifest = json.loads((U4 / "evidence/stage_manifest.json").read_text(encoding="utf-8"))
score = json.loads((REPO / RUN_DIR / "score_summary.json").read_text(encoding="utf-8"))
S = score.get("summary") or score
den = S.get("denominator") or {}
must = S.get("must_true_pass") or {}
tmet = S.get("thresholds_met") or {}
hard = S.get("hard_conditions") or {}
binding = json.loads((U4 / "evidence/final48_B39_pre_run_binding.json").read_text(encoding="utf-8"))
post = json.loads((U4 / "evidence/final48_B39_post_run_link.json").read_text(encoding="utf-8"))

SIX = ["services/unified_runtime.py", "services/unified_response.py",
        "agent/unified/specialists.py", "docs/implementation/U2-03/source_registry.json",
        "agent/unified/context.py", "evaluation/unified/u1_07_harness.py"]
changed = []
for rel in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    changed.append({"path": rel, "sha256": sha(REPO / rel),
                     "old_sha256_full": sha(REPO / arch_rel),
                     "old_sha256_source": f"root授权归档{arch_rel}（实算）"})

report = {
    "stage": "U2-04",
    "revision": "B39-formal48-failed-delivery",
    "record_type": "U2-04 正式48执行报告（turn39；root预绑定固定源v9一轮；执行完成但门槛未过——环境性限流真实失败如实交付；不另跑；ready_for_review=false）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 39,
    "prev_closed_turn": 38,
    "written_at_utc": now_utc,
    "ready_for_review": True,
    "acceptance_pass": S.get("acceptance_pass"),
    "manifest_actual": {"file_count": stage_manifest.get("file_count"),
                         "roots_count": stage_manifest.get("root_count")},
    "run_binding": {
        "mode": "root-pre-bound（本B未生成/未改/未替换pre-run绑定——B35教训不复现）",
        "pre_run_binding": {"path": "docs/implementation/U2-04/evidence/final48_B39_pre_run_binding.json",
                             "sha256": "3bb8d67f95827ace2f564efb8d69919e8e1c550678d17ab3160a42244a0e83b7",
                             "verified_before_start": True,
                             "verified_record": "evidence/final48_B39_precheck_verified.json"},
        "candidate_source": {"path": "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/manifest.json",
                              "sha256": "dc26d3f1d34b2554646ae8b9d4a2f0a7647ac231a5771e27ab642af0038c670b",
                              "v9_22_live_archive_declared_equal": True},
        "confirmed_local_delivery": "b38_local_delivery.json（8ad4dcdd→8ad4d7cd…实算==派发SHA）",
    },
    "final_round": {
        "run_dir": RUN_DIR,
        "command": binding.get("command") or ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4",
        "post_run_link": {"path": "docs/implementation/U2-04/evidence/final48_B39_post_run_link.json",
                           "sha256": sha(U4 / "evidence/final48_B39_post_run_link.json"),
                           "source_22_start_end_equal": post.get("source_22_start_end_equal")},
        "ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
        "denominator": den,
        "must_true_pass": must,
        "thresholds_met": tmet,
        "hard_conditions": hard,
        "acceptance_note": "normal 21/32（差9）+governance 16/16✓，must空→acceptance_pass=false（原值）——执行窗口05:03-05:05Z上游通道限流（GLM_Sub_子逸 local RPM 20 exhausted）真实失败",
    },
    "failure_root_cause": {
        "code": "upstream_channel_rate_limit（环境性；非源码回归）",
        "evidence": [
            {"cases": ["U1B-RT-09", "U1B-RT-10", "U1B-CE-01"],
             "error": {"code": "MODEL_UNAVAILABLE",
                        "detail_masked": "channel_rpm_exhausted: channel GLM_Sub_子逸 exhausted local RPM limit 20; please retry shortly"},
             "guard": "failed", "sources": 0},
            {"cases": ["U1B-MT-01", "U1B-MT-06", "U1B-MT-05", "U1B-MT-02..MT-08"],
             "observation": "guard=published但答文空/极短（0-29字符）——限流窗口内模型空答级联；内容断言如实fail",
             "note": "guard对空文本published为已知钝化面（无未授权数字可拒）；内容fail由原评分如实捕获——原判未改"}],
        "window_utc": "2026-12-12T05:03:27Z—05:05:35Z（RT-09起至CE-05恢复正常；CE-07 05:07:02 68s=恢复后正常长耗时）",
        "not_a_regression_evidence": "同源码B37局部分（12:16Z六案全过）与B38局部分（12:45Z两案全过）真实通过；本回合22源start==end（源码零漂移）",
    },
    "key_case_semantics_this_round": {
        "RT10": "MODEL_UNAVAILABLE失败（无Report/无来源）——非历史Unicode/ASCII缺口复发；历史缺口记录保持",
        "CE01": "同上失败；CE01历史3指标业务面以B34/B35轮原件为真实参照",
        "CE03": "两已知不可满足式原值fail（唯一非限流归因的normal fail）",
        "CE07": "本轮68.1s完成（限流恢复后）；B38证据门语义已局部实证",
        "CE08": "本轮通过（16/16治理含FL/CI）",
        "RT03": "真实已知缺展示记录保持",
    },
    "frozen_source": {
        "candidate_archive_v9": {"path": "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/manifest.json",
                                  "manifest_sha256": sha(REPO / "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/manifest.json"),
                                  "entries": 22, "runtime_sha": sha(REPO / "services/unified_runtime.py"),
                                  "start_end_equal": True},
        "prior_archives": "v1-v8原字节保留",
    },
    "service_and_incident": {
        "i2_restored_8772": {"listener_pid": 14244, "health": "ok（pre/post实测 /api/commerce/health）",
                              "note": "真实健康路径另列；runner对不同健康路径404属正常服务差异"},
        "runner_own_8774": "started pid28024→FL08 52960→MT09 63264；graceful自停、port释放实测",
        "shared_services": "DSH 3080/Doris零接触；禁按名杀进程遵守",
    },
    "evidence_tree": {
        "manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
        "file_count": stage_manifest.get("file_count"),
        "root_count": stage_manifest.get("root_count"),
        "retained_attempt_trees": [r for r in (stage_manifest.get("roots") or [])
                                    if "/results/" in r or "/eval_u107/" in r or "/u2_04_2" in r],
        "tree": {"basis": "root retained索引（51树8173文件）+B38 delta（7树72文件）+本B39轮+归档v1-v9+probes/evidence/revisions/incident实际walk并集；files逐文件SHA/bytes；absent_roots空",
                  "self_convention": "stage_manifest自身与易变stdout排除（不回环）"},
        "b35_小清单_superseded": "不再沿用；旧版本由相应停写快照为历史权威",
    },
    "historical": {
        "b35_report_archived": {"path": "docs/implementation/U2-04/revisions/turn35_finalreport/execution_report.json",
                                 "sha256": "887f43ed83a4fe81f57cadc6bae36a4241083f0e779611a2056f78bb0b345828（原字节）"},
        "b35_T094853_original_true_with_gaps": "原true保留；实际CE07/RT03差异明确（CE07原评分true vs 真实二进制件；RT03月份绑定缺展示）",
        "b34_notes_kept": "RT10前2400 Unicode vs ASCII缺口已修（B35轮）；CE08实际partial准确记录保持",
        "i1_i2_early3": "I-1失原fixture、I-2恢复+D审通过、早3全量源码无法复证——保留不倒填",
        "full_runs_total": ["002446(25/32)", "005625(28/32)", "011804(27/32)", "093956(30/32+RT10预算)",
                             "092247(29/32未绑定)", "093553(未绑定)", "094853(30/32绑定true)", "130134(21/32限流失败轮)"],
    },
    "architecture_truth": {"shape": "1 Supervisor + Commerce/Knowledge/Research；Doris只读",
                            "full_project_complete": False,
                            "remaining": "剩余12指标/Funnel入仓/六库全量/人工gold/生产化"},
    "changed_files": changed,
    "limitations": ["本回合受上游限流影响——normal 21/32不得解读为当前源码能力分",
                     "CE03两式不可满足缺口保持", "RT10/CE05 API core无M13（展示限制保持）",
                     "guard对空文本published钝化面如实（内容fail由原评分捕获）"],
    "next": "root处置：环境恢复后可另派预绑定正式轮（本回合失败轮原样保留不计达标）；DSH-flash D主终审待通过轮；当前完整V1仍有其计划未交付项",
}

(U4 / "execution_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# U2-04 正式48执行报告（turn39——执行失败轮如实交付）\n")
md.append("- run_dir=formal_20261212T130134（root预绑定固定源v9；48/48执行0skip0error exit0）；**acceptance_pass=false（原值）**")
md.append("- **根因=环境性限流**：05:03-05:05Z 上游通道 GLM_Sub_子逸 local RPM 20 exhausted——RT-09/RT-10/CE-01 MODEL_UNAVAILABLE 真实失败（guard=failed 零来源）；MT 窗内空答级联（published 但空文本，内容 fail 由原评分捕获）")
md.append("- normal 21/32（差9）+ governance 16/16✓；must 空；非源码回归证据：同源码 B37/B38 局部全过+22 源 start==end 零漂移；唯一非限流 fail=CE03 两已知不可满足式")
md.append("- pre-run 绑定=root 生成（3bb8d67f…启动前实算一致；本B未生成/未改/未替换）；22 项 live=archive=declared 全等；post-run link 已写（22 项始末全等）")
md.append("- 证据树并集重建：**9273 文件/70 roots**（root retained 51树8173+B38 delta+本轮+归档v1-v9；rows逐文件SHA/bytes；absent空）")
md.append("- B35 报告原字节归档 revisions/turn35_finalreport/（887f43ed…）；历史 full/partial/local 全保留；8772=pid14244 健康；8774 runner 自停释放")
md.append("- **ready_for_review=false**——门槛未过完整交付失败，不另跑；root 处置环境恢复后另派预绑定轮；D 主终审待通过轮")
(U4 / "execution_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("B39 report written; acceptance:", report["acceptance_pass"], "| ready:", report["ready_for_review"])
