# -*- coding: utf-8 -*-
"""M4-03 真实评论小样与追溯映射：受控 SQL 候选统计 + 固定 seed 确定性抽样 + corpus/manifest 构建。

子命令：
  --probe     只读环境探针（D6 发布态/两元数据表行数/隔离 fixture/DS02 冻结 hash/旧 3 视图基线）
  --build     受控 SQL 全量候选 + DS02 上下文逐键核对 + 确定性抽样 + data/processed/m4_reviews/ 产物
  --recompute 独立重跑同一管线（新鲜 SQL/DS02/CSV 源），仅比对 corpus_version 与冻结 manifest 一致，零写入

治理：
- 候选/统计一律经 services/m4_doris_client.execute_m4（02 已批 3 视图白名单 + D6 前后快照 + M4 app 账户）；
- operator 诊断计数经 admin 连接（deploy/doris/.env.local 进程内读取；零打印零 argv）；
- 文本复用 DS02 已脱敏 title/message（不二次脱敏）；raw 文本只取 hash，原文零落盘；
- 抽样确定性：sha256(seed|review_key) 排序分层；重跑一致可独立复算。
"""
from __future__ import annotations

# ---- M6-B3 candidate bootstrap (A11): explicit live repo; candidate modules imported by file path; live sys.path untouched ----
# 本文件是 live 原件的**副本演进**（原件只读不改）。live app 永不导入本文件；本文件不向 sys.path 插入 live 目录：
# 需要的 live 只读原件（m4_corpus_common / DS02 规则 / sql_guard / 只读工厂）按文件路径 importlib 装载，repo 由 --repo 显式给出。
import importlib.util as _ilu
import os as _os
import sys as _sys
from pathlib import Path as _P

_CAND_SERVICES = _P(__file__).resolve().parents[2] / "services"


