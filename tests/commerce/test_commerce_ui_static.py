# -*- coding: utf-8 -*-
"""M5-06 UI 静态检查（离线；无浏览器）：资产存在/安全 DOM/无外部依赖/无凭据形态/JS 语法。
运行：.venv/Scripts/python.exe tests/commerce/test_commerce_ui_static.py"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STATIC = REPO / "api/static/commerce"
FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        FAILED.append(name)


def main() -> int:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "commerce.js").read_text(encoding="utf-8")
    css = (STATIC / "commerce.css").read_text(encoding="utf-8")

    check("assets_exist", all((STATIC / f).exists()
          for f in ("index.html", "commerce.css", "commerce.js")))

    # 安全 DOM：JS 禁实际 DOM 注入用法（.innerHTML= / insertAdjacentHTML( / document.write(）
    bad_dom = re.findall(r"\.innerHTML\s*=|insertAdjacentHTML\s*\(|document\.write\s*\(", js)
    check("safe_dom_no_innerhtml", not bad_dom, str(bad_dom[:3]))

    # 无外部 CDN/网络依赖（字体/脚本/样式全部本地或相对路径）
    external = re.findall(r"(?:src|href)\s*=\s*[\"']https?://", html)
    check("no_external_cdn", not external, str(external[:3]))

    # 无凭据形态
    # 无凭据形态（三分模式各自编译；middleware 值形态才算）
    secret = (re.findall(r"RAGFLOW_API_KEY\s*=\s*['\"]?[A-Za-z0-9]{8,}", js + html)
               + re.findall(r"password\s*=\s*['\"][^'\"]{4,}['\"]", js + html, re.IGNORECASE)
               + re.findall(r"sk-[A-Za-z0-9]{20,}", js + html))
    check("no_credentials", not secret, str(secret[:3]))

    # 路径不含凭据；BASE 为本机相对路径
    check("base_path_local", "BASE = \"/api/commerce\"" in js)

    # 复用语义用户文案存在；无 retry 按钮/参数
    check("reuse_copy_present", "恢复原有任务" in html and "新请求" in html)
    check("no_retry_button", not re.search(r"retry|重试按钮|强制重跑", js + html))

    # 断线只补历史：WS 重连用 after_seq；无 retry/resubmit 语义
    check("reconnect_backfill_only",
          "after_seq=" in js and "POST" in js
          and not re.search(r"resubmit|force_retry", js, re.IGNORECASE))

    # 图表根键断言（BF-1）：必须消费 chart_datasets 权威键；不得仅用 charts.charts
    check("chart_root_key_consumed", "charts.chart_datasets" in js)
    check("chart_no_charts_only", not re.search(r"\(charts\.charts\s*\|\|\s*\[\]\)", js))

    # KB 版本回填断言（BF-2）：renderReport 必须读取 kb_version/kb_release_seq/kb_manifest_sha256
    check("kb_version_backfilled", all(k in js for k in ("kb_version", "kb_release_seq", "kb_manifest_sha256")))

    # NULL 不转 0：fmtNum 对 null 返回 NULL 文案
    check("null_not_zero", "NULL（无数据）" in js)

    # JS 语法（node --check；node 不在则如实跳过）
    node = None
    for cand in ("node",):
        try:
            subprocess.run([cand, "--version"], capture_output=True, check=True)
            node = cand
        except Exception:
            node = None
    if node:
        r = subprocess.run([node, "--check", str(STATIC / "commerce.js")],
                            capture_output=True, text=True)
        check("js_syntax_node_check", r.returncode == 0, r.stderr[:120])
    else:
        print("SKIP js_syntax_node_check（node 不在 PATH；语法未静态验证，如实记录）")

    # CSS/HTML 互相引用一致
    check("css_referenced", 'href="commerce.css"' in html)
    check("js_referenced", re.search(r'src="commerce\.js(\?v=\d+)?"', html) is not None)

    print(json_line(len(FAILED)))
    return 0 if not FAILED else 1


def json_line(failed):
    import json
    return json.dumps({"failed": failed}, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
