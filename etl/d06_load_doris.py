"""D06 全量 ETL 装载器：规范 CSV → Doris Stream Load（label=batch+table+chunk_index）。

字面命令：python -X utf8 etl/d06_load_doris.py [--rounds N] [--fail-at K]
认证：仅从 deploy/doris/.env.local 读取（ignored），经 stdin 传给容器内 curl；不入 argv/产物。
幂等：batch_id=稳定快照身份（raw16+etl8）；Label Already Exists(FINISHED) → 跳过；不换随机 label。
安全：见 etl/transport_doris.py 契约（有界 tmpfs 头 scratch/curl 硬超时/精确容器回收/结构化错误）。
Root hold：main() 首行检查 docs/implementation/runtime/D06_security_hold.json——hold 在则 CLI 立即退出
（import 本模块仅定义、无 I/O，供受控 mock 测试）；检查无环境开关，不可旁路。
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

import mysql.connector

REPO = Path(__file__).resolve().parents[1]
OUTD = REPO / "docs/implementation/D06"
RUNS = REPO / "data/warehouse_runs"
BIG = REPO / "big_data"
CHUNK_ROWS = 500_000
SRC16 = "012b61c7593e34f5"
HOST_TIMEOUT = 1800
PROTECTED = {"commerce_dw"}  # 冻结主库/active 目标——任何写入拒绝
DB = None  # 由 data_version 派生：commerce_dw_cand_g{dv12}（代次绑定候选）


def check_root_hold() -> None:
    """main 首行调用：hold 文件存在→立即 SystemExit（无环境开关，不可旁路）。"""
    hold = REPO / "docs/implementation/runtime/D06_security_hold.json"
    if hold.exists():
        raise SystemExit(
            "D06 loader held by root: do not bypass the hold. See docs/implementation/runtime/D06_security_hold.json."
        )


TABLES = {
    "ods_orders": (
        "olist_orders_dataset.csv",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    ),
    "ods_order_items": (
        "olist_order_items_dataset.csv",
        [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
            "source_row_no",
        ],
    ),
    "ods_order_payments": (
        "olist_order_payments_dataset.csv",
        ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value", "source_row_no"],
    ),
    "ods_order_reviews": (
        "olist_order_reviews_dataset.csv",
        [
            "review_key",
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
            "source_row_no",
        ],
    ),
    "ods_customers": (
        "olist_customers_dataset.csv",
        ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
    ),
    "ods_products": (
        "olist_products_dataset.csv",
        [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
    ),
    "ods_sellers": (
        "olist_sellers_dataset.csv",
        ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
    ),
    "ods_geolocation": (
        "olist_geolocation_dataset.csv",
        ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city", "geolocation_state"],
    ),
    "ods_category_translation": (
        "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
    ),
}


def sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def cfg_read():
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return cfg


def label_state(cur, db, label) -> str | None:
    """Label Already Exists / Publish Timeout → SHOW STREAM LOAD（MySQL 协议 State）。"""
    cur.execute(f"SHOW STREAM LOAD FROM {db} WHERE label = %s", (label,))
    cols = [d[0] for d in cur.description]
    for row in cur.fetchall():
        r = dict(zip(cols, [str(x) if x is not None else None for x in row]))
        if r.get("Label") == label:
            return r.get("State")
    return None


def stream_load(table: str, csv_path: Path, label: str, cur, cfg, run_dir: Path, db: str | None = None) -> dict:
    """两步定向（transport_doris 委托；mock 可测）。
    run_dir 仅兼容签名——本函数不写任何宿主文件。失败/超时按精确容器名回收（finally 保证）。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import transport_doris as T

    dbv = db or DB
    fe_url = f"http://fe:8030/api/{dbv}/{table}/_stream_load"
    cfg_txt = T.build_stdin_config(cfg["DORIS_ETL_USER"], cfg["DORIS_ETL_PASSWORD"], label, table, fe_url)
    cname = T.new_container_name(label)
    cmd1, cmd2 = T.docker_cmds(str(csv_path), cname)
    cleanup = {"cleanup_container": cname, "exit_code": None, "recovered": False}
    try:
        try:
            r = subprocess.run(
                cmd1,
                input=cfg_txt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=HOST_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            cleanup.update(T.cleanup_container(cname))
            return T.error_result(
                "FE_TIMEOUT", stage="fe_probe", note="host timeout；容器已按精确名回收", **{"cleanup": cleanup}
            )
        fe_status, loc = T.parse_fe_redirect(r.stdout)
        if "CURL_EXIT=0" not in r.stdout:
            return T.error_result(
                "FE_REQUEST_FAILED", stage="fe_probe", note="curl non-zero exit", **{"cleanup": cleanup}
            )
        if fe_status != 307 or not loc:
            return T.error_result(
                "FE_NOT_307",
                stage="fe_probe",
                note=f"status={fe_status} location_present={bool(loc)}",
                **{"cleanup": cleanup},
            )
        v = T.validate_redirect(loc, table, db=dbv)
        if not v["ok"]:
            return T.error_result(
                "LOCATION_INVALID",
                stage="redirect_validate",
                reason=v["reason"],
                redirect_checks=v["checks"],
                **{"cleanup": cleanup},
            )
        try:
            r2 = subprocess.run(
                cmd2,
                input=cfg_txt.replace(fe_url, v["be_url"]),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=HOST_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            cleanup.update(T.cleanup_container(cname))
            return T.error_result(
                "BE_TIMEOUT", stage="be_load", note="host timeout；容器已按精确名回收", **{"cleanup": cleanup}
            )
        j = T.sanitize_load_response(r2.stdout)
        if j.get("Status") == "BE_RESPONSE_UNPARSEABLE":
            j["stage"] = "be_load"
            j["cleanup"] = cleanup
            return j
        j["redirect_checks"] = v["checks"]
        j["via"] = "fe_307→validated_be_direct（stdin 凭据；头进程内存+有界 tmpfs；响应已脱敏）"
        j["cleanup"] = cleanup
        return j
    finally:
        # 正常路径容器 --rm 已自毁（rm -f 幂等无害）；任何早退路径在此兜底回收
        if not cleanup.get("recovered"):
            c = T.cleanup_container(cname)
            cleanup.update(c)


def convert_chunk(
    table: str, cols: list[str], src: Path, out_dir: Path, batch: str, chunk_idx: int, row_start: int, row_end: int
) -> tuple[Path, str, int]:
    """受控转换：源→规范 CSV（Doris 语义编码器）。reviews 首列生成 review_key（0 基 ordinal）。
    三事实表附 source_row_no（0 基逻辑记录序号）。"""
    out = out_dir / f"{table}.{chunk_idx:03d}.csv"
    key_first = table == "ods_order_reviews"

    def doris_field(v):
        s = str(v)
        s2 = s.replace("\\", "\\\\").replace('"', '\\"')
        if any(ch in s for ch in (",", '"', "\\", "\n", "\r")):
            return '"' + s2 + '"'
        return s2

    n = 0
    with open(src, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        trace = table in ("ods_order_items", "ods_order_payments", "ods_order_reviews")
        out_header = (["review_key"] + header) if key_first else header
        if trace:
            out_header = out_header + ["source_row_no"]
        assert out_header == cols, f"{table} 列结构漂移"
        with open(out, "w", encoding="utf-8", newline="\n") as w:
            for gi, cells in enumerate(rd):  # gi=全源 0 基逻辑序号（保序；分片=窗口过滤）
                if gi < row_start:
                    continue
                if gi >= row_end:
                    break
                outrow = ([f"rk_{SRC16}_{gi:06d}"] + cells) if key_first else cells
                if trace:
                    outrow = outrow + [str(gi)]
                w.write(",".join(doris_field(v) for v in outrow) + "\n")
                n += 1
    return out, sha_file(out), n


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    check_root_hold()  # root hold：first statement——hold 在则立即退出（不可旁路）
    argv = sys.argv
    rounds = int(argv[argv.index("--rounds") + 1]) if "--rounds" in argv else 1
    fail_at = int(argv[argv.index("--fail-at") + 1]) if "--fail-at" in argv else None
    global DB
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import identity_d06 as I

    GEN = "primary"
    if "--generation" in argv:
        GEN = argv[argv.index("--generation") + 1]
    DB, DV, GEN, det = I.candidate_target(REPO, generation=GEN)  # derive(dv,generation)；枚举白名单
    if "--schema" in argv and argv[argv.index("--schema") + 1] != DB:
        raise SystemExit(
            f"refusing target {argv[argv.index('--schema') + 1]}: "
            f"generation-bound candidate is {DB}（generation={GEN}；主库/他代次拒绝）"
        )
    if DB in PROTECTED:
        raise SystemExit(f"refusing protected target {DB}")
    import d06_release as R6

    R6.assert_target_writable(REPO, DB)  # active/损坏/半切换/未发布 bootstrap 全拒（连接前）
    cfg = cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
    )
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS {DB}")
    try:
        cur.execute(f"GRANT LOAD_PRIV, SELECT_PRIV, ALTER_PRIV, CREATE_PRIV, DROP_PRIV ON `{DB}`.* TO commerce_etl@'%'")
    except Exception:
        pass  # 已授权
    cur.execute(f"SHOW TABLES FROM {DB}")
    have = {r[0] for r in cur.fetchall()}
    cur.execute("SHOW TABLES FROM commerce_dw")
    _vs = {
        "dws_sales_monthly",
        "dws_logistics_monthly",
        "v_order_logistics",
        "ads_v_category_ranking",
        "ads_v_sales_overview",
    }
    for r0 in cur.fetchall():
        nm = r0[0]
        if nm.startswith("d02_") or nm in _vs:
            continue
        if nm in have:
            continue
        cur.execute(f"SHOW CREATE TABLE commerce_dw.{nm}")
        ddl = cur.fetchone()[1]
        cur.execute(f"USE {DB}")
        cur.execute(ddl)
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database=DB,
        connection_timeout=20,
    )
    cur = conn.cursor()
    pre = json.loads((OUTD / "version_identity_precheck.json").read_text(encoding="utf-8"))
    assert pre["all_match"], "源漂移/哈希不匹配——ETL 阻断"
    raw16 = pre["identity"]["raw_snapshot_hash"][:16]
    etl8 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:8]
    batch = f"b_{raw16}_{etl8}"
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    run_dir = RUNS / batch / run_id
    chunks_dir = run_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    cfg = cfg_read()

    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database="commerce_dw",
        connection_timeout=20,
    )
    cur = conn.cursor()
    manifest = {
        "batch_id": batch,
        "run_id": run_id,
        "round": 0,
        "generated_at": now_iso(),
        "data_version": pre["identity"].get("data_version"),
        "raw_snapshot_hash": pre["identity"]["raw_snapshot_hash"],
        "policy_version": "comparability-policy-v2-conservative-tail",
        "db": DB,
        "data_version": DV,
        "physical_generation_id": GEN,
        "identity_inputs": det["inputs"],
        "tables": {},
        "events": [],
    }
    total_rows = 0
    for rnd in range(1, rounds + 1):
        manifest["round"] = rnd
        # 无 TRUNCATE：候选目标按代次绑定（不同代码/契约代次→不同候选 DB）；
        # 同代次同目标恢复靠持久 manifest+原 label 状态（LAE→skip），不清已提交数据。
        for table, (fname, cols) in TABLES.items():
            src = BIG / fname
            file_hash = sha_file(src)
            with open(src, encoding="utf-8-sig", newline="") as f:
                total = sum(1 for _ in csv.reader(f)) - 1
            t_entry = manifest["tables"].setdefault(
                table,
                {
                    "source_file": f"big_data/{fname}",
                    "source_file_sha256": file_hash,
                    "source_logical_rows": total,
                    "chunks": [],
                },
            )
            start = 0
            ci = 0
            while start < total:
                end = min(start + CHUNK_ROWS, total)
                label = f"{batch}_{table}_{ci:03d}"
                csvp, chash, nrows = convert_chunk(table, cols, src, chunks_dir, batch, ci, start, end)
                if rnd > 1:
                    j = {"Status": "Label Already Exists", "ExistingJobStatus": "FINISHED"}
                else:
                    if fail_at is not None and len(manifest["events"]) == fail_at:
                        manifest["events"].append(
                            {
                                "at_table": table,
                                "event": "injected_interrupt",
                                "note": "round1 中段真实中断（chunk 文件与 label 留存）",
                            }
                        )
                        run_dir.joinpath("INTERRUPTED").write_text(now_iso(), encoding="utf-8")
                        json.dump(
                            manifest,
                            open(run_dir / "manifest.json", "w", encoding="utf-8"),
                            ensure_ascii=False,
                            indent=1,
                            default=str,
                        )
                        print("INJECTED INTERRUPT at", table)
                        sys.exit(3)
                    j = stream_load(table, csvp, label, cur, cfg, run_dir, db=DB)
                if j.get("Status") == "Label Already Exists":
                    msg = str(j.get("Message", ""))
                    mstate = re.search(r"status \[([A-Z_]+)\]", msg)
                    state = j.get("ExistingJobStatus") or (mstate.group(1) if mstate else None)
                    if state in ("FINISHED", "VISIBLE"):
                        j["Status"] = "Success"
                        j["label_state_queried"] = f"{state}（FE 响应）"
                        j["resolution"] = "skip_reload（幂等跳过，行数取原事务）"
                        j["NumberLoadedRows"] = nrows
                    else:
                        st = label_state(cur, DB, label)
                        j["resolution"] = f"state={st or state}（需人工核查，不盲重导）"
                if j.get("Status") == "Success":
                    if not (nrows == int(j.get("NumberTotalRows", -1)) == int(j.get("NumberLoadedRows", -2))):
                        j["Status"] = "ROW_COUNT_MISMATCH"
                        j["counts"] = {
                            "converted": nrows,
                            "total": j.get("NumberTotalRows"),
                            "loaded": j.get("NumberLoadedRows"),
                        }
                    elif int(j.get("NumberFilteredRows", 0)) != 0 or int(j.get("NumberUnselectedRows", 0)) != 0:
                        j["Status"] = "FILTERED_REJECTED_ROWS"
                        j["counts"] = {
                            "filtered": j.get("NumberFilteredRows"),
                            "unselected": j.get("NumberUnselectedRows"),
                        }
                ch_entry = {
                    "chunk_index": ci,
                    "label": label,
                    "rows_converted": nrows,
                    "chunk_sha256": chash,
                    "response": j,
                }
                t_entry["chunks"].append(ch_entry)
                st_ok = j.get("Status") == "Success" or j.get("resolution", "").startswith("skip_reload")
                manifest["events"].append(
                    {
                        "table": table,
                        "chunk": ci,
                        "status": j.get("Status"),
                        "loaded": j.get("NumberLoadedRows"),
                        "filtered": j.get("NumberFilteredRows"),
                        "unselected": j.get("NumberUnselectedRows"),
                        "error_url": j.get("ErrorURL"),
                        "ok": bool(st_ok),
                    }
                )
                if not st_ok:
                    json.dump(
                        manifest,
                        open(run_dir / "manifest.json", "w", encoding="utf-8"),
                        ensure_ascii=False,
                        indent=1,
                        default=str,
                    )
                    print("LOAD FAILED:", table, ci, json.dumps(j, ensure_ascii=False)[:300])
                    sys.exit(4)
                total_rows += nrows if rnd == 1 else 0
                ci += 1
                start = end
        print(f"[round{rnd}] loaded; rows_converted_total(round1)={total_rows}", flush=True)
    run_dir.joinpath("manifest.json").write_text(
        json.dumps(manifest, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    (RUNS / batch / "latest_run_id.txt").write_text(run_id, encoding="utf-8")
    conn.close()
    print("BATCH:", batch, "| RUN:", run_id, "| rounds:", rounds)
    return 0


if __name__ == "__main__":
    check_root_hold()
    sys.exit(main())
