# -*- coding: utf-8 -*-
"""gen_prefinal_v6.py — U2-04 pre_final48_report v6（turn31；B31四缺口修复+v4归档缺陷披露+诚实纠错）。"""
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
arch_dir = "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204"
arch_man = json.loads((REPO / arch_dir / "manifest.json").read_text(encoding="utf-8"))

SIX = [
    ("services/unified_runtime.py", "B31：PhaseGate v2（两阶段硬帽=轮2结果带工具调用即诚实终止/第3次父请求handler前拒绝；整批call_id→canonical原子登记（RLock；空/重复/跨目标冲突ID/未知名/GP/别名+规范重复→整批拒绝零子IO）；执行门仅登记ID+同target且各消费一次；awrap_model_call/awrap_tool_call真await同源）；supervisor整体自动重试取消（诚实失败，防已派发后重启重复委派）；session/research保持同预算重试并披露"),
    ("services/unified_response.py", "本轮零改"),
    ("agent/unified/specialists.py", "B30拒供sources=[]态保持，本轮零改"),
    ("docs/implementation/U2-03/source_registry.json", "B25态保持，本轮零改"),
    ("agent/unified/context.py", "B25态保持，本轮零改"),
    ("evaluation/unified/u1_07_harness.py", "B25态保持，本轮零改"),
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
    "record_type": "U2-04 pre_final48_report v6（B31 四硬缺口修复+R1-R4维持+v4归档缺陷披露；无full48；非独立审批）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 31,
    "prev_closed_turn": 30,
    "prior_version": {"path": "docs/implementation/U2-04/revisions/turn30/pre_final48_report.json",
                       "sha256": "e98fd2a713ec35242ec752d81230f2bdbd04bde45ddfc841c832f2e472ffe6f6",
                       "disposition": "原字节完整归档；其不成立声明按下条纠正（不粉饰）"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "corrections_to_b30_claims": [
        {"claim": "『四阻塞全部关闭』", "correction": "B31 root核查证明四硬缺口仍在（两阶段上限未硬执行/整批ID登记与锁缺失/async假实现/retry语义）——本回合真修并以15项真实graph fixture+真实HTTP重证"},
        {"claim": "『9/9 fixture=结构闭合充分证明』", "correction": "B30 9项无效：子代理用query且普通函数返回、无成功handler断言/async/ID批授权/三次边界/真实Bounded包装——有效有限部分=叙述扫描N1-N5+来源身份负控（仍有效并已回归）；结构性证明由本回合15项v2取代"},
        {"claim": "『v4归档18条有效』", "correction": "v4归档18条archive_path指向不存在目录（目录改名事故；副本字节=live=declared但声明路径不可解析）——v4原字节保留；本回合v5归档（写后独立实算18/18条path/archive_path is_file+SHA/size全等）为当前唯一有效归档"},
        {"claim": "B29/B30『原RT10成功』类", "correction": "B30已撤回类别题替代；本回合冻结原句真实HTTP复跑见下"},
    ],
    "phase_gate_v2": {
        "hard_caps": "轮2结果仍带工具调用→子handler零IO诚实终止（SYNTHESIS_TOOL_CALLS_REFUSED）；第3次wrap_model_call在handler前拒绝（PHASE_CAP_PARENT_REQUEST_DENIED）；父请求实测=2",
        "batch_registration": "轮1结果在任何子handler前整批校验/RLock原子登记call_id→canonical（TASK_TARGET_ALIASES归一；空/重复/跨目标冲突ID/未知名/GP/别名+规范重复→整批拒绝如BATCH_EMPTY_OR_DUP_ID/BATCH_DUPLICATE_TARGET——零子IO）；执行门仅放行登记ID+同target，各ID/target一次消费（ALREADY_CONSUMED_DENIED/ID_TARGET_MISMATCH_DENIED/UNREGISTERED_ID_DENIED实测）",
        "async": "awrap_model_call/awrap_tool_call真await实现，与sync共享同一批/原子状态（B9并发实测恰一成功一拒；B9b已消费ID再用拒）",
        "retry": "supervisor整体自动重试取消（已派发流程绝不自动重启；业务缺资料/瞬时错误诚实失败；失败预扣已入原预算）；session/research同预算重试保持（披露）",
        "budget": "冻结supervisor 4/framework 12/各cap/180s零改；C项=真实UnifiedBoundedChatModel生产预扣包装（patch模型模块内bounded_post_chat transport；生产model.py零改）：attempt1真实预扣+真实MODEL_UNAVAILABLE、attempt2同budget/同绝对deadline/同owner成功——真实两笔扣账、零begin_turn_budget新建、4满零新HTTP"},
    "verification": {
        "fixture_v2": {"path": "docs/implementation/U2-04/evidence/turn31_graph_fixture_result.json",
                        "checks": "15/15：A正常mixed各目标恰一次+父恰2次+bind_tools轮1仅task+policy真实扣账；B1轮2伪造task诚实终止(零额外handler)；B2第3次父请求handler前拒；B3同ID跨目标整批拒；B4空ID拒；B5同target异ID拒；B6别名+规范重复拒；B7未登记/GP/FS/todo零IO拒；B8过期deadline policy拒零扣账；B9 async并发同target恰一过+B9b已消费ID再拒；C真实Bounded包装两笔扣账+桶满零HTTP"},
        "regressions": "identity v2 11/11（B29字节保留+新路径）、叙述位置负控6/6（b30探针）——本回合结构性改动后重跑确认",
        "real_http_T143400": {"dir": "output/unified/u2_04_20261211T143400",
                               "binding": "docs/implementation/U2-04/evidence/turn31_http_binding.json",
                               "pre_state": "turn31_pre_http_source_state.json（runtime=69a5a565…=archive v5 entry0）",
                               "CE01": {"guard": "published", "core_rows": 4, "report_sha256": "6c0dcfcb…", "sources": 6},
                               "RT10_frozen": {"guard": "published", "report_sha256": "6b5cb6db…",
                                                "report_content": "904/7288/0.1240/2017-11全在",
                                                "sources": 6, "tokens": {"-3.8": True, "2018-07-13": True}},
                               "RT07": {"guard": "published", "sources": 7},
                               "CE08": {"guard": "partial_failure", "core_rows": 4, "sources": 0,
                                         "mixed": [["part_commerce_analysis_agent", True], ["part_web_research_agent", False]]},
                               "post_runtime_equal_archive": True},
        "trio": {"run_dir": "evaluation/unified/results/formal_20261211T145003",
                  "scorer": {"U1B-RT-10": "passed:true", "U1B-CE-01": "passed:true", "U1B-FL-06": "passed:true"},
                  "FL06": "commerce succeeded/verified+KB诚实失败隔离",
                  "RT10_runner_guard": "published+6sources+IBGE tokens"},
        "api_core_note": "HTTP core_numbers按冻结数值面仅含monthly/品类面——RT10 cohort(logistics)报告的M13数字仅在Report不在API core（numbers_rows=0如实；不为phase修复扩M13 UI投影）；CE01 4core=3distinct+m01重复如实"},
    "prior_claims_kept": "原30/32+16/16+五musttrue+acceptance=false；B30首轮因果拒/CE08不授权数拒原件保留；原RT10成功错误声明已在B30撤回并维持",
    "source_archive_v5": {"path": arch_dir,
                           "created_at_utc": arch_man.get("created_at_utc"),
                           "file_count": 18, "valid_entry_count": 18,
                           "manifest_sha256": sha(REPO / arch_dir / "manifest.json"),
                           "runtime_sha": sha(REPO / "services/unified_runtime.py"),
                           "independent_recheck": "写后独立实算18/18 path/archive_path is_file+SHA/size全等",
                           "prior_archives": "v2/v3/v4原字节不改（v4缺陷见corrections）"},
    "nf2_note": "NF2v4历史10authority不倒填；6old=root旧档实算；new=当前实算",
    "denominator": {"prior_full_runs": 3, "fixed_run": 1, "partial_startup_tree": 1,
                     "local_diagnostic_runs": ["formal_20261211T085444", "formal_20261211T091455",
                                                "formal_20261211T104115", "formal_20261211T142444",
                                                "formal_20261211T145003"],
                     "engineering_debug_iterations": "unknown（部分失败fixture/中间观察未全存档；root观测e3b45d4…等已保留件如实引用；不臆造all_attempts_retained=true）",
                     "known_retained_failures": ["B30首测RT10因果拒", "B30首测CE08不授权数拒",
                                                  "B31 graph fixture调试过程（Temp/dbg_b31.py；中间异常为fixture自身bug：类名/导入/断言面——生产源未回退）"]},
    "manifest_actual": {"file_count": stage_manifest.get("file_count"),
                         "roots_count": len(stage_manifest.get("roots") or [])},
    "changed_files_six_paths": six_paths,
    "limitations": ["显式月份近况answer='None'既有形态保留", "CE04/CE07评分器否定盲区假阴性保留",
                     "CE03一case两表达式分母不改", "I1旧fixture未找回（Doris数据完整）",
                     "早3全量per-run源码绑定缺口永久保留", "RT10 API core无M13数字（仅Report）如实分列"],
    "written_at_utc": now_utc,
}

with open(U4 / "pre_final48_report.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48 v6 written")
