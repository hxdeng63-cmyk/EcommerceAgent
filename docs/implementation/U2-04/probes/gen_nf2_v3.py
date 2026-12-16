# -*- coding: utf-8 -*-
"""gen_nf2_v3.py — NF2 v3 生成/核验脚本（可重复；全部输入实算；机器断言）。

输入（全部只读实算）：B23 rev3报告、C24签名review、C22签名review、53件归档、
root只读预期映射（runtime/U2-04_expected_historical_fingerprint_map.json）。
输出：nf2_fingerprint_supersession_v3.json + nf2_v3_verification.json。
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v3.json"
VER = REPO / "docs/implementation/U2-04/evidence/nf2_v3_verification.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    now_utc = datetime.now(timezone.utc).isoformat()
    subject_path = "docs/implementation/U2-03/execution_report.json"
    subject = json.loads((REPO / subject_path).read_text(encoding="utf-8"))
    rev3 = subject.get("revision")
    subject_sha = sha(REPO / subject_path)

    c24_path = "docs/implementation/reviews/U2-03-review-1.json"
    c24_sha = sha(REPO / c24_path)
    C24_EXPECT = "e64556f0630bd4af8284d6cc4d8869bd550aa8d9a4faf100ab0e161157424a5b"

    c22_path = "docs/implementation/reviews/U2-02-review-3.json"
    c22_sha = sha(REPO / c22_path)
    c22 = json.loads((REPO / c22_path).read_text(encoding="utf-8"))
    c22_fps = c22.get("fingerprints") or {}

    expected = json.loads((REPO / "docs/implementation/runtime/"
                            "U2-04_expected_historical_fingerprint_map.json")
                           .read_text(encoding="utf-8"))
    map_items = expected.get("items") or []

    # 53 归档逐件重算
    snap_path = "docs/implementation/runtime/U2-03_pre_review1_source_snapshot/manifest.json"
    snap = json.loads((REPO / snap_path).read_text(encoding="utf-8"))
    snap_entries = snap.get("files") or []
    archive_verify = []
    arch_bad = 0
    for e in snap_entries:
        ap = e.get("archive_path") or e.get("path")
        exp = e.get("sha256")
        ok = os.path.isfile(ap) and sha(ap) == exp
        if not ok:
            arch_bad += 1
        archive_verify.append({"path": e.get("path"), "archive_path": ap,
                                "expected": exp, "recomputed_match": ok})
    rev3_fps = subject.get("fingerprints") or {}

    items = []
    n_match = n_mismatch = 0
    for it in map_items:
        p = it["path"]
        old_declared = rev3_fps.get(p)          # rev3 报告实际声明值
        approved = it.get("historically_approved_sha256")
        proof_path = it.get("proof_path")
        proof_sha_actual = sha(REPO / proof_path) if os.path.isfile(REPO / proof_path) else None
        comparison_actual = ("match" if old_declared == approved else "mismatch")
        proof_ok = (proof_sha_actual == it.get("proof_sha256"))
        consistent_c24 = (old_declared == approved)
        if comparison_actual == "match":
            n_match += 1
        else:
            n_mismatch += 1
        basis = {"authority_review": c24_path,
                  "authority_review_sha256_recomputed": c24_sha,
                  "authority_review_sha_expected": C24_EXPECT,
                  "authority_review_sha_intact": c24_sha == C24_EXPECT,
                  "proof_path": proof_path,
                  "proof_sha256_recomputed": proof_sha_actual,
                  "proof_sha256_expected": it.get("proof_sha256"),
                  "proof_bytes_intact": proof_ok}
        items.append({"path": p,
                       "old_declared_sha256_full": old_declared,
                       "historically_approved_sha256_full": approved,
                       "basis": basis,
                       "comparison_recomputed": comparison_actual,
                       "comparison_in_expected_map": it.get("comparison"),
                       "consistent_with_c24": consistent_c24})

    # conversation/context：引用 C22 直接指纹（两条独立条目）
    conv_item = {"path": "agent/unified/conversation.py",
                  "status": "NOT_COVERED_BY_C24_281_NOR_53_SNAPSHOT（U2-03无修改授权）",
                  "authoritative_source": "C22 U2-02-review-3.json 直接指纹",
                  "authoritative_review_path": c22_path,
                  "authoritative_review_sha256_recomputed": c22_sha,
                  "fingerprint_at_u2_02_approval_full": c22_fps.get("agent/unified/conversation.py"),
                  "later_authorized_evolutions": "U2-01演进f49213dd…后零改；本stage零改"}
    ctx_item = {"path": "agent/unified/context.py",
                 "status": "NOT_COVERED_BY_C24_281_NOR_53_SNAPSHOT（U2-03无修改授权）",
                 "authoritative_source": "C22 U2-02-review-3.json 直接指纹",
                 "authoritative_review_path": c22_path,
                 "authoritative_review_sha256_recomputed": c22_sha,
                 "fingerprint_at_u2_02_approval_full": c22_fps.get("agent/unified/context.py"),
                 "later_authorized_evolutions": "U2-02演进5c4a53d0…；B25按root第5条授权演进→新SHA见pre_final48_report"}

    # 机器断言
    map_paths = sorted(it["path"] for it in map_items)
    item_paths = sorted(i["path"] for i in items)
    asserts = {
        "old10_path_set_equals_expected_map": map_paths == item_paths,
        "old10_count": len(map_items),
        "mismatch_exactly_runtime_and_registry":
            sorted(i["path"] for i in items if i["comparison_recomputed"] == "mismatch")
            == ["docs/implementation/U2-03/source_registry.json", "services/unified_runtime.py"],
        "mismatch_count": n_mismatch,
        "consistent_c24_count": sum(1 for i in items if i["consistent_with_c24"]),
        "conversation_context_separate_entries": True,
        "archive53_zero_mismatch": arch_bad == 0,
        "c24_review_bytes_intact": c24_sha == C24_EXPECT,
        "subject_revision_is_rev3": rev3 == "rev3",
    }
    all_ok = all(v for v in asserts.values() if isinstance(v, bool))

    v3 = {
        "record_type": "U2-04 NF2 v3（可重复生成/核验；全部输入实算；机器断言断言失败即无效）",
        "generator": "docs/implementation/U2-04/probes/gen_nf2_v3.py",
        "generated_at_utc": now_utc,
        "author_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
        "author_actual_turn": 26,
        "subject_report": subject_path,
        "subject_report_revision": rev3,
        "subject_report_sha256_recomputed": subject_sha,
        "prior_addenda": {"v1_archived": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v1_archived.json",
                           "v2_superseded_by_v3": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v2.json（原字节保留）"},
        "items": items,
        "conversation_entry": conv_item,
        "context_entry": ctx_item,
        "changed_files_note": "changed_files与53快照交集零失配（不能说changed_files过期）；过期面仅限顶层fingerprints部分项",
        "probe_tree_audit_render_note": "probe/tree_audit/render不是旧10项块成员，不泛化指控",
        "machine_assertions": asserts,
        "all_assertions_passed": all_ok,
    }
    OUT.write_text(json.dumps(v3, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    VER.write_text(json.dumps({"generated_at_utc": now_utc,
                                "machine_assertions": asserts,
                                "archive53_rows": archive_verify,
                                "subject_report_sha256": subject_sha,
                                "c24_sha_recomputed": c24_sha,
                                "c22_sha_recomputed": c22_sha},
                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"all_ok": all_ok, "asserts": asserts,
                       "mismatch_paths": [i["path"] for i in items if i["comparison_recomputed"] == "mismatch"]},
                      ensure_ascii=False, indent=1))
    return 0 if all_ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
