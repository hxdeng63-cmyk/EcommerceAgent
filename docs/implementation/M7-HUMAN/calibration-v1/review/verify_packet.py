# -*- coding: utf-8 -*-
"""Independent read-only verification of the frozen M7 human-calibration packet.

Reviewer: independent native DSH-flash reviewer (session-06954fc3-81ea-4efb-8b11-5cdaeaeac6ea).
Rules of engagement honored by this script:
  * Python standard library only; no product-module import, no network/DB/HTTP/model calls;
  * reads source inputs read-only, never writes outside review/;
  * never executes the author build script;
  * recomputes: SHA-256 fingerprints, pair/query/candidate selection, JSON-path field
    associations, 12-item null annotations, CSV header/BOM/security whitelist, and
    old-judgment/sensitive-data leak scans, independently from the raw source files.
Output: review/verify_result.json
"""
import csv
import hashlib
import io
import json
import re
from pathlib import Path
WORKSPACE = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\m7_human_calibration_v1")
REVIEW_DIR = WORKSPACE / "review"
REPO = Path(r"E:\python\code\MultiAgent")
MANIFEST_PATH = REPO / "docs" / "implementation" / "runtime" / "M7_HUMAN_packet_stopped_manifest.json"
EXPECTED_MANIFEST_SHA = "cf4b2cd4ea6218a6f243bda0718cc5a17529b8a47f26724f2faf1b357f624e89"
CASES_PATH = REPO / "docs" / "implementation" / "runtime" / "M4_semantic_label_support" / "cases.json"
MEMBERS_PATH = REPO / "docs" / "implementation" / "runtime" / "M4_semantic_label_support" / "candidate_members.json"
ACCEPT_PATH = REPO / "evaluation" / "commerce" / "cases" / "acceptance" / "cases.json"
ORACLE_PATH = REPO / "evaluation" / "commerce" / "cases" / "oracle" / "m5_source_oracles.py"
TECH_PATH = REPO / "\u6280\u672f\u6587\u6863" / "CommerceAgent_\u6280\u672f\u65b9\u6848_V1.0.md"
AGREEMENT_PATH = REPO / "\u6280\u672f\u6587\u6863" / "CommerceAgent_V1.0.0_\u5f00\u53d1\u673a\u4ea4\u4ed8\u4e0e\u9a8c\u6536\u7ea6\u5b9a_2026-12-14.md"

AUTHOR_FILES = [
    "ai_translations.json", "annotation_template.csv", "build_packet.py",
    "evidence_manifest.json", "execution_report.json", "execution_report.md",
    "packet.json", "README.md", "review_packet.md", "source_manifest.json",
]
USER_FACING = ["packet.json", "README.md", "review_packet.md", "annotation_template.csv", "ai_translations.json"]

ITEM_KEYS_ALLOWED = {
    "item_id", "pair_id", "query", "query_bilingual_counterpart_for_reference",
    "structured_filter", "candidate_key", "text_excerpt", "text_original_length_chars",
    "text_excerpt_length_chars", "text_truncated_to_300", "text_masking_applied",
    "text_masking_records", "ai_translation_zh", "context_from_source", "source",
    "label", "topic_tags", "evidence_or_reason", "note",
}
CTX_KEYS_ALLOWED = {"score", "band", "lg", "state", "ym"}

checks = []
def check(cid, desc, passed, detail=""):
    checks.append({"id": cid, "desc": desc, "passed": bool(passed), "detail": detail})
    return bool(passed)

