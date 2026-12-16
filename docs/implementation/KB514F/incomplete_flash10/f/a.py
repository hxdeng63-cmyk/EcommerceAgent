import json, hashlib, os
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
REPO = r"E:\python\code\MultiAgent"
RT = os.path.join(REPO, "docs", "implementation", "runtime")
pairs = [("KB514F_stopped_manifest.json", "77c28ad0de7c97a191ca63cc8535ffb71b77a5e2d1a89a11bdbc479c6489d0c9"),
         ("KB514F_container_hosts_grant.json", "0f825e9c0500fcf3d7ddb7751220201e3feac61fe77e6e291c163305e9de6ae9")]
for rel, exp in pairs:
    p = os.path.join(RT, rel.replace("/", os.sep))
    print(rel.split("/")[-1], "MATCH" if sha(p) == exp else "MISMATCH " + sha(p)[:12])
rp = os.path.join(REPO, "docs", "implementation", "KB514F", "execution_report.json")
print("report:", "MATCH" if sha(rp) == "41df81d327a0789d600cf317f3c9a234322c2493adf6cb5b03bd5b07f7a73785" else "MISMATCH")
sm = json.load(open(os.path.join(RT, "KB514F_stopped_manifest.json"), encoding="utf-8"))
print("files:", len(sm.get("files", {})), "| witnesses:", len(sm.get("immutable_source_witnesses", {})))
ok = sum(1 for n, v in sm["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
print("frozen: %d/20" % ok)
for n, v in sm["files"].items(): print("  ", n[:84], v[:12])
wok = sum(1 for n, v in sm.get("immutable_source_witnesses", {}).items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
print("witnesses: %d/%d" % (wok, len(sm.get("immutable_source_witnesses", {}))))
