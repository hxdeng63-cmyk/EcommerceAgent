# -*- coding: utf-8 -*-
"""KB514 revision2 - bounded READ-ONLY 800-key review-index lineage check (stdlib + mysql.connector).
Scope = root decision docs/implementation/runtime/KB514_versioned_plan_repair_decision.json:
  commerce_dw_cand_g514423729791, commerce_dw_cand_gb1bc516f5a49_r01, commerce_dw (existing M4 index metadata + legacy v2 view).
Statements: fixed DESCRIBE / SELECT only, key-bounded by the 800 manifest review_keys (validated), row cap 1000.
Config: approved lazy factory services/m4_doris_client_cand.read_cfg() (values never printed or written).
Output: counts, normalized rowset hashes, differing field names, <=5 masked ids. No review/raw text or full key is written.
Run: E:\\python\\code\\MultiAgent\\.venv\\Scripts\\python.exe -B -X utf8 index800_check.py
"""
import datetime, hashlib, json, pathlib, re, sys
R = pathlib.Path(r"E:\python\code\MultiAgent"); O = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(R / "services")); sys.path.insert(0, str(R / "etl"))
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
sha_b = lambda b: hashlib.sha256(b).hexdigest()
rd = lambda p: json.loads((R / p).read_text(encoding="utf-8-sig"))
fsha = lambda p: sha_b((R / p).read_bytes())
rowhash = lambda lines: sha_t("\n".join(sorted(lines)))
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$"); CAP = 1000; mask = lambda k: k[:8] + "…"
NEW, OLD, MAIN = "commerce_dw_cand_g514423729791", "commerce_dw_cand_gb1bc516f5a49_r01", "commerce_dw"
M4 = "knowledge/generated/m4/release/"
IN = {"corpus_manifest": M4 + "manifests/corpus__9b660bc6.json", "index_map_backup": M4 + "backups/index-00000002/m4_review_index_map.json",
      "index_pointer": M4 + "index_pointer.json", "index_manifest": M4 + "manifests/index__b80e9cc0.json", "binding": M4 + "binding/index__b80e9cc0.binding.json",
      "factory": "services/m4_doris_client_cand.py", "decision": "docs/implementation/runtime/KB514_versioned_plan_repair_decision.json"}
man = rd(IN["corpus_manifest"]); ident = man["identity"]; recs = {r["review_key"]: r for r in ident["records"]}
ptr, bind = rd(IN["index_pointer"]), rd(IN["binding"]); backup = rd(IN["index_map_backup"])
KEYS = sorted(recs); checks, samples, hashes, statements = [], {}, {}, []
def ck(i, ok, detail=None):
    checks.append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def nz(v):  # normalization used by scripts/data_collection/m4_corpus_common.sha256_text over the raw DB string
    return "" if v is None else str(v)
# ---- file-only checks ----
ck("F1 manifest 800 unique review_keys, shape rk_<16hex>_<6d>", len(ident["records"]) == len(KEYS) == 800 and all(KEY_RE.match(k) for k in KEYS))
bk = {r["review_key"]: r for r in backup}
ck("F2 local index-map backup: 800 rows == manifest keys", len(backup) == len(bk) == 800 and set(bk) == set(KEYS))
ck("F3 backup attrs == pointer/binding", {r["index_version"] for r in backup} == {ptr["index_version"]} and {r["data_version"] for r in backup} == {ptr["corpus_version"]}
   and {r["dataset_id"] for r in backup} == {bind["ragflow_dataset_id"]})
