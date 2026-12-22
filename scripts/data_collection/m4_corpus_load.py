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

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402
import m4_release  # noqa: E402
from m4_release import (  # noqa: E402
    ReleaseRefused,
    atomic_write_json,
    enforce_seq_monotonic,
    gate_write,
    journal_write,
    pointer_write,
    read_pointer_seq,
)

OUT_DIR = REPO / "data/processed/m4_reviews"
REPORT_DIR = REPO / "docs/implementation/M4-03"
RELEASE_DIR = REPO / "knowledge/generated/m4/release"
APP_DB = "commerce_dw"
TABLE_TEXT = "m4_review_sanitized_text"
TABLE_MAP = "m4_review_index_map"
INSERT_CHUNK = 100
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731


def _admin_conn():
    import d06_load_doris
    import mysql.connector

    cfg = d06_load_doris.cfg_read()
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT"):
        if not cfg.get(k):
            raise RuntimeError("ADMIN_CONFIG_MISSING")
    return mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
        read_timeout=120,
        charset="utf8mb4",
    )


def _q(cur, sql, args=None):
    cur.execute(sql, args or None)
    return cur.fetchall()


def _table_rows(cur, table) -> list[dict]:
    rows = _q(cur, f"SELECT * FROM `{APP_DB}`.`{table}`")
    desc = [d[0] for d in cur.description]
    return [dict(zip(desc, r)) for r in rows]


