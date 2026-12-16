# -*- coding: utf-8 -*-
"""KB514F-review-1: current dual-named-resolver + TLS re-validation at reviewer observation point."""
import json, socket, ssl, subprocess, datetime, os
HERE = os.path.dirname(os.path.abspath(__file__))
DOMAIN = "api.siliconflow.cn"; CAND = "47.238.75.100"
RES = [("AliDNS-223.5.5.5", "223.5.5.5"), ("DNSPod-119.29.29.29", "119.29.29.29")]
R = {"record_type": "kb514f_dns_tls_r2", "review_id": "KB514F-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "dns": {}, "tls": {}, "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def nslookup(name, server):
    p = subprocess.run(["nslookup", name, server], capture_output=True, text=True, timeout=20)
    ips = set(); in_addr = False
    for raw in (p.stdout or "").splitlines():
        ln = raw.rstrip(); low = ln.strip().lower()
        if low.startswith(("addresses:", "address:", "地址:")):
            in_addr = True; ip = low.split(":", 1)[1].strip()
            if ip and ip != server.lower() and ":" not in ip: ips.add(ip)
            continue
        if in_addr and raw.startswith(("\t", "  ")) and low:
            ip = low
            if ip != server.lower() and ":" not in ip: ips.add(ip)
            continue
        if in_addr and low and not raw.startswith(("\t", " ")): in_addr = False
    return ips, p.returncode == 0
for label, srv in RES:
    ips, okq = nslookup(DOMAIN, srv)
    R["dns"][label] = {"answers": sorted(ips), "candidate_present": CAND in ips}
    ck("DNS " + label + " contains candidate 47.238.75.100", okq and CAND in ips, sorted(ips)[:5])
ctx = ssl.create_default_context()
try:
    with socket.create_connection((CAND, 443), timeout=15) as s:
        with ctx.wrap_socket(s, server_hostname=DOMAIN) as ss:
            cert = ss.getpeercert()
            R["tls"] = {"ip": CAND, "version": ss.version(), "cn": next((x[0][1] for x in cert.get("subject", ()) if x[0][0] == "commonName"), None),
                        "notAfter": cert.get("notAfter"), "chain_validated": True, "hostname_checked": True}
            ck("TLS re-check at candidate IP (SNI/check_hostname/CA) passes", True, R["tls"]["cn"])
except Exception as e:
    ck("TLS re-check", False, "%s:%s" % (type(e).__name__, str(e)[:100]))
R["verdict"] = {"all_pass": all(c["pass"] for c in R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]]}
with open(os.path.join(HERE, "o", "dns_r2_result.json"), "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
