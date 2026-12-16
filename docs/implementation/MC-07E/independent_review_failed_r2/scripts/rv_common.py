# -*- coding: utf-8 -*-
"""Shared helpers for reviewer r2 probes. Read-only on E:; all outputs under r2."""
import hashlib, json, os, sqlite3, sys, tempfile
from pathlib import Path
from unittest import mock

REPO = Path(r"E:\python\code\MultiAgent")
R2 = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r2")
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def setup_out(name):
    out = R2 / "out" / name
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "tmp"; tmp.mkdir(exist_ok=True)
    tempfile.tempdir = str(tmp)
    os.environ["TEMP"] = str(tmp); os.environ["TMP"] = str(tmp)
    return out


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rows_of(res):
    g = res.get("guard") or {}
    cn = g.get("core_numbers")
    return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])


def trunc(o, n=240):
    if isinstance(o, dict): return {k: trunc(v, n) for k, v in o.items()}
    if isinstance(o, list): return [trunc(v, n) for v in o[:10]]
    if isinstance(o, str) and len(o) > n: return o[:n] + "…"
    return o


def task_rows(conv_root, conv):
    db = Path(conv_root) / conv / "_system" / "commerce_tasks.sqlite"
    if not db.is_file(): return []
    c = sqlite3.connect(str(db)); c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute("select task_id,question_raw,state,error_code,error_message_masked,result_ref,chain from commerce_tasks")]
    except sqlite3.OperationalError:
        return []
    finally:
        c.close()


def count_tasks(conv_root):
    n = 0
    for db in Path(conv_root).glob("*/_system/commerce_tasks.sqlite"):
        c = sqlite3.connect(str(db))
        try: n += c.execute("select count(*) from commerce_tasks").fetchone()[0]
        except sqlite3.OperationalError: n += 0
        finally: c.close()
    return n


def guard_call(rt, rep, task_id, out_dir, tag, conv="conv_rv_atk"):
    d = Path(out_dir) / f"atk_{tag}"; d.mkdir(parents=True, exist_ok=True); tp = d / "report.json"
    tp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    s = sha(tp)
    r = rt._with_guard({"action": "commerce", "state": "succeeded", "task_id": task_id, "result_ref": str(tp),
                        "report_sha256": s, "capability_effective": "commerce"}, conv)
    return {"status": (r.get("guard") or {}).get("status"), "rows": len(rows_of(r)),
            "projection": trunc(r.get("metric_projection")), "first_rows": [{k: x.get(k) for k in ("metric_id", "value", "unit", "source_field")} for x in rows_of(r)[:3]]}


def block_model_http():
    """Reviewer guard: make both model transports raise instead of leaving the process (zero model HTTP)."""
    import agent.unified.model as UM
    calls = {"n": 0}
    def blocked(*a, **k):
        calls["n"] += 1
        raise RuntimeError("MODEL_HTTP_BLOCKED_BY_REVIEWER")
    p1 = mock.patch.object(UM, "bounded_post_chat", blocked)
    p2 = mock.patch.object(UM.BoundedChargedCommerceModel, "_call_once", blocked)
    return p1, p2, calls


def dump(out, name, obj):
    (Path(out) / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
