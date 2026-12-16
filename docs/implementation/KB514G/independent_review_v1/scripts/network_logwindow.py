# -*- coding: utf-8 -*-
"""KB514G-review-1: light network re-check (read-only) + sanitized container log-window classification for the publish window.
No network changes; no raw log dump (counts + redacted classification only); writes only under C."""
import datetime, json, pathlib, re, socket, ssl, struct, subprocess, time
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
CTR = "docker-ragflow-cpu-1"; DOMAIN = "api.siliconflow.cn"; IP = "47.238.75.100"
R = {"record_type": "kb514g_review_network_logwindow", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
def run(args, timeout=120):
    p = subprocess.run(args, capture_output=True, timeout=timeout); return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
rc, sha_h, e = run(["docker", "exec", CTR, "sha256sum", "/etc/hosts"]); R["hosts_sha_in_container"] = sha_h.split()[0] if sha_h else None
R["hosts_sha_still_dcd3"] = R["hosts_sha_in_container"] == "dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78"
rc, ins, e = run(["docker", "inspect", "--format", "{{.State.StartedAt}} {{.State.Status}} {{.Image}}", CTR]); R["container"] = ins
R["container_identity_ok"] = ins.startswith("2026-12-14T14:25:10") and " running " in ins and "sha256:7b19d2fa2327bd4e5d9a313b48ae3023fac8703d67592a4031d3979cda9551d5" in ins
rc, gh, e = run(["docker", "exec", CTR, "getent", "hosts", DOMAIN]); R["getent_in_container"] = gh
def udp(server, name):
    tid = int(time.time() * 1000) & 0xFFFF
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(l)]) + l.encode() for l in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(6)
    try: s.sendto(q, (server, 53)); data, _ = s.recvfrom(4096)
    finally: s.close()
    an = struct.unpack(">H", data[6:8])[0]; i = 12
    while data[i]: i += 1 + data[i]
    i += 4; ips = []
    for _ in range(an):
        if data[i] & 0xC0: i += 2
        else:
            while data[i]: i += 1 + data[i]
            i += 1
        t, c, ttl, rdl = struct.unpack(">HHIH", data[i:i + 10]); i += 10
        if t == 1: ips.append(".".join(str(b) for b in data[i:i + rdl]))
        i += rdl
    return ips
R["named_udp"] = {}
for srv in ("223.5.5.5", "119.29.29.29"):
    try: R["named_udp"][srv] = udp(srv, DOMAIN)
    except Exception as ex: R["named_udp"][srv] = "ERR " + type(ex).__name__
R["both_named_contain_ip"] = all(IP in v for v in R["named_udp"].values() if isinstance(v, list))
try:
    ctx = ssl.create_default_context()
    with socket.create_connection((IP, 443), timeout=10) as raw, ctx.wrap_socket(raw, server_hostname=DOMAIN) as ts:
        c = ts.getpeercert(); subj = dict(p for rdn in c.get("subject", ()) for p in rdn)
        R["host_tls"] = {"ok": True, "version": ts.version(), "check_hostname": ctx.check_hostname, "verify_mode": "CERT_REQUIRED", "cn": subj.get("commonName"), "notAfter": c.get("notAfter")}
except Exception as ex: R["host_tls"] = {"ok": False, "error": type(ex).__name__}
rc, ossl, e = run(["docker", "exec", CTR, "sh", "-c", f"openssl s_client -connect {IP}:443 -servername {DOMAIN} -verify_return_error -verify_hostname {DOMAIN} -CApath /etc/ssl/certs </dev/null 2>&1 | grep -E 'Verify return code|subject='"])
R["container_tls_handshake"] = ossl; R["container_tls_ok"] = "Verify return code: 0 (ok)" in ossl
def red(s): return re.sub(r"ragflow-[A-Za-z0-9_\-]{8,}", "ragflow-***", re.sub(r"(?i)(bearer|token|api[_-]?key|authorization)\s*[:=]?\s*\S+", r"\1 ***", str(s)))[:160]
def logwin(since, until):
    p = subprocess.run(["docker", "logs", "--since", since, "--until", until, "--timestamps", CTR], capture_output=True, timeout=120)
    lines = ((p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")).splitlines()
    cls = {"add_chunk_failed": [], "error": [], "embedding": [], "warn": [], "other": 0}
    for ln in lines:
        if re.search(r"(?i)add chunk failed", ln): cls["add_chunk_failed"].append(red(ln))
        elif re.search(r"(?i)\berror\b", ln): cls["error"].append(red(ln))
        elif re.search(r"(?i)embed", ln): cls["embedding"].append(red(ln))
        elif re.search(r"(?i)warn", ln): cls["warn"].append(red(ln))
        else: cls["other"] += 1
    return {"since": since, "until": until, "lines": len(lines), "counts": {k: (len(v) if isinstance(v, list) else v) for k, v in cls.items()}, "add_chunk_failed_sample": cls["add_chunk_failed"][:3], "error_sample": cls["error"][:3], "embedding_sample": cls["embedding"][:3]}
R["log_window_publish_05:57:00-05:58:05Z"] = logwin("2026-12-15T05:57:00Z", "2026-12-15T05:58:05Z")
R["log_window_wide_05:55-06:00Z"] = logwin("2026-12-15T05:55:00Z", "2026-12-15T06:00:00Z")
R["log_note"] = "classification counts only; raw lines not dumped. 0 lines in window == author's record; no upstream embedding success log exists either way."
R["all_pass"] = R["hosts_sha_still_dcd3"] and R["container_identity_ok"] and R["both_named_contain_ip"] and R["host_tls"]["ok"] and R["container_tls_ok"]
(OUT / "network_logwindow.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
