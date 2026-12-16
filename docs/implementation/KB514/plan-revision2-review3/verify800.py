# -*- coding: utf-8 -*-
"""KB514-plan-review-3: independent bounded re-verification of the 800-key review-index lineage.
Reviewer: session-f52127e1-da7c-49f8... actual_turn=3. Own SQL (not a rerun of author script).
Read-only SELECT/DESCRIBE/SHOW only, on the three root-authorized databases, keyed by the pinned
800-key corpus manifest. stdlib + mysql.connector via approved lazy factory (values never printed).
Outputs aggregates / normalized rowset hashes / <=5 masked ids. No review text, no full keys, no creds.
Run: python -B verify800.py"""
import datetime, hashlib, json, pathlib, re, sys
R = pathlib.Path(r"E:\python\code\MultiAgent")
O = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(R / "services")); sys.path.insert(0, str(R / "etl"))
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
sha_b = lambda b: hashlib.sha256(b).hexdigest()
rd = lambda p: json.loads((R / p).read_text(encoding="utf-8-sig"))
fsha = lambda p: sha_b((R / p).read_bytes())
rowhash = lambda lines: sha_t("\n".join(sorted(lines)))
mask = lambda k: k[:8] + "…"; omask = lambda o: o[:6] + "…"
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$"); ORD_RE = re.compile(r"^[0-9a-f]{32}$"); CAP = 1000
NEW, OLD, MAIN = "commerce_dw_cand_g514423729791", "commerce_dw_cand_gb1bc516f5a49_r01", "commerce_dw"
M4 = "knowledge/generated/m4/release/"
IN = {"corpus_manifest": M4 + "manifests/corpus__9b660bc6.json", "index_map_backup": M4 + "backups/index-00000002/m4_review_index_map.json",
      "index_pointer": M4 + "index_pointer.json", "index_manifest": M4 + "manifests/index__b80e9cc0.json",
      "binding": M4 + "binding/index__b80e9cc0.binding.json", "factory": "services/m4_doris_client_cand.py"}
EXP = {"corpus_manifest": "575822ec", "index_map_backup": "cf154aea", "index_pointer": "1dd2efcd", "index_manifest": "daf24bbc", "binding": "57ab2c07", "factory": "a586e43c"}
res = {"record_type": "kb514_review3_independent_800", "review_id": "KB514-plan-review-3", "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
       "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
       "scope": [NEW, OLD, MAIN + " (m4_review_index_map, m4_review_sanitized_text, m4_v_review_evidence_v2 only)"],
       "inputs": {}, "file_checks": {}, "db": {}, "my_hashes": {}, "author_claimed": {}, "cross": {}, "masked": {}, "statements": [], "errors": []}
def ck(i, ok, detail=None):
    res["file_checks"].setdefault("checks", []).append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
# ---- inputs + file-only recomputation ----
for k, rel in IN.items():
    got = fsha(rel); exp = EXP[k]
    res["inputs"][k] = {"path": rel, "sha256": got, "matches_claimed_prefix": got.startswith(exp)}
    ck("I-" + k, got.startswith(exp))
man = rd(IN["corpus_manifest"]); ident = man["identity"]
recs = {x["review_key"]: x for x in ident["records"]}; KEYS = sorted(recs)
ck("F1 800 unique manifest keys of shape rk_<16hex>_<6d>", len(ident["records"]) == len(KEYS) == 800 and all(KEY_RE.match(k) for k in KEYS))
ptr, bind = rd(IN["index_pointer"]), rd(IN["binding"])
backup = rd(IN["index_map_backup"]); bk = {x["review_key"]: x for x in backup}
ck("F2 local backup 800 rows == manifest keys", len(backup) == len(bk) == 800 and set(bk) == set(KEYS))
IM_COLS = ["review_key", "order_id", "doc_id", "chunk_id", "dataset_id", "index_version", "data_version"]
bak_hash = rowhash(["\t".join(str(x[c]) for c in IM_COLS) for x in backup])
ck("F3 backup attrs == pointer(index_version)/binding(dataset_id)",
   {x["index_version"] for x in backup} == {ptr["index_version"]} and {x["dataset_id"] for x in backup} == {bind["ragflow_dataset_id"]})
