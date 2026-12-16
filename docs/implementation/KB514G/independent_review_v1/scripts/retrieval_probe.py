# -*- coding: utf-8 -*-
"""KB514G-review-1: at most 6 real retrieval POSTs (budget enforced at transport level; non-retrieval POST/PUT/PATCH/DELETE raise).
Per type (metric/schema/method): 1 product query via CommerceKnowledgeV2.query (hybrid, vector weight 0.3) with explicit target code/title,
+ 1 raw pure-vector retrieve (vector_similarity_weight=1.0, paraphrase without code) validated with the same header/doc/source/sha checks.
Targets differ from the author's 8 questions. No old KB / SQL used. Writes only under C."""
import datetime, hashlib, json, pathlib, sys, time
REPO = pathlib.Path(r"E:\python\code\MultiAgent"); C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
for p in (str(REPO), str(REPO / "services")): sys.path.insert(0, p); sys.dont_write_bytecode = True
import commerce_knowledge_release as legacy
import commerce_knowledge_v2 as R2
from commerce_knowledge_v2 import parse_header
NS = REPO / "knowledge/generated/commerce_kb_514"; B = NS / "bundles/commerce-kb-514-v1"; DS = "92dbbfeae0744c30a1b65faed1b192e6"; KBV = "commerce-kb-514-v1"; BUDGET = 6
sha_t = lambda s: hashlib.sha256((s or "").encode("utf-8")).hexdigest()
rf = legacy.make_client(); calls = {"GET": 0, "POST": 0, "retrieval_POST": 0, "paths": []}
_og, _op = rf.get, rf.post
def _get(path, *a, **k): calls["GET"] += 1; return _og(path, *a, **k)
def _post(path, *a, **k):
    calls["POST"] += 1
    if str(path).endswith("/retrieval"):
        calls["retrieval_POST"] += 1
        if calls["retrieval_POST"] > BUDGET: raise RuntimeError("REVIEWER BUDGET: retrieval POST cap exceeded")
        calls["paths"].append("POST " + str(path)); return _op(path, *a, **k)
    raise RuntimeError(f"REVIEWER GUARD: non-retrieval POST forbidden in this script: {path}")
rf.get, rf.post = _get, _post
def _forbid(m):
    def f(*a, **k): raise RuntimeError(f"REVIEWER GUARD: {m} forbidden in this script")
    return f
for m in ("delete", "put", "patch"): setattr(rf, m, _forbid(m.upper()))
k = R2.CommerceKnowledgeV2(NS, rf=rf, repo=REPO)          # product reader: load_bundle + authority checks
cur = k.pointer; by_id = k.state["entry_by_id"]; bind = k.state["bindings"]
t = R2.authoritative_tuple(NS, repo=REPO)
PROBES = [
 {"id": "P1", "mode": "product", "ktype": "metric", "expected": "metric:expansion:m13_delivery_late_rate_naturaldays",
  "q": "M13 配送超时率 m13_delivery_late_rate_naturaldays 的定义是什么？为什么用自然日 DATE 比较？", "terms": ["m13_delivery_late_rate_naturaldays", "自然日"]},
 {"id": "P2", "mode": "product", "ktype": "schema", "expected": "schema:dwd514:dws_sales_monthly_v1",
  "q": "候选 514 表 dws_sales_monthly_v1 月度销售汇总表的列与粒度是什么？coverage_status 与 comparable 字段", "terms": ["dws_sales_monthly_v1", "coverage_status"]},
 {"id": "P3", "mode": "product", "ktype": "method", "expected": "method:kb514:candidate_indexed_scope",
  "q": "全量候选 vs 已索引候选分母纪律 candidate_indexed_scope：统计比率和检索覆盖率的分母口径有什么区别？", "terms": ["candidate_reviews_total", "indexed"]},
 {"id": "V1", "mode": "vector", "ktype": "metric", "expected": "metric:expansion:m12_avg_delivery_duration",
  "q": "订单从下单到送到客户手上平均要花多少天？", "terms": ["duration_caliber", "days"]},
 {"id": "V2", "mode": "vector", "ktype": "schema", "expected": "schema:dwd514:dws_logistics_monthly_v1",
  "q": "按月统计的物流超时订单数、基准订单数和超时率原始值的汇总表", "terms": ["late_orders", "late_rate_raw"]},
 {"id": "V3", "mode": "vector", "ktype": "method", "expected": "method:kb514:m16_cohort_caliber",
  "q": "差评率的分母有哪几种口径？全状态订单和合格交付订单怎么区分？", "terms": ["all_orders", "m13_eligible"]},
]
def validate_raw(chs, ktype):
    """same checks as the product: doc belongs to bindings of this ktype; header entry==binding entry; kb_version; content_sha256; body sha; body==entry body; ktype"""
    out, viol = [], []
    by_doc = {b["doc_id"]: (eid, b) for eid, b in bind.items() if b["ktype"] == ktype}
    for c in chs or []:
        doc_id = getattr(c, "document_id", None); cid = getattr(c, "id", None); content = getattr(c, "content", "") or ""
        first, _, body = content.partition("\n"); h = parse_header(first); eid = by_doc.get(doc_id, (None, None))[0]
        if eid is None: viol.append({"kind": "unknown_document", "chunk_id": cid}); continue
        e = by_id[eid]
        if h is None or h.get("entry_id") != eid: viol.append({"kind": "header_or_entry_doc_mismatch", "chunk_id": cid}); continue
        if h.get("kb_version") != KBV or h.get("content_sha256") != e["content_sha256"] or sha_t(body) != e["content_sha256"] or body != e["body"] or h.get("ktype") != e["ktype"] or e["ktype"] != ktype:
            viol.append({"kind": "content_or_version_mismatch", "chunk_id": cid, "entry_id": eid}); continue
        cj = c.to_json() if hasattr(c, "to_json") else {}
        out.append({"entry_id": eid, "chunk_id": cid, "doc_id": doc_id, "content_sha256": e["content_sha256"], "similarity": getattr(c, "similarity", None),
                    "vector_similarity": cj.get("vector_similarity"), "term_similarity": cj.get("term_similarity"), "doc_keyword": cj.get("document_keyword"), "text_len": len(body)})
    return out, viol
