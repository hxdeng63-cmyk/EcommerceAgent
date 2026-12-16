# -*- coding: utf-8 -*-
"""KB514B-review-2 part6: CLI compact (import/help zero-network, status, preflight refusal, publish unauthorized)."""
import sys, os, json, subprocess, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = Path(r"E:\python\code\MultiAgent")
PYV = str(REPO / ".venv" / "Scripts" / "python.exe")
R = {"record_type": "kb514b_r2_cli", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
def run(args, root):
    env = dict(os.environ); env["TMP"] = env["TEMP"] = str(HERE / "o" / "tmp")
    (Path(root) / "commerce_kb_514").mkdir(parents=True, exist_ok=True)
    p = subprocess.run([PYV, "-B", "-X", "utf8", str(REPO / "scripts" / "knowledge" / "kb514_publish.py")] + args,
                       capture_output=True, text=True, cwd=str(REPO), env=env, timeout=120)
    return p.returncode, p.stdout, p.stderr
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
rc, out, err = run(["--help"], root)
ck("K1 --help exit 0 zero-network", rc == 0 and "preflight" in out)
rc, out, err = run(["status", "--namespace", str(root / "ns" / "commerce_kb_514"), "--kb-version", "commerce-kb-514-v1"], root)
d = json.loads(out) if out.strip().startswith("{") else {}
ck("K2 status empty namespace exit 0 (current/gate null)", rc == 0 and d.get("current") is None, str(out)[:120])
rc, out, err = run(["preflight", "--namespace", str(root / "ns2" / "commerce_kb_514"), "--kb-version", "commerce-kb-514-v1"], root)
d2 = json.loads(out) if out.strip().startswith("{") else {}
ck("K3 preflight without candidate refused exit 2", rc == 2 and d2.get("refused") is True, {"rc": rc, "code": d2.get("code")})
rc, out, err = run(["publish", "--namespace", str(root / "ns3" / "commerce_kb_514"), "--kb-version", "commerce-kb-514-v1"], root)
d3 = json.loads(out) if out.strip().startswith("{") else {}
ck("K4 publish unauthorized in this batch refused", rc in (2, 3) and d3.get("refused") is True, {"rc": rc, "code": d3.get("code")})
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "cli_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
