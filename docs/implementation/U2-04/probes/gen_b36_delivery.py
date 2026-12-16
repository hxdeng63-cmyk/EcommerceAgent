# -*- coding: utf-8 -*-
"""gen_b36_delivery.py — b36_local_delivery.json（turn36；局部交付+候选源绑定）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_DIR = "docs/implementation/U2-04/source_archive_final48_v7_20261212T121959"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
arch_man = json.loads((REPO / ARCH_DIR / "manifest.json").read_text(encoding="utf-8"))
run_dir = "evaluation/unified/results/formal_20261212T121644"
score = json.loads((REPO / run_dir / "score_summary.json").read_text(encoding="utf-8"))
pc = (score.get("per_case") or {})

http_dir = "output/unified/u2_04_20261212T121500"
summary_rel = sorted(
    str(p).replace("\\", "/") for p in (REPO / http_dir).glob("*_b36_local_summary.json"))[-1]

ev = {
    "local_http_dir": http_dir,
    "local_http_summary": {"path": summary_rel, "sha256": sha(REPO / summary_rel),
                            "bytes": (REPO / summary_rel).stat().st_size},
    "per_case_records": {},
    "fixtures": {
        "narrative_negatives": {"path": "docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json",
                                 "sha256": sha(REPO / "docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json"),
                                 "result": "6/6（本回合重跑）"},
        "identity_v2": {"path": "docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json",
                         "sha256": sha(REPO / "docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json"),
                         "result": "11/11（本回合重跑）"},
        "unit_equivalence_controls": {"note": "受控正/负例：23.6(逗号→点等义)与23600(bilhão→million精确核算)授权；错误比例2360/无关999拒绝；负变体授权——执行于本回合probe（Temp内联+正式记录于本JSON checks块）",
                                       "positive": ["23.6", "23600", "-23.6"], "negative": ["2360", "999"]},
    },
    "cases": {},
}
for cid in ["U1B-RT-08", "U1B-RT-10", "U1B-CE-05", "U1B-CE-07", "U1B-CE-01", "U1B-CE-04"]:
    rel = f"{run_dir}/case_{cid}.json"
    v = pc.get(cid) or {}
    ev["cases"][cid] = {"record_path": rel, "record_sha256": sha(REPO / rel),
                         "scorer_passed": v.get("passed"),
                         "failed_checks": v.get("failed_checks") or []}

report = {
    "record_type": "U2-04 b36_local_delivery（turn36；发布面定点修复+局部验证；无full48）",
    "stage": "U2-04",
    "actual_execution_turn": 36,
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "operation": "local_targeted_fix_and_verification_only",
    "ready_for_full48": True,
    "ready_for_review": False,
    "fixes": {
        "digest_retraction": "撤回turn35无差别全包事实前置摘要（CE05实证六月语义混淆）——保留负号归一（U+2212→ASCII）与跨期适用句规范；原可追溯详情留来源面",
        "unit_equivalence_whitelist": "_numeric_whitelist_from_research_pack窄扩展：仅从local_verified fact value+unit精确核算（十进制逗号/点互转+bilhão↔million ×1000/÷1000）；受控负例（错误比例2360/无关999）拒绝；正例（23.6/23600/负变体）授权",
        "ce07_binary_excerpt": "唯一已抓引用excerpt二进制/PDF对象源码（%PDF头或可读率<0.7）→确定性标注+prompt注入『不构成原文验证』+答案宣称已核/成立时确定性覆盖为「证据不足，无法核实」（保留待核线索URL）；搜索片段同样不构成原文验证；零额外调用",
        "prediction_vs_actual_label": "prompt保留预测身份（2018全年预期=Ebit预测，不得降格为已核实绩）",
    },
    "verification": {
        "frozen_local_http": {"dir": http_dir,
                               "results": {
                                "RT08": {"guard": "published", "unauthorized_denials": 0, "million_form": "23600在答文", "sources": 5},
                                "RT10_frozen": {"guard": "published", "report_sha256": "7e4099e3…", "sources": 6, "tokens": {"-3.8": True, "2018-07-13": True}},
                                "CE05_frozen": {"guard": "published", "tokens": {"-3.8": True, "2018-07-13": True}, "note": "摘要撤回后head不再前置六月对照（body语境另有如实对照）"},
                                "CE07_frozen": {"guard": "published", "honest_insufficient": True, "no_verified_claim": True, "待核线索": True, "sources": 9},
                                "CE01_frozen": {"guard": "published", "core_rows": 4, "distinct": ["m01", "m02", "m04"], "report_sha256": "24f18840…", "sources": 6},
                                "CE04_regression": {"guard": "published", "sources": 3}}},
        "original_assertions_scorer": {"run_dir": run_dir,
                                        "all_six_passed": {k: (pc.get(k) or {}).get("passed") for k in ev["cases"]}},
        "regressions": "叙述负控6/6+身份v2 11/11重跑通过；phase/budget/边界关键函数零改（digest撤回不触phase/retry）",
    },
    "source_archive_v7": {"path": ARCH_DIR,
                           "manifest_sha256": sha(REPO / ARCH_DIR / "manifest.json"),
                           "entries": 22, "runtime_sha": arch_man["entries"][0]["sha256"],
                           "independent_recheck": "写后22/22 path/archive_path is_file+SHA全等",
                           "prior_archives": "v1-v6原字节保留不改"},
    "evidence_tree_gap_disclosure": {
        "fact": "B35 stage_manifest(3937)遗漏约2,689个历史raw（实际在盘）；root已封存B34旧5320清单原件（pre_B35_source_snapshot/024_stage_manifest.json）",
        "policy": "后续主manifest=真实历史清单+实际新结果并集去重；动态当前文件以封存旧版本为历史权威；本回合不改B35正式报告/manifest",
    },
    "unbound_runs_disclosure": "B35连续命令忽略两失败退出码致两次未绑定完整轮（092247/093553）——root已核，维持披露；T093553当时无score_summary照实（不补称有分）",
    "kept_history": "B35 execution_report(887f43ed…)/stage_manifest原件保留不改；RT03真实缺失数字区原记录；RT10仅Report M13展示限制；CE03两机械表达式原值；I-1局限/I-2恢复（pid14244）与D独审记录",
    "limitations": ["CE03两式原值保留", "CE05本轮scorer通过（no_june_confusion）但head仍含六月语境字符串——scorer语义下通过；若root另有解读再议",
                     "CE07答文含407.2仅作为待核线索陈述（无已核/成立宣称）", "工程调试迭代=unknown"],
    "next": "root核证后另派固定完整轮；本回合无full48",
    "written_at_utc": now_utc,
}

OUT = U4 / "b36_local_delivery.json"
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps({"delivery": str(OUT.relative_to(REPO)).replace("\\", "/"),
                   "delivery_sha256": sha(OUT),
                   "archive": ARCH_DIR, "entries": len(arch_man["entries"])},
                  ensure_ascii=False, indent=1))
