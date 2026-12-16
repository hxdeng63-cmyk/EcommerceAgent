# -*- coding: utf-8 -*-
"""KB514F-review-1 part1: independent container live verification (read-only docker inspect/cat/stat/getent)."""
import sys, os, json, subprocess, hashlib
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
HERE = Path(__file__).resolve().parent
CTR = "docker-ragflow-cpu-1"
IMG = "sha256:7b19d2fa2327bd4e5d9a313b48ae3023fac8703d67592a4031d3979cda9551d5"
B_SHA = "d2b3a79f8c755722ec49daf6db9d888118c9e0f72bbd7fd3b13fc1d81c85e4d0"
A_SHA = "dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78"
R = {"record_type": "kb514f_container_live", "review_id": "KB514F-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "observed_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
     "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def dsh(cmd, timeout=60):
    p = subprocess.run(["docker", "exec", CTR, "sh", "-c", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
def dinspect(fmt):
    p = subprocess.run(["docker", "inspect", "--format", fmt, CTR], capture_output=True, text=True, timeout=30)
    return (p.stdout or "").strip()
# container identity
img = dinspect("{{.Image}} {{.State.Status}}")
ck("V1 container running; image == grant required_image_id",
   img.startswith(IMG) and img.endswith("running"), img[:120])
started = dinspect("{{.State.StartedAt}}")
ck("V2 started_at 2026-12-14T14:25:10Z (no restart since before hosts change)", started.startswith("2026-12-14T14:25:10"), started[:30])
cid = dinspect("{{.Id}}")
ck("V3 container id c5240084… prefix", cid.startswith("c5240084"), cid[:20])
# actual file bytes
rc4, b64, e4 = dsh("base64 /etc/hosts")
ok4 = rc4 == 0 and b64
cur = b64 and __import__("base64").b64decode(b64) or b""
cur_sha = hashlib.sha256(cur).hexdigest() if cur else None
ck("V5 actual /etc/hosts bytes: sha == after dcd3d085… (read by reviewer just now)",
   cur_sha == A_SHA, {"sha": (cur_sha or "")[:16], "bytes": len(cur)})
before_bin = (REPO / "Temp/kb514_author/KB514F/hosts_before.bin").read_bytes()
ck("V6 prefix of current file byte-identical to archived before (249B), append is exactly 70B",
   cur[:249] == before_bin and len(cur) == 319 and len(cur) - 249 == 70)
appended = cur[249:].decode("utf-8")
ck("V7 appended text == grant algorithm (marker + single domain line, no other edits)",
   appended == "# CommerceAgent KB514F dev-temporary\n47.238.75.100 api.siliconflow.cn\n", repr(appended))
ck("V8 single domain mapping count==1; no other siliconflow/conflict lines",
   appended.count("api.siliconflow.cn") == 1 and cur[:249].decode("utf-8", "replace").count("siliconflow") == 0)
rc5, meta, _ = dsh("stat -c 'uid=%u gid=%g mode=%a size=%s inode=%i' /etc/hosts")
ck("V9 stat preserved: uid=0 gid=0 mode=644 inode=476621 (same inode, no rename)",
   meta == "uid=0 gid=0 mode=644 size=319 inode=476621", meta)
# resolution
rc6, gh, _ = dsh("getent hosts api.siliconflow.cn")
rc7, ga, _ = dsh("getent ahostsv4 api.siliconflow.cn")
no_fake = ("198.18" not in gh) and ("198.18" not in ga) and ("198.19" not in gh) and ("198.19" not in ga)
only_cand = set(x for x in (gh + " " + ga).split() if x.count(".") == 3 and x[0].isdigit()) == {"47.238.75.100"}
ck("V10 getent hosts/ahostsv4: only 47.238.75.100, no 198.18/15", no_fake and only_cand, {"hosts": gh[:80], "a4": ga[:80]})
tmp_cleanup = None
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "container_live.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
