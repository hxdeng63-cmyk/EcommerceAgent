# -*- coding: utf-8 -*-
"""独立纯源候选集生成器（M4 语义标签支持）。
输入：data/processed/m4_reviews/{corpus_manifest.json,review_key_map.jsonl}
输出：每 case 的 candidate_keys（确定性排序 = sha256(seed|review_key) 升序）。
不 import 任何被测检索/分析模板；仅 json/hashlib/sort。结构化过滤只用 03 已存在
业务字段：score_band / logistics / customer_state / purchase_ym。"""
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
MAP = REPO / "data/processed/m4_reviews/review_key_map.jsonl"
SEED = "m4-corpus-seed-20261204"

FILTERS = {
    "P1": {"score_band": ["bad"], "logistics": ["late"], "purchase_ym": ["2018-03"]},
    "P2": {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-07"]},
    "P3": {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-02"]},
    "P4": {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2017-11"]},
    "P5": {"score_band": ["bad"], "logistics": ["other"], "customer_state": ["RJ"]},
    "P6": {"score_band": ["mid"], "logistics": ["late"], "customer_state": ["SP"]},
    "P7": {"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2017-06"], "customer_state": ["SP"]},
    "P8": {"score_band": ["good"], "logistics": ["late"]},
    "P9": {"score_band": ["bad"], "logistics": ["on_time"], "purchase_ym": ["2018-08"]},
    "P10": {"score_band": ["good"], "logistics": ["on_time"], "purchase_ym": ["2018-04"]},
}


def load():
    rows = []
    with MAP.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            om = r["order_metadata"]
            rows.append({
                "key": r["review_key"],
                "band": r["strata"]["score_band"],
                "lg": r["strata"]["logistics"],
                "state": om["customer_state"],
                "ym": om["purchase_ym"],
                "score": r["review_score"],
                "text": r["text"]["sanitized_text"] or "",
                "rank": hashlib.sha256((SEED + "|" + r["review_key"]).encode("utf-8")).hexdigest(),
            })
    return rows


def candidates(rows, flt):
    out = []
    for r in rows:
        if flt.get("score_band") and r["band"] not in flt["score_band"]:
            continue
        if flt.get("logistics") and r["lg"] not in flt["logistics"]:
            continue
        if flt.get("customer_state") and r["state"] not in flt["customer_state"]:
            continue
        if flt.get("purchase_ym") and r["ym"] not in flt["purchase_ym"]:
            continue
        out.append(r)
    out.sort(key=lambda r: r["rank"])
    return out


def main():
    rows = load()
    dump = {}
    for pid in sorted(FILTERS):
        cs = candidates(rows, FILTERS[pid])
        dump[pid] = [{
            "key": r["key"], "score": r["score"], "band": r["band"], "lg": r["lg"],
            "state": r["state"], "ym": r["ym"], "text": r["text"][:300],
        } for r in cs]
    out = Path(__file__).parent / "candidate_members.json"
    out.write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")
    for pid in sorted(dump):
        print(f"{pid}: n={len(dump[pid])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
