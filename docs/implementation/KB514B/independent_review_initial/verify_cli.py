# -*- coding: utf-8 -*-
"""KB514B-review-1 part4: CLI surface — import/help/status zero-network, refusals, exit codes."""
import sys, os, json, subprocess, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = Path(r"E:\python\code\MultiAgent")
PYV = str(REPO / ".venv" / "Scripts" / "python.exe")
R = {"record_type": "kb514b_review1_cli", "review_id": "KB514B-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def run(args, cwd=None):
    env = dict(os.environ); env["TMP"] = env["TEMP"] = str(HERE / "o" / "tmp")
    p = subprocess.run([PYV, "-B", "-X", "utf8", str(REPO / "scripts" / "knowledge" / "kb514_publish.py")] + args,
                       capture_output=True, text=True, cwd=str(cwd or REPO), env=env, timeout=120)
    return p.returncode, p.stdout, p.stderr
rc, out, err = run(["--help"])
ck("C1 --help exit 0", rc == 0 and "preflight" in out)
ck("C2 --help no network artifacts (no client construction trace)", "api_key" not in out.lower() and "Traceback" not in err)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
for nm in ("ns", "ns2", "ns3"):
    (root / nm / "commerce_kb_514").mkdir(parents=True, exist_ok=True)
NS1 = str(root / "ns" / "commerce_kb_514"); NS2 = str(root / "ns2" / "commerce_kb_514"); NS3 = str(root / "ns3" / "commerce_kb_514")
rc, out, err = run(["status", "--namespace", NS1, "--kb-version", "commerce-kb-514-v1"])
d = json.loads(out) if out.strip().startswith("{") else {}
ck("C3 status on empty-but-existing namespace: exit 0, current=null gate=null", rc == 0 and d.get("current") is None and d.get("gate") is None, str(out)[:160])
rc, out, err = run(["preflight", "--namespace", NS2, "--kb-version", "commerce-kb-514-v1"])
d2 = json.loads(out) if out.strip().startswith("{") else {}
ck("C4 preflight namespace without candidate: refused exit 2", rc == 2 and d2.get("refused") is True and d2.get("code") in ("CANDIDATE_DIR_MISSING",), {"rc": rc, "code": d2.get("code")})
rc, out, err = run(["publish", "--namespace", NS3, "--kb-version", "commerce-kb-514-v1"])
d3 = json.loads(out) if out.strip().startswith("{") else {}
ck("C5 publish without authorization: refused", rc in (2, 3) and d3.get("refused") is True, {"rc": rc, "code": d3.get("code")})
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "cli_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
