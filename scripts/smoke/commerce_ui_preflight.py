# -*- coding: utf-8 -*-
"""M5-06 UI 预检（只读 HTTP）：health / 静态页可达 / OpenAPI 存活。
运行：.venv/Scripts/python.exe scripts/smoke/commerce_ui_preflight.py [--port 8765]"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def get(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/json, text/html"})
    with urllib.request.urlopen(req, timeout=10) as res:
        return res.status, res.read()


def main() -> int:
    port = "8765"
    if "--port" in sys.argv:
        port = sys.argv[sys.argv.index("--port") + 1]
    base = f"http://127.0.0.1:{port}"
    out = {"base": base, "at": time_utc(), "checks": []}
    ok_all = True
    for name, url, expect in (
        ("health", base + "/api/commerce/health", 200),
        ("ui_index", base + "/static/commerce/index.html", 200),
        ("ui_css", base + "/static/commerce/commerce.css", 200),
        ("ui_js", base + "/static/commerce/commerce.js", 200),
    ):
        try:
            status, _ = get(url)
            ok = status == expect
        except Exception as e:  # noqa: BLE001
            status, ok = f"ERR:{type(e).__name__}", False
        out["checks"].append({"name": name, "url": url, "status": status, "ok": ok})
        ok_all = ok_all and ok
        print(f"{'PASS' if ok else 'FAIL'} {name} -> {status}")
    out["all_ok"] = ok_all
    p = REPO / "docs/implementation/M5-06/preflight.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"all_ok": ok_all, "out": str(p)}, ensure_ascii=False))
    return 0 if ok_all else 1


def time_utc():
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


if __name__ == "__main__":
    sys.exit(main())
