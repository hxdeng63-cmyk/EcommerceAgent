"""U3-01 SQL 指纹补证辅助（只读；真实 Doris 回放；不启动/停止任何服务）。

背景：原 evaluation/unified/u3_01_real_e2e.py 的 sql_fingerprints 对「键名含 sql 的字符串」
一律再做 SHA-256，遇到 report 内既存指纹 token（stats.monthly.executions[i].sql_sha256）
时得到 hash-of-hash，不能当 SQL 文本指纹。本脚本区分并分别命名四类值：

- sql_template_sha256       受控模板常量原文的 SHA-256（services/monthly_analysis.py 的 SQL_* 常量）；
- executed_statement_sha256 模板经固定参数渲染后的语句文本 SHA-256——即生产链路
                            MonthlyAnalyzer._run 传入 execute_approved、并由
                            doris_client.execute_approved 以 cur.execute(sql) 发往 Doris 的
                            同一字符串（无绑定参数，参数在渲染期内联）；
- original_report_sql_token 原 report.json 内既存的 sql_sha256（= 生产期对渲染语句文本
                            的 SHA-256，见 SOURCE_SEMANTICS）；
- wrong_outer_double_hash   原 e2e/证据清单对该 token 再哈希得到的值（语义错误，仅作订正对照）。

用法：
  python evaluation/unified/u3_01_sql_evidence.py <out_dir> <task_report.json>[,<task_report.json>...]
每次运行写独立目录；凭据不读取明文、不打印（仅记录只读连接目标 host:port 与账户名哈希）。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SOURCE_SEMANTICS = [
    # (path, 意义)
    (
        "services/monthly_analysis.py",
        'SQL_* 受控模板常量；answer() 以 `SQL_X % {"a": "\'YYYY-MM\'"}` 渲染；'
        "_run(result, sql) 把同一 sql 传 execute_approved 并存入 executions[].sql",
    ),
    (
        "services/doris_client.py",
        "execute_approved(sql)：guard→版本快照→app 只读账户 mysql.connector 连接→"
        "cur.execute(sql)（无绑定参数）→fetchmany(row_cap+1)→版本快照比对",
    ),
    (
        "services/commerce_facade.py",
        "_sha_text(t)=sha256(t.encode('utf-8'))；_monthly_analysis_payload 对 executions[].sql "
        "取 _sha_text 写入 stats.monthly.executions[].sql_sha256",
    ),
    ("agent/commerce/nodes.py", "sql_node（monthly_ops）：同一 cf._sha_text(x.get('sql')) 写入 step payload"),
    (
        "agent/unified/catalog_ext.py",
        "register_authorized_extensions()：会话路径注册已授权目录扩展键（month_overview_2018_07 等）",
    ),
]
TEMPLATE_BY_INTENT = {"month_overview": "SQL_MONTH_OVERVIEW", "late_rate_month": "SQL_LATE_MONTH"}
METRIC_COLUMN = {
    "m01_monthly_goods_revenue_delivered_brl": ("revenue", Decimal("0.01")),
    "m02_valid_delivered_orders": ("orders", Decimal("1")),
    "m04_avg_order_value_delivered_brl": ("avg_order_value", None),
    "m13_delivery_late_rate_naturaldays": ("late_rate_raw", None),
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


class _CursorProxy:
    def __init__(self, cur, sink: list):
        self._cur, self._sink = cur, sink

    def execute(self, sql, *args, **kwargs):
        self._sink.append(
            {"sql_text": sql, "bind_args": [repr(a)[:200] for a in args], "bind_kwargs": sorted(kwargs.keys())}
        )
        return self._cur.execute(sql, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._cur, name)


class _ConnProxy:
    def __init__(self, conn, sink: list):
        self._conn, self._sink = conn, sink

    def cursor(self, *a, **kw):
        return _CursorProxy(self._conn.cursor(*a, **kw), self._sink)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def observe_connection(sink: list):
    """包装 mysql.connector.connect（真实连接原样透传；仅记录实际发往数据库的语句）。"""
    import mysql.connector

    real = mysql.connector.connect

    def patched(*a, **kw):
        non_user = {k: v for k, v in kw.items() if "password" not in k.lower()}
        sink.append(
            {
                "connect_kwargs_without_secret": {
                    k: (v if k != "user" else "sha256(user)[:12]=" + sha(str(v).encode())[:12])
                    for k, v in non_user.items()
                }
            }
        )
        return _ConnProxy(real(*a, **kw), sink)

    return real, patched


def replay(report_path: Path, out: Path, tag: str) -> dict:
    import monthly_analysis as ma
    import mysql.connector
    from doris_client import _read_app_cfg  # 只读连接目标（不输出凭据）

    raw = report_path.read_bytes()
    rep = json.loads(raw.decode("utf-8"))
    task_dir = report_path.parent
    plan = json.loads((task_dir / "plan.json").read_text(encoding="utf-8"))
    key = plan["params"]["d07_question_key"]
    q = ma.QUESTION_CATALOG[key]
    fixed = rep["stats"]["monthly"]["fixed_params"]
    if dict(q["params"]) != dict(fixed):
        raise RuntimeError(f"{tag}: 目录键参数 {q['params']} 与 report fixed_params {fixed} 不一致")
    tpl_name = TEMPLATE_BY_INTENT[q["intent"]]
    template = getattr(ma, tpl_name)
    a = ma._ym(fixed["a"])
    rendered = template % {"a": f"'{a}'"}  # 与 MonthlyAnalyzer.answer 同一渲染表达式
    ex0 = rep["stats"]["monthly"]["executions"][0]
    token = ex0["sql_sha256"]

    rec = {
        "tag": tag,
        "task_id": rep["task_id"],
        "conversation_dir": task_dir.parents[1].name,
        "report_path": report_path.relative_to(REPO).as_posix(),
        "report_sha256": sha(raw),
        "plan_path": (task_dir / "plan.json").relative_to(REPO).as_posix(),
        "question_key": key,
        "intent": q["intent"],
        "fixed_params": fixed,
        "replay_kind": "present_readonly_replay_not_original_bytes",
        "note": "原始运行未保存 SQL 全文（report 仅存指纹）；本记录为现在按同一目录键/模板/参数"
        "重建并真实回放的语句，不称为恢复旧 SQL 原字节。",
        "sql_template_name": tpl_name,
        "sql_template_text": template,
        "sql_template_sha256": sha_text(template),
        "rebuilt_statement_text": rendered,
        "rebuilt_statement_sha256": sha_text(rendered),
        "original_report_sql_token": token,
        "rebuilt_statement_matches_report_token": sha_text(rendered) == token,
        "wrong_outer_double_hash": sha_text(token),
        "bound_params": "无（mysql-connector cur.execute(sql) 不带参数；月份在渲染期内联）",
    }

    # ---- 真实只读回放：生产同一入口 MonthlyAnalyzer().answer(key)，经连接代理记录实际发送语句 ----
    # 生产路径在 ConversationSession/UnifiedRuntime 构造期经 catalog_ext 注册已授权目录扩展键
    # （如 month_overview_2018_07）；回放前执行同一注册（幂等），否则目录键不存在。
    from agent.unified import catalog_ext

    catalog_ext.register_authorized_extensions()
    if key not in ma.QUESTION_CATALOG:
        raise RuntimeError(f"{tag}: 目录键 {key} 未注册")
    sink: list = []
    real_connect, patched = observe_connection(sink)
    mysql.connector.connect = patched
    t0 = time.time()
    try:
        res = ma.MonthlyAnalyzer().answer(key)
    finally:
        mysql.connector.connect = real_connect
    elapsed = round(time.time() - t0, 3)
    cfg = _read_app_cfg()
    sent = [s for s in sink if "sql_text" in s]
    rec["replay"] = {
        "command": f".venv/Scripts/python.exe -X utf8 evaluation/unified/u3_01_sql_evidence.py <out_dir> {rec['report_path']}",
        "entry": "services/monthly_analysis.py::MonthlyAnalyzer.answer(key) → doris_client.execute_approved(sql)",
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": elapsed,
        "connection_target_without_secret": {
            "host": cfg["DORIS_HOST"],
            "port": int(cfg["DORIS_QUERY_PORT"]),
            "user_sha256_12": sha(str(cfg["DORIS_APP_USER"]).encode())[:12],
            "note": "现有只读 app 账户；凭据未读取明文入报告",
        },
        "statements_sent": sent,
        "executions": len(res.executions),
        "result_columns": res.executions[0]["columns"],
        "result_rows": res.executions[0]["rows"],
        "guard": res.executions[0]["guard"],
        "versions": res.versions,
        "model_invoked": res.model_invoked,
    }
    sent_sqls = [s["sql_text"] for s in sent]
    rec["executed_statement_sha256"] = sorted({sha_text(s) for s in sent_sqls})
    rec["executed_statement_equals_rebuilt"] = sent_sqls == [rendered]
    rec["executed_statement_sha256_matches_report_token"] = rec["executed_statement_sha256"] == [token]

    # ---- Decimal 对照原报告（M01/M02/M04 等） ----
    cols = ex0["columns"]
    cmp = []
    for mid, (col, qnt) in METRIC_COLUMN.items():
        if col not in cols or mid not in rep["stats"]["monthly"]["metrics_used"]:
            continue
        i = cols.index(col)
        rc = res.executions[0]["columns"].index(col)
        for r_i, row in enumerate(ex0["rows"]):
            orig = Decimal(str(row[i]))
            now = Decimal(str(res.executions[0]["rows"][r_i][rc]))
            same_q = (orig.quantize(qnt) == now.quantize(qnt)) if qnt else (orig == now)
            cmp.append(
                {
                    "metric_id": mid,
                    "column": col,
                    "row": r_i,
                    "ym": row[cols.index("ym")],
                    "original_report_value": str(orig),
                    "replay_value": str(now),
                    "decimal_equal": orig == now,
                    "equal_at_metric_display_precision": bool(same_q),
                    "display_quantum": str(qnt) if qnt else "exact",
                }
            )
    rec["value_comparison"] = cmp
    rec["all_values_match"] = all(c["equal_at_metric_display_precision"] for c in cmp) and bool(cmp)
    return rec


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)  # 每次独立新目录，不覆盖
    reports = [Path(p) for p in sys.argv[2].split(",")]
    binds = []
    for rel, _ in SOURCE_SEMANTICS:
        p = REPO / rel
        binds.append(
            {
                "path": rel,
                "sha256": sha(p.read_bytes()),
                "lines_with_sql_semantics": sorted(
                    {
                        i + 1
                        for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"))
                        if (
                            "sql_sha256" in ln
                            or "def _sha_text" in ln
                            or "def execute_approved" in ln
                            or "def _run" in ln
                            or "cur.execute(sql)" in ln
                            or "SQL_MONTH_OVERVIEW %" in ln
                            or "SQL_LATE_MONTH %" in ln
                        )
                    }
                ),
            }
        )
    for rel in ("evaluation/unified/u3_01_sql_evidence.py", "knowledge/generated/d07/d07_metrics_registry.json"):
        binds.append(
            {
                "path": rel,
                "sha256": sha((REPO / rel).read_bytes()),
                "role": "helper" if rel.endswith(".py") else "registry",
            }
        )
    replays = []
    for i, rp in enumerate(reports):
        tag = f"replay_{i + 1}_" + rp.parent.name
        d = out / tag
        d.mkdir()
        try:
            rec = replay(rp.resolve(), d, tag)
        except Exception as e:  # noqa: BLE001 — 失败照存
            rec = {"tag": tag, "report_path": str(rp), "error": f"{type(e).__name__}: {str(e)[:200]}"}
        (d / "replay.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        replays.append(
            {k: v for k, v in rec.items() if k not in ("sql_template_text", "rebuilt_statement_text", "replay")}
        )
        print(
            tag,
            "token_match=",
            rec.get("rebuilt_statement_matches_report_token"),
            "exec_match=",
            rec.get("executed_statement_sha256_matches_report_token"),
            "values=",
            rec.get("all_values_match"),
            rec.get("error") or "",
        )
    result = {
        "kind": "u3_01_sql_corrective_replays",
        "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_binding": binds,
        "semantics": SOURCE_SEMANTICS,
        "replays": replays,
        "script_sha256": sha(Path(__file__).read_bytes()),
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
