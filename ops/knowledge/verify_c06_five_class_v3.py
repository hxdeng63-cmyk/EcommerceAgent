"""C06 live read-only 5-class retrieval, citation, and 0.24 no-answer gate verifier.

Queries ONLY the published 93-doc ``commerce-kb-514-v2`` dataset (read-only).
Does NOT touch legacy datasets, C04 review indexes, or ``release/current.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from services.commerce_knowledge_retrieval_v3 import DEFAULT_MIN_SIMILARITY, rerank_and_gate  # noqa: E402

DEFAULT_DATASET_ID = "094684126c9e4cdfbeda147baa8dc981"

DEFAULT_PROBES: tuple[tuple[str, str], ...] = (
    ("Schema_KB", "dwd_fact_order 表结构 主键 字段"),
    ("Metrics_KB", "M01 月度商品成交额 delivered 口径"),
    ("Analysis_KB", "RFM 客户分层分析工具方法"),
    ("Business_KB", "Olist 巴西电商业务背景 物流延迟 法规"),
    ("Reports_KB", "2018年5月21日巴西卡车司机罢工事件报告事实"),
    ("NO_ANSWER", "火星基地量子推进器2099年财报净利润"),
)


def run_verification(
    *,
    dataset_id: str = DEFAULT_DATASET_ID,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
    output_path: Path | None = None,
) -> dict:
    load_dotenv(REPO.parents[1] / ".env")
    load_dotenv(REPO / ".env")
    base_url = (os.getenv("RAGFLOW_BASE_URL") or "http://127.0.0.1:9380").rstrip("/")
    api_key = os.getenv("RAGFLOW_API_KEY") or ""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    results = []
    all_ok = True
    for expected, query in DEFAULT_PROBES:
        resp = requests.post(
            f"{base_url}/api/v1/retrieval",
            headers=headers,
            json={"question": query, "dataset_ids": [dataset_id], "top_k": 30, "similarity_threshold": 0.1},
            timeout=30,
        )
        body = resp.json()
        chunks = (body.get("data") or {}).get("chunks") or []
        gated = rerank_and_gate(query, chunks, min_similarity=min_similarity, top_k=5)
        if expected == "NO_ANSWER":
            ok = (gated["answered"] is False) and (gated["refusal_reason"] == "NO_EVIDENCE_BELOW_SIMILARITY_THRESHOLD")
            top1_class = None
            top1_doc = None
            top1_sim = gated["max_raw_similarity"]
        else:
            top1 = gated["top_hits"][0] if gated["top_hits"] else None
            top1_class = top1["kb_class"] if top1 else None
            top1_doc = top1["doc_name"] if top1 else None
            top1_sim = top1["similarity"] if top1 else 0.0
            ok = bool(gated["answered"] and top1_class == expected and gated["citations"])
        if not ok:
            all_ok = False
        results.append(
            {
                "expected": expected,
                "query": query,
                "ok": ok,
                "answered": gated["answered"],
                "refusal_reason": gated["refusal_reason"],
                "max_raw_similarity": gated["max_raw_similarity"],
                "top1_class": top1_class,
                "top1_doc": top1_doc,
                "top1_similarity": top1_sim,
                "citations_n": len(gated["citations"]),
            }
        )

    tz = timezone(timedelta(hours=8))
    receipt = {
        "schema": "commerce-c06-five-class-retrieval-verify@1",
        "verified_at": datetime.now(tz).isoformat(timespec="seconds"),
        "dataset_id": dataset_id,
        "dataset_name": "commerce_kb_514_commerce-kb-514-v2",
        "min_similarity": min_similarity,
        "all_probes_passed": all_ok,
        "probes": results,
        "c04_review_dataset_touched": False,
        "release_current_touched": False,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-id", default=DEFAULT_DATASET_ID)
    parser.add_argument("--min-similarity", type=float, default=DEFAULT_MIN_SIMILARITY)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    receipt = run_verification(
        dataset_id=args.dataset_id,
        min_similarity=args.min_similarity,
        output_path=args.output,
    )
    for p in receipt["probes"]:
        print(
            f"{p['expected']:12s} | ok={p['ok']} | answered={p['answered']} | top1={p['top1_class']} ({p['top1_doc']}) | max_sim={p['max_raw_similarity']}"
        )
    print("ALL_PROBES_PASSED:", receipt["all_probes_passed"])
    return 0 if receipt["all_probes_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
