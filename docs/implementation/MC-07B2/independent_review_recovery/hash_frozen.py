# -*- coding: utf-8 -*-
"""MC-07B2 独立复审：冻结清单 36 件逐件实算 SHA256（只读 E 盘；输出仅落本脚本目录）。"""
import hashlib
import json
import sys
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
MAN_REL = "docs/implementation/runtime/MC-07B2_stopped_manifest.json"
EXP_MAN = "b65be284f19db471d6a4b9778d4984d59a807da3545a0c2378676c1f4913cb72"
EXP_REP = "0512ddbe26914374b6b4b3b04ffe44e7a7d5312f78a5b3c59237063bd61ce9f9"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(rel: str):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


out = {"manifest_path": str(REPO / MAN_REL), "expected_manifest_sha256": EXP_MAN}
man_sha = sha(REPO / MAN_REL)
out["actual_manifest_sha256"] = man_sha
out["manifest_sha_match"] = man_sha == EXP_MAN
man = load(MAN_REL)
files = man["files"]
out["file_count"] = len(files)
out["file_count_is_36"] = len(files) == 36

rows, missing = [], []
for rel, exp in files.items():
    p = REPO / rel
    got = sha(p) if p.is_file() else None
    if got is None:
        missing.append(rel)
    rows.append({"path": rel, "abs": str(p), "expected": exp, "actual": got,
                 "match": got == exp, "is_hex64": bool(got and len(got) == 64)})
out["files"] = rows
out["missing"] = missing
out["mismatched"] = [r["path"] for r in rows if not r["match"]]
out["all_36_match"] = not missing and not out["mismatched"] and len(rows) == 36

# 原报告
rep_rel = man["report"]
rep_sha = sha(REPO / rep_rel)
out["report"] = {"path": str(REPO / rep_rel), "expected": EXP_REP, "actual": rep_sha,
                 "match": rep_sha == EXP_REP,
                 "manifest_field_match": man["report_sha256"] == EXP_REP == files.get(rep_rel)}

# root 只读证据引用澄清（MC07A 少连字符 / sha=null）
cl = []
author_man = load("docs/implementation/MC-07B2/revision2/evidence_manifest.json")
auth_rel = "docs/implementation/runtime/MC-07A_stopped_manifest_r3.json"
auth = load(auth_rel)
for c in man["root_readonly_evidence_reference_clarifications"]:
    typo, good = REPO / c["author_path_typo"], REPO / c["resolved_readonly_path"]
    good_sha = sha(good) if good.is_file() else None
    typo_entry_kept = any(isinstance(e, dict) and e.get("path") == c["author_path_typo"]
                          and e.get("sha256") is None for e in _walk(author_man))
    auth_sha = auth.get("files", {}).get(c["resolved_readonly_path"])
    cl.append({"author_path_typo": c["author_path_typo"], "author_sha256": c["author_sha256"],
               "typo_path_exists_on_disk": typo.exists(),
               "author_manifest_keeps_typo_with_null_sha": typo_entry_kept,
               "resolved_path": c["resolved_readonly_path"], "resolved_abs": str(good),
               "resolved_actual_sha256": good_sha,
               "resolved_match_signed": good_sha == c["resolved_signed_sha256"],
               "stopped_manifest_file_entry_match": files.get(c["resolved_readonly_path"]) == good_sha,
               "authority": c["authority"], "authority_abs": str(REPO / auth_rel),
               "authority_actual_sha256": sha(REPO / auth_rel),
               "authority_signed_sha_for_resolved_path": auth_sha,
               "authority_match": auth_sha == good_sha == c["resolved_signed_sha256"]})
out["clarification"] = cl
out["clarification_ok"] = all(x["resolved_match_signed"] and x["stopped_manifest_file_entry_match"]
                              and x["authority_match"] and not x["typo_path_exists_on_disk"]
                              and x["author_manifest_keeps_typo_with_null_sha"] for x in cl) and len(cl) == 1

# 跨文档自洽（仅比对已算哈希/字段，不重哈希旧 11342）
rep = load(rep_rel)
b = man["baseline"]
out["cross_checks"] = {
    "report_producer_session_eq_manifest": rep.get("producer_session") == man["producer_session"],
    "report_actual_turn_1": rep.get("actual_turn") == 1 == man["producer_actual_closed_turn"],
    "report_stopped_writing": rep.get("stopped_writing") is True and rep.get("self_approved") is False,
    "code_changes_after_sha_eq_files": all(
        rep["code_changes"][k]["after_sha256"] == files.get(k) for k in rep["code_changes"]),
    "code_changes_before_sha_eq_interrupted_archive_witness": all(
        rep["code_changes"][k]["before_sha256"] == b["interrupted_source_archives"][k]["sha256"]
        for k in rep["code_changes"]),
    "baseline_adoption_sha_eq_files": b["signed_m19_query_adoption_sha256"] == files.get(b["signed_m19_query_adoption"]),
    "root_env_resume_sha_eq_files": man["root_environment_resume_sha256"] == files.get(man["root_environment_resume"]),
    "binding_sha_eq_files": "67078697857974f39598932fb77834e507d11fbf6c79ead06ceb2e9efd595b32" == files.get(
        "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json"),
    "existing_legacy_source_modifications_empty": man["existing_legacy_source_modifications"] == [],
    "new_source_files_in_36": all(f in files for f in man["new_source_files"]),
    "no_full_legacy_rehash": b["no_full_legacy_rehash"] is True,
}
out["all_cross_checks_ok"] = all(out["cross_checks"].values())
out["overall_ok"] = out["manifest_sha_match"] and out["all_36_match"] and out["report"]["match"] \
    and out["clarification_ok"] and out["all_cross_checks_ok"]
(HERE / "hash_frozen_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k not in ("files", "clarification")}, ensure_ascii=False, indent=1))
print("clarification_ok:", out["clarification_ok"])
sys.exit(0 if out["overall_ok"] else 1)
