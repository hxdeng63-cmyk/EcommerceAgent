# -*- coding: utf-8 -*-
"""KB514A-review-1 part4: frozen draft per-ID verification (old-28 traceability, 20 metric semantics,
26 schema vs real 514 DESCRIBE, 3 method byte-reuse), stdlib only; E read-only; real DESCRIBE x3 bounded."""
import sys, os, json, hashlib
REPO = r"E:\python\code\MultiAgent"
D = os.path.join(REPO, "knowledge", "generated", "commerce_kb_514", "bundles", "commerce-kb-514-v1", "draft")
HERE = os.path.dirname(os.path.abspath(__file__))
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
res = {"record_type": "kb514a_review1_draft", "review_id": "KB514A-review-1",
       "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "real_describe": {}, "errors": []}
def ck(i, ok, detail=None):
    res["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
ents = json.load(open(os.path.join(D, "entries.json"), encoding="utf-8"))
dec = json.load(open(os.path.join(D, "entry_decisions.json"), encoding="utf-8"))
man = json.load(open(os.path.join(D, "entry_manifest.json"), encoding="utf-8"))
prov = json.load(open(os.path.join(D, "provenance.json"), encoding="utf-8"))
chunks = json.load(open(os.path.join(D, "chunks.json"), encoding="utf-8"))
old = json.load(open(os.path.join(REPO, "knowledge", "generated", "commerce_m5", "kb_manifest.json"), encoding="utf-8"))
compat = json.load(open(os.path.join(REPO, "docs", "implementation", "KB514", "inventory-v1", "compatibility_matrix.json"), encoding="utf-8"))
snap = json.load(open(os.path.join(REPO, "Temp", "kb514_author", "KB514A", "schema_514_snapshot.json"), encoding="utf-8"))
ids = [e["entry_id"] for e in ents]
ck("D1 49 entries, ids unique", len(ents) == 49 and len(set(ids)) == 49)
km = {"metric": 0, "schema": 0, "method": 0}
for e in ents: km[e["ktype"]] += 1
ck("D2 counts 20/26/3 == manifest counts", km == {"metric": 20, "schema": 26, "method": 3} and man["counts"] == {"metric": 20, "schema": 26, "method": 3, "total": 49}, km)
ck("D3 manifest flags all false/8-20", man["publish_ready"] is False and man["released"] is False
   and man["runtime_compatibility_approved"] is False and man["local_release"] is False
   and man["default_chat20"] == "8/20" and man["knowledge_six_types_complete"] is False and man["real_retrieval_verified"] is False)
ck("D4 draft dir has only 5 files, no current/gate/journal", sorted(os.listdir(D)) ==
   ["chunks.json", "entries.json", "entry_decisions.json", "entry_manifest.json", "provenance.json"])
# metric docs
mets = [e for e in ents if e["ktype"] == "metric"]
codes = [e["code"] for e in mets]
ck("D5 20 unique metric docs M01..M20", sorted(codes) == ["M%02d" % i for i in range(1, 21)])
mc07b2 = json.load(open(os.path.join(REPO, "docs", "implementation", "runtime", "MC-07B2_root_adoption.json"), encoding="utf-8"))
mc07c = json.load(open(os.path.join(REPO, "docs", "implementation", "runtime", "MC-07C_root_adoption.json"), encoding="utf-8"))
sm = mc07c.get("source_sha256_map", {})
bmap = {"core8_cand_adapter": mc07b2.get("source_sha256_map", {}), "engine_v4": sm, "m19_query": sm}
bad_be = []
for e in mets:
    bp = e.get("backend_path"); bsha = e.get("backend_sha256")
    m = bmap.get(e.get("backend"), {})
    want = m.get(bp)
    actual_file = os.path.join(REPO, bp.replace("/", os.sep))
    ok = (want is None or want == bsha) and os.path.isfile(actual_file) and sha_b(actual_file) == bsha if (sha_b := lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()) else False
    if not ok: bad_be.append((e["code"], e.get("backend"), bool(want), os.path.isfile(actual_file)))
ck("D6 every metric backend sha == adoption map (MC-07B2 for core8 / MC-07C for engine,m19) == actual file bytes", not bad_be, bad_be[:4])
m07 = [e for e in mets if e["code"] == "M07"][0]
body07 = m07["body"]
v2 = json.load(open(os.path.join(REPO, "config", "metrics", "commerce_metric_expansion_v2.json"), encoding="utf-8"))
m07c = v2["metrics"]["m07_order_cancel_rate"]["aggregation"]
ck("D7 M07=cancel rate per signed contract; explicit non-state-distribution truth line",
   "order_status='canceled'" in body07 and str(m07c["numerator"]) in body07.replace("'", "'") and "MC-07A/revision3" in body07 and "state" in body07 and "不作来源" in body07)
for code, frag in {"M10": ["mom_pct=NULL", "min_orders_both_sides=30"], "M11": ["不缩分母", "translated_flag"],
                   "M18": ["分母不随 payment_type 分组", "status_scope"], "M19": ["rules_v2 only", "不是投诉率", "无人工 gold", "dwd_rt_rc2"]}.items():
    e = [x for x in mets if x["code"] == code][0]
    ck("D8 %s semantics lines present as signed" % code, all(f in e["body"] for f in frag))
ck("D9 every metric doc: readonly candidate surface + not-a-chat-endpoint",
   all("commerce_dw_cand_g514423729791" in e["body"] and "NOT deployed as a chat endpoint" in e["body"] for e in mets))
ck("D10 no ADS view referenced as existing in metric docs",
   not [e["code"] for e in mets if "ads_v_" in e["body"] and "不存在" not in e["body"]])
_d11 = (prov["dw514_parent"]["manifest_sha256"] == "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"
        and prov["index800_reference"]["corpus_manifest_sha256"] == "575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad"
        and prov["index800_reference"]["index_pointer_sha256"] == "1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1"
        and prov["mc07c"]["default_chat20_implemented"] is False and prov["mc07c"]["readonly20_is_not_default_chat20"] is True)
ck("D11 provenance bindings pinned (parent514/corpus/index800) + readonly20-not-chat20 flags", _d11)
# schema docs vs snapshot + real DESCRIBE x3
sch = [e for e in ents if e["ktype"] == "schema"]
dwd = [e for e in sch if e["entry_id"].startswith("schema:dwd514:")]
cvw = [e for e in sch if e["entry_id"].startswith("schema:cand514:")]
side = json.load(open(os.path.join(REPO, "docs", "implementation", "DV-02", "revision2", "ddl_sidecar", "ddl_plan_514423729791.json"), encoding="utf-8"))
ck("D12 23 dwd514 tables == sidecar set; 3 cand514 views", len(dwd) == 23 and {e["table"] for e in dwd} == set(side["tables"]) and sorted(e["view"] for e in cvw) == ["m4_v_category_member", "m4_v_order_scope", "m4_v_review_evidence"])
mism = []
for e in sch:
    obj = e.get("table") or e.get("view")
    o = snap.get("objects", {}).get(obj)
    if o and e.get("describe_captured"):
        want = ["%s %s%s" % (c["name"], c["type"], " KEY" if c.get("key") else "") for c in o["columns"]]
        got_line = [l for l in e["body_lines"] if l.startswith("columns(DESCRIBE@514):")]
        got = got_line[0][len("columns(DESCRIBE@514): "):].split("; ") if got_line else []
        if [g.split(" KEY")[0] for g in got] != ["%s %s" % (c["name"], c["type"]) for c in o["columns"]]:
            mism.append(obj)
ck("D13 schema doc columns == frozen DESCRIBE snapshot for every captured object", not mism, mism[:5])
ck("D14 schema docs state ADS/DWS absent in 514 (no fabrication)",
   sum(1 for e in dwd if "在候选 514 库不存在" in e["body"]) == len(dwd))
ev = [e for e in sch if e.get("view") == "m4_v_review_evidence"][0]
ck("D15 cand v1 view entry discloses main-DB pinned metadata dependency",
   "commerce_dw.m4_review_index_map" in ev["body"] and "m4_review_sanitized_text" in ev["body"] and "非候选库原生" in ev["body"])
# real bounded DESCRIBE x3 on authorized candidate DB
try:
    sys.path.insert(0, os.path.join(REPO, "services")); sys.path.insert(0, os.path.join(REPO, "etl"))
    import mysql.connector
    from m4_doris_client_cand import read_cfg
    cfg = read_cfg()
    conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]), user="root",
                                   password=cfg.get("DORIS_ROOT_PASSWORD", ""), connection_timeout=20, read_timeout=120, charset="utf8mb4")
    cur = conn.cursor()
    live = {}
    for obj in ("dwd_fact_review", "dwd_fact_order", "m4_v_order_scope"):
        cur.execute("DESCRIBE commerce_dw_cand_g514423729791." + obj)
        live[obj] = [(r[0], r[1]) for r in cur.fetchmany(200)]
    conn.close()
    res["real_describe"] = {k: len(v) for k, v in live.items()}
    bad = []
    for obj in live:
        e = [x for x in sch if (x.get("table") == obj or x.get("view") == obj)][0]
        got_line = [l for l in e["body_lines"] if l.startswith("columns(DESCRIBE@514):")][0]
        got = [g.split(" KEY")[0] for g in got_line[len("columns(DESCRIBE@514): "):].split("; ")]
        if got != ["%s %s" % (n, t) for n, t in live[obj]]:
            bad.append(obj)
    ck("D16 live DESCRIBE x3 matches doc columns exactly (no invented columns)", not bad, bad)
