# -*- coding: utf-8 -*-
"""record_fix_rev8.py — B19→rev8 最小记录修正脚本（只改报告字段；零源码/raw/audit改动）。

修正：①run_record_subset.final_probe_json_turn_records 46→44（与coverage_split一致）；
②口径命名澄清——根JSON文件数(33, 排summary)/其覆盖turn(44)/持久化turn(46)/conv(36)
四口径分列，废除run-record混指；rev3'8条run-record'改'6根JSON文件覆盖8turn'；
③revision=rev8、顶层/内层actor actual_execution_turn=20；④勘误E9入档。
changed_files 增补 revisions/turn19 归档对本脚本实SHA；self 项维持路径字符串约定。
"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-02")
REPORT = os.path.join(U2, "execution_report.json")
MD = os.path.join(U2, "execution_report.md")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


r = json.load(open(REPORT, encoding="utf-8"))
assert r["revision"] == "rev7", "expected rev7 input"

# ① 覆盖子集计数一致性（preflight 强化项）
subset = r["denominator"]["run_record_subset"]
subset.pop("final_probe_json_turn_records", None)
subset.pop("note", None)
subset["root_json_files_excluding_summary"] = 33
subset["root_json_covered_turns"] = 44
subset["terminology"] = ("四口径分列：根JSON文件数(33, 排summary.json) / 其覆盖turn(44) / "
                          "持久化turn(46) / conv(36)；不再用run-record一词同时代指文件与turn")
subset["per_generation_root_files"] = {"B13四树": 5 * 4, "B14_r2": 5, "B15_r3": 6,
                                        "rev6两树": 2}

# ② rev3 命名澄清
r["denominator"]["rev3_eight_reframed"] = (
    "rev3最终probe为6根JSON文件中的mt01_pair等3份覆盖8 turn（r3树6根文件含3条CE03+MT05两轮+RT01+MT01配对）；"
    "另r3旧MT01真处理2 turn/1conv（期望表更正引发API复跑，产品source当时未改、失败属探针断言；其HTTP响应unknown）"
    "——根JSON文件数/覆盖turn/持久化turn/conv分列，不再称'8条run-record'")

# ③ 版本/actor
r["revision"] = "rev8"
r["actual_execution_turn"] = 20
r["executor"]["actual_execution_turn"] = 20
r["executor"]["prev_closed_turn"] = 19

# ④ 勘误 E9
r["errata"].append({
    "id": "E9",
    "what": "B19 rev7 denominator.run_record_subset.final_probe_json_turn_records=46 与 "
            "coverage_split.covered_by_final_json_turns=44 矛盾（把持久化turn误标为根JSON覆盖数）；"
            "且'8条run-record'混用文件/turn两口径",
    "correction": "独立只读核实：根JSON文件(排summary)=33、覆盖turn=44、持久化46/36；"
                  "final_probe覆盖数修正为44；四口径分列命名落地；rev3改为'6根JSON文件覆盖8turn'"
})
r["written_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
r["ready_note"] = ("最终报告字段一致性修正（preflight强化项）：覆盖子集44与根JSON口径对齐；"
                    "四口径命名分列；源/raw/audit零改；B18已测source按SHA复用；交同一原flash C实际22回合review3")

# changed_files 增补（归档对+本脚本）
cf = r["changed_files"]
have = {e["path"] for e in cf}
for path, kind in [("docs/implementation/U2-02/revisions/turn19/execution_report.json", "archive_b19_rev7"),
                    ("docs/implementation/U2-02/revisions/turn19/execution_report.md", "archive_b19_rev7"),
                    ("docs/implementation/U2-02/record_fix_rev8.py", "record_fix_script")]:
    if path not in have:
        cf.append({"path": path, "sha256": sha(path), "kind": kind})

with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(r, f, ensure_ascii=False, indent=1)
    f.write("\n")

# MD 最小一致性修正
md = open(MD, encoding="utf-8").read()
md = md.replace("# U2-02 执行报告 rev7：持久化台账纠正（turn19）",
                "# U2-02 执行报告 rev8：最终字段一致性修正（turn20）")
md = md.replace("**actual_execution_turn=19**（前次 CLOSED18", "**actual_execution_turn=20**（前次 CLOSED19")
md = md.replace("- run-record 38+8、turn 46、conv 36 三口径分列。",
                "- 根JSON文件(排summary)=33、其覆盖turn=44、持久化turn=46、conv=36——四口径分列（废除run-record混指）。")
md = md.replace("- rev3最终8=最终probe JSON run-record；",
                "- rev3最终8=6根JSON文件覆盖8turn（r3树）；")
md = md.replace("## 语义边界", 
                "## 勘误 E9（本次）\n- B19 rev7 coverage_split=44 与 final_probe覆盖数=46 矛盾已修（独立只读核实33文件/44turn/46·36）；四口径命名分列；rev3'8条run-record'改'6根JSON文件覆盖8turn'。\n\n## 语义边界")
with open(MD, "w", encoding="utf-8", newline="\n") as f:
    f.write(md)

print("rev8 record fix written")
