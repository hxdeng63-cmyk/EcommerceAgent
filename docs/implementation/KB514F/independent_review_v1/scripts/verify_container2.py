# -*- coding: utf-8 -*-
"""KB514F-review-1: live container verification, part 2. READ-ONLY: docker inspect (per-field format, no Env dump),
exec of sha256sum/stat/base64/cat/grep/getent/id, a raw UDP DNS probe from inside the container to its own resolver
(127.0.0.11) via perl core Socket (no file written in the container), and an OpenSSL TLS *handshake only* probe
(no HTTP request, no auth header, full verification, no insecure flag). Writes only under C."""
import base64, datetime, hashlib, json, pathlib, subprocess
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1")
OUT = C / "out"
CTR = "docker-ragflow-cpu-1"; DOMAIN = "api.siliconflow.cn"
EXP = {"id": "c52400842a7da1ffa61f2107a8da3738cae8e7e4748743428c05962275fb66e5",
       "image": "sha256:7b19d2fa2327bd4e5d9a313b48ae3023fac8703d67592a4031d3979cda9551d5"}
R = {"record_type": "kb514f_review_container_check2", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
def run(args, timeout=60):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
def x(cmd, timeout=60): return run(["docker", "exec", CTR, "sh", "-c", cmd], timeout)
# --- inspect, one field per call (never dumps Config.Env) ---
ins = {}
for f in ("Id", "Name", "Image", "Config.Image", "State.Status", "State.StartedAt", "State.FinishedAt", "RestartCount", "Created", "HostsPath", "RestartPolicy.Name"):
    rc, o, e = run(["docker", "inspect", "--format", "{{." + f + "}}", CTR]); ins[f] = o if rc == 0 else f"ERR {e}"
R["inspect"] = ins
R["inspect_checks"] = {"id_match": ins["Id"] == EXP["id"], "image_match": ins["Image"] == EXP["image"], "running": ins["State.Status"] == "running",
    "started_at_matches_author_record": ins["State.StartedAt"] == "2026-12-14T14:25:10.651503014Z",
    "started_before_apply_window": ins["State.StartedAt"] < "2026-12-15T01:40:52Z",
    "restart_policy": ins["RestartPolicy.Name"], "restart_count_lifetime": int(ins["RestartCount"]) if ins["RestartCount"].isdigit() else ins["RestartCount"]}
# stack context: all containers' StartedAt (same 2026-12-14T14:24Z window => stack booted together; lifetime restart counters are historical)
rc, ps, e = run(["docker", "ps", "-a", "--format", "{{.Names}}"])
others = []
for name in ps.splitlines():
    rc, s, e = run(["docker", "inspect", "--format", "{{.State.StartedAt}} restarts={{.RestartCount}} created={{.Created}}", name])
    others.append({"name": name, "started_restarts_created": s})
R["stack_started_restart_created"] = others
# --- live file again (same session) ---
rc, sha_c, e = x("sha256sum /etc/hosts"); rc, st, e = x("stat -c 'uid=%u gid=%g mode=%a size=%s inode=%i mtime=%Y' /etc/hosts")
rc, b64, e = x("base64 -w0 /etc/hosts"); live = base64.b64decode(b64, validate=True)
after_frozen = (REPO / "Temp/kb514_author/KB514F/hosts_after.intended.bin").read_bytes(); before_frozen = (REPO / "Temp/kb514_author/KB514F/hosts_before.bin").read_bytes()
mtime = int(st.split("mtime=")[1]); mtime_iso = datetime.datetime.fromtimestamp(mtime, datetime.timezone.utc).isoformat()
R["file"] = {"sha256sum": sha_c, "stat": st, "bytes": len(live), "mtime_utc": mtime_iso, "mtime_equals_apply_step_01:40:53Z": mtime_iso.startswith("2026-12-15T01:40:53"),
    "live_equals_frozen_after": live == after_frozen, "prefix_equals_before": live[:len(before_frozen)] == before_frozen}
rc, gh, e = x(f"getent hosts {DOMAIN}"); rc, ga, e = x(f"getent ahostsv4 {DOMAIN}")
ips = sorted({l.split()[0] for l in (gh + "\n" + ga).splitlines() if l.strip()})
R["getent"] = {"hosts": gh, "ahostsv4": ga, "ips": ips, "only_candidate": ips == ["47.238.75.100"], "no_fakeip": not any(i.startswith(("198.18.", "198.15.")) for i in ips)}
# --- raw DNS from INSIDE the container to its own resolver (127.0.0.11 -> host 192.168.65.7), bypassing /etc/hosts ---
PERL = r'''use Socket; use strict; my $n = shift; my $q = pack("n6", 0x4b14, 0x0100, 1, 0, 0, 0); for my $l (split /\./, $n) { $q .= chr(length $l) . $l } $q .= "\0" . pack("nn", 1, 1);
socket(my $s, PF_INET, SOCK_DGRAM, 0) or die "socket"; my $sin = sockaddr_in(53, inet_aton("127.0.0.11")); send($s, $q, 0, $sin) or die "send"; my $r; recv($s, $r, 4096, 0) or die "recv";
my ($id, $fl, $qd, $an) = unpack("n4", $r); my $i = 12; for (1..$qd) { while (my $len = ord(substr($r, $i++, 1))) { $i += $len } $i += 4 } my @o;
for (1..$an) { my @lb; while (1) { my $len = ord(substr($r, $i, 1)); if ($len & 0xC0) { $i += 2; last } $i++; last if $len == 0; push @lb, substr($r, $i, $len); $i += $len }
my ($t, $c, $ttl, $rdl) = unpack("nnNn", substr($r, $i, 10)); $i += 10; my $rd = substr($r, $i, $rdl); $i += $rdl;
push @o, "A=" . join(".", unpack("C4", $rd)) . "/ttl" . $ttl if $t == 1; push @o, "CNAME" if $t == 5 } print "rcode=" . ($fl & 0xF) . " an=$an " . join(",", @o) . "\n";'''
pb64 = base64.b64encode(PERL.encode()).decode()
dns = {}
for name in (DOMAIN, "www.siliconflow.cn", "api.siliconflow.cn"):
    rc, o, e = x(f"echo {pb64} | base64 -d | perl - {name}"); dns[name] = o or e
R["container_resolver_direct_query"] = {"note": "raw UDP to 127.0.0.11 (container's own resolver), bypasses /etc/hosts; shows what the application would get from DNS alone", "answers": dns}
# --- container-side TLS handshake (OpenSSL in the image; verification ON; no HTTP request) ---
rc, ver, e = x("openssl version"); R["openssl_in_container"] = ver
rc, o1, e1 = x(f"openssl s_client -connect 47.238.75.100:443 -servername {DOMAIN} -verify_return_error -verify_hostname {DOMAIN} -CApath /etc/ssl/certs < /dev/null 2>&1", timeout=40)
keep = [l for l in o1.splitlines() if any(k in l for k in ("Verify return code", "Verification", "subject=", "issuer=", "Protocol", "Cipher", "Verification error", "verify", "CONNECTED", "error"))]
R["container_side_tls_handshake"] = {"command": f"openssl s_client -connect 47.238.75.100:443 -servername {DOMAIN} -verify_return_error -verify_hostname {DOMAIN} -CApath /etc/ssl/certs",
    "verification": "ON (default CA path, -verify_return_error, -verify_hostname); no -k/-insecure; TLS handshake only, no HTTP request, no auth header",
    "key_lines": keep[:20], "verify_ok": any("Verify return code: 0 (ok)" in l for l in keep)}
rc, o2, e2 = x(f"openssl s_client -connect 47.238.75.100:443 -servername {DOMAIN} </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -ext subjectAltName -dates 2>&1", timeout=40)
R["container_side_cert"] = o2[:600]
# negative control from inside the container: wrong SNI/hostname must FAIL verification (proves the probe really verifies)
rc, o3, e3 = x(f"openssl s_client -connect 47.238.75.100:443 -servername {DOMAIN} -verify_return_error -verify_hostname example.invalid -CApath /etc/ssl/certs < /dev/null 2>&1 | grep -i -E 'verify|error' | head -5", timeout=40)
R["container_side_tls_negative_control"] = {"lines": o3, "fails_as_expected": ("Verify return code: 0" not in o3) and ("error" in o3.lower() or "verify" in o3.lower())}
R["all_pass"] = (all(v for k, v in R["inspect_checks"].items() if isinstance(v, bool)) and R["file"]["live_equals_frozen_after"] and R["file"]["prefix_equals_before"]
    and R["getent"]["only_candidate"] and R["getent"]["no_fakeip"])
(OUT / "container_check2.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
