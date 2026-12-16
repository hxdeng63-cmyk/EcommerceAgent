# -*- coding: utf-8 -*-
"""KB514E-DIAG-review-1: independent public-DNS + TLS validation of the proposed candidate IP
(api.siliconflow.cn -> 47.238.75.100) before any container change is authorized. Read-only queries only."""
import json, socket, ssl, subprocess, datetime, os
HERE = os.path.dirname(os.path.abspath(__file__))
DOMAIN = "api.siliconflow.cn"
CAND = "47.238.75.100"
RESOLVERS = [("AliDNS-public", "223.5.5.5"), ("DNSPod-public", "119.29.29.29")]
R = {"record_type": "kb514e_dns_tls_validation", "review_id": "KB514E-DIAG-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "validated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "domain": DOMAIN, "candidate_ip": CAND, "dns": {}, "tls": {}, "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def nslookup(name, server):
    p = subprocess.run(["nslookup", name, server], capture_output=True, text=True, timeout=20)
    ips = set()
    in_addr = False
    for raw in (p.stdout or "").splitlines():
        ln = raw.rstrip()
        low = ln.strip().lower()
        if low.startswith(("addresses:", "address:", "地址:")):
            in_addr = True
            ip = low.split(":", 1)[1].strip()
            if ip and ip != server.lower() and ":" not in ip: ips.add(ip)
            continue
        if in_addr and raw.startswith(("\t", "  ")) and low:
            ip = low
            if ip != server.lower() and ":" not in ip: ips.add(ip)
            continue
        if in_addr and low and not raw.startswith(("\t", " ")):
            in_addr = False
    return ips, (p.returncode == 0)
agree = True
for label, srv in RESOLVERS:
    try:
        ips, okq = nslookup(DOMAIN, srv)
        has_cand = CAND in ips
        R["dns"][label] = {"resolver": srv, "answers": sorted(ips), "candidate_present": has_cand}
        ck("DNS " + label, okq and has_cand, sorted(ips)[:6])
        if not has_cand: agree = False
    except Exception as e:
        agree = False
        R["dns"][label] = {"error": "%s:%s" % (type(e).__name__, str(e)[:80])}
        ck("DNS " + label, False, "exception")
# system resolver as third observation (default channel)
try:
    ips3 = {ai[4][0] for ai in socket.getaddrinfo(DOMAIN, 443, proto=socket.IPPROTO_TCP)}
    R["dns"]["system-default"] = {"answers": sorted(ips3), "candidate_present": CAND in ips3}
except Exception as e:
    R["dns"]["system-default"] = {"error": str(e)[:80]}
# TLS at the candidate IP with SNI + hostname verification + chain validation
ctx = ssl.create_default_context()
ctx.check_hostname = True
ctx.verify_mode = ssl.CERT_REQUIRED
try:
    with socket.create_connection((CAND, 443), timeout=15) as sock:
        with ctx.wrap_socket(sock, server_hostname=DOMAIN) as ss:
            cert = ss.getpeercert()
            R["tls"] = {"connected_ip": CAND, "sni": DOMAIN, "tls_version": ss.version(),
                        "subject_cn": next((x[0][1] for x in cert.get("subject", ()) if x[0][0] == "commonName"), None),
                        "issuer_org": next((x[0][1] for x in cert.get("issuer", ()) if x[0][0] == "organizationName"), None),
                        "notBefore": cert.get("notBefore"), "notAfter": cert.get("notAfter"),
                        "san_dns": [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"][:6]}
            import fnmatch
            cn_ok = (R["tls"]["subject_cn"] == DOMAIN
                     or any(fnmatch.fnmatch(DOMAIN, pat) for pat in R["tls"]["san_dns"])
                     or fnmatch.fnmatch(DOMAIN, R["tls"]["subject_cn"] or ""))
            # handshake completion under check_hostname=True is itself the authoritative hostname check
            import ssl as _s, time as _t
            now = _t.time()
            valid = _s.cert_time_to_seconds(cert["notBefore"]) <= now <= _s.cert_time_to_seconds(cert["notAfter"])
            ck("TLS hostname matches domain (CN/SAN)", cn_ok, R["tls"]["subject_cn"])
            ck("TLS cert chain validated by system trust store + validity window", valid, {"notBefore": cert["notBefore"], "notAfter": cert["notAfter"]})
            ck("TLS negotiated on candidate IP 47.238.75.100", R["tls"]["connected_ip"] == CAND, R["tls"]["tls_version"])
except Exception as e:
    ck("TLS to candidate IP", False, "%s:%s" % (type(e).__name__, str(e)[:100]))
R["verdict"] = {"dns_two_independent_agree_candidate": agree,
                "tls_ok": all(c["pass"] for c in R["checks"] if c["id"].startswith("TLS")),
                "all_pass": all(c["pass"] for c in R["checks"]),
                "conclusion": ("candidate IP validated for the plan's hard preconditions" if agree and all(c["pass"] for c in R["checks"] if c["id"].startswith(("DNS", "TLS"))) else "precondition NOT fully validated — implementation must stop per root options")}
with open(os.path.join(HERE, "o", "dns_tls_result.json"), "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
print("dns:", json.dumps(R["dns"], ensure_ascii=False)[:400])
print("tls:", json.dumps(R.get("tls", {}), ensure_ascii=False)[:300])