IM_COLS = ["review_key", "order_id", "doc_id", "chunk_id", "dataset_id", "index_version", "data_version"]
hashes["index_map_backup_rowset"] = {"definition": "sha256(sorted 'review_key\\torder_id\\tdoc_id\\tchunk_id\\tdataset_id\\tindex_version\\tdata_version' joined by LF)", "value": rowhash(["\t".join(str(r[c]) for c in IM_COLS) for r in backup])}
REP = {r["order_id"]: r["review_score"] for r in recs.values() if r.get("is_representative_d04")}
ORD_RE = re.compile(r"^[0-9a-f]{32}$"); omask = lambda o: o[:6] + "…"
assert all(ORD_RE.match(o) for o in REP), "order_id shape refused"
out = {"record_type": "kb514_index800_check", "stage": "KB514-PLAN-REPAIR", "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
       "scope": [NEW, OLD, MAIN + " (m4_review_index_map, m4_review_sanitized_text, m4_v_review_evidence_v2 only)"], "inputs": {k: {"path": v, "sha256": fsha(v)} for k, v in IN.items()},
       "file_only": {"manifest_records": len(KEYS), "sanitized_version": ident["sanitize"]["sanitized_version"], "ds02_reviews_context_sha256": ident["ds02"]["hashes"]["reviews_context.jsonl"],
                     "representative_d04_records": len(REP), "index_map_backup_rowset_sha256": hashes["index_map_backup_rowset"]["value"]},
       "describe": {}, "db": {}, "checks": checks, "hashes": hashes}
# ---- database (read-only; fixed statements) ----
inlist = ",".join("'%s'" % k for k in KEYS)
assert all(KEY_RE.match(k) for k in KEYS), "key shape refused"
Q = [("index_map", f"SELECT review_key, order_id, doc_id, chunk_id, dataset_id, index_version, data_version FROM {MAIN}.m4_review_index_map ORDER BY review_key"),
     ("sanitized", f"SELECT review_key, sanitized_version, data_version, sanitized_text FROM {MAIN}.m4_review_sanitized_text ORDER BY review_key"),
     ("raw_new", f"SELECT review_key, review_id, order_id, review_score, review_comment_title, review_comment_message FROM {NEW}.dwd_fact_review WHERE review_key IN ({inlist})"),
     ("raw_old", f"SELECT review_key, review_id, order_id, review_score, review_comment_title, review_comment_message FROM {OLD}.dwd_fact_review WHERE review_key IN ({inlist})"),
     ("cand_v1", f"SELECT COUNT(*), SUM(index_ready), SUM(text_ready), COUNT(DISTINCT index_version), COUNT(DISTINCT index_data_version), MIN(index_version), MIN(index_data_version) FROM {NEW}.m4_v_review_evidence WHERE review_key IN ({inlist})"),
     ("legacy_v2", f"SELECT COUNT(*), SUM(index_ready), SUM(text_ready), COUNT(DISTINCT text_data_version), COUNT(DISTINCT sanitized_version), COUNT(DISTINCT index_version), COUNT(DISTINCT index_dataset_id) FROM {MAIN}.m4_v_review_evidence_v2 WHERE review_key IN ({inlist})"),
     ("rep_new", "SELECT order_id, rep_review_score_d04 FROM %s.m4_v_order_scope WHERE order_id IN (%s)" % (NEW, ",".join("'%s'" % o for o in sorted(REP))))]
DESC = [(f"{NEW}.dwd_fact_review", ["review_key", "review_id", "order_id", "review_score", "review_comment_title", "review_comment_message"]),
        (f"{OLD}.dwd_fact_review", ["review_key", "review_id", "order_id", "review_score", "review_comment_title", "review_comment_message"]),
        (f"{NEW}.m4_v_review_evidence", ["review_key", "order_id", "review_score", "index_ready", "text_ready"]),
        (f"{MAIN}.m4_v_review_evidence_v2", ["review_key", "order_id", "review_score", "sanitized_text", "index_ready", "text_ready", "text_data_version", "sanitized_version", "index_version", "index_dataset_id"]),
        (f"{MAIN}.m4_review_index_map", IM_COLS), (f"{MAIN}.m4_review_sanitized_text", ["review_key", "sanitized_version", "data_version", "sanitized_text"]),
        (f"{NEW}.m4_v_order_scope", ["order_id", "rep_review_score_d04"])]
