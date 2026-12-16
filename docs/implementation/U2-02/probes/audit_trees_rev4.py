# -*- coding: utf-8 -*-
"""rev4 纯审计：逐根读取6棵 u2_ce03* 树真实 turn-record（零LLM/SQL/网络/零写入raw）。"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

REPO = Path(".")
OUT = Path("docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json")
SUITE_FILES = ["ce03_run1.json", "ce03_run2.json", "ce03_run3.json",
                "mt05_regression.json", "rt01_regression.json",
                "mt01_pair_regression.json", "summary.json",
                "rev6_minimal_real.json"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit_tree(root: Path) -> dict:
    rec = {"root": root.as_posix(), "file_count": 0, "records": {}, "summary": None}
    for r, _, fs in os.walk(root):
        rec["file_count"] += len(fs)
    for name in SUITE_FILES:
        p = root / name
        if not p.is_file():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if name == "summary.json":
            rec["summary"] = {"all_passed": d.get("all_passed"),
                               "runs": d.get("runs")}
            continue
        turns = d.get("turns") or []
        # rev5（root观察）：conversation_ids 全量提取——顶层 $.conversation_id
        #（ce03）与 $.turns[*].response.conversation_id（MT05/RT01/MT01 嵌套）并集
        cids = set()
        if d.get("conversation_id"):
            cids.add(d["conversation_id"])
        for t in turns:
            cid = (t.get("response") or {}).get("conversation_id")
            if cid:
                cids.add(cid)
        failed = [c["check"] for c in (d.get("checks") or d.get("original_scorer_mt05_checks")
                                        or [c for group in (d.get("checks_ce03"),
                                                             d.get("checks_mt01_t1"),
                                                             d.get("checks_mt01_t2"))
                                             for c in (group or [])])
                  if not c.get("ok")]
        rec["records"][name] = {
            "record_sha256": sha(p),
            "conversation_id_top": d.get("conversation_id"),
            "conversation_ids": sorted(cids),
            "turn_count": len(turns),
            "http_status": [t.get("http_status") for t in turns],
            "task_ids": [t.get("response", {}).get("task_id") for t in turns],
            "states": [t.get("response", {}).get("state") for t in turns],
            "queries": [t.get("query") for t in turns],
            "run_check_failures": failed,
            "run_checks_total": len(d.get("checks") or
                                     d.get("original_scorer_mt05_checks") or []),
            "passed": d.get("passed"),
        }
    return rec


def main() -> int:
    base = Path("output/unified")
    trees = sorted(root for root in base.iterdir()
                   if root.is_dir() and root.name.startswith("u2_ce03"))
    audit = {"record_type": "U2-02 rev5 all-six-tree raw audit (pure read; conversation_ids full extraction incl. nested $.turns[*].response.conversation_id; zero writes to raw)",
              "trees": [audit_tree(t) for t in trees]}
    total_turns = 0
    all_cids = set()
    ce03_cids = set()
    for t in audit["trees"]:
        turns = sum(r["turn_count"] for r in t["records"].values()
                    if isinstance(r, dict) and "turn_count" in r)
        t["turn_records"] = turns
        total_turns += turns
        t["distinct_conversation_ids"] = len({c for r in t["records"].values()
                                               if isinstance(r, dict)
                                               for c in r.get("conversation_ids", [])})
        for r in t["records"].values():
            if not isinstance(r, dict):
                continue
            all_cids |= set(r.get("conversation_ids") or [])
            if r.get("record_sha256") and r.get("conversation_ids") is not None \
                    and "ce03_run" in str(list(t["records"].keys())):
                pass
        for name, r in t["records"].items():
            if isinstance(r, dict) and name.startswith("ce03_run"):
                ce03_cids |= set(r.get("conversation_ids") or [])
    audit["totals"] = {"trees": len(trees), "turn_records_total": total_turns,
                        "distinct_conversation_ids_total": len(all_cids),
                        "ce03_conversation_ids": len(ce03_cids),
                        "regression_conversation_ids": len(all_cids - ce03_cids),
                        "conversation_id_list": sorted(all_cids)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in audit["totals"].items() if k != "conversation_id_list"},
                     ensure_ascii=False, indent=1))
    for t in audit["trees"]:
        print(t["root"], "| files:", t["file_count"], "| turn_records:", t["turn_records"],
              "| distinct_convs:", t["distinct_conversation_ids"])
    return 0


if __name__ == "__main__":
    main()
