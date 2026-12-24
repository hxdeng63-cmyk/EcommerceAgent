"""U3-01 真实端到端取证（默认页面发送 + 真实 API 多轮；真实模型 glm-5.4/Doris/检索）。

运行前提：8774 已按本轮数据面启动（output/u3_01/**）。本脚本不启动/停止服务。
少量串行实测；每次请求/响应原件落盘（失败/部分照存，不重跑覆盖）。
用法：python evaluation/unified/u3_01_real_e2e.py <out_dir> <phase: page|api|all>
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8774"
PAGE_Q = "2018年6月经营概况，并补充同期巴西物流背景"
A1 = "经营概况，并补充同期巴西物流背景"
A2 = "2018年6月。"
A3 = "换成7月呢"
B1 = "2017年11月配送超时情况"


def http(method, path, payload=None, timeout=260):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8")
            return r.status, body, round(time.time() - t0, 3)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), round(time.time() - t0, 3)


def save(out: Path, name, obj):
    (out / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def sql_fingerprints(node, path="", acc=None):
    """递归收集报告内 SQL 文本与 sha（键名含 sql）。"""
    acc = [] if acc is None else acc
    if isinstance(node, dict):
        for k, v in node.items():
            if "sql" in k.lower():
                if isinstance(v, str):
                    acc.append(
                        {
                            "path": f"{path}/{k}",
                            "sha256": hashlib.sha256(v.encode("utf-8")).hexdigest(),
                            "head": v[:160],
                        }
                    )
                elif isinstance(v, dict):
                    sql_fingerprints(v, f"{path}/{k}", acc)
            else:
                sql_fingerprints(v, f"{path}/{k}", acc)
    elif isinstance(node, list):
        for i, v in enumerate(node[:50]):
            sql_fingerprints(v, f"{path}[{i}]", acc)
    return acc


def collect_task(out: Path, tag, conv, task_id):
    st, body, _ = http("GET", f"/api/unified/ui/task/{task_id}")
    (out / f"{tag}.task_ui.json").write_text(body, encoding="utf-8")
    info = {"task_id": task_id, "http": st, "ui": json.loads(body)}
    rep = Path(info["ui"].get("result_ref") or "")
    if info["ui"].get("result_ref") and rep.is_file() and rep.name == "report.json":
        raw = rep.read_bytes()
        (out / f"{tag}.report.json").write_bytes(raw)
        info["report_sha256"] = hashlib.sha256(raw).hexdigest()
        info["report_path"] = str(rep)
        info["sql"] = sql_fingerprints(json.loads(raw.decode("utf-8")))
    # v2：会话根不再硬编码——优先由真实 result_ref 定位（…/<root>/<conv>/tasks/<task>/…），
    # 无报告时回退显式环境变量 U301_CONVERSATIONS_ROOT。
    import os

    if rep.name == "report.json" and len(rep.parents) >= 4:
        conv_root = rep.parents[3]
    else:
        conv_root = Path(os.environ["U301_CONVERSATIONS_ROOT"])
    if (conv_root / conv).name != conv or not (conv_root / conv).is_dir():
        raise RuntimeError(f"conversation root mismatch: {conv_root} / {conv}")
    sysroot = conv_root / conv / "_system"
    try:
        import sqlite3

        for db, table, name in (
            ("commerce_tasks.sqlite", "commerce_tasks", "tasks"),
            ("unified_links.sqlite", "unified_capability_calls", "links"),
            ("unified_turns.sqlite", "unified_turns", "turns"),
        ):
            p = sysroot / db
            if p.is_file():
                conn = sqlite3.connect(str(p))
                conn.row_factory = sqlite3.Row
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
                conn.close()
                save(out, f"{tag}.conv_{name}.json", rows)
        ev = sysroot / "commerce_events.sqlite"
        if ev.is_file():
            conn = sqlite3.connect(str(ev))
            n, last = conn.execute(
                "SELECT COUNT(*), MAX(seq) FROM commerce_events WHERE task_id=?", (task_id,)
            ).fetchone()
            conn.close()
            info["events"] = {"count": n, "last_seq": last}
    except Exception as e:  # noqa: BLE001 — 取证失败如实记录
        info["collect_error"] = f"{type(e).__name__}: {e}"
    return info


def run_api(out: Path) -> dict:
    log = []
    res = {"phase": "api", "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    def ask(tag, payload):
        # 续采（v2 防覆盖/防冒充）：仅当同目录已有「请求身份一致 + meta 记录原 HTTP
        # 状态=200」的原件时才从磁盘读取，且明确标注非新实测；否则必须新发请求。
        saved = out / f"api.{tag}.response.raw.json"
        meta_p, req_p = out / f"api.{tag}.meta.json", out / f"api.{tag}.request.json"
        if saved.is_file():
            meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
            same = (
                req_p.is_file()
                and meta.get("request") == payload
                and meta.get("http_status") == 200
                and meta.get("response_sha256") == hashlib.sha256(saved.read_bytes()).hexdigest()
            )
            if not same:
                raise RuntimeError(f"{tag}: 缓存原件与请求身份/HTTP 状态不符，拒绝冒充续采")
            log.append(
                {"tag": tag, "http": 200, "replayed_from_disk": True, "original_latency_s": meta.get("latency_s")}
            )
            print(tag, "replayed-from-disk（原 HTTP 200，请求一致）")
            return 200, json.loads(saved.read_text(encoding="utf-8"))
        st, body, lat = http("POST", "/api/unified/ask", payload)
        req_p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        saved.write_text(body, encoding="utf-8")
        meta_p.write_text(
            json.dumps(
                {
                    "request": payload,
                    "http_status": st,
                    "latency_s": lat,
                    "response_sha256": hashlib.sha256(saved.read_bytes()).hexdigest(),
                    "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        try:
            j = json.loads(body)
        except ValueError:
            j = {"_raw": body}
        log.append({"tag": tag, "http": st, "latency_s": lat})
        print(tag, st, lat, "s", j.get("error") or j.get("state") or (j.get("commerce_summary") or {}).get("state"))
        return st, j

    # ---- thread A：缺月澄清 → 补月同 thread 混合闭环 → 跨月继承 ----
    st, a1 = ask("A1", {"query": A1})  # 默认契约；无 thread_id
    ta = a1.get("thread_id")
    st, a2 = ask("A2", {"query": A2, "thread_id": ta})
    st, a3 = ask("A3", {"query": A3, "thread_id": ta})
    _, hist, _ = http("GET", f"/api/unified/conversations/{a1['conversation_id']}/history")
    (out / "api.A.history.json").write_text(hist, encoding="utf-8")
    _, tstat, _ = http("GET", f"/api/unified/thread/{ta}/status")
    (out / "api.A.thread_status.json").write_text(tstat, encoding="utf-8")
    res["thread_A"] = {
        "thread_id": ta,
        "conversation_id": a1["conversation_id"],
        "A1": {k: a1.get(k) for k in ("state", "task_id", "action", "entry_route", "clarification", "context")},
        "A2": {
            k: a2.get(k) for k in ("state", "task_id", "action", "routed", "context", "thread_id", "conversation_id")
        },
        "A3": {k: a3.get(k) for k in ("state", "task_id", "action", "routed", "context")},
        "tasks": json.loads(tstat).get("tasks"),
    }
    for tag, o in (("A2", a2), ("A3", a3)):
        s = o.get("commerce_summary") or {}
        if s.get("task_id"):
            res["thread_A"][tag]["task_evidence"] = collect_task(out, f"A.{tag}", a1["conversation_id"], s["task_id"])
            res["thread_A"][tag]["sources"] = [
                {
                    k: x.get(k)
                    for k in (
                        "kind",
                        "doc_id",
                        "publisher",
                        "original_url",
                        "url",
                        "title",
                        "published_at",
                        "published_date",
                        "retrieved_at",
                    )
                }
                for x in (o.get("sources") or [])
            ]
            res["thread_A"][tag]["guard_status"] = (o.get("guard") or {}).get("status")
            res["thread_A"][tag]["core_numbers"] = [
                {k: r.get(k) for k in ("metric_id", "value", "unit", "period")}
                for r in (o.get("guard") or {}).get("core_numbers") or []
            ]
    # ---- thread B：显式能力兼容 + 隔离（独立 thread） ----
    st, b1 = ask("B1", {"query": B1, "capability": "commerce"})
    s = b1.get("commerce_summary") or (b1 if b1.get("task_id") else {})
    res["thread_B"] = {
        "thread_id": b1.get("thread_id"),
        "conversation_id": b1.get("conversation_id"),
        "capability_effective": b1.get("capability_effective"),
        "state": b1.get("state"),
    }
    if b1.get("task_id"):
        res["thread_B"]["task_evidence"] = collect_task(out, "B.B1", b1["conversation_id"], b1["task_id"])
    res["isolated"] = a1["conversation_id"] != b1.get("conversation_id") and ta != b1.get("thread_id")
    res["requests"] = log
    res["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return res


def run_page(out: Path) -> dict:
    from playwright.sync_api import sync_playwright

    rec = {
        "phase": "page",
        "browser": "system Python312 playwright chromium headless",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "requests": [],
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        reqs = []
        page.on("request", lambda r: reqs.append(r) if "/api/unified/ask" in r.url else None)
        page.goto(BASE + "/unified", wait_until="load")
        rec["defaults"] = page.evaluate(
            "() => ({capability: document.querySelector('#capability').value,"
            " mode: document.querySelector('#mode').value})"
        )
        rec["selects_touched"] = False
        page.fill("#input", PAGE_Q)
        with page.expect_response(lambda r: "/api/unified/ask/async" in r.url, timeout=60000) as ri:
            page.click("#send")
        resp = ri.value
        page_req = reqs[-1]
        rec["page_request"] = {
            "method": page_req.method,
            "url": page_req.url,
            "post_data": json.loads(page_req.post_data),
        }
        rec["accept_response"] = {"status": resp.status, "body": resp.json()}
        conv = rec["accept_response"]["body"]["conversation_id"]
        sub = rec["accept_response"]["body"]["submission_ref"]
        deadline = time.time() + 240
        recd = None
        while time.time() < deadline:
            _, body, _ = http("GET", f"/api/unified/ui/submission/{sub}")
            recd = json.loads(body)
            if recd.get("status") in ("resolved", "error"):
                break
            time.sleep(1)
        (out / "page.submission.json").write_text(json.dumps(recd, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(1.5)
        page.wait_for_timeout(1500)
        rec["page_turn_text"] = page.evaluate(
            "() => { const c=document.querySelector('.turn'); return c ? c.innerText : null; }"
        )
        rec["page_sources_text"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.turn .sources')).map(e=>e.innerText).join('\\n')"
        )
        rec["page_meta_text"] = page.evaluate(
            "() => { const m=document.querySelector('.turn .meta'); return m ? m.innerText : null; }"
        )
        page.screenshot(path=str(out / "page.after.png"), full_page=True)
        browser.close()
    rec["submission"] = {
        k: recd.get(k)
        for k in (
            "status",
            "mode",
            "capability",
            "turn_index",
            "task_id",
            "turn_state",
            "capability_effective",
            "routed",
            "guard_status",
            "core_numbers",
            "background",
            "answer_summary",
            "error",
        )
    }
    if recd and recd.get("task_id"):
        rec["task_evidence"] = collect_task(out, "page", conv, recd["task_id"])
    rec["conversation_id"] = conv
    rec["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return rec


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    phase = sys.argv[2] if len(sys.argv) > 2 else "all"
    _, hb, _ = http("GET", "/healthz")
    (out / "healthz.before.json").write_text(hb, encoding="utf-8")
    ok = True
    if phase in ("page", "all"):
        try:
            save(out, "page.result.json", run_page(out))
        except Exception as e:  # noqa: BLE001
            ok = False
            save(out, "page.result.json", {"phase": "page", "error": f"{type(e).__name__}: {e}"})
            print("PAGE ERROR", type(e).__name__, e)
    if phase in ("api", "all"):
        try:
            save(out, "api.result.json", run_api(out))
        except Exception as e:  # noqa: BLE001
            ok = False
            save(out, "api.result.json", {"phase": "api", "error": f"{type(e).__name__}: {e}"})
            print("API ERROR", type(e).__name__, e)
    _, ha, _ = http("GET", "/healthz")
    (out / "healthz.after.json").write_text(ha, encoding="utf-8")
    print("done ok=", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
