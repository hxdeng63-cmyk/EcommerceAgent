# -*- coding: utf-8 -*-
"""build_b39_evidence_and_link.py — B39 post-run link + union evidence tree manifest。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
RUN_DIR = "evaluation/unified/results/formal_20261212T130134"
BINDING = REPO / "docs/implementation/U2-04/evidence/final48_B39_pre_run_binding.json"
LINK_OUT = REPO / "docs/implementation/U2-04/evidence/final48_B39_post_run_link.json"
MAN_OUT = REPO / "docs/implementation/U2-04/evidence/stage_manifest.json"
ARCH_MAN = REPO / "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939/manifest.json"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


# ---------- post-run link ----------
binding = json.loads(BINDING.read_text(encoding="utf-8"))
am = json.loads(ARCH_MAN.read_text(encoding="utf-8"))
checks = []
all_equal = True
for e in am["entries"]:
    live = sha(REPO / e["path"])
    ok = live == e["sha256"]
    if not ok:
        all_equal = False
    checks.append({"path": e["path"], "start_sha": e["sha256"],
                    "end_live_sha": live, "equal": ok})
link = {
    "record_type": "U2-04 B39 formal full48 post-run link（root pre-run绑定SHA回链；22项始末实算；执行失败轮如实交付）",
    "written_at_utc": datetime.now(timezone.utc).isoformat(),
    "actual_run_dir": RUN_DIR,
    "run_utc": {"started_at_utc": "2026-12-12T05:01:34+00:00（runner日志）",
                 "completed_at_utc": "2026-12-12T05:12:57+00:00（runner日志）"},
    "pre_run_binding_path": "docs/implementation/U2-04/evidence/final48_B39_pre_run_binding.json",
    "pre_run_binding_sha256": sha(BINDING),
    "precheck_verified": "docs/implementation/U2-04/evidence/final48_B39_precheck_verified.json",
    "command": ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4",
    "run_outcome": {"ran": 48, "skipped": 0, "errors": 0, "exit_code": 0,
                     "server_stop": "graceful port_free_after=true pid_alive_after=false（runner自停）"},
    "outcome_honest": "exit0=执行完非达标：05:03-05:05窗口上游通道限流（GLM_Sub_子逸 local RPM 20 exhausted）→RT-09/RT-10/CE-01 MODEL_UNAVAILABLE真实失败+MT窗内空答级联；normal 21/32、must空、acceptance=false（原值）",
    "source_22_start_end_equal": all_equal,
    "source_checks": checks,
    "service_state_after": {"port_8774": "released（runner graceful；实测FREE）",
                             "legacy_8772": {"listener_pid": 14244,
                                              "health_path": "/api/commerce/health → 200 {status:ok}（真实健康路径实测）",
                                              "note": "runner只读观测旧端口不同健康路径若有404属正常（不同服务健康面）"}},
    "score_summary": {"path": RUN_DIR + "/score_summary.json",
                       "normal": "21/32", "governance": "16/16",
                       "acceptance_pass": False,
                       "failure_cause": "upstream_channel_rate_limit_window_2026-12-12T05:03-05:05Z"},
}
LINK_OUT.write_text(json.dumps(link, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("post-run link written; 22 equal:", all_equal)

# ---------- union evidence tree manifest ----------
idx = json.loads((REPO / "docs/implementation/runtime/"
                   "U2-04_retained_run_roots_through_B37.json").read_text(encoding="utf-8"))
delta = json.loads((REPO / "docs/implementation/runtime/"
                     "U2-04_retained_run_root_delta_through_B38.json").read_text(encoding="utf-8"))

roots = []
seen = set()
for r in (idx.get("stable_raw_roots") or []):
    p = r["path"]
    if p not in seen:
        roots.append(p)
        seen.add(p)
for key in ("stable_raw_roots", "additional_roots", "roots", "delta_roots"):
    for r in (delta.get(key) or []):
        p = r["path"] if isinstance(r, dict) else str(r)
        if p not in seen:
            roots.append(p)
            seen.add(p)
# 本轮及当前真实目录
extra_roots = [
    RUN_DIR,
    "evaluation/unified/results/formal_20261212T131922",
    "output/unified/eval_u107/formal_20261212T130134",
    "output/unified/eval_u107/formal_20261212T131922",
    "output/unified/u2_04_20261212T132500", "output/unified/u2_04_20261212T133500",
    "output/unified/u2_04_20261212T134000", "output/unified/u2_04_20261212T134500",
    "output/unified/u2_04_20261212T140500",
    "docs/implementation/U2-04/probes", "docs/implementation/U2-04/evidence",
    "docs/implementation/U2-04/revisions", "docs/implementation/U2-04/incident_I2_restore",
    "docs/implementation/U2-04/source_archive_final48_20261211T091650",
    "docs/implementation/U2-04/source_archive_final48_v2_20261211T093353",
    "docs/implementation/U2-04/source_archive_final48_v3_20261211T104220",
    "docs/implementation/U2-04/source_archive_final48_v4_20261211T142752",
    "docs/implementation/U2-04/source_archive_final48_v5_20261211T144204",
    "docs/implementation/U2-04/source_archive_final48_v6_20261212T092219",
    "docs/implementation/U2-04/source_archive_final48_v7_20261212T121959",
    "docs/implementation/U2-04/source_archive_final48_v8_20261212T123857",
    "docs/implementation/U2-04/source_archive_final48_v9_20261212T125939",
    "docs/implementation/U2-03/evidence/render",
]
for p in extra_roots:
    if p not in seen:
        roots.append(p)
        seen.add(p)

SELF = str(MAN_OUT).replace("\\", "/")
VOLATILE = {
    str(REPO / "docs/implementation/U2-04/evidence/u2_report_preflight_stdout.txt").replace("\\", "/"),
    str(REPO / "docs/implementation/U2-04/evidence/u2_gate_baseline_stdout.txt").replace("\\", "/"),
}
man = {"record_type": "U2-04 B39 cumulative evidence tree（root retained 51树8173文件索引+B38 delta7树72文件+本B39轮+归档v1-v9+probes/evidence/revisions/incident；从实际文件重建；rows逐文件SHA/bytes；自指/易变stdout排除）",
        "retained_index_sources": [
            "docs/implementation/runtime/U2-04_retained_run_roots_through_B37.json（9fb0633c…）",
            "docs/implementation/runtime/U2-04_retained_run_root_delta_through_B38.json（3835bf84…）"],
        "roots": [], "files": {}, "absent_roots": []}
n = 0
missing_roots = []
for root in roots:
    rp = REPO / root
    if not rp.is_dir():
        missing_roots.append(root)
        continue
    man["roots"].append(root)
    for r, _, fs in os.walk(rp):
        for f in sorted(fs):
            fp = Path(r) / f
            rel = str(fp).replace("\\", "/")
            ap = str(fp).replace("\\", "/")
            if ap == SELF or ap in VOLATILE:
                continue
            try:
                man["files"][rel] = {"sha256": sha(fp), "bytes": fp.stat().st_size}
                n += 1
            except OSError:
                pass
man["absent_roots"] = missing_roots
man["root_count"] = len(man["roots"])
man["file_count"] = n
man["written_at_utc"] = datetime.now(timezone.utc).isoformat()
MAN_OUT.write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("union manifest rebuilt:", n, "files |", len(man["roots"]), "roots | absent:", missing_roots)
