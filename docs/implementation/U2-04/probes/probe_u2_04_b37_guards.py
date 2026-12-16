# -*- coding: utf-8 -*-
"""probe_u2_04_b37_guards.py — B37 两守卫缺口受控探针（正式证据件；非真实联网）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO / "agent"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified.specialists import _claim_gate_state  # noqa: E402
from unified_response import compose_response  # noqa: E402
from unified_runtime import UnifiedRuntime  # noqa: E402
from unified_source_registry import citation_view  # noqa: E402

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def main() -> int:
    # 守卫1：真实WS38 citation_view 四事实 + 真实compose_response（root复现）
    pack = {"local_sources": [citation_view("webshoppers_ws38_2018h1")]}
    wl = UnifiedRuntime._numeric_whitelist_from_research_pack(pack)
    tests = {
        "上半年实际金额为23.6十亿BRL。": "published",
        "上半年实际金额为23600百万BRL。": "published",
        "上半年实际金额为23600000百万BRL。": "verification_failed",
        "全年预期客单价为445000 BRL。": "verification_failed",
        "上半年实际金额为-23.6十亿BRL。": "verification_failed",
    }
    for text, exp in tests.items():
        r = compose_response(request_id="b37", core_factrefs=[],
                              main_sections={"intro": "x", "narrative": text,
                                              "background": ""},
                              evidence=[], mixed_parts=None,
                              authorized_values=wl or None, numeric_expected=False)
        check("G1_unit[" + text[:22] + "]", r.get("status") == exp,
              got=r.get("status"), expect=exp)

    # 守卫2：CE07 claim-gate 五态 + normal 不启用
    q = ("请核验这个说法是否成立：2018年卡车罢工让巴西电商损失了"
          "407.2 million BRL。")
    packs = {
        "binary_cvm": {"fetch": {"excerpt": "%PDF-1.4 ... binary garbage ..."},
                        "results": [{"title": "UOL 407,2 mi", "url": "u"}]},
        "empty": {"fetch": {"excerpt": ""},
                   "results": [{"title": "x", "url": "u"}]},
        "readable_unrelated": {"fetch": {"excerpt": "今天的天气预报：多云，25度。"},
                                "results": [{"title": "y", "url": "u"}]},
        "snippet_only": {"fetch": {"error": "FETCH_DISABLED"},
                          "results": [{"title": "UOL 407,2 mi", "url": "u"}]},
        "matching_readable": {"fetch": {"excerpt": "据调查，罢工期间电商销售额"
                                                      "减少了407.2 million BRL。",
                                         "status": "ok"},
                               "results": [{"title": "z", "url": "u"}]},
    }
    for name, pk in packs.items():
        st = _claim_gate_state(q, pk)
        exp_sup = (name == "matching_readable")
        check("G2_claim[" + name + "]",
              st is not None and st["supported"] == exp_sup,
              supported=(st or {}).get("supported"),
              status=(st or {}).get("excerpt_status"))
    normal = _claim_gate_state(
        "2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。",
        {"fetch": {"excerpt": "x"}, "results": []})
    check("G2_normal_research_gate_inactive", normal is None)

    result = {"record_type": "U2-04 turn37 B37 guards probe（真实WS38四事实/"
               "真实compose_response/真实claim-gate纯函数；非真实联网）",
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = REPO / "docs/implementation/U2-04/evidence/turn37_guards_probe_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
