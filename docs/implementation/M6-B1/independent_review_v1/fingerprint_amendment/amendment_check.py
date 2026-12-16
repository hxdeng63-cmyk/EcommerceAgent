# -*- coding: utf-8 -*-
"""M6-B1 review-1 fingerprint amendment — READ-ONLY verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=2).

Reads only. Writes ONLY inside the fingerprint_amendment directory:
  * an evidence copy of the CURRENT probe artifact bytes (freeze_verify_result.json) + its sha,
  * (if recoverable) the byte-exact ORIGINAL probe artifact whose sha equals the registered fingerprint,
  * amendment_check_result.json (deterministic: no elapsed/timing fields).
Never runs verify_freeze.py / snapshot_tree.py / independent_checks.py / run_children.py / build_review.py
(those rewrite artifacts on the E: drive). Nothing on the E: drive is written. No business SQL, no tests,
no CLI, no model/RF calls.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\m6_b1_pro_review_v1"
AMD = os.path.join(VIS, "fingerprint_amendment")
PROBE_REL = "Temp/mc_root/M6_B1_review1_live/freeze_verify_result.json"
EXPECT_ORIGINAL_REVIEW_SHA = "28a688d4ee4c45a3ecd7491ca521f86b9dc68732a6cda1e07b6624f42e90102b"
EXPECT_ORIGINAL_MD_SHA = "1cb6e81d31672aea82b6f98cc1f05e615a85b32d8f061b3415c436744a31fe5f"
EXPECT_ORIGINAL_FP_TXT_SHA = "3653035cec80e5a8ef795e0858ed05b3c22700d0710cc63ac60ca6147fe13e39"
AUTHORITY = {
    "docs/implementation/runtime/M6-B1_revision2_scope_and_ownership.json": "b426dea2231bc9693f98ac3349674234e79b52b543eccfbdbdbbfdb553fb229d",
    "docs/implementation/runtime/M6-B1_stopped_manifest_r2.json": "9ccb8cede5efe18514c14388ca491e47a5af48fd72c5cb08bb8c050a6501b176",
    "docs/implementation/M6-B1/implementation/execution_report.json": "a05dc00f27fbadb7d5ca72d554035a51dfb27a69af617d699c792a0ea9021f86",
}


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def read_bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def jload(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def mtime_s(p):
    st = os.stat(p)
    return _dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S.") + f"{st.st_mtime_ns % 1000000000:09d}"[:3]


def resolve(rel):
    return rel if os.path.isabs(rel) else os.path.join(REPO, *rel.split("/"))


def verify_map(mapping):
    m, miss, bad = 0, [], []
    for rel, exp in mapping.items():
        p = resolve(rel)
        if not os.path.isfile(p):
            miss.append(rel)
            continue
        if sha_file(p) == exp.lower():
            m += 1
        else:
            bad.append(rel)
    return {"total": len(mapping), "match": m, "missing": miss, "mismatch": bad, "all_match": m == len(mapping)}


def main():
    if __name__ != "__main__":
        return 0
    res = {"reviewer_session": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "actual_turn": 2, "correction_kind": "artifact_fingerprint_only"}

    # ---- 0. originals untouched (read-only) ---------------------------------------------------------
    rp, mp, fp = os.path.join(VIS, "review.json"), os.path.join(VIS, "review.md"), os.path.join(VIS, "fingerprints.txt")
    orig = jload(rp)
    res["originals"] = {"review.json": {"sha256": sha_file(rp), "expected": EXPECT_ORIGINAL_REVIEW_SHA, "mtime": mtime_s(rp)},
                        "review.md": {"sha256": sha_file(mp), "expected": EXPECT_ORIGINAL_MD_SHA, "mtime": mtime_s(mp)},
                        "fingerprints.txt": {"sha256": sha_file(fp), "expected": EXPECT_ORIGINAL_FP_TXT_SHA, "mtime": mtime_s(fp)},
                        "original_verdict": orig["verdict"], "original_generated_at": orig.get("generated_at")}
    res["originals_unchanged"] = all(res["originals"][k]["sha256"] == res["originals"][k]["expected"] for k in ("review.json", "review.md", "fingerprints.txt"))

    # ---- 1. evidence copy of the CURRENT probe artifact bytes -----------------------------------------
    probe = resolve(PROBE_REL)
    pb = read_bytes(probe)
    cur_sha = sha_bytes(pb)
    copy = os.path.join(AMD, f"freeze_verify_result.current_{cur_sha[:12]}.json")
    if not os.path.exists(copy):                      # never overwrite an existing evidence copy
        with open(copy, "wb") as fh:
            fh.write(pb)
    registered = next(f["sha256"] for f in orig["fingerprints"] if f["path"] == PROBE_REL)
    pj = json.loads(pb.decode("utf-8"))
    res["probe_artifact"] = {"path": PROBE_REL, "registered_sha256_in_original_review": registered, "current_sha256": cur_sha, "current_size": len(pb),
                             "current_mtime": mtime_s(probe), "evidence_copy": os.path.basename(copy), "evidence_copy_sha256": sha_file(copy),
                             "current_elapsed_sec_field": pj.get("elapsed_sec"), "variable_fields_in_generator": ["elapsed_sec"],
                             "mtime_after_original_review_written": os.stat(probe).st_mtime > os.stat(rp).st_mtime}

    # ---- 2. all 62 registered fingerprints vs current (read-only) ------------------------------------
    fps, mism = [], []
    for f in orig["fingerprints"]:
        p = resolve(f["path"])
        cur = sha_file(p) if os.path.isfile(p) else None
        fps.append({"path": f["path"], "registered_sha256": f["sha256"], "current_sha256": cur, "match": cur == f["sha256"]})
        if cur != f["sha256"]:
            mism.append(f["path"])
    res["fingerprints_62"] = {"total": len(fps), "consistent": sum(1 for x in fps if x["match"]), "mismatch_paths": mism,
                              "unique_paths": len({x["path"] for x in fps}) == len(fps),
                              "all_64hex": all(re.fullmatch(r"[0-9a-f]{64}", x["registered_sha256"]) for x in fps)}

    # ---- 3. 38 / 2124 / 16 / 9 current values (in-memory, no E: writes) + 3 authority files ------------
    man = jload(resolve("docs/implementation/runtime/M6-B1_stopped_manifest_r2.json"))
    scope = jload(resolve("docs/implementation/runtime/M6-B1_revision2_scope_and_ownership.json"))
    res["authority_sha256"] = {}
    for rel, exp in AUTHORITY.items():
        cur = sha_file(resolve(rel))
        res["authority_sha256"][rel] = {"expected": exp, "current": cur, "match": cur == exp}
    res["freeze_current"] = {"files": verify_map(man["files"]), "immutable": verify_map(man["immutable_source_witnesses"]),
                             "external": verify_map(man["protected_external_source_witnesses"]), "source_hashes": verify_map(man["source_hashes"]),
                             "scope_manifest_immutable_identical": scope["immutable_source_witnesses"] == man["immutable_source_witnesses"],
                             "scope_manifest_external_identical": scope["protected_external_source_witnesses"] == man["protected_external_source_witnesses"]}
    res["freeze_current_all_match"] = (all(res["freeze_current"][k]["all_match"] for k in ("files", "immutable", "external", "source_hashes"))
                                       and res["freeze_current"]["scope_manifest_immutable_identical"] and res["freeze_current"]["scope_manifest_external_identical"])

    # ---- 4. cause: byte-level recovery attempt over the single variable field ---------------------------
    # The generator (verify_freeze.py) writes json.dump(..., indent=2); the only time-varying field is elapsed_sec = round(t, 2).
    # If some 2-decimal value reproduces the REGISTERED sha256, those are provably the original bytes (SHA-256 preimage over a tiny, defined space).
    m = re.search(rb'"elapsed_sec": ([0-9.]+)', pb)
    rec = {"method": "replace only the elapsed_sec token in the current bytes by json.dumps(i/100) for i in 0..12000 and compare sha256 with the registered value",
           "current_token": m.group(1).decode() if m else None}
    found = None
    if m:
        head, tail = pb[:m.start(1)], pb[m.end(1):]
        for i in range(0, 12001):
            cand = json.dumps(i / 100).encode("ascii")
            if sha_bytes(head + cand + tail) == registered:
                found = (i / 100, head + cand + tail)
                break
    if found:
        val, ob = found
        rp2 = os.path.join(AMD, f"freeze_verify_result.recovered_{registered[:12]}.json")
        if not os.path.exists(rp2):
            with open(rp2, "wb") as fh:
                fh.write(ob)
        oj = json.loads(ob.decode("utf-8"))
        diff_keys = sorted(k for k in set(oj) | set(pj) if oj.get(k) != pj.get(k))
        rec.update({"recovered": True, "recovered_elapsed_sec": val, "recovered_sha256": sha_bytes(ob), "matches_registered": sha_bytes(ob) == registered,
                    "recovered_file": os.path.basename(rp2), "top_level_keys_differing_from_current": diff_keys,
                    "all_business_fields_identical": diff_keys == ["elapsed_sec"], "recovered_size": len(ob)})
    else:
        rec.update({"recovered": False, "note": "no 2-decimal elapsed_sec value reproduces the registered sha256; original bytes not recoverable by this method"})
    res["cause_recovery"] = rec
    res["cause_explanation"] = ("reviewer's own turn-1 final step re-ran verify_freeze.py AFTER build_review.py had registered the fingerprints "
                                "(review written 00:39:24, probe rewritten 00:39:49); the generator rewrites freeze_verify_result.json with a fresh elapsed_sec, "
                                "so the registered sha no longer describes the file. No business artifact involved.")

    # ---- 5. original business evidence reused by sha ---------------------------------------------------
    ic = resolve("Temp/mc_root/M6_B1_review1_live/independent_checks_result.json")
    ch = resolve("Temp/mc_root/M6_B1_review1_live/children_result.json")
    reg_ic = next((f["sha256"] for f in orig["fingerprints"] if f["path"].endswith("independent_checks_result.json")), None)
    reg_ch = next((f["sha256"] for f in orig["fingerprints"] if f["path"].endswith("children_result.json")), None)
    icj, chj = jload(ic), jload(ch)
    res["original_business_evidence_reused_by_sha"] = {
        "independent_checks_result.json": {"registered": reg_ic, "current": sha_file(ic), "match": sha_file(ic) == reg_ic, "n_checks": icj["n_checks"], "n_failed": icj["n_failed"], "reviewer_sql_statements": len(icj["reviewer_sql_executed"])},
        "children_result.json": {"registered": reg_ch, "current": sha_file(ch), "match": sha_file(ch) == reg_ch, "author_tests_total": sum(t["ran"] for t in chj["author_tests_in_process"]),
                                 "author_tests_all_ok": all(t["ok"] for t in chj["author_tests_in_process"]), "cli_children_ok": all(c["exit_code"] == 0 for c in chj["children"])},
        "repeated_business_sql_this_turn": 0, "repeated_test_suite_this_turn": 0}
    res["repeated_business_sql"] = 0
    res["repeated_test_suite"] = 0
    res["product_sources_unchanged"] = res["freeze_current_all_match"] and all(v["match"] for v in res["authority_sha256"].values())
    res["fingerprints_detail"] = fps
    out = os.path.join(AMD, "amendment_check_result.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ("originals_unchanged", "fingerprints_62", "freeze_current_all_match", "product_sources_unchanged", "cause_recovery", "repeated_business_sql", "repeated_test_suite")}, ensure_ascii=False, indent=1, default=str))
    print("probe_artifact:", json.dumps(res["probe_artifact"], ensure_ascii=False, default=str))
    print("freeze_current:", {k: (v["match"], v["total"]) for k, v in res["freeze_current"].items() if isinstance(v, dict)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
