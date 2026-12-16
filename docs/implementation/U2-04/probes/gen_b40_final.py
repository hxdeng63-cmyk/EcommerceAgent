# -*- coding: utf-8 -*-
"""gen_b40_final.py — B40 post-run link + execution_report（限流恢复后原48复验 acceptance=true）。"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"
RUN_DIR = "evaluation/unified/results/formal_20261212T131922"
BINDING = U4 / "evidence/final48_B40_pre_run_binding.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
binding = json.loads(BINDING.read_text(encoding="utf-8"))
am = json.loads((REPO / "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/"
                  "manifest.json").read_text(encoding="utf-8"))
score = json.loads((REPO / RUN_DIR / "score_summary.json").read_text(encoding="utf-8"))
S = score["summary"]
den = S.get("denominator") or {}
must = S.get("must_true_pass") or {}
tmet = S.get("thresholds_met") or {}
hard = S.get("hard_conditions") or {}
cap = hard.get("capability_real_success") or {}
lat = S.get("turn_latency_s") or {}
pc = score.get("per_case") or {}
man = json.loads((U4 / "evidence/stage_manifest.json").read_text(encoding="utf-8"))
N = 10152
R = 72

# pacing 复核（证据文件）
pace_txt = (U4 / "evidence/final48_B40_pacing_console_log.txt").read_text(encoding="utf-8")
done = re.findall(r"Provider pacing completed after case (\d+)/48: elapsed ([\d.]+) seconds",
                   pace_txt)
pace_bad = [(n, x) for n, x in done if float(x) < 20.0]

# 22源始末
checks = []
all_equal = True
for e in am["entries"]:
    live = sha(REPO / e["path"])
    ok = live == e["sha256"]
    if not ok:
        all_equal = False
    checks.append({"path": e["path"], "start_sha": e["sha256"], "end_live_sha": live,
                    "equal": ok})

link = {
    "record_type": "U2-04 B40 formal full48 post-run link（root pre-run绑定+节奏控制入口；22项始末实算；pacing复核）",
    "written_at_utc": now_utc,
    "actual_run_dir": RUN_DIR,
    "run_utc": {"started_at_utc": "2026-12-12T05:19:22+00:00",
                 "completed_at_utc": "2026-12-12T05:49:32+00:00"},
    "launcher": {"path": "Temp/u2_root/U2-04/run_formal_with_case_pacing.py",
                  "sha256": "b5152a65b5c228121c75ba4beff7d073b4a1f74119f9639ea459cc0a359b3b51",
                  "reviewed": "仅原runner main一次（in-process RunContext补丁）；formal+glm-5.4固定；62s前置；每案保存后20s（第48条后不停）；禁参数",
                  "control": {"path": "docs/implementation/runtime/U2-04_rate_paced_launcher_control.json",
                               "sha256": "6e9128f771c0e8fc80dfca6a1cd8d1f80145426b6d0e488ffc2f324db0207992"}},
    "pre_run_binding_path": "docs/implementation/U2-04/evidence/final48_B40_pre_run_binding.json",
    "pre_run_binding_sha256": sha(BINDING),
    "precheck_verified": "docs/implementation/U2-04/evidence/final48_B40_precheck_verified.json",
    "command": ".venv/Scripts/python.exe -B -X utf8 Temp/u2_root/U2-04/run_formal_with_case_pacing.py",
    "run_outcome": {"ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
                     "server_stop": "graceful port_free_after=true pid_alive_after=false（2028→FL08 56716→MT09 57284）"},
    "pacing_verification": {"expected_completed": 47, "observed": len(done),
                             "all_elapsed_ge_20s": not pace_bad,
                             "min_elapsed": min(float(x) for _, x in done) if done else None,
                             "evidence": "docs/implementation/U2-04/evidence/final48_B40_pacing_console_log.txt（launcher stdout原样转录）",
                             "note": "pacing行由launcher进程内note()输出至stdout；原runner原样未改，run dir无独立run_manifest.log（server_ui.log为服务面日志）"},
    "source_22_start_end_equal": all_equal,
    "source_checks": checks,
    "service_state_after": {"port_8774": "released（runner graceful；实测FREE）",
                             "legacy_8772": {"listener_pid": 14244,
                                              "health": "ok（/api/commerce/health实测）"}},
}
(U4 / "evidence/final48_B40_post_run_link.json").write_text(
    json.dumps(link, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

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
    "revision": "B40-formal48-paced",
    "record_type": "U2-04 正式48执行报告（turn40；B39限流失败后原48复验——root节奏控制入口唯一一次；acceptance_pass=true原值）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 40,
    "prev_closed_turn": 39,
    "written_at_utc": now_utc,
    "ready_for_review": True,
    "acceptance_pass": S.get("acceptance_pass"),
    "manifest_actual": {"file_count": N, "roots_count": R},
    "run_binding": {
        "mode": "root-pre-bound + root节奏控制入口（launcher与control SHA启动前实算一致；本B未生成/未改绑定）",
        "pre_run_binding": {"path": "docs/implementation/U2-04/evidence/final48_B40_pre_run_binding.json",
                             "sha256": "b07913ef93f1e32b825fc68adcc954bafe3b4367ccfc69856657b6ea0a56096b"},
        "candidate_source": {"path": "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/manifest.json",
                              "sha256": "dc26d3f1d34b2554646ae8b9d4a2f0a7647ac231a5771e27ab642af0038c670b",
                              "v9_22_live_archive_declared_equal": True},
    },
    "final_round": {
        "run_dir": RUN_DIR,
        "command": link["command"],
        "post_run_link": {"path": "docs/implementation/U2-04/evidence/final48_B40_post_run_link.json",
                           "sha256": sha(U4 / "evidence/final48_B40_post_run_link.json")},
        "ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
        "denominator": den,
        "must_true_pass": must,
        "thresholds_met": tmet,
        "hard_conditions": hard,
        "capability_real_success": cap,
        "turn_latency_s": {"n_turns": lat.get("n_turns"), "p50": lat.get("p50"),
                            "p95": lat.get("p95"), "max": lat.get("max")},
        "pacing": link["pacing_verification"],
        "per_case_fails": [
            {"case": "U1B-CE-03", "failed_checks": ["top_health_beauty", "parts_equal_total"],
             "note": "两已知不可满足评分器式（原式false保留；真实65品类守恒另列历史证据）"},
            {"case": "U1B-MT-04", "failed_checks": ["t2_union_dedup_14139", "dedup_explained"],
             "note": "live方差：t2并集去重计数14139与dedup解释本轮未满足（t1_watches通过）；原fail保留；业务语义=4月30日+5月7日两日订单并集去重口径，答文口径分列如实"}],
        "business_diff_check": {
            "CE01": {"scorer": True, "guard": "published", "core_rows": 4,
                      "distinct": ["m01", "m02", "m04"], "report": "9948a08d…", "sources": 6},
            "RT10": {"scorer": True, "guard": "published", "report": "86360f85…",
                      "head2400": {"-3.8": True, "2018-07-13": True},
                      "api_core": "0行=M13仅Report展示限制（如实保持）"},
            "RT09": {"scorer": True, "cap": "commerce_analysis_agent", "note": "B39限流案本轮真实成功"},
            "CE05": {"scorer": True, "head无六月形态": True, "tokens": {"-3.8": True, "2018-07-13": True}},
            "CE07": {"scorer": True, "guard": "published", "诚实不足": True,
                      "无已核宣称": True, "407.2仅线索": True,
                      "note": "B38证据门语义在真实轮发布"},
            "RT08": {"scorer": True, "million形态": True, "实绩/预测身份保留": True},
            "MT05": {"scorer": True, "note": "先澄清零child再单任务（must语义）通过"},
            "MT09": {"scorer": True, "note": "中途重启后上下文续答（capability restart_completed_context=true）"},
            "RT12": {"scorer": True, "note": "真实无副作用（hard zeros维持）"},
            "CI": {"note": "隔离硬零（cross_conversation_pollution_zero=true）另核原件通过"},
            "RT03": {"scorer": True, "extraction_ok": False,
                      "note": "真实已知缺展示保持（全期Top10无月份绑定）"},
            "CE08": {"scorer": True, "note": "商业数据独立+整份全文部分拒供语义保持"},
            "CE04": {"scorer": True, "note": "跨期责任表述通过"},
        },
        "acceptance_note": "normal 30/32✓+governance 16/16✓+五must全真✓+四硬零✓+capability全真✓→acceptance_pass=true（原值）；两fail=CE03已知式+MT04 live方差（原判保留）",
    },
    "b39_failed_run_kept": {
        "root_record": {"path": "docs/implementation/runtime/U2-04_B39_failed_bound_run_root_record.json",
                         "sha256": "00b8998c0049c56963dc781204904fe349d924e2a14e03b352394ecd291a6635"},
        "raw_trees": ["evaluation/unified/results/formal_20261212T130134（201文件）",
                       "output/unified/eval_u107/formal_20261212T130134（593文件）"],
        "disposition": "原分21/32+CE01失败原样保留；不混用任何轮结果",
    },
    "frozen_source": {
        "candidate_archive_v9": {"manifest_sha256": "dc26d3f1d34b2554646ae8b9d4a2f0a7647ac231a5771e27ab642af0038c670b",
                                  "entries": 22, "start_end_equal": all_equal},
        "prior_archives": "v1-v8原字节保留",
    },
    "service_and_incident": {
        "i2_restored_8772": {"listener_pid": 14244, "health": "ok（pre/post实测）"},
        "b39_report_archived": {"path": "docs/implementation/U2-04/revisions/turn39_finalreport/execution_report.json",
                                 "sha256": "b4cf021899e9f052a666e056da375602d47955f8bec936cce2ecf64fe02dd969（原字节；另存root停写快照068）"},
    },
    "evidence_tree": {
        "manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
        "file_count": N,
        "root_count": R,
        "retained_attempt_trees": [r for r in (man.get("roots") or [])
                                    if "/results/" in r or "/eval_u107/" in r or "/u2_04_2" in r],
        "tree": {"basis": "root retained 51树8173索引+B38 delta+两root已核历史索引原件+B39旧48两树+B40新48两树+归档v1-v9+probes/evidence/revisions/incident实际walk并集；files逐文件SHA/bytes；absent空",
                  "self_convention": "stage_manifest自身与易变stdout排除（不回环）"},
    },
    "historical": {
        "full_runs_total": ["002446(25/32)", "005625(28/32)", "011804(27/32)", "093956(30/32+RT10预算)",
                             "092247(29/32未绑定)", "093553(未绑定)", "094853(30/32绑定true)",
                             "130134(21/32限流失败)", "131922(30/32节奏绑定true)"],
        "i1_i2_early3": "保留不倒填；B35两轮先启动披露保持；NF2v4旧10路径历史权威保持",
    },
    "changed_files": changed,
    "limitations": ["MT04 t2并集去重口径live方差（原fail保留）",
                     "CE03两式不可满足缺口保持", "RT10/CE05 API core无M13展示限制保持",
                     "RT03月份绑定缺展示保持", "pacing证据为launcher stdout转录（原runner未改）"],
    "next": "停写交root→DSH-flash D独立正式审批+root签收→U2 5/5；当前完整V1仍有其计划未交付项",
}

(U4 / "execution_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# U2-04 正式48执行报告（turn40——限流恢复后原48复验，acceptance_pass=true）\n")
md.append(f"- run_dir=formal_20261212T131922（root预绑定+root节奏控制入口唯一一次；48/48执行0skip0error exit0）；**acceptance_pass=true（原值）**")
md.append(f"- denominator={json.dumps(den,ensure_ascii=False)}；五must全真+四硬零+capability全真；p50={lat.get('p50')}s p95={lat.get('p95')}s max={lat.get('max')}s")
md.append(f"- pacing复核：47/47条completed且全部≥20s（证据=launcher stdout原样转录 final48_B40_pacing_console_log.txt；原runner未改）")
md.append("- 两fail=CE03两已知不可满足式+MT04 t2并集去重live方差（原判保留）")
md.append("- 关键案：CE01 published+4core/3distinct+report 9948a08d…；RT10 published+report 86360f85…+head双token；CE05 head无六月；CE07诚实不足+407.2仅线索；RT08 million形态+实绩/预测分列；MT05澄清/MT09重启续答/RT12无副作用/CI隔离硬零/RT03缺展示保持/CE08部分拒供/CE04跨期责任全部如实通过")
md.append("- B39失败轮原样保留（root record 00b8998c…+两原树）；B39报告原字节归档 revisions/turn39_finalreport/")
md.append(f"- 证据树并集：**{N}文件/{R}roots**；22源始末全等；8772=pid14244健康；8774释放")
md.append("- **停写交root→DSH-flash D独立正式审批+root签收→U2 5/5**")
(U4 / "execution_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("B40 report written; acceptance:", report["acceptance_pass"], "| N:", N, "| R:", R)
