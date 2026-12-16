# -*- coding: utf-8 -*-
"""cases.json 校验器：输入绑定、确定性重算、完整性、逐字证据、查询泄露检查。
输出 validation_report.json（不含任何文件自身 hash，避免自指）。"""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import gen_candidates as gc

REPO = Path(r"E:\python\code\MultiAgent")
MANIFEST = REPO / "data/processed/m4_reviews/corpus_manifest.json"
MAP = REPO / "data/processed/m4_reviews/review_key_map.jsonl"

HEX32 = re.compile(r"\b[0-9a-f]{32}\b")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    doc = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    checks = []
    ok_all = True

    def check(name, ok, detail=""):
        nonlocal ok_all
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        ok_all = ok_all and bool(ok)

    # 1) input binding
    binding = doc["input_binding"]
    check("manifest_sha_matches", sha(MANIFEST) == binding["corpus_manifest_sha256"])
    check("review_key_map_sha_matches", sha(MAP) == binding["review_key_map_sha256"])
    rows = gc.load()
    text_by_key = {r["key"]: r["text_full"] if "text_full" in r else None for r in rows} if False else {}
    full = {}
    with MAP.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            full[r["review_key"]] = r["text"]["sanitized_text"] or ""

    # 2) determinism + membership
    for case in doc["cases"]:
        pid = case["pair_id"]
        c1 = [r["key"] for r in gc.candidates(rows, gc.FILTERS[pid])]
        c2 = [r["key"] for r in gc.candidates(rows, gc.FILTERS[pid])]
        check(f"{pid}:deterministic_rerun", c1 == c2)
        check(f"{pid}:candidates_match_frozen", c1 == case["candidate_keys"])
        check(f"{pid}:min_candidates", len(case["candidate_keys"]) >= 5)
        check(f"{pid}:relevant_subset", set(case["relevant_keys"]) <= set(case["candidate_keys"]))
        check(f"{pid}:relevant_nonempty", 1 <= len(case["relevant_keys"]) <= 5)
        jk = list(case["judgments"].keys())
        check(f"{pid}:judgments_cover_candidates", sorted(jk) == sorted(case["candidate_keys"]))
        rel_from_j = [k for k in case["candidate_keys"] if case["judgments"][k]["relevant"] == 1]
        check(f"{pid}:relevant_flags_consistent", rel_from_j == case["relevant_keys"])
        # bilingual pair: queries 恰 zh+pt
        langs = [q["lang"] for q in case["queries"]]
        check(f"{pid}:bilingual_pair", sorted(langs) == ["pt", "zh"] and all(q["query"].strip() for q in case["queries"]))
        # query 泄露检查：不含 key/32hex/序号形态
        leak = [q["lang"] for q in case["queries"]
                if "rk_" in q["query"] or HEX32.search(q["query"])]
        check(f"{pid}:query_no_id_leak", not leak, str(leak))
        # evidence 逐字校验
        bad_ev = []
        for k, j in case["judgments"].items():
            if j["relevant"] == 1:
                if not j.get("evidence") or j["evidence"] not in full.get(k, ""):
                    bad_ev.append(k)
        check(f"{pid}:evidence_verbatim", not bad_ev, str(bad_ev))

    # 3) 结构完整性
    check("ten_pairs", len(doc["cases"]) == 10)
    check("status_gate", doc["status"] == "awaiting_final_corpus_gate")
    check("label_source", doc["label_source"] == "agent_assisted" and doc["human_confirmed"] is False)

    report = {
        "record_type": "M4 semantic label support validation report（不含自身/其他文件 hash）",
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "time_source": "system_clock_utc",
        "input_binding": binding,
        "checks": checks,
        "all_ok": ok_all,
    }
    (HERE / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_ok": ok_all, "checks": len(checks)}, ensure_ascii=False))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
