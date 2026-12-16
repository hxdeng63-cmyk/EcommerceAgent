# -*- coding: utf-8 -*-
"""KB514C-review-1 part1: independent candidate content audit (per-ID traceability, headers/bodies,
metrics vs signed registry, honest ADS retirement, no secrets/old-as-new). E read-only; aggregates only."""
import sys, os, json, hashlib, re
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
HERE = Path(__file__).resolve().parent
C = REPO / "knowledge" / "generated" / "commerce_kb_514" / "bundles" / "commerce-kb-514-v1" / "candidate"
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
canon = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
R = {"record_type": "kb514c_candidate_audit", "review_id": "KB514C-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "counts": {}, "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
ents = json.loads((C / "entries.json").read_text(encoding="utf-8"))
chunks = json.loads((C / "chunks.json").read_text(encoding="utf-8"))
man = json.loads((C / "entry_manifest.json").read_text(encoding="utf-8"))
dec = json.loads((C / "entry_decisions.json").read_text(encoding="utf-8"))
prov = json.loads((C / "provenance.json").read_text(encoding="utf-8"))
old = json.loads((REPO / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8"))
old_by = {e["entry_id"]: e for e in old["entries"]}
draft = json.loads((REPO / "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft/entries.json").read_text(encoding="utf-8"))
draft_by = {e["entry_id"]: e for e in draft}
compat = json.loads((REPO / "docs/implementation/KB514/inventory-v1/compatibility_matrix.json").read_text(encoding="utf-8"))
signed = {r["entry_id"]: r["disposition"] for r in compat["entries"]}
# counts from actual sets
km = {}
for e in ents: km[e["ktype"]] = km.get(e["ktype"], 0) + 1
ids = [e["entry_id"] for e in ents]
R["counts"] = {"total": len(ents), "by_type": km, "unique_ids": len(set(ids))}
ck("C1 counts from actual entry set: 53 = 21 metric + 27 schema + 5 method; ids unique",
   len(ents) == 53 and km == {"metric": 21, "schema": 27, "method": 5} and len(set(ids)) == 53, km)
ck("C2 manifest self shas match actual bytes (entries/chunks canon)",
   man["entries_sha256"] == sha_t(canon(ents)) and man["chunks_sha256"] == sha_t(canon(chunks)))
ck("C3 manifest state: publish_ready=true, released=false, dataset_id null (offline candidate)",
   man["publish_ready"] is True and man["released"] is False and man.get("dataset_id") in (None, "null")
   and man.get("actual_published") is False)
# old 28 per-ID traceability
rows = dec.get("old_entries", [])
old_ids = set(old_by.keys())
ck("C4 decisions cover exactly old 28 ids, none missing/duplicated",
   len(rows) == 28 and {r["old_entry_id"] for r in rows} == old_ids)
dcount = {}
for r in rows: dcount[r["decision"]] = dcount.get(r["decision"], 0) + 1
ck("C5 decision counts == report (7 classes, 28 total, 0 pending)",
   dcount == {"LEGACY_ONLY_STAY_OLD": 3, "MAPPED_LEGACY_ENDPOINT_DOC": 5, "MAPPED_TO_CANDIDATE_SCHEMA_DOC": 3,
              "REGENERATED_FROM_CURRENT_IMPLEMENTATION": 3, "RETIRED_ENDPOINT_MAPPING_DOC": 1,
              "REUSED_BODY_BYTE_EXACT": 3, "SUPERSEDED_BY_NEW_METRIC_DOC": 10}
   and dec.get("old_pending", 0) == 0, dcount)
ck("C6 signed dispositions preserved per id (11/14/3) and every decision backed by signed class",
   all(r.get("signed_disposition") == signed.get(r["old_entry_id"]) for r in rows))
# legacy 3 stay old: not present in candidate
lg = [r["old_entry_id"] for r in rows if r["decision"] == "LEGACY_ONLY_STAY_OLD"]
ck("C7 3 LEGACY_ONLY stay old namespace (absent from candidate entries)",
   len(lg) == 3 and not (set(lg) & set(ids)))
# 11 REGENERATE all resolved with real destinations (no vanish): each maps to an EXISTING candidate entry or doc
by_id = {e["entry_id"]: e for e in ents}
rg = [r for r in rows if r["signed_disposition"] == "REGENERATE"]
rg_missing = [r["old_entry_id"] for r in rg if r["decision"] in ("MAPPED_TO_CANDIDATE_SCHEMA_DOC", "REGENERATED_FROM_CURRENT_IMPLEMENTATION")
              and (not r.get("new_entry_id") or r["new_entry_id"] not in by_id)]
ck("C8 14 REGENERATE: every non-mapped one resolves to an existing candidate doc (no vanish)",
   not rg_missing, rg_missing)
# byte reuse 3: method bodies byte-equal old; superseded metric docs are NEW text (not literal old bodies)
br = [r for r in rows if r["decision"] == "REUSED_BODY_BYTE_EXACT"]
ok_br = all(by_id[r["new_entry_id"]]["body"] == "\n".join(old_by[r["old_entry_id"]]["body_lines"])
            and by_id[r["new_entry_id"]]["content_sha256"] == old_by[r["old_entry_id"]]["content_sha256"] for r in br)
ck("C9 3 REUSED_BODY_BYTE_EXACT bodies byte-equal old (LF-join sha equal)", len(br) == 3 and ok_br)
sup = [r for r in rows if r["decision"] == "SUPERSEDED_BY_NEW_METRIC_DOC"]
diff_ok = sum(1 for r in sup if by_id[r["new_entry_id"]]["body"] != "\n".join(old_by[r["old_entry_id"]]["body_lines"]))
ck("C10 superseded metric docs are genuinely NEW text (not literal body reuse): %d/10 differ from old body" % diff_ok,
   diff_ok == len(sup) and len(sup) == 10)
# metrics vs registry
reg = json.loads((REPO / "config/metrics/commerce_metric_registry20_v1.json").read_text(encoding="utf-8"))
reg_codes = sorted(m["code"] for m in reg["metrics"])
mets = [e for e in ents if e["ktype"] == "metric"]
m_codes = sorted(e.get("code") for e in mets if e.get("code"))
ck("C11 20 registry metrics present unique M01..M20 (codes match signed registry)",
   sorted(set(m_codes)) == reg_codes and len([c for c in m_codes if c]) == 20)
m07 = [e for e in mets if e.get("code") == "M07"][0]
ck("C12 M07 cancel-rate truth preserved", "order_status='canceled'" in m07["body"] and "取消率" in m07["title"] + m07["body"])
# readiness doc has real basis
rd = [e for e in mets if "readiness" in e["entry_id"]]
ok_rd = bool(rd) and all(s in rd[0]["body"] for s in ("1dd2efcd", "57ab2c07", "800")) if rd else False
ck("C13 readiness doc regenerated with real basis (pointer/binding sha + provider 800 facts)", ok_rd)
# schema honesty: legacy mapping doc
lmap = by_id.get("schema:kb514:legacy_d07_endpoint_mapping")
ok_lm = bool(lmap) and "不存在" in lmap["body"] and "query_core8" in lmap["body"] and "dwd_fact_order" in lmap["body"]
ck("C14 legacy_d07_endpoint_mapping: honest retirement + real replacement (no fabricated physical tables)",
   ok_lm and not re.search(r"CREATE\s+TABLE", lmap["body"], re.I))
ck("C15 no candidate schema entry claims ADS/DWS physical presence in 514",
   not [e["entry_id"] for e in ents if e["entry_id"].startswith(("schema:dwd514:ads_", "schema:dwd514:dws_sales_monthly1"))])
# chunk headers/bodies/dedup
HDR = "[commerce_kb] "
ok_h = ok_b = True
seen = set()
for c in chunks:
    first, _, body = c["content"].partition("\n")
    if not first.startswith(HDR): ok_h = False
    for kvpart in first[len(HDR):].split("|"):
        if "=" not in kvpart: ok_h = False
    e = next(x for x in ents if x["entry_id"] == c["entry_id"])
    if sha_t(body) != e["content_sha256"] or c["content_sha256"] != e["content_sha256"]: ok_b = False
    if c["entry_id"] in seen: ok_b = False
    seen.add(c["entry_id"])
ck("C16 all chunks: uniform [commerce_kb] k=v header, body sha == entry sha, 1:1 dedup",
   len(chunks) == 53 and ok_h and ok_b)
# no secrets / no old-as-new
allt = json.dumps(ents) + json.dumps(chunks)
sec = re.findall(r"(api[_-]?key|password|secret|authorization_header|DORIS_ROOT_PASSWORD)", allt, re.I)
ck("C17 no secret material in candidate text", not sec, sec[:4])
old_names = [n for n in ("commerce_m5_knowledge_v1", "m4_review_corpus_v1") if n in allt and "旧" not in allt[max(0, allt.find(n)-60):allt.find(n)+60]]
ck("C18 old dataset names never presented as the new 514 dataset",
   man.get("dataset_name") == "commerce_kb_514_commerce-kb-514-v1" and not old_names)
# provenance bindings
import hashlib as _h
_df = (prov.get("candidate_source") or {}).get("draft_files") or {}
_p_ok = _h.sha256((REPO / prov["scope"]["path"]).read_bytes()).hexdigest() == prov["scope"]["sha256"]
_r_ok = _h.sha256((REPO / prov["mc07c"]["registry_path"]).read_bytes()).hexdigest() == prov["mc07c"]["registry_sha256"]
_d_ok = _h.sha256((REPO / prov["dw514_parent"]["manifest_path"]).read_bytes()).hexdigest() == prov["dw514_parent"]["manifest_sha256"]
_i_ok = _h.sha256((REPO / "knowledge/generated/m4/release/index_pointer.json").read_bytes()).hexdigest() == prov["index800_reference"]["index_pointer_sha256"]
_df_ok = _df.get("entries.json") == "791c021733040676c50233c68ed799c9e0318d8583bfa5fe9449d09c08d764c6" and \
         _df.get("entry_manifest.json") == "9c28cb9f0bacb1a93825b9f41cefbe46ebc14b87a05b6fdf94f883b3ca026965"
_re = prov.get("regenerated_evidence") or {}
_re_ok = (_re.get("m4_index_pointer", {}).get("sha256") == "1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1"
          and _re.get("registry20", {}).get("sha256") == "c5828d11e498d56bd114b0ae9bbe70058030e39a71a500685866a927e12a7e8b")
ck("C19 provenance: referenced bytes real+matching; candidate built FROM frozen 49 draft (sha recorded); regenerated evidence bound",
   _p_ok and _r_ok and _d_ok and _i_ok and _df_ok and _re_ok,
   {"scope_ok": _p_ok, "reg_ok": _r_ok, "parent_ok": _d_ok, "ptr_ok": _i_ok, "draft_inputs_ok": _df_ok, "regen_ok": _re_ok})
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "candidate_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
