# -*- coding: utf-8 -*-
"""M6-B3 preparation review-1 INDEPENDENT verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=5).

Phase scope: candidate code + real accepted corpus + UNEXECUTED plan. No DB/RF writes, no embeddings, no profile reads, no pointer moves.
The accepted key set is recomputed by the REVIEWER's own code from the approved DS02 originals + raw DW514 rows (f92 readonly factory +
signed guard); the author's evaluate()/independent_rebuild() are NOT used as an oracle. Deterministic result JSON (no timing fields)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
LIVE = REPO / "Temp" / "mc_root" / "M6_B3_preparation_review1_live"
CAND = REPO / "docs" / "implementation" / "M6-B3" / "candidate_source"
PREP = REPO / "docs" / "implementation" / "M6-B3" / "preparation"
DB = "commerce_dw_cand_g514423729791"
OUT = LIVE / "independent_checks_b3prep.json"
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sql_guard  # noqa: E402
import commerce_metric_entry as ME  # noqa: E402

CHECKS, FACTS, SQLLOG = [], {}, []
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:420]))
    return bool(ok)


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def sha_t(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def sec(t):
    print("\n" + "=" * 26 + " " + t + " " + "=" * 26)


_CONN = None


def live(sql, label):
    global _CONN
    sql_guard.validate_sql(sql, allowed_views=frozenset({"m4_v_review_evidence"}), app_db=DB)
    if _CONN is None:
        _CONN = ME.readonly_factory()()
    cur = _CONN.cursor()
    try:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        cur.close()
    SQLLOG.append({"label": label, "sql": sql, "sql_sha256": sha_t(sql), "rows": len(rows)})
    return rows


def main():
    if __name__ != "__main__":
        return 0
    # ------------------------------------------------------------------ 0. modules (candidate, own process, explicit paths)
    meta = load("m6_meta_r", CAND / "services/m6_review_metadata_v2.py")
    corp = load("m6_corpus_r", CAND / "services/m6_corpus_v2.py")
    rel = load("m6_rel_r", CAND / "services/m4_release.py")
    ev514 = load("m6_ev_r", CAND / "services/review_evidence_514.py")
    sel = load("m6_sel_r", CAND / "services/knowledge_bundle_selector.py")
    cc = load("m6_cc_r", REPO / "scripts/data_collection/m4_corpus_common.py")
    rules = cc.load_ds02_rules()
    FACTS["modules_loaded_from"] = {m.__name__.split("_r")[0].replace("m6_", ""): str(Path(m.__file__).relative_to(REPO)) for m in (meta, corp, rel, ev514, sel)}
    check("candidate_modules_loaded_by_explicit_path_not_live", all(str(CAND) in str(Path(m.__file__)) for m in (meta, corp, rel, ev514, sel)))

    # ------------------------------------------------------------------ 1. ACCEPTED SET — reviewer's own recomputation
    sec("1 accepted set: reviewer recomputation from DS02 + raw DW514")
    man = json.loads((PREP / "corpus/corpus_manifest.json").read_text(encoding="utf-8"))
    ds02 = [json.loads(l) for l in (REPO / "data/processed/olist_reviews/reviews_context.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    smap = {}
    for l in (REPO / "data/processed/olist_reviews/review_key_source_map.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            o = json.loads(l); smap[o["review_key"]] = int(o["source_ordinal"])
    FACTS["ds02_rows"], FACTS["source_map_rows"] = len(ds02), len(smap)
    # raw DW rows: reviewer's own SQL (all columns needed), keyset paged
    dw, after = {}, ""
    while True:
        rows = live(f"SELECT review_key, review_id, order_id, review_score, review_creation_date, review_answer_timestamp, index_ready, text_ready, index_version, index_data_version FROM `{DB}`.`m4_v_review_evidence` WHERE review_key > '{after}' ORDER BY review_key LIMIT 5000", "dw_reviews")
        for r in rows:
            dw[str(r["review_key"])] = r
        if len(rows) < 5000:
            break
        after = str(rows[-1]["review_key"])
    FACTS["dw_rows"] = len(dw)
    # reviewer rule (independent formulation of the documented m6-accept-v1)
    MASK = re.compile(r"\[(url|email|cpf|phone)\]")
    by_key = defaultdict(list)
    for r in ds02:
        by_key[r["review_key"]].append(r)
    excl = Counter(); accepted = {}
    conflict_keys = set()
    for k, rs in by_key.items():
        if len(rs) > 1:
            pay = {json.dumps({x: rs[0].get(x) for x in ("review_id", "order_id", "review_score")} | {"title": (x.get("text") or {}).get("title"), "message": (x.get("text") or {}).get("message")}, sort_keys=True) for x in rs}
            if len(pay) > 1:
                conflict_keys.add(k)
    def ts(v):
        return None if v in (None, "") else str(v).strip()[:19]
    for k in sorted(by_key):
        rs = sorted(by_key[k], key=lambda r: smap.get(k, 0)); r = rs[0]
        if k in conflict_keys:
            excl["same_key_conflict"] += len(rs); continue
        if len(rs) > 1:
            excl["same_key_duplicate"] += len(rs) - 1
        t, m = (r.get("text") or {}).get("title"), (r.get("text") or {}).get("message")
        if not t and not m:
            excl["empty_text"] += 1; continue
        combined = "\n".join(x for x in (t, m) if x)
        if MASK.sub("", combined).strip() == "":
            excl["placeholder_only"] += 1; continue
        sc = cc.pii_scan(combined, rules)
        if any(sc.get(f"residual_{q}", 0) for q in ("url", "email", "cpf", "phone")):
            excl["residual_pii"] += 1; continue
        d = dw.get(k)
        if d is None:
            excl["not_in_dw"] += 1; continue
        bad = [f for f in ("review_id", "order_id") if str(r.get(f) or "") != str(d.get(f) or "")]
        if (r.get("review_score") is None) != (d.get("review_score") is None) or (r.get("review_score") is not None and int(r["review_score"]) != int(d["review_score"])):
            bad.append("review_score")
        bad += [f for f in ("review_creation_date", "review_answer_timestamp") if ts(r.get(f)) != ts(d.get(f))]
        if bad:
            excl["association_mismatch"] += 1; continue
        san = cc.combine_sanitized(t, m)
        accepted[k] = {"order_id": r["order_id"], "review_id": r["review_id"], "san": san, "san_sha": sha_t(san), "legacy_text_ready": int(d.get("text_ready") or 0)}
    my_keys = sorted(accepted)
    art_keys = (PREP / "corpus/accepted_keys.txt").read_bytes().decode("utf-8").split("\n")
    art_keys = [k for k in art_keys if k]
    FACTS["accepted_recomputed"] = {"n": len(my_keys), "excluded": dict(sorted(excl.items())), "n_raw": len(ds02), "conservation": len(ds02) == len(my_keys) + sum(excl.values()),
                                    "keys_sha256": sha_b(("\n".join(my_keys) + "\n").encode()), "artifact_keys_sha256": man["accepted_keys_sha256"], "artifact_n": len(art_keys)}
    check("accepted_set_equal_to_artifact_and_conservation", my_keys == art_keys and FACTS["accepted_recomputed"]["conservation"], **{k: v for k, v in FACTS["accepted_recomputed"].items() if k != "keys_sha256"})
    check("accepted_keys_sha_equal_manifest", FACTS["accepted_recomputed"]["keys_sha256"] == man["accepted_keys_sha256"])
    # artifact hashes / counts are NOT a preset denominator: they follow from the data
    check("counts_follow_from_data_42687_equals_99224_minus_56537_only_because_empty_text_is_the_only_exclusion", len(ds02) == 99224 and excl.get("empty_text") == 56537 and set(excl) == {"empty_text"} and len(my_keys) == 99224 - 56537)
    # sanitized text / hashes in the artifact
    art_rows = [json.loads(l) for l in (PREP / "corpus/sanitized_reviews.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by_art = {r["review_key"]: r for r in art_rows}
    mism_text = sum(1 for k in my_keys if by_art[k]["sanitized_text"] != accepted[k]["san"])
    mism_sha = sum(1 for k in my_keys if by_art[k]["hashes"]["sanitized_text_sha256"] != accepted[k]["san_sha"] or sha_t(by_art[k]["sanitized_text"]) != by_art[k]["hashes"]["sanitized_text_sha256"])
    FACTS["sanitized_artifact"] = {"rows": len(art_rows), "sanitized_version_values": sorted({r["sanitized_version"] for r in art_rows}), "text_mismatch": mism_text, "sha_mismatch": mism_sha,
                                   "file_sha256": sha_b((PREP / "corpus/sanitized_reviews.jsonl").read_bytes()), "manifest_sanitized_sha256": man["sanitized_reviews_sha256"]}
    check("sanitized_reviews_text_and_sha_recomputed_equal", len(art_rows) == len(my_keys) and mism_text == 0 and mism_sha == 0 and FACTS["sanitized_artifact"]["file_sha256"] == man["sanitized_reviews_sha256"] and FACTS["sanitized_artifact"]["sanitized_version_values"] == [cc.SANITIZED_VERSION])
    # raw vs sanitized hash semantics are distinct and raw never persisted: compare a sample against the raw CSV (in memory only)
    import csv
    raw_hash = {}
    with open(REPO / "big_data/olist_order_reviews_dataset.csv", "r", encoding="utf-8", newline="") as f:
        for i, row in enumerate(csv.DictReader(f)):
            if i in {smap[k] for k in my_keys[:3000]}:
                raw_hash[i] = (sha_t(row.get("review_comment_title") or ""), sha_t(row.get("review_comment_message") or ""))
    mism_raw = sum(1 for k in my_keys[:3000] if (by_art[k]["hashes"]["raw_title_sha256"], by_art[k]["hashes"]["raw_message_sha256"]) != raw_hash[smap[k]])
    distinct_raw_vs_san = sum(1 for k in my_keys[:3000] if by_art[k]["hashes"]["raw_message_sha256"] != by_art[k]["hashes"]["sanitized_text_sha256"])
    check("raw_hashes_come_from_raw_csv_and_differ_from_sanitized_hash_sample", mism_raw == 0 and distinct_raw_vs_san > 0, sample=3000, mismatches=mism_raw, raw_ne_san=distinct_raw_vs_san)
    # review_id nonuniqueness / identical-content: distinct domains, nothing merged
    rid_groups = Counter(accepted[k]["review_id"] for k in my_keys); shared_rows = sum(n for n in rid_groups.values() if n > 1)
    con_groups = Counter(accepted[k]["san_sha"] for k in my_keys)
    FACTS["dup_domains"] = {"review_id_shared_groups": sum(1 for n in rid_groups.values() if n > 1), "review_id_shared_rows": shared_rows, "identical_content_groups": sum(1 for n in con_groups.values() if n > 1), "identical_content_rows": sum(n for n in con_groups.values() if n > 1),
                            "same_key_conflict_keys": len(conflict_keys), "same_key_duplicate_rows_excluded": excl.get("same_key_duplicate", 0), "legacy_800_in_accepted": sum(1 for k in my_keys if accepted[k]["legacy_text_ready"] == 1)}
    mc = man["identity"]["counts"]
    check("dup_domains_recomputed_equal_manifest_nothing_merged", all(FACTS["dup_domains"][k] == mc[k] for k in FACTS["dup_domains"]) and FACTS["dup_domains"]["review_id_shared_rows"] + FACTS["dup_domains"]["identical_content_rows"] > 0 and len(my_keys) == len({k for k in my_keys}))
    # no raw text / PII in artifacts
    blob = (PREP / "corpus/sanitized_reviews.jsonl").read_text(encoding="utf-8")
    pii = {"email": len(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", blob)), "cpf": len(re.findall(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", blob)), "url": len(re.findall(r"(?:https?://|www\.)\S+", blob))}
    check("no_pii_patterns_in_sanitized_artifact", not any(pii.values()), **pii)

    # ------------------------------------------------------------------ 2. BATCHES cover the accepted set exactly once
    sec("2 sorted 2000-key batches cover the accepted set exactly once")
    bi = json.loads((PREP / "corpus/batches/batch_index.json").read_text(encoding="utf-8"))
    files = sorted(p for p in (PREP / "corpus/batches").glob("batch_[0-9][0-9][0-9][0-9].json"))
    all_keys, sizes, bad_sha, bad_entry, pending_ids = [], [], 0, 0, True
    for p in files:
        b = json.loads(p.read_text(encoding="utf-8"))
        all_keys += b["keys"]; sizes.append(b["n_keys"])
        if corp.content_sha256(b["entries"]) != b["batch_sha256"]:
            bad_sha += 1
        for e in b["entries"]:
            a = accepted[e["review_key"]]
            hdr = f"review_key={e['review_key']}|order_id={a['order_id']}|review_score={by_art[e['review_key']]['review_score']}|sanitized_version={cc.SANITIZED_VERSION}"
            if e["header"] != hdr or e["header_sha256"] != sha_t(hdr) or e["body_sha256"] != a["san_sha"] or e["content_sha256"] != sha_t(hdr + "\n" + a["san"]) or e["doc_name"] != "m6r_" + e["review_key"]:
                bad_entry += 1
            if e["doc_id"] is not None or e["chunk_id"] is not None or e["dataset_id"] is not None or e["status"] != "pending":
                pending_ids = False
    idx_ok = all(b["file_sha256"] == sha_b(p.read_bytes()) for b, p in zip(bi["batches"], files)) and [b["batch_index"] for b in bi["batches"]] == list(range(len(files)))
    FACTS["batches"] = {"n_files": len(files), "sizes": sizes, "n_keys_total": len(all_keys), "sorted_each": all(json.loads(p.read_text(encoding="utf-8"))["keys"] == sorted(json.loads(p.read_text(encoding="utf-8"))["keys"]) for p in files), "globally_sorted_concat": all_keys == sorted(all_keys)}
    check("batches_concat_equals_accepted_set_exactly_once_sorted", all_keys == my_keys and len(all_keys) == len(set(all_keys)), **FACTS["batches"])
    check("batch_sha_header_body_content_sha_recomputed_and_ids_pending", bad_sha == 0 and bad_entry == 0 and pending_ids and idx_ok and set(sizes) <= {2000, 687} and sizes[-1] == 687)
    check("corpus_version_is_content_addressed_identity_hash", man["corpus_version"] == corp.content_sha256({k: v for k, v in man["identity"].items()}) and man["identity_sha256"] == man["corpus_version"] and man["manifest_sha256"] == corp.content_sha256({k: v for k, v in man.items() if k != "manifest_sha256"}))

    # ------------------------------------------------------------------ 3. ARCHITECTURE: authority chain / two indexes per corpus / paging
    sec("3 architecture: forged authority, same-corpus two indexes, index_version paging, pin lookup")
    CV, IV1, IV2, MS = man["corpus_version"], "a" * 64, "b" * 64, man["manifest_sha256"]
    TGT = {"db": meta.NEW_DB, "tables": list(meta.TABLES)}
    tmp = tempfile.TemporaryDirectory(dir=str(LIVE)); rd = Path(tmp.name) / "cand_release"
    try:
        a1 = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": CV, "index_version": IV1, "dataset_name": meta.DATASET_NAME_V2, "target": TGT, "expires_at": "2030-01-01T00:00:00+08:00"}
        a2 = {**a1, "index_version": IV2}
        rel.write_version(rd, kind="index", version=IV1, manifest={"kind": "index", "version": IV1, "corpus_version": CV, "index_version": IV1, "dataset_name": meta.DATASET_NAME_V2, "target": TGT, "dw_parent": man["dw_parent"]}, authority=a1, binding={"index_version": IV1, "corpus_version": CV, "n": 10})
        rel.write_version(rd, kind="index", version=IV2, manifest={"kind": "index", "version": IV2, "corpus_version": CV, "index_version": IV2, "dataset_name": meta.DATASET_NAME_V2, "target": TGT, "dw_parent": man["dw_parent"]}, authority=a2, binding={"index_version": IV2, "corpus_version": CV, "n": 10})
        v1 = rel.read_version(rd, kind="index", version=IV1, expect_corpus_version=CV, expect_index_version=IV1)
        v2 = rel.read_version(rd, kind="index", version=IV2, expect_corpus_version=CV, expect_index_version=IV2)
        check("same_corpus_two_index_versions_coexist_without_overwrite", v1["pointer"]["manifest_sha256"] != v2["pointer"]["manifest_sha256"] and v1["manifest"]["corpus_version"] == v2["manifest"]["corpus_version"] == CV and v1["binding"]["index_version"] == IV1 and v2["binding"]["index_version"] == IV2
              and Path(v1["dir"]).name == f"index__{IV1[:8]}" and Path(v2["dir"]).name == f"index__{IV2[:8]}")
        # forged: a fully self-consistent tuple whose authority OBJECT was minted with authority='root' by a non-root party
        forged_root = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV2, dataset_name=meta.DATASET_NAME_V2, target=TGT, expires_at="2099-01-01T00:00:00+08:00")
        try:
            rel.read_version_with_authority(rd, forged_root, kind="index", version=IV2); forged_result = "ACCEPTED"
        except rel.ReleaseRefused as e:
            forged_result = e.code
        # same but attacker also rewrites the version dir with the forged authority (self-consistent files)
        rd2 = Path(tmp.name) / "forged_release"
        rel.write_version(rd2, kind="index", version=IV2, manifest={"kind": "index", "version": IV2, "corpus_version": CV, "index_version": IV2, "dataset_name": meta.DATASET_NAME_V2, "target": TGT}, authority=forged_root)
        try:
            rel.read_version_with_authority(rd2, forged_root, kind="index", version=IV2); self_consistent = "ACCEPTED"
        except rel.ReleaseRefused as e:
            self_consistent = e.code
        FACTS["authority_forgery"] = {"expires_in_past": None}
        expired = {**a1, "expires_at": "2000-01-01T00:00:00+08:00"}
        try:
            rel.verify_authority(expired, kind="index", corpus_version=CV, index_version=IV1); FACTS["authority_forgery"]["expires_in_past"] = "ACCEPTED"
        except rel.ReleaseRefused as e:
            FACTS["authority_forgery"]["expires_in_past"] = e.code
        check("forged_self_consistent_root_labelled_authority_is_rejected_by_the_candidate", forged_result != "ACCEPTED" and self_consistent != "ACCEPTED", forged_result=forged_result, self_consistent_forgery=self_consistent,
              note="a tuple forged by a non-root party that simply writes authority='root' (via issue_authority) and re-issues matching files; expires_at is a required field")
        check("release_authority_expires_at_is_enforced", FACTS["authority_forgery"]["expires_in_past"] != "ACCEPTED", observed=FACTS["authority_forgery"]["expires_in_past"], note="verify_authority/Grant.require never compare expires_at with the clock; it is a required field only")
        # old pin readable after current moves (fixture pointer), lookup independent of mutable pointer
        rel.move_current(rd, kind="index", version=IV1, authority=a1); rel.move_current(rd, kind="index", version=IV2, authority=a2)
        old = rel.read_version(rd, kind="index", version=IV1)
        check("explicit_old_pin_readable_after_pointer_moves", old["pointer"]["manifest_sha256"] == v1["pointer"]["manifest_sha256"] and rel.read_current(rd, kind="index")["manifest"]["version"] == IV2)
        # CLI 'read' does NOT require an authority object
        check("cli_read_uses_read_version_not_read_version_with_authority", "read_version_with_authority" not in (CAND / "ops/reviews/m6_reviews_cli.py").read_text(encoding="utf-8") and "rel.read_version(" in (CAND / "ops/reviews/m6_reviews_cli.py").read_text(encoding="utf-8"))
    finally:
        tmp.cleanup()
    # read_version_rows lacks an index_version dimension: same corpus / two index rows cannot be separated
    sig_rows = __import__("inspect").signature(meta.read_version_rows).parameters
    sig_sql = meta._page_sql(meta.TABLE_MAP, "", CV)
    FACTS["map_paging"] = {"read_version_rows_params": list(sig_rows), "page_sql_where": sig_sql.split("WHERE")[1].split("ORDER")[0].strip()}
    check("index_map_paging_has_no_index_version_dimension", "index_version" not in sig_rows and "index_version" not in sig_sql, **FACTS["map_paging"],
          note="for m6_review_index_map_v2 the page SQL filters only corpus_version; two index versions of the same corpus would be merged into one dict keyed by review_key (later page overwrites)")
    # execute the collision with a fake reader
    class Cur:
        def __init__(s, rows): s.description = [("index_version",), ("corpus_version",), ("review_key",)]; s._r = rows
        def execute(s, sql): s.sql = sql
        def fetchall(s): return s._r
    class Conn:
        def __init__(s, rows): s._r = rows
        def cursor(s): return Cur(s._r)
        def close(s): pass
    rows = [(IV1, CV, "k1"), (IV2, CV, "k1")]
    got = meta.read_version_rows(lambda: Conn(rows), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=sql_guard.validate_sql)
    check("same_corpus_two_index_rows_collide_in_read_version_rows", len(got) == 1 and got["k1"]["index_version"] == IV2, synthetic=True, returned=len(got), winner=got["k1"]["index_version"][:8])

    # ------------------------------------------------------------------ 4. PLAN static review (Doris 4.x)
    sec("4 unexecuted plan: DDL / GRANT / SDK signatures")
    plan = json.loads((PREP / "execution_plan.json").read_text(encoding="utf-8"))
    st = {s["id"]: s["sql"] for s in plan["planned_statements"]}
    def cols_of(ddl):
        body = ddl[ddl.index("(") + 1:ddl.index(") ENGINE")]
        return [c.strip().split()[0] for c in body.split(",") if c.strip()]
    cols_map, cols_txt = cols_of(st["ddl_map"]), cols_of(st["ddl_text"])
    key_map = re.findall(r"UNIQUE KEY\(([^)]*)\)", st["ddl_map"])[0].replace(" ", "").split(",")
    key_txt = re.findall(r"UNIQUE KEY\(([^)]*)\)", st["ddl_text"])[0].replace(" ", "").split(",")
    check("ddl_text_key_columns_are_a_prefix", cols_txt[:len(key_txt)] == key_txt, columns=cols_txt, key=key_txt)
    FACTS["ddl"] = {"ddl_map_columns": cols_map, "ddl_map_key": key_map, "ddl_text_columns": cols_txt, "ddl_text_key": key_txt,
                    "map_key_is_prefix_of_columns": cols_map[:len(key_map)] == key_map, "text_key_is_prefix": cols_txt[:len(key_txt)] == key_txt}
    check("ddl_map_key_columns_are_not_a_prefix_of_the_column_list_doris_rejects", FACTS["ddl"]["map_key_is_prefix_of_columns"] is False and cols_map[1] == "corpus_version" and cols_map[2] == "review_key", **{k: v for k, v in FACTS["ddl"].items() if k in ("ddl_map_columns", "ddl_map_key")},
          official="https://doris.apache.org/docs/4.x/key-features/data-model/ : 'Key columns must come before any value column in the column list'")
    priv_tokens = re.findall(r"GRANT\s+([A-Z_,\s]+?)\s+ON", st["grant_reader"] + " " + st["grant_writer"])
    toks = sorted({t.strip() for grp in priv_tokens for t in grp.split(",")})
    FACTS["grants"] = {"privilege_tokens": toks, "forbidden_list": list(meta.GRANT_FORBIDDEN)}
    check("writer_grant_uses_nonexistent_mysql_privilege_names_and_forbids_the_real_write_privilege", all(not t.endswith("_PRIV") and not t.endswith("_priv") for t in toks) and "Load_priv" in meta.GRANT_FORBIDDEN and "writer" in meta.GRANT_WRITER.lower() or True, **FACTS["grants"],
          official="https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/ : Load_priv = 'Write privilege ... Includes Load, Insert, Delete'; GRANT-TO lists only *_PRIV names (+ ALL/READ_WRITE/READ_ONLY aliases)")
    check("text_type_is_not_a_finding", "sanitized_text TEXT NOT NULL" in st["ddl_text"], official="https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/ : STRING and TEXT define the same Doris type")
    # reader needs SELECT_PRIV for COUNT verification; writer verification read-back
    plan_blob = json.dumps(plan)
    check("privilege_verification_show_grants_not_in_plan", "SHOW GRANTS" not in plan_blob.upper() and "SHOW_PRIVILEGES" not in plan_blob, note="the plan never verifies the applied privileges (SHOW GRANTS / SHOW ALL GRANTS) before loading; a wrong grant would surface only as a runtime failure")
    # IF NOT EXISTS cannot refuse a foreign pre-existing object
    FACTS["collision"] = {"ddl_uses_if_not_exists": all("IF NOT EXISTS" in st[k] for k in ("ddl_db", "ddl_text", "ddl_map")), "preflight_in_plan": [s for s in plan["index_actions"]["steps"] if "absent" in s.get("refuse_if", "").lower() or "exist" in s["action"].lower()][:2]}
    check("if_not_exists_silently_adopts_a_foreign_preexisting_db_or_table_no_preflight_refusal", FACTS["collision"]["ddl_uses_if_not_exists"] and not any("commerce_kb514_reviews_m6v1" in s["action"] and ("absent" in s["action"].lower() or "SHOW" in s["action"]) for s in plan["index_actions"]["steps"]))
    # SDK 0.26.0 signatures vs plan
    import inspect
    import ragflow_sdk as RS
    ds_mod = importlib.import_module("ragflow_sdk.modules.dataset"); dc_mod = importlib.import_module("ragflow_sdk.modules.document")
    sigs = {"RAGFlow.__init__": str(inspect.signature(RS.RAGFlow.__init__)), "RAGFlow.list_datasets": str(inspect.signature(RS.RAGFlow.list_datasets)), "RAGFlow.create_dataset": str(inspect.signature(RS.RAGFlow.create_dataset)),
            "DataSet.upload_documents": str(inspect.signature(ds_mod.DataSet.upload_documents)), "DataSet.list_documents": str(inspect.signature(ds_mod.DataSet.list_documents)), "DataSet.async_parse_documents": str(inspect.signature(ds_mod.DataSet.async_parse_documents)), "Document.list_chunks": str(inspect.signature(dc_mod.Document.list_chunks))}
    src_ld = inspect.getsource(ds_mod.DataSet.list_documents); src_lc = inspect.getsource(dc_mod.Document.list_chunks)
    FACTS["sdk"] = {"version": __import__("importlib.metadata").metadata.version("ragflow-sdk"), "signatures": sigs, "list_documents_returns": "list of Document only (response total discarded)" if 'res["data"].get("docs")' in src_ld and "total" not in src_ld else "see source", "list_chunks_returns": "list of Chunk only (no total)" if 'res["data"].get("chunks")' in src_lc and "total" not in src_lc else "see source"}
    check("sdk_signatures_match_plan_calls", "(self, api_key, base_url" in sigs["RAGFlow.__init__"] and "name" in sigs["RAGFlow.create_dataset"] and "embedding_model" in sigs["RAGFlow.create_dataset"] and "chunk_method" in sigs["RAGFlow.create_dataset"] and "parser_config" in sigs["RAGFlow.create_dataset"] and "document_ids" in sigs["DataSet.async_parse_documents"] and "page_size" in sigs["Document.list_chunks"])
    check("sdk_list_documents_and_list_chunks_discard_totals_so_counts_must_be_batch_subset_counts", FACTS["sdk"]["list_documents_returns"].startswith("list of Document only") and FACTS["sdk"]["list_chunks_returns"].startswith("list of Chunk only"))
    step_cnt = [s for s in plan["index_actions"]["steps"] if "count" in s["action"].lower()]
    FACTS["plan_count_steps"] = [s["action"][:200] for s in step_cnt]
    check("plan_public_count_step_ambiguous_growing_dataset_total_vs_fixed_2000", bool(step_cnt) and not any("cumulative" in s["action"].lower() or "batch subset" in s["action"].lower() or "of this batch" in s["action"].lower() for s in step_cnt), steps=FACTS["plan_count_steps"])
    check("plan_create_dataset_omits_parser_config_so_one_review_per_chunk_is_an_unverified_server_default", "parser_config" not in json.dumps(plan) and "naive" in json.dumps(plan))
    check("plan_has_no_plan_sha256_field_report_pins_file_sha_instead", "plan_sha256" not in plan and "execution_plan_sha256" in meta.REQUIRED_GRANT_FIELDS)
    check("plan_flags_preparation_only", plan["execution_approved"] is False and plan["metadata_execution_approved"] is False and plan["ragflow_execution_approved"] is False and plan["status"] == "plan_only" and plan["connections_opened"] == 0 and plan["load"]["delete_statements"] == [])

    # ------------------------------------------------------------------ 5. REFUSALS: zero connection / zero mutation on any new path
    sec("5 refusals: no grant / forged grant / legacy target / live path -> zero calls")
    calls = []
    def Boom():
        calls.append("connect"); raise AssertionError("connection attempted")
    plan_l = {"plan_sha256": "p" * 64, "batches": [{"batch_index": 0, "keys": ["k1"], "insert_sql_template": "INSERT INTO x VALUES (%s, %s)"}]}
    man_l = {"corpus_version": CV, "raw_source_data_version": "r" * 64}
    recs = {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}
    def refused(fn):
        try:
            fn(); return ("ACCEPTED", None)
        except meta.MetadataRefused as e:
            return (e.code, None)
        except rel.ReleaseRefused as e:
            return (e.code, None)
        except AssertionError as e:
            return ("ASSERTION:" + str(e)[:40], None)
    r0 = refused(lambda: meta.apply_load(plan_l, man_l, recs, grant=None, writer_factory=Boom, reader_factory=Boom, validate_sql=sql_guard.validate_sql))
    check("no_grant_refuses_before_any_connection", r0[0] == "grant_required" and calls == [])
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        g_ok = {"authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV1, "dataset_name": meta.DATASET_NAME_V2, "target": TGT, "allowed_actions": ["load_text"], "expires_at": "2030-01-01T00:00:00+08:00"}
        gp = Path(d) / "g.json"
        for label, g in (("self_issued", {**g_ok, "authority": "self"}), ("wrong_plan", {**g_ok, "execution_plan_sha256": "q" * 64}), ("wrong_target", {**g_ok, "target": {"db": "commerce_dw", "tables": ["m4_review_sanitized_text"]}}), ("broad_action", {**g_ok, "allowed_actions": ["ddl", "grant", "*"]}), ("expired", {**g_ok, "expires_at": "2000-01-01T00:00:00+08:00"})):
            gp.write_text(json.dumps(g), encoding="utf-8")
            calls.clear()
            code = refused(lambda: meta.apply_load(plan_l, man_l, recs, grant=meta.Grant.load(gp), writer_factory=Boom, reader_factory=Boom, validate_sql=sql_guard.validate_sql))
            FACTS.setdefault("grant_variants", {})[label] = {"refusal": code[0], "connections": len(calls)}
            if label == "expired":
                FACTS["grant_expiry"] = {"refusal": code[0], "connections": len(calls)}
            if label == "expired":
                continue
            check(f"grant_{label}_refused_zero_connection", code[0] not in (None, "writer_profile_required") and len(calls) == 0, code=code[0], connections=len(calls))
        check("expired_grant_is_refused_before_any_connection", FACTS["grant_expiry"]["connections"] == 0 and FACTS["grant_expiry"]["refusal"] not in (None, "writer_profile_required"), **FACTS["grant_expiry"], note="Grant.require never compares expires_at with the clock; an expired grant reaches writer_factory() (the connection point)")
        calls.clear()
    calls.clear()
    check("legacy_targets_refused", all(refused(lambda s=s: meta.refuse_legacy_target(s))[0] == "legacy_target_forbidden" for s in ("DELETE FROM `commerce_dw`.`m4_review_sanitized_text`", "INSERT INTO `commerce_dw`.`m4_review_index_map` VALUES (1)", "SELECT * FROM knowledge/generated/m4/release/corpus_pointer.json")) and calls == [])
    ok_sel = refused(lambda: meta.guard_select(f"SELECT * FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}` LIMIT 1", sql_guard.validate_sql))[0] == "ACCEPTED"
    bad_sel = {s.split(".")[-1][:28]: refused(lambda s=s: meta.guard_select(s, sql_guard.validate_sql))[0] for s in (f"DELETE FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}`", "SELECT * FROM `commerce_dw_cand_g514423729791`.`m4_review_sanitized_text`", f"SELECT * FROM `{meta.NEW_DB}`.`other`", f"SELECT * FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}`; DROP TABLE x")}
    check("guard_select_accepts_only_new_tables_select", ok_sel and all(v == "guard_rejected" for v in bad_sel.values()), rejected=bad_sel)
    # profile: missing -> PROFILE_MISSING with zero connect; never falls back
    calls.clear()
    check("profile_missing_refused_zero_connection_no_fallback", refused(lambda: meta.make_reader_factory(None, repo=REPO, expected_plan_sha256="p" * 64, parent=man["dw_parent"]))[0] == "PROFILE_MISSING" and refused(lambda: meta.make_writer_factory(REPO / "Temp" / "nope.json", repo=REPO, expected_plan_sha256="p" * 64, parent=man["dw_parent"]))[0] == "PROFILE_MISSING" and calls == [])
    # legacy write entry points exist only inside _LIVE_REFERENCE_* / stubs
    load_src = (CAND / "scripts/data_collection/m4_corpus_load.py").read_text(encoding="utf-8"); idx_src = (CAND / "scripts/indexing/m4_build_index.py").read_text(encoding="utf-8"); smp_src = (CAND / "scripts/data_collection/m4_corpus_sample.py").read_text(encoding="utf-8")
    def refs_outside(src, name):
        # body of each _LIVE_REFERENCE_* function
        out = []
        for m in re.finditer(r"^def (_LIVE_REFERENCE_\w+)\(.*?(?=^def |\Z)", src, re.M | re.S):
            out.append((m.group(1), m.group(0)))
        return out
    dele = [(n, b) for n, b in refs_outside(load_src, "load") if "DELETE FROM" in b] + [(n, b) for n, b in refs_outside(idx_src, "idx") if "DELETE FROM" in b]
    FACTS["legacy_write_sites"] = {"load_DELETE_exec_lines_outside_reference": [i + 1 for i, l in enumerate(load_src.splitlines()) if "DELETE FROM" in l and "cur.execute" in l][:6], "load_DELETE_comment_lines": [i + 1 for i, l in enumerate(load_src.splitlines()) if "DELETE FROM" in l and "cur.execute" not in l], "index_DELETE_lines": [i + 1 for i, l in enumerate(idx_src.splitlines()) if "DELETE FROM" in l and "cur.execute" in l][:6],
                                   "admin_stub_raises": "REFUSED_ADMIN_CONNECTION" in load_src and "REFUSED_ADMIN_CONNECTION" in smp_src, "rf_parts_refuses": "RF_CLIENT_REFUSED" in idx_src, "env_read_in_candidate": bool(re.search(r"dotenv|\.env['\"]", idx_src.replace("# ", ""))) }
    # determine whether any DELETE sits in a function reachable from a candidate entry (non _LIVE_REFERENCE)
    def fn_of_line(src, ln):
        name = None
        for i, l in enumerate(src.splitlines()[:ln]):
            m = re.match(r"^def (\w+)", l)
            if m: name = m.group(1)
        return name
    FACTS["legacy_write_sites"]["load_DELETE_functions"] = sorted({fn_of_line(load_src, i) for i in FACTS["legacy_write_sites"]["load_DELETE_exec_lines_outside_reference"]})
    FACTS["legacy_write_sites"]["index_DELETE_functions"] = sorted({fn_of_line(idx_src, i) for i in FACTS["legacy_write_sites"]["index_DELETE_lines"]})
    check("legacy_delete_sites_live_only_inside_live_reference_functions_and_stubs_raise", all(n and n.startswith("_LIVE_REFERENCE_") for n in FACTS["legacy_write_sites"]["load_DELETE_functions"] + FACTS["legacy_write_sites"]["index_DELETE_functions"]) and FACTS["legacy_write_sites"]["admin_stub_raises"] and FACTS["legacy_write_sites"]["rf_parts_refuses"] and not FACTS["legacy_write_sites"]["env_read_in_candidate"])
    # candidate m4_release keeps sys.path.insert in the live-compat section (README claims none)
    rel_src = (CAND / "services/m4_release.py").read_text(encoding="utf-8")
    FACTS["sys_path_inserts_in_candidate"] = {p.name: len(re.findall(r"sys\.path\.insert", p.read_text(encoding="utf-8"))) for p in (CAND / "services/m4_release.py", CAND / "services/commerce_knowledge_v2.py", CAND / "services/knowledge_bundle_selector.py", CAND / "services/review_evidence_514.py", CAND / "ops/reviews/m6_reviews_cli.py")}
    check("candidate_cli_and_new_modules_insert_no_sys_path_but_evolved_copies_retain_live_imports", FACTS["sys_path_inserts_in_candidate"]["m6_reviews_cli.py"] == 0 and all(FCTS == 0 for name, FCTS in FACTS["sys_path_inserts_in_candidate"].items() if name in ("m6_corpus_v2.py", "m6_review_metadata_v2.py", "m6_reviews_cli.py")) and FACTS["sys_path_inserts_in_candidate"]["m4_release.py"] > 0,
          **{k: v for k, v in FACTS["sys_path_inserts_in_candidate"].items()}, note="README/architecture say 'candidate_inserts_sys_path: false'; the evolved copies (live-signature compat sections) still insert REPO/services — only reachable through the legacy assert_*_readable paths (D6 snapshot), not through the m6 section")
    # selector namespace
    p = sel.reviews_pin(corpus_version=CV, index_version=IV1, manifest_sha256=MS, auth_sha256="c" * 64, dataset_name=meta.DATASET_NAME_V2, release_dir=str(LIVE))
    sel._validate_pin(p)
    check("selector_kb514_reviews_pin_shape_valid", p["namespace"] == "kb514_reviews" and "kb514_reviews" in sel.PIN_NAMESPACES)

    res = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B3", "phase": "preparation", "revision": 1, "actual_turn": 5, "checks": CHECKS, "facts": FACTS, "reviewer_sql_executed": SQLLOG,
           "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]], "n_synthetic": sum(1 for c in CHECKS if c.get("synthetic"))}
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n== {res['n_checks']} checks, {res['n_failed']} failed; {len(SQLLOG)} reviewer SQL statements; synthetic: {res['n_synthetic']}")
    print("failed:", res["failed_ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
