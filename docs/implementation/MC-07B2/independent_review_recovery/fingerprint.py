# -*- coding: utf-8 -*-
"""证据指纹清单：复审目录全部产物 + E 盘冻结来源，逐件实算 SHA256（真实绝对路径、64 位十六进制）。只读 E 盘。"""
import datetime as _dt
import hashlib
import json
import os
import re

from vcommon import C8, HERE, REPO, load

PFX = "\\\\?\\"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def entry(path, **extra):
    s = str(path)
    return {"abs_path": s.replace(PFX, ""), "bytes": os.path.getsize(path), "sha256": sha(path), **extra}


out = {"review_id": "MC-07B2-review-recovery", "stage": "MC-07B2", "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
       "reviewer_session": os.environ.get("DSH_SESSION_ID"),
       "note": "全部指纹为本次实算 SHA256；review_outputs 位于复审目录（本次唯一写权限范围），frozen_sources 位于 E 仓（只读）。"}
outs = []
for d, _dn, fns in os.walk(PFX + str(HERE)):
    for f in sorted(fns):
        if f != "evidence_manifest.json":
            outs.append(entry(os.path.join(d, f)))
out["review_outputs"] = sorted(outs, key=lambda e: e["abs_path"])
man_rel = "docs/implementation/runtime/MC-07B2_stopped_manifest.json"
man = load(man_rel)
src = [entry(REPO / man_rel, role="stopped_manifest", expected_sha256="b65be284f19db471d6a4b9778d4984d59a807da3545a0c2378676c1f4913cb72")]
for rel, exp in sorted(man["files"].items()):
    src.append(entry(REPO / rel, role="frozen_36" if rel == man["report"] else "frozen_36", expected_sha256=exp))
bind = load(C8.BINDING_REL)
src.append(entry(REPO / C8.BINDING_REL, role="root_adopted_binding_pinned_by_adapter", expected_sha256=C8.BINDING_SHA_EXPECTED))
src.append(entry(REPO / bind["parent"]["manifest"], role="parent_manifest_in_binding", expected_sha256=bind["parent"]["manifest_sha256"]))
src.append(entry(REPO / "docs/implementation/runtime/MC-07A_stopped_manifest_r3.json", role="root_clarification_authority"))
src.append(entry(REPO / "Temp/mc_author/MC-07B2/revision2/real_probe.py", role="author_probe_original_of_reviewer_copy",
                 expected_sha256=man["files"]["Temp/mc_author/MC-07B2/revision2/real_probe.py"]))
for e in src:
    if "expected_sha256" in e:
        e["match_expected"] = e["sha256"] == e["expected_sha256"]
out["frozen_sources"] = src
out["summary"] = {"review_outputs_n": len(out["review_outputs"]), "frozen_sources_n": len(src),
                  "frozen_sources_all_match_expected": all(e.get("match_expected", True) for e in src),
                  "all_sha256_are_hex64": all(HEX64.match(e["sha256"]) for e in out["review_outputs"] + src)}
(HERE / "evidence_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out["summary"], ensure_ascii=True))
raise SystemExit(0 if out["summary"]["frozen_sources_all_match_expected"] and out["summary"]["all_sha256_are_hex64"] else 1)
