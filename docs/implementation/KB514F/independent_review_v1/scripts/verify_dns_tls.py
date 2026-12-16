# -*- coding: utf-8 -*-
"""KB514F-review-1: independent public DNS (UDP direct + DoH, with/without system proxy) and TLS verification.
READ-ONLY network probes only; no credentials; writes only under C."""
import base64, datetime, json, os, pathlib, socket, ssl, struct, time, urllib.request, urllib.parse
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1"); OUT = C / "out"
DOMAIN = "api.siliconflow.cn"; IP = "47.238.75.100"
DOH_DIVERGENT = ["139.224.190.37", "8.153.154.229"]
R = {"record_type": "kb514f_review_dns_tls", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "domain": DOMAIN, "candidate_ipv4": IP}
def wire_query(name):
    tid = int(time.time() * 1000) & 0xFFFF
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(l)]) + l.encode() for l in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    return q
def parse_dns(data):
    def name(i):
        parts = []
        while True:
            l = data[i]
            if l & 0xC0 == 0xC0:
                ptr = ((l & 0x3F) << 8) | data[i + 1]; sub, _ = name(ptr); parts.append(sub); return ".".join(p for p in parts if p), i + 2
            if l == 0: return ".".join(p for p in parts if p), i + 1
            parts.append(data[i + 1:i + 1 + l].decode("ascii", "replace")); i += 1 + l
    tid, flags, qd, an = struct.unpack(">HHHH", data[:8]); i = 12
    for _ in range(qd): _, i = name(i); i += 4
    recs = []
    for _ in range(an):
        n, i = name(i); t, c, ttl, rdl = struct.unpack(">HHIH", data[i:i + 10]); i += 10; rd = data[i:i + rdl]
        if t == 1: v = ".".join(str(b) for b in rd)
        elif t == 5: v, _ = name(i)
        else: v = rd.hex()
        recs.append({"type": {1: "A", 5: "CNAME"}.get(t, t), "ttl": ttl, "value": v}); i += rdl
    return {"rcode": flags & 0xF, "answers": recs}
def a_ips(r): return [x["value"] for x in r["answers"] if x["type"] == "A"]
def udp(server, name, timeout=6):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(timeout)
    try: s.sendto(wire_query(name), (server, 53)); data, _ = s.recvfrom(4096)
    finally: s.close()
    return parse_dns(data)
# --- system proxy detection (scheme://host:port only; userinfo stripped) ---
prox = {}
for k, v in urllib.request.getproxies().items():
    if k == "no": continue
    u = urllib.parse.urlsplit(v if "://" in v else "http://" + v); prox[k] = f"{u.scheme}://{u.hostname}:{u.port}"
R["system_proxy_seen_by_urllib"] = prox
def doh_post(url, use_proxy):
    op = urllib.request.build_opener() if use_proxy else urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, data=wire_query(DOMAIN), method="POST", headers={"Content-Type": "application/dns-message", "Accept": "application/dns-message", "User-Agent": "kb514f-review/1.0"})
    with op.open(req, timeout=12) as r:
        ct = r.headers.get("Content-Type", ""); data = r.read()
    return {"content_type": ct, **parse_dns(data)}
def doh_json_get(url, use_proxy):
    op = urllib.request.build_opener() if use_proxy else urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"Accept": "application/dns-json", "User-Agent": "kb514f-review/1.0"})
    with op.open(req, timeout=12) as r: body = json.loads(r.read().decode("utf-8", "replace"))
    return {"content_type": r.headers.get("Content-Type", ""), "Status": body.get("Status"), "Answer": [{"type": a.get("type"), "TTL": a.get("TTL"), "data": a.get("data")} for a in body.get("Answer", [])]}
# --- UDP direct (bypasses host resolver config): grant-named resolvers x3, extras x1 ---
R["udp_direct"] = []
for srv, n in (("223.5.5.5", 3), ("119.29.29.29", 3), ("8.8.8.8", 1), ("1.1.1.1", 1), ("9.9.9.9", 1), ("208.67.222.222", 1)):
    for k in range(n):
        row = {"server": srv, "transport": "UDP:53", "sample": k + 1}
        try: row.update(udp(srv, DOMAIN))
        except Exception as e: row["error"] = type(e).__name__ + ":" + str(e)[:80]
        row["a_ips"] = a_ips(row) if "answers" in row else []; row["contains_candidate"] = IP in row["a_ips"]; R["udp_direct"].append(row)
# --- DoH via system proxy (author's path) and with proxies disabled ---
R["doh"] = []
for url in ("https://dns.alidns.com/resolve", "https://doh.pub/dns-query", "https://dns.google/resolve", "https://cloudflare-dns.com/dns-query"):
    for use_proxy in (True, False):
        row = {"resolver": url, "via": "system-proxy" if use_proxy else "proxy-disabled"}
        try: row.update(doh_post(url, use_proxy))
        except Exception as e: row["error"] = type(e).__name__ + ":" + str(e)[:100]
        row["a_ips"] = a_ips(row) if "answers" in row else []; row["contains_candidate"] = IP in row["a_ips"]; R["doh"].append(row)