except Exception as ex:
    res["errors"].append({"type": type(ex).__name__, "msg": str(ex)[:120]})
    ck("D16 live DESCRIBE x3", False)
# methods byte-reuse
old_by = {e["entry_id"]: e for e in old["entries"]}
methods = [e for e in ents if e["ktype"] == "method"]
reuse_ids = {r["entry_id"] for r in compat["entries"] if r["disposition"] == "REUSE_EXACT"}
ok_m = all("\n".join(e["body_lines"]) == "\n".join(old_by[e["reused_from"]]["body_lines"])
           and e["content_sha256"] == old_by[e["reused_from"]]["content_sha256"]
           and sha_t("\n".join(e["body_lines"])) == e["content_sha256"]
           and e["reused_content_sha256"] == old_by[e["reused_from"]]["content_sha256"] for e in methods)
ck("D17 3 method bodies byte-equal old (LF-join, no trailing newline), sha chain intact", len(methods) == 3 and ok_m)
ck("D18 method metadata separate from body (usage_boundary/reused_from in meta, not body)",
   all("usage_boundary" in e and "usage_boundary" not in e["body"] for e in methods))
# old-28 traceability
rows = dec["old_entries"]
old_ids = [e["entry_id"] for e in old["entries"]]
ck("D19 decisions cover exactly old 28 ids", len(rows) == 28 and {r["old_entry_id"] for r in rows} == set(old_ids))
disp = {r["entry_id"]: r["disposition"] for r in compat["entries"]}
ck("D20 signed disposition counts preserved 11/14/3",
   dec["disposition_counts"] == {"REUSE_EXACT": 11, "REGENERATE": 14, "LEGACY_ONLY": 3}
   and all(r["signed_disposition"] == disp[r["old_entry_id"]] for r in rows))
