# -*- coding: utf-8 -*-
"""U2-03 原件核验（纯本地；零网络）：SHA重算/页数/关键页文本摘录/HTML日期字段定位。"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-03/evidence/origin_verification.json"
OUT.parent.mkdir(parents=True, exist_ok=True)

FILES = {
    "ws36": "data/external/webshoppers_2017_2018/pdfs/ws36_2017h1.pdf",
    "ws38": "data/external/webshoppers_2017_2018/pdfs/ws38_2018h1.pdf",
    "ibge_maio": "data/external/br_truck_strike_2018/snapshots/ibge_pacs_maio_2018.html",
    "ibge_junho": "data/external/br_truck_strike_2018/snapshots/ibge_pacs_junho_2018.html",
    "ibge_ipca": "data/external/br_truck_strike_2018/snapshots/ibge_ipca_2018.html",
    "iab_ws38_page": "data/external/br_truck_strike_2018/snapshots/iab_webshoppers38_page.html",
    "abin_retrospectiva": "data/external/br_truck_strike_2018/snapshots/abin_retrospectiva_2018.html",
}
EXPECTED = {
    "ws36": {"sha256": "a87327d1701945fcc8b997207a3f592b9b897a86e2fdcf3d8ce30b70fa9b40fb", "bytes": 1959518},
    "ws38": {"sha256": "9872e7d36584f880d65791f8459a94a0d7f2248e946c12b36e22cb303a497f80", "bytes": 1948954},
    "ibge_maio": {"sha256": "804293237b70d5340397efafb14c50d4c4c03ea9816f397c948a2f64a3d3c837", "bytes": 63972},
    "ibge_junho": {"sha256": "05acf8b1d433dfd93b77d04ae6d3249ab08e11f5ff8933cd6690089008571ea1", "bytes": 66596},
    "ibge_ipca": {"sha256": "b5a49d38590d679d", "bytes": 112330},
    "iab_ws38_page": {"sha256": "c3ecb55d", "bytes": 107694},
    "abin_retrospectiva": {"sha256": "797740b5aafbeef41e2b70f271f7db56fa188a3f5f9efb65692286f959035e29", "bytes": 264339},
}


def find_all(html: str, pattern: str, ctx: int = 90, limit: int = 6):
    out = []
    for m in re.finditer(pattern, html, re.IGNORECASE | re.DOTALL):
        s = max(0, m.start() - ctx)
        out.append({"offset": m.start(), "context": html[s:m.end() + ctx]
                     .replace("\r", " ").replace("\n", " ")[:ctx * 2 + 120]})
        if len(out) >= limit:
            break
    return out


def main() -> int:
    result = {"record_type": "U2-03 original artifact verification (pure local; zero network)",
               "verified_at_utc": datetime.now(timezone.utc).isoformat(),
               "files": {}, "gaps": []}
    for key, rel in FILES.items():
        p = REPO / rel
        if not p.is_file():
            result["files"][key] = {"path": rel, "present": False}
            result["gaps"].append(f"{key}: file missing")
            continue
        b = p.read_bytes()
        sha = hashlib.sha256(b).hexdigest()
        entry = {"path": rel, "present": True, "bytes": len(b), "sha256": sha,
                  "magic_ok": (b[:5] == b"%PDF-" if rel.endswith(".pdf") else None)}
        exp = EXPECTED[key]
        full = exp["sha256"]
        entry["matches_expected_sha"] = (sha == full) if len(full) == 64 else sha.startswith(full)
        entry["matches_expected_bytes"] = len(b) == exp["bytes"]
        result["files"][key] = entry
        if rel.endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(str(p))
            entry["pages"] = len(reader.pages)
            entry["pages_expected"] = {"ws36": 45, "ws38": 39}[key]
            entry["pages_match"] = entry["pages"] == entry["pages_expected"]
            # 关键页文本摘录（物理页1-based）
            key_pages = {"ws36": [8, 9], "ws38": [8, 11, 12]}[key]
            excerpts = {}
            for pg in key_pages:
                txt = reader.pages[pg - 1].extract_text() or ""
                excerpts[f"physical_p{pg}"] = {"chars": len(txt),
                                                "head": txt[:400].replace("\r", " ")}
            entry["key_page_excerpts"] = excerpts
        else:
            html = b.decode("utf-8", errors="replace")
            if key == "abin_retrospectiva":
                entry["date_field_hits"] = {
                    "published_at_2024_12_23": find_all(html, r"2024[-.]?12[-.]?23"),
                    "updated_at_2026_10_26": find_all(html, r"2026[-.]?10[-.]?26"),
                    "jsonld_datePublished": find_all(html, r'"datePublished"\s*:'),
                    "jsonld_dateModified": find_all(html, r'"dateModified"\s*:'),
                    "meta_article_modified": find_all(html, r'article:modified_time'),
                }
            if key == "ibge_maio":
                entry["value_date_hits"] = {
                    "minus_3_8": find_all(html, r"-3[.,]8"),
                    "date_2018_07_13": find_all(html, r"2018[-/]07[-/]13|13[/ ]julho[/ ]2018|13/07/2018"),
                    "publish_meta": find_all(html, r'"datePublished"\s*:|pubdate|published_at'),
                }
    (OUT).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    brief = {k: {"bytes": v.get("bytes"), "sha_ok": v.get("matches_expected_sha"),
                  "pages": v.get("pages"), "pages_ok": v.get("pages_match")}
              for k, v in result["files"].items()}
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    print("gaps:", result["gaps"])
    return 0


if __name__ == "__main__":
    main()
