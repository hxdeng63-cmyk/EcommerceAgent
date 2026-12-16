# -*- coding: utf-8 -*-
"""KB514G-review-1: determine ragflow_standalone.log timestamp format and per-hour line distribution around the publish window (counts only; redacted samples)."""
import datetime, json, pathlib, re, subprocess
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
CTR = "docker-ragflow-cpu-1"; IP = "47.238.75.100"
def x(cmd): p = subprocess.run(["docker", "exec", CTR, "sh", "-c", cmd], capture_output=True, timeout=120); return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
def red(s): return re.sub(r"ragflow-[A-Za-z0-9_\-]{8,}", "ragflow-***", re.sub(r"(?i)(bearer|token|api[_-]?key|authorization)\s*[:=]?\s*\S+", r"\1 ***", s))[:200]
R = {"record_type": "kb514g_review_applog_format", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
f = "/ragflow/logs/ragflow_standalone.log"
rc, tail, e = x(f'tail -1 {f} | cut -c1-32'); R["last_line_ts_prefix"] = tail
rc, hours, e = x(f'grep -oE "^2026-12-15[ T][0-9]{{2}}" {f} | sort | uniq -c'); R["lines_per_hour_2026-12-15"] = hours
rc, d15, e = x(f'grep -c "^2026-12-15" {f}'); R["lines_dated_2026-12-15"] = d15
# lines dated 2026-12-15 with minute 56/57/58 in any hour (UTC or local), classify
rc, w, e = x(f'grep -E "^2026-12-15[ T][0-9]{{2}}:(56|57|58)" {f} || true')
lines = [l for l in w.splitlines() if l.strip()]
cls = {"add_chunk_failed": [], "error": [], "embedding": [], "warn": [], "other": 0}
for ln in lines:
    if re.search(r"(?i)add chunk failed", ln): cls["add_chunk_failed"].append(red(ln))
    elif re.search(r"(?i)\berror\b", ln): cls["error"].append(red(ln))
    elif re.search(r"(?i)embed", ln): cls["embedding"].append(red(ln))
    elif re.search(r"(?i)warn", ln): cls["warn"].append(red(ln))
    else: cls["other"] += 1
R["minute_56_58_any_hour"] = {"lines": len(lines), "counts": {k: (len(v) if isinstance(v, list) else v) for k, v in cls.items()}, "add_chunk_failed_sample": cls["add_chunk_failed"][:3], "error_sample": cls["error"][:3], "embedding_sample": cls["embedding"][:4], "embed_ip_mentioned": sum(1 for l in lines if IP in l and re.search(r"(?i)embed", l))}
# whole-day: any 'add chunk failed' / embedding errors today (counts only), to compare with the 01:10Z failure
rc, af, e = x(f'grep -E "^2026-12-15" {f} | grep -ciE "add chunk failed"'); R["add_chunk_failed_lines_today"] = af
rc, em, e = x(f'grep -E "^2026-12-15" {f} | grep -ciE "embed"'); R["embedding_lines_today"] = em
rc, em1, e = x(f'grep -E "^2026-12-15[ T]01:1" {f} | grep -ciE "add chunk failed"'); R["add_chunk_failed_lines_0110Z_window"] = em1
(OUT / "applog_format.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