res = []; t0 = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
for p in PROBES:
    r = {"id": p["id"], "mode": p["mode"], "ktype": p["ktype"], "question": p["q"], "expected_entry_id": p["expected"], "required_terms": p["terms"]}
    before = calls["retrieval_POST"]
    try:
        if p["mode"] == "product":
            out = k.query(p["ktype"], p["q"], top_k=5, similarity_threshold=0.2)
            ents = out.get("entries") or []; prov = out.get("provenance") or {}
            r.update(status=out["status"], n_entries=len(ents), note=out.get("note"), entries=[{"entry_id": x["entry_id"], "similarity": x.get("similarity"), "sha_ok": x["content_sha256"] == by_id[x["entry_id"]]["content_sha256"] and sha_t(x["text"]) == x["content_sha256"], "ktype_ok": x["ktype"] == p["ktype"]} for x in ents])
            r["provenance"] = {"release_seq": prov.get("release_seq"), "dataset_id": prov.get("dataset_id"), "kb_version": prov.get("kb_version"), "manifest_sha256": prov.get("manifest_sha256"), "namespace": prov.get("namespace"),
                               "index_reference": prov.get("index_reference"), "dw514_parent": {k_: (prov.get("dw514_parent") or {}).get(k_) for k_ in ("db", "data_version")}, "authority_sha256": prov.get("authority_sha256")}
            r["provenance_ok"] = (prov.get("release_seq") == cur["release_seq"] == 1 and prov.get("dataset_id") == cur["dataset_id"] == DS and prov.get("kb_version") == cur["kb_version"] == KBV and prov.get("manifest_sha256") == cur["manifest_sha256"]
                                  and prov.get("namespace") == "kb514" and (prov.get("index_reference") or {}).get("index_version") == t["index"]["index_version"] and (prov.get("index_reference") or {}).get("dataset_id") == t["index"]["dataset_id"]
                                  and (prov.get("dw514_parent") or {}).get("db") == t["dw"]["db"] and (prov.get("dw514_parent") or {}).get("data_version") == t["dw"]["data_version"]
                                  and (prov.get("index_reference") or {}).get("dataset_id") != DS)
            r["all_entries_valid"] = all(x["sha_ok"] and x["ktype_ok"] for x in r["entries"])
            ids = [x["entry_id"] for x in r["entries"]]; text_by = {x["entry_id"]: x["text"] for x in ents}
        else:
            doc_ids = [b["doc_id"] for b in bind.values() if b["ktype"] == p["ktype"]]
            chs = rf.retrieve(dataset_ids=[DS], question=p["q"], document_ids=doc_ids, top_k=50, page=1, page_size=5, similarity_threshold=0.2, vector_similarity_weight=1.0)
            vals, viol = validate_raw(chs, p["ktype"])
            r.update(status="ok" if not viol else "violations", n_entries=len(vals), violations=viol[:3], entries=vals, raw_candidates=len(chs or []), document_ids_sent=len(doc_ids), retrieval_params={"vector_similarity_weight": 1.0, "similarity_threshold": 0.2, "top_k": 50, "page_size": 5, "dataset_ids": [DS]})
            r["provenance_ok"] = True; r["all_entries_valid"] = not viol
            ids = [x["entry_id"] for x in vals]; text_by = {x["entry_id"]: by_id[x["entry_id"]]["body"] for x in vals}
        r["retrieval_posts_used"] = calls["retrieval_POST"] - before
        r["hit_ids"] = ids; r["expected_in_set"] = p["expected"] in ids; r["expected_rank"] = (ids.index(p["expected"]) + 1) if p["expected"] in ids else None
        r["top1"] = ids[0] if ids else None; r["top1_is_expected"] = bool(ids) and ids[0] == p["expected"]
        exp_text = text_by.get(p["expected"], ""); r["terms_in_expected"] = {term: (term in exp_text) for term in p["terms"]}
        r["semantic_ok"] = r["expected_in_set"] and all(r["terms_in_expected"].values())
        r["pass"] = (r["status"] == "ok" and r["n_entries"] > 0 and r["expected_in_set"] and r["all_entries_valid"] and r["provenance_ok"] and r["semantic_ok"] and r["retrieval_posts_used"] == 1)
    except Exception as e:
        r.update(status="failed", error={"type": type(e).__name__, "code": getattr(e, "code", None), "detail": str(getattr(e, "detail", ""))[:160]}, pass_=False); r["pass"] = False; r["retrieval_posts_used"] = calls["retrieval_POST"] - before
    res.append(r)