def _load_module(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    _sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _repo_from_argv() -> _P:
    """--repo 必填（显式 live 仓库根）；缺省 → 拒绝（绝不按本文件位置推断 live 路径）。"""
    argv = _sys.argv[1:]
    if "--repo" in argv:
        i = argv.index("--repo")
        if i + 1 < len(argv):
            return _P(argv[i + 1]).resolve(strict=True)
    if "--repo" in argv and argv.index("--repo") + 1 >= len(argv):
        raise SystemExit("REFUSED: --repo requires a path")
    raise SystemExit("REFUSED: --repo <live repo root> is required (candidate code never infers the live repo from its own location)")


def _load_live(name: str, rel: str, repo: _P):
    return _load_module(name, repo / rel)


import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path



# M6-B3 candidate: paths are derived ONLY from the explicit --repo at call time; no import-time live path
REPO = None  # set by main() from --repo
OUT_DIR = REPORT_DIR = DS02_DIR = None

_json = __import__("json")

DS02_FROZEN = {
    "reviews_context.jsonl": "97765bc5ea24dc7abd960ae6109c006983e2a32cc24b7ae4a176732555cb7e50",
    "review_key_source_map.jsonl": "8b8095fbe1d7206a35ad6bd7f35242b0aeff94d649534e715cb7d67a2a84a85b",
}

SOURCE9 = []  # M6-B3 candidate: live copy enumerated REPO/big_data at import; candidate derives nothing at import (reference copy only)
# （live 原件：sorted(p.name for p in (REPO / "big_data").glob("*.csv") if not p.name.startswith("olist_geolocation_dataset_part"))）

# 旧 3 视图 live 定义基线（02 已批注册表 definition_sha256；回归比对用）
OLD_VIEW_BASELINE = {
    "m4_v_category_member": "4fc0c65df96ed8b86a634559656459c89dbb9d2de9c57a9d1033761093dbef96",
    "m4_v_order_scope": "7b1a62ddec8bea4f76384c1de58a097da15a4e23d526ab7ae4548f394a1bfac8",
    "m4_v_review_evidence": "2ad1353ef6c017a3e0b7181448a9ab9df6bda37e1ca9707d81af67464d52a26f",
}

NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731


def _admin_conn():
    """M6-B3 candidate (A12): the live copy connected as root via d06_load_doris.cfg_read(); the candidate NEVER does.
    Admin initialization belongs to a later, separately reviewed root grant — never an application code path."""
    raise RuntimeError("REFUSED_ADMIN_CONNECTION: candidate code never opens admin/root connections (later root grant only)")


def _sha_ddl(ddl: str) -> str:
    return hashlib.sha256(ddl.encode("utf-8")).hexdigest()

def _sha_ddl(ddl: str) -> str:
    return hashlib.sha256(ddl.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- probe


def cmd_probe() -> int:
    from doris_client import assert_queryable
    snap = assert_queryable()
    out = {"record_type": "M4-03 build 前只读环境探针（诊断；凭据零记录）", "at": NOW(),
           "d6": {"active_data_version": snap.active_data_version,
                  "physical_db": snap.physical_db, "gate_state": snap.gate_state,
                  "journal_state": snap.journal_state},
           "ds02_frozen_hashes": {}, "tables": {}, "fixtures": {}, "old_views": {},
           "m4_app_grants": [], "source9": {}, "checks": {}}
    for f, want in DS02_FROZEN.items():
        got = cc.sha256_file(DS02_DIR / f)
        out["ds02_frozen_hashes"][f] = {"sha256": got, "match": got == want}
    out["source9"] = {n: cc.sha256_file(REPO / "big_data" / n) for n in SOURCE9}
    conn = _admin_conn()
    cur = conn.cursor()
    try:
        for t in ("m4_review_sanitized_text", "m4_review_index_map",
                  "m4_probe_dml_dup", "m4_probe_dml_uniq"):
            cur.execute(f"SELECT COUNT(*) FROM `commerce_dw`.`{t}`")
            n = int(cur.fetchone()[0])
            out["tables" if t.startswith("m4_review") else "fixtures"][t] = n
        for v, want in OLD_VIEW_BASELINE.items():
            cur.execute(f"SHOW CREATE VIEW `commerce_dw`.`{v}`")
            got = _sha_ddl(cur.fetchone()[1])
            out["old_views"][v] = {"sha256": got, "match_baseline": got == want}
        cur.execute("SHOW GRANTS FOR 'commerce_m4_app'@'%'")
        out["m4_app_grants"] = [r[0] for r in cur.fetchall()]
    finally:
        conn.close()
    out["checks"] = {
        "ds02_frozen_match": all(v["match"] for v in out["ds02_frozen_hashes"].values()),
        "old_views_unchanged": all(v["match_baseline"] for v in out["old_views"].values()),
        "operator_tables_present": set(out["tables"]) == {"m4_review_sanitized_text", "m4_review_index_map"},
        "fixtures_present": set(out["fixtures"]) == {"m4_probe_dml_dup", "m4_probe_dml_uniq"},
    }
    out["all_ok"] = (out["checks"]["ds02_frozen_match"] and out["checks"]["old_views_unchanged"]
                     and out["checks"]["operator_tables_present"] and out["checks"]["fixtures_present"])
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_env_probe.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"probe": "ok" if out["all_ok"] else "MISMATCH", "path": str(p),
                      "sha256": cc.sha256_file(p), "all_ok": out["all_ok"]}, ensure_ascii=False))
    return 0 if out["all_ok"] else 4


# ---------------------------------------------------------------- candidate SQL（受控白名单 3 视图）

Q_STATS = """
SELECT COALESCE(o.late_group,'none') AS lg, o.m13_eligible AS elig,
       CASE WHEN e.review_score BETWEEN 1 AND 2 THEN 'bad'
            WHEN e.review_score = 3 THEN 'mid'
            WHEN e.review_score BETWEEN 4 AND 5 THEN 'good' ELSE 'invalid' END AS band,
       COUNT(*) AS n
FROM commerce_dw.m4_v_review_evidence e
JOIN commerce_dw.m4_v_order_scope o ON o.order_id = e.order_id
GROUP BY COALESCE(o.late_group,'none'), o.m13_eligible,
         CASE WHEN e.review_score BETWEEN 1 AND 2 THEN 'bad'
              WHEN e.review_score = 3 THEN 'mid'
              WHEN e.review_score BETWEEN 4 AND 5 THEN 'good' ELSE 'invalid' END
LIMIT 200
"""

Q_CAND = """
SELECT e.review_key, e.review_id, e.order_id, e.review_score,
       e.review_creation_date, e.review_answer_timestamp,
       rep.rn_valid, rep.rn_score,
       o.rep_review_score_d04, o.score_rated, o.m13_eligible, o.late_group,
       o.customer_state, o.purchase_ym, o.is_delivered
FROM commerce_dw.m4_v_review_evidence e
JOIN (SELECT review_key, order_id, review_score AS rn_score,
             ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY
               CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC,
               review_answer_timestamp DESC, review_key DESC) AS rn_valid
      FROM commerce_dw.m4_v_review_evidence
      WHERE review_score BETWEEN 1 AND 5) rep ON rep.review_key = e.review_key
JOIN commerce_dw.m4_v_order_scope o ON o.order_id = e.order_id
LIMIT 150000
"""