NEED = {"index_map": f"{MAIN}.m4_review_index_map", "sanitized": f"{MAIN}.m4_review_sanitized_text", "raw_new": f"{NEW}.dwd_fact_review", "raw_old": f"{OLD}.dwd_fact_review",
        "cand_v1": f"{NEW}.m4_v_review_evidence", "legacy_v2": f"{MAIN}.m4_v_review_evidence_v2", "rep_new": f"{NEW}.m4_v_order_scope"}
res = {}
try:
    import mysql.connector
    from m4_doris_client_cand import read_cfg  # approved lazy config factory (d06_load_doris.cfg_read); never printed
    cfg = read_cfg()
    conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]), user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                   connection_timeout=20, read_timeout=120, charset="utf8mb4")
    cur = conn.cursor()
    tmpl = lambda sql: re.sub(r"IN \((?:'[^']*',?)+\)", "IN(<manifest keys>)", sql)[:200]
    def run(sql):  # read-only gate + row cap; errors recorded by type only (never raw text/config)
        try:
            assert sql.lstrip().upper().startswith(("SELECT", "DESCRIBE", "SHOW")), "NON_READONLY_REFUSED"
            cur.execute(sql); cols = [d[0] for d in cur.description]; rows = cur.fetchmany(CAP + 1)
            assert len(rows) <= CAP, "ROW_CAP_EXCEEDED"
            return cols, rows
        except Exception as e:
            out["db"].setdefault("statement_errors", []).append({"sql_template": tmpl(sql), "type": type(e).__name__, "code": getattr(e, "code", None)}); return None
    for obj, need in DESC:  # DESCRIBE first: never guess columns
        r = run("DESCRIBE " + obj)
        out["describe"][obj] = {"columns": [x[0] for x in r[1]], "required": need, "missing": sorted(set(need) - set(x[0] for x in r[1]))} if r else {"required": need, "missing": "DESCRIBE_FAILED"}
    for name, sql in Q:
        missing = out["describe"].get(NEED[name], {}).get("missing")
        r = None if missing else run(sql)
        if r is None:
            res[name] = {"skipped": "MISSING_COLUMNS" if missing else "STATEMENT_FAILED"}; continue
        cols, rows = r
        res[name] = {"columns": cols, "rows": [dict(zip(cols, x)) for x in rows]}
        statements.append({"name": name, "sql_template": tmpl(sql), "rows": len(rows)})
    r = run("SHOW CREATE VIEW %s.m4_v_review_evidence" % NEW)  # explain where candidate index/text columns come from
    if r:
        out["db"]["cand_v1_view_table_refs"] = sorted(set("%s.%s" % (x[1], x[2]) for x in re.findall(r"`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`", str(r[1][0][1]))))
        statements.append({"name": "show_create_cand_v1", "sql_template": "SHOW CREATE VIEW <cand_db>.m4_v_review_evidence", "rows": 1})
    r = run("SHOW FULL TABLES FROM %s LIKE 'm4_review%%'" % NEW)
    if r:
        out["db"]["cand_local_m4_review_tables"] = [x[0] for x in r[1]]; statements.append({"name": "show_tables_cand", "sql_template": "SHOW FULL TABLES FROM <cand_db> LIKE 'm4_review%'", "rows": len(r[1])})
    conn.close()
except Exception as e:  # fail-closed: record type only (no config/raw text)
    out["db"]["error"] = {"type": type(e).__name__, "code": getattr(e, "code", None)}
def textrow(r):  # (review_key, sha(title), sha(message), score)
    return (r["review_key"], sha_t(nz(r["review_comment_title"])), sha_t(nz(r["review_comment_message"])), int(r["review_score"]))
