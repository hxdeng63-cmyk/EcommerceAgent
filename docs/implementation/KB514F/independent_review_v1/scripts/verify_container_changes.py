# -*- coding: utf-8 -*-
"""KB514F-review-1: container root-fs change inventory (READ-ONLY find by mtime; names + mtimes only, no content).
Window of interest = author's KB514F batch 2026-12-15T01:36:00Z..01:45:00Z; plus everything newer than the /etc/hosts append."""
import datetime, json, pathlib, subprocess
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1"); OUT = C / "out"
CTR = "docker-ragflow-cpu-1"
def find(extra):
    p = subprocess.run(["docker", "exec", CTR, "find", "/", "-xdev", "-type", "f", *extra, "-printf", "%TY-%Tm-%TdT%TH:%TM:%TSZ %p\n"], capture_output=True, timeout=300)
    rows = []
    for l in p.stdout.decode("utf-8", "replace").splitlines():
        if " " in l:
            t, path = l.split(" ", 1); rows.append({"mtime_utc": t[:19] + "Z", "path": path})
    return sorted(rows, key=lambda r: r["mtime_utc"])
LOGISH = ("/log/", ".log", "/logs/", "/cache/", ".cache", "/tmp/")
def cls(path): return "log_or_cache" if any(k in path for k in LOGISH) else "NON_LOG"
R = {"record_type": "kb514f_review_container_change_inventory", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "note": "root filesystem only (-xdev); bind-mounted volumes under /data etc. are not scanned; names/mtimes only"}
win = find(["-newermt", "2026-12-15 01:36:00 UTC", "!", "-newermt", "2026-12-15 01:45:00 UTC"])
newer = find(["-newer", "/etc/hosts"])
for r in win: r["class"] = cls(r["path"])
for r in newer: r["class"] = cls(r["path"])
R["in_batch_window_01:36-01:45Z"] = {"total": len(win), "non_log": [r for r in win if r["class"] == "NON_LOG"], "log_or_cache": [r for r in win if r["class"] != "NON_LOG"]}
R["newer_than_hosts_append"] = {"total": len(newer), "non_log": [r for r in newer if r["class"] == "NON_LOG"], "log_or_cache_count": sum(1 for r in newer if r["class"] != "NON_LOG"),
                                "log_or_cache_sample": [r["path"] for r in newer if r["class"] != "NON_LOG"][:12]}
R["only_hosts_changed_in_window_non_log"] = [r["path"] for r in R["in_batch_window_01:36-01:45Z"]["non_log"]] == ["/etc/hosts"]
(OUT / "container_changes.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
