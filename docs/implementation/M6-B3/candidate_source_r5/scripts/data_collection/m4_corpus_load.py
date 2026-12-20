# -*- coding: utf-8 -*-
"""M4-03 corpus 受控快照装载（operator；M4 自有发布状态机；不动 D6 核心）。

协议（镜像 etl/d06_release.py fail-closed 语义；advisory §3.3 已批建议）：
  ①corpus_gate=closed（读者全拒）→ ②冻结 manifest（归档 manifests/corpus__<sha8>.json）
  → ③旧快照完整备份 backups/<seq>/（带版本/checksum，不可变）→ ④journal=switching（读者拒）
  → ⑤全量替换装载（DELETE 当前受控快照 + INSERT 本批；禁止追加；index_map 不动=pending）
  → ⑥operator 审计（计数/每 key≤1 行/版本一致/逐 key sha 复算/index_map=0）
  → ⑦pointer 写入（release_seq 单调；os.replace 原子）→ ⑧journal 收口核验（三件互核）
  → ⑨gate=open+绑定 → ⑩journal=released。
失败：journal=failed + gate 保持 closed + 尽力恢复备份（读者全程拒，not-ready 可恢复）。
发布序号单调永不复用；回滚/恢复以新 seq 发布（ABA 防线）。

凭据：admin 仅从 deploy/doris/.env.local 进程内读取；零打印零 argv。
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
import shutil
import sys
from datetime import datetime
from pathlib import Path


# M6-B3 candidate: import the CANDIDATE copy of m4_release (explicit release_dir, never the live tree); live module untouched
_m4rel = _load_module("m6_candidate_m4_release", _CAND_SERVICES / "m4_release.py")
ReleaseRefused = _m4rel.ReleaseRefused
atomic_write_json = _m4rel.atomic_write_json
enforce_seq_monotonic = _m4rel.enforce_seq_monotonic
gate_write = _m4rel.gate_write
journal_write = _m4rel.journal_write
pointer_write = _m4rel.pointer_write
read_pointer_seq = _m4rel.read_pointer_seq
m4_release = _m4rel

_json = __import__("json")

# M6-B3 candidate: paths are derived ONLY from the explicit --repo at call time (see _repo_from_argv); no import-time live path
REPO = None  # set by main() from --repo
OUT_DIR = REPORT_DIR = RELEASE_DIR = None
APP_DB = "commerce_dw"
TABLE_TEXT = "m4_review_sanitized_text"
TABLE_MAP = "m4_review_index_map"
INSERT_CHUNK = 100
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731


def _admin_conn():
    """M6-B3 candidate (A12): the live copy connected as root via d06_load_doris.cfg_read(); the candidate NEVER does.
    Admin initialization belongs to a later, separately reviewed root grant — never an application code path."""
    raise RuntimeError("REFUSED_ADMIN_CONNECTION: candidate code never opens admin/root connections (later root grant only)")


def _q(cur, sql, args=None):
    cur.execute(sql, args or None)
    return cur.fetchall()


def _table_rows(cur, table) -> list[dict]:
    rows = _q(cur, f"SELECT * FROM `{APP_DB}`.`{table}`")
    desc = [d[0] for d in cur.description]
    return [dict(zip(desc, r)) for r in rows]


def _LIVE_REFERENCE_main_DELETE_REPLACES_LEGACY_TABLE():  # pragma: no cover — live 原件逻辑副本（含 DELETE 全量替换）；候选永不调用
        from doris_client import assert_queryable
        snap = assert_queryable()
        steps: list[dict] = []
        result = {"record_type": "M4-03 corpus 受控快照装载实录（operator；凭据零记录）",
                  "at": NOW(), "d6": {"data_version": snap.active_data_version,
                                       "physical_db": snap.physical_db},
                  "steps": steps, "outcome": None}

        def fail(code: str, detail: str, exit_code: int) -> int:
            steps.append({"step": "FAILED", "code": code, "detail": detail, "at": NOW()})
            journal_write("failed", release_dir=RELEASE_DIR, steps=steps,
                          extra={"release_seq": None, "error": code})
            result["outcome"] = {"status": "failed", "code": code, "detail": detail,
                                  "gate_left_closed": True}
            p = REPORT_DIR / "m4_corpus_load_audit.json"
            p.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str),
                         encoding="utf-8")
            print(json.dumps({"load": "FAILED", "code": code, "detail": detail,
                              "audit": str(p)}, ensure_ascii=False))
            return exit_code

        # ---- ① 读 manifest/map 并本地验证（不触 DB） ----
        man_p = OUT_DIR / "corpus_manifest.json"
        map_p = OUT_DIR / "review_key_map.jsonl"
        if not man_p.exists() or not map_p.exists():
            return fail("CORPUS_FILES_MISSING", str(man_p), 5)
        manifest = json.loads(man_p.read_text(encoding="utf-8"))
        corpus_version = manifest["corpus_version"]
        recomputed = cc.content_sha256(manifest["identity"])
        if recomputed != corpus_version:
            return fail("MANIFEST_IDENTITY_MISMATCH", f"{recomputed} != {corpus_version}", 5)
        records = [json.loads(l) for l in map_p.read_text(encoding="utf-8").splitlines() if l.strip()]
        n = len(records)
        id_recs = {r["review_key"]: r for r in manifest["identity"]["records"]}
        if len(id_recs) != n or {r["review_key"] for r in records} != set(id_recs):
            return fail("MAP_IDENTITY_KEYS_MISMATCH", f"n={n}", 5)
        for r in records:
            ir = id_recs[r["review_key"]]
            if cc.sha256_text(r["text"]["sanitized_text"]) != ir["sanitized_text_sha256"] \
                    or r["hashes"]["sanitized_text_sha256"] != ir["sanitized_text_sha256"] \
                    or r["text"]["sanitized_version"] != ir["sanitized_version"]:
                return fail("MAP_SHA_MISMATCH", r["review_key"], 5)
        source_data_version = records[0]["corpus"]["source_data_version"]
        if any(r["corpus"]["source_data_version"] != source_data_version for r in records) \
                or any(r["corpus"]["corpus_version"] != corpus_version for r in records):
            return fail("MAP_VERSION_INCONSISTENT", "corpus/source_data_version 不一致", 5)
        steps.append({"step": "manifest_verified", "n": n, "corpus_version": corpus_version})

        # ---- ② gate=closed（读者全拒） ----
        gate_write("closed", reason="m4-03 corpus load in progress", release_dir=RELEASE_DIR)
        steps.append({"step": "gate_closed", "at": NOW()})

        # ---- ③ 冻结 manifest 归档（内容寻址；字节等值拷贝） ----
        sha8 = corpus_version[:8]
        arch_dir = RELEASE_DIR / "manifests"
        arch_dir.mkdir(parents=True, exist_ok=True)
        arch_p = arch_dir / f"corpus__{sha8}.json"
        if arch_p.exists():
            if cc.sha256_file(arch_p) != cc.sha256_file(man_p):
                return fail("MANIFEST_ARCHIVE_COLLISION", str(arch_p), 6)
        else:
            shutil.copyfile(man_p, arch_p)
            if cc.sha256_file(arch_p) != cc.sha256_file(man_p):
                return fail("MANIFEST_ARCHIVE_COPY_MISMATCH", str(arch_p), 6)
        manifest_sha256 = cc.sha256_file(arch_p)
        steps.append({"step": "manifest_archived", "path": str(arch_p.relative_to(REPO)),
                      "sha256": manifest_sha256})

        seq = read_pointer_seq(RELEASE_DIR) + 1
        enforce_seq_monotonic(seq, RELEASE_DIR)
        backup_dir = RELEASE_DIR / "backups" / f"{seq:08d}"
        backup_dir.mkdir(parents=True, exist_ok=True)

        conn = _admin_conn()
        cur = conn.cursor()
        try:
            # ---- ③b 旧快照完整备份（带版本/checksum；不可变） ----
            backup_manifest = {"record_type": "M4 operator 写前全量快照（不可变；恢复数据）",
                               "at": NOW(), "release_seq": seq, "d6_data_version": snap.active_data_version,
                               "tables": {}}
            for t in (TABLE_TEXT, TABLE_MAP):
                rows = _table_rows(cur, t)
                body = json.dumps(rows, ensure_ascii=False, default=str, sort_keys=True)
                fp = backup_dir / f"{t}.json"
                fp.write_text(body, encoding="utf-8")
                backup_manifest["tables"][t] = {"row_count": len(rows),
                                                 "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}
            atomic_write_json(backup_dir / "backup_manifest.json", backup_manifest)
            steps.append({"step": "backup_snapshot", "release_seq": seq,
                           "tables": {t: backup_manifest["tables"][t]["row_count"]
                                      for t in (TABLE_TEXT, TABLE_MAP)}})

            # ---- ④ journal=switching（读者拒） ----
            journal_write("switching", release_dir=RELEASE_DIR, steps=steps,
                          extra={"release_seq": seq, "manifest_sha256": manifest_sha256,
                                 "corpus_version": corpus_version})

            # ---- ⑤ 全量替换装载（先删当前受控快照行，再插本批；index_map 不动=pending） ----
            cur.execute(f"DELETE FROM `{APP_DB}`.`{TABLE_TEXT}` WHERE review_key IS NOT NULL")
            deleted = int(cur.rowcount)
            conn.commit()
            steps.append({"step": "delete_current_snapshot", "rows_deleted": deleted})

            inserted = 0
            for i in range(0, n, INSERT_CHUNK):
                chunk = records[i:i + INSERT_CHUNK]
                vals = ", ".join(
                    "(" + ", ".join(["%s"] * 4) + ")"
                    for _ in chunk)
                args: list = []
                for r in chunk:
                    args += [r["review_key"], r["text"]["sanitized_text"],
                             r["text"]["sanitized_version"], source_data_version]
                cur.execute(f"INSERT INTO `{APP_DB}`.`{TABLE_TEXT}` "
                            "(review_key, sanitized_text, sanitized_version, data_version, updated_at) "
                            f"VALUES {', '.join('(%s, %s, %s, %s, NOW())' for _ in chunk)}", args)
                conn.commit()
                inserted += len(chunk)
            steps.append({"step": "insert_batch", "rows_inserted": inserted,
                           "index_map_touched": False})

            # ---- ⑥ operator 审计 ----
            total = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0])
            dup = _q(cur, f"SELECT review_key, COUNT(*) c FROM `{APP_DB}`.`{TABLE_TEXT}` "
                          "GROUP BY review_key HAVING c > 1 LIMIT 5")
            dv_cnt = _q(cur, f"SELECT COUNT(DISTINCT data_version) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0]
            sv_cnt = _q(cur, f"SELECT COUNT(DISTINCT sanitized_version) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0]
            db_rows = _q(cur, f"SELECT review_key, sanitized_text, sanitized_version, data_version "
                              f"FROM `{APP_DB}`.`{TABLE_TEXT}`")
            sha_bad = [r0 for r0, txt, sv, dv in db_rows
                       if hashlib.sha256((txt or "").encode("utf-8")).hexdigest()
                       != id_recs[r0]["sanitized_text_sha256"]
                       or sv != cc.SANITIZED_VERSION or dv != source_data_version]
            map_rows = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.`{TABLE_MAP}`")[0][0])
            view_total = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.m4_v_review_evidence")[0][0])
            audit = {"text_rows": total, "expected_n": n, "dup_key_rows": [list(x) for x in dup],
                      "distinct_data_version": int(dv_cnt), "distinct_sanitized_version": int(sv_cnt),
                      "sha_or_version_bad_keys": sha_bad[:10], "sha_bad_count": len(sha_bad),
                      "index_map_rows": map_rows, "v1_view_rows_total": view_total}
            audit_ok = (total == n and not dup and int(dv_cnt) == 1 and int(sv_cnt) == 1
                        and len(sha_bad) == 0 and map_rows == 0 and view_total > 0)
            steps.append({"step": "operator_audit", "audit": audit, "ok": audit_ok})
            if not audit_ok:
                raise ReleaseRefused("AUDIT_FAILED", json.dumps(audit)[:200])

            # ---- ⑦ pointer 写入（seq 单调；原子替换） ----
            expected_counts = {"text_rows": n, "index_map_rows": 0,
                                "view_rows_total": view_total, "text_ready_rows": n}
            pointer_write(release_seq=seq, corpus_version=corpus_version,
                          d6_data_version=snap.active_data_version,
                          d6_physical_db=snap.physical_db, manifest_sha256=manifest_sha256,
                          expected_counts=expected_counts, released_at=NOW(), release_dir=RELEASE_DIR)
            steps.append({"step": "pointer_written", "release_seq": seq,
                           "expected_counts": expected_counts})

            # ---- ⑧ journal 收口核验（三件互核；矛盾即保持 closed 并失败） ----
            st = m4_release.read_corpus_state(RELEASE_DIR)
            if st["pointer"]["release_seq"] != seq \
                    or st["pointer"]["manifest_sha256"] != manifest_sha256 \
                    or st["pointer"]["corpus_version"] != corpus_version:
                raise ReleaseRefused("JOURNAL_CLOSING_MISMATCH", "pointer 与本批不一致")
            if st["sha"]["corpus_gate.json"] == st["sha"]["corpus_pointer.json"]:
                raise ReleaseRefused("JOURNAL_CLOSING_MISMATCH", "gate/pointer 指纹异常")
            journal_write("switching", release_dir=RELEASE_DIR,
                          steps=steps + [{"step": "journal_closing_verified", "at": NOW()}],
                          extra={"release_seq": seq, "manifest_sha256": manifest_sha256,
                                 "corpus_version": corpus_version})
            steps.append({"step": "journal_closing_verified"})

            # ---- ⑨ gate=open+绑定（journal 收口一致后） → ⑩ journal=released ----
            gate_write("open", reason="m4-03 corpus released", release_dir=RELEASE_DIR,
                       bound_release_seq=seq, bound_manifest_sha256=manifest_sha256,
                       d6_data_version=snap.active_data_version)
            steps.append({"step": "gate_open_bound", "release_seq": seq})
            journal_write("released", release_dir=RELEASE_DIR,
                          steps=steps + [{"step": "released", "at": NOW()}],
                          extra={"release_seq": seq, "manifest_sha256": manifest_sha256,
                                 "corpus_version": corpus_version})
            result["outcome"] = {"status": "released", "release_seq": seq,
                                  "corpus_version": corpus_version,
                                  "manifest_sha256": manifest_sha256,
                                  "expected_counts": expected_counts}
        except ReleaseRefused as e:
            # 失败：恢复备份（读者保持拒；not-ready 可恢复）
            try:
                cur.execute(f"DELETE FROM `{APP_DB}`.`{TABLE_TEXT}` WHERE review_key IS NOT NULL")
                conn.commit()
                bk = backup_dir / f"{TABLE_TEXT}.json"
                restored_n = 0
                if bk.exists():
                    rows = json.loads(bk.read_text(encoding="utf-8"))
                    for i in range(0, len(rows), INSERT_CHUNK):
                        chunk = rows[i:i + INSERT_CHUNK]
                        args = [v for r in chunk for v in
                                (r["review_key"], r["sanitized_text"], r["sanitized_version"],
                                 r["data_version"])]
                        cur.execute(f"INSERT INTO `{APP_DB}`.`{TABLE_TEXT}` "
                                    "(review_key, sanitized_text, sanitized_version, data_version, updated_at) "
                                    f"VALUES {', '.join('(%s, %s, %s, %s, NOW())' for _ in chunk)}", args)
                    conn.commit()
                    restored_n = len(rows)
                steps.append({"step": "restore_from_backup", "restored_rows": restored_n})
            except Exception as e2:
                steps.append({"step": "restore_failed", "error_type": type(e2).__name__})
            conn.close()
            return fail("LOAD_REFUSED", f"{e.code}: {e.detail}", 7)
        except Exception as e:  # noqa: BLE001
            steps.append({"step": "unexpected_exception", "error_type": type(e).__name__})
            conn.close()
            return fail("LOAD_EXCEPTION", type(e).__name__, 8)
        conn.close()

        p = REPORT_DIR / "m4_corpus_load_audit.json"
        p.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps({"load": "ok", "release_seq": seq, "corpus_version": corpus_version,
                          "text_rows": n, "index_map_rows": 0,
                          "audit_sha256": cc.sha256_file(p)}, ensure_ascii=False))
        return 0




def main() -> int:
    """M6-B3 candidate entry（A6/A12）：默认 dry-run；无精确 root grant → 拒绝且零连接。
    live 原件的 `DELETE FROM commerce_dw.m4_review_sanitized_text ...` 全量替换（见下方参考副本）在候选中**不再存在**。
    r4：本入口不再是执行路径——metadata.apply_load 在 grant/trust/profile 门禁后受控拒绝 operator_required；真实装载只在
    ops/reviews/m6_execute_cli.py load → services/m6_review_operator_v2.Operator.load（精确 keys；幂等恢复；逐批 reader 回读；真实时钟 expiry；持久 receipt）。"""
    import argparse
    ap = argparse.ArgumentParser(prog="m4_corpus_load (M6-B3 candidate)")
    ap.add_argument("--repo", required=True, help="live repo root (read-only inputs: DS02, m4_corpus_common, sql_guard, readonly factory)")
    ap.add_argument("--corpus-dir", required=True, help="candidate corpus artifacts dir (docs/implementation/M6-B3/preparation/corpus or scratch)")
    ap.add_argument("--grant", default=None, help="exact root grant JSON binding execution_plan sha + corpus/index version (absent → dry-run/refuse)")
    ap.add_argument("--writer-profile", default=None, help="new writer profile path (NOT created in this phase; absent → refuse)")
    ap.add_argument("--reader-profile", default=None, help="new reader profile path (NOT created in this phase; absent → refuse)")
    ap.add_argument("--out-dir", required=True, help="candidate output dir for the audit JSON (must not be a live/frozen tree)")
    a = ap.parse_args()
    global REPO, OUT_DIR, REPORT_DIR, RELEASE_DIR
    REPO = _repo_from_argv() if "--repo" not in _sys.argv else a.repo
    REPO = _P(a.repo).resolve(strict=True)
    out_dir = _P(a.out_dir).resolve(strict=False)
    for part in out_dir.parts:
        if part in ("output", "unified") or "M6-B1" in part or "M6-B2" in part:
            print(_json.dumps({"load": "REFUSED", "code": "OUT_DIR_FORBIDDEN", "detail": str(out_dir)[-60:]}, ensure_ascii=False)); return 2
    cand = _load_module("m6_review_metadata_v2", _CAND_SERVICES / "m6_review_metadata_v2.py")
    corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
    manifest = _json.loads((_P(a.corpus_dir) / "corpus_manifest.json").read_text(encoding="utf-8"))
    rows = [ _json.loads(l) for l in (_P(a.corpus_dir) / "sanitized_reviews.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    records_by_key = {r["review_key"]: r for r in rows}
    batches = [ _json.loads(p.read_text(encoding="utf-8")) for p in sorted((_P(a.corpus_dir) / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
    guard_mod = _load_live("m6_live_sql_guard", "services/sql_guard.py", REPO)
    parent = manifest["dw_parent"]
    audit = {"record_type": "M6-B3 candidate load (r4; delegated to the shared operator)", "phase": "execution_implementation", "revision": 4, "producer_session": "session-97d04c99-5270-4a8a-b1b7-a1de45995953",
             "actual_turn": 2, "corpus_version": manifest["corpus_version"], "n_records": len(records_by_key), "n_batches": len(batches),
             "legacy_table_delete_present": False, "legacy_targets_touched": [], "outcome": None}
    # plan (always computed; no connection)
    try:
        plan = cand.plan_load(manifest, records_by_key, batches, dw_parent=parent)
        audit["plan"] = {"plan_sha256": plan["plan_sha256"], "n_batches": plan["n_batches"], "n_rows": plan["n_rows"], "delete_statements": plan["delete_statements"]}
        grant = cand.Grant.load(a.grant) if a.grant else None
        # RC3：grant 信任只来自 root 锚定策略（批准列表当前为空）→ 任何 grant 记录都在连接前被拒绝（trusted_root_required / grant_not_trusted / expired）
        auth_mod = _load_module("m6_candidate_m6_authority_v2", _CAND_SERVICES / "m6_authority_v2.py")
        trust = auth_mod.production_trust(REPO) if grant is not None else None
        res = cand.apply_load(plan, manifest, records_by_key, grant=grant, trust=trust,
                              writer_factory=(cand.make_writer_factory(a.writer_profile, repo=REPO, expected_plan_sha256=plan["plan_sha256"], parent=parent) if a.writer_profile else None),
                              reader_factory=(cand.make_reader_factory(a.reader_profile, repo=REPO, expected_plan_sha256=plan["plan_sha256"], parent=parent) if a.reader_profile else None),
                              validate_sql=guard_mod.validate_sql)
        audit["outcome"] = {"status": "applied", **{k: v for k, v in res.items() if k != "note"}}
    except cand.MetadataRefused as e:
        audit["outcome"] = {"status": "refused", "code": e.code, "detail": e.detail, "connections_opened": 0, "ddl_dml_executed": 0}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "m6_load_audit.json").write_text(_json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8")
    print(_json.dumps({"load": audit["outcome"]["status"], **{k: v for k, v in audit["outcome"].items() if k in ("code", "detail", "published")}}, ensure_ascii=False))
    return 0 if audit["outcome"]["status"] == "refused" and audit["outcome"]["code"] in ("grant_required",) else (0 if audit["outcome"]["status"] == "applied" else 2)


if __name__ == "__main__":
    _sys.exit(main())