Q_CATS = """
SELECT m.order_id, m.category, m.translated_flag
FROM commerce_dw.m4_v_review_evidence e
JOIN commerce_dw.m4_v_category_member m ON m.order_id = e.order_id
GROUP BY m.order_id, m.category, m.translated_flag
LIMIT 200000
"""


def _rows_of(res) -> list[dict]:
    cols = res["columns"]
    return [dict(zip(cols, r)) for r in res["rows"]]


class BuildAbort(Exception):
    def __init__(self, code: str, detail: str = "", exit_code: int = 5):
        self.code, self.detail, self.exit_code = code, detail, exit_code
        super().__init__(f"{code}: {detail}")


# ---------------------------------------------------------------- pipeline（build 与 recompute 共用；DB 只读）


def pipeline() -> dict:
    from m4_doris_client import execute_m4
    from doris_client import assert_queryable
    rules = cc.load_ds02_rules()
    snap = assert_queryable()

    ctx_path = DS02_DIR / "reviews_context.jsonl"
    map_path = DS02_DIR / "review_key_source_map.jsonl"
    for f, want in DS02_FROZEN.items():
        got = cc.sha256_file(DS02_DIR / f)
        if got != want:
            raise BuildAbort("DS02_BASELINE_DRIFT", f"{f} sha={got}")

    source9 = {n: cc.sha256_file(REPO / "big_data" / n) for n in SOURCE9}
    ds02_hashes = {f: cc.sha256_file(DS02_DIR / f)
                   for f in ("reviews_context.jsonl", "review_key_source_map.jsonl",
                             "validation_report.json", "qa_samples.jsonl")}
    ds02_py_sha = cc.sha256_file(REPO / "scripts/data_collection/02_reviews.py")
    contracts = {
        "m4_contract_sha256": cc.sha256_file(REPO / "config/metrics/commerce_metrics_m4_v1.json"),
        "base_contract_sha256": cc.sha256_file(REPO / "config/metrics/commerce_metrics_v1.json"),
        "m4_schema_registry_v1_sha256": cc.sha256_file(
            REPO / "knowledge/generated/m4/m4_schema_registry.json"),
        "m4_metrics_registry_v1_sha256": cc.sha256_file(
            REPO / "knowledge/generated/m4/m4_metrics_registry.json"),
    }
    hc_index = REPO / "knowledge/staging/business/olist_help_center/index.json"
    hc = json.loads(hc_index.read_text(encoding="utf-8"))
    help_center_kb = {"index_sha256": cc.sha256_file(hc_index), "cards": len(hc.get("cards", []))}

    stats_rows = _rows_of(execute_m4(Q_STATS, row_cap=1000, timeout_s=120))
    cand_rows = _rows_of(execute_m4(Q_CAND, row_cap=150000, timeout_s=300))
    cat_rows = _rows_of(execute_m4(Q_CATS, row_cap=200000, timeout_s=300))
    cand_by_key: dict[str, dict] = {r["review_key"]: r for r in cand_rows}
    cats_by_order: dict[str, list] = {}
    for c in cat_rows:
        cats_by_order.setdefault(c["order_id"], []).append(
            (c["category"], int(c["translated_flag"])))
    doris_headline = {(r["lg"], r["elig"], r["band"]): int(r["n"]) for r in stats_rows}

    # D04 代表复制核验（全量候选面）
    rep_by_order: dict[str, int] = {}
    rep_mismatch: list[str] = []
    for r in cand_rows:
        if r["rn_valid"] == 1:
            rep_by_order[r["order_id"]] = int(r["rn_score"])
            if r["score_rated"] == 1 and r["rep_review_score_d04"] is not None \
                    and int(r["rn_score"]) != int(r["rep_review_score_d04"]):
                rep_mismatch.append(r["review_key"])
    rated_orders = {r["order_id"] for r in cand_rows if r["score_rated"] == 1}
    missing_rep = sorted(o for o in rated_orders if o not in rep_by_order)
    if rep_mismatch or missing_rep:
        raise BuildAbort("D04_REPLICATION_MISMATCH",
                         f"mismatch={len(rep_mismatch)} missing={len(missing_rep)}")

    # DS02 pass1：流式最小上下文 + 序号一致性
    ordinal_by_key: dict[str, int] = {}
    with open(map_path, "r", encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            ordinal_by_key[o["review_key"]] = int(o["source_ordinal"])
    ds02_min: dict[str, dict] = {}
    ds02_total = 0
    with open(ctx_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            rec = json.loads(line)
            k = rec["review_key"]
            ds02_total += 1
            ds02_min[k] = {
                "review_id": rec["review_id"], "order_id": rec["order_id"],
                "review_score": rec["review_score"],
                "review_creation_date": rec["review_creation_date"],
                "review_answer_timestamp": rec["review_answer_timestamp"],
                "has_title": bool(rec["text"]["has_title"]),
                "has_message": bool(rec["text"]["has_message"]),
                "order_matched": bool(rec["flags"]["order_matched"]),
                "score_flag": rec["review_score_flag"],
            }
            if ordinal_by_key.get(k) != i:
                raise BuildAbort("ORDINAL_ORDER_MISMATCH", k)

    exclusions: Counter = Counter()
    mismatch_examples: list[dict] = []
    cand_keys = set(cand_by_key)
    for r in cand_rows:
        k = r["review_key"]
        d = ds02_min.get(k)
        if d is None:
            exclusions["cand_key_not_in_ds02"] += 1
            continue
        bad = cc.crosscheck_fields(r, d)
        if bad:
            exclusions["crosscheck_mismatch"] += 1
            if len(mismatch_examples) < 5:
                mismatch_examples.append({"review_key": k, "fields": bad})
            continue
        if not (d["has_title"] or d["has_message"]):
            exclusions["empty_text"] += 1
            continue
        if d["score_flag"] != "valid":
            exclusions["score_not_valid"] += 1
            continue
    ds02_text_keys = {k for k, d in ds02_min.items() if d["has_title"] or d["has_message"]}
    exclusions["ds02_text_rows_not_in_doris"] = len(ds02_text_keys - cand_keys)

    pool = []
    for r in cand_rows:
        k = r["review_key"]
        d = ds02_min.get(k)
        if d is None or not (d["has_title"] or d["has_message"]) \
                or d["score_flag"] != "valid" or cc.crosscheck_fields(r, d):
            continue
        pool.append({"review_key": k, "review_score": int(r["review_score"]),
                     "m13_eligible": int(r["m13_eligible"]), "late_group": r["late_group"],
                     "customer_state": r["customer_state"]})
    if len(pool) < cc.N_TARGET:
        raise BuildAbort("POOL_TOO_SMALL", f"pool={len(pool)}")

    sel = cc.select_sample(pool)
    selected = sel["selected"]
    if not (cc.N_MIN <= len(selected) <= cc.N_MAX):
        raise BuildAbort("SAMPLE_N_OUT_OF_RANGE", f"n={len(selected)}")

    # DS02 pass2：仅取 selected 的已脱敏文本
    need = set(selected)
    texts: dict[str, dict] = {}
    with open(ctx_path, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec["review_key"] in need:
                texts[rec["review_key"]] = rec

    # 原始 CSV：仅 selected 序号行，原文只取 hash；并复算 DS02 变换抽查
    import pandas as pd
    rev_csv = REPO / "big_data/olist_order_reviews_dataset.csv"
    df = pd.read_csv(rev_csv, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")
    if len(df) != ds02_total:
        raise BuildAbort("RAW_ROW_COUNT_MISMATCH", f"raw={len(df)} ds02={ds02_total}")
    ds02_recompute_diff = 0
    records = []
    for k in selected:
        r = cand_by_key[k]
        d = ds02_min[k]
        t = texts[k]
        ordv = ordinal_by_key[k]
        raw_title = df.iloc[ordv]["review_comment_title"]
        raw_msg = df.iloc[ordv]["review_comment_message"]
        rec_title = rules.mask_pii_row(rules.normalize_text(raw_title))[0] or None
        rec_msg = rules.mask_pii_row(rules.normalize_text(raw_msg))[0] or None
        if (rec_title or None) != (t["text"].get("title") or None) or \
           (rec_msg or None) != (t["text"].get("message") or None):
            ds02_recompute_diff += 1
        sanitized = cc.combine_sanitized(t["text"].get("title"), t["text"].get("message"))
        pii = cc.pii_scan(sanitized, rules)
        cats = sorted(cats_by_order.get(r["order_id"], []))
        records.append({
            "review_key": k, "source_ordinal": ordv, "review_id": r["review_id"],
            "order_id": r["order_id"], "review_score": int(r["review_score"]),
            "review_score_flag": d["score_flag"],
            "review_creation_date": cc._norm_ts(r["review_creation_date"]),
            "review_answer_timestamp": cc._norm_ts(r["review_answer_timestamp"]),
            "is_representative_d04": r["rn_valid"] == 1,
            "order_metadata": {
                "rep_review_score_d04": (int(r["rep_review_score_d04"])
                                          if r["rep_review_score_d04"] is not None else None),
                "score_rated": int(r["score_rated"]),
                "m13_eligible": int(r["m13_eligible"]), "late_group": r["late_group"],
                "is_delivered": int(r["is_delivered"]),
                "customer_state": r["customer_state"], "purchase_ym": r["purchase_ym"],
                "categories": cats,
            },
            "text": {"has_title": d["has_title"], "has_message": d["has_message"],
                     "sanitized_text": sanitized, "sanitized_version": cc.SANITIZED_VERSION},
            "hashes": {
                "raw_title_sha256": cc.sha256_text(raw_title),
                "raw_message_sha256": cc.sha256_text(raw_msg),
                "pt_title_sha256": cc.sha256_text(t["text"].get("title") or ""),
                "pt_message_sha256": cc.sha256_text(t["text"].get("message") or ""),
                "sanitized_text_sha256": cc.sha256_text(sanitized),
            },
            "pii": pii,
            "transforms": {
                "raw_to_pt": {"version": f"ds02-{ds02_py_sha}",
                              "source": "scripts/data_collection/02_reviews.py"},
                "pt_to_clean": {"version": cc.SANITIZED_VERSION, "spec": cc.SAN_COMBINE_SPEC},
            },
            "translation": None, "topics": None,
            "index": {"doc_id": None, "chunk_id": None, "dataset_id": None,
                      "index_version": None, "status": "pending"},
            "strata": cc.strata_of({"review_score": int(r["review_score"]),
                                    "m13_eligible": int(r["m13_eligible"]),
                                    "late_group": r["late_group"]}),
        })
    if ds02_recompute_diff:
        raise BuildAbort("DS02_RECOMPUTE_DIFF", f"n={ds02_recompute_diff}")
    residual_rows = [r["review_key"] for r in records
                     if any(r["pii"][f"residual_{n}"] for n in ("url", "email", "cpf", "phone"))]
    if residual_rows:
        raise BuildAbort("PII_RESIDUAL", ",".join(residual_rows[:5]))

    identity = cc.build_identity(
        selection_rule_id=cc.SELECTION_RULE_ID, seed=cc.SEED, n_target=cc.N_TARGET,
        strata_def={"score_band": "bad=1-2/mid=3/good=4-5（raw review_score）",
                     "logistics": "late/on_time=m13_eligible=1 且 late_group；other=其余",
                     "control": cc.CONTROL_DEF},
        phases_cfg={"p1_cell_quota": cc.P1_CELL_QUOTA, "p2_state_quota": cc.P2_STATE_QUOTA,
                     "p3_control_target": cc.P3_CONTROL_TARGET, "order": "P1→P2→P3→P4(fill)",
                     "rank": "sha256(seed|review_key) 升序"},
        source9=source9,
        ds02={"hashes": ds02_hashes, "transform_version": f"ds02-{ds02_py_sha}",
              "review_key_rule_prefix": "rk_012b61c7593e34f5_"},
        d6={"data_version": snap.active_data_version, "physical_db": snap.physical_db},
        contracts=contracts, help_center_kb=help_center_kb,
        sanitize={"ds02_rule_version": f"ds02-{ds02_py_sha}", "combine_spec": cc.SAN_COMBINE_SPEC,
                  "sanitized_version": cc.SANITIZED_VERSION},
        population={
            "doris_candidate_rows": len(cand_rows), "ds02_rows": ds02_total,
            "pool_eligible": len(pool),
            "exclusions": {k: int(v) for k, v in sorted(exclusions.items())},
            "doris_headline_strata": {f"{k[0]}|{k[1]}|{k[2]}": v
                                       for k, v in sorted(doris_headline.items(),
                                                          key=lambda x: str(x[0]))},
            "rep_mismatch_n": 0, "missing_rep_orders_n": 0,
        },
        records=[cc.identity_records_base(r) for r in records])
    corpus_version = cc.content_sha256(identity)
    return {"identity": identity, "corpus_version": corpus_version, "records": records,
            "sel": sel, "exclusions": exclusions, "mismatch_examples": mismatch_examples,
            "d6": {"data_version": snap.active_data_version, "physical_db": snap.physical_db}}


def cmd_build() -> int:
    try:
        out = pipeline()
    except BuildAbort as e:
        print(json.dumps({"build": "ABORT", "reason": e.code, "detail": e.detail}, ensure_ascii=False))
        return e.exit_code
    records = out["records"]
    n = len(records)
    corpus_version = out["corpus_version"]
    identity = out["identity"]
    manifest = {"corpus_version": corpus_version, "identity": identity,
                "envelope": {"generated_at": NOW(),
                             "generator": "scripts/data_collection/m4_corpus_sample.py",
                             "generator_sha256": cc.sha256_file(Path(__file__)),
                             "out_dir": str(OUT_DIR.relative_to(REPO)),
                             "identity_note": "identity 不含自身 hash/输出路径/pointer/墙钟/后生成 ID"}}
    source_data_version = identity["ds02"]["hashes"]["reviews_context.jsonl"]
    for r in records:
        r["corpus"] = {"corpus_version": corpus_version, "source_data_version": source_data_version}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    man_p = OUT_DIR / "corpus_manifest.json"
    map_p = OUT_DIR / "review_key_map.jsonl"
    stats_p = OUT_DIR / "selection_stats.json"
    man_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(map_p, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    band_cnt = Counter(r["strata"]["score_band"] for r in records)
    logi_cnt = Counter(r["strata"]["logistics"] for r in records)
    st_cnt = Counter((r["order_metadata"]["customer_state"] or "NULL") for r in records)
    cat_cnt = Counter("has_cat" if r["order_metadata"]["categories"] else "no_cat" for r in records)
    ctrl_n = sum(1 for r in records if r["strata"]["score_band"] == "good"
                 and r["strata"]["logistics"] == "on_time")
    rep_n = sum(1 for r in records if r["is_representative_d04"])
    dup_ids = [rid for rid, c in Counter(r["review_id"] for r in records).items() if c > 1]
    stats = {
        "record_type": "M4-03 抽样统计（覆盖率仅批次范围；不外推全量业务主题比例）",
        "at": NOW(), "n": n, "corpus_version": corpus_version,
        "seed": cc.SEED, "phases": out["sel"]["phases"],
        "pool_cells": out["sel"]["cells"], "pool_states": out["sel"]["state_pool"],
        "control_pool": out["sel"]["control_pool"],
        "batch": {"score_band": dict(sorted(band_cnt.items())),
                   "logistics": dict(sorted(logi_cnt.items())),
                   "category_membership": dict(sorted(cat_cnt.items())),
                   "customer_state": dict(sorted(st_cnt.items())),
                   "controls_good_on_time": ctrl_n, "representative_d04_rows": rep_n,
                   "duplicate_review_id_pairs": len(dup_ids),
                   "unique_review_keys": len({r["review_key"] for r in records}),
                   "source_ordinal_min": min(r["source_ordinal"] for r in records),
                   "pii_mask_rows": sum(1 for r in records if any(r["pii"]["mask_tokens"].values())),
                   "pii_residual_rows": 0},
        "exclusions": {k: int(v) for k, v in sorted(out["exclusions"].items())},
        "crosscheck": {"mismatch_total": out["exclusions"].get("crosscheck_mismatch", 0),
                        "examples": out["mismatch_examples"]},
        "files": {p.name: {"sha256": cc.sha256_file(p), "bytes": p.stat().st_size}
                  for p in (man_p, map_p)},
        "self_reference_note": "selection_stats.json 不含自身 hash（避免自引用）",
    }
    stats_p.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"build": "ok", "n": n, "corpus_version": corpus_version,
                      "manifest_sha256": cc.sha256_file(man_p),
                      "map_sha256": cc.sha256_file(map_p),
                      "stats_sha256": cc.sha256_file(stats_p),
                      "exclusions": stats["exclusions"]}, ensure_ascii=False))
    return 0


def cmd_recompute() -> int:
    """独立重跑管线（新鲜受控 SQL/DS02/CSV），仅比对 corpus_version；零写入。"""
    man_p = OUT_DIR / "corpus_manifest.json"
    if not man_p.exists():
        print(json.dumps({"recompute": "ABORT", "reason": "MANIFEST_MISSING"}, ensure_ascii=False))
        return 5
    frozen = json.loads(man_p.read_text(encoding="utf-8"))
    try:
        out = pipeline()
    except BuildAbort as e:
        print(json.dumps({"recompute": "ABORT", "reason": e.code, "detail": e.detail}, ensure_ascii=False))
        return e.exit_code
    match = out["corpus_version"] == frozen["corpus_version"]
    res = {"record_type": "M4-03 抽样重跑一致性（独立源复算；零写入）", "at": NOW(),
           "frozen_corpus_version": frozen["corpus_version"],
           "recomputed_corpus_version": out["corpus_version"], "match": match}
    p = REPORT_DIR / "m4_corpus_recompute.json"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"recompute": "ok" if match else "MISMATCH", "match": match,
                      "path": str(p), "sha256": cc.sha256_file(p)}, ensure_ascii=False))
    return 0 if match else 6


