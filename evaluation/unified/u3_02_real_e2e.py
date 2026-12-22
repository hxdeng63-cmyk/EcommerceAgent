"""U3-02（MT-04）真实端到端取证：默认 API 两轮原题 / 同语义重复 / 第三类 / 交换顺序 /
默认页面两次发送 / 独立只读 SQL 集合核验 / SQL 指纹（文本/模板/token 分列）。

运行前提：8774 已按 output/u3_02/** 数据面启动。本脚本不启停服务、不发 mock。
用法：python evaluation/unified/u3_02_real_e2e.py <out_dir> <phase>   phase∈bind|api|page|verify
会话根：环境变量 U3_02_CONVERSATIONS_ROOT（默认 output/u3_02/conversations）。
每次运行写独立新目录（已存在则拒绝），不覆盖旧原件。
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BASE = "http://127.0.0.1:8774"
CONV_ROOT = Path(os.environ.get("U3_02_CONVERSATIONS_ROOT", "output/u3_02/conversations")).resolve()
T1 = "钟表礼品类（watches_gifts）的订单差评率是多少？"
T2 = "把美妆健康类（health_beauty）也加进来一起算。"
T2_DUP = "把美妆健康类（health_beauty）也加进来。"
T3 = "再把家具装饰类（furniture_decor）也加进来一起算。"
B1 = "美妆健康类（health_beauty）的订单差评率是多少？"
B2 = "把钟表礼品类（watches_gifts）也加进来一起算。"
S1 = "钟表礼品类（watches_gifts）在圣保罗州（SP）2018年6月的订单差评率是多少？"
SOURCES = [
    "services/unified_commerce_adapter.py",
    "agent/unified/context.py",
    "services/unified_fact_guard.py",
    "services/unified_report_projection.py",
    "services/unified_runtime.py",
    "static/unified/app.js",
    "services/sql/m4_stats_cohort.sql",
    "services/m4_doris_client.py",
    "services/doris_client.py",
    "agent/commerce/planner.py",
    "prompt/commerce/planner_system_v3.md",
    "agent/unified/catalog_ext.py",
    "evaluation/unified/u3_02_real_e2e.py",
    "tests/test_u3_02_category_union.py",
]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def http(method, path, payload=None, timeout=260):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8"), round(time.time() - t0, 3)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), round(time.time() - t0, 3)


def save(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def sql_evidence(task_dir: Path, conv: Path, task_id: str) -> dict:
    """cohort 报告的 SQL 三类指纹分列：report 内 sql_refs[].ref 即完整语句文本。"""
    rep_p = task_dir / "report.json"
    raw = rep_p.read_bytes()
    rep = json.loads(raw.decode("utf-8"))
    tpl = (REPO / "services/sql/m4_stats_cohort.sql").read_bytes()
    refs = []
    for r in rep.get("sql_refs") or []:
        text = str(r.get("ref") or "")
        is_sql_text = text.lstrip().upper().startswith("SELECT")  # 否则 ref 本身是模板指纹 token
        refs.append(
            {
                "original_report_sql_token": r.get("sha256"),
                "ref_kind": "sql_text" if is_sql_text else "template_hash_token",
                "report_sql_text_sha256_recomputed": sha(text.encode("utf-8")) if is_sql_text else None,
                "token_equals_sha256_of_report_sql_text": (sha(text.encode("utf-8")) == r.get("sha256"))
                if is_sql_text
                else None,
                "sql_text_chars": len(text) if is_sql_text else None,
                "sql_text_head": text[:300] if is_sql_text else text[:80],
                "bind_params": "无（受控渲染器把品类 IN(...) 内联进语句；cur.execute(sql) 不带参数）",
            }
        )
    return {
        "report_path": rep_p.relative_to(REPO).as_posix(),
        "report_sha256": sha(raw),
        "plan": json.loads((task_dir / "plan.json").read_text(encoding="utf-8")),
        "decision_status": (json.loads((task_dir / "decision.json").read_text(encoding="utf-8")) or {}).get("status"),
        "stats_cohort": (rep.get("stats") or {}).get("cohort"),
        "applied_filters": ((rep.get("stats") or {}).get("_filters") or {}).get("applied"),
        "sql_template_sha256": sha(tpl),
        "sql_refs": refs,
    }


def collect(out: Path, tag: str, conv: str, task_id: str) -> dict:
    task_dir = CONV_ROOT / conv / "tasks" / task_id
    info = {"task_id": task_id, "conversation_id": conv}
    try:
        info.update(sql_evidence(task_dir, CONV_ROOT / conv, task_id))
        (out / f"{tag}.report.json").write_bytes((task_dir / "report.json").read_bytes())
        sysr = CONV_ROOT / conv / "_system"
        for db, table in (
            ("commerce_tasks.sqlite", "commerce_tasks"),
            ("unified_links.sqlite", "unified_capability_calls"),
            ("unified_turns.sqlite", "unified_turns"),
        ):
            c = sqlite3.connect(str(sysr / db))
            c.row_factory = sqlite3.Row
            save(out / f"{tag}.{table}.json", [dict(r) for r in c.execute(f"SELECT * FROM {table}")])
            c.close()
        c = sqlite3.connect(str(sysr / "commerce_events.sqlite"))
        info["events"] = c.execute("SELECT COUNT(*) FROM commerce_events WHERE task_id=?", (task_id,)).fetchone()[0]
        c.close()
    except Exception as e:  # noqa: BLE001
        info["collect_error"] = f"{type(e).__name__}: {e}"
    return info


def numbers(out: dict) -> dict:
    return {
        (r["metric_id"], r.get("component")): r["value"] for r in (out.get("guard") or {}).get("core_numbers") or []
    }


def api_turn(out: Path, tag: str, payload: dict, log: list, cache_ok=True):
    saved, meta_p, req_p = (
        out / f"api.{tag}.response.raw.json",
        out / f"api.{tag}.meta.json",
        out / f"api.{tag}.request.json",
    )
    if saved.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        if not cache_ok or not (
            req_p.is_file()
            and meta.get("request") == payload
            and meta.get("http_status") == 200
            and meta.get("response_sha256") == sha(saved.read_bytes())
        ):
            raise RuntimeError(f"{tag}: 缓存原件与请求身份/HTTP 状态不符，拒绝冒充续采")
        log.append({"tag": tag, "http": 200, "replayed_from_disk": True})
        print(tag, "replayed-from-disk（非新实测）")
        return json.loads(saved.read_text(encoding="utf-8"))
    st, body, lat = http("POST", "/api/unified/ask", payload)
    req_p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    saved.write_text(body, encoding="utf-8")
    save(
        meta_p,
        {
            "request": payload,
            "http_status": st,
            "latency_s": lat,
            "response_sha256": sha(saved.read_bytes()),
            "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    )
    j = json.loads(body)
    log.append({"tag": tag, "http": st, "latency_s": lat, "replayed_from_disk": False})
    print(
        tag,
        st,
        lat,
        "s",
        j.get("state"),
        (j.get("context") or {}).get("action"),
        (j.get("context") or {}).get("explicit_filters"),
    )
    return j


def run_api(out: Path) -> dict:
    log: list = []
    res = {"phase": "api", "requests": log, "turns": {}}
    a1 = api_turn(out, "A1", {"query": T1}, log)  # 默认契约、无 thread_id
    ta = a1["thread_id"]
    a2 = api_turn(out, "A2", {"query": T2, "thread_id": ta}, log)
    a3 = api_turn(out, "A3", {"query": T2_DUP, "thread_id": ta}, log)
    a4 = api_turn(out, "A4", {"query": T3, "thread_id": ta}, log)
    b1 = api_turn(out, "B1", {"query": B1}, log)
    b2 = api_turn(out, "B2", {"query": B2, "thread_id": b1["thread_id"]}, log)
    # 既有 states/months 限定（物流链原有能力；非新增支持）：scope 必须完整携带
    s1 = api_turn(out, "S1", {"query": S1}, log)
    for tag, o in (("A1", a1), ("A2", a2), ("A3", a3), ("A4", a4), ("B1", b1), ("B2", b2), ("S1", s1)):
        ctx = o.get("context") or {}
        item = {
            "thread_id": o.get("thread_id"),
            "conversation_id": o.get("conversation_id"),
            "raw": ctx.get("raw_question"),
            "resolved": ctx.get("resolved_question"),
            "action": ctx.get("action"),
            "explicit_filters": ctx.get("explicit_filters"),
            "inherited_filters": ctx.get("inherited_filters"),
            "state": o.get("state"),
            "task_id": o.get("task_id"),
            "outcome": o.get("outcome"),
            "error": o.get("error"),
            "error_code_masked": None,
            "guard_status": (o.get("guard") or {}).get("status"),
            "unavailable": (o.get("guard") or {}).get("unavailable"),
            "core_numbers": (o.get("guard") or {}).get("core_numbers"),
            "cohort_projection": o.get("cohort_projection"),
        }
        if o.get("task_id"):
            ev = collect(out, tag, o["conversation_id"], o["task_id"])
            item["evidence"] = {
                k: ev.get(k)
                for k in ("report_sha256", "decision_status", "events", "sql_template_sha256", "collect_error")
            }
            item["report_sql"] = ev.get("sql_refs")
            item["plan"] = ev.get("plan")
            item["stats_cohort"] = ev.get("stats_cohort")
        res["turns"][tag] = item
    conv = a1["conversation_id"]
    c = sqlite3.connect(str(CONV_ROOT / conv / "_system/commerce_tasks.sqlite"))
    res["thread_A_task_rows"] = [tuple(r) for r in c.execute("SELECT task_id, state FROM commerce_tasks")]
    c.close()
    convb = b1["conversation_id"]
    c = sqlite3.connect(str(CONV_ROOT / convb / "_system/commerce_tasks.sqlite"))
    res["thread_B_task_rows"] = [tuple(r) for r in c.execute("SELECT task_id, state FROM commerce_tasks")]
    c.close()
    res["isolated"] = conv != convb and ta != b1["thread_id"]
    return res


def run_page(out: Path) -> dict:
    from playwright.sync_api import sync_playwright

    rec = {
        "phase": "page",
        "browser": "system Python312 playwright chromium headless",
        "requests": [],
        "selects_touched": False,
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 1500})
        reqs = []
        page.on("request", lambda r: reqs.append(r) if "/api/unified/ask" in r.url else None)
        page.goto(BASE + "/unified", wait_until="load")
        rec["defaults"] = page.evaluate(
            "() => ({capability: document.querySelector('#capability').value,"
            " mode: document.querySelector('#mode').value})"
        )
        # 显式新建会话：页面会自动选中服务端最近会话（v2 首次页面尝试因此续接了
        # 月份限定会话并正确继承 2018-06）；本项页面取证要求全新会话的两轮原题。
        # 只点「新建会话」，不改 mode/capability。
        page.click("#new-conv")
        rec["new_conv_clicked"] = True
        for i, q in enumerate((T1, T2), 1):
            page.fill("#input", q)
            with page.expect_response(lambda r: "/api/unified/ask/async" in r.url, timeout=60000) as ri:
                page.click("#send")
            acc = ri.value.json()
            rec["requests"].append(
                {
                    "turn": i,
                    "method": reqs[-1].method,
                    "url": reqs[-1].url,
                    "post_data": json.loads(reqs[-1].post_data),
                    "accepted": acc,
                }
            )
            deadline = time.time() + 240
            while time.time() < deadline:
                _, body, _ = http("GET", f"/api/unified/ui/submission/{acc['submission_ref']}")
                sub = json.loads(body)
                if sub.get("status") in ("resolved", "error"):
                    break
                time.sleep(1)
            save(out / f"page.turn{i}.submission.json", sub)
            rec["requests"][-1]["submission"] = {
                k: sub.get(k)
                for k in (
                    "status",
                    "turn_index",
                    "task_id",
                    "turn_state",
                    "capability_effective",
                    "guard_status",
                    "core_numbers",
                    "error",
                )
            }
            if sub.get("task_id"):
                ev = collect(out, f"page.turn{i}", acc["conversation_id"], sub["task_id"])
                rec["requests"][-1]["evidence"] = {
                    k: ev.get(k) for k in ("report_sha256", "decision_status", "sql_template_sha256")
                }
                rec["requests"][-1]["report_sql"] = ev.get("sql_refs")
            page.wait_for_timeout(2500)
        page.wait_for_function("() => document.querySelectorAll('.turn .facts table').length >= 1", timeout=30000)
        rec["facts_text"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.turn .facts')).map(e => e.innerText)"
        )
        rec["meta_text"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.turn .meta')).map(e => e.innerText)"
        )
        page.screenshot(path=str(out / "page.after.png"), full_page=True)
        browser.close()
    return rec


def _sent(sql_list: list):
    import mysql.connector

    real = mysql.connector.connect

    class Cur:
        def __init__(self, c):
            self.c = c

        def execute(self, sql, *a, **k):
            sql_list.append({"sql_text": sql, "bind_args": [repr(x)[:80] for x in a]})
            return self.c.execute(sql, *a, **k)

        def __getattr__(self, n):
            return getattr(self.c, n)

    class Conn:
        def __init__(self, c):
            self.c = c

        def cursor(self, *a, **k):
            return Cur(self.c.cursor(*a, **k))

        def __getattr__(self, n):
            return getattr(self.c, n)

    def patched(*a, **kw):
        return Conn(real(*a, **kw))

    mysql.connector.connect = patched
    return real


def independent_sql(cats_sets: list, pair: tuple) -> dict:
    """独立只读 SQL（与受控模板不同写法：IN 子查询 / 显式交集），经既有只读入口执行。"""
    import mysql.connector
    from doris_client import _read_app_cfg
    from m4_doris_client import execute_m4

    sent: list = []
    real = _sent(sent)
    tpl = (
        "SELECT COUNT(*) AS population, SUM(o.score_rated) AS rated, "
        "SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) AS bad "
        "FROM commerce_dw.m4_v_order_scope o WHERE o.is_delivered = 1 {cl} LIMIT 2"
    )

    def mem(c):
        return f"o.order_id IN (SELECT m.order_id FROM commerce_dw.m4_v_category_member m WHERE m.category = '{c}')"

    queries = {}
    for cats in cats_sets:
        # 括号必须包住 OR 组（AND 优先级高于 OR；否则第二个条件会绕过 is_delivered）
        queries["+".join(cats)] = tpl.format(cl="AND (" + " OR ".join(mem(c) for c in cats) + ")")
    queries["intersection"] = tpl.format(cl=f"AND {mem(pair[0])} AND {mem(pair[1])}")
    out = {}
    try:
        for name, sql in queries.items():
            r = execute_m4(sql, row_cap=10)
            row = r["rows"][0]
            pop, rated, bad = (int(Decimal(str(row[0]))), int(Decimal(str(row[1]))), int(Decimal(str(row[2]))))
            out[name] = {
                "population": pop,
                "rated": rated,
                "bad": bad,
                "m16_rate_4dp": str(
                    (Decimal(bad) / Decimal(rated)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                ),
                "guard": r["guard"],
                "sql_text": sql,
                "executed_statement_sha256": sha(sql.encode("utf-8")),
            }
    finally:
        mysql.connector.connect = real
    cfg = _read_app_cfg()
    return {
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "entry": "m4_doris_client.execute_m4（M4 视图白名单；只读 app 账户）",
        "connection_target_without_secret": {"host": cfg["DORIS_HOST"], "port": int(cfg["DORIS_QUERY_PORT"])},
        "statements_actually_sent": sent,
        "results": out,
        "sql_template_sha256_of_production_template": sha((REPO / "services/sql/m4_stats_cohort.sql").read_bytes()),
    }


def run_verify(out: Path) -> dict:
    from agent.unified import catalog_ext

    catalog_ext.register_authorized_extensions()
    api = json.loads((out.parent / "api" / "api.result.json").read_text(encoding="utf-8"))
    T = api["turns"]
    ind = independent_sql(
        [
            ["watches_gifts"],
            ["health_beauty"],
            ["health_beauty", "watches_gifts"],
            ["furniture_decor", "health_beauty", "watches_gifts"],
        ],
        ("watches_gifts", "health_beauty"),
    )

    def n(tag):
        return {(r["metric_id"], r.get("component")): r["value"] for r in (T[tag].get("core_numbers") or [])}

    def pop_rated_bad(tag):
        m = n(tag)
        return (
            int(m[("cohort_delivered_valid_orders", None)]),
            int(m[("m16_order_bad_review_rate", "denominator")]),
            int(m[("m16_order_bad_review_rate", "numerator")]),
            m[("m16_order_bad_review_rate", None)],
        )

    R = ind["results"]
    checks = {
        "T1_single_matches_independent_sql": pop_rated_bad("A1")[:3]
        == tuple(R["watches_gifts"][k] for k in ("population", "rated", "bad"))
        and pop_rated_bad("A1")[3] == R["watches_gifts"]["m16_rate_4dp"],
        "T2_union_matches_independent_sql": pop_rated_bad("A2")[:3]
        == tuple(R["health_beauty+watches_gifts"][k] for k in ("population", "rated", "bad"))
        and pop_rated_bad("A2")[3] == R["health_beauty+watches_gifts"]["m16_rate_4dp"],
        "B2_union_equals_A2_union": pop_rated_bad("B2") == pop_rated_bad("A2"),
        "T3_third_category_matches_independent_sql": pop_rated_bad("A4")[:3]
        == tuple(R["furniture_decor+health_beauty+watches_gifts"][k] for k in ("population", "rated", "bad")),
        "union_is_order_dedup_not_sum": R["health_beauty+watches_gifts"]["population"]
        == R["watches_gifts"]["population"] + R["health_beauty"]["population"] - R["intersection"]["population"],
        "union_14139_and_intersection_3": R["health_beauty+watches_gifts"]["population"] == 14139
        and R["intersection"]["population"] == 3,
        "m16_denominator_is_rated_not_population": all(
            pop_rated_bad(t)[1] == pop_rated_bad(t)[0] - int(n(t)[("unrated_orders", None)])
            and pop_rated_bad(t)[1] != pop_rated_bad(t)[0]
            for t in ("A1", "A2", "A4")
        ),
        "same_semantic_request_reuses_task": T["A3"]["task_id"] == T["A2"]["task_id"]
        and T["A3"]["outcome"] == "dedup_existing",
        "thread_A_has_three_tasks": len(api["thread_A_task_rows"]) == 3,
        "thread_isolated": api["isolated"],
        "all_succeeded_published": all(
            T[t]["state"] == "succeeded" and T[t]["guard_status"] == "published"
            for t in ("A1", "A2", "A3", "A4", "B1", "B2")
        ),
        "m02_not_used_for_population": all(("m02_valid_delivered_orders", None) not in n(t) for t in T),
        "report_sql_token_is_sha256_of_sql_text": all(
            ref["token_equals_sha256_of_report_sql_text"] is True
            for t in T
            for ref in (T[t].get("report_sql") or [])
            if ref["ref_kind"] == "sql_text"
        ),
        "S1_scope_complete_or_honest_non_ready": (
            (
                T["S1"].get("core_numbers")
                and all(
                    r["filters"].get("states") == ["SP"] and r["filters"].get("period") == "2018-06"
                    for r in T["S1"]["core_numbers"]
                )
            )
            if T["S1"].get("state") == "succeeded"
            else True
        ),
        "each_report_has_cohort_sql_text": all(
            any(ref["ref_kind"] == "sql_text" for ref in (T[t].get("report_sql") or [])) for t in T
        ),
    }
    # 页面轮次的报告/SQL 证据（只读补采；不重发页面请求）
    page_dirs = sorted(out.parent.glob("page*"))
    page_p = (page_dirs[-1] if page_dirs else out.parent / "page") / "page.result.json"
    page_ev = []
    if page_p.is_file():
        pg = json.loads(page_p.read_text(encoding="utf-8"))
        for i, r in enumerate(pg.get("requests") or [], 1):
            sub = r.get("submission") or {}
            acc = r.get("accepted") or {}
            if sub.get("task_id"):
                ev = collect(out, f"page.turn{i}", acc.get("conversation_id"), sub["task_id"])
                page_ev.append(
                    {
                        "turn": i,
                        "task_id": sub["task_id"],
                        "report_sha256": ev.get("report_sha256"),
                        "events": ev.get("events"),
                        "sql_template_sha256": ev.get("sql_template_sha256"),
                        "stats_cohort": ev.get("stats_cohort"),
                        "sql_refs": ev.get("sql_refs"),
                        "plan": ev.get("plan"),
                        "core_numbers": sub.get("core_numbers"),
                        "error": ev.get("collect_error"),
                    }
                )
    pv = (pg["requests"][1]["submission"]["core_numbers"] if page_ev else []) or []
    page_ok = (
        page_ev
        and len(page_ev) == 2
        and all(e.get("report_sha256") for e in page_ev)
        and all(
            ref["token_equals_sha256_of_report_sql_text"] is True
            for e in page_ev
            for ref in (e.get("sql_refs") or [])
            if ref["ref_kind"] == "sql_text"
        )
    )
    checks["page_two_turns_evidence_collected"] = bool(page_ok)
    checks["page_turn2_union_numbers_equal_api"] = {(r["metric_id"], r.get("component")): r["value"] for r in pv} == n(
        "A2"
    )
    return {
        "phase": "verify",
        "independent_sql": ind,
        "api_numbers": {t: [{"metric_id": k[0], "component": k[1], "value": v} for k, v in n(t).items()] for t in T},
        "page_evidence": page_ev,
        "page_dir_used": str(page_p.parent.name),
        "checks": checks,
        "all_checks_ok": all(checks.values()),
    }


def main() -> int:
    out = Path(sys.argv[1])
    # 防覆盖：默认拒绝已存在目录；U3_RESUME=1 仅用于从磁盘原件续采（不重发请求）
    out.mkdir(parents=True, exist_ok=(os.environ.get("U3_RESUME") == "1"))
    phase = sys.argv[2]
    _, hb, _ = http("GET", "/healthz")
    (out / "healthz.json").write_text(hb, encoding="utf-8")
    if phase == "bind":
        save(
            out / "source_bind.json",
            {
                "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "files": [{"path": p, "sha256": sha((REPO / p).read_bytes())} for p in SOURCES],
            },
        )
        print("bound", len(SOURCES))
        return 0
    ok = True
    try:
        if phase == "api":
            save(out / "api.result.json", run_api(out))
        elif phase == "page":
            save(out / "page.result.json", run_page(out))
        elif phase == "verify":
            save(out / "verify.result.json", run_verify(out))
    except Exception as e:  # noqa: BLE001
        ok = False
        save(out / f"{phase}.error.json", {"error": f"{type(e).__name__}: {e}"})
        print("ERROR", type(e).__name__, e)
    print("done ok=", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
