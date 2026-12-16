# -*- coding: utf-8 -*-
"""gen_prefinal_v5.py — U2-04 pre_final48_report v5（turn30；R1-R4 阻塞修复）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
stage_manifest = json.loads((U4 / "evidence/stage_manifest.json").read_text(encoding="utf-8"))

SIX = [
    ("services/unified_runtime.py", "B30：R2真结构收束（factory直组langchain create_agent：原parent_policy实例原样+SubAgentMiddleware新API无自动GP+本请求PhaseGate（首父请求仅task路由/首批唯一canonical/后续override(tools=[])合成/执行门handler前零IO拒伪造-重复-合成工具）；RETRY_NEW_TURN停用→同预算同绝对deadline重试+attempts脱敏留档；研究授权顺序无关+完整有界正文扫描保持）；R1后本轮因果叙述拒绝由guard真实执法"),
    ("services/unified_response.py", "本轮零改（B22批准态保持）"),
    ("agent/unified/specialists.py", "B30：整份/全文拒供信封sources=[]（拒工件即不散发registry事实视图；零检索不变）；其余B25-B27态保持"),
    ("docs/implementation/U2-03/source_registry.json", "B25态保持，本轮零改"),
    ("agent/unified/context.py", "B25态保持，本轮零改"),
    ("evaluation/unified/u1_07_harness.py", "B25态保持，本轮零改（C25范围专审两literal）"),
]
six_paths = []
for rel, chg in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    six_paths.append({"path": rel,
                       "old_sha256_full": sha(REPO / arch_rel),
                       "old_sha256_source": f"root授权归档{arch_rel}（实算）",
                       "new_sha256_full": sha(REPO / rel),
                       "changes": chg})

report = {
    "stage": "U2-04",
    "record_type": "U2-04 pre_final48_report v5（B30 R1-R4阻塞修复回合；无full48；非独立审批）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 30,
    "prev_closed_turn": 29,
    "prior_version": {"path": "docs/implementation/U2-04/revisions/turn29/pre_final48_report.json",
                       "sha256": "48d218e155e28c96f8cdfc9f9a9c08fece389ca0c1b147581a45af72f1717784",
                       "disposition": "原字节完整归档；其错误声明按下条撤回（不粉饰）"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "R1_retraction": {
        "retract": "撤销B29『原RT10成功』声明——T104500/103754_RT10.json实为2018-06品类多段类别题（repair后m01/m02/m11 133行、仅Commerce、sources0、无m13），是类别诊断工件非原RT10；旧工件保留并改标category-diagnostic（历史字节不改）",
        "frozen_literal_source": "evaluation/unified/cases/cases.json直读（不手抄）：U1B-RT-10 turns[0].request='2017年11月配送超时情况；另外当时（2018年5-6月）巴西物流有什么行业背景？'",
        "real_rt10_now": "见verification.real_T145500.RT10——冻结原句预算内真实成功（Commerce cohort Report 904/7288/0.1240/2017-11 + IBGE maio -3.8/2018-07-13可信来源 + 原评分passed:true）"},
    "R2_structural_fix": {
        "b29_regression_admitted": "kw['middleware']=()实为回归：deepagents0.4.3 graph.py默认栈固定附加（middleware参数仅附加），该行既剥不掉默认工具又抹掉supervisor.py66传入的原parent_policy——已回滚该行",
        "real_convergence": "factory直组langchain.agents.create_agent：middleware=[SubAgentMiddleware(backend=原backend, subagents=原3个compiled specs（新API无自动GP）), 本请求PhaseGate, 原parent_policy实例原样]；model=原kw对象原样（同一计费BoundedModel）；limits零提升；不修改supervisor.py/contract/tool_policy/库",
        "phase_gate": "首父请求仅暴露task（bind_tools实测=['task']）；首批唯一canonical target（重复拒）；后续父请求override(tools=[])合成收束（实测空bind路径）；父请求实测=2；wrap_tool_call在handler前零IO拒非task/未知/重复/合成工具（实测denials含DUPLICATE/UNKNOWN/NON_TASK）",
        "ordering_note": "middleware顺序[SubAgent,Gate,Policy]——Gate外层使拒绝不耗配额；Policy内层保留原三重门兜底+合法分派扣capability配额（实测commerce_analysis桶2满即BudgetExhausted）"},
    "R3_fixtures": {
        "old_T1_invalid": "B29 fixture T1含尾部or True无条件通过——已判无效（旧probe/evidence原字节保留），不再作为结构证明",
        "new_graph_fixture": {"path": "docs/implementation/U2-04/evidence/turn30_graph_fixture_result.json",
                               "checks": "9/9（真实安装graph/真实parent_policy/真实预算；模型与子代理=预编程fixture非真实联网）：bind_tools轮1=['task']；合成轮无工具bind；重复/未知/伪造fs全拒（denials实测）；父请求=2；capability桶真实扣满2→BudgetExhausted；同预算重试真实计费累计+无begin_turn_budget新建+attempts=2留档；原policy白名单三target接线",
                               "preserved_b29": "turn29_local_fixture_result.b29.json / source_identity_fixture_result_v2.b29.json 原字节保留"},
        "regressions": {"identity_v2": "11/11（新结果路径重跑，旧字节保留）",
                         "narrative_negatives": "6/6（N1双位置/N2未授权1200后拒/N3因果拒/N4假marker不豁免/N5元数据无假拒——probe_u2_04_b30_narrative_negatives.py）"}},
    "R4_real_http": {
        "T145500_first": {"CE01": "published+4core+6sources（业务预检保持）",
                           "RT10_frozen": "首测 verification_failed=CORRELATION_AS_CAUSAL（因果句先前被[:1200]漏扫，全扫后guard真实执法）——因果规则保留不放松；合成因果框架引导未以源码加入（保持证据字节==归档字节一致性）；复测live措辞合规",
                           "CE08": "首测verification_failed——根因=拒供信封携带webshoppers事实视图致模型转述未授权形态（23.6/1.2）→specialists修复：拒供即sources=[]不散发；复测partial_failure+4core+web分部false恢复"},
        "T145500_final": {"CE01": {"guard": "published", "core_rows": 4, "report_sha256": "fdfdd794…", "sources": 6},
                           "RT10_frozen": {"guard": "published", "report_sha256": "26579540…",
                                            "report_content": "904/7288/0.1240/2017-11全在，fixed_params a=2017-11",
                                            "sources": 6, "tokens": {"-3.8": True, "2018-07-13": True}},
                           "RT07": {"guard": "published", "sources": 7},
                           "CE08": {"guard": "partial_failure", "core_rows": 4, "sources": 0,
                                     "mixed": [["part_commerce_analysis_agent", True],
                                                ["part_web_research_agent", False]]}},
        "trio_original_assertions": {"run_dir": "evaluation/unified/results/formal_20261211T142444",
                                      "command": "原CLI --cases U1B-RT-10,U1B-CE-01,U1B-FL-06（局部诊断；非full48）",
                                      "scorer": {"U1B-RT-10": "passed:true", "U1B-CE-01": "passed:true", "U1B-FL-06": "passed:true"},
                                      "RT10_guard": "published+6sources+IBGE tokens（runner轮实测）"}},
    "source_archive_v4": {"path": "docs/implementation/U2-04/source_archive_final48_v4_20261211T142752",
                           "created_at_utc": "2026-12-11T06:27:52.980606+00:00",
                           "file_count": 18, "valid_entry_count": 18,
                           "runtime_sha": sha(REPO / "services/unified_runtime.py"),
                           "manifest_sha256": sha(U4 / "source_archive_final48_v4_20261211T142752/manifest.json"),
                           "note": "turn30修复后真实18源路径；旧v2/v3归档与fixedrun绑定不改"},
    "nf2_note": "NF2v4历史10项authority不变；6old=root授权旧档实算；new=当前实算",
    "denominator": {"prior_full_runs": 3, "fixed_run": 1, "partial_startup_tree": 1,
                     "local_diagnostic_runs": ["formal_20261211T085444", "formal_20261211T091455",
                                                "formal_20261211T104115", "formal_20261211T142444"],
                     "all_attempts_retained": True, "retries_to_green": "unknown"},
    "manifest_actual": {"file_count": stage_manifest.get("file_count"),
                         "roots_count": len(stage_manifest.get("roots") or [])},
    "changed_files_six_paths": six_paths,
    "limitations": ["显式月份近况answer='None'既有形态保留", "CE04/CE07评分器否定盲区假阴性保留",
                     "CE03一case两表达式分母不改", "I1旧fixture未找回（Doris数据完整）",
                     "早3全量per-run源码缺口永久保留", "父模型历史call序列未落盘=unknown",
                     "合成因果框架引导未入源码（保持证据==归档字节）；因果拒绝由guard真实执法"],
    "written_at_utc": now_utc,
}
# 修正占位
report["R4_real_http"]["T145500_final"]["CE08"]["mixed"] = [["part_commerce_analysis_agent", True], ["part_web_research_agent", False]]

with open(U4 / "pre_final48_report.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48 v5 written")
