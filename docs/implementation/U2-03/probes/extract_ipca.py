# -*- coding: utf-8 -*-
"""IPCA 快照事实提取（纯本地）。"""
import json
import re
from pathlib import Path

REPO = Path(".").resolve()
h = (REPO / "data/external/br_truck_strike_2018/snapshots/ibge_ipca_2018.html") \
    .read_text(encoding="utf-8", errors="replace")


def hits(pattern, ctx=80, limit=4):
    out = []
    for m in re.finditer(pattern, h, re.IGNORECASE | re.DOTALL):
        s = max(0, m.start() - ctx)
        out.append({"offset": m.start(),
                     "context": h[s:m.end() + ctx].replace("\r", " ").replace("\n", " ")[:2 * ctx + 80]})
        if len(out) >= limit:
            break
    return out


out = {"hits_ipca_375": hits(r"3,75"), "hits_acumulado": hits(r"acumulad"),
        "publish_line": hits(r'class="data">[^<]+<', ctx=10, limit=1),
        "title_hits": hits(r"<title>(.*?)</title>", ctx=0, limit=1)}
p = REPO / "docs/implementation/U2-03/evidence/ipca_field_extraction.json"
p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps({k: (v[0]["context"][:200] if v else None) for k, v in out.items()},
                 ensure_ascii=False, indent=1))
