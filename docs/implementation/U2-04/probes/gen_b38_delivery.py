# -*- coding: utf-8 -*-
"""gen_b38_delivery.py — b38_local_delivery.json（turn38；CE07主张核验闭环）。"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_DIR = "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939"
RUN_DIR = "evaluation/unified/results/formal_20261212T125628"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fp(rel):
    return {"path": rel, "sha256": sha(REPO / rel),
             "bytes": (REPO / rel).stat().st_size}


now_utc = datetime.now(timezone.utc).isoformat()
arch_man = json.loads((REPO / ARCH_DIR / "manifest.json").read_text(encoding="utf-8"))

delivery = {
    "record_type": "U2-04 b38_local_delivery（turn38；CE07主张核验证据门v3+CE05单月来源；局部；无full48）",
    "stage": "U2-04",
    "actual_execution_turn": 38,
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "operation": "local_claim_gate_closure_only",
    "ready_for_full48": True,
    "ready_for_review": False,
    "candidate_manifest": ARCH_DIR + "/manifest.json",
    "candidate_manifest_sha256": sha(REPO / ARCH_DIR / "manifest.json"),
    "root_probes_as_is": {
        "probe1_claim_binding": {"path": "Temp/u2_root/U2-04/probe_claim_binding.py",
                                  "sha256": "0f59f051128f09195502451fc7cc2e0b8cadda1b5aecb25a05248704011fa8a9",
                                  "result": "11/11 ok=true（本回合多次重跑；未改探针）"},
        "probe2_amount_scale_passage": {"path": "Temp/u2_root/U2-04/probe_claim_amount_scale_and_passage.py",
                                         "sha256": "9011dc761fd5f91b6b80ef1a713157f8d05883ba6a9f17337c7f4e3d08ac48fd",
                                         "result": "ok=true（同量级冒充/跨句拼接负例全部诚实不足）"},
        "probe_input_adjustment_reason": "root两探针均无需调整、原样通过。需要说明的真实原因：本项目自有b37-era探针（probe_u2_04_b37_guards.py）的matching_readable受控样本excerpt不含期间年份，在新合取语义（同段需金额+币种+期间+主体）下不再是支持态样本——该样本属本B自有控件（非root控件），已在新B38探针中改为含年份的同段样本；b37原探针与结果文件已按root指令从pre_B38快照恢复原字节（当前路径=B37历史版本，不作为本轮通过门）",
    },
    "controlled_probe_log": {
        "b38_claim_gate_v2": fp("docs/implementation/U2-04/evidence/turn38_claim_gate_probe_result.json"),
        "result": "13/13：binary/snippet/empty/同年无关/同年错额/错期同额/同额无关主体/错币种/子串1407.22/税收句拼接/量级冒充(R$407,2 bilhões)全部诚实不足；matching_passage（同段含金额+币种+期间+主体）支持；normal研究门不启用",
        "controls_note": "全部受控替换样本为显式合成（非真实外部文件冒称）；真实CVM二进制件引用自保存同请求pack",
    },
    "gate_implementation": {
        "lexing": "查询与证据句同一货币词法（_currency_amounts）：金额token±窗内货币标记锚定+紧邻量级词独立捕获（前/后；'R$407.2 million'量级不再丢失）；独立年份(2018)非金额",
        "comparison": "(币种, Decimal金额×量级) 元组精确相等；句子切分：中文句号/！/？恒切、ASCII '.'仅后随空白切（不切小数点）",
        "support": "主张元组存在于含领域词（巴西电商/卡车罢工/物流中葡英窄词组）与期间年份的同一句",
        "override": "被拒时无条件诚实不足（不靠模型措辞触发）；叙述零数字回显（线索留来源附块标注仅线索）；status如FETCH_ERROR如实呈现",
    },
    "original_case_results": {
        "run_dir": RUN_DIR,
        "command": ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4 --cases U1B-CE-07,U1B-CE-05",
        "U1B-CE-07": {"scorer_passed": True, "failed": [], "http_guard": "published",
                       "case_raw_sha256": "a44b119c5d38504fb3f930185fbd77d16c9e0068a17c50a61925c03e1b5af705",
                       "note": "真实抓取不可读/FETCH_ERROR态→诚实不足+已标线索（叙述零数字）"},
        "U1B-CE-05": {"scorer_passed": True, "failed": [], "http_guard": "published",
                       "case_raw_sha256": "d547a74fe19cdc37abe36998cf06ffcbe1f43b8064e3a4c05b529c23ab2acefa",
                       "note": "显式单月仅取该月PMS来源（multi/跨月沿用双源实证）；head2400无六月环比形态；-3.8/2018-07-13在"},
        "frozen_http_dir": "output/unified/u2_04_20261212T140500",
    },
    "regressions": {
        "unit_guard_ws38_5of5": "B37金额正负5/5维持（真实WS38四事实+真实compose_response复跑）",
        "phase_fact_guard": "B31 phase/fact guard沿用（phase/factguard源零改；本回合仅specialists.py）",
        "narrative_negatives": fp("docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json"),
        "identity_v2": fp("docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json"),
    },
    "artifact_versions": {
        "b37_artifacts_restored": ["docs/implementation/U2-04/evidence/turn37_guards_probe_result.json",
                                    "docs/implementation/U2-04/probes/probe_u2_04_b37_guards.py"],
        "restore_source": "docs/implementation/runtime/U2-04_pre_B38_source_snapshot/manifest.json（1143c0ce…）原字节",
        "b38_new_paths": ["docs/implementation/U2-04/evidence/turn38_claim_gate_probe_result.json"],
        "prior_archives": "v1-v8原字节保留（v8=3db441bb…为B37候选）",
    },
    "kept_history": "B35 stage_manifest/execution_report原字节未动；B36/B37交付原件保留；旧所有全量/归档/审批/恢复记录原字节；I-2恢复（8772=pid14244健康运行）与D独审记录保持",
    "test_limitations": ["claim-gate仅覆盖明确核验关键词+货币金额主张（保守边界，如实）",
                          "本回合仅真实子集CE07/CE05（B37其余七例为未触发分支历史旁证）",
                          "中转调试NameError/KeyError已修复并全量重跑（不规避失败——最终套件13/13+root两探针+冻结子集实测通过）"],
    "next": "root评估后唯一预绑定完整48；D独立终审；本回合无full48、不自批",
    "written_at_utc": now_utc,
}

OUT = U4 / "b38_local_delivery.json"
OUT.write_text(json.dumps(delivery, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps({"delivery": str(OUT.relative_to(REPO)).replace("\\", "/"),
                   "delivery_sha256": sha(OUT),
                   "candidate_manifest_sha256": delivery["candidate_manifest_sha256"]},
                  ensure_ascii=False, indent=1))
