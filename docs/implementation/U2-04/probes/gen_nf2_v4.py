# -*- coding: utf-8 -*-
"""gen_nf2_v4.py — NF2 v4 生成/核验（可重复；turn27：逐行依据按实际review指纹成员自动选择）。

修正 v3 两处依据矛盾：conversation.py/context.py 的 basis 不再写C24
（C24的281指纹不含这两path），自动改选 C22 U2-02-review-3.json（SHA
e28d24da4776d2d8dedae5ac569c4eceea79e01f62e8020535852f6214c17f65），
并逐行断言：path 确实存在于所选 authority_review.fingerprints 且该 digest
== historically_approved_sha（不是仅验证review文件自身SHA）。
其余8项C24不变；原10路径/2失配/53字节/真实UTC/rev3/原签名不改。v3原字节不动。
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v4.json"
VER = REPO / "docs/implementation/U2-04/evidence/nf2_v4_verification.json"

C24_PATH = "docs/implementation/reviews/U2-03-review-1.json"
C24_SHA = "e64556f0630bd4af8284d6cc4d8869bd550aa8d9a4faf100ab0e161157424a5b"
C22_PATH = "docs/implementation/reviews/U2-02-review-3.json"
C22_SHA = "e28d24da4776d2d8dedae5ac569c4eceea79e01f62e8020535852f6214c17f65"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main() -> int:
    now_utc = datetime.now(timezone.utc).isoformat()
    subject_path = "docs/implementation/U2-03/execution_report.json"
    subject = json.loads((REPO / subject_path).read_text(encoding="utf-8"))
    rev3 = subject.get("revision")
    subject_sha = sha(REPO / subject_path)

    c24 = json.loads((REPO / C24_PATH).read_text(encoding="utf-8"))
    c24_fp = c24.get("fingerprints") or {}
    c24_sha_actual = sha(REPO / C24_PATH)
    c22 = json.loads((REPO / C22_PATH).read_text(encoding="utf-8"))
    c22_fp = c22.get("fingerprints") or {}
    c22_sha_actual = sha(REPO / C22_PATH)

    expected = json.loads((REPO / "docs/implementation/runtime/"
                            "U2-04_expected_historical_fingerprint_map.json")
                           .read_text(encoding="utf-8"))
    map_items = expected.get("items") or []

    snap_path = "docs/implementation/runtime/U2-03_pre_review1_source_snapshot/manifest.json"
    snap = json.loads((REPO / snap_path).read_text(encoding="utf-8"))
    arch_bad = 0
    archive_verify = []
    for e in (snap.get("files") or []):
        ap = e.get("archive_path") or e.get("path")
        ok = Path(ap).is_file() and sha(ap) == e.get("sha256")
        if not ok:
            arch_bad += 1
        archive_verify.append({"path": e.get("path"), "archive_path": ap,
                                "recomputed_match": ok})
    rev3_fps = subject.get("fingerprints") or {}

    items = []
    row_asserts = []
    for it in map_items:
        p = it["path"]
        old_declared = rev3_fps.get(p)
        approved = it.get("historically_approved_sha256")
        proof_path = it.get("proof_path")
        proof_sha_actual = sha(REPO / proof_path) if Path(REPO / proof_path).is_file() else None
        # 依据自动选择：path 在 C24.fp → C24；否则 C22
        if p in c24_fp:
            auth_path, auth_sha_exp, auth_fp = C24_PATH, C24_SHA, c24_fp
            covered_by_c24 = True
        else:
            auth_path, auth_sha_exp, auth_fp = C22_PATH, C22_SHA, c22_fp
            covered_by_c24 = False
        auth_sha_actual = c24_sha_actual if auth_path == C24_PATH else c22_sha_actual
        row_member = p in auth_fp
        row_digest_match = (auth_fp.get(p) == approved)
        row_asserts.append({"path": p, "authority_review": auth_path,
                             "path_in_authority_fingerprints": row_member,
                             "authority_fingerprint_equals_approved": row_digest_match,
                             "authority_review_sha_intact": auth_sha_actual == auth_sha_exp,
                             "proof_bytes_intact": proof_sha_actual == it.get("proof_sha256"),
                             "covered_by_c24": covered_by_c24})
        items.append({
            "path": p,
            "old_declared_sha256_full": old_declared,
            "historically_approved_sha256_full": approved,
            "basis": {
                "authority_review": auth_path,
                "authority_review_sha256": auth_sha_exp,
                "authority_review_sha256_recomputed": auth_sha_actual,
                "selection_rule": "path∈该review.fingerprints成员→选该review（逐行断言）；C24不含本path时选C22 U2-02-review-3",
                "path_in_authority_fingerprints": row_member,
                "authority_fingerprint_equals_approved": row_digest_match,
                "proof_path": proof_path,
                "proof_sha256_recomputed": proof_sha_actual,
                "proof_bytes_intact": proof_sha_actual == it.get("proof_sha256"),
            },
            "comparison_recomputed": ("match" if old_declared == approved else "mismatch"),
            "comparison_in_expected_map": it.get("comparison"),
            "consistent_with_c24": (old_declared == approved) if covered_by_c24 else None,
            "covered_by_c24": covered_by_c24,
            "not_covered_by_c24_note": (None if covered_by_c24 else
                                         "C24的281指纹不含本path——依据为C22直接指纹，不标consistent_with_c24"),
        })

    mismatches = sorted(i["path"] for i in items if i["comparison_recomputed"] == "mismatch")
    asserts = {
        "old10_path_set_equals_expected_map":
            sorted(i["path"] for i in map_items) == sorted(i["path"] for i in items),
        "old10_count": len(map_items),
        "mismatch_exactly_runtime_and_registry":
            mismatches == ["docs/implementation/U2-03/source_registry.json",
                            "services/unified_runtime.py"],
        "every_row_path_in_selected_authority_fp": all(r["path_in_authority_fingerprints"] for r in row_asserts),
        "every_row_authority_digest_equals_approved": all(r["authority_fingerprint_equals_approved"] for r in row_asserts),
        "every_row_authority_review_sha_intact": all(r["authority_review_sha_intact"] for r in row_asserts),
        "every_row_proof_bytes_intact": all(r["proof_bytes_intact"] for r in row_asserts),
        "conversation_context_authority_is_c22":
            all(r["authority_review"] == C22_PATH for r in row_asserts
                if r["path"] in ("agent/unified/conversation.py", "agent/unified/context.py")),
        "conversation_context_not_covered_by_c24":
            all(not r["covered_by_c24"] for r in row_asserts
                if r["path"] in ("agent/unified/conversation.py", "agent/unified/context.py")),
        "archive53_zero_mismatch": arch_bad == 0,
        "c24_review_bytes_intact": c24_sha_actual == C24_SHA,
        "c22_review_bytes_intact": c22_sha_actual == C22_SHA,
        "subject_revision_is_rev3": rev3 == "rev3",
    }
    all_ok = all(v for v in asserts.values() if isinstance(v, bool))

    v4 = {
        "record_type": "U2-04 NF2 v4（可重复生成/核验；turn27逐行依据按实际review指纹成员自动选择；机器断言失败即无效）",
        "generator": "docs/implementation/U2-04/probes/gen_nf2_v4.py",
        "generated_at_utc": now_utc,
        "author_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
        "author_actual_turn": 27,
        "subject_report": subject_path,
        "subject_report_revision": rev3,
        "subject_report_sha256_recomputed": subject_sha,
        "prior_addenda": {"v1_archived": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v1_archived.json",
                           "v2_retained": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v2.json",
                           "v3_retained": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession_v3.json（原字节不动；其conversation/context行依据矛盾由本版修正）"},
        "items": items,
        "row_asserts": row_asserts,
        "changed_files_note": "changed_files与53快照交集零失配；过期面仅限顶层fingerprints部分项",
        "probe_tree_audit_render_note": "probe/tree_audit/render不是旧10项块成员",
        "machine_assertions": asserts,
        "all_assertions_passed": all_ok,
    }
    OUT.write_text(json.dumps(v4, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    VER.write_text(json.dumps({"generated_at_utc": now_utc, "machine_assertions": asserts,
                                "row_asserts": row_asserts,
                                "archive53_rows": archive_verify},
                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"all_ok": all_ok, "asserts": asserts, "mismatches": mismatches},
                      ensure_ascii=False, indent=1))
    return 0 if all_ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