def sha256_path(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def read_text(p):
    with open(p, "r", encoding="utf-8-sig") as f:
        return f.read()

def read_bytes(p):
    with open(p, "rb") as f:
        return f.read()

def resolve(obj, path):
    if not path.startswith("$"):
        raise ValueError("bad json path: " + path)
    cur = obj
    for tok in re.findall(r"([A-Za-z0-9_]+)|\[(\d+)\]", path[2:]):
        cur = cur[tok[0]] if tok[0] else cur[int(tok[1])]
    return cur

def natural_key(pid):
    m = re.match(r"P(\d+)$", pid)
    return (0, int(m.group(1)), "") if m else (1, 0, pid)

res = {"script": "review/verify_packet.py", "verdict": "pass"}
# ---------- 0. frozen manifest ----------
actual_manifest_sha = sha256_path(MANIFEST_PATH)
res["stopped_manifest_sha256_actual"] = actual_manifest_sha
check("C01_manifest_sha", "frozen manifest SHA256 equals reviewer-brief value",
      actual_manifest_sha == EXPECTED_MANIFEST_SHA, actual_manifest_sha)
manifest = json.loads(read_text(MANIFEST_PATH))

frozen_mismatch = []
for name, sha in manifest["files"].items():
    actual = sha256_path(WORKSPACE / name)
    if actual != sha:
        frozen_mismatch.append({"file": name, "expected": sha, "actual": actual})
res["frozen_file_mismatches"] = frozen_mismatch
check("C02_frozen_files", "all 10 frozen packet files match manifest SHA256 (no post-freeze mutation)",
      not frozen_mismatch, frozen_mismatch or "all match")

manifest_flags_ok = (
    manifest.get("producer_session") == "session-bd57f5c9-1a7c-4b81-a7d6-e77d0b5944b6"
    and manifest.get("producer_job_id") == "hub-9-mxn70ll9"
    and manifest.get("producer_tier") == "pro"
    and manifest.get("provider") == "yijing"
    and manifest.get("model") == "glm-5.4"
    and manifest.get("human_confirmed") is False
    and manifest.get("counts_as_heldout") is False
    and manifest.get("counts_as_m7_evaluation_complete") is False
    and bool(manifest.get("author_reported_deviations"))
    and bool(manifest.get("root_selection_clarification"))
)
check("C03_manifest_identity", "manifest producer identity + not-confirmed flags + self-reported deviations present",
      manifest_flags_ok, json.dumps({k: manifest.get(k) for k in
      ["producer_session", "producer_job_id", "producer_tier", "provider", "model",
       "human_confirmed", "counts_as_heldout", "counts_as_m7_evaluation_complete"]}, ensure_ascii=False))

# ---------- 1. inputs ----------
cases = json.loads(read_text(CASES_PATH))
members = json.loads(read_text(MEMBERS_PATH))
accept = json.loads(read_text(ACCEPT_PATH))
tech_txt = read_text(TECH_PATH)
agreement_txt = read_text(AGREEMENT_PATH)
packet = json.loads(read_text(WORKSPACE / "packet.json"))
source_manifest = json.loads(read_text(WORKSPACE / "source_manifest.json"))
evidence_manifest = json.loads(read_text(WORKSPACE / "evidence_manifest.json"))
report = json.loads(read_text(WORKSPACE / "execution_report.json"))
translations = json.loads(read_text(WORKSPACE / "ai_translations.json"))

actual_shas = {
    "m4_cases": sha256_path(CASES_PATH),
    "m4_candidate_members": sha256_path(MEMBERS_PATH),
    "acceptance_cases": sha256_path(ACCEPT_PATH),
    "m5_source_oracles": sha256_path(ORACLE_PATH),
    "tech_spec": sha256_path(TECH_PATH),
    "delivery_agreement": sha256_path(AGREEMENT_PATH),
}
res["actual_input_sha256"] = actual_shas

bad_inputs = []
for key, sha in actual_shas.items():
    p_sha = packet["inputs"].get(key, {}).get("sha256")
    s_sha = source_manifest["inputs"].get(key, {}).get("sha256")
    r_sha = report["input_sha_consistency"]["per_input"].get(key, {}).get("finalize_sha256")
    if not (p_sha == s_sha == r_sha == sha):
        bad_inputs.append({"key": key, "actual": sha, "packet": p_sha,
                           "source_manifest": s_sha, "report": r_sha})
check("C04_input_sha", "actual source SHA256 == packet.json == source_manifest == execution_report (6 inputs)",
      not bad_inputs, bad_inputs or "all match")

ev_bad = []
for entry in evidence_manifest["outputs"]:
    p = WORKSPACE / entry["name"]
    if sha256_path(p) != entry["sha256"] or p.stat().st_size != entry["size_bytes"]:
        ev_bad.append(entry["name"])
check("C05_evidence_manifest", "evidence_manifest outputs SHA/size match actual files",
      not ev_bad, ev_bad or "all match")
# ---------- 2. ordering + selection recomputation ----------
file_order = [c["pair_id"] for c in cases["cases"]]
natural_order = sorted(file_order, key=natural_key)
lexical_order = sorted(file_order)
po = packet["selection_rule"]["pair_order"]
check("C06_pair_orders",
      "pair order claims (file/natural/pure-lexical) recomputed and equal to packet.json records",
      po["pair_ids_in_file_order"] == file_order
      and po["pair_ids_natural_order"] == natural_order
      and po["pair_ids_pure_lexicographic_order"] == lexical_order,
      "file=%s natural=%s lexical=%s" % (file_order, natural_order, lexical_order))

members_by_pair = {k: {m["key"]: m for m in v} for k, v in members.items()}
def pair_has_real_candidates(c):
    ks = c.get("candidate_keys") or []
    return bool(ks) and any(
        k in members_by_pair.get(c["pair_id"], {})
        and (members_by_pair[c["pair_id"]][k].get("text") or "").strip()
        for k in ks)

with_cand = [c["pair_id"] for c in sorted(cases["cases"], key=lambda c: natural_key(c["pair_id"]))
             if pair_has_real_candidates(c)]
first4 = with_cand[:4]
check("C07_first4_pairs",
      "natural-order first 4 pairs with real candidates == P1,P2,P3,P4 (root clarification: natural order accepted; candidate_keys stay lexical)",
      first4 == ["P1", "P2", "P3", "P4"],
      "with_candidates=%s first4=%s" % (with_cand, first4))

recomputed = {}
per_pair_counts = {}
for c in cases["cases"]:
    pid = c["pair_id"]
    if pid not in first4:
        continue
    qs = c["queries"]
    first_q = next(q for q in qs if (q.get("query") or "").strip())
    keys_sorted = sorted(set(c["candidate_keys"]))
    picked, missing = [], 0
    for k in keys_sorted:
        m = members_by_pair[pid].get(k)
        if m is not None and (m.get("text") or "").strip():
            if len(picked) < 3:
                picked.append(k)
        else:
            missing += 1
    recomputed[pid] = {"query": first_q, "queries": qs, "filter": c["structured_filter"],
                       "picked": picked, "keys_sorted_total": len(keys_sorted),
                       "found_with_text": len(keys_sorted) - missing,
                       "missing_in_sorted_scan": missing}
    per_pair_counts[pid] = len(picked)

sel_ok = True
sel_detail = []
for pid, r in recomputed.items():
    log = next(x for x in packet["selection_rule"]["selection_log"] if x["pair_id"] == pid)
    ok = (log["candidate_keys_sorted_lexicographic_first3_picked"] == r["picked"]
          and log["candidate_keys_total"] == r["keys_sorted_total"]
          and log["keys_found_with_text"] == r["found_with_text"]
          and log["picked_count"] == 3
          and log["not_found_or_empty_within_sorted_scan"] == 0)
    if not ok:
        sel_ok = False
        sel_detail.append({"pair": pid, "packet_log": log, "recomputed": r})
check("C08_selection_log",
      "independent re-selection (lexicographic candidate_keys, first 3 found-with-text) matches packet selection_log for all 4 pairs",
      sel_ok, sel_detail or "; ".join("%s:%s" % (p, r["picked"]) for p, r in recomputed.items()))

query_ok = True
q_detail = []
for pid, r in recomputed.items():
    q0, q1 = r["queries"][0], r["queries"][1]
    if not (q0.get("query") or "").strip() or q0.get("lang") != "zh" or q1.get("lang") != "pt":
        query_ok = False
        q_detail.append({"pair": pid, "q0_lang": q0.get("lang"), "q1_lang": q1.get("lang")})
check("C09_first_nonempty_query",
      "each selected pair: queries[0] is first non-empty query (zh) and queries[1] is pt counterpart",
      query_ok, q_detail or "ok for P1-P4")

items = packet["items"]
check("C10_item_count",
      "packet items == 12 (max_items=12), 4 pairs x 3, no shortage",
      len(items) == 12 == packet["selection_rule"]["max_items"]
      and per_pair_counts == {"P1": 3, "P2": 3, "P3": 3, "P4": 3}
      and packet["selection_rule"]["shortage_explanation"] is None,
      "items=%d per_pair=%s" % (len(items), per_pair_counts))
# ---------- 3. per-item field association / authenticity ----------
id_ok = all(it["item_id"] == "HC%03d" % (i + 1) for i, it in enumerate(items))
check("C11_item_ids", "item ids HC001..HC012 sequential", id_ok, [it["item_id"] for it in items])

item_fail = []
md_text = read_text(WORKSPACE / "review_packet.md")
for it in items:
    pid = it["pair_id"]
    r = recomputed[pid]
    k = it["candidate_key"]
    idx_case = int(re.search(r"\[(\d+)\]$", it["source"]["candidate_key_json_path"]).group(1))
    idx_mem = int(re.search(r"\[(\d+)\]$", it["source"]["member_json_path"]).group(1))
    src_case = resolve(cases, it["source"]["pair_json_path"])
    mem_list = resolve(members, it["source"]["member_json_path"].rsplit("[", 1)[0])
    mem = resolve(members, it["source"]["text_json_path"].split(".text")[0])
    problems = []
    if pid not in first4:
        problems.append("pair not in recomputed first4")
    if src_case["pair_id"] != pid:
        problems.append("pair_json_path resolves to wrong pair")
    if resolve(cases, it["source"]["query_json_path"]) != it["query"]["text"]:
        problems.append("query_json_path mismatch")
    if resolve(cases, it["source"]["filter_json_path"]) != it["structured_filter"]:
        problems.append("filter_json_path mismatch")
    if src_case["candidate_keys"][idx_case] != k:
        problems.append("candidate_key_json_path index mismatch")
    if r["query"]["query"] != it["query"]["text"]:
        problems.append("query is not first non-empty query")
    cp = it.get("query_bilingual_counterpart_for_reference", {})
    if resolve(cases, cp["json_path"]) != cp["text"]:
        problems.append("counterpart json_path mismatch")
    if not (0 <= idx_mem < len(mem_list)) or mem_list[idx_mem].get("key") != k:
        problems.append("member_json_path index/key mismatch")
    if mem.get("key") != k:
        problems.append("text_json_path resolves to different member")
    src_text = mem.get("text") or ""
    if it["text_excerpt"] != src_text[:300]:
        problems.append("text_excerpt not exact <=300-char excerpt of source text")
    if it["text_original_length_chars"] != len(src_text) or it["text_excerpt_length_chars"] != len(it["text_excerpt"]):
        problems.append("length bookkeeping mismatch")
    if it["text_truncated_to_300"] != (len(src_text) > 300):
        problems.append("truncation flag mismatch")
    if it["text_masking_applied"] or it["text_masking_records"]:
        problems.append("unexpected masking records")
    if len(it["text_excerpt"]) > 300:
        problems.append("excerpt >300 chars")
    ctx = it["context_from_source"]
    if set(ctx.keys()) - CTX_KEYS_ALLOWED:
        problems.append("context keys outside whitelist")
    for f in CTX_KEYS_ALLOWED:
        if resolve(members, it["source"]["context_json_paths"][f]) != ctx.get(f):
            problems.append("context %s mismatch" % f)
    if set(it.keys()) - ITEM_KEYS_ALLOWED:
        problems.append("item has unexpected keys: %s" % sorted(set(it.keys()) - ITEM_KEYS_ALLOWED))
    for f in ("label", "topic_tags", "evidence_or_reason", "note"):
        if it.get(f) is not None:
            problems.append("annotation %s not null" % f)
    ai = it["ai_translation_zh"]
    if not (ai["ai_assisted"] and ai["original_prevails"] and ai["implies_label"] is False
            and ai["source"] == "prepared_by_agent_not_human"):
        problems.append("ai_translation flags wrong")
    if translations["items"].get(it["item_id"], {}).get("text_zh") != ai["text"]:
        problems.append("ai_translations.json text mismatch")
    if translations["items"].get(it["item_id"], {}).get("candidate_key") != k:
        problems.append("ai_translations.json candidate_key mismatch")
    for line in it["text_excerpt"].split("\n"):
        if ("> " + line) not in md_text:
            problems.append("excerpt line missing in review_packet.md")
    if problems:
        item_fail.append({"item": it["item_id"], "problems": problems})
check("C12_item_authenticity",
      "all 12 items: JSON-path associations resolve, excerpt is exact <=300-char source excerpt, context fields match candidate_members, AI-translation flags marked, annotations null, excerpt present in review_packet.md",
      not item_fail, item_fail or "all 12 verified")

tcr = {t["item_id"]: t for t in source_manifest["text_copy_records"]}
smr = {s["item_id"]: s for s in source_manifest["selection_relationships"]}
tcr_fail = []
for it in items:
    t = tcr.get(it["item_id"], {})
    s = smr.get(it["item_id"], {})
    if not (t.get("candidate_key") == s.get("candidate_key") == it["candidate_key"]
            and t.get("text_original_length_chars") == it["text_original_length_chars"]
            and t.get("text_excerpt_length_chars") == it["text_excerpt_length_chars"]
            and t.get("truncated_to_300") == it["text_truncated_to_300"]
            and t.get("masking_applied") == it["text_masking_applied"]
            and s.get("member_json_path") == it["source"]["member_json_path"]
            and s.get("candidate_key_json_path") == it["source"]["candidate_key_json_path"]):
        tcr_fail.append(it["item_id"])
check("C13_source_manifest_consistency",
      "source_manifest selection_relationships/text_copy_records agree with packet items",
      not tcr_fail, tcr_fail or "all consistent")
# ---------- 4. leak / sensitive scans ----------
outputs_text = {name: read_text(WORKSPACE / name) for name in AUTHOR_FILES}
outputs_text["review/verify_packet.py"] = read_text(Path(__file__))
member_texts = [m.get("text") or "" for v in members.values() for m in v]

reasons = [v.get("reason") for c in cases["cases"] for v in c["judgments"].values()
           if isinstance(v, dict) and (v.get("reason") or "").strip()]
evids = [v.get("evidence") for c in cases["cases"] for v in c["judgments"].values()
         if isinstance(v, dict) and (v.get("evidence") or "").strip()]
evid_quoting = [e for e in evids if any(e in t or t in e for t in member_texts)]
evid_nonquoting = [e for e in evids if e not in evid_quoting]

displayed_corpus = set()
for it in items:
    displayed_corpus.add(it["query"]["text"])
    displayed_corpus.add(it["query_bilingual_counterpart_for_reference"]["text"])
    displayed_corpus.add(it["text_excerpt"])
    displayed_corpus.add(it["ai_translation_zh"]["text"])
    displayed_corpus.add(it["candidate_key"])
    for f in CTX_KEYS_ALLOWED:
        displayed_corpus.add(str(it["context_from_source"][f]))
leaks = []
benign = []
for s in reasons + evid_nonquoting:
    for name, txt in outputs_text.items():
        if s in txt:
            if any(len(d) >= len(s) and s in d for d in displayed_corpus):
                benign.append({"string": s, "file": name,
                               "reason": "short phrase is verbatim substring of legitimately displayed source text/query/translation"})
            else:
                leaks.append({"string": s[:60], "file": name})
for c in cases["cases"]:
    th = c.get("theme")
    if isinstance(th, str):
        for name, txt in outputs_text.items():
            if th in txt and not any(len(d) >= len(th) and th in d for d in displayed_corpus):
                leaks.append({"string": ("theme:" + th)[:60], "file": name})
    for u in (c.get("uncertain_or_disputed") or []):
        us = u if isinstance(u, str) else json.dumps(u, ensure_ascii=False)
        if re.match(r"^rk_[0-9a-f]+_\d+$", us):
            continue  # candidate_key display for provenance is explicitly allowed
        for name, txt in outputs_text.items():
            if len(us) > 12 and us in txt:
                leaks.append({"string": ("uncertain:" + us)[:60], "file": name})
res["benign_coincidences"] = benign
reasons_distinct_len6 = len(set(r for r in reasons if len(r) >= 6))
res["judgment_scan_counts"] = {"reasons_total_nonempty": len(reasons),
                               "reasons_distinct_len_ge6": reasons_distinct_len6,
                               "evidence_total": len(evids),
                               "evidence_quoting_review_text": len(evid_quoting),
                               "evidence_nonquoting": len(evid_nonquoting)}
rep_leak = report["checks"]["leak_check"]
check("C14_judgment_leak",
      "no old judgment reason / non-quoting evidence / theme / disputed-verbatim string appears in any output beyond benign short-phrase coincidences that are verbatim substrings of legitimately displayed source text; counts reproduce execution_report (87/30/0)",
      not leaks and reasons_distinct_len6 == rep_leak["judgment_reason_strings_checked"] == 87
      and len(evid_quoting) == rep_leak["judgment_evidence_strings_that_quote_review_text_skipped"] == 30
      and len(evid_nonquoting) == rep_leak["judgment_evidence_strings_not_quoting_review_text_checked"] == 0,
      json.dumps({"leaks": leaks, "benign": benign}, ensure_ascii=False))

acc_strings = []
for c in accept.get("cases", []):
    for field in ("expected", "numeric_refs", "query_plan_expect"):
        if field in c:
            acc_strings.append(json.dumps(c[field], ensure_ascii=False))
    if isinstance(c.get("query"), str):
        acc_strings.append(c["query"])
acc_leaks = [s[:50] for s in acc_strings if len(s) > 8 and any(s in txt for txt in outputs_text.values())]
check("C15_acceptance_no_leak",
      "acceptance cases expected/numeric_refs/query_plan_expect values and case queries absent from all outputs",
      not acc_leaks, acc_leaks or "0 hits over %d strings" % len(acc_strings))

blind_ok = (packet["exposed_evidence"]["blind_test_statement"] == accept.get("blind_test_statement")
            and packet["exposed_evidence"]["label_source"] == accept.get("label_source")
            and packet["exposed_evidence"]["human_confirmed"] == accept.get("human_confirmed"))
check("C16_blind_statement_quote",
      "exposed_evidence blind_test_statement/label_source/human_confirmed equal acceptance source fields (exposure status truthful)",
      blind_ok, "matches" if blind_ok else "mismatch")

pol = cases.get("relevance_policy", {})
pol_ok = (packet["rule_under_confirmation"]["relevance_policy_definition_from_source"] == pol.get("definition")
          and packet["rule_under_confirmation"]["relevance_policy_default_on_uncertain_from_source"] == pol.get("default_on_uncertain")
          and packet["rule_under_confirmation"]["relevance_policy_bilingual_pairs_share_relevant"] == pol.get("bilingual_pairs_share_relevant"))
check("C17_policy_quote",
      "relevance_policy quoted in packet equals source $.relevance_policy (definition/default_on_uncertain/bilingual flag)",
      pol_ok, "matches" if pol_ok else "mismatch")

clause = packet["rule_under_confirmation"]["human_confirmation_clause"]
clause_ok = clause["text"] in agreement_txt
check("C18_agreement_quote", "human_confirmation_clause text is exact substring of delivery agreement file",
      clause_ok, "found" if clause_ok else "NOT FOUND in agreement")

tech_marks = ["15.1", "15.2", "15.4", "15.8", "16.1", "16.3", "G6", "T11"]
tech_missing = [m for m in tech_marks if m not in tech_txt]
check("C19_techspec_refs", "tech_spec referenced sections exist in tech spec file",
      not tech_missing, tech_missing or "all present")
# sensitive data scan on user-facing display surfaces
email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
cpf_re = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")
cnpj_re = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")
phone_re = re.compile(r"\+?\(?\d{2,3}\)?[\s-]?\d{4,5}[\s-]?\d{4}")
display_text_targets = {
    "README.md": outputs_text["README.md"],
    "review_packet.md": outputs_text["review_packet.md"],
    "annotation_template.csv": outputs_text["annotation_template.csv"],
    "ai_translations.json": outputs_text["ai_translations.json"],
}
display_text_targets["packet.json(items-text-only)"] = "\n".join(
    it["query"]["text"] + "\n" + it["query_bilingual_counterpart_for_reference"]["text"]
    + "\n" + it["text_excerpt"] + "\n" + it["ai_translation_zh"]["text"] for it in items)
sens_hits = []
for name, txt in display_text_targets.items():
    for rx, tag in ((email_re, "email"), (cpf_re, "cpf"), (cnpj_re, "cnpj"), (phone_re, "phone")):
        for m in rx.finditer(txt):
            sens_hits.append({"file": name, "type": tag, "match": m.group(0)})
CAP = "A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00c2\u00ca\u00d4\u00c3\u00d5\u00c7"
LOW = "a-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00e2\u00ea\u00f4\u00e3\u00f5\u00e7"
name_re = re.compile("[" + CAP + "][" + LOW + "]+(?: [" + CAP + "][" + LOW + "]+)+")
name_hits = [m.group(0) for name, txt in display_text_targets.items() for m in name_re.finditer(txt)]
check("C20_sensitive_scan",
      "no email/CPF/CNPJ/phone pattern in user-facing surfaces; no two-capitalized-word full-name-like hit",
      not sens_hits and not name_hits,
      json.dumps({"patterns": sens_hits, "name_like": name_hits[:10]}, ensure_ascii=False))

pred_keys = []
def walk_keys(o, path="$"):
    if isinstance(o, dict):
        for kk, vv in o.items():
            if (re.search(r"judgment|relevant_keys|uncertain|confidence|predict|rank_score|score_model", kk, re.I)
                    and not kk.startswith("relevance_policy")):
                pred_keys.append(path + "." + kk)
            walk_keys(vv, path + "." + kk)
    elif isinstance(o, list):
        for i, vv in enumerate(o):
            walk_keys(vv, path + "[%d]" % i)
walk_keys(packet)
check("C21_no_prediction_keys",
      "packet.json contains no judgment/relevant_keys/confidence/prediction/rank_score keys (score only as whitelisted review-score context)",
      not pred_keys, pred_keys or "none")

# ---------- 5. CSV checks ----------
csv_bytes = read_bytes(WORKSPACE / "annotation_template.csv")
check("C22_csv_bom", "annotation_template.csv starts with UTF-8 BOM (EF BB BF)",
      csv_bytes[:3] == b"\xef\xbb\xbf", " ".join("%02X" % b for b in csv_bytes[:3]))
rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
header, data = rows[0], rows[1:]
csv_ok = (header == ["packet_id", "item_id", "label", "topic_tags", "evidence_or_reason", "note"]
          and len(data) == 12
          and all(r[0] == "m7_human_calibration_v1" and r[1] == "HC%03d" % (i + 1)
                  and r[2] == "" and r[3] == "" and r[4] == "" and r[5] == ""
                  for i, r in enumerate(data)))
check("C23_csv_structure",
      "CSV header exact; 12 rows; neutral ids only; label/topic_tags/evidence_or_reason/note all empty",
      csv_ok, "header=%s rows=%d" % (header, len(data)))
formula_bad = [cell for r in data for cell in r
               if cell[:1] in ("=", "+", "-", "@") or "\t" in cell or "\r" in cell]
neutral_ok = all(cell in ("", "m7_human_calibration_v1") or re.match(r"^HC\d{3}$", cell)
                 for r in data for cell in r)
check("C24_csv_security",
      "no formula-injection-leading cells; every data cell is a neutral ID or empty (no review text in CSV)",
      not formula_bad and neutral_ok, formula_bad or "clean")
# ---------- 6. identity / over-claim / fabricated-confirmer checks ----------
flags_ok = (packet["human_confirmed"] is False and packet["gold_status"] == "AWAITING_HUMAN_INPUT"
            and packet["agent_prepared"] is True and packet["exposed_cases"] is True
            and packet["counts_as_heldout"] is False and packet["contains_sql_numeric_gold"] is False
            and report["human_confirmed"] is False and report["gold_status"] == "AWAITING_HUMAN_INPUT"
            and report["counts_as_heldout"] is False)
check("C25_identity_flags",
      "packet.json + execution_report.json identity flags: human_confirmed=false / gold_status=AWAITING_HUMAN_INPUT / agent_prepared=true / exposed_cases=true / counts_as_heldout=false / no SQL numeric gold",
      flags_ok, "gold_status=" + str(packet.get("gold_status")))

identity_docs_ok = all(("human_confirmed=false" in outputs_text[n].lower())
                       and ("counts_as_heldout=false" in outputs_text[n].lower())
                       for n in ("README.md", "review_packet.md", "execution_report.md"))
check("C26_identity_documented",
      "README.md / review_packet.md / execution_report.md all state human_confirmed=false and counts_as_heldout=false",
      identity_docs_ok, "")

fabricated = []
def find_confirmer(o, path="$"):
    if isinstance(o, dict):
        for kk, vv in o.items():
            if re.search(r"confirm(ed)?_(by|at)|annotator|confirmer", kk, re.I):
                if vv not in (None, "", False):
                    fabricated.append(path + "." + kk)
            find_confirmer(vv, path + "." + kk)
    elif isinstance(o, list):
        for i, vv in enumerate(o):
            find_confirmer(vv, path + "[%d]" % i)
find_confirmer(packet)
find_confirmer(report)
reply_filled = []
for name in AUTHOR_FILES:
    for m in re.finditer(r"\bHC\d{3}\uff5c(?:\u76f8\u5173|\u4e0d\u76f8\u5173|\u4e0d\u786e\u5b9a)(?!/)", outputs_text[name]):
        reply_filled.append({"file": name, "match": m.group(0)})
check("C27_no_fabricated_confirmer",
      "no confirmer/confirmation-time values fabricated anywhere; no actually filled label reply line (reply-format template lines in README/packet are instructions, not fabricated confirmations)",
      not fabricated and not reply_filled,
      json.dumps({"keys": fabricated, "lines": reply_filled}, ensure_ascii=False))

overclaim = []
for pat in (r"M7\s*(?:\u5df2\u5b8c\u6210|\u5b8c\u6210\u4e86|\u5df2\u901a\u8fc7|evaluation complete)",
            r"human_gold\s*\u53ef\u7528", r"\u76f2\u6d4b\u96c6\u5df2\u5efa", r"independent gold available"):
    for name in AUTHOR_FILES:
        for m in re.finditer(pat, outputs_text[name]):
            overclaim.append({"file": name, "match": m.group(0)})
check("C28_no_overclaim",
      "no 'M7 completed/passed', 'human_gold available', 'blind set built' claims in any output",
      not overclaim, overclaim or "none")

negation_ok = ("V1/M7 \u5b8c\u6210\u6216\u901a\u8fc7" in outputs_text["README.md"].replace("**", "")
               and "\u5c1a\u4e0d\u53ef\u7528" in outputs_text["README.md"]
               and "\u4e0d\u662f\u7559\u51fa\u96c6\u3001\u4e0d\u662f\u76f2\u8bc4" in outputs_text["review_packet.md"])
check("C29_explicit_negation",
      "README explicitly negates M7-completion and human_gold availability; review_packet negates blind-evaluation identity",
      negation_ok, "")

# ---------- 7. build script hygiene ----------
bp = read_text(WORKSPACE / "build_packet.py")
imports = sorted(set(re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)", bp, re.M)))
stdlib_ok = all(m.split(".")[0] in {"argparse", "csv", "hashlib", "json", "os", "re", "sys",
                                    "datetime", "pathlib", "__future__"} for m in imports)
net_tokens = [t for t in ("requests", "urllib", "socket", "http.client", "subprocess",
                          "smtplib", "telnetlib") if t in bp]
check("C30_build_script_hygiene", "build_packet.py imports stdlib only; no network/subprocess tokens",
      stdlib_ok and not net_tokens, "imports=%s net=%s" % (imports, net_tokens))

# ---------- 8. report counts vs actual ----------
rep_ok = (report["selection_counts"]["items"] == 12 and report["selection_counts"]["pairs_selected"] == 4
          and report["selection_counts"]["per_pair"] == {"P1": 3, "P2": 3, "P3": 3, "P4": 3}
          and report["selection_counts"]["ai_translations_applied"] == 12
          and report["selection_counts"]["text_truncated_items"] == 0
          and report["selection_counts"]["text_masked_items"] == 0
          and report["agent"]["session_id"] == "session-bd57f5c9-1a7c-4b81-a7d6-e77d0b5944b6"
          and report["agent"]["provider"] is None and report["agent"]["model"] is None)
check("C31_report_counts",
      "execution_report selection counts/session match recomputed reality; unfilled provider/model left null (not retrofitted)",
      rep_ok, "")

md_blank = len(re.findall(r"- label\uff08\u76f8\u5173 / \u4e0d\u76f8\u5173 / \u4e0d\u786e\u5b9a\uff09\uff1a\s*(?:\n|$)", md_text))
md_ok = (md_blank == 12
         and len(re.findall(r"- topic_tags\uff08\u53ef\u9009\uff09\uff1a\s*(?:\n|$)", md_text)) == 12
         and len(re.findall(r"- evidence_or_reason\uff1a\s*(?:\n|$)", md_text)) == 12
         and len(re.findall(r"- note\uff1a\s*(?:\n|$)", md_text)) == 12)
check("C32_md_annotation_blank", "review_packet.md: all 12 HC sections have 4 blank annotation lines",
      md_ok, "blank label lines=%d" % md_blank)

ai_mark_ok = (translations["ai_assisted"] is True and translations["implies_label"] is False
              and translations["original_prevails"] is True
              and packet["ai_translation"]["applied"] == 12
              and ("AI \u8f85\u52a9" in outputs_text["review_packet.md"]))
label_words_in_tr = [iid for iid, v in translations["items"].items()
                     if re.search(r"\uff08\u76f8\u5173|\u4e0d\u76f8\u5173\uff09|\u5224\u65ad\u4e3a|\u5efa\u8bae\u6807\u4e3a", v["text_zh"])]
check("C33_ai_translation_marking",
      "AI translations marked ai_assisted/original_prevails/implies_label=false in all surfaces; no label verdict wording inside translation texts",
      ai_mark_ok and not label_words_in_tr, label_words_in_tr or "ok")

# ---------- verdict ----------
res["checks"] = checks
failed = [c["id"] for c in checks if not c["passed"]]
res["failed_checks"] = failed
res["verdict"] = "pass" if not failed else "fail"

REVIEW_DIR.mkdir(exist_ok=True)
with open(REVIEW_DIR / "verify_result.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("verdict:", res["verdict"])
print("checks:", len(checks), "failed:", failed)
for c in checks:
    print(("PASS" if c["passed"] else "FAIL"), c["id"], "-", c["desc"][:70], "|", str(c["detail"])[:90])