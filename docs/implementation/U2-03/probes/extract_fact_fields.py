# -*- coding: utf-8 -*-
"""U2-03 事实字段自原件提取（纯本地）：罢工开始日/6月值/发布行。"""
import json
import re
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-03/evidence/fact_field_extraction.json"


def hits(html, pattern, ctx=90, limit=4):
    out = []
    for m in re.finditer(pattern, html, re.IGNORECASE | re.DOTALL):
        s = max(0, m.start() - ctx)
        out.append({"offset": m.start(),
                     "context": html[s:m.end() + ctx].replace("\r", " ").replace("\n", " ")[:2 * ctx + 100]})
        if len(out) >= limit:
            break
    return out


def main() -> int:
    abin = (REPO / "data/external/br_truck_strike_2018/snapshots/abin_retrospectiva_2018.html") \
        .read_text(encoding="utf-8", errors="replace")
    junho = (REPO / "data/external/br_truck_strike_2018/snapshots/ibge_pacs_junho_2018.html") \
        .read_text(encoding="utf-8", errors="replace")
    maio = (REPO / "data/external/br_truck_strike_2018/snapshots/ibge_pacs_maio_2018.html") \
        .read_text(encoding="utf-8", errors="replace")
    out = {
        "record_type": "U2-03 fact-field extraction from original snapshots (pure local)",
        "abin_strike_start": {
            "hits_21_de_maio": hits(abin, r"21\b[^<]{0,40}maio"),
            "jsonld_datePublished": hits(abin, r'"datePublished"\s*:\s*"[^"]+"', ctx=30, limit=2),
            "jsonld_dateModified": hits(abin, r'"dateModified"\s*:\s*"[^"]+"', ctx=30, limit=2),
        },
        "ibge_junho": {
            "hits_6_6": hits(junho, r"\+\s?6[.,]6"),
            "publish_line": hits(junho, r'class="data">[^<]+<', ctx=10, limit=2),
            "hits_junho18_maio18": hits(junho, r"Junho 18\s*/\s*Maio 18"),
        },
        "ibge_maio": {
            "hits_minus_3_8_table": hits(maio, r"Maio 18\s*/\s*Abril 18\*?</td>\s*<td[^>]*>\s*-3,8"),
            "publish_line": hits(maio, r'class="data">[^<]+<', ctx=10, limit=2),
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    brief = {
        "abin_strike_hits": len(out["abin_strike_start"]["hits_21_de_maio"]),
        "abin_pub": out["abin_strike_start"]["jsonld_datePublished"][0]["context"] if out["abin_strike_start"]["jsonld_datePublished"] else None,
        "junho_6_6_hits": len(out["ibge_junho"]["hits_6_6"]),
        "junho_date": out["ibge_junho"]["publish_line"][0]["context"] if out["ibge_junho"]["publish_line"] else None,
        "maio_table_hit": len(out["ibge_maio"]["hits_minus_3_8_table"]),
        "maio_date": out["ibge_maio"]["publish_line"][0]["context"] if out["ibge_maio"]["publish_line"] else None,
    }
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    main()