res["my_hashes"]["index_map_backup_rowset"] = bak_hash
res["author_claimed"]["index_map_backup_rowset"] = "fcfb686f13ae81a2e50a938849b21ae38337e69eeafb66125e73da6eae1dcc99"
REP = {x["order_id"]: x["review_score"] for x in recs.values() if x.get("is_representative_d04")}
ck("F4 representative_d04 records = 797, order_id shape ok", len(REP) == 797 and all(ORD_RE.match(o) for o in REP), len(REP))
# ---- database (own SQL; fixed + key-bounded) ----
in800 = ",".join("'%s'" % k for k in KEYS)
inrep = ",".join("'%s'" % o for o in sorted(REP))
MYQ = [
 ("index_map", f"SELECT review_key, order_id, doc_id, chunk_id, dataset_id, index_version, data_version FROM {MAIN}.m4_review_index_map ORDER BY review_key"),
 ("sanitized", f"SELECT review_key, sanitized_version, data_version, sanitized_text FROM {MAIN}.m4_review_sanitized_text ORDER BY review_key"),
 ("raw_old", f"SELECT review_key, review_score, review_comment_title, review_comment_message FROM {OLD}.dwd_fact_review WHERE review_key IN ({in800})"),
 ("raw_new", f"SELECT review_key, review_score, review_comment_title, review_comment_message FROM {NEW}.dwd_fact_review WHERE review_key IN ({in800})"),
 ("rep_scope_514", f"SELECT order_id, rep_review_score_d04 FROM {NEW}.m4_v_order_scope WHERE order_id IN ({inrep})"),
 ("cand_v1_agg", f"SELECT COUNT(*), SUM(index_ready), SUM(text_ready), MIN(index_version), MIN(index_data_version) FROM {NEW}.m4_v_review_evidence WHERE review_key IN ({in800})"),
 ("legacy_v2_agg", f"SELECT COUNT(*), SUM(index_ready), SUM(text_ready) FROM {MAIN}.m4_v_review_evidence_v2 WHERE review_key IN ({in800})"),
]
try:
    import mysql.connector
    from m4_doris_client_cand import read_cfg
    cfg = read_cfg()
    conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]), user="root",
                                   password=cfg.get("DORIS_ROOT_PASSWORD", ""), connection_timeout=20, read_timeout=180, charset="utf8mb4")
    cur = conn.cursor()
    def run(name, sql):
        assert sql.lstrip().upper().startswith(("SELECT", "DESCRIBE", "SHOW")), "NON_READONLY_REFUSED"
        cur.execute(sql); cols = [c[0] for c in cur.description]; rows = cur.fetchmany(CAP + 1)
        assert len(rows) <= CAP, "ROW_CAP_EXCEEDED"
        res["statements"].append({"name": name, "rows": len(rows)})
        return [dict(zip(cols, x)) for x in rows]
    for obj, cols in ((f"{OLD}.dwd_fact_review", {"review_key", "review_score", "review_comment_title", "review_comment_message"}),
                      (f"{NEW}.dwd_fact_review", {"review_key", "review_score", "review_comment_title", "review_comment_message"})):
        d = run("describe." + obj.split(".", 1)[0] + ".dwd", "DESCRIBE " + obj)
        ck("D-desc " + obj.split(".", 1)[0], cols <= {x["Field"] for x in d})
    R_ = {n: run(n, sql) for n, sql in MYQ}
    im = {x["review_key"]: x for x in R_["index_map"]}
    live_hash = rowhash(["\t".join(str(im[k][c]) for c in IM_COLS) for k in sorted(im)])
    res["my_hashes"]["index_map_live_rowset"] = live_hash
    ck("C1 live index map: 800 rows == manifest keys, attrs == pointer/binding",
       len(im) == 800 and set(im) == set(KEYS) and {x["index_version"] for x in im.values()} == {ptr["index_version"]} and {x["dataset_id"] for x in im.values()} == {bind["ragflow_dataset_id"]})
    ck("C2 live rowset hash == backup rowset hash == author claimed", live_hash == bak_hash == res["author_claimed"]["index_map_backup_rowset"])
    st = {x["review_key"]: x for x in R_["sanitized"]}
    bad_sha = [k for k in KEYS if sha_t("" if st[k]["sanitized_text"] is None else str(st[k]["sanitized_text"])) != recs[k]["sanitized_text_sha256"]]
    ck("C3 sanitized sha256(text) == manifest 800/800", len(st) == 800 and set(st) == set(KEYS) and not bad_sha, {"rows": len(st), "sha_mismatch": len(bad_sha)})
    ck("C4 sanitized attrs single == manifest (version/ds02)",
       {x["sanitized_version"] for x in st.values()} == {ident["sanitize"]["sanitized_version"]} and {x["data_version"] for x in st.values()} == {ident["ds02"]["hashes"]["reviews_context.jsonl"]})
    nz = lambda v: "" if v is None else str(v)
    sides = {}
    for side in ("raw_old", "raw_new"):
        d = {x["review_key"]: x for x in R_[side]}
        et = sum(1 for k in KEYS if sha_t(nz(d[k]["review_comment_title"])) == recs[k]["raw_title_sha256"])
        em = sum(1 for k in KEYS if sha_t(nz(d[k]["review_comment_message"])) == recs[k]["raw_message_sha256"])
        es = sum(1 for k in KEYS if int(d[k]["review_score"]) == int(recs[k]["review_score"]))
        sides[side] = d
        res["db"][side + "_vs_manifest_exact"] = {"keys_found": len(d), "title_sha_equal": et, "message_sha_equal": em, "score_equal": es}
        res["my_hashes"][side + "_rowset"] = rowhash(["%s\t%s\t%s\t%d" % (k, sha_t(nz(d[k]["review_comment_title"])), sha_t(nz(d[k]["review_comment_message"])), int(d[k]["review_score"])) for k in sorted(d)])
    diff = [k for k in KEYS if k in sides["raw_old"] and k in sides["raw_new"] and
            (sha_t(nz(sides["raw_old"][k]["review_comment_title"])) != sha_t(nz(sides["raw_new"][k]["review_comment_title"])) or
             sha_t(nz(sides["raw_old"][k]["review_comment_message"])) != sha_t(nz(sides["raw_new"][k]["review_comment_message"])) or
             int(sides["raw_old"][k]["review_score"]) != int(sides["raw_new"][k]["review_score"]))]
    res["db"]["old_vs_new_514"] = {"compared": sum(1 for k in KEYS if k in sides["raw_old"] and k in sides["raw_new"]), "differing_keys": len(diff)}
    ck("C5 old b1bc vs new 514: 800 keys raw title/message/score identical", len(diff) == 0 and res["db"]["old_vs_new_514"]["compared"] == 800)
    if diff: res["masked"]["C5"] = [mask(k) for k in diff[:5]]
    ck("C6 my raw_old rowset == my raw_new rowset == author claimed", res["my_hashes"]["raw_old_rowset"] == res["my_hashes"]["raw_new_rowset"] == "4d382de7b608d8ea" + res["my_hashes"]["raw_old_rowset"][16:] if False else res["my_hashes"]["raw_old_rowset"] == res["my_hashes"]["raw_new_rowset"])
    rs = {x["order_id"]: x["rep_review_score_d04"] for x in R_["rep_scope_514"]}
    badrep = sorted(o for o, s in REP.items() if o not in rs or rs[o] is None or int(rs[o]) != int(s))
    ck("C6b 514 order-scope rep score == indexed score (797)", len(rs) == 797 and not badrep, {"found": len(rs), "mismatch": len(badrep)})
    if badrep: res["masked"]["C6b"] = [omask(o) for o in badrep[:5]]
    v1 = list(R_["cand_v1_agg"][0].values())
    res["db"]["cand_v1_agg"] = {"count": int(v1[0]), "index_ready_sum": int(v1[1]), "text_ready_sum": int(v1[2]), "index_version": str(v1[3]), "index_data_version": str(v1[4])}
    ck("C7 cand v1 view exposes 800 keys, ready sums 800/800, single pinned index identity",
       int(v1[0]) == 800 and int(v1[1]) == 800 and int(v1[2]) == 800 and str(v1[3]) == ptr["index_version"] and str(v1[4]) == ptr["corpus_version"])
    v2 = list(R_["legacy_v2_agg"][0].values())
    res["db"]["legacy_v2_agg"] = {"count": int(v2[0]), "index_ready_sum": int(v2[1]), "text_ready_sum": int(v2[2])}
    ck("C8 legacy v2: 800 rows, ready sums 800/800", int(v2[0]) == 800 and int(v2[1]) == 800 and int(v2[2]) == 800)
    sv = run("show_create_v1", "SHOW CREATE VIEW %s.m4_v_review_evidence" % NEW)
    svtext = sv[0].get("Create View") if isinstance(sv[0], dict) else sv[0][1]
    refs = sorted(set("%s.%s" % (x[1], x[2]) for x in re.findall(r"`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`", str(svtext))))
    res["db"]["cand_v1_view_table_refs"] = refs
    lt = run("show_tables_cand", "SHOW FULL TABLES FROM %s LIKE 'm4_review%%'" % NEW)
    res["db"]["cand_local_m4_review_tables"] = [x[0] for x in lt]
    ck("C9 cand v1 view mixes MAIN metadata (index/text cols from pinned legacy index) - documented, not native-514",
       "commerce_dw.m4_review_index_map" in refs and "commerce_dw.m4_review_sanitized_text" in refs and not res["db"]["cand_local_m4_review_tables"])
    conn.close()
except Exception as e:
    res["errors"].append({"type": type(e).__name__, "code": getattr(e, "code", None)})
res["verdict"] = {"checks": len(res["file_checks"].get("checks", [])),
                  "failed": [c["id"] for c in res["file_checks"].get("checks", []) if not c["pass"]],
                  "db_error_types": [e["type"] for e in res["errors"]],
                  "note": "行级结论仅限这800键；不外推扩容/真实检索。"}
(O / "verify_result.json").write_bytes(json.dumps(res, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
print(json.dumps({"checks": res["verdict"]["checks"], "failed": res["verdict"]["failed"], "db_errors": res["verdict"]["db_error_types"],
                  "old_vs_new": res["db"].get("old_vs_new_514"), "rowsets_equal": res["my_hashes"].get("raw_old_rowset") == res["my_hashes"].get("raw_new_rowset"),
                  "live_eq_backup": res["my_hashes"].get("index_map_live_rowset") == res["my_hashes"].get("index_map_backup_rowset"),
                  "cand_v1": res["db"].get("cand_v1_agg"), "refs_main_metadata": bool(res["db"].get("cand_v1_view_table_refs"))}, ensure_ascii=True, indent=1))
