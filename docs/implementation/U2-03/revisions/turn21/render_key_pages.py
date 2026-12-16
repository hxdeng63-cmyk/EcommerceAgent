# -*- coding: utf-8 -*-
"""U2-03 PDF关键页渲染（root提供bundled runtime pypdfium2；仅本地读原PDF，不上传）。"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-03/evidence/render"
OUT.mkdir(parents=True, exist_ok=True)
PY = r"C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe"

JOBS = [
    ("data/external/webshoppers_2017_2018/pdfs/ws36_2017h1.pdf", "ws36", [1, 8, 9]),
    ("data/external/webshoppers_2017_2018/pdfs/ws38_2018h1.pdf", "ws38", [1, 8, 11, 12]),
]

RENDER_SNIPPET = r'''
import sys, json
import pypdfium2 as pdfium
pdf_path, out_dir, pages = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
pdf = pdfium.PdfDocument(pdf_path)
info = {"pages_total": len(pdf), "renders": []}
for pg in pages:
    page = pdf[pg - 1]
    bitmap = page.render(scale=1.5)
    pil = bitmap.to_pil()
    out = out_dir.rstrip("\\") + "/" + sys.argv[4] + f"_physical_p{pg}.png"
    pil.save(out)
    tw, th = pil.size
    info["renders"].append({"physical_page_1based": pg, "file": out, "width": tw, "height": th})
print(json.dumps(info))
'''


def main() -> int:
    results = {"record_type": "U2-03 PDF key-page render (local only; pypdfium2 via root bundled runtime)",
                "rendered_at_utc": datetime.now(timezone.utc).isoformat(),
                "tool": "pypdfium2 via bundled runtime python (root-provided; no system/global install)",
                "jobs": []}
    for pdf_rel, tag, pages in JOBS:
        out_dir = str(OUT)
        proc = subprocess.run([PY, "-c", RENDER_SNIPPET, str(REPO / pdf_rel), out_dir,
                                json.dumps(pages), tag],
                               capture_output=True, text=True, timeout=180)
        entry = {"pdf": pdf_rel, "returncode": proc.returncode}
        if proc.returncode == 0:
            info = json.loads(proc.stdout.strip().splitlines()[-1])
            entry.update(info)
            for r in info["renders"]:
                p = Path(r["file"])
                entry.setdefault("files_sha256", {})[p.name] = {
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "bytes": p.stat().st_size}
        else:
            entry["stderr"] = proc.stderr[-400:]
        results["jobs"].append(entry)
    p_out = OUT / "render_manifest.json"
    p_out.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps([{k: j.get(k) for k in ("pdf", "returncode", "pages_total")} for j in results["jobs"]],
                     ensure_ascii=False))
    return 0 if all(j.get("returncode") == 0 for j in results["jobs"]) else 1


if __name__ == "__main__":
    sys.exit(main())
