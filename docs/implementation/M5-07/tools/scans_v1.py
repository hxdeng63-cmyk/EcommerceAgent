# -*- coding: utf-8 -*-
"""M5-07 round1 security/publication 扫描（所有权：docs/implementation/M5-07/tools/，新文件）。

- security_scan：对报告与全部 artifact_index 文件做凭据字面值/疑似密钥模式扫描（零容忍）；
- publication_scan：绑定报告字节；artifact_index 全 path 存在性+SHA/bytes 复算；MD 同源抽核。"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M5_DIR = HERE.parent
REPO = HERE.parents[3]

SECRET_PATTERNS = [
    re.compile(r"DORIS_(APP|ROOT)_PASSWORD\s*=\s*\S", re.I),
    re.compile(r"(api[_-]?key|apikey)\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{16,}", re.I),
    re.compile(r"Authorization['\"]?\s*[:=]\s*['\"]?Bearer\s", re.I),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}"),
    re.compile(r"(password|passwd|pwd)\s*[=:]\s*['\"]?[^'\"\s]{6,}", re.I),
    re.compile(r"ragflow[_-]?(api|key)", re.I),
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    report_p = M5_DIR / "execution_report.json"
    md_p = M5_DIR / "execution_report.md"
    report = json.loads(report_p.read_text(encoding="utf-8"))

    files = [report_p, md_p]
    for rel in report["artifact_index"]:
        files.append(REPO / rel)
    findings = []
    for p in files:
        if p.suffix.lower() in (".png", ".pyc"):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        for pat in SECRET_PATTERNS:
            for m in pat.finditer(text):
                findings.append({"file": str(p.relative_to(REPO)), "pattern": pat.pattern,
                                  "excerpt": text[max(0, m.start() - 20):m.end() + 20][:80]})

    sec = {"record_type": "M5-07 round1 security scan（凭据字面值/疑似密钥模式；零容忍）",
            "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "files_scanned": len(files), "findings": findings,
            "findings_count": len(findings)}
    (M5_DIR / "security_scan.json").write_text(json.dumps(sec, ensure_ascii=False, indent=1),
                                                encoding="utf-8")

    bad = []
    for rel, spec in report["artifact_index"].items():
        p = REPO / rel
        if not p.exists():
            bad.append(f"missing {rel}")
            continue
        got = sha_bytes(p)
        if got["sha256"] != spec["sha256"] or got["bytes"] != spec["bytes"]:
            bad.append(f"drift {rel}")
    pub = {"record_type": "M5-07 round1 publication scan（报告后独立执行；绑定报告字节）",
            "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "execution_report_json": sha_bytes(report_p),
            "execution_report_md": sha_bytes(md_p),
            "artifact_files_ok": len(report["artifact_index"]) - len([b for b in bad if not b.startswith("missing")]),
            "artifact_files_total": len(report["artifact_index"]),
            "artifact_problems": bad,
            "no_credentials_in_artifacts": len(findings) == 0}
    (M5_DIR / "publication_scan.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    ok = len(findings) == 0 and not bad
    print(json.dumps({"ok": ok, "files_scanned": len(files),
                       "findings_count": len(findings), "artifact_problems": bad,
                       "report_sha256": pub["execution_report_json"]["sha256"],
                       "report_bytes": pub["execution_report_json"]["bytes"],
                       "md_sha256": pub["execution_report_md"]["sha256"]}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
