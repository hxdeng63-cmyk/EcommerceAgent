# -*- coding: utf-8 -*-
"""KB514G-review-1: (a) fresh named-resolver UDP check with the robust parser; (b) sanitized classification of the in-container
RAGFlow app log (ragflow_standalone.log) for the publish time window (counts + redacted samples only; no raw dump)."""
import datetime, json, pathlib, re, socket, struct, subprocess, time
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
CTR = "docker-ragflow-cpu-1"; DOMAIN = "api.siliconflow.cn"; IP = "47.238.75.100"
R = {"record_type": "kb514g_review_dns_applog", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
def parse_dns(data):
    def name(i):
        parts = []
        while True:
            l = data[i]
            if l & 0xC0 == 0xC0: ptr = ((l & 0x3F) << 8) | data[i + 1]; sub, _ = name(ptr); parts.append(sub); return ".".join(p for p in parts if p), i + 2
            if l == 0: return ".".join(p for p in parts if p), i + 1
            parts.append(data[i + 1:i + 1 + l].decode("ascii", "replace")); i += 1 + l
    tid, flags, qd, an = struct.unpack(">HHHH", data[:8]); i = 12
    for _ in range(qd): _, i = name(i); i += 4
    recs = []
    for _ in range(an):
        n, i = name(i); t, c, ttl, rdl = struct.unpack(">HHIH", data[i:i + 10]); i += 10; rd = data[i:i + rdl]
        recs.append({"type": {1: "A", 5: "CNAME"}.get(t, t), "ttl": ttl, "value": ".".join(str(b) for b in rd) if t == 1 else (name(i)[0] if t == 5 else rd.hex())}); i += rdl
    return {"rcode": flags & 0xF, "answers": recs}
def udp(server):
    tid = int(time.time() * 1000) & 0xFFFF
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(l)]) + l.encode() for l in DOMAIN.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(6)
    try: s.sendto(q, (server, 53)); data, _ = s.recvfrom(4096)
    finally: s.close()
    return parse_dns(data)
R["named_udp"] = {}
for srv in ("223.5.5.5", "119.29.29.29"):
    try: r = udp(srv); R["named_udp"][srv] = {"rcode": r["rcode"], "a": [x["value"] for x in r["answers"] if x["type"] == "A"], "cname": [x["value"] for x in r["answers"] if x["type"] == "CNAME"]}
    except Exception as ex: R["named_udp"][srv] = {"error": type(ex).__name__}
R["both_named_contain_ip"] = all(isinstance(v, dict) and IP in v.get("a", []) for v in R["named_udp"].values()) and len(R["named_udp"]) == 2
# in-container app log: locate + classify the publish window (UTC 05:56:30-05:58:30; container TZ +0800 => 13:56:30-13:58:30 if local)
def x(cmd): p = subprocess.run(["docker", "exec", CTR, "sh", "-c", cmd], capture_output=True, timeout=120); return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
rc, ls, e = x("ls -la /ragflow/logs/ 2>/dev/null | head -12 || echo NO_DIR"); R["app_log_dir_listing"] = ls[:800]
rc, meta, e = x('f=/ragflow/logs/ragflow_standalone.log; if [ -f "$f" ]; then echo "bytes=$(wc -c < $f) lines=$(wc -l < $f) mtime=$(stat -c %y $f)"; echo "UTC_window_lines=$(grep -cE "2026-12-15[ T](05:5[6-8])" $f)"; echo "LOCAL_window_lines=$(grep -cE "2026-12-15[ T](13:5[6-8])" $f)"; echo "first_ts=$(head -1 $f | grep -oE "2026-[0-9T:.-]+Z?" | head -1)"; echo "last_ts=$(tail -1 $f | grep -oE "2026-[0-9T:.-]+Z?" | head -1)"; else echo NO_FILE; fi')
R["app_log_meta"] = meta
def red(s): return re.sub(r"ragflow-[A-Za-z0-9_\-]{8,}", "ragflow-***", re.sub(r"(?i)(bearer|token|api[_-]?key|authorization)\s*[:=]?\s*\S+", r"\1 ***", s))[:200]
rc, w, e = x('f=/ragflow/logs/ragflow_standalone.log; [ -f "$f" ] && grep -E "2026-12-15[ T](05:5[6-8]|13:5[6-8])" $f || true')
lines = [l for l in w.splitlines() if l.strip()]
cls = {"add_chunk_failed": [], "error": [], "embedding": [], "warn": [], "other": 0, "embed_ip_mentioned": 0}
for ln in lines:
    if re.search(r"(?i)add chunk failed", ln): cls["add_chunk_failed"].append(red(ln))
    elif re.search(r"(?i)\berror\b", ln): cls["error"].append(red(ln))
    elif re.search(r"(?i)embed", ln): cls["embedding"].append(red(ln))
    elif re.search(r"(?i)warn", ln): cls["warn"].append(red(ln))
    else: cls["other"] += 1
    if IP in ln and re.search(r"(?i)embed", ln): cls["embed_ip_mentioned"] += 1
R["app_log_window_classification"] = {"window": "2026-12-15 05:56-05:58 UTC (and 13:56-13:58 local-echo)", "lines": len(lines), "counts": {k: (len(v) if isinstance(v, list) else v) for k, v in cls.items()},
    "add_chunk_failed_sample": cls["add_chunk_failed"][:3], "error_sample": cls["error"][:3], "embedding_sample": cls["embedding"][:4],
    "note": "redacted classification only; raw lines not dumped"}
R["all_pass"] = R["both_named_contain_ip"]
(OUT / "dns_applog.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