re_rows = [r for r in rows if r["signed_disposition"] == "REUSE_EXACT"]
ck("D21 11 REUSE_EXACT rows: all REUSE_BODY_REBIND_METADATA; 7 metric superseded (mapped to M-docs), 3 method carried byte-wise, ads_v_sales_overview pending rebind (new_entry_id None)",
   all(r["decision"] == "REUSE_BODY_REBIND_METADATA" for r in re_rows)
   and sum(1 for r in re_rows if r["old_entry_id"].startswith("method:")) == 3
   and sum(1 for r in re_rows if r.get("new_entry_id")) == 7
   and [r for r in re_rows if r["old_entry_id"] == "schema:d07:ads_v_sales_overview"][0].get("new_entry_id") is None)
rg = [r for r in rows if r["signed_disposition"] == "REGENERATE"]
ck("D22 14 REGENERATE: 3 replaced by new M02/M13/M15 docs; 11 honest PENDING_IN_LATER_BATCH",
   sum(1 for r in rg if r["decision"] == "REGENERATED_BY_NEW_METRIC_DOC") == 3
   and sum(1 for r in rg if r["decision"] == "REGENERATE_PENDING_IN_LATER_BATCH") == 11)
lg = [r for r in rows if r["signed_disposition"] == "LEGACY_ONLY"]
ck("D23 3 LEGACY_ONLY stay old namespace", all(r["decision"] == "LEGACY_ONLY_STAY_OLD" for r in lg) and len(lg) == 3)
ck("D24 merge rules 20 codes, replaces lists computed, no assumed net totals",
   len(dec["merge_rule"]) == 20 and all("replaces_or_supersedes_old" in m and "rule" in m for m in dec["merge_rule"])
   and sum(m["old_metric_doc_count"] for m in dec["merge_rule"]) == 10)
ck("D25 reused_body_count == 11 signed exact dispositions", dec["reused_body_count"] == 11)
# chunks
ch_ok = all(c["content"].startswith("entry_id: %s | ktype: %s | kb_version: commerce-kb-514-v1 | content_sha256: %s\n" % (c["entry_id"], c["ktype"], c["content_sha256"])) for c in chunks)
ck("D26 chunks header format + kb_version new, one chunk per entry", len(chunks) == 49 and ch_ok)
bmap2 = {e["entry_id"]: e["content_sha256"] for e in ents}
ck("D27 chunk content_sha256 == entry content_sha256 for all 49", all(c["content_sha256"] == bmap2[c["entry_id"]] for c in chunks))
res["verdict"] = {"checks": len(res["checks"]), "failed": [c["id"] for c in res["checks"] if not c["pass"]]}
with open(os.path.join(HERE, "o", "draft_result.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
print(json.dumps(res["verdict"], ensure_ascii=False))
print("real_describe:", json.dumps(res.get("real_describe", {})))