def main() -> int:
    from doris_client import assert_queryable

    snap = assert_queryable()
    steps: list[dict] = []
    result = {
        "record_type": "M4-03 corpus 受控快照装载实录（operator；凭据零记录）",
        "at": NOW(),
        "d6": {"data_version": snap.active_data_version, "physical_db": snap.physical_db},
        "steps": steps,
        "outcome": None,
    }

    def fail(code: str, detail: str, exit_code: int) -> int:
        steps.append({"step": "FAILED", "code": code, "detail": detail, "at": NOW()})
        journal_write("failed", release_dir=RELEASE_DIR, steps=steps, extra={"release_seq": None, "error": code})
        result["outcome"] = {"status": "failed", "code": code, "detail": detail, "gate_left_closed": True}
        p = REPORT_DIR / "m4_corpus_load_audit.json"
        p.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps({"load": "FAILED", "code": code, "detail": detail, "audit": str(p)}, ensure_ascii=False))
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
        if (
            cc.sha256_text(r["text"]["sanitized_text"]) != ir["sanitized_text_sha256"]
            or r["hashes"]["sanitized_text_sha256"] != ir["sanitized_text_sha256"]
            or r["text"]["sanitized_version"] != ir["sanitized_version"]
        ):
            return fail("MAP_SHA_MISMATCH", r["review_key"], 5)
    source_data_version = records[0]["corpus"]["source_data_version"]
    if any(r["corpus"]["source_data_version"] != source_data_version for r in records) or any(
        r["corpus"]["corpus_version"] != corpus_version for r in records
    ):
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
    steps.append({"step": "manifest_archived", "path": str(arch_p.relative_to(REPO)), "sha256": manifest_sha256})

    seq = read_pointer_seq(RELEASE_DIR) + 1
    enforce_seq_monotonic(seq, RELEASE_DIR)
    backup_dir = RELEASE_DIR / "backups" / f"{seq:08d}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    conn = _admin_conn()
    cur = conn.cursor()
    try:
        # ---- ③b 旧快照完整备份（带版本/checksum；不可变） ----
        backup_manifest = {
            "record_type": "M4 operator 写前全量快照（不可变；恢复数据）",
            "at": NOW(),
            "release_seq": seq,
            "d6_data_version": snap.active_data_version,
            "tables": {},
        }
        for t in (TABLE_TEXT, TABLE_MAP):
            rows = _table_rows(cur, t)
            body = json.dumps(rows, ensure_ascii=False, default=str, sort_keys=True)
            fp = backup_dir / f"{t}.json"
            fp.write_text(body, encoding="utf-8")
            backup_manifest["tables"][t] = {
                "row_count": len(rows),
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            }
        atomic_write_json(backup_dir / "backup_manifest.json", backup_manifest)
        steps.append(
            {
                "step": "backup_snapshot",
                "release_seq": seq,
                "tables": {t: backup_manifest["tables"][t]["row_count"] for t in (TABLE_TEXT, TABLE_MAP)},
            }
        )

        # ---- ④ journal=switching（读者拒） ----
        journal_write(
            "switching",
            release_dir=RELEASE_DIR,
            steps=steps,
            extra={"release_seq": seq, "manifest_sha256": manifest_sha256, "corpus_version": corpus_version},
        )

        # ---- ⑤ 全量替换装载（先删当前受控快照行，再插本批；index_map 不动=pending） ----
        cur.execute(f"DELETE FROM `{APP_DB}`.`{TABLE_TEXT}` WHERE review_key IS NOT NULL")
        deleted = int(cur.rowcount)
        conn.commit()
        steps.append({"step": "delete_current_snapshot", "rows_deleted": deleted})

        inserted = 0
        for i in range(0, n, INSERT_CHUNK):
            chunk = records[i : i + INSERT_CHUNK]
            vals = ", ".join("(" + ", ".join(["%s"] * 4) + ")" for _ in chunk)
            args: list = []
            for r in chunk:
                args += [
                    r["review_key"],
                    r["text"]["sanitized_text"],
                    r["text"]["sanitized_version"],
                    source_data_version,
                ]
            cur.execute(
                f"INSERT INTO `{APP_DB}`.`{TABLE_TEXT}` "
                "(review_key, sanitized_text, sanitized_version, data_version, updated_at) "
                f"VALUES {', '.join('(%s, %s, %s, %s, NOW())' for _ in chunk)}",
                args,
            )
            conn.commit()
            inserted += len(chunk)
        steps.append({"step": "insert_batch", "rows_inserted": inserted, "index_map_touched": False})

        # ---- ⑥ operator 审计 ----
        total = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0])
        dup = _q(
            cur,
            f"SELECT review_key, COUNT(*) c FROM `{APP_DB}`.`{TABLE_TEXT}` GROUP BY review_key HAVING c > 1 LIMIT 5",
        )
        dv_cnt = _q(cur, f"SELECT COUNT(DISTINCT data_version) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0]
        sv_cnt = _q(cur, f"SELECT COUNT(DISTINCT sanitized_version) FROM `{APP_DB}`.`{TABLE_TEXT}`")[0][0]
        db_rows = _q(
            cur, f"SELECT review_key, sanitized_text, sanitized_version, data_version FROM `{APP_DB}`.`{TABLE_TEXT}`"
        )
        sha_bad = [
            r0
            for r0, txt, sv, dv in db_rows
            if hashlib.sha256((txt or "").encode("utf-8")).hexdigest() != id_recs[r0]["sanitized_text_sha256"]
            or sv != cc.SANITIZED_VERSION
            or dv != source_data_version
        ]
        map_rows = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.`{TABLE_MAP}`")[0][0])
        view_total = int(_q(cur, f"SELECT COUNT(*) FROM `{APP_DB}`.m4_v_review_evidence")[0][0])
        audit = {
            "text_rows": total,
            "expected_n": n,
            "dup_key_rows": [list(x) for x in dup],
            "distinct_data_version": int(dv_cnt),
            "distinct_sanitized_version": int(sv_cnt),
            "sha_or_version_bad_keys": sha_bad[:10],
            "sha_bad_count": len(sha_bad),
            "index_map_rows": map_rows,
            "v1_view_rows_total": view_total,
        }
        audit_ok = (
            total == n
            and not dup
            and int(dv_cnt) == 1
            and int(sv_cnt) == 1
            and len(sha_bad) == 0
            and map_rows == 0
            and view_total > 0
        )
        steps.append({"step": "operator_audit", "audit": audit, "ok": audit_ok})
        if not audit_ok:
            raise ReleaseRefused("AUDIT_FAILED", json.dumps(audit)[:200])

        # ---- ⑦ pointer 写入（seq 单调；原子替换） ----
        expected_counts = {"text_rows": n, "index_map_rows": 0, "view_rows_total": view_total, "text_ready_rows": n}
        pointer_write(
            release_seq=seq,
            corpus_version=corpus_version,
            d6_data_version=snap.active_data_version,
            d6_physical_db=snap.physical_db,
            manifest_sha256=manifest_sha256,
            expected_counts=expected_counts,
            released_at=NOW(),
            release_dir=RELEASE_DIR,
        )
        steps.append({"step": "pointer_written", "release_seq": seq, "expected_counts": expected_counts})

        # ---- ⑧ journal 收口核验（三件互核；矛盾即保持 closed 并失败） ----
        st = m4_release.read_corpus_state(RELEASE_DIR)
        if (
            st["pointer"]["release_seq"] != seq
            or st["pointer"]["manifest_sha256"] != manifest_sha256
            or st["pointer"]["corpus_version"] != corpus_version
        ):
            raise ReleaseRefused("JOURNAL_CLOSING_MISMATCH", "pointer 与本批不一致")
        if st["sha"]["corpus_gate.json"] == st["sha"]["corpus_pointer.json"]:
            raise ReleaseRefused("JOURNAL_CLOSING_MISMATCH", "gate/pointer 指纹异常")
        journal_write(
            "switching",
            release_dir=RELEASE_DIR,
            steps=steps + [{"step": "journal_closing_verified", "at": NOW()}],
            extra={"release_seq": seq, "manifest_sha256": manifest_sha256, "corpus_version": corpus_version},
        )
        steps.append({"step": "journal_closing_verified"})

        # ---- ⑨ gate=open+绑定（journal 收口一致后） → ⑩ journal=released ----
        gate_write(
            "open",
            reason="m4-03 corpus released",
            release_dir=RELEASE_DIR,
            bound_release_seq=seq,
            bound_manifest_sha256=manifest_sha256,
            d6_data_version=snap.active_data_version,
        )
        steps.append({"step": "gate_open_bound", "release_seq": seq})
        journal_write(
            "released",
            release_dir=RELEASE_DIR,
            steps=steps + [{"step": "released", "at": NOW()}],
            extra={"release_seq": seq, "manifest_sha256": manifest_sha256, "corpus_version": corpus_version},
        )
        result["outcome"] = {
            "status": "released",
            "release_seq": seq,
            "corpus_version": corpus_version,
            "manifest_sha256": manifest_sha256,
            "expected_counts": expected_counts,
        }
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
                    chunk = rows[i : i + INSERT_CHUNK]
                    args = [
                        v
                        for r in chunk
                        for v in (r["review_key"], r["sanitized_text"], r["sanitized_version"], r["data_version"])
                    ]
                    cur.execute(
                        f"INSERT INTO `{APP_DB}`.`{TABLE_TEXT}` "
                        "(review_key, sanitized_text, sanitized_version, data_version, updated_at) "
                        f"VALUES {', '.join('(%s, %s, %s, %s, NOW())' for _ in chunk)}",
                        args,
                    )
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
    print(
        json.dumps(
            {
                "load": "ok",
                "release_seq": seq,
                "corpus_version": corpus_version,
                "text_rows": n,
                "index_map_rows": 0,
                "audit_sha256": cc.sha256_file(p),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_corpus_load")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if not a.run:
        ap.error("--run 必选（operator 装载动作）")
    sys.exit(main())
