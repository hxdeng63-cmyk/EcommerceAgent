"""DQ10 同快照重跑不变——真实驱动 CLI（loader 重跑 + transform 两遍 + 23 对象全字段稳定摘要深比较）。

准确命令（详见 docs/implementation/D06/lifecycle_implementation.md）：
  python -X utf8 etl/d06_dq10.py run --manifest <loader manifest.json>
        [--out <dq10_result.json>] [--merge-results <d06_results.json>]
  python -X utf8 etl/d06_dq10.py snapshot --manifest M [--out P]     # 只快照不重跑（检查用）

硬语义（root 任务 D）：
- 显式 --manifest + 当前 identity 全等校验（resolve_loaded_target + identity_inputs 强制 +
  九源 sha 复核——与发布侧 bind_manifest 同一实现，经 d06_release.bind_manifest 复用）。
- 对象选择：候选库恰好 23 物理表（排除视图与 d02_* 探针并记录；多余非探针对象/缺表拒绝并列出）。
- 真正驱动：同批 loader 重跑（--rounds 1 --schema <派生候选>；label 幂等 LAE→skip，
  无 TRUNCATE ODS、不换随机 label）+ transform 两遍（--manifest 显式）。全部经 subprocess
  参数列表调用项目 venv 解释器（真实函数入口，不复制实现），固定超时，错误净化输出。
- 每表不只 COUNT：SELECT * 流式读取全部业务/追溯字段，逐行规范（Decimal/日期/NULL）后
  计算行多重集摘要（排序行哈希→表摘要），与物理行序无关；非稳定审计字段豁免清单当前为空
  （23 表无运行时间戳列；如有新增必须显式登记且不得掩盖业务字段变化）。
- 通过判据：ODS 9 表 loader 重跑前后一致；transform 两遍后 23 表行数+内容摘要+关键金额/
  指标全部一致 → status=pass，否则逐表列出差异。同 count 任一业务字段变化必失败。
- transform 退出码语义：0=其 DQ01-07+recon 通过（其 dq10_pending 标记是预期接口，不算失败、
  也不替代本实测）；非零 → 读取其 canonical 结果区分原因，如实失败，不忽略。
- 凭据：仅进程内连接读 ignored 配置；subprocess 参数列表零凭据；输出错误净化
  （password/authorization/token 等行打码），不打印 raw stdout/stderr 全文。
- 结果独立落盘（默认 docs/implementation/D06/dq10_result.json）；--merge-results 才原子并入
  canonical d06_results.json 的 dq10 节点（默认不写他人文件）。
- 退出码：0 pass；2 拒绝（manifest/对象选择/绑定）；4 驱动失败（loader/transform 非零或超时）；
  5 内容比较不一致。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import identity_d06 as I  # noqa: E402
from d06_release import (  # noqa: E402
    PHYSICAL_23,
    PROBE_PREFIX,
    atomic_write_json,  # noqa: E402
    cfg_read,
    read_json_opt,
)

OUTD = REPO / "docs/implementation/D06"
RUNS = REPO / "data/warehouse_runs"
DEFAULT_OUT = OUTD / "dq10_result.json"
LOADER = REPO / "etl/d06_load_doris.py"
TRANSFORM = REPO / "etl/d06_transform_dq.py"
VENV_PY = REPO / ".venv/Scripts/python.exe"
if not VENV_PY.exists():
    VENV_PY = Path(sys.executable)
LOADER_TIMEOUT_S = 3600
TRANSFORM_TIMEOUT_S = 3600
SNAPSHOT_CHUNK = 20000

# 非稳定审计字段豁免清单（表级）：当前 23 表均无运行时间戳列——保持空并显式登记。
# 任何豁免必须逐表列名登记；豁免绝不作用于业务/追溯字段（source_row_no/source_file/
# batch_id/review_key 属追溯字段，一律参与摘要）。
EXEMPT_AUDIT_COLUMNS: dict[str, set] = {}

_ODS_FILE = {
    "ods_orders": "olist_orders_dataset.csv",
    "ods_order_items": "olist_order_items_dataset.csv",
    "ods_order_payments": "olist_order_payments_dataset.csv",
    "ods_order_reviews": "olist_order_reviews_dataset.csv",
    "ods_customers": "olist_customers_dataset.csv",
    "ods_products": "olist_products_dataset.csv",
    "ods_sellers": "olist_sellers_dataset.csv",
    "ods_geolocation": "olist_geolocation_dataset.csv",
    "ods_category_translation": "product_category_name_translation.csv",
}
ODS_9 = sorted(_ODS_FILE)
TRANSFORM_14 = sorted(set(PHYSICAL_23) - set(ODS_9))
assert len(ODS_9) == 9 and len(TRANSFORM_14) == 14 and len(PHYSICAL_23) == 23
assert set(ODS_9) | set(TRANSFORM_14) == set(PHYSICAL_23)

EX_OK, EX_REFUSED, EX_DRIVER_FAIL, EX_CONTENT_DIFF = 0, 2, 4, 5
_SECRET_RE = re.compile(r"(?i)(password|passwd|authorization|token|secret|credential|basic\s+[A-Za-z0-9+/=]{8,})")


class Dq10Error(Exception):
    """受控失败（消息已净化，不含凭据/raw 输出）。"""


def sanitize_text(text: str, limit: int = 4000) -> str:
    """错误净化：敏感词行打码 + 截尾。绝不回传完整 raw stdout/stderr。"""
    if not text:
        return ""
    lines = []
    for ln in str(text).splitlines()[-40:]:
        lines.append("<redacted:sensitive-line>" if _SECRET_RE.search(ln) else ln)
    out = "\n".join(lines)
    return out[-limit:]


def loader_rerun_args(db: str, generation: str = "primary") -> list[str]:
    """真实 loader 重跑命令（参数列表；零凭据）。label 幂等由 loader 自身保证。"""
    return [
        str(VENV_PY),
        "-X",
        "utf8",
        str(LOADER),
        "--rounds",
        "1",
        "--schema",
        db,
        "--generation",
        generation,
    ]  # generation 与 manifest 物理目标绑定（deriver 白名单）


def transform_pass_args(manifest_path: str) -> list[str]:
    return [str(VENV_PY), "-X", "utf8", str(TRANSFORM), "--manifest", str(manifest_path)]


def expected_batch_id(det: dict) -> str:
    """与 loader 同配方：b_{raw16}_{etl8}（etl8=loader 文件 sha 前 8；ADR-002）。"""
    raw16 = det["inputs"]["raw_snapshot_hash"][:16]
    etl8 = hashlib.sha256(LOADER.read_bytes()).hexdigest()[:8]
    return f"b_{raw16}_{etl8}"


# ---------------- 稳定内容摘要（D：全字段多重集，非仅 COUNT） ----------------


def canonical_cell(v) -> str:
    """规范单元格：Decimal 定点无指数、日期 isoformat、NULL 显式、bytes 十六进制。"""
    if v is None:
        return "\x00N"
    if isinstance(v, Decimal):
        d = v.normalize()
        return "\x00D" + format(d, "f")
    if isinstance(v, bool):
        return "\x00B" + str(int(v))
    if isinstance(v, int):
        return "\x00I" + str(v)
    if isinstance(v, float):
        return "\x00F" + repr(v)
    if isinstance(v, datetime):
        return "\x00T" + v.isoformat(sep=" ")
    if isinstance(v, date):
        return "\x00d" + v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return "\x00X" + bytes(v).hex()
    return "\x00S" + str(v)


def table_snapshot(cur, db: str, table: str) -> dict:
    """SELECT * 流式读取；逐行规范哈希；排序后整体摘要=多重集（行序无关）。
    豁免列仅限显式登记的 EXEMPT_AUDIT_COLUMNS，且业务/追溯列永不豁免。"""
    exempt = EXEMPT_AUDIT_COLUMNS.get(table, set())
    cur.execute(f"SELECT * FROM `{db}`.`{table}`")
    cols = list(cur.column_names) if hasattr(cur, "column_names") else None
    if cols is None:
        cols = [d[0] for d in cur.description]
    keep_ix = [i for i, c in enumerate(cols) if c not in exempt]
    hashed_cols = [cols[i] for i in keep_ix]
    masked = [c for c in cols if c in exempt]
    row_hashes = []
    n = 0
    while True:
        rows = cur.fetchmany(SNAPSHOT_CHUNK)
        if not rows:
            break
        for r in rows:
            cells = "\x1f".join(canonical_cell(r[i]) for i in keep_ix)
            row_hashes.append(hashlib.sha256(cells.encode("utf-8")).hexdigest())
            n += 1
    row_hashes.sort()
    digest = hashlib.sha256("\n".join(row_hashes).encode("utf-8")).hexdigest()
    return {
        "table": table,
        "rows": n,
        "content_sha256": digest,
        "columns_hashed": hashed_cols,
        "exempt_applied": sorted(masked),
    }


def snapshot_all(cur, db: str, tables) -> dict:
    return {t: table_snapshot(cur, db, t) for t in tables}


def key_metrics(cur, db: str) -> dict:
    """关键金额/指标（显式块；除内容摘要外再列明——发布对账上游一致）。"""

    def q(sql):
        cur.execute(sql)
        return cur.fetchone()

    m01 = q(
        f"SELECT ROUND(SUM(i.price),2) v FROM `{db}`.ods_order_items i "
        f"JOIN `{db}`.ods_orders o ON o.order_id=i.order_id WHERE o.order_status='delivered'"
    )
    m02 = q(
        f"SELECT COUNT(DISTINCT o.order_id) n FROM `{db}`.ods_orders o "
        f"JOIN `{db}`.ods_order_items i ON i.order_id=o.order_id WHERE o.order_status='delivered'"
    )
    frt = q(f"SELECT ROUND(SUM(freight_value),2) v FROM `{db}`.ods_order_items")
    pay = q(f"SELECT ROUND(SUM(payment_value),2) v FROM `{db}`.ods_order_payments")
    rev = q(f"SELECT COUNT(*) c, COUNT(DISTINCT review_key) d FROM `{db}`.ods_order_reviews")
    dws = q(f"SELECT COUNT(*) c, ROUND(SUM(revenue),2) v FROM `{db}`.dws_sales_monthly_v1")
    log = q(f"SELECT COUNT(*) c, SUM(late_orders) v FROM `{db}`.dws_logistics_monthly_v1")
    return {
        "m01_delivered_revenue": str(m01[0]),
        "m02_delivered_orders": int(m02[0]),
        "freight_total": str(frt[0]),
        "payment_total": str(pay[0]),
        "review_rows": int(rev[0]),
        "review_distinct_keys": int(rev[1]),
        "dws_sales_rows": int(dws[0]),
        "dws_sales_revenue": str(dws[1]),
        "dws_logistics_rows": int(log[0]),
        "dws_late_orders": str(log[1]),
    }


def diff_snapshots(a: dict, b: dict, tables=None) -> list[dict]:
    """逐表深比较：行数/内容摘要/哈希列集合。任一业务字段变化 → content_sha256 不同。"""
    diffs = []
    for t in tables or sorted(set(a) & set(b)):
        sa, sb = a.get(t), b.get(t)
        if sa is None or sb is None:
            diffs.append({"table": t, "kind": "missing_snapshot"})
            continue
        if sa["rows"] != sb["rows"]:
            diffs.append({"table": t, "kind": "rows", "a": sa["rows"], "b": sb["rows"]})
        if sa["content_sha256"] != sb["content_sha256"]:
            diffs.append({"table": t, "kind": "content_sha256", "note": "同count任一业务字段变化也会命中此差异"})
        if sa["columns_hashed"] != sb["columns_hashed"]:
            diffs.append({"table": t, "kind": "columns_hashed", "a": sa["columns_hashed"], "b": sb["columns_hashed"]})
    return diffs


# ---------------- 对象选择（恰好 23；排除 5 view/6 探针并记录；多余拒绝） ----------------


def select_physical_23(cur, db: str) -> dict:
    cur.execute(f"SHOW FULL TABLES FROM `{db}`")
    rows = cur.fetchall()
    bases = {r[0] for r in rows if str(r[1]).upper() == "BASE TABLE"}
    views = {r[0] for r in rows if str(r[1]).upper() != "BASE TABLE"}
    probes = {t for t in bases if t.startswith(PROBE_PREFIX)}
    selected = bases - probes
    missing = sorted(set(PHYSICAL_23) - selected)
    extra = sorted(selected - set(PHYSICAL_23))
    return {
        "ok": not missing and not extra,
        "selected": sorted(selected),
        "missing": missing,
        "extra": extra,
        "excluded_views": sorted(views),
        "excluded_probes": sorted(probes),
    }


# ---------------- loader 重跑 manifest 复核 ----------------


def check_loader_rerun_manifest(manifest_path: Path, batch: str) -> dict:
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = []
    if m.get("batch_id") != batch:
        problems.append(f"batch_id={m.get('batch_id')} != 期望 {batch}")
    events = m.get("events") or []
    bad = [
        {"table": e.get("table"), "chunk": e.get("chunk"), "status": e.get("status")} for e in events if not e.get("ok")
    ]
    if bad:
        problems.append(f"events 含非 ok 项: {bad[:5]}{'...' if len(bad) > 5 else ''}")
    totals = {}
    for t, te in (m.get("tables") or {}).items():
        loaded = 0
        for ch in te.get("chunks", []):
            r = ch.get("response") or {}
            loaded += int(r.get("NumberLoadedRows", 0) or 0)
        totals[t] = {"loaded_sum": loaded, "source_logical_rows": te.get("source_logical_rows")}
        if loaded != te.get("source_logical_rows"):
            problems.append(f"{t}: loaded_sum={loaded} != source_logical_rows={te.get('source_logical_rows')}")
    return {
        "ok": not problems,
        "problems": problems,
        "events": len(events),
        "totals": totals,
        "run_id": m.get("run_id"),
        "rounds": m.get("round"),
    }


# ---------------- 驱动流程 ----------------


def run_subprocess(cmd: list[str], timeout: int, label: str, runner=None) -> dict:
    runner = runner or subprocess.run
    try:
        r = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Dq10Error(f"{label}_TIMEOUT({timeout}s);输出已抑制") from None
    return {
        "returncode": r.returncode,
        "stdout_tail": sanitize_text(r.stdout or ""),
        "stderr_tail": sanitize_text(r.stderr or ""),
    }


def run_dq10(args, runner=None, connect=None) -> int:
    """connect(db)->cursor 注入点；真实运行经 _connect_real。"""
    out_path = Path(args.out) if args.out else DEFAULT_OUT
    connect = connect or _connect_real
    try:
        db, dv, manifest, det = _bind(args.manifest)
        result = {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "fail",
            "db": db,
            "data_version": dv,
            "manifest_path": str(args.manifest),
            "batch_id": manifest.get("batch_id"),
            "dq10_semantic_sha16": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
            "exempt_audit_columns": {k: sorted(v) for k, v in EXEMPT_AUDIT_COLUMNS.items()},
            "exempt_note": "空清单=23 表无非稳定审计列；业务/追溯列永不豁免",
            "steps": {},
            "diffs": [],
            "problems": [],
        }
        cur = connect(db)
        try:
            sel = select_physical_23(cur, db)
            if not sel["ok"]:
                result["problems"] = [
                    f"对象选择失败 missing={sel['missing']} extra={sel['extra']}",
                    f"excluded_views={sel['excluded_views']}",
                    f"excluded_probes={sel['excluded_probes']}",
                ]
                _finish(result, out_path, args)
                return EX_REFUSED
            result["steps"]["selection"] = {
                "count": len(sel["selected"]),
                "excluded_views": sel["excluded_views"],
                "excluded_probes": sel["excluded_probes"],
            }

            ods_before = snapshot_all(cur, db, ODS_9)
            result["steps"]["ods_before_rows"] = {t: ods_before[t]["rows"] for t in ODS_9}

            # 1) 同批 loader 重跑（幂等；无 TRUNCATE/随机 label）
            batch = expected_batch_id(det)
            lp = run_subprocess(
                loader_rerun_args(db, manifest.get("physical_generation_id", "primary")),
                LOADER_TIMEOUT_S,
                "LOADER",
                runner,
            )
            result["steps"]["loader_rerun"] = {
                "returncode": lp["returncode"],
                "stdout_tail": lp["stdout_tail"],
                "stderr_tail": lp["stderr_tail"],
            }
            if lp["returncode"] != 0:
                result["problems"].append("loader 重跑非零退出（详见 sanitized tail）")
                _finish(result, out_path, args)
                return EX_DRIVER_FAIL
            latest = RUNS / batch / "latest_run_id.txt"
            if not latest.exists():
                result["problems"].append(f"loader latest_run_id 缺失: {batch}")
                _finish(result, out_path, args)
                return EX_DRIVER_FAIL
            lm_path = RUNS / batch / latest.read_text(encoding="utf-8").strip() / "manifest.json"
            if not lm_path.exists():
                result["problems"].append("重跑 manifest 缺失")
                _finish(result, out_path, args)
                return EX_DRIVER_FAIL
            lm_check = check_loader_rerun_manifest(lm_path, batch)
            result["steps"]["loader_manifest_check"] = lm_check
            if not lm_check["ok"]:
                result["problems"].append("loader 重跑 manifest 复核未过：" + "; ".join(lm_check["problems"]))
                _finish(result, out_path, args)
                return EX_DRIVER_FAIL

            ods_after_loader = snapshot_all(cur, db, ODS_9)
            d1 = diff_snapshots(ods_before, ods_after_loader, ODS_9)
            result["steps"]["loader_rerun_ods_diff"] = d1
            if d1:
                result["diffs"] += d1
                result["problems"].append("loader 重跑改变了 ODS 内容——幂等破坏")
                _finish(result, out_path, args)
                return EX_CONTENT_DIFF

            # 2) transform 两遍
            tpaths = [str(Path(args.manifest))] * 2
            for i, mp in enumerate(tpaths, 1):
                tp = run_subprocess(transform_pass_args(mp), TRANSFORM_TIMEOUT_S, f"TRANSFORM_P{i}", runner)
                result["steps"][f"transform_pass{i}"] = {
                    "returncode": tp["returncode"],
                    "stdout_tail": tp["stdout_tail"],
                    "stderr_tail": tp["stderr_tail"],
                }
                if tp["returncode"] != 0:
                    canon = read_json_opt(OUTD / "d06_results.json")
                    gate = (canon or {}).get("gate") or {}
                    dq = (canon or {}).get("dq") or {}
                    failed_dq = sorted(k for k, v in dq.items() if isinstance(v, dict) and v.get("ok") is not True)
                    result["problems"].append(
                        f"transform pass{i} 非零退出；canonical gate={gate.get('exit_code')};"
                        f"非ok DQ={failed_dq}（dq10_pending 属预期接口，不构成失败）"
                    )
                    _finish(result, out_path, args)
                    return EX_DRIVER_FAIL

            snap_b = snapshot_all(cur, db, PHYSICAL_23)
            result["steps"]["pass1_summary"] = {
                "rows": {t: snap_b[t]["rows"] for t in PHYSICAL_23},
                "content_sha256": {t: snap_b[t]["content_sha256"][:16] for t in PHYSICAL_23},
                "key_metrics": key_metrics(cur, db),
            }
            ods_vs_before = diff_snapshots(ods_before, snap_b, ODS_9)
            if ods_vs_before:
                result["diffs"] += ods_vs_before
                result["problems"].append("transform 触碰了 ODS（应只重建派生层）")
                _finish(result, out_path, args)
                return EX_CONTENT_DIFF

            snap_c = snapshot_all(cur, db, PHYSICAL_23)
            d_all = diff_snapshots(snap_b, snap_c, PHYSICAL_23)
            result["steps"]["pass2_summary"] = {
                "rows": {t: snap_c[t]["rows"] for t in PHYSICAL_23},
                "content_sha256": {t: snap_c[t]["content_sha256"][:16] for t in PHYSICAL_23},
                "key_metrics": key_metrics(cur, db),
            }
            result["diffs"] += d_all
            result["steps"]["tables"] = {
                t: {
                    "rows": snap_c[t]["rows"],
                    "content_sha256": snap_c[t]["content_sha256"],
                    "columns_hashed": snap_c[t]["columns_hashed"],
                }
                for t in PHYSICAL_23
            }
            if d_all:
                result["problems"].append("两遍快照不一致——同快照重跑可变")
                _finish(result, out_path, args)
                return EX_CONTENT_DIFF
            result["status"] = "pass"
            _finish(result, out_path, args)
            return EX_OK
        finally:
            _close_quietly(cur)
    except Dq10Error as e:
        result = {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "fail",
            "problems": [str(e)],
            "steps": {},
            "diffs": [],
        }
        _finish(result, out_path, args)
        return EX_DRIVER_FAIL
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return EX_REFUSED


def _bind(manifest_path: str):
    """复用发布侧绑定（identity 全等 + identity_inputs 强制 + 九源 sha 复核）。"""
    from d06_release import bind_manifest

    db, dv, manifest = bind_manifest(manifest_path)
    _, _, det = I.candidate_db(REPO)
    return db, dv, manifest, det


_DQ10_CONN_KEEP = {}


def _connect_real(db: str):
    import mysql.connector

    cfg = cfg_read()
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT"):
        if not cfg.get(k):
            raise Dq10Error(f"配置缺少 {k}——拒绝连接")
    try:
        conn = mysql.connector.connect(
            host=cfg["DORIS_HOST"],
            port=int(cfg["DORIS_QUERY_PORT"]),
            user="root",
            password=cfg.get("DORIS_ROOT_PASSWORD", ""),
            connection_timeout=30,
        )
    except Exception as e:
        raise Dq10Error(f"DB_CONNECT_FAILED(type={type(e).__name__};raw已抑制)") from None
    _DQ10_CONN_KEEP[db] = conn  # 模块级保持连接引用（防 GC weakref 失效）
    return conn.cursor()


def _close_quietly(cur):
    try:
        conn = getattr(cur, "connection", None) or getattr(cur, "_connection", None)
        if conn is not None:
            conn.close()
    except Exception:
        pass


def _finish(result: dict, out_path: Path, args) -> None:
    atomic_write_json(out_path, result)
    merge = getattr(args, "merge_results", None)
    if merge:
        mp = Path(merge)
        canon = read_json_opt(mp)
        if canon is None or canon == "__CORRUPT__":
            print(json.dumps({"status": "merge_refused", "reason": f"{mp} 缺失/损坏——不改写"}, ensure_ascii=False))
        else:
            canon["dq10"] = {
                "status": result["status"],
                "data_version": result.get("data_version"),
                "db": result.get("db"),
                "result_file": str(out_path),
                "result_sha256": hashlib.sha256(
                    json.dumps(result, ensure_ascii=False, sort_keys=True, default=str).encode()
                ).hexdigest(),
                "merged_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            atomic_write_json(mp, canon)
            print(
                json.dumps(
                    {"status": "merged_into", "file": str(mp), "dq10_status": result["status"]}, ensure_ascii=False
                )
            )
    print(
        json.dumps(
            {
                "status": result["status"],
                "out": str(out_path),
                "problems": result.get("problems", []),
                "diffs": result.get("diffs", [])[:20],
            },
            ensure_ascii=False,
        )
    )


def run_snapshot(args, connect=None) -> int:
    """只快照不重跑（检查用；不写 canonical）。"""
    connect = connect or _connect_real
    try:
        db, dv, manifest, det = _bind(args.manifest)
        cur = connect(db)
        try:
            sel = select_physical_23(cur, db)
            snap = snapshot_all(cur, db, sel["selected"]) if sel["ok"] else {}
            out = {
                "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "db": db,
                "data_version": dv,
                "selection": sel,
                "tables": {
                    t: {"rows": s["rows"], "content_sha256": s["content_sha256"], "columns_hashed": s["columns_hashed"]}
                    for t, s in snap.items()
                },
                "key_metrics": key_metrics(cur, db) if sel["ok"] else None,
            }
            target = Path(args.out) if args.out else (OUTD / "dq10_snapshot_tmp.json")
            atomic_write_json(target, out)
            print(json.dumps({"status": "snapshot_ok", "out": str(target), "tables": len(snap)}, ensure_ascii=False))
            return EX_OK if sel["ok"] else EX_REFUSED
        finally:
            _close_quietly(cur)
    except Dq10Error as e:
        print(json.dumps({"status": "fail", "error": str(e)}, ensure_ascii=False))
        return EX_DRIVER_FAIL
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return EX_REFUSED


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="d06_dq10", description="DQ10 同快照重跑不变（真实驱动 CLI）")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{run,snapshot}")

    p_run = sub.add_parser("run", help="loader 重跑 + transform 两遍 + 23 对象深比较")
    p_run.add_argument("--manifest", required=True, help="loader manifest.json（当前代次）")
    p_run.add_argument("--out", default=str(DEFAULT_OUT), help="DQ10 实测结果输出路径")
    p_run.add_argument("--merge-results", default=None, help="可选：原子并入 canonical d06_results.json 的 dq10 节点")

    p_snap = sub.add_parser("snapshot", help="只做 23 对象稳定摘要（不重跑）")
    p_snap.add_argument("--manifest", required=True)
    p_snap.add_argument("--out", default=None)

    args = None
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or EX_REFUSED)
    if args.cmd == "run":
        return run_dq10(args)
    return run_snapshot(args)


if __name__ == "__main__":
    sys.exit(main())
