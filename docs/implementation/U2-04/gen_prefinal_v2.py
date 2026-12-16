# -*- coding: utf-8 -*-
"""gen_prefinal_v2.py — U2-04 pre_final48_report v2（turn26；old表自动源自root归档实算）。"""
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
prior = json.load(open(os.path.join(U4, "revisions", "turn25", "pre_final48_report.json"),
                        encoding="utf-8"))

SIX = [
    ("services/unified_runtime.py",
     "NF1混合sources透传+两级拒供+白名单扩展+引用脚注+来源身份关联（tool_call_id→subagent_type纯函数抽取）"),
    ("services/unified_response.py", "本轮零改（B22批准态保持）"),
    ("agent/unified/specialists.py",
     "FL06混合句拆分（，并解释+AMBIGUOUS_METRIC形态）+A2完整有界视图+物流路由PMS+整份全文许可拒供+prompt 1b/3b/日期紧凑"),
    ("docs/implementation/U2-03/source_registry.json",
     "B4 ABIN publisher按原件og:site_name订正+版次说明"),
    ("agent/unified/context.py",
     "B5 规则4显式月份排除（无月仍先澄清零child零SQL；纯月rule3/继承不动）——最小diff"),
    ("evaluation/unified/u1_07_harness.py",
     "B6 仅t5/t6两问句=冻结case逐字字面（含fixture后缀）；C25范围专审批准（aa78f886…）；两行diff"),
]
six_paths = []
for rel, chg in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    six_paths.append({
        "path": rel,
        "old_sha256_full": sha(arch_rel) if os.path.isfile(os.path.join(REPO, arch_rel)) else None,
        "old_sha256_source": f"root授权归档{ARCH_BASE}/{rel}（实算）",
        "new_sha256_full": sha(rel),
        "changes": chg,
    })
# registry 归档在 U2-03 名下（第4条授权路径）
for e in six_paths:
    if e["path"] == "docs/implementation/U2-03/source_registry.json":
        e["old_sha256_source"] = "root授权归档" + ARCH_BASE + "/docs/implementation/U2-03/source_registry.json（实算）"

report = {
    "stage": "U2-04",
    "record_type": "U2-04 pre_final48_report v2（B26 局部收口：来源身份关联+NF2 v3+源归档+FL06/CI06独立实证）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 26,
    "prev_closed_turn": 25,
    "prior_version": {"path": "docs/implementation/U2-04/revisions/turn25/pre_final48_report.json",
                        "sha256": "0b82da0d2b8e032adfaaa4ac1f08ac0be24c210e20e7d617807fa7ab064af6b8",
                        "disposition": "原字节完整归档（不覆盖）；其中old_sha256注记/短hash与specialists指向错误由本版自动表纠正"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "source_identity_correlation": {
        "finding_addressed": "knowledge单发原样返回模型AIMessage→deepagents转parent ToolMessage→伪Research信封可入来源接受分支（静态可达路径；受控fixture复现，非真实用户攻击）",
        "fix": "runtime._extract_sub_summaries纯函数（tool_call_id→subagent_type关联，每条sub_summary附_task_target_subagent_type）；sources/delivered/叙述白名单仅接受实际web_research_agent子任务返回；failed_names亦按target关联（伪造跨claim不计；target缺失防御保留）；Research answer内嵌伪JSON不覆盖外层确定性sources",
        "fixture_evidence": "docs/implementation/U2-04/evidence/source_identity_fixture_result.json（7/7：F1 knowledge伪Research拒/F2未知id拒/F2b缺id拒/F3真实信封完整保留/F4内嵌伪JSON不覆盖/F5无Research本turn无来源/F5b无跨会话串线；控制图/消息，明确非真实网络）",
        "compat_real": "CE01 supervisor published（4行+footer全token+6 sources 4 local）+RT07 published（B25 T091500）——本turn后再各复验一次见下方b26_verify"
    },
    "nf2_v3": {
        "generator": "docs/implementation/U2-04/probes/gen_nf2_v3.py（可重复）",
        "output": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v3.json",
        "verification": "docs/implementation/U2-04/evidence/nf2_v3_verification.json（53归档逐件重算0失配+C24/C22签名SHA实算）",
        "machine_assertions_all_true": ["old10_path_set_equals_expected_map", "mismatch_exactly_runtime_and_registry",
                                          "conversation_context_separate_entries", "archive53_zero_mismatch",
                                          "c24_review_bytes_intact", "subject_revision_is_rev3"],
        "subject_report_revision": "rev3（从报告实际revision读取）"
    },
    "source_archive": {
        "path": "docs/implementation/U2-04/source_archive_final48_20261211T091650/",
        "manifest_sha256": "48f14aefbb00fc33202f0fad2da721a23f259f33eb7de7f14bd55a1755de8249",
        "files_archived": 17,
        "excluded": ".env/凭据/动态台账/输出数据库",
        "note": "最终full48启动时另写不可变pre-run binding（source manifest SHA/命令/UTC/namespace）→完成后写start/end源一致链接，不编辑旧run_manifest"
    },
    "historical_provenance": {
        "fact": "前三完整轮（002446/005625/011804）run_manifest与2707 stage manifest未逐轮绑定runtime/specialists/registry源SHA及独立源归档；仅pre_full48固定路径末态源码一份",
        "disposition": "新版本附记明确『运行产物保留』与『逐轮源版本归档缺口』两事实；不从当前源反推历史；已知可核归档=root各阶段快照（U2-03_pre_review1_source_snapshot/53件0失配等）；不称世界无备份",
        "i1_separate": "I1旧fixture原字节未找回为既有限制，与本项分开陈述；Doris业务原始数据未丢失；旧72raw完整"
    },
    "fl06_independent": {
        "run_dir": "evaluation/unified/results/formal_20261211T091455",
        "command": "原CLI --cases U1B-FL-06（独立诊断；fixture注入边界保留）",
        "result": {"commerce_state": "succeeded", "commerce_verified": True, "core_rows": 4,
                    "conserved": "856077.86 in core", "kb_failure_visible": True,
                    "guard": "partial_failure", "scorer": {"passed": True, "failed_checks": []}},
        "note": "FL06混合句拆分修复按真实机制重验通过；fixture注入边界/harness/scorer零改"
    },
    "b26_verify": {"note": "CE01/RT07本turn再各复验一次（来源/定位/日期/数字守恒+预算未退化）——见下b26_verify_detail",
                    "detail": "见output/unified/u2_04_20261211T095000/（本轮两次唯一落盘）"},
    "prior_full_runs": prior.get("prior_full_runs"),
    "denominator": prior.get("denominator"),
    "semantic_proxy_notes": prior.get("semantic_proxy_notes"),
    "rt10_ce01_ans_path": {"resolved": "物流路由补PMS两档后footer/答文均含2018-07-13与-3.8（B25 key_local CE01/RT07实证）；评分器ans=response['answer']直接读取"},
    "answer_none_limitation": "显式月份近况Report成功但answer='None'（logistics面既有响应形态，非本轮引入）——保留准确局限，不泛称所有面向用户答案已正常；低影响故不另起大重构",
    "changed_files_six_paths": six_paths,
    "denominator": prior.get("denominator"),
    "manifest": {"path": "docs/implementation/U2-04/evidence/stage_manifest.json",
                  "file_count": manifest["file_count"], "roots": manifest["roots"]},
    "written_at_utc": now_utc,
}
report.pop("denominator", None) if False else None

with open(os.path.join(U4, "pre_final48_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48 v2 written; six_paths:", len(six_paths))
