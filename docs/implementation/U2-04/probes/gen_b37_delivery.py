# -*- coding: utf-8 -*-
"""gen_b37_delivery.py — b37_local_delivery.json（turn37；两守卫缺口修复+局部验证）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_DIR = "docs/implementation/U2-04/source_archive_final48_v8_20261212T123857"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
arch_man = json.loads((REPO / ARCH_DIR / "manifest.json").read_text(encoding="utf-8"))
run_dir = "evaluation/unified/results/formal_20261212T123323"
run_ce05 = "evaluation/unified/results/formal_20261212T123805"
http_dirs = ["output/unified/u2_04_20261212T132500", "output/unified/u2_04_20261212T133500",
              "output/unified/u2_04_20261212T134000"]


def fp(rel):
    return {"path": rel, "sha256": sha(REPO / rel),
             "bytes": (REPO / rel).stat().st_size}


cases_assert = {
    "U1B-RT-08": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "published", "note": "23600百万形态在答文；实绩/预测身份保留"},
    "U1B-RT-10": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "published", "note": "Report三值(904/7288/0.1240)+同源IBGE引用；API无M13卡片限制保持"},
    "U1B-CE-05": {"run": run_ce05, "scorer_passed": True, "failed": [],
                   "http_guard": "published",
                   "note": "单期间纪律后head2400无六月环比形态；-3.8/2018-07-13在；脚注adjacent注记仍含'6,6'（确定性格式器、评分面answer_head2400外——如实分列）"},
    "U1B-CE-07": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "published",
                   "note": "claim-gate启用（407.2变体未命中可读原文）→确定性诚实不足+检索线索标注；无已核/成立宣称"},
    "U1B-CE-01": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "published", "note": "4core/3 distinct（m01/m02/m04）+report+6 sources同源"},
    "U1B-CE-04": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "published", "note": "跨期适用句+3真实抓取sources"},
    "U1B-CE-08": {"run": run_dir, "scorer_passed": True, "failed": [],
                   "http_guard": "partial_failure", "note": "拒供/经营数字分部语义保持"},
}

delivery = {
    "record_type": "U2-04 b37_local_delivery（turn37；两证据守卫缺口修复+局部验证；无full48）",
    "stage": "U2-04",
    "actual_execution_turn": 37,
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "operation": "local_guard_fix_and_verification_only",
    "ready_for_full48": True,
    "ready_for_review": False,
    "root_observations_verified": {
        "guard_observation_v2": {"path": "docs/implementation/runtime/U2-04_B36_root_guard_observation_v2.json",
                                  "sha256": "3fc4a397d81f13291be46d7623e6be3199d58d24fe877e04a2b263b965d7da64"},
        "claim": "23.6十亿被拒/23600000百万与445000 BRL误published；CE07同一肯定结论在可读无关/空/片段替换下均通过——均复现并修复",
    },
    "fixes": {
        "unit_guard_v2": "逐fact Decimal精确换算（去unit_all拼接/float/round）；量级判定仅用括注前unit主体（'M BRL'→百万基/'R$ bilhões'→十亿基/'BRL'→无换算）；限定实际货币单位；保留原符号不新增反号；fact面加等义负号/逗号归一（'−3,7'→'-3.7'同值——CE05根因）",
        "root_repro_5of5": {"text→expect→got": {"23.6十亿": "published✓", "23600百万": "published✓",
                                                  "23600000百万": "verification_failed✓",
                                                  "445000 BRL": "verification_failed✓",
                                                  "-23.6十亿": "verification_failed✓"},
                             "inputs": "真实WS38 citation_view四事实+真实compose_response（同root方法）"},
        "claim_gate": "_claim_gate_state纯函数（核验/核实/证实/成立/属实关键词+金额变体提取；excerpt状态=READABLE/UNREADABLE_BINARY/EMPTY/FETCH_ERROR；支持=可读且金额变体命中同源原文）——prompt注入+答案确定性覆盖（不靠模型措辞触发）；CE07四态负例+同数额可读正例全过；normal研究门不启用",
    },
    "verification": {
        "probes": {"b37_guards": fp("docs/implementation/U2-04/evidence/turn37_guards_probe_result.json"),
                    "result": "11/11（修复后源码重跑）"},
        "regressions": {"narrative_negatives": fp("docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json"),
                         "identity_v2": fp("docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json"),
                         "results": "6/6与11/11（本回合重跑）"},
        "frozen_local_http_dirs": http_dirs,
        "original_assertions": {"cases": cases_assert,
                                 "runs": {"seven_case": run_dir, "ce05_single": run_ce05}},
        "intermediate_regression_disclosed": "首轮CE05 verification_failed（token=-3.7：fact注记U+2212+逗号未归一）——root因即修（fact面等义归一）后复验published；中间失败HTTP留存T132500",
    },
    "source_archive_v8": {"path": ARCH_DIR,
                           "manifest_sha256": sha(REPO / ARCH_DIR / "manifest.json"),
                           "entries": 22, "runtime_sha": arch_man["entries"][0]["sha256"],
                           "independent_recheck": "写后22/22 path/archive_path is_file+SHA全等",
                           "prior_archives": "v1-v7原字节保留不改"},
    "kept_history": "B35/B36交付与报告原件保留；旧所有全量/归档/审批/恢复/指纹记录原字节；RT03月份绑定缺口、RT10/CE05仅Report展示限制、CE03两机械式、I-1局限、I-2恢复（pid14244）如实保持",
    "evidence_tree_note": "B35清单遗漏历史raw缺口维持披露（union策略后续适用）；本回合不改B35/B36正式件",
    "test_limitations": ["CE05脚注adjacent注记含'6,6'（确定性格式器，评分面外）——如实分列，不为分数删注记",
                          "CE07答文含407.2仅待核线索陈述（无成立/已核宣称）",
                          "claim-gate关键词面=核验/核实/验证/证实/成立/属实+金额变体（保守；未被关键词命中的核验类请求不启用——已知限制）"],
    "next": "root核证b37交付+v8后另派唯一预绑定完整48；本回合无full48、不自批",
    "written_at_utc": now_utc,
}

OUT = U4 / "b37_local_delivery.json"
OUT.write_text(json.dumps(delivery, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps({"delivery": str(OUT.relative_to(REPO)).replace("\\", "/"),
                   "delivery_sha256": sha(OUT),
                   "archive": ARCH_DIR, "entries": len(arch_man["entries"])},
                  ensure_ascii=False, indent=1))
