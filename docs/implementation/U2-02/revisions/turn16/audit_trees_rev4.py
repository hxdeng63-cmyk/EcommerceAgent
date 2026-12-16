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
                "mt01_pair_regression.json", "summary.json"]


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
        failed = [c["check"] for c in (d.get("checks") or d.get("original_scorer_mt05_checks") or [])
                  if not c.get("ok")]
        rec["records"][name] = {
            "record_sha256": sha(p),
            "thread_id": d.get("thread_id"),
            "conversation_id": d.get("conversation_id"),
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
    audit = {"record_type": "U2-02 rev4 all-six-tree raw audit (pure read; zero writes to raw)",
              "trees": [audit_tree(t) for t in trees]}
    total_turns = 0
    conv_ids = []
    all_fail = {}
    for t in audit["trees"]:
        turns = sum(r["turn_count"] for r in t["records"].values()
                    if isinstance(r, dict) and "turn_count" in r)
        t["turn_records"] = turns
        total_turns += turns
        conv_ids += [r["conversation_id"] for r in t["records"].values()
                     if isinstance(r, dict) and r.get("conversation_id")]
        fails = {k: len(v["run_check_failures"]) for k, v in t["records"].items()
                 if isinstance(v, dict) and v.get("run_check_failures")}
        if fails:
            all_fail[t["root"]] = fails
    audit["totals"] = {"trees": len(trees), "turn_records_total": total_turns,
                        "distinct_conversation_ids": len(set(conv_ids)),
                        "conversation_id_list": sorted(set(conv_ids)),
                        "trees_with_run_check_failures": all_fail}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(audit["totals"], ensure_ascii=False, indent=1))
    for t in audit["trees"]:
        print(t["root"], "| files:", t["file_count"], "| turn_records:", t["turn_records"],
              "| convs:", len({r.get("conversation_id") for r in t["records"].values()
                               if isinstance(r, dict)}))
    return 0


if __name__ == "__main__":
    main()
