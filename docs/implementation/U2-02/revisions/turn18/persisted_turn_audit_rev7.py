# -*- coding: utf-8 -*-
"""U2-02 rev7 独立持久化台账审计：逐树遍历 conversations/*/_system/unified_turns.sqlite
（URI mode=ro&immutable=1；零写入原库），按 raw_question 分类，并与最终probe JSON
覆盖子集分列。不硬编码root数字；HTTP响应可追溯性如实标注。"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-02/probes/evidence/persisted_turn_audit_rev7.json"
TREES = [
    "output/unified/u2_ce03_20261210T162806",
    "output/unified/u2_ce03_20261210T163300",
    "output/unified/u2_ce03_20261210T164500",
    "output/unified/u2_ce03_20261210T165200",
    "output/unified/u2_ce03_r2_20261210T170600",
    "output/unified/u2_ce03_r3_20261210T172700",
    "output/unified/u2_ce03_r6_20261210T181000",
    "output/unified/u2_ce03_r6_20261210T181200",
]
CLASS_RULES = [
    ("CE03", "2018年6月各品类销售贡献和当月总额。"),
    ("MT01_T1", "比较2018年5月与6月商品金额和环比"),
    ("MT01_T2", "换成6月和7月呢"),
    ("MT05_T1", "看一下订单差评率的近况。"),
    ("MT05_T2", "2018年6月。"),
    ("RT01", "2018年6月经营概况。"),
]


def classify(q: str) -> str:
    for name, needle in CLASS_RULES:
        if q.strip() == needle or q.strip().startswith(needle):
            return name
    return "unclassified"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit_tree(tree: str) -> dict:
    root = REPO / tree / "conversations"
    out = {"root": tree, "conversations": [], "conversation_count": 0,
            "persisted_turn_count": 0}
    if not root.is_dir():
        out["note"] = "no conversations dir"
        return out
    for conv_dir in sorted(root.iterdir()):
        db = conv_dir / "_system" / "unified_turns.sqlite"
        if not db.is_file():
            continue
        conn = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT turn_index, raw_question, task_id, state, created_at_utc "
                "FROM unified_turns ORDER BY turn_index")]
        finally:
            conn.close()
        for r in rows:
            r["class"] = classify(r["raw_question"])
        cid = conv_dir.name
        out["conversations"].append({
            "conversation_id": cid,
            "db_sha256": sha(db),
            "turn_count": len(rows),
            "turns": rows})
        out["conversation_count"] += 1
        out["persisted_turn_count"] += len(rows)
    return out


def json_covered_convs() -> set:
    """最终probe根JSON里出现的conversation_id集合（覆盖子集口径）。"""
    covered = set()
    for tree in TREES:
        for name in ["ce03_run1.json", "ce03_run2.json", "ce03_run3.json",
                      "mt05_regression.json", "rt01_regression.json",
                      "mt01_pair_regression.json", "rev6_minimal_real.json"]:
            p = REPO / tree / name
            if not p.is_file():
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("conversation_id"):
                covered.add(d["conversation_id"])
            for t in d.get("turns") or []:
                cid = (t.get("response") or {}).get("conversation_id")
                if cid:
                    covered.add(cid)
    return covered


def main() -> int:
    trees = [audit_tree(t) for t in TREES]
    covered = json_covered_convs()
    class_totals: dict = {}
    total_turns = 0
    total_convs = 0
    covered_turns = 0
    uncovered_turns = 0
    uncovered_list = []
    unclassified = []
    for t in trees:
        convs = t.get("conversations") or []
        t["covered_by_final_json"] = {"conversations": 0, "turns": 0}
        t["persisted_only_subset"] = {"conversations": [], "turns": 0,
                                        "http_response_availability": "unknown（最终probe JSON被覆盖/未含该conv；HTTP原响应不在树内）"}
        for c in convs:
            total_convs += 1
            total_turns += c["turn_count"]
            is_covered = c["conversation_id"] in covered
            if is_covered:
                t["covered_by_final_json"]["conversations"] += 1
                t["covered_by_final_json"]["turns"] += c["turn_count"]
                covered_turns += c["turn_count"]
            else:
                t["persisted_only_subset"]["conversations"].append(c["conversation_id"])
                t["persisted_only_subset"]["turns"] += c["turn_count"]
                uncovered_turns += c["turn_count"]
                uncovered_list.append({"root": t["root"], "conversation_id": c["conversation_id"],
                                        "turns": c["turn_count"],
                                        "queries": [r["raw_question"] for r in c["turns"]]})
            for r in c["turns"]:
                class_totals[r["class"]] = class_totals.get(r["class"], 0) + 1
                if r["class"] == "unclassified":
                    unclassified.append({"root": t["root"], "conversation_id": c["conversation_id"],
                                          "turn_index": r["turn_index"],
                                          "raw_question": r["raw_question"]})
    result = {
        "record_type": "U2-02 rev7 independent persisted-turn audit (read-only immutable SQLite traversal; zero writes to raw; root numbers not hardcoded)",
        "totals": {"trees": len(trees), "conversation_count": total_convs,
                    "persisted_turn_count": total_turns,
                    "class_breakdown": class_totals,
                    "covered_by_final_json_turns": covered_turns,
                    "persisted_only_turns": uncovered_turns,
                    "persisted_only_conversations": len(uncovered_list)},
        "persisted_only_details": uncovered_list,
        "unclassified_turns": unclassified,
        "http_response_availability_note": "最终JSON覆盖子集的HTTP响应在其run-record内；persisted-only子集的HTTP原响应不在树内→unknown（不以state=succeeded反推HTTP200）",
        "trees": trees,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["totals"], ensure_ascii=False, indent=1))
    print("persisted-only:", json.dumps(result["persisted_only_details"], ensure_ascii=False))
    print("unclassified:", len(unclassified))
    return 0


if __name__ == "__main__":
    main()
