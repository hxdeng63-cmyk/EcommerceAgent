"""U3-03（RT-03 / RT-10）真实端到端取证：默认 API、默认页面、独立只读 SQL 复算、
SQL 指纹三分（语句文本 / 模板 / 报告 token；不做 token 二次哈希）。

运行前提：8774 已按 output/u3_03/** 数据面启动。不启停服务、不发 mock。
用法：python evaluation/unified/u3_03_real_e2e.py <out_dir> <phase>  phase∈bind|api|page|verify
会话根：环境变量 U3_03_CONVERSATIONS_ROOT（默认 output/u3_03/conversations）。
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
CONV_ROOT = Path(os.environ.get("U3_03_CONVERSATIONS_ROOT", "output/u3_03/conversations")).resolve()
Q_TOP = "全期品类销售贡献Top10"
Q_LATE = "2017年11月配送超时情况"
Q_MIX = "2017年11月配送超时情况；另外当时（2018年5-6月）巴西物流有什么行业背景？"
SOURCES = [
    "services/unified_fact_guard.py",
    "services/unified_report_projection.py",
    "services/unified_runtime.py",
    "services/unified_response.py",
    "static/unified/app.js",
    "services/monthly_analysis.py",
    "services/doris_client.py",
    "agent/commerce/planner.py",
    "services/commerce_facade.py",
    "agent/unified/context.py",
    "services/unified_commerce_adapter.py",
    "evaluation/unified/u3_03_real_e2e.py",
    "tests/test_u3_03_rt03_rt10.py",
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


def sql_evidence(task_dir: Path, task_id: str) -> dict:
    """月度链报告：sql_refs/sql_sha256 token=生产期对渲染语句文本的 SHA-256。此处按同一
    目录键模板与参数重建语句文本（不称为恢复旧字节），分别记录：
    sql_template_sha256（模板常量）、rebuilt_statement_text/_sha256、original_report_sql_token。"""
    import monthly_analysis as ma

    rep_p = task_dir / "report.json"
    raw = rep_p.read_bytes()
    rep = json.loads(raw.decode("utf-8"))
    plan = json.loads((task_dir / "plan.json").read_text(encoding="utf-8"))
    key = plan["params"].get("d07_question_key")
    q = ma.QUESTION_CATALOG.get(key) or {}
    tpl_name = {"category_top": "SQL_CATEGORY_FULL", "late_rate_month": "SQL_LATE_MONTH"}.get(q.get("intent"))
    out = {
        "report_path": rep_p.relative_to(REPO).as_posix(),
        "report_sha256": sha(raw),
        "question_key": key,
        "intent": q.get("intent"),
        "fixed_params": q.get("params"),
        "plan_status": plan.get("status"),
        "report_tokens": sorted(
            {
                str(e.get("sql_sha256"))
                for blk in ("monthly",)
                for e in ((rep.get("stats") or {}).get(blk) or {}).get("executions") or []
            }
        ),
    }
    if tpl_name:
        tpl = getattr(ma, tpl_name)
        p = q["params"]
        if q.get("intent") == "late_rate_month":
            rendered = tpl % {"a": f"'{p['a']}'"}
        else:
            rendered = tpl % {"n": p["n"]}
        out.update(
            {
                "sql_template_name": tpl_name,
                "sql_template_text": tpl,
                "sql_template_sha256": hashlib.sha256(tpl.encode("utf-8")).hexdigest(),
                "rebuilt_statement_text": rendered,
                "rebuilt_statement_sha256": hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
            }
        )
        out["rebuilt_statement_equals_report_token"] = out["rebuilt_statement_sha256"] in out["report_tokens"]
    return out


def collect(out: Path, tag: str, conv: str, task_id: str) -> dict:
    task_dir = CONV_ROOT / conv / "tasks" / task_id
    info = {"task_id": task_id, "conversation_id": conv}
    try:
        info.update(sql_evidence(task_dir, task_id))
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
    except Exception as e:  # noqa: BLE001
        info["collect_error"] = f"{type(e).__name__}: {e}"
    return info


def brief(o: dict) -> dict:
    g = o.get("guard") or {}
    return {
        "state": o.get("state"),
        "task_id": o.get("task_id"),
        "outcome": o.get("outcome"),
        "guard_status": g.get("status"),
        "numbers_rows": g.get("numbers_rows"),
        "unavailable": g.get("unavailable"),
        "core_numbers": g.get("core_numbers"),
        "m13_projection": o.get("m13_projection"),
        "category_projection": o.get("category_projection"),
        "context": o.get("context"),
        "error": o.get("error"),
        "routed": o.get("routed"),
        "answer": o.get("answer"),
        "answer_is_deterministic_delivery_summary": o.get("answer_is_deterministic_delivery_summary"),
        "model_narrative_draft": o.get("model_narrative_draft"),
        "sources": [
            {
                k: s.get(k)
                for k in (
                    "kind",
                    "doc_id",
                    "original_url",
                    "url",
                    "title",
                    "published_at",
                    "published_date",
                    "retrieved_at",
                )
            }
            for s in (o.get("sources") or [])
        ],
    }


def api_turn(out: Path, tag: str, payload: dict, log: list):
    saved, meta_p, req_p = (
        out / f"api.{tag}.response.raw.json",
        out / f"api.{tag}.meta.json",
        out / f"api.{tag}.request.json",
    )
    if saved.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        if not (
            req_p.is_file()
            and meta.get("request") == payload
            and meta.get("http_status") == 200
            and meta.get("response_sha256") == sha(saved.read_bytes())
        ):
            raise RuntimeError(f"{tag}: 缓存原件与请求身份/HTTP 状态不符")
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
        (j.get("guard") or {}).get("status"),
        (j.get("guard") or {}).get("numbers_rows"),
    )
    return j


def run_api(out: Path) -> dict:
    log: list = []
    res = {"phase": "api", "requests": log, "turns": {}}
    a1 = api_turn(out, "A1_top10", {"query": Q_TOP}, log)  # 默认契约、无 thread_id
    ta = a1["thread_id"]
    a2 = api_turn(out, "A2_late", {"query": Q_LATE, "thread_id": ta}, log)
    a3 = api_turn(out, "A3_mixed", {"query": Q_MIX, "thread_id": ta}, log)
    a4 = api_turn(out, "A4_top10_repeat", {"query": Q_TOP, "thread_id": ta}, log)
    for tag, o in (("A1", a1), ("A2", a2), ("A3", a3), ("A4", a4)):
        item = brief(o)
        item["thread_id"] = o.get("thread_id")
        item["conversation_id"] = o.get("conversation_id")
        s = o.get("commerce_summary") or {}
        tid = o.get("task_id") or s.get("task_id")
        if tid:
            ev = collect(out, tag, o["conversation_id"], tid)
            item["evidence"] = ev
        res["turns"][tag] = item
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
        page = browser.new_page(viewport={"width": 1400, "height": 1700})
        reqs = []
        page.on("request", lambda r: reqs.append(r) if "/api/unified/ask" in r.url else None)
        page.goto(BASE + "/unified", wait_until="load")
        rec["defaults"] = page.evaluate(
            "() => ({capability: document.querySelector('#capability').value,"
            " mode: document.querySelector('#mode').value})"
        )
        page.click("#new-conv")
        rec["new_conv_clicked"] = True
        for i, q in enumerate((Q_LATE, Q_TOP), 1):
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
                    "guard_status",
                    "core_numbers",
                    "answer_summary",
                    "error",
                )
            }
            page.wait_for_timeout(2500)
        page.wait_for_function("() => document.querySelectorAll('.turn .facts table').length >= 2", timeout=30000)
        rec["facts_text"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.turn .facts')).map(e => e.innerText)"
        )
        rec["answer_text"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.turn .answer')).map(e => e.innerText)"
        )
        page.screenshot(path=str(out / "page.after.png"), full_page=True)
        browser.close()
    for i, r in enumerate(rec["requests"], 1):
        sub = r.get("submission") or {}
        if sub.get("task_id"):
            ev = collect(out, f"page.turn{i}", (r.get("accepted") or {}).get("conversation_id"), sub["task_id"])
            r["evidence"] = ev
    return rec


def capture_connect(sink: list):
    import mysql.connector

    real = mysql.connector.connect

    class Cur:
        def __init__(self, c):
            self.c = c

        def execute(self, sql, *a, **k):
            sink.append({"sql_text": sql, "bind_args": [repr(x)[:80] for x in a]})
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


def independent_sql() -> dict:
    """独立只读 SQL（与生产模板不同写法），经既有 D07 受控只读入口执行。"""
    import mysql.connector
    from doris_client import _read_app_cfg, execute_approved

    from agent.unified import catalog_ext

    catalog_ext.register_authorized_extensions()
    sent: list = []
    real = capture_connect(sent)
    qs = {
        "top10_by_category": "SELECT category, SUM(amount) AS total_amount FROM commerce_dw.ads_v_category_monthly_d07 GROUP BY category ORDER BY total_amount DESC LIMIT 10",
        "all_categories_total": "SELECT COUNT(DISTINCT category) AS n_categories_distinct, COUNT(*) AS category_month_rows, SUM(amount) AS total_amount FROM commerce_dw.ads_v_category_monthly_d07 LIMIT 2",
        "m13_2017_11": "SELECT ym, late_orders, base_orders FROM commerce_dw.dws_logistics_monthly WHERE ym = '2017-11' LIMIT 2",
    }
    out = {}
    try:
        for name, sql in qs.items():
            r = execute_approved(sql, row_cap=20)
            out[name] = {
                "columns": r.columns,
                "rows": [[str(x) for x in row] for row in r.rows],
                "guard": r.guard,
                "sql_text": sql,
                "executed_statement_sha256": sha(sql.encode("utf-8")),
            }
    finally:
        mysql.connector.connect = real
    cfg = _read_app_cfg()
    return {
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "entry": "doris_client.execute_approved（D07 视图白名单；只读 app 账户）",
        "connection_target_without_secret": {"host": cfg["DORIS_HOST"], "port": int(cfg["DORIS_QUERY_PORT"])},
        "statements_actually_sent": sent,
        "results": out,
    }


SOURCE_HEADING_PREFIXES = ("【背景与研究事实", "背景与研究来源：", "【系统附：")
# 总标题/总引导不得出现的统称（条目内的「非同期」「不作同期依据」是正确标注，不在其列）
HEADING_FORBIDDEN = ("仅作同期背景", "同期背景", "已核来源；", "已核来源引用", "研究子层已核来源")


def heading_lines(answer: str) -> list:
    """取答文中全部来源总标题/总引导整行（不截断）。"""
    return [ln.strip() for ln in (answer or "").splitlines() if ln.strip().startswith(SOURCE_HEADING_PREFIXES)]


def headings_are_neutral(answer: str) -> bool:
    """针对完整明确标题/引导行验收：存在至少一行，且任何一行都不含统称禁词。"""
    hs = heading_lines(answer)
    return bool(hs) and not any(w in h for h in hs for w in HEADING_FORBIDDEN)


def run_verify(out: Path) -> dict:
    api = json.loads((out.parent / "api" / "api.result.json").read_text(encoding="utf-8"))
    page_dirs = sorted(out.parent.glob("page*"))
    pg = json.loads((page_dirs[-1] / "page.result.json").read_text(encoding="utf-8")) if page_dirs else {}
    ind = independent_sql()
    R = ind["results"]
    top_rows = R["top10_by_category"]["rows"]
    _tot = R["all_categories_total"]["rows"][0]
    n_cat = int(Decimal(str(_tot[0])))  # COUNT(DISTINCT category)
    n_rows = int(Decimal(str(_tot[1])))  # COUNT(*)：品类×月份行数（不是品类数）
    total = Decimal(str(_tot[2]))
    late, base = int(Decimal(str(R["m13_2017_11"]["rows"][0][1]))), int(Decimal(str(R["m13_2017_11"]["rows"][0][2])))
    T = api["turns"]

    def rows(tag):
        # component/category 规范化：HTTP 面非组件行为 None、无品类为 ""——统一按 "" 比较
        return {
            (r["metric_id"], r.get("component") or "", r.get("category") or "", r["unit"]): r["value"]
            for r in (T[tag]["core_numbers"] or [])
        }

    a1 = rows("A1")
    api_top = sorted(((k[2], Decimal(v)) for k, v in a1.items() if k[3] == "BRL"), key=lambda x: -x[1])
    ind_top = [(r[0], Decimal(str(r[1]))) for r in top_rows]
    top1_share = a1.get(("m11_category_sales_contribution", "", "health_beauty", "ratio"))
    a2 = rows("A2")
    a3 = rows("A3")
    page_facts = [((r.get("submission") or {}).get("core_numbers") or []) for r in pg.get("requests") or []]
    page_m13 = {(r["metric_id"], r.get("component") or ""): r["value"] for r in (page_facts[0] if page_facts else [])}
    ans = {t: (T[t].get("answer") or "") for t in T}
    checks = {
        "top10_rows_match_independent_sql": api_top == ind_top and len(api_top) == 10,
        "top1_amount_1233131_72": api_top[0][1] == Decimal("1233131.72"),
        "all_rows_full_period_with_category_identity": all(
            r["period"] == "full_period" and r.get("category") for r in T["A1"]["core_numbers"]
        ),
        "top10_amount_rows_carry_ten_distinct_categories": len(
            {r["category"] for r in T["A1"]["core_numbers"] if r["unit"] == "BRL"}
        )
        == 10,
        "top1_share_uses_full_population_denominator": top1_share is not None
        and abs((api_top[0][1] / total).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) - Decimal(top1_share))
        <= Decimal("0.0001"),
        "top_n_sum_not_required_to_equal_total": sum(v for _, v in api_top) != total,
        "m13_numerator_denominator_match_independent_sql": a2.get(
            ("m13_delivery_late_rate_naturaldays", "numerator", "", "count")
        )
        == str(late)
        and a2.get(("m13_delivery_late_rate_naturaldays", "denominator", "", "count")) == str(base),
        "m13_values_904_7288_0_1240": (late, base) == (904, 7288)
        and a2.get(("m13_delivery_late_rate_naturaldays", "", "", "ratio")) == "0.1240",
        "m13_rate_is_4dp_of_late_over_base": str(
            (Decimal(late) / Decimal(base)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        )
        == a2.get(("m13_delivery_late_rate_naturaldays", "", "", "ratio")),
        "m13_unit_ratio_and_components_count": a2.get(("m13_delivery_late_rate_naturaldays", "", "", "ratio"))
        is not None
        and a2.get(("m13_delivery_late_rate_naturaldays", "numerator", "", "count")) is not None
        and ("m13_delivery_late_rate_naturaldays", "", "", "count") not in a2,
        "all_turns_succeeded_published": all(
            T[t]["state"] == "succeeded" and T[t]["guard_status"] == "published" for t in T
        ),
        "answers_are_deterministic_summaries": all(T[t]["answer_is_deterministic_delivery_summary"] for t in T),
        "answers_have_no_missing_number_or_false_path_claim": all(
            not any(b in a for b in ("无法转述", "未包含", "output/conversations")) for a in ans.values()
        ),
        "answers_carry_the_numbers": "1233131.72" in ans["A1"] and "0.1240" in ans["A2"],
        "mixed_turn_keeps_sources_and_numbers": "0.1240" in ans["A3"]
        and bool(T["A3"]["sources"])
        and any(s.get("url") in ans["A3"] for s in T["A3"]["sources"] if s.get("url")),
        "repeat_same_semantic_reuses_task": T["A4"]["task_id"] == T["A1"]["task_id"]
        and T["A4"]["outcome"] == "dedup_existing",
        "page_m13_shown": page_m13.get(("m13_delivery_late_rate_naturaldays", "denominator")) == "7288"
        and page_m13.get(("m13_delivery_late_rate_naturaldays", "")) == "0.1240",
        "page_top10_shown_full_period": bool(page_facts and page_facts[1])
        and all(r["period"] == "full_period" for r in page_facts[1]),
        "mixed_answer_has_readable_research_facts": "【背景与研究事实" in ans["A3"]
        and "网页《" in ans["A3"]
        and ("事件期" in ans["A3"])
        and "不作因果结论" in ans["A3"],
        "mixed_headings_and_intros_are_neutral": headings_are_neutral(ans["A3"]),
        "page_facts_table_shows_row_category": "品类（行）" in (pg.get("facts_text") or ["", ""])[1]
        and "health_beauty" in (pg.get("facts_text") or ["", ""])[1],
        "report_token_equals_sha256_of_rebuilt_statement_text": all(
            e.get("rebuilt_statement_equals_report_token") is True
            for e in (T[t].get("evidence") for t in ("A1", "A2", "A4"))
            if e
        )
        and all(
            (r.get("evidence") or {}).get("rebuilt_statement_equals_report_token") is True
            for r in pg.get("requests") or []
        ),
    }
    pg_answers = pg.get("answer_text") or []
    return {
        "phase": "verify",
        "independent_sql": ind,
        "independent_derived": {
            "n_categories_distinct": n_cat,
            "category_month_rows": n_rows,
            "total_amount": str(total),
            "top10": [[c, str(v)] for c, v in ind_top],
            "m13": {"late_orders": late, "base_orders": base},
        },
        "checks": checks,
        "all_checks_ok": all(checks.values()),
    }


def main() -> int:
    out = Path(sys.argv[1])
    phase = sys.argv[2]
    out.mkdir(parents=True, exist_ok=(os.environ.get("U3_RESUME") == "1"))
    try:
        _, hb, _ = http("GET", "/healthz", timeout=5)
        (out / "healthz.json").write_text(hb, encoding="utf-8")
    except Exception as _e:  # noqa: BLE001 — 离线阶段（revalidate）不依赖服务
        (out / "healthz.json").write_text(json.dumps({"unavailable": type(_e).__name__}), encoding="utf-8")
    ok = True
    try:
        if phase == "bind":
            save(
                out / "source_bind.json",
                {
                    "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "files": [{"path": p, "sha256": sha((REPO / p).read_bytes())} for p in SOURCES],
                },
            )
        elif phase == "api":
            save(out / "api.result.json", run_api(out))
        elif phase == "page":
            save(out / "page.result.json", run_page(out))
        elif phase == "verify":
            save(out / "verify.result.json", run_verify(out))
        elif phase == "revalidate":
            save(out / "revalidation.json", revalidate(Path(os.environ["U3_03_C1_DIR"])))
    except Exception as e:  # noqa: BLE001
        ok = False
        save(out / f"{phase}.error.json", {"error": f"{type(e).__name__}: {e}"})
        print("ERROR", type(e).__name__, e)
    print("done ok=", ok)
    return 0 if ok else 1


def revalidate(c1: Path) -> dict:
    """U3-03 候选2：用当前生产 verify_fact 重验候选1真实工件（读原 report.json 与 SHA，
    不 mock load_report、不改原件）。说明：候选1真实请求运行于候选1代码；此处只证明同一批
    工件在当前 guard 下仍通过/仍拒绝，不是旧请求已运行新代码。"""
    from unified_fact_guard import FactRef, verify_fact

    items = []
    for src in sorted(c1.rglob("api.result.json")) + sorted(c1.rglob("page.result.json")):
        doc = json.loads(src.read_text(encoding="utf-8"))
        if "turns" in doc:
            turns = [(t, x.get("conversation_id"), x.get("core_numbers")) for t, x in doc["turns"].items()]
        else:
            turns = [
                (
                    f"page.turn{i}",
                    (r.get("accepted") or {}).get("conversation_id"),
                    (r.get("submission") or {}).get("core_numbers"),
                )
                for i, r in enumerate(doc.get("requests") or [], 1)
            ]
        for tag, conv, rows in turns:
            for i, r in enumerate(rows or []):
                rp = CONV_ROOT / conv / "tasks" / r["child_task_id"] / "report.json"
                raw = rp.read_bytes()
                sha_now = hashlib.sha256(raw).hexdigest()
                ref = FactRef(
                    metric_id=r["metric_id"],
                    value=r["value"],
                    unit=r["unit"],
                    period=r["period"],
                    filters=dict(r["filters"]),
                    source_field=r["source_field"],
                    child_task_id=r["child_task_id"],
                    report_sha=r["report_sha"],
                    report_path=str(rp),
                    category=r.get("category") or "",
                    component=r.get("component") or "",
                )
                v = verify_fact(ref)
                items.append(
                    {
                        "source": src.relative_to(c1).as_posix(),
                        "turn": tag,
                        "row": i,
                        "metric_id": r["metric_id"],
                        "component": r.get("component") or "",
                        "value": r["value"],
                        "unit": r["unit"],
                        "source_field": r["source_field"],
                        "filters": r["filters"],
                        "period": r["period"],
                        "report_sha256": r["report_sha"],
                        "sha_consistent": sha_now == r["report_sha"],
                        "current_guard_ok": v.ok,
                        "code": v.code,
                        "candidate1_guard_ok": (r.get("verification") or {}).get("ok"),
                    }
                )
    return {
        "kind": "u3_03_candidate2_guard_revalidation_on_candidate1_real_artifacts",
        "guard_source_sha256": sha((REPO / "services/unified_fact_guard.py").read_bytes()),
        "statement": "候选1真实请求运行于候选1代码；本重验只证明同批真实工件在当前 guard 下逐项结果。",
        "rows": len(items),
        "all_pass": all(x["current_guard_ok"] and x["sha_consistent"] for x in items),
        "items": items,
    }


if __name__ == "__main__":
    sys.exit(main())