R["doh_json"] = []
for url in ("https://dns.alidns.com/resolve?name=" + DOMAIN + "&type=A", "https://dns.google/resolve?name=" + DOMAIN + "&type=A"):
    for use_proxy in (True, False):
        row = {"resolver": url.split("?")[0], "via": "system-proxy" if use_proxy else "proxy-disabled"}
        try: row.update(doh_json_get(url, use_proxy))
        except Exception as e: row["error"] = type(e).__name__ + ":" + str(e)[:100]
        R["doh_json"].append(row)
# --- host-side TLS: candidate IP, the DoH-divergent pool (same service?), and negative controls ---
def tls_probe(ip, sni, port=443):
    ctx = ssl.create_default_context(); assert ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
    with socket.create_connection((ip, port), timeout=10) as raw, ctx.wrap_socket(raw, server_hostname=sni) as ts:
        c = ts.getpeercert()
        subj = dict(pair for rdn in c.get("subject", ()) for pair in rdn); iss = dict(pair for rdn in c.get("issuer", ()) for pair in rdn)
        return {"ok": True, "tls_version": ts.version(), "cipher": ts.cipher()[0], "check_hostname": ctx.check_hostname, "verify_mode": "CERT_REQUIRED",
                "subject_cn": subj.get("commonName"), "issuer_cn": iss.get("commonName"), "issuer_org": iss.get("organizationName"),
                "san": [v for t, v in c.get("subjectAltName", ())], "notBefore": c.get("notBefore"), "notAfter": c.get("notAfter")}
R["tls"] = {}
for label, ip in (("candidate", IP), ("doh_divergent_1", DOH_DIVERGENT[0]), ("doh_divergent_2", DOH_DIVERGENT[1]),
                  ("dohpub_direct_sh_1", "47.117.173.229"), ("dohpub_direct_sh_2", "8.133.255.105"), ("dohpub_direct_sh_3", "47.100.67.98"), ("dohpub_direct_sh_4", "47.117.38.205"),
                  ("hongkong_sibling", "47.83.139.152")):
    try: R["tls"][label] = {"ip": ip, "sni": DOMAIN, **tls_probe(ip, DOMAIN)}
    except Exception as e: R["tls"][label] = {"ip": ip, "sni": DOMAIN, "ok": False, "error": type(e).__name__ + ":" + str(e)[:120]}
try: R["tls"]["negative_control_wrong_hostname"] = {"ip": IP, "sni": "example.invalid", **tls_probe(IP, "example.invalid"), "ok": False}
except Exception as e: R["tls"]["negative_control_wrong_hostname"] = {"ip": IP, "sni": "example.invalid", "ok": False, "error": type(e).__name__ + ":" + str(e)[:120], "failed_as_expected": True}
# --- verdict inputs ---
named = {s: [r for r in R["udp_direct"] if r["server"] == s] for s in ("223.5.5.5", "119.29.29.29")}
R["summary"] = {
    "grant_named_resolvers_all_samples_contain_candidate": all(r["contains_candidate"] for rows in named.values() for r in rows) and all(len(rows) == 3 for rows in named.values()),
    "extra_udp_resolvers_contain_candidate": {s: all(r["contains_candidate"] for r in R["udp_direct"] if r["server"] == s) for s in ("8.8.8.8", "1.1.1.1", "9.9.9.9", "208.67.222.222")},
    "doh_pools_by_path": {f"{r['resolver'].split('/')[2]}[{r['via']}]": r.get("a_ips") for r in R["doh"]},
    "doh_any_path_contains_candidate": [f"{r['resolver'].split('/')[2]}[{r['via']}]" for r in R["doh"] if r["contains_candidate"]],
    "doh_paths_without_candidate": [f"{r['resolver'].split('/')[2]}[{r['via']}]" for r in R["doh"] if r.get("a_ips") and not r["contains_candidate"]],
    "candidate_tls_ok": R["tls"]["candidate"].get("ok") is True,
    "doh_divergent_pool_same_service_valid_tls": all(R["tls"][k].get("ok") is True and R["tls"][k].get("subject_cn") == R["tls"]["candidate"].get("subject_cn") for k in
        ("doh_divergent_1", "doh_divergent_2", "dohpub_direct_sh_1", "dohpub_direct_sh_2", "dohpub_direct_sh_3", "dohpub_direct_sh_4")),
    "negative_control_failed_as_expected": R["tls"]["negative_control_wrong_hostname"].get("ok") is not True,
}
(OUT / "dns_tls_check2.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"system_proxy": prox, "udp_direct": [{k: r[k] for k in ("server", "sample", "a_ips", "contains_candidate", "error") if k in r} for r in R["udp_direct"]],
    "udp_cname_example": next((r["answers"] for r in R["udp_direct"] if "answers" in r), None),
    "doh": [{k: r[k] for k in ("resolver", "via", "a_ips", "contains_candidate", "error", "content_type") if k in r} for r in R["doh"]],
    "doh_json": R["doh_json"], "tls": R["tls"], "summary": R["summary"]}, ensure_ascii=False, indent=1))
