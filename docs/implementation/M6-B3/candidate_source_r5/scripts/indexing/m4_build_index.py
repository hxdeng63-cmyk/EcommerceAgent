# -*- coding: utf-8 -*-
"""M4-04 业务索引构建（04 所有权；route A：一评一 document / 一 logical chunk）。

子命令：
  --freeze   冻结 index identity（NB01 消费已批语料 → identity → manifests/index__<ver8>.json）
  --build    全流程：NB01 语料 → dataset（独立命名空间）→ 800 doc 上传/解析 → 每文档恰 1 logical
             chunk（幂等 reconcile）→ binding manifest（后生成真实 ID）→ index_map 受控快照装载
             （gate closed→备份→switching→DELETE+INSERT→审计）→ index pointer/gate/journal 发布
             → 装载后校验
  --check    只读后验：index 状态/映射/RAGFlow 计数/幂等断言（不改动）

边界：
- 不复用/不扩充 M4-01 probe dataset（保持 2doc/3chunk）；不触碰旧电商 KB/助手。
- document_ids 空列表绝不下发（服务端会解释为全库范围）；本脚本无检索请求。
- dataset/doc/chunk 真实 ID 只进 binding manifest（后生成绑定），不进 index identity。
- 凭据只从既有 env 内存读取；SDK/HTTP 白名单摘要；错误脱敏。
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
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path



# M6-B3 candidate: paths are derived ONLY from the explicit --repo at call time; no import-time live path
REPO = None  # set by main() from --repo
RELEASE_DIR = REPORT_DIR = None
DATASET_NAME = "kb514_reviews_m6v2"  # planned NEW namespace (never the live m4_review_corpus_v1)
UPLOAD_BATCH = 40
PARSE_BATCH = 100
PARSE_WAIT_CAP_S = 2700
POLL_INTERVAL_S = 5
DB_CHUNK = 100
DOC_NAME_PREFIX = "m4r_"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731

_json = __import__("json")

class CorpusRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]

_json = __import__("json")

class CorpusRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]

PROBE_DS_NAME_PREFIX = "m4_01_capability_probe"  # 只读保护断言用


def _rf_parts():
    """M6-B3 candidate (A12): the live copy read RAGFLOW_API_KEY/URL from rawflow/.env or .env directly. The candidate NEVER reads .env.
    A bounded client (later, under an exact root grant) is obtained ONLY via the existing client internals
    (services/review_retrieval._rf_client → m4_ragflow_transport.make_bounded_ragflow) and injected as rf=...; never built here."""
    raise CorpusRefused("RF_CLIENT_REFUSED", "candidate never reads .env; inject a bounded client after an exact root grant")


def _freeze(corpus: dict) -> tuple[dict, str, str, str]:
    """冻结 index identity 并归档；返回 (identity, index_version, archive_path, archive_sha)。"""
    identity = ri.build_index_identity(
        corpus_version=corpus["corpus_version"],
        corpus_manifest_sha256=corpus["manifest_sha256"],
        d6_data_version=corpus["manifest_identity"]["d6"]["data_version"],
        d6_physical_db=corpus["manifest_identity"]["d6"]["physical_db"],
        expected_doc_count=corpus["n"])
    index_version = ri.index_version_of(identity)
    name = f"index__{index_version[:8]}.json"
    arch_dir = RELEASE_DIR / "manifests"
    arch_dir.mkdir(parents=True, exist_ok=True)
    arch_p = arch_dir / name
    envelope = {"generated_at": NOW(), "generator": "scripts/indexing/m4_build_index.py",
                 "identity_note": "identity 不含 run_id/时间/输出路径/pointer/后生成 ID"}
    body = {"index_version": index_version, "corpus_version": corpus["corpus_version"],
             "identity": identity, "envelope": envelope}
    new_text = json.dumps(body, ensure_ascii=False, indent=1)
    if arch_p.exists():
        old = arch_p.read_text(encoding="utf-8")
        old_obj = json.loads(old)
        if old_obj.get("identity") != identity:
            raise CorpusRefused("INDEX_IDENTITY_FROZEN_CONFLICT",
                                 f"已有冻结 identity 与当前不一致: {name}")
    else:
        arch_p.write_text(new_text, encoding="utf-8")
    archive_sha = hashlib.sha256(arch_p.read_bytes()).hexdigest()
    return identity, index_version, str(arch_p), archive_sha


def _ensure_dataset(rf, key: str, base: str) -> tuple[str, dict]:
    """独立命名空间 dataset（存在且 embedding 一致则复用；否则以 01 已验证最小 payload 直建）。"""
    datasets = rf.list_datasets(page=1, page_size=100)
    existing = [d for d in datasets if d.name == DATASET_NAME]
    out = {"action": None, "embedding_model_required": ri.EMBEDDING_MODEL}
    if existing:
        ds = existing[0]
        emb = getattr(ds, "embedding_model", None)
        if emb and emb != ri.EMBEDDING_MODEL:
            raise CorpusRefused("DATASET_EMBEDDING_MISMATCH", f"existing={emb}")
        out["action"] = "reused"
        out.update({"id": ds.id, "name": ds.name})
        return ds.id, out
    import requests as rq
    payload = {"name": DATASET_NAME, "parse_type": 1, "parser_id": "naive",
                "permission": "me", "embedding_model": ri.EMBEDDING_MODEL}
    with rq.Session() as s:
        s.trust_env = False
        resp = s.post(base + "/api/v1/datasets", json=payload,
                       headers={"Authorization": f"Bearer {key}"}, timeout=30)
        body = resp.json()
        out["create_http"] = {"status": resp.status_code, "code": body.get("code"),
                               "payload_keys": sorted(payload.keys())}
        if body.get("code") != 0:
            raise CorpusRefused("DATASET_CREATE_FAILED",
                                 f"code={body.get('code')} msg={str(body.get('message'))[:120]}")
    ds = [d for d in rf.list_datasets(page=1, page_size=100) if d.name == DATASET_NAME][0]
    out["action"] = "created"
    out.update({"id": ds.id, "name": ds.name,
                 "embedding_model": getattr(ds, "embedding_model", None)})
    return ds.id, out


def _doc_name(review_key: str) -> str:
    if not re.match(r"^rk_[0-9a-f]{16}_[0-9]{6}$", review_key):
        raise CorpusRefused("BAD_REVIEW_KEY", review_key)
    return f"{DOC_NAME_PREFIX}{review_key}.md"


def _doc_blob(entry: dict) -> bytes:
    """上传 wrapper：不含 chunk 头行（解析产物以 '<!--' 开头，便于幂等清理）。"""
    return (f"<!-- m4-04 business index doc; review_key={entry['rk']} -->\n"
            f"{entry['text']}\n").encode("utf-8")


def _list_all_docs(ds, page_size: int = 100, cap: int = 1200) -> list:
    docs, page = [], 1
    while len(docs) < cap:
        batch = ds.list_documents(page=page, page_size=page_size)
        if not batch:
            break
        docs.extend(batch)
        if len(batch) < page_size:
            break
        page += 1
    return docs


def _build_chunks(corpus: dict, rf, ds, ds_id: str, steps: list) -> dict:
    """上传/解析/幂等 reconcile：每文档恰 1 个 logical chunk。返回 key→{doc_id, chunk_id}。"""
    records = corpus["records"]
    by_name: dict[str, dict] = {}
    for rk, rec in records.items():
        # 正文取 NB01 逐行校验过的 DB 行（sha == manifest），identity 记录本身不含正文
        row = corpus["rows"][rk]
        by_name[_doc_name(rk)] = {"rk": rk, "rec": rec,
                                   "text": row["sanitized_text"]}

    existing = {d.name: d for d in _list_all_docs(ds)}
    need_upload = [n for n in by_name if n not in existing]
    steps.append({"step": "docs_existing", "count": len(existing),
                   "to_upload": len(need_upload)})
    for i in range(0, len(need_upload), UPLOAD_BATCH):
        batch = need_upload[i:i + UPLOAD_BATCH]
        payload = [{"display_name": n, "blob": _doc_blob(by_name[n])} for n in batch]
        ds.upload_documents(payload)
    ds_list = [d for d in rf.list_datasets(id=ds_id)]
    docs = {d.name: d for d in _list_all_docs(ds)}
    if len(docs) < len(by_name):
        raise CorpusRefused("DOC_COUNT_SHORT", f"have={len(docs)} want={len(by_name)}")

    # 解析（未完成者）
    def _run_state(d):
        run = getattr(d, "run", None)
        prog = float(getattr(d, "progress", 0) or 0)
        done = (isinstance(run, str) and run.upper() == "DONE") or prog >= 1.0
        failed = (isinstance(run, str) and run.upper() in ("FAIL", "CANCEL"))
        return done, failed

    def _run_raw(d):
        return (getattr(d, "run", None) or "").upper()

    todo = [d for n, d in docs.items() if n in by_name
             and not _run_state(d)[0] and _run_raw(d) not in ("RUNNING",)]
    already_running = sum(1 for n, d in docs.items() if n in by_name
                           and _run_raw(d) == "RUNNING")
    if todo or already_running:
        triggered = skipped_running = 0
        for d in todo:
            try:
                ds.async_parse_documents([d.id])
                triggered += 1
            except Exception as e:  # noqa: BLE001
                if "RUNNING" in str(e).upper():
                    skipped_running += 1  # 已有 ingestion task 运行中 → 等终态，不重复触发
                else:
                    raise
        steps.append({"step": "parse_started", "triggered": triggered,
                       "skipped_already_running": skipped_running,
                       "running_at_scan": already_running})
        t0 = time.monotonic()
        while time.monotonic() - t0 < PARSE_WAIT_CAP_S:
            docs = {d.name: d for d in _list_all_docs(ds)}
            pending = [d for n, d in docs.items() if n in by_name and not _run_state(d)[0]]
            failed = [n for n, d in docs.items()
                      if n in by_name and _run_state(d)[1]]
            if failed:
                raise CorpusRefused("PARSE_FAILED", f"{len(failed)} docs, e.g. {failed[0]}")
            if not pending:
                break
            time.sleep(POLL_INTERVAL_S)
        docs = {d.name: d for d in _list_all_docs(ds)}
        pending = [n for n, d in docs.items() if n in by_name and not _run_state(d)[0]]
        if pending:
            raise CorpusRefused("PARSE_TIMEOUT", f"{len(pending)} docs still pending")

    # 幂等 reconcile：parser 残留清理 + 恰 1 个 logical chunk
    mapping: dict[str, dict] = {}
    stray_deleted = added = kept = 0
    for n, info in by_name.items():
        d = docs.get(n)
        if d is None:
            raise CorpusRefused("DOC_MISSING", n)
        rk = info["rk"]
        rec = info["rec"]
        rec_full = {"review_key": rk, "order_id": rec["order_id"],
                     "review_score": rec["review_score"],
                     "text": {"sanitized_text": info["text"]}}
        want_content = ri.build_chunk_content(rec_full)
        want_sha = cc.sha256_text(info["text"])
        chunks = d.list_chunks(page=1, page_size=50)
        good = []
        stray = []
        for ch in chunks:
            try:
                prk, poid, pscore, pbody = ri.parse_chunk_content(ch.content or "")
                ok = (prk == rk and poid == rec["order_id"]
                      and int(pscore) == int(rec["review_score"])
                      and hashlib.sha256(pbody.encode("utf-8")).hexdigest() == want_sha)
            except CorpusRefused:
                ok = False
            (good if ok else stray).append(ch)
        for ch in stray:
            d.delete_chunks(ids=[ch.id])
            stray_deleted += 1
        if not good:
            def _readback_after_unknown():
                """提交态未知的有界回读：同原四重判据分拣 good/stray（不发送任何变更）。"""
                rg, rs = [], []
                for ch in d.list_chunks(page=1, page_size=50):
                    try:
                        prk, poid, pscore, pbody = ri.parse_chunk_content(ch.content or "")
                        ok = (prk == rk and poid == rec["order_id"]
                              and int(pscore) == int(rec["review_score"])
                              and hashlib.sha256(pbody.encode("utf-8")).hexdigest() == want_sha)
                    except CorpusRefused:
                        ok = False
                    (rg if ok else rs).append(ch)
                return rg, rs

            c = None
            last_err = None
            for attempt, delay in ((1, 0), (2, 2), (3, 5)):  # 明确失败的有界重试（≤30s）
                if delay:
                    time.sleep(delay)
                try:
                    c = d.add_chunk(content=want_content,
                                     important_keywords=["m4", rk])
                    last_err = None
                    break
                except TransportUnknownOutcome:
                    # 提交态未知：禁止盲重发。有界回读 + 原四重判据判定。
                    rg, rs = _readback_after_unknown()
                    if len(rg) == 1 and not rs:
                        c = rg[0]  # 恰一已提交 good 且无 stray/重复 → 复用真实 ID，不再 POST
                        last_err = None
                        break
                    raise CorpusRefused(
                        "CHUNK_ADD_UNKNOWN_OUTCOME",
                        f"{n}: 提交态未知且回读 good={len(rg)} stray={len(rs)}"
                        "——fail-closed，不盲重发（gate 保持关闭）")
                except Exception as e:  # noqa: BLE001
                    last_err = f"{type(e).__name__}: {str(e)[:120]}"
            if c is None:
                raise CorpusRefused("CHUNK_ADD_FAILED", f"{n}: {last_err}")
            added += 1
            mapping[rk] = {"doc_id": d.id, "chunk_id": c.id}
        else:
            if len(good) > 1:
                for extra in good[1:]:
                    d.delete_chunks(ids=[extra.id])
                    stray_deleted += 1
            kept += 1
            mapping[rk] = {"doc_id": d.id, "chunk_id": good[0].id}
        # 每文档终态恰 1 chunk
        final = d.list_chunks(page=1, page_size=10)
        if len(final) != 1 or ri.chunk_body_sha256(final[0].content or "") != want_sha:
            raise CorpusRefused("CHUNK_RECONCILE_FAILED", f"{n} chunks={len(final)}")
    steps.append({"step": "chunks_reconciled", "kept": kept, "added": added,
                   "stray_deleted": stray_deleted, "docs": len(mapping)})
    return mapping


def _LIVE_REFERENCE_load_index_map_DELETE_REPLACES_LEGACY_MAP():  # pragma: no cover — live 原件副本（备份→DELETE+INSERT commerce_dw.m4_review_index_map）；候选永不调用
    """index_map 受控快照装载（gate closed→备份→switching→DELETE+INSERT→审计）。"""
    import d06_load_doris
    import mysql.connector
    cfg = d06_load_doris.cfg_read()
    conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
                                    user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                    connection_timeout=20, read_timeout=120, charset="utf8mb4")
    cur = conn.cursor()
    try:
        # 写前备份（完整带版本/checksum）
        backup_dir.mkdir(parents=True, exist_ok=True)
        cur.execute("SELECT review_key, order_id, doc_id, chunk_id, dataset_id, "
                     "index_version, data_version, updated_at "
                     "FROM `commerce_dw`.`m4_review_index_map`")
        rows = cur.fetchall()
        desc = [d[0] for d in cur.description]
        rows_json = json.dumps([dict(zip(desc, [str(x) for x in r])) for r in rows],
                                ensure_ascii=False, default=str)
        bp = backup_dir / "m4_review_index_map.json"
        bp.write_text(rows_json, encoding="utf-8")
        (backup_dir / "backup_manifest.json").write_text(json.dumps({
            "record_type": "M4-04 index_map 写前全量快照", "at": NOW(),
            "release_seq": release_seq, "row_count": len(rows),
            "sha256": hashlib.sha256(rows_json.encode("utf-8")).hexdigest()},
            ensure_ascii=False, indent=1), encoding="utf-8")
        steps.append({"step": "index_map_backup", "rows": len(rows)})

        m4_release.journal_write("switching", kind="index", release_dir=RELEASE_DIR,
                                  extra={"release_seq": release_seq,
                                          "index_version": index_version})
        cur.execute("DELETE FROM `commerce_dw`.`m4_review_index_map` WHERE review_key IS NOT NULL")
        deleted = int(cur.rowcount)
        conn.commit()
        inserted = 0
        keys = sorted(mapping)
        for i in range(0, len(keys), DB_CHUNK):
            chunk_keys = keys[i:i + DB_CHUNK]
            args = []
            for rk in chunk_keys:
                m = mapping[rk]
                args += [rk, corpus["records"][rk]["order_id"], m["doc_id"], m["chunk_id"],
                          ds_id, index_version, corpus["corpus_version"]]
            cur.execute("INSERT INTO `commerce_dw`.`m4_review_index_map` "
                        "(review_key, order_id, doc_id, chunk_id, dataset_id, index_version, "
                        "data_version, updated_at) VALUES "
                        + ", ".join("(%s, %s, %s, %s, %s, %s, %s, NOW())"
                                     for _ in chunk_keys), args)
            conn.commit()
            inserted += len(chunk_keys)
        steps.append({"step": "index_map_replace", "deleted": deleted, "inserted": inserted})

        # operator 审计
        def q(sql):
            cur.execute(sql)
            return cur.fetchall()
        total = int(q("SELECT COUNT(*) FROM `commerce_dw`.`m4_review_index_map`")[0][0])
        dup = q("SELECT review_key, COUNT(*) c FROM `commerce_dw`.`m4_review_index_map` "
                "GROUP BY review_key HAVING c > 1 LIMIT 5")
        iv_cnt = int(q("SELECT COUNT(DISTINCT index_version) FROM "
                        "`commerce_dw`.`m4_review_index_map`")[0][0])
        dv_cnt = int(q("SELECT COUNT(DISTINCT data_version) FROM "
                        "`commerce_dw`.`m4_review_index_map`")[0][0])
        nulls = int(q("SELECT COUNT(*) FROM `commerce_dw`.`m4_review_index_map` WHERE "
                       "doc_id IS NULL OR chunk_id IS NULL OR dataset_id IS NULL")[0][0])
        audit = {"rows": total, "expected": len(mapping), "dup_rows": [list(x) for x in dup],
                  "distinct_index_version": iv_cnt, "distinct_data_version": dv_cnt,
                  "null_id_rows": nulls}
        audit_ok = (total == len(mapping) and not dup and iv_cnt == 1 and dv_cnt == 1
                     and nulls == 0)
        steps.append({"step": "index_map_audit", "audit": audit, "ok": audit_ok})
        if not audit_ok:
            raise CorpusRefused("INDEX_MAP_AUDIT_FAILED", json.dumps(audit)[:200])
    finally:
        conn.close()



def _load_index_map(corpus, index_version, mapping, ds_id, steps, release_seq, backup_dir, *, metadata=None, grant=None, writer_factory=None, validate_sql=None):
    """M6-B3 candidate (A6): NO backup→DELETE+INSERT of the legacy commerce_dw.m4_review_index_map.
    Index mapping goes to the NEW version-keyed table commerce_kb514_reviews_m6v1.m6_review_index_map_v2 (metadata plan), only under an exact root grant,
    batch-wise, with failed batches never published. Without grant/factories → refusal with zero connections."""
    if metadata is None or grant is None:
        raise CorpusRefused("GRANT_REQUIRED", "index-map load requires exact root grant + m6_review_metadata_v2; candidate defaults to dry-run")
    raise CorpusRefused("INDEX_MAP_APPLY_NOT_IMPLEMENTED_IN_PREPARATION", "planned in m6_review_metadata_v2.plan_index_actions; applied only in the later execution phase")

def cmd_build() -> int:
    steps: list[dict] = []
    result = {"record_type": "M4-04 业务索引构建实录（operator；凭据零记录）", "at": NOW(),
               "steps": steps, "outcome": None}

    def fail(code, detail, ec):
        steps.append({"step": "FAILED", "code": code, "detail": str(detail)[:200]})
        m4_release.journal_write("failed", kind="index", release_dir=RELEASE_DIR,
                                  extra={"error": code})
        result["outcome"] = {"status": "failed", "code": code, "detail": str(detail)[:200],
                              "gate_left_closed": True}
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        p = REPORT_DIR / "m4_index_build.json"
        p.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps({"build": "FAILED", "code": code, "detail": str(detail)[:160]}, ensure_ascii=False))
        return ec

    try:
        corpus = ri.load_verified_corpus()
    except CorpusRefused as e:
        return fail("NB01_CORPUS_REFUSED", f"{e.code}: {e.detail}", 5)
    steps.append({"step": "nb01_corpus_verified", "n": corpus["n"],
                   "corpus_version": corpus["corpus_version"]})

    try:
        identity, index_version, arch_p, archive_sha = _freeze(corpus)
    except CorpusRefused as e:
        return fail("FREEZE_REFUSED", f"{e.code}: {e.detail}", 5)
    steps.append({"step": "index_identity_frozen", "index_version": index_version,
                   "archive": arch_p, "sha256": archive_sha})

    seq = m4_release.read_pointer_seq("index", RELEASE_DIR) + 1
    m4_release.enforce_seq_monotonic(seq, RELEASE_DIR, "index")
    m4_release.gate_write("closed", reason="m4-04 index build in progress", kind="index",
                           release_dir=RELEASE_DIR)
    steps.append({"step": "index_gate_closed", "next_seq": seq})

    try:
        rf, key, base = _rf_parts()
        ds_id, ds_info = _ensure_dataset(rf, key, base)
        steps.append({"step": "dataset", **ds_info})
        from ragflow_sdk.modules.dataset import DataSet
        ds = DataSet(rf, {"id": ds_id})
        mapping = _build_chunks(corpus, rf, ds, ds_id, steps)
    except CorpusRefused as e:
        return fail("RAGFLOW_BUILD_REFUSED", f"{e.code}: {e.detail}", 6)
    except Exception as e:  # noqa: BLE001
        import m4_llm_client as llmc
        return fail("RAGFLOW_BUILD_EXCEPTION", llmc.mask_secrets(f"{type(e).__name__}: {e}")[:200], 7)

    # binding manifest（后生成真实 ID 绑定；不回流 identity）
    binding = {"record_type": "M4-04 index binding manifest（建库输出绑定）",
                "corpus_version": corpus["corpus_version"], "index_version": index_version,
                "ragflow_dataset_id": ds_id,
                "doc_count": len(mapping), "chunk_count": len(mapping),
                "doc_id_map_sha256": cc.content_sha256(
                    {k: mapping[k] for k in sorted(mapping)}),
                "bound_at": NOW(),
                "note": "dataset/doc/chunk ID 为上传后输出；identity 冻结在建库前，二者无循环"}
    bind_dir = RELEASE_DIR / "binding"
    bind_dir.mkdir(parents=True, exist_ok=True)
    bind_p = bind_dir / f"index__{index_version[:8]}.binding.json"
    bind_p.write_text(json.dumps(binding, ensure_ascii=False, indent=1), encoding="utf-8")
    binding_sha = hashlib.sha256(bind_p.read_bytes()).hexdigest()
    steps.append({"step": "binding_manifest", "path": str(bind_p), "sha256": binding_sha})

    # index_map 装载（受控快照）
    backup_dir = RELEASE_DIR / "backups" / f"index-{seq:08d}"
    try:
        _load_index_map(corpus, index_version, mapping, ds_id, steps, seq, backup_dir)
    except CorpusRefused as e:
        return fail("INDEX_MAP_REFUSED", f"{e.code}: {e.detail}", 8)
    except Exception as e:  # noqa: BLE001
        return fail("INDEX_MAP_EXCEPTION", f"{type(e).__name__}", 9)

    # RAGFlow 侧计数互核
    ds_final = [d for d in rf.list_datasets(id=ds_id)][0]
    counts = {"document_count": int(getattr(ds_final, "document_count", 0)),
               "chunk_count": int(getattr(ds_final, "chunk_count", 0))}
    if counts != {"document_count": corpus["n"], "chunk_count": corpus["n"]}:
        return fail("RAGFLOW_COUNT_MISMATCH", json.dumps(counts), 10)
    steps.append({"step": "ragflow_counts", **counts})

    expected_counts = {"index_map_rows": len(mapping), "document_count": counts["document_count"],
                        "dataset_chunk_count": counts["chunk_count"]}
    m4_release.pointer_write(release_seq=seq, kind="index", corpus_version=corpus["corpus_version"],
                              index_version=index_version, d6_data_version=corpus["manifest_identity"]["d6"]["data_version"],
                              d6_physical_db=corpus["manifest_identity"]["d6"]["physical_db"],
                              manifest_sha256=archive_sha, expected_counts=expected_counts,
                              released_at=NOW(), binding_sha256=binding_sha,
                              release_dir=RELEASE_DIR)
    steps.append({"step": "index_pointer_written", "release_seq": seq})
    st = m4_release.read_release_state("index", RELEASE_DIR)
    if st["pointer"]["release_seq"] != seq or st["pointer"]["corpus_version"] != corpus["corpus_version"]:
        return fail("JOURNAL_CLOSING_MISMATCH", "index pointer 与本批不一致", 11)
    steps.append({"step": "journal_closing_verified"})
    m4_release.gate_write("open", reason="m4-04 index released", kind="index",
                           release_dir=RELEASE_DIR, bound_release_seq=seq,
                           bound_manifest_sha256=archive_sha,
                           bound_corpus_version=corpus["corpus_version"],
                           d6_data_version=corpus["manifest_identity"]["d6"]["data_version"])
    steps.append({"step": "index_gate_open_bound"})
    m4_release.journal_write("released", kind="index", release_dir=RELEASE_DIR,
                              extra={"release_seq": seq, "index_version": index_version,
                                      "binding_sha256": binding_sha})
    result["outcome"] = {"status": "released", "release_seq": seq,
                          "index_version": index_version,
                          "corpus_version": corpus["corpus_version"],
                          "dataset_id": ds_id, "expected_counts": expected_counts}

    # 装载后校验：映射激活 + 逐键版本绑定
    mp = ri.load_index_mapping()
    if not mp.get("active") or len(mp["mapping"]) != len(mapping) \
            or mp["index_version"] != index_version:
        return fail("POST_MAPPING_CHECK_FAILED",
                     f"active={mp.get('active')} keys={len(mp.get('mapping', {}))}", 12)
    steps.append({"step": "post_mapping_verified", "keys": len(mp["mapping"])})

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_index_build.json"
    p.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"build": "ok", "release_seq": seq, "index_version": index_version,
                       "dataset_id": ds_id, "docs": len(mapping),
                       "audit_sha256": hashlib.sha256(p.read_bytes()).hexdigest()},
                      ensure_ascii=False))
    return 0


def cmd_freeze() -> int:
    corpus = ri.load_verified_corpus()
    identity, index_version, arch_p, archive_sha = _freeze(corpus)
    print(json.dumps({"freeze": "ok", "index_version": index_version, "archive": arch_p,
                       "sha256": archive_sha, "n": corpus["n"]}, ensure_ascii=False))
    return 0


def cmd_check() -> int:
    """只读后验：index/映射/RAGFlow 计数 + probe KB 未被触碰断言。"""
    out = {"record_type": "M4-04 索引只读后验", "at": NOW()}
    mp = ri.load_index_mapping()
    out["mapping_active"] = bool(mp.get("active"))
    out["index_version"] = mp.get("index_version")
    out["mapping_keys"] = len(mp.get("mapping") or {})
    ok = bool(mp.get("active")) and len(mp.get("mapping") or {}) == 800
    try:
        rf, _, _ = _rf_parts()
        datasets = {d.name: d for d in rf.list_datasets(page=1, page_size=100)}
        biz = datasets.get(DATASET_NAME)
        out["business_dataset"] = ({"id": biz.id, "document_count": int(getattr(biz, "document_count", 0)),
                                     "chunk_count": int(getattr(biz, "chunk_count", 0))} if biz else None)
        probe = [d for n, d in datasets.items() if n.startswith(PROBE_DS_NAME_PREFIX)]
        out["probe_dataset_untouched"] = [{"name": d.name,
                                            "document_count": int(getattr(d, "document_count", 0)),
                                            "chunk_count": int(getattr(d, "chunk_count", 0))}
                                           for d in probe]
        ok &= bool(biz) and int(getattr(biz, "document_count", 0)) == 800 \
            and int(getattr(biz, "chunk_count", 0)) == 800
        ok &= any(p["document_count"] == 2 and p["chunk_count"] == 3
                   for p in out["probe_dataset_untouched"])
    except Exception as e:  # noqa: BLE001
        import m4_llm_client as llmc
        out["ragflow_check_error"] = llmc.mask_secrets(f"{type(e).__name__}: {e}")[:200]
        ok = False
    out["all_ok"] = bool(ok)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_index_check.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"check": "ok" if ok else "MISMATCH", "path": str(p),
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}, ensure_ascii=False))
    return 0 if ok else 4


def _LIVE_REFERENCE_main():  # pragma: no cover — live 原件入口副本（依赖 _rf_parts/admin 路径，已为拒绝桩）；候选入口为下方 main()
    """M6-B3 candidate entry（A12）：默认 dry-run：只读候选 corpus 并写 index 动作计划；零 RF/DB 连接。
    --build/--freeze/--check 需 --grant（精确 root grant）；缺省 → REFUSED(grant_required)。live 的 cmd_build/cmd_freeze/cmd_check
    作为参考副本保留，候选入口不经它们做任何连接（它们依赖的 _rf_parts/_admin 路径已为拒绝桩）。"""
    import argparse
    ap = argparse.ArgumentParser(prog="m4_build_index (M6-B3 candidate)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--freeze", action="store_true"); g.add_argument("--build", action="store_true")
    g.add_argument("--check", action="store_true"); g.add_argument("--plan", action="store_true")
    ap.add_argument("--repo", required=True); ap.add_argument("--corpus-dir", required=True); ap.add_argument("--out-dir", required=True)
    ap.add_argument("--grant", default=None)
    a = ap.parse_args()
    out_dir = _P(a.out_dir).resolve(strict=False)
    for part in out_dir.parts:
        if part in ("output", "unified") or "M6-B1" in part or "M6-B2" in part:
            print(_json.dumps({"index": "REFUSED", "code": "OUT_DIR_FORBIDDEN"}, ensure_ascii=False)); return 2
    corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
    meta = _load_module("m6_review_metadata_v2", _CAND_SERVICES / "m6_review_metadata_v2.py")
    man = _json.loads((_P(a.corpus_dir) / "corpus_manifest.json").read_text(encoding="utf-8"))
    batches = [_json.loads(p.read_text(encoding="utf-8")) for p in sorted((_P(a.corpus_dir) / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
    ident, index_version = meta.index_identity(corpus_version=man["corpus_version"], corpus_manifest_sha256=man["manifest_sha256"], dw_parent=man["dw_parent"], chunk_spec=corpus.CHUNK_SPEC)
    actions = meta.plan_index_actions(man, batches, index_version)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "m6_index_plan.json").write_text(_json.dumps({"phase": "preparation", "revision": 2, "index_identity": ident, "index_version": index_version, "actions": actions,
                                                             "initialization_phases": meta.INITIALIZATION_PHASES, "server_behaviour_verified": False}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.plan:
        print(_json.dumps({"index": "plan_only", "index_version": index_version, "n_steps": len(actions["steps"]), "n_docs_planned": actions["n_docs_planned"], "connections_opened": 0}, ensure_ascii=False)); return 0
    print(_json.dumps({"index": "REFUSED", "code": "grant_required", "detail": "freeze/build/check need an exact root grant; zero admin/RF calls made", "plan": str(out_dir / "m6_index_plan.json")}, ensure_ascii=False)); return 2


def main() -> int:
    """M6-B3 candidate r4 entry：默认 dry-run：只读候选 corpus 并写 index 动作计划；零 RF/DB 连接。
    r4：真实索引只在 ops/reviews/m6_execute_cli.py index → services/m6_review_operator_v2.Operator.index（SDK 0.26 真实形状；每次 mutation 前 gate）；
    本入口的 --build/--freeze/--check 一律受控拒绝 delegate_to_execute_cli（零 admin/RF 调用）。live 的 cmd_* 作为参考副本保留。"""
    import argparse
    ap = argparse.ArgumentParser(prog="m4_build_index (M6-B3 candidate r4)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--freeze", action="store_true"); g.add_argument("--build", action="store_true")
    g.add_argument("--check", action="store_true"); g.add_argument("--plan", action="store_true")
    ap.add_argument("--repo", required=True); ap.add_argument("--corpus-dir", required=True); ap.add_argument("--out-dir", required=True)
    ap.add_argument("--grant", default=None)
    a = ap.parse_args()
    out_dir = _P(a.out_dir).resolve(strict=False)
    for part in out_dir.parts:
        if part in ("output", "unified") or "M6-B1" in part or "M6-B2" in part:
            print(_json.dumps({"index": "REFUSED", "code": "OUT_DIR_FORBIDDEN"}, ensure_ascii=False)); return 2
    corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
    meta = _load_module("m6_review_metadata_v2", _CAND_SERVICES / "m6_review_metadata_v2.py")
    man = _json.loads((_P(a.corpus_dir) / "corpus_manifest.json").read_text(encoding="utf-8"))
    batches = [_json.loads(p.read_text(encoding="utf-8")) for p in sorted((_P(a.corpus_dir) / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
    ident, index_version = meta.index_identity(corpus_version=man["corpus_version"], corpus_manifest_sha256=man["manifest_sha256"], dw_parent=man["dw_parent"], chunk_spec=corpus.CHUNK_SPEC)
    actions = meta.plan_index_actions(man, batches, index_version)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "m6_index_plan.json").write_text(_json.dumps({"phase": "execution_implementation", "revision": 4, "producer_session": "session-97d04c99-5270-4a8a-b1b7-a1de45995953", "actual_turn": 2,
                                                             "index_identity": ident, "index_version": index_version, "actions": actions,
                                                             "operator": "services/m6_review_operator_v2.Operator.index", "server_behaviour_verified": False}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.plan:
        print(_json.dumps({"index": "plan_only", "index_version": index_version, "n_steps": len(actions["steps"]), "n_docs_planned": actions["n_docs_planned"], "connections_opened": 0}, ensure_ascii=False)); return 0
    print(_json.dumps({"index": "REFUSED", "code": "delegate_to_execute_cli", "detail": "freeze/build/check run ONLY via m6_execute_cli index → shared operator under an anchored permit; zero admin/RF calls made",
                       "plan": str(out_dir / "m6_index_plan.json")}, ensure_ascii=False)); return 2


if __name__ == "__main__":
    _sys.exit(main())
