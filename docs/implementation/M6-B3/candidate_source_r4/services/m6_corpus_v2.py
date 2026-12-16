# -*- coding: utf-8 -*-
"""M6-B3 candidate: services/m6_corpus_v2.py — FULL accepted review corpus (preparation; offline build only).

所有权：M6-B3 候选源（docs/implementation/M6-B3/candidate_source）；live app 不导入本模块；显式 repo 参数；不改任何 live 源。

身份三分（scope A8）：
  raw source identity  = Olist 原始 CSV SHA（review_key 前缀 rk_<csv_sha16>_<ordinal>）+ DS02 两 JSONL SHA（scope 已核准）
  DW parent identity   = registry20.ROOT_ADOPTED.parent_514（db / data_version / parent manifest sha）
  corpus/index identity= 本模块内容寻址 corpus_version / manifest_sha256（index identity 另见 m6_review_metadata_v2）

接受规则 ACCEPTANCE_RULE = m6-accept-v1（候选新规则版本；DS02/m4_corpus_common 清洗器原件只读不改，sanitized_version 仍为 m4san1_*）：
  1. 身份：review_key 是规范稳定身份；review_id 非唯一**不得**静默合并不同评论（DS02：789 个 review_id 跨订单冲突组）。
     - 同 review_key 重复行（same_key_duplicate）：按 source_ordinal 保留首行，其余排除并计数；
     - 同 review_key 载荷冲突（same_key_conflict）：该 key 整体排除并计数；
     - review_id 跨 key 共享（review_id_shared）：全部保留（各自是真实独立评论事件），计数并标记；
     - 不同 key 内容完全相同（identical_content_group）：全部保留；组内**每个**成员标记 content_duplicate_of=组内最小 key（组锚点，
       含锚点自身——表示"属于以该 key 为锚的相同内容组"；单例组为 null），计数（不合并、不丢账）。
  2. 文本：title/message 为 DS02 已脱敏文本；sanitized_text = combine_sanitized(title, message)（m4_corpus_common，原样复用）。
     - 空文本（title 与 message 皆空）→ empty_text 排除；
     - 去掩码 token 后为空/仅占位（placeholder_only）→ 排除；
     - 残留 PII 扫描（DS02 规则）> 0 → residual_pii 排除（应为 0）；任何产物不含 raw 文本。
  3. 关联：review_key ↔ DW514 `m4_v_review_evidence`（f92 十对象之一）经既有只读工厂 + 既有 sql_guard 的固定 SELECT（keyset 分页，有界）；
     review_id/order_id/score/时间戳逐字段一致（m4_corpus_common.crosscheck_fields）；不一致 → association_mismatch 排除；DW 无此 key → not_in_dw 排除。
  4. accepted_keys = 实际通过 1–3 的集合（不预填任何旧计数）；raw == accepted + Σexclusions（守恒）；sorted keys / hash / manifest / 每 2000 批 mapping+SHA。

边界：本模块不连 admin、不写任何 DB/RF；真库只读连接只能由调用方注入 services.commerce_metric_entry.readonly_factory()（f92 固定十对象）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

ACCEPTANCE_RULE = "m6-accept-v1"
CHUNK_SPEC = "m6-chunk-v1: content = header('review_key=<k>|order_id=<o>|review_score=<s>|sanitized_version=<v>') + '\\n' + sanitized_text; one review per chunk; doc_name = 'm6r_' + review_key"
DW_VIEW = "m4_v_review_evidence"
# f92 固定十对象（与 services/analysis_surface.ALLOWED_OBJECTS / registry20 一致）；validate_sql 默认 allowed_views 是另一集合，必须显式传入
F92_TEN = frozenset({"dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category", "dwd_fact_payment", "dwd_fact_review",
                           "m4_v_order_scope", "m4_v_review_evidence", "m4_v_review_evidence_v2", "dwd_rt_rc2_0b5eedc0ffee"})
DW_COLS = ("review_key", "review_id", "order_id", "review_score", "review_creation_date", "review_answer_timestamp",
           "index_ready", "text_ready", "index_version", "index_data_version")
PAGE_SIZE = 5000
BATCH_SIZE = 2000
MASK_TOKEN_RE = re.compile(r"\[(url|email|cpf|phone)\]")
DS02_FROZEN = {   # scope source_input_hashes（root 核准）
    "reviews_context.jsonl": "97765bc5ea24dc7abd960ae6109c006983e2a32cc24b7ae4a176732555cb7e50",
    "review_key_source_map.jsonl": "8b8095fbe1d7206a35ad6bd7f35242b0aeff94d649534e715cb7d67a2a84a85b",
    "validation_report.json": "9632ffedb3b9eab7af46f59901da52ae93fd5ca091bcbb233d763dc08b02d0ee",
}
RAW_CSV_REL = "big_data/olist_order_reviews_dataset.csv"
RAW_CSV_SHA256 = "012b61c7593e34f51fa614efdf802b9c7056ce6aae5307ddb93236e7cfc797d7"   # DS02 报告 == DV-02 父 manifest == 本地文件
DS02_DIR_REL = "data/processed/olist_reviews"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class CorpusRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]


# --------------------------------------------------------------------------------------
# live 只读依赖（显式 repo；importlib 装载，不改 live sys.path 以外的任何东西）
# --------------------------------------------------------------------------------------
def _live_path(repo: Path, rel: str) -> Path:
    p = (Path(repo) / rel).resolve(strict=False)
    root = Path(repo).resolve(strict=False)
    if root not in p.parents:
        raise CorpusRefused("path_invalid", rel)
    return p


def load_common(repo: Path):
    """m4_corpus_common（只读原件）via importlib；不执行任何 main。"""
    spec = importlib.util.spec_from_file_location("m6_live_m4_corpus_common", str(_live_path(repo, "scripts/data_collection/m4_corpus_common.py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def canonical_json(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def content_sha256(obj) -> str:
    return hashlib.sha256(canonical_json(obj)).hexdigest()


# --------------------------------------------------------------------------------------
# 输入装载（只读）
# --------------------------------------------------------------------------------------
def verify_ds02_inputs(repo: Path) -> dict:
    d = _live_path(repo, DS02_DIR_REL)
    out = {}
    for name, want in DS02_FROZEN.items():
        got = sha256_file(d / name)
        if got != want:
            raise CorpusRefused("ds02_input_drift", f"{name} sha={got[:16]}")
        out[name] = got
    raw = _live_path(repo, RAW_CSV_REL)
    got = sha256_file(raw)
    if got != RAW_CSV_SHA256:
        raise CorpusRefused("raw_source_drift", f"{RAW_CSV_REL} sha={got[:16]}")
    out[RAW_CSV_REL] = got
    return out


def iter_ds02(repo: Path):
    """逐行产出 DS02 最小记录（已脱敏 title/message；不输出 raw）。"""
    p = _live_path(repo, f"{DS02_DIR_REL}/reviews_context.jsonl")
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            t = rec.get("text") or {}
            fl = rec.get("flags") or {}
            yield {"review_key": rec["review_key"], "review_id": rec.get("review_id"), "order_id": rec.get("order_id"),
                   "review_score": rec.get("review_score"), "review_creation_date": rec.get("review_creation_date"),
                   "review_answer_timestamp": rec.get("review_answer_timestamp"),
                   "title": t.get("title"), "message": t.get("message"),
                   "flags": {"review_id_duplicated": bool(fl.get("review_id_duplicated")), "full_duplicate_row": bool(fl.get("full_duplicate_row")),
                             "review_id_conflict_group": bool(fl.get("review_id_conflict_group")), "order_matched": bool(fl.get("order_matched"))}}


def load_source_map(repo: Path) -> dict:
    p = _live_path(repo, f"{DS02_DIR_REL}/review_key_source_map.jsonl")
    out = {}
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            out[o["review_key"]] = int(o["source_ordinal"])
    return out


def load_raw_hashes(repo: Path, ordinals: set) -> dict:
    """原始 CSV 只在内存中按 source_ordinal 取 title/message 计算 SHA；raw 文本不出本函数、不写任何产物。"""
    import csv
    p = _live_path(repo, RAW_CSV_REL)
    out = {}
    with open(p, "r", encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        for i, row in enumerate(rd):
            if i in ordinals:
                out[i] = (sha256_text(row.get("review_comment_title") or ""), sha256_text(row.get("review_comment_message") or ""))
                if len(out) == len(ordinals):
                    break
    missing = sorted(ordinals - set(out))
    if missing:
        raise CorpusRefused("raw_ordinal_missing", f"{len(missing)} ordinals not found in raw csv")
    return out


# --------------------------------------------------------------------------------------
# 规则（纯函数）
# --------------------------------------------------------------------------------------
def classify_text(title, message, cc, ds02_rules) -> tuple[str, str]:
    """返回 (status, reason)。status ∈ ok / excluded。cc = m4_corpus_common（只读原件）；ds02_rules = cc.load_ds02_rules()。"""
    title, message = (title or ""), (message or "")
    if not title and not message:
        return "excluded", "empty_text"
    combined = "\n".join(t for t in (title, message) if t)
    if MASK_TOKEN_RE.sub("", combined).strip() == "":
        return "excluded", "placeholder_only"
    scan = cc.pii_scan(combined, ds02_rules)                    # DS02 规则残留检查（原件）
    if any(scan.get(f"residual_{k}", 0) for k in ("url", "email", "cpf", "phone")):
        return "excluded", "residual_pii"
    return "ok", ""


def dw_page_sql(db: str, after_key: str, limit: int = PAGE_SIZE) -> str:
    """固定受控 SELECT（keyset 分页，有界）；执行前必须过既有 sql_guard。"""
    if not re.fullmatch(r"commerce_dw_cand_g[0-9a-f]{12}", db or ""):
        raise CorpusRefused("db_invalid", str(db)[:40])
    if not isinstance(limit, int) or not 1 <= limit <= PAGE_SIZE:
        raise CorpusRefused("page_invalid", repr(limit))
    after = "" if after_key == "" else after_key
    if not re.fullmatch(r"|rk_[0-9a-f]{16}_[0-9]{6}", after):
        raise CorpusRefused("page_key_invalid", after[:40])
    return (f"SELECT {', '.join(DW_COLS)} FROM `{db}`.`{DW_VIEW}` "
            f"WHERE review_key > '{after}' ORDER BY review_key LIMIT {limit}")


def guard_f92(sql: str, db: str, validate_sql) -> object:
    """固定 SELECT 过既有守卫：显式 f92 十对象 + app_db=父库（不放宽默认集合，也不被默认集合误拒）。只允许 SELECT。"""
    from sql_guard import SqlGuardError
    try:
        return validate_sql(sql, allowed_views=F92_TEN, app_db=db)
    except SqlGuardError as e:
        raise CorpusRefused("guard_rejected", e.code) from None


def fetch_dw_rows(db: str, connection_factory, *, guard, limit: int = PAGE_SIZE, max_pages: int = 1000) -> dict:
    """既有只读工厂 + 既有守卫（显式 f92 十对象）→ {review_key: row}（keyset 分页直到短页）。零 admin。"""
    if not callable(connection_factory):
        raise CorpusRefused("connection_factory_required", "pass services.commerce_metric_entry.readonly_factory()")
    out, after, pages = {}, "", 0
    conn = connection_factory()
    try:
        cur = conn.cursor()
        while True:
            sql = dw_page_sql(db, after, limit)
            guard_f92(sql, db, guard)
            cur.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            pages += 1
            for r in rows:
                out[str(r["review_key"])] = r
            if len(rows) < limit:
                break
            after = str(rows[-1]["review_key"])
            if pages >= max_pages:
                raise CorpusRefused("pagination_cap", f">{max_pages} pages")
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return out


def _cmp_ts(a, b):
    return (None if a in (None, "") else str(a).strip()[:19]) == (None if b in (None, "") else str(b).strip()[:19])


def association_status(ds: dict, dw: dict | None) -> tuple[str, list]:
    if dw is None:
        return "not_in_dw", []
    bad = []
    for f in ("review_id", "order_id"):
        if str(ds.get(f) or "") != str(dw.get(f) or ""):
            bad.append(f)
    if ds.get("review_score") is not None and dw.get("review_score") is not None:
        if int(ds["review_score"]) != int(dw["review_score"]):
            bad.append("review_score")
    elif (ds.get("review_score") is None) != (dw.get("review_score") is None):
        bad.append("review_score")
    for f in ("review_creation_date", "review_answer_timestamp"):
        if not _cmp_ts(ds.get(f), dw.get(f)):
            bad.append(f)
    return ("association_mismatch" if bad else "associated"), bad


def evaluate(ds02_records: list, dw_rows: dict, raw_hashes: dict, ordinals: dict, cc, ds02_rules) -> dict:
    """A1–A3 全部规则；返回 accepted 记录 + 统计（守恒：raw == accepted + Σexcluded）。"""
    excl = Counter()
    # 1) 同 key 重复 / 冲突（review_key 是规范身份；同 key 载荷冲突 → 整体排除）
    by_key = {}
    for r in ds02_records:
        by_key.setdefault(r["review_key"], []).append(r)
    conflict_keys, dup_rows = set(), 0
    for k, rs in by_key.items():
        if len(rs) > 1:
            payloads = {canonical_json({x: r.get(x) for x in ("review_id", "order_id", "review_score", "title", "message")}) for r in rs}
            if len(payloads) > 1:
                conflict_keys.add(k)
            else:
                dup_rows += len(rs) - 1
    # 2) 文本规则 + DW514 关联
    cand = []
    for k in sorted(by_key):
        rs = sorted(by_key[k], key=lambda r: ordinals.get(r["review_key"], 0))
        r0 = rs[0]
        if k in conflict_keys:
            excl["same_key_conflict"] += len(rs); continue
        if len(rs) > 1:
            excl["same_key_duplicate"] += len(rs) - 1
        st, reason = classify_text(r0["title"], r0["message"], cc, ds02_rules)
        if st == "excluded":
            excl[reason] += 1; continue
        ast, bad = association_status(r0, dw_rows.get(k))
        if ast != "associated":
            excl[ast] += 1; continue
        san = cc.combine_sanitized(r0["title"], r0["message"])            # m4_corpus_common 原件（title→message，仅非空）
        rt, rm = raw_hashes.get(ordinals.get(k), (None, None))
        cand.append({"review_key": k, "source_ordinal": ordinals.get(k), "review_id": r0["review_id"], "order_id": r0["order_id"],
                     "review_score": r0["review_score"], "review_creation_date": r0["review_creation_date"], "review_answer_timestamp": r0["review_answer_timestamp"],
                     "sanitized_text": san, "sanitized_version": cc.SANITIZED_VERSION,
                     "hashes": {"raw_title_sha256": rt, "raw_message_sha256": rm,
                                "pt_title_sha256": sha256_text(r0["title"] or ""), "pt_message_sha256": sha256_text(r0["message"] or ""),
                                "sanitized_text_sha256": sha256_text(san)}})
    # 3) review_id 跨 key 共享（保留，标记）与 相同内容分组（保留，标记 content_duplicate_of）
    rid_groups = Counter(r["review_id"] for r in cand)
    shared_rid = {rid for rid, n in rid_groups.items() if n > 1}
    content_groups = {}
    for r in cand:
        content_groups.setdefault(r["hashes"]["sanitized_text_sha256"], []).append(r["review_key"])
    identical = {h: sorted(ks) for h, ks in content_groups.items() if len(ks) > 1}
    for r in cand:
        dw = dw_rows.get(r["review_key"]) or {}
        h = r["hashes"]["sanitized_text_sha256"]
        r["flags"] = {"review_id_shared": r["review_id"] in shared_rid,
                      "content_duplicate_of": (min(identical[h]) if h in identical else None),
                      "legacy_index_ready": int(dw.get("index_ready") or 0), "legacy_text_ready": int(dw.get("text_ready") or 0)}
    accepted = sorted(cand, key=lambda x: x["review_key"])
    n_raw = len(ds02_records)
    stats = {"raw_rows": n_raw, "accepted": len(accepted), "excluded": dict(sorted(excl.items())),
             "excluded_total": sum(excl.values()), "conservation_ok": n_raw == len(accepted) + sum(excl.values()),
             "review_id_shared_groups": len(shared_rid), "review_id_shared_rows": sum(1 for r in accepted if r["flags"]["review_id_shared"]),
             "identical_content_groups": len(identical), "identical_content_rows": sum(len(v) for v in identical.values()),
             "same_key_duplicate_rows_excluded": dup_rows, "same_key_conflict_keys": len(conflict_keys),
             "legacy_800_in_accepted": sum(1 for r in accepted if r["flags"]["legacy_text_ready"])}
    return {"accepted": accepted, "stats": stats, "identical_content_groups_map": dict(sorted(identical.items())[:20])}


def normalize_parent(dw_parent: dict) -> dict:
    """DW parent identity 规范化（registry20.parent_514 的 manifest_path/manifest_sha256 或 scope 的 parent_manifest_* 键名）→ 固定四键。"""
    g = lambda *ks: next((dw_parent[k] for k in ks if dw_parent.get(k)), None)  # noqa: E731
    out = {"db": g("db"), "data_version": g("data_version"), "manifest_path": g("manifest_path", "parent_manifest_path"), "manifest_sha256": g("manifest_sha256", "parent_manifest_sha256")}
    if not all(out.values()) or not HEX64.fullmatch(out["manifest_sha256"]):
        raise CorpusRefused("parent_invalid", "dw parent identity incomplete")
    return out


def corpus_identity(records: list, *, ds02_hashes: dict, dw_parent: dict, acceptance_rule: str, sanitized_version: str, stats: dict) -> dict:
    """内容寻址 identity（不含自身 hash/输出路径/墙钟/后生成 ID）。records 已按 review_key 排序。"""
    dw_parent = normalize_parent(dw_parent)
    recs = []
    for r in sorted(records, key=lambda x: x["review_key"]):
        recs.append({"review_key": r["review_key"], "order_id": r["order_id"], "source_ordinal": r["source_ordinal"], "review_id": r["review_id"],
                     "review_score": r["review_score"], "sanitized_text_sha256": r["hashes"]["sanitized_text_sha256"],
                     "raw_title_sha256": r["hashes"]["raw_title_sha256"], "raw_message_sha256": r["hashes"]["raw_message_sha256"],
                     "review_id_shared": r["flags"]["review_id_shared"], "content_duplicate_of": r["flags"]["content_duplicate_of"]})
    return {"acceptance_rule": acceptance_rule, "sanitized_version": sanitized_version, "chunk_spec": CHUNK_SPEC,
            "raw_source": {"csv_sha256": RAW_CSV_SHA256, "ds02": dict(sorted(ds02_hashes.items()))},
            "dw_parent": dict(sorted(dw_parent.items())), "counts": dict(sorted(stats.items())), "records": recs}


def chunk_entry(r: dict) -> dict:
    header = f"review_key={r['review_key']}|order_id={r['order_id']}|review_score={r['review_score']}|sanitized_version={r['sanitized_version']}"
    content = header + "\n" + r["sanitized_text"]
    return {"review_key": r["review_key"], "order_id": r["order_id"], "doc_name": "m6r_" + r["review_key"],
            "header": header, "header_sha256": sha256_text(header), "body_sha256": r["hashes"]["sanitized_text_sha256"],
            "content_sha256": sha256_text(content), "content_bytes": len(content.encode("utf-8")),
            "doc_id": None, "chunk_id": None, "dataset_id": None, "status": "pending"}   # 服务器分配 ID 留 None/pending（下一批公开 GET 回执）


def plan_batches(records: list, batch_size: int = BATCH_SIZE) -> list:
    """确定性每 batch_size 个 key 一批（sorted by review_key）；每批 entries + batch_sha256。"""
    if not 1 <= batch_size <= BATCH_SIZE:
        raise CorpusRefused("batch_size_invalid", repr(batch_size))
    rows = sorted(records, key=lambda x: x["review_key"])
    out = []
    for i in range(0, len(rows), batch_size):
        chunk = rows[i:i + batch_size]
        entries = [chunk_entry(r) for r in chunk]
        keys = [r["review_key"] for r in chunk]
        out.append({"batch_index": i // batch_size, "n_keys": len(keys), "key_first": keys[0], "key_last": keys[-1], "keys": keys, "entries": entries,
                    "batch_sha256": content_sha256(entries)})
    return out


# --------------------------------------------------------------------------------------
# 构建产物（仅写 out_dir/corpus）
# --------------------------------------------------------------------------------------
def write_corpus_artifacts(out_dir: Path, records: list, stats: dict, identity: dict, *, dw_parent: dict, batches: list) -> dict:
    out_dir = Path(out_dir) / "corpus"
    (out_dir / "batches").mkdir(parents=True, exist_ok=True)
    rows = sorted(records, key=lambda x: x["review_key"])
    keys = [r["review_key"] for r in rows]
    (out_dir / "accepted_keys.txt").write_bytes(("\n".join(keys) + ("\n" if keys else "")).encode("utf-8"))   # bytes: LF, deterministic across OS (no CRLF translation)
    with open(out_dir / "sanitized_reviews.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in ("review_key", "source_ordinal", "review_id", "order_id", "review_score", "review_creation_date",
                                                    "review_answer_timestamp", "sanitized_text", "sanitized_version", "hashes", "flags")},
                               ensure_ascii=False, sort_keys=True) + "\n")
    corpus_version = content_sha256(identity)
    manifest = {"record_type": "m6_review_corpus_manifest", "acceptance_rule": ACCEPTANCE_RULE, "corpus_version": corpus_version,
                "identity_sha256": corpus_version, "identity": identity, "n_accepted": len(rows),
                "accepted_keys_sha256": sha256_file(out_dir / "accepted_keys.txt"),
                "sanitized_reviews_sha256": sha256_file(out_dir / "sanitized_reviews.jsonl"),
                "dw_parent": dw_parent, "raw_source_data_version": RAW_CSV_SHA256, "legacy_note": "legacy 800 D6 identity (b1bc516f…) is NOT rewritten; see compatibility_chain in execution_report",
                "index_identity": "separate (m6_review_metadata_v2); dataset/doc/chunk IDs are pending (None) until public GET receipts",
                "batches": {"batch_size": BATCH_SIZE, "n_batches": len(batches), "index": "batches/batch_index.json"}}
    manifest["manifest_sha256"] = content_sha256(manifest)
    (out_dir / "corpus_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    (out_dir / "acceptance_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    index = []
    for b in batches:
        p = out_dir / "batches" / f"batch_{b['batch_index']:04d}.json"
        p.write_text(json.dumps(b, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        index.append({"batch_index": b["batch_index"], "n_keys": b["n_keys"], "key_first": b["key_first"], "key_last": b["key_last"],
                      "batch_sha256": b["batch_sha256"], "file_sha256": sha256_file(p)})
    (out_dir / "batches" / "batch_index.json").write_text(json.dumps({"corpus_version": corpus_version, "batch_size": BATCH_SIZE, "n_batches": len(index), "batches": index},
                                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    return {"corpus_version": corpus_version, "manifest_sha256": manifest["manifest_sha256"], "n_accepted": len(rows),
            "accepted_keys_sha256": manifest["accepted_keys_sha256"], "n_batches": len(batches), "out_dir": str(out_dir)}


def build_corpus(repo: Path, out_dir: Path, *, connection_factory, guard, dw_parent: dict, batch_size: int = BATCH_SIZE) -> dict:
    """真实离线全量构建：DS02（hash 校验）→ DW514 关联（只读工厂 + 守卫）→ 规则 → 产物。无 admin、无写库。"""
    repo = Path(repo)
    ds02_hashes = verify_ds02_inputs(repo)
    cc = load_common(repo)
    rules = cc.load_ds02_rules()
    records = list(iter_ds02(repo))
    ordinals = load_source_map(repo)
    if set(ordinals) != {r["review_key"] for r in records}:
        raise CorpusRefused("source_map_mismatch", "DS02 keys != source_map keys")
    dw_parent = normalize_parent(dw_parent)
    db = dw_parent["db"]
    dw_rows = fetch_dw_rows(db, connection_factory, guard=guard)
    raw_hashes = load_raw_hashes(repo, {ordinals[r["review_key"]] for r in records})
    ev = evaluate(records, dw_rows, raw_hashes, ordinals, cc, rules)
    if not ev["stats"]["conservation_ok"]:
        raise CorpusRefused("conservation_violation", json.dumps(ev["stats"])[:200])
    identity = corpus_identity(ev["accepted"], ds02_hashes=ds02_hashes, dw_parent=dw_parent, acceptance_rule=ACCEPTANCE_RULE,
                               sanitized_version=cc.SANITIZED_VERSION, stats=ev["stats"])
    batches = plan_batches(ev["accepted"], batch_size)
    return {"records": ev["accepted"], "stats": ev["stats"], "identity": identity, "batches": batches,
            "dw_rows_seen": len(dw_rows), "ds02_hashes": ds02_hashes, "sanitized_version": cc.SANITIZED_VERSION,
            "artifacts": write_corpus_artifacts(out_dir, ev["accepted"], ev["stats"], identity, dw_parent=dw_parent, batches=batches)}


def independent_rebuild(repo: Path, corpus_dir: Path, *, dw_rows: dict) -> dict:
    """独立重建（集合式、不同代码路径）：只从 DS02 + DW 行 + 规则重算 accepted key 集合与哈希，与产物比对。"""
    repo = Path(repo); corpus_dir = Path(corpus_dir)
    cc = load_common(repo); rules = cc.load_ds02_rules()
    keys, ordinals = set(), load_source_map(repo)
    n_raw = 0
    for r in iter_ds02(repo):
        n_raw += 1
        st, _ = classify_text(r["title"], r["message"], cc, rules)
        if st != "ok":
            continue
        ast, _ = association_status(r, dw_rows.get(r["review_key"]))
        if ast == "associated":
            keys.add(r["review_key"])
    got = sorted(keys)
    want = (corpus_dir / "accepted_keys.txt").read_text(encoding="utf-8").split()
    man = json.loads((corpus_dir / "corpus_manifest.json").read_text(encoding="utf-8"))
    keys_sha = hashlib.sha256(("\n".join(got) + ("\n" if got else "")).encode("utf-8")).hexdigest()
    return {"n_raw": n_raw, "rebuild_accepted": len(got), "artifact_accepted": len(want), "sets_equal": got == want,
            "rebuild_keys_sha256": keys_sha, "artifact_keys_sha256": man["accepted_keys_sha256"], "keys_sha_equal": keys_sha == man["accepted_keys_sha256"],
            "manifest_corpus_version": man["corpus_version"]}


__all__ = ["ACCEPTANCE_RULE", "CHUNK_SPEC", "DS02_FROZEN", "RAW_CSV_SHA256", "BATCH_SIZE", "PAGE_SIZE", "DW_VIEW", "DW_COLS", "CorpusRefused",
           "F92_TEN", "guard_f92", "verify_ds02_inputs", "iter_ds02", "load_source_map", "load_raw_hashes", "classify_text", "dw_page_sql", "fetch_dw_rows", "association_status",
           "normalize_parent", "evaluate", "corpus_identity", "chunk_entry", "plan_batches", "write_corpus_artifacts", "build_corpus", "independent_rebuild",
           "load_common", "sha256_file", "sha256_text", "canonical_json", "content_sha256"]