per_type = {}
for r in res: per_type.setdefault(r["ktype"], {})[r["mode"]] = r["pass"]
R = {"record_type": "kb514g_review_retrieval_probe", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "started_at_utc": t0, "finished_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "budget": BUDGET, "rf_calls": {"GET": calls["GET"], "POST": calls["POST"], "retrieval_POST": calls["retrieval_POST"], "paths": calls["paths"]},
     "pointer": {"release_seq": cur["release_seq"], "dataset_id": cur["dataset_id"], "manifest_sha256": cur["manifest_sha256"]},
     "authoritative_tuple": {"dw": t["dw"], "kb": t["kb"], "index": t["index"], "kb_dataset_id": t["kb_dataset_id"]},
     "results": res, "per_type_pass": per_type,
     "summary": {"product_pass": sum(1 for r in res if r["mode"] == "product" and r["pass"]), "product_total": 3, "vector_pass": sum(1 for r in res if r["mode"] == "vector" and r["pass"]), "vector_total": 3,
                 "expected_in_set": sum(1 for r in res if r.get("expected_in_set")), "top1_is_expected": sum(1 for r in res if r.get("top1_is_expected")), "denominator": len(res),
                 "each_type_product_pass": all(v.get("product") for v in per_type.values()) and len(per_type) == 3, "each_type_vector_pass": all(v.get("vector") for v in per_type.values()) and len(per_type) == 3,
                 "any_type_empty_or_wrong_source": any(r.get("status") == "violations" or (r.get("status") == "ok" and r.get("n_entries") == 0) or (r.get("all_entries_valid") is False) for r in res)},
     "within_budget": calls["retrieval_POST"] <= BUDGET}
R["all_pass"] = R["within_budget"] and R["summary"]["each_type_product_pass"] and R["summary"]["each_type_vector_pass"] and not R["summary"]["any_type_empty_or_wrong_source"]
(OUT / "retrieval_probe.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"rf_calls": R["rf_calls"], "summary": R["summary"], "within_budget": R["within_budget"], "all_pass": R["all_pass"]}, ensure_ascii=False, indent=1))
for r in res:
    print(f'{r["id"]} {r["mode"]:7} {r["ktype"]:6} status={r.get("status")} n={r.get("n_entries")} exp_rank={r.get("expected_rank")} top1_ok={r.get("top1_is_expected")} valid={r.get("all_entries_valid")} prov={r.get("provenance_ok")} sem={r.get("terms_in_expected")} pass={r["pass"]} err={r.get("error")}')
    for x in (r.get("entries") or [])[:5]: print("    ", x["entry_id"], x.get("similarity"), x.get("vector_similarity"), x.get("term_similarity"))
