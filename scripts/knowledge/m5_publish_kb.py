"""M5-01 KB 发布/运维 CLI（scripts/knowledge/m5_*）。

子命令：verify-views / precheck / publish / status / rollback-drill / smoke / postcheck。
真实变更（POST/DELETE）仅 publish 与 rollback-drill 内部的 ensure/reconcile 面；其余只读。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/knowledge"))

import commerce_knowledge_release as rel  # noqa: E402


def cmd_verify_views() -> int:
    """源条目 vs 实际视图只读核验（按对象路由受控读面）：
    - M4 v1 白名单视图 → m4_doris_client.execute_m4
    - m4_v_review_evidence_v2 → m4_corpus_client.execute_corpus（v2 白名单）
    - m4_review_index_map / m4_review_sanitized_text（operator 表，app 无直查授权=设计）
      → 经批准 v2 投影只读代理核验
    - D07 视图 → doris_client.execute_approved
    """
    import doris_client as doris
    from m4_corpus_client import execute_corpus

    manifest = rel.load_manifest()
    schema_entries = [e for e in manifest["entries"] if e["ktype"] == "schema"]
    results = []
    failed = 0
    for e in schema_entries:
        view = e["entry_id"].split(":")[-1]
        sql = f"SELECT COUNT(*) AS n FROM commerce_dw.{view}"
        try:
            if e["entry_id"].startswith("schema:m4:"):
                if view in ("m4_review_index_map", "m4_review_sanitized_text"):
                    # operator 表：app 账户按设计无直查授权 → 经批准 v2 投影代理核验。
                    # NB-2 强化：读 n 并对照 pointer expected（index_map_rows=800）；
                    # 代理证明强度=v2 视图可查且计数匹配 pointer 期望，非直接验证基表完整 Schema。
                    res = execute_corpus(
                        "SELECT COUNT(*) AS n FROM commerce_dw.m4_v_review_evidence WHERE index_ready=1 LIMIT 10",
                        row_cap=10,
                        timeout_s=60,
                    )
                    rows = res.get("rows")
                    n = rows[0][0] if rows and isinstance(rows[0], (list, tuple)) else None
                    pointer = json.loads(
                        (REPO / "knowledge/generated/m4/release/index_pointer.json").read_text(encoding="utf-8")
                    )
                    expect = (pointer.get("expected_counts") or {}).get("index_map_rows")
                    ok = n is not None and expect is not None and int(n) == int(expect)
                    results.append(
                        {
                            "view": view,
                            "ok": ok,
                            "count": n,
                            "expected": expect,
                            "via": "v2_projection_proxy（operator 表无直查授权=设计；"
                            "证明=v2 视图可查且计数==pointer 期望，非直查基表 Schema）",
                        }
                    )
                    if not ok:
                        failed += 1
                    continue
                res = execute_corpus(sql, row_cap=10, timeout_s=60)
                rows = res.get("rows")
            else:
                res = doris.execute_approved(sql, row_cap=10)
                rows = getattr(res, "rows", None) or (res.get("rows") if isinstance(res, dict) else None)
            ok = bool(rows)
            n = rows[0][0] if rows and isinstance(rows[0], (list, tuple)) else None
        except Exception as exc:  # noqa: BLE001
            ok, n = False, None
            detail = f"{type(exc).__name__}:{getattr(exc, 'code', '')}"
            results.append({"view": view, "ok": False, "rows": None, "error": detail})
            failed += 1
            continue
        results.append({"view": view, "ok": ok, "count": n})
        if not ok:
            failed += 1
    out = {
        "check": "schema_entries_vs_live_views",
        "views": len(schema_entries),
        "ok": failed == 0,
        "failed": failed,
        "results": results,
        "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    p = rel.RELEASE_DIR / "verify_views_result.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": out["ok"], "views": out["views"], "failed": failed, "out": str(p)}, ensure_ascii=False))
    return 0 if out["ok"] else 1


def cmd_precheck() -> int:
    rf = rel.make_client()
    sets = rel.list_datasets_public(rf)
    hits = [d for d in sets if d["name"] == rel.DATASET_NAME]
    out = {
        "datasets_total": len(sets),
        "target_namespace": rel.DATASET_NAME,
        "target_exists": bool(hits),
        "conflict": len(hits),
        "old_kbs": [d for d in sets if d["id"] != rel.M4_DATASET_ID and d["name"] != rel.DATASET_NAME],
        "m4": next((d for d in sets if d["id"] == rel.M4_DATASET_ID), None),
        "turn21_reference": "Temp/m5_knowledge_live_inventory/live_inventory.json（5 datasets，M4=800/800）",
        "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0 if len(hits) <= 1 else 1


def cmd_publish(force_new_seq: bool = False) -> int:
    result = rel.publish(force_new_seq=force_new_seq)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] in ("published", "already_current") else 1


def cmd_status() -> int:
    print(json.dumps(rel.status(), ensure_ascii=False))
    return 0


def cmd_rollback_drill() -> int:
    result = rel.rollback_drill()
    print(json.dumps(result, ensure_ascii=False))
    return 0


def cmd_smoke() -> int:
    """真实检索 smoke：3 个新知识定义问题（非 M4 silver 二十题）。"""
    from commerce_knowledge import CommerceKnowledge, KnowledgeNotReady

    ck = CommerceKnowledge()
    questions = [
        {
            "q": "commerce_m5 知识库里 M16 订单差评率的分母口径是什么？",
            "expect_ktype": "metric",
            "expect_entry_contains": "m16",
        },
        {
            "q": "代表评分采用什么排序规则？raw MAX 评分可以用作指标吗？",
            "expect_ktype": "method",
            "expect_entry_contains": "m15_representative",
        },
        {
            "q": "全量候选评论数与已索引候选评论数在分母上如何分列？",
            "expect_ktype": "method",
            "expect_entry_contains": "candidate_indexed_scope",
        },
        {
            "q": "当前评论证据索引就绪状态是什么？M4-EV readiness 现在如何？",
            "expect_ktype": "metric",
            "expect_entry_contains": "m4_review_evidence_readiness",
            "expect_text": {
                "contains_all": [
                    "历史状态——截至 registry captured_at",
                    "当前索引事实以 M4 index_pointer 为准",
                    "index_ready=1 → 800",
                    "G4",
                ],
                "current_must_not": "NOT READY 未限定历史语境出现",
            },
        },
    ]
    results = []
    failed = 0
    for spec in questions:
        try:
            r = ck.query("all", spec["q"], top_k=5)
            top = r["entries"][0] if r["entries"] else None
            ok = (
                bool(top)
                and spec["expect_entry_contains"] in (top["entry_id"] or "")
                and bool(top.get("content_sha256"))
            )
            detail = None
            if ok and "expect_text" in spec:
                text = top.get("text") or ""
                for token in spec["expect_text"]["contains_all"]:
                    if token not in text:
                        ok = False
                        detail = f"正文缺当前事实标记: {token[:30]}"
                # 历史语境校验：NOT READY 只允许出现在显式历史标注行（历史状态/历史定义/禁令引用）内
                hist_lines = [ln for ln in text.splitlines() if "NOT READY" in ln or "not ready" in ln.lower()]
                for ln in hist_lines:
                    if not (
                        "历史状态" in ln
                        or "截至 registry captured_at" in ln
                        or "历史定义（registry 原文）" in ln
                        or "禁令：不得把历史" in ln
                    ):
                        ok = False
                        detail = "NOT READY 出现在未限定历史语境的行"
            results.append(
                {
                    "q_head": spec["q"][:24],
                    "ok": ok,
                    "top_entry": top["entry_id"] if top else None,
                    "n_entries": len(r["entries"]),
                    "detail": detail,
                    "provenance": r["provenance"],
                }
            )
        except KnowledgeNotReady as e:
            results.append({"q_head": spec["q"][:24], "ok": False, "failure": {"code": e.code, "detail": e.detail}})
            failed += 1
            continue
        if not results[-1]["ok"]:
            failed += 1
    out = {
        "check": "retrieval_smoke_new_questions",
        "questions": len(questions),
        "ok": failed == 0,
        "failed": failed,
        "results": results,
        "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    p = rel.RELEASE_DIR / "retrieval_smoke_result.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": out["ok"], "failed": failed, "out": str(p)}, ensure_ascii=False))
    return 0 if out["ok"] else 1


def cmd_postcheck() -> int:
    rf = rel.make_client()
    sets = rel.list_datasets_public(rf)
    baseline = rel.read_json(rel.PRE_PUBLISH_BASELINE)
    try:
        rel.assert_old_kbs_unchanged(baseline, sets)
        print(json.dumps({"check": "old_kbs_unchanged", "ok": True, "datasets_total": len(sets)}, ensure_ascii=False))
        return 0
    except rel.KnowledgeReleaseError as e:
        print(
            json.dumps(
                {"check": "old_kbs_unchanged", "ok": False, "code": e.code, "detail": e.detail}, ensure_ascii=False
            )
        )
        return 1


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument(
        "command",
        choices=["verify-views", "precheck", "publish", "rebind", "status", "rollback-drill", "smoke", "postcheck"],
    )
    ap.add_argument(
        "--force-new-seq", action="store_true", help="rebind：同内容产出新 seq（机制演练；全部条目复用已确证对象）"
    )
    args = ap.parse_args()
    if args.command == "rebind":
        return cmd_publish(force_new_seq=True)
    return {
        "verify-views": cmd_verify_views,
        "precheck": cmd_precheck,
        "publish": cmd_publish,
        "status": cmd_status,
        "rollback-drill": cmd_rollback_drill,
        "smoke": cmd_smoke,
        "postcheck": cmd_postcheck,
    }[args.command]()


if __name__ == "__main__":
    sys.exit(main())
