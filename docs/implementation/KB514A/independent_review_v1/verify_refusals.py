# -*- coding: utf-8 -*-
"""KB514A-review-1 part2: fail-closed refusal surface, SYNTHETIC in-process fixtures only (no DB writes, no E writes).
Release/manifest fixtures are byte copies in OS temp; drift cases seeded from one REAL provider call
(rows held in memory only, never printed). Expected refusal codes asserted per case."""
import sys, os, json, shutil, tempfile, hashlib
REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, os.path.join(REPO, "services")); sys.path.insert(0, os.path.join(REPO, "etl")); sys.path.insert(0, REPO)
import review_evidence_514 as P
import m4_release
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
tmp = tempfile.TemporaryDirectory()
rel_copy = os.path.join(tmp.name, "rel"); shutil.copytree(m4_release.RELEASE_DIR, rel_copy)
repo_tmp = os.path.join(tmp.name, "repo")
d514 = os.path.join(repo_tmp, "docs", "implementation", "DV-02", "revision2", "warehouse_runs", "b_8f61fb4d2d721259_69d11b9c", "run_3bafae84d0fb")
os.makedirs(d514, exist_ok=True)
shutil.copyfile(os.path.join(REPO, "docs", "implementation", "DV-02", "revision2", "warehouse_runs", "b_8f61fb4d2d721259_69d11b9c", "run_3bafae84d0fb", "manifest.json"), os.path.join(d514, "manifest.json"))
cor = m4_release.assert_corpus_readable(rel_copy)
identity = json.loads(open(os.path.join(rel_copy, "manifests", "corpus__9b660bc6.json"), encoding="utf-8").read())["identity"]
records = {r["review_key"]: r for r in identity["records"]}
ALL = sorted(records); N = len(ALL)
IDXV = "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe"
DSV = identity["ds02"]["hashes"]["reviews_context.jsonl"]; SANV = identity["sanitize"]["sanitized_version"]
def mk_row(k, **over):
    rec = records.get(k, {})
    r = {"review_key": k, "review_id": rec.get("review_id", "rid_" + k[-6:]), "order_id": rec.get("order_id", "0" * 32),
         "review_score": rec.get("review_score", 1), "review_creation_date": "2020-01-01", "review_answer_timestamp": None,
         "sanitized_text": "x", "index_ready": 1, "text_ready": 1, "index_doc_id": "d" + k[-4:], "index_chunk_id": "c" + k[-4:],
         "index_version": IDXV, "index_data_version": cor["corpus_version"], "text_data_version": DSV,
         "sanitized_version": SANV, "index_dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}
    r.update(over); return r
BASE = [mk_row(k) for k in ALL]
def mk_exec(rows_c, *, echo_shift=False, cols_c=None, guard=None):
    cc = cols_c or list(P.CAND_COLS)
    def cand(sql, *, row_cap, timeout_s):
        return {"sql": (sql + " ") if echo_shift else sql, "columns": cc,
                "rows": [tuple(r[c] for c in cc) for r in rows_c], "guard": guard}
    def corpus(sql, *, row_cap, timeout_s):
        cols = ["review_key"] + list(P.LEGACY_COLS)
        rr = [{"review_key": r["review_key"], **{c: r[c] for c in P.LEGACY_COLS}} for r in rows_c]
        return {"sql": sql, "columns": cols, "rows": [tuple(x[c] for c in cols) for x in rr]}
    return cand, corpus
def call(cand, corpus, **kw):
    kw.setdefault("row_cap", 2000); kw.setdefault("timeout_s", 300)
    edb = kw.pop("expect_db", "commerce_dw_cand_g514423729791")
    return P.load_verified_corpus_514(cand=cand, corpus=corpus, release_dir=rel_copy, repo=repo_tmp, expect_cand_db=edb, **kw)
RES = []
def case(name, expect_code, fn):
    try:
        fn(); RES.append({"case": name, "expected": expect_code, "raised": None, "pass": expect_code == "NO_REFUSAL_EXPECTED"})
    except P.EvidenceRefused as e:
        RES.append({"case": name, "expected": expect_code, "raised": e.code, "pass": e.code == expect_code})
    except Exception as e:
        RES.append({"case": name, "expected": expect_code, "raised": "%s:%s" % (type(e).__name__, str(e)[:60]), "pass": False})
drift = lambda field, val: [mk_row(k, **{field: val}) for k in ALL]
case("unknown_key_injected", "KEY_NOT_IN_MANIFEST", lambda: call(*mk_exec(BASE + [mk_row("rk_ffeeddccbbaa9988000001")])))
case("row_missing_count_mismatch", "ROW_COUNT_MISMATCH", lambda: call(*mk_exec(BASE[:N - 1])))
case("row_cap_too_small_for_manifest", "ROW_CAP_TOO_SMALL_FOR_MANIFEST", lambda: call(*mk_exec(BASE), row_cap=500))
case("caps_out_of_range", "ROW_CAP_INVALID", lambda: call(*mk_exec(BASE), row_cap=9999))
case("timeout_out_of_range", "TIMEOUT_INVALID", lambda: call(*mk_exec(BASE), timeout_s=0))
case("sql_echo_mismatch", "EXEC_RESULT_INVALID", lambda: call(*mk_exec(BASE, echo_shift=True)))
case("columns_missing", "COLUMNS_MISSING", lambda: call(*mk_exec(BASE, cols_c=[c for c in P.CAND_COLS if c != "sanitized_text"])))
case("score_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("review_score", 9))))
case("sanitized_body_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("sanitized_text", "tampered"))))
case("index_version_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("index_version", "deadbeef" + "0" * 56))))
case("index_data_version_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("index_data_version", "deadbeef"))))
case("text_data_version_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("text_data_version", "0" * 64))))
case("sanitized_version_drift", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("sanitized_version", "m4sanX"))))
case("readiness_not_one", "ROW_VERIFICATION_FAILED", lambda: call(*mk_exec(drift("index_ready", 0))))
def _guard_db():
    c, l = mk_exec(BASE)
    c2 = (lambda sql, *, row_cap, timeout_s: dict(c(sql, row_cap=row_cap, timeout_s=timeout_s), guard={"referenced_views": ["commerce_dw_cand_g999999999999.m4_v_review_evidence"]}))
    call(c2, l)
case("guard_exec_facet_wrong_db", "CAND_DB_MISMATCH", _guard_db)
case("cand_db_shape_invalid", "CAND_DB_INVALID", lambda: call(*mk_exec(BASE), expect_db="commerce_dw_cand_XYZ"))
case("key_shape_render_reject", "KEY_SHAPE_INVALID", lambda: P.render_review_key_list(["not_a_key"]))
case("free_sql_refused_by_shape_gate", "KEY_SHAPE_INVALID", lambda: P.render_review_key_list(["1; DROP TABLE x"]))
_REAL = {"rows": None}
def _real_rows():
    if _REAL["rows"] is None:
        import mysql.connector
        from m4_doris_client_cand import read_cfg
        cfg = read_cfg(); NEW = "commerce_dw_cand_g514423729791"; MAIN = "commerce_dw"
        def ex(db):
            def f(sql, *, row_cap, timeout_s):
                conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]), user="root",
                                               password=cfg.get("DORIS_ROOT_PASSWORD", ""), connection_timeout=20, read_timeout=int(timeout_s), charset="utf8mb4")
                try:
                    cur = conn.cursor(); cur.execute(sql); cols = [d[0] for d in cur.description]
                    return {"sql": sql, "columns": cols, "rows": cur.fetchmany(int(row_cap) + 1)}
                finally: conn.close()
            return f
        _REAL["rows"] = P.load_verified_corpus_514(cand=ex(NEW), corpus=ex(MAIN), row_cap=2000, timeout_s=300)["rows"]
    return _REAL["rows"]
def _rows_exec(rowsdict):
    def cand(sql, *, row_cap, timeout_s):
        return {"sql": sql, "columns": list(P.CAND_COLS), "rows": [tuple(r[c] for c in P.CAND_COLS) for r in rowsdict.values()]}
    def corpus(sql, *, row_cap, timeout_s):
        cols = ["review_key"] + list(P.LEGACY_COLS)
        rr = [{"review_key": k, **{c: r[c] for c in P.LEGACY_COLS}} for k, r in rowsdict.items()]
        return {"sql": sql, "columns": cols, "rows": [tuple(x[c] for c in cols) for x in rr]}
    return cand, corpus
case("baseline_real_rows_pass_guardchain", "NO_REFUSAL_EXPECTED", lambda: call(*_rows_exec(_real_rows())))
case("dataset_mismatch", "INDEX_DATASET_MISMATCH", lambda: call(*_rows_exec({k: dict(r, index_dataset_id="ffffffffffffffffffffffffffffffff") for k, r in _real_rows().items()})))
tmp.cleanup()
ok = all(r["pass"] for r in RES)
out = {"record_type": "kb514a_review1_refusals_synthetic", "review_id": "KB514A-review-1",
       "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "mode": "SYNTHETIC_IN_PROCESS_FIXTURES",
       "fixture_rows": N, "cases": RES, "all_pass": ok}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "o", "refusals_result.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps({"all_pass": ok, "n": len(RES), "failed": [r["case"] for r in RES if not r["pass"]]}, ensure_ascii=False))
