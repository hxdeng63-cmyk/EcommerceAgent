# -*- coding: utf-8 -*-
"""gen_prefinal_v3.py — U2-04 pre_final48_report v3（turn27；三点局部修正）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U4 = os.path.join(REPO, "docs", "implementation", "U2-04")
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
manifest = json.load(open(os.path.join(U4, "evidence", "stage_manifest.json"), encoding="utf-8"))
prior = json.load(open(os.path.join(U4, "revisions", "turn26", "pre_final48_report.json"),
                        encoding="utf-8"))

SIX = [
    ("services/unified_runtime.py",
     "B26来源身份关联（tool_call_id→subagent_type）+turn27重复/冲突ID歧义fail-closed（同ID多target→归属None+_task_id_ambiguous，不进trusted source/delivered/白名单；同ID同target不视为歧义；后项不覆盖前项）"),
    ("services/unified_response.py", "本轮零改（B22批准态保持）"),
    ("agent/unified/specialists.py",
     "FL06混合句拆分+A2完整有界视图+物流路由PMS+整份全文许可拒供+prompt纪律（B25/B26态保持，本轮零改）"),
    ("docs/implementation/U2-03/source_registry.json",
     "B4 ABIN publisher订正（B25态保持，本轮零改）"),
    ("agent/unified/context.py",
     "B5 规则4显式月份排除（B25态保持，本轮零改）"),
    ("evaluation/unified/u1_07_harness.py",
     "B6 t5/t6冻结case逐字字面（B25态保持，本轮零改；C25范围专审批准）"),
]
six_paths = []
for rel, chg in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    six_paths.append({
        "path": rel,
        "old_sha256_full": sha(arch_rel),
        "old_sha256_source": f"root授权归档{arch_rel}（实算）",
        "new_sha256_full": sha(rel),
        "changes": chg,
    })

report = {
    "stage": "U2-04",
    "record_type": "U2-04 pre_final48_report v3（B27最后一轮小范围局部修正：重复ID歧义fail-closed+NF2 v4+源归档v2）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 27,
    "prev_closed_turn": 26,
    "prior_version": {"path": "docs/implementation/U2-04/revisions/turn26/pre_final48_report.json",
                        "sha256": "5517c58b0f0b8f37cef78edd20dfc65b1f825eb19c0b4ea6859d45bf9ecc1a64",
                        "disposition": "原字节完整归档（不覆盖）"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "point1_duplicate_id_fix": {
        "finding": "_extract_sub_summaries对taskID字典last-wins——异常父模型同批Knowledge+Research复用同一非空ID且Research排后时，Knowledge ToolMessage会被当Research（静态可达条件；未执行复现，不称真实攻击已发生；常规唯一ID原漏洞B26已关闭）",
        "fix": "同ID被多个不同subagent_type复用→该ID不可信：挂靠其上的sub_summary归属判None+_task_id_ambiguous=True，不进trusted source/delivered/叙述白名单；同ID同target不视为歧义；诚实失败/不足语义保留（delivered不含web_research→partial如实）；零额外调用/全局状态，不改框架/调度/model.py",
        "fixture_v2": {"path": "docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json",
                        "checks": "11/11：原v1七项语义保持+F6同ID Knowledge→Research不授信+F7逆序不授信+F8正常唯一ID真实链不变+F9歧义ID上ok:false不授信且失败保留",
                        "v1_regression": "probe_source_identity_fixture.py 7/7 仍过（原7项证据路径不覆盖）",
                        "scope_note": "控制图/消息；明确非真实网络/非实际攻击复现"},
        "real_compat_basis": "仅增加歧义拒绝且真实唯一ID链行为不变（F8+v1回归7/7证明）——按root口径引用B26实际CE01/RT07兼容实证，不重复真实网络；最终full48将覆盖",
        "new_runtime_sha": sha("services/unified_runtime.py")},
    "point2_nf2_v4": {
        "generator": "docs/implementation/U2-04/probes/gen_nf2_v4.py（可重复）",
        "output": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v4.json",
        "verification": "docs/implementation/U2-04/evidence/nf2_v4_verification.json（逐行row_asserts+53归档逐件）",
        "fix": "conversation.py/context.py逐行依据自动改选C22 U2-02-review-3（SHA e28d24da…实算intact）——逐行断言path∈所选authority.fingerprints且该digest==historically_approved（非仅review文件SHA）；explicit not-covered-by-C24，不再consistent_with_c24=true；其余8项C24不变",
        "machine_assertions_all_true": 13,
        "invariants_unchanged": "原10路径/恰2失配（runtime+registry）/53字节0失配/真实UTC/rev3/原签名",
        "v3_retained": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v3.json（原字节不动）"},
    "point3_source_archive_v2": {
        "path": "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353/",
        "file_count": 18, "valid_entry_count": 18,
        "created_at_utc": "2026-12-11T01:33:53.863657+00:00（真实UTC；目录名仅标签）",
        "fixes_vs_v1": "去掉不存在的cases/manifest.json（不再present:false占位）；改用真实freeze_manifest.json（55def0f6…=run冻结一致）+实际docs/implementation/runtime/U1_case_freeze_adoption.json；剔除pre_final48报告（历史报告留revisions与root70快照，非生产源成员）；任一路径缺失即报错停",
        "asserts": "逐条live==archive==declared（脚本内断言，mismatch即exit3）；file_count=实际归档数=有效条目数",
        "launcher": "start_unified.ps1=36e1fa5b63874c9d…（root已核与原C16批准一致）；stop同批；不改启动器",
        "runtime_in_archive": sha("services/unified_runtime.py") + "（turn27歧义修复后新字节；非旧3cfd/ed84）",
        "full48_binding_plan": "最终full启动时写不可变pre-run binding（本manifest SHA/命令/UTC/namespace）→完成后写start/end源一致链接，不编辑旧run_manifest"},
    "prior_full_runs": prior.get("prior_full_runs"),
    "semantic_proxy_notes": prior.get("semantic_proxy_notes"),
    "historical_provenance": prior.get("historical_provenance"),
    "answer_none_limitation": prior.get("answer_none_limitation"),
    "denominator": {
        "prior_full_runs": 3, "prior_attempt_cases": 144,
        "note_144": "144=三轮已执行case记录数（含FL/CI fixture治理例），非全部真实LLM/SQL/网络案例",
        "local_attempts": {"B24_NF1": 8, "B25_key_local": 6, "B25_CI06": 1, "B26_FL06": 1,
                            "B26_source_identity_fixture": 7, "B27_source_identity_fixture_v2": 11,
                            "B27_v1_regression": 7},
        "partial_startup_tree": "evaluation/unified/results/formal_20261211T002423（3文件）已入总账",
        "all_attempts_retained": True, "retries_to_green": "unknown（维持撤回）"},
    "manifest": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                  "file_count": manifest["file_count"], "roots": manifest["roots"]},
    "changed_files_six_paths": six_paths,
    "limitations": [
        "CE04/CE07评分器否定盲区=语义代理假阴性（原fail保留不改判）",
        "CE03一case两表达式（正常32分母不改）",
        "显式月份近况Report成功但answer='None'（既有响应形态）局限保留",
        "重复ID歧义为静态可达条件（未执行复现）——fail-closed已封；不称真实攻击已发生",
        "I1旧fixture原字节未找回（既有限制；Doris业务数据未丢失；旧72raw完整）"
    ],
    "written_at_utc": now_utc,
}

with open(os.path.join(U4, "pre_final48_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48 v3 written; six_paths:", len(six_paths))
