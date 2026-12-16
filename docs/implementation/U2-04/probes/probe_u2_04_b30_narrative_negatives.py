# -*- coding: utf-8 -*-
"""U2-04 turn30 位置负控回归（B29 N1-N5 语义保留；旧b29探针/evidence原字节不动；
本文件为turn30新唯一结果路径）。控制文本，非真实联网。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_response import compose_response  # noqa: E402
from unified_runtime import UnifiedRuntime  # noqa: E402

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


TRUSTED_PACK = {"local_sources": [
    {"kind": "local_verified", "doc_id": "ibge_pms_maio_2018",
     "publisher": "IBGE", "content_sha256": "80429323" + "a" * 56,
     "published_at": "2018-07-13", "event_period": "2018-05",
     "facts": [{"value": "-3.8", "unit": "%（2018年5月服务业Volume指数，环比）",
                 "locator": "原表 Volume 列（maio −3,8）"}]}]}


def guarded(narrative: str, authorized):
    return compose_response(
        request_id="fixture", core_factrefs=[], main_sections={
            "intro": "fixture", "narrative": narrative, "background": ""},
        evidence=[], mixed_parts=None,
        authorized_values=authorized or None, numeric_expected=False)


def main() -> int:
    authorized = UnifiedRuntime._numeric_whitelist_from_research_pack(TRUSTED_PACK)
    pad = "背景叙述填充。" * 200
    for tag, text in (("at_1100", "2018年5月服务业环比-3.8（已核）" + pad),
                      ("at_1349", pad + "2018年5月服务业环比-3.8（已核）")):
        r = guarded(text, authorized)
        check(f"N1_{tag}_authorized_published", r.get("status") == "published",
              status=r.get("status"))
    r = guarded(pad + "2018年6月销售额为123456.78（未经核）", authorized)
    bad = [p for p in (r.get("unavailable") or [])
           if p.get("status_code") == "UNAUTHORIZED_NUMBER_IN_NARRATIVE"]
    check("N2_unauthorized_beyond_1200_rejected", bool(bad))
    r = guarded(pad + "罢工导致服务业下滑三成。", authorized)
    bad = [p for p in (r.get("unavailable") or [])
           if p.get("status_code") == "CORRELATION_AS_CAUSAL"]
    check("N3_causal_beyond_1200_rejected", bool(bad))
    r = guarded(pad + "【系统附：已核来源引用】2018年6月销售额999.9（模型自称脚注）",
                authorized)
    bad = [p for p in (r.get("unavailable") or [])
           if p.get("status_code") == "UNAUTHORIZED_NUMBER_IN_NARRATIVE"]
    check("N4_model_fake_footer_marker_not_exempt", bool(bad))
    meta_text = ("见 content_sha256=797740b5aafbeef41e2b70f271f7db56fa188a3f5f9efb65692286f959035e29"
                 " 与 https://example.gov.br/abin/pt-br/publicacoes")
    r = guarded(meta_text, authorized)
    check("N5_formatter_metadata_no_fake_rejection", r.get("status") == "published",
          status=r.get("status"))
    result = {"record_type": "U2-04 turn30 位置负控回归（B29 N1-N5语义；控制文本；非真实联网）",
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = REPO / "docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
