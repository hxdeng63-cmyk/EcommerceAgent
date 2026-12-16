# -*- coding: utf-8 -*-
"""build_manifest.py — U2-04 B25 全总账 manifest（所有attempt树/阶段docs；自指/易变排除）。"""
import hashlib
import json
import os

man = {"record_type": "U2-04 B25 total-account manifest（三完整full48轮+002423部分启动失败树+独立CI06轮+NF1/NF1v1/语义/local迭代树+阶段docs；raw零改；自指与易变stdout排除）",
        "roots": [], "files": {}}
roots = [
    "evaluation/unified/results/formal_20261211T002423",
    "evaluation/unified/results/formal_20261211T002446",
    "evaluation/unified/results/formal_20261211T005625",
    "evaluation/unified/results/formal_20261211T011804",
    "evaluation/unified/results/formal_20261211T085444",
    "output/unified/eval_u107/formal_20261211T002446",
    "output/unified/eval_u107/formal_20261211T005625",
    "output/unified/eval_u107/formal_20261211T011804",
    "output/unified/u2_04_20261211T002500",
    "output/unified/u2_04_20261211T003300",
    "output/unified/u2_04_20261211T004100",
    "output/unified/u2_04_20261211T005200",
    "output/unified/u2_04_20261211T011000",
    "output/unified/u2_04_20261211T013000",
    "output/unified/u2_04_20261211T014500",
    "output/unified/u2_04_20261211T021500",
    "output/unified/u2_04_20261211T091500",
    "output/unified/eval_u107/formal_20261211T085424",
    "output/unified/eval_u107/formal_20261211T085444",
    "docs/implementation/U2-04/probes",
    "docs/implementation/U2-04/evidence",
    "docs/implementation/U2-04/addenda",
    "docs/implementation/U2-04/snapshots",
    "docs/implementation/U2-03/evidence/render",
]
SELF = os.path.abspath("docs/implementation/U2-04/evidence/stage_manifest.json").replace(os.sep, "/")
VOLATILE = {os.path.abspath("docs/implementation/U2-04/evidence/u2_report_preflight_stdout.txt").replace(os.sep, "/"),
             os.path.abspath("docs/implementation/U2-04/evidence/u2_gate_baseline_stdout.txt").replace(os.sep, "/")}
n = 0
for root in roots:
    if not os.path.isdir(root):
        continue
    man["roots"].append(root)
    for r, _, fs in os.walk(root):
        for f in sorted(fs):
            p = os.path.join(r, f).replace(os.sep, "/")
            ap = os.path.abspath(p).replace(os.sep, "/")
            if ap == SELF or ap in VOLATILE:
                continue
            try:
                man["files"][p] = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(),
                                    "bytes": os.path.getsize(p)}
                n += 1
            except OSError:
                pass
man["file_count"] = n
man["excluded_note"] = "stage_manifest.json自指排除；两份preflight/gate stdout留盘不入（易变自指）；per-B25纪律"
out = "docs/implementation/U2-04/evidence/stage_manifest.json"
with open(out, "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("manifest:", n, "files |", len(man["roots"]), "roots")