def cmp_raw(a, b, la, lb):  # per-key equality of title/message hash + score
    diff = [k for k in KEYS if k in a and k in b and textrow(a[k]) != textrow(b[k])]
    return {"compared": sum(1 for k in KEYS if k in a and k in b), "equal": sum(1 for k in KEYS if k in a and k in b and textrow(a[k]) == textrow(b[k])), "differing_keys": len(diff),
            "differing_fields": sorted({f for k in diff for f, x, y in zip(("title", "message", "score"), textrow(a[k])[1:], textrow(b[k])[1:]) if x != y})}
if "error" not in out["db"] and all("rows" in res.get(n, {}) for n in ("index_map", "sanitized")):
    im = {r["review_key"]: r for r in res["index_map"]["rows"]}; st = {r["review_key"]: r for r in res["sanitized"]["rows"]}
    ck("C1 live index map == 800 == manifest keys; attrs == pointer/binding", len(im) == len(res["index_map"]["rows"]) == 800 and set(im) == set(KEYS)
       and {r["index_version"] for r in im.values()} == {ptr["index_version"]} and {r["data_version"] for r in im.values()} == {ptr["corpus_version"]} and {r["dataset_id"] for r in im.values()} == {bind["ragflow_dataset_id"]})
    live_hash = rowhash(["\t".join(str(im[k][c]) for c in IM_COLS) for k in sorted(im)])
    hashes["index_map_live_rowset"] = {"definition": hashes["index_map_backup_rowset"]["definition"], "value": live_hash}
    ck("C2 live index-map rowset hash == local backup rowset hash", live_hash == hashes["index_map_backup_rowset"]["value"])
    sd = [k for k in KEYS if k in st and sha_t(nz(st[k]["sanitized_text"])) != recs[k]["sanitized_text_sha256"]]
    ck("C3 sanitized_text: 800 keys, sha256(text) == manifest record sha", len(st) == 800 and set(st) == set(KEYS) and not sd, {"rows": len(st), "sha_mismatch": len(sd)})
    ck("C4 sanitized attrs == manifest (version / ds02 source hash)", {r["sanitized_version"] for r in st.values()} == {ident["sanitize"]["sanitized_version"]}
       and {r["data_version"] for r in st.values()} == {ident["ds02"]["hashes"]["reviews_context.jsonl"]})
    if sd: samples["C3"] = [mask(k) for k in sd[:5]]
    for side in ("raw_old", "raw_new"):
        if "rows" in res.get(side, {}):
            d = {r["review_key"]: r for r in res[side]["rows"]}
            for nname, fn in (("exact", nz), ("strip", lambda v: nz(v).strip())):
                eq_t = sum(1 for k in KEYS if k in d and sha_t(fn(d[k]["review_comment_title"])) == recs[k]["raw_title_sha256"])
                eq_m = sum(1 for k in KEYS if k in d and sha_t(fn(d[k]["review_comment_message"])) == recs[k]["raw_message_sha256"])
                out["db"]["%s_vs_manifest_raw_%s" % (side, nname)] = {"keys_found": len(d), "title_sha_equal": eq_t, "message_sha_equal": eq_m, "score_equal": sum(1 for k in KEYS if k in d and int(d[k]["review_score"]) == int(recs[k]["review_score"]))}
            out["db"]["%s_rowset" % side] = rowhash(["\t".join(map(str, textrow(d[k]))) for k in sorted(d) if k in d])
            hashes["%s_raw_rowset" % side] = {"definition": "sha256(sorted 'review_key\\tsha(title)\\tsha(message)\\tscore', exact normalization)", "value": out["db"]["%s_rowset" % side]}
    if "raw_old" in res and "raw_new" in res and "rows" in res["raw_old"] and "rows" in res["raw_new"]:
        a = {r["review_key"]: r for r in res["raw_old"]["rows"]}; b = {r["review_key"]: r for r in res["raw_new"]["rows"]}
        c = cmp_raw(a, b, "old", "old"); out["db"]["old_vs_new_514"] = c; ck("C5 old b1bc vs new 514: 800 keys, raw title/message/score identical", c["compared"] == 800 and c["differing_keys"] == 0, c)
        if c["differing_keys"] or c["compared"] < 800: samples["C5"] = [mask(k) for k in [x for x in KEYS if x not in a or x not in b or textrow(a[x]) != textrow(b[x])][:5]]
    if "rows" in res.get("rep_new", {}):
        rs = {r["order_id"]: r["rep_review_score_d04"] for r in res["rep_new"]["rows"]}
        bad = sorted(o for o, s in REP.items() if o not in rs or rs[o] is None or int(rs[o]) != int(s))
        ck("C6 514 order-scope representative score == indexed review score", len(rs) == len(REP) and not bad, {"representative_orders": len(REP), "found": len(rs), "mismatch": len(bad)})
        if bad: samples["C6"] = [omask(o) for o in bad[:5]]
    for nm in ("cand_v1", "legacy_v2"):
        if "rows" in res.get(nm, {}): out["db"][nm + "_aggregate_for_800_keys"] = dict(zip(res[nm]["columns"], [str(x) for x in list(res[nm]["rows"][0].values())]))
    v2 = list(res["legacy_v2"]["rows"][0].values()) if "rows" in res.get("legacy_v2", {}) and len(res["legacy_v2"]["rows"]) == 1 else None
    ck("C7 legacy v2 view: 800 rows, index_ready/text_ready sums 800, single text_data_version/sanitized_version/index_version/dataset",
       v2 is not None and int(v2[0]) == 800 and int(v2[1]) == 800 and int(v2[2]) == 800 and all(int(x) == 1 for x in v2[3:7]))
    v1 = list(res["cand_v1"]["rows"][0].values()) if "rows" in res.get("cand_v1", {}) and len(res["cand_v1"]["rows"]) == 1 else None
    ck("C8 candidate v1 view exposes the 800 manifest keys", v1 is not None and int(v1[0]) == 800)
    out["db"]["cand_v1_observation"] = ({"index_ready_sum": int(v1[1]), "text_ready_sum": int(v1[2]), "distinct_index_version": int(v1[3]), "distinct_index_data_version": int(v1[4]),
        "index_version": str(v1[5]), "index_data_version": str(v1[6])} if v1 is not None else None)
    out["hypothesis_refuted"] = ("DV-02 修订 2 报告称“候选 m4_v_review_evidence 的主库元数据表在候选库不存在 → index_ready=0”；本次对 800 键实测 SUM(index_ready)/SUM(text_ready)="
                                 + ("%s/%s" % (int(v1[1]), int(v1[2])) if v1 is not None else "n/a") + "。以实测为准；原因见 cand_v1_view_table_refs。")
    refs = out["db"].get("cand_v1_view_table_refs", [])
    ck("C8b candidate v1 view resolves main metadata tables (index/text columns come from the pinned legacy index)", "commerce_dw.m4_review_index_map" in refs and "commerce_dw.m4_review_sanitized_text" in refs
       and not out["db"].get("cand_local_m4_review_tables") and v1 is not None and str(v1[5]) == ptr["index_version"] and str(v1[6]) == ptr["corpus_version"])
out["statements"] = statements; out["masked_samples"] = samples
out["verdict"] = {"all_pass": all(c["pass"] for c in checks), "failed": [c["id"] for c in checks if not c["pass"]], "db_error": out["db"].get("error"),
                  "note": "只读、固定源、800 键有界；不输出任何评论文本/完整键。raw_snapshot_hash 相同不作为行级证据，行级结论仅来自本文件实算。"}
(O / "index800_check.json").write_bytes(json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
print(json.dumps({"all_pass": out["verdict"]["all_pass"], "failed": out["verdict"]["failed"], "db_error": out["verdict"]["db_error"], "db": {k: v for k, v in out["db"].items() if "rowset" not in k}}, ensure_ascii=True, indent=1))