def main() -> int:
    """M6-B3 candidate entry（A12）：默认 dry-run。唯一真实动作 = 从已批准 DS02 + 实际只读 DW514 关联**离线**构建全量接受语料
    （m6_corpus_v2.build_corpus；只读工厂 + 既有守卫；零 admin/零写库）。live 的 --probe/--build/--recompute（admin/execute_m4 路径）保留为参考，
    候选入口拒绝（admin 桩）。"""
    import argparse
    ap = argparse.ArgumentParser(prog="m4_corpus_sample (M6-B3 candidate)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--build-full-corpus", action="store_true", help="offline full accepted corpus (read-only DW association)")
    g.add_argument("--probe", action="store_true"); g.add_argument("--build", action="store_true"); g.add_argument("--recompute", action="store_true")
    ap.add_argument("--repo", required=True); ap.add_argument("--out-dir", required=True); ap.add_argument("--batch-size", type=int, default=2000)
    a = ap.parse_args()
    repo = _P(a.repo).resolve(strict=True)
    out_dir = _P(a.out_dir).resolve(strict=False)
    for part in out_dir.parts:
        if part in ("output", "unified", "data") or "M6-B1" in part or "M6-B2" in part or "knowledge" in part:
            print(_json.dumps({"sample": "REFUSED", "code": "OUT_DIR_FORBIDDEN"}, ensure_ascii=False)); return 2
    if not a.build_full_corpus:
        print(_json.dumps({"sample": "REFUSED", "code": "live_subcommand_not_in_candidate", "detail": "--probe/--build/--recompute use admin/execute_m4; candidate only does --build-full-corpus (offline, read-only)"}, ensure_ascii=False)); return 2
    # live 只读依赖（既有只读工厂 / 既有守卫 / 既有已签父常量）按文件路径装载（不向 sys.path 插入任何 live 目录）
    ME = _load_live("m6_live_commerce_metric_entry", "services/commerce_metric_entry.py", repo)
    SG = _load_live("m6_live_sql_guard", "services/sql_guard.py", repo)
    registry20 = _load_live("m6_live_registry20", "services/commerce_metric_expansion/registry20.py", repo)
    corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
    fac = ME.readonly_factory()
    parent = registry20.ROOT_ADOPTED["parent_514"]
    res = corpus.build_corpus(repo, out_dir, connection_factory=fac, guard=SG.validate_sql, dw_parent=parent, batch_size=a.batch_size)
    # 独立重建（集合式比对 accepted_keys 与哈希）由 tests / receipt 步骤单独执行（需再次取 DW 行），不在此处重复连接
    summary = {"sample": "built_full_corpus", **{k: v for k, v in res["artifacts"].items() if k != "out_dir"}, "stats": res["stats"],
               "sanitized_version": res["sanitized_version"], "dw_rows_seen": res["dw_rows_seen"], "acceptance_rule": corpus.ACCEPTANCE_RULE,
               "raw_text_persisted": False, "admin_connections": 0, "db_writes": 0}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "m6_corpus_build_summary.json").write_text(_json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(_json.dumps({k: v for k, v in summary.items() if k != "stats"}, ensure_ascii=False)); return 0


if __name__ == "__main__":
    _sys.exit(main())
