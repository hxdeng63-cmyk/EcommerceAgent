# -*- coding: utf-8 -*-
"""M6-PLAN-review-1 static audit (READ-ONLY; no SQL/HTTP/credentials/model): verifies the revision2 plan's claims against
real files/symbols/signed artifacts. Writes only under the reviewer's C directory."""
import datetime, hashlib, json, pathlib, re
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\\Administrator\\.codex\\visualizations\\2026\\12\\02\\01a234d9-68b8-72f3-9b26-3458367cb12e\\m6_plan_pro_review_r2"); OUT = C / "out"; OUT.mkdir(exist_ok=True)
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
read = lambda rel: (REPO / rel).read_text(encoding="utf-8", errors="replace")
jload = lambda rel: json.loads(read(rel))
R = {"record_type": "m6_plan_review_static_audit", "review_id": "M6-PLAN-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 3,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "sections": {}}
def sec(name, obj): R["sections"][name] = obj
def find_keys(obj, names, path="$"):
    """recursively collect (path, value) for keys in names"""
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in names: hits.append((f"{path}.{k}", v))
            hits += find_keys(v, names, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:500]): hits += find_keys(v, names, f"{path}[{i}]")
    return hits
# ---- 1. freeze ----
man = jload("docs/implementation/runtime/M6_PLAN_revision2_stopped_manifest.json"); scope = jload("docs/implementation/runtime/M6_PLAN_revision2_scope.json")
ev = jload("docs/implementation/M6-PLAN/revision2/evidence_manifest.json"); inv = jload("docs/implementation/M6-PLAN/revision2/inventory.json"); pb = jload("docs/implementation/M6-PLAN/revision2/proposed_batches.json")
chk = lambda m: {"count": len(m), "matched": sum(1 for k, v in m.items() if (REPO / k).exists() and sha(REPO / k) == v), "drifted": [k for k, v in m.items() if not ((REPO / k).exists() and sha(REPO / k) == v)]}
sec("freeze", {"manifest_files": chk(man["files"]), "immutable_inputs_manifest": chk(man["immutable_inputs"]), "immutable_inputs_scope": chk(scope["immutable_inputs"]),
    "scope_equals_manifest_immutables": scope["immutable_inputs"] == man["immutable_inputs"], "manifest_header": {k: man[k] for k in ("stage", "producer_session", "producer_actual_closed_turn", "scope_sha256", "report_sha256", "planning_only", "implemented")},
    "evidence_manifest_entries": {s: {"count": len(ev[s]), "matched_sha_and_bytes": sum(1 for e in ev[s] if (REPO / e["path"]).exists() and sha(REPO / e["path"]) == e["sha256"] and (REPO / e["path"]).stat().st_size == e["bytes"])} for s in ("scope", "original_plan_inputs", "source_facts_read", "outputs")},
    "identity_file_sha": sha(C / "reviewer_identity_turn3.json"), "inventory_md_sha_matches_manifest": sha(REPO / "docs/implementation/M6-PLAN/revision2/inventory.md") == man["files"]["docs/implementation/M6-PLAN/revision2/inventory.md"]})
# ---- 2. f92 policy + adoption + real columns ----
src = read("ops/doris/prepare_readonly_514.py"); lines = src.splitlines()
const = {}
for l in lines[:60]:
    m = re.match(r'^(CAND_DB|M19_DB|M19_TABLE|LEGACY_DB)\s*=\s*(.+)$', l.strip())
    if m: const[m.group(1)] = m.group(2)
CAND = const.get("CAND_DB", "").strip('"'); LEGACY = const.get("LEGACY_DB", "").strip('"'); M19T = const.get("M19_TABLE", "").strip('"')
M19 = CAND + "_m19v1" if "_m19v1" in const.get("M19_DB", "") else const.get("M19_DB", "").strip('"')
def expand(block):
    block = block.replace("CAND_DB", f'"{CAND}"').replace("M19_DB", f'"{M19}"').replace("LEGACY_DB", f'"{LEGACY}"').replace("M19_TABLE", f'"{M19T}"')
    return sorted(set(re.findall(r'\(\s*"([A-Za-z0-9_]+)"\s*,\s*"([A-Za-z0-9_]+)"\s*\)', block)))
num_block = src[src.find("NUMERIC20_OBJECTS = ("):src.find("REVIEW_PROVIDER_OBJECTS = (")]
rev_block = src[src.find("REVIEW_PROVIDER_OBJECTS = ("):src.find("SELECT_OBJECTS = ")]
objs_in_src = sorted(set(expand(num_block)) | set(expand(rev_block)))
plan_objs = sorted((o["db"], o["obj"]) for o in inv["N1_data_access_recalibrated"]["f92_select_objects_exact"])
ad = jload("docs/implementation/runtime/APP514_RO_root_adoption.json")
adm = {p: v for p, v in find_keys(ad, {"final_select_object_count", "plan_sha256", "G4_closed", "select_object_count"})}
sec("f92_policy", {"select_objects_def_line": next((i + 1 for i, l in enumerate(lines) if l.startswith("SELECT_OBJECTS = ")), None), "objects_in_source": [f"{d}.{o}" for d, o in objs_in_src], "count_in_source": len(objs_in_src),
    "equals_plan_10": objs_in_src == plan_objs, "f92_sha_in_source": "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33" in src or any("f92a5562" in str(v) for _, v in find_keys(ad, {"plan_sha256"})),
    "check_grant_shape_present": "check_grant_shape" in src, "tableprivs_exact_check_lines": [f"L{i+1}: {l.strip()[:140]}" for i, l in enumerate(lines) if "TablePrivs" in l][:6],
    "adoption_keys": {p: v for p, v in adm.items() if not isinstance(v, (dict, list))}, "no_grant_executed_in_source_note": "本批不执行 GRANT" in json.dumps(inv, ensure_ascii=False)})
snap = jload("Temp/kb514_author/KB514A/schema_514_snapshot.json")
def cols_of(table):
    hits = find_keys(snap, {table}, "$")
    for p, v in hits:
        if isinstance(v, dict) and "columns" in v and isinstance(v["columns"], list): return [c if isinstance(c, str) else (c.get("Field") or c.get("name") or c.get("column")) for c in v["columns"]], p
        if isinstance(v, list) and v and isinstance(v[0], dict): return [c.get("Field") or c.get("name") or c.get("column") for c in v], p
        if isinstance(v, list) and v and isinstance(v[0], str): return v, p
    return None, None
need = {"dwd_fact_order": {"must": ["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date", "item_amount_sum", "freight_amount_sum", "payment_amount_sum", "rep_review_score", "late_flag", "delivery_duration_days", "m13_excluded_reason"], "must_not": ["customer_unique_id", "seller_id", "product_id"]},
        "dim_customer": {"must": ["customer_id", "customer_unique_id", "customer_state"], "must_not": []}, "dwd_fact_order_item": {"must": ["order_id", "product_id", "seller_id", "price", "freight_value"], "must_not": []},
        "bridge_order_category": {"must": ["order_id", "category", "translated_flag", "item_amount"], "must_not": []}, "dwd_fact_payment": {"must": ["order_id", "payment_type", "payment_value"], "must_not": []},
        "dwd_fact_review": {"must": ["order_id", "review_score", "review_comment_message"], "must_not": []}}
cols = {}; colres = {}
for t, spec_ in need.items():
    c, p = cols_of(t); cols[t] = {"path": p, "columns": c}
    colres[t] = {"found": c is not None, "must_present": all(m in (c or []) for m in spec_["must"]), "must_absent_ok": all(m not in (c or []) for m in spec_["must_not"]), "missing": [m for m in spec_["must"] if m not in (c or [])]}
deco = {t: (cols_of(t)[0] is not None) for t in ("dim_category", "dim_seller", "bridge_order_seller", "dim_product")}
sec("real_columns", {"per_table": colres, "columns": {t: v["columns"] for t, v in cols.items()}, "decoration_tables_in_snapshot": deco,
    "decoration_not_in_f92": all(f"commerce_dw_cand_g514423729791.{t}" not in [f"{d}.{o}" for d, o in objs_in_src] for t in ("dim_category", "dim_seller", "bridge_order_seller")),
    "all_plan_column_claims_hold": all(r["found"] and r["must_present"] and r["must_absent_ok"] for r in colres.values())})
# ---- 3. review pipeline symbols ----
def grep(rel, pats): s = read(rel).splitlines(); return {p: [f"L{i+1}" for i, l in enumerate(s) if re.search(p, l)][:6] for p in pats}
sec("review_pipeline_symbols", {
    "02_reviews": grep("scripts/data_collection/02_reviews.py", [r"^def normalize_text", r"^def mask_pii_row", r"review_key：源文件 hash 前缀", r"不预设全局唯一", r"重复ID/完全重复/冲突仅计数与标记"]),
    "m4_corpus_common": grep("scripts/data_collection/m4_corpus_common.py", [r"^SAN_COMBINE_SPEC", r"^SANITIZED_VERSION", r"^REVIEW_KEY_RE", r"^def load_ds02_rules", r"importlib\.util\.spec_from_file_location", r"^def combine_sanitized"]),
    "m4_corpus_load": {**grep("scripts/data_collection/m4_corpus_load.py", [r"m4_review_sanitized_text", r"m4_review_index_map", r"sanitized_version", r"index_version", r"DELETE FROM `?\{APP_DB\}`?\.`?\{TABLE_TEXT\}`? WHERE review_key IS NOT NULL", r"INSERT INTO `\{APP_DB\}`\.`\{TABLE_MAP\}`", r"index_map 不动"]),
                       "note": "writes ONLY m4_review_sanitized_text (full-replace DELETE+INSERT at L167/L254); never INSERTs m4_review_index_map (index_map written by m4_build_index._load_index_map)"},
    "m4_build_index": grep("scripts/indexing/m4_build_index.py", [r"def _freeze", r"def _ensure_dataset", r"def _load_index_map", r"DELETE FROM `commerce_dw`\.`m4_review_index_map` WHERE review_key IS NOT NULL", r"INSERT INTO `commerce_dw`\.`m4_review_index_map`", r"DATASET_NAME"]),
    "m4_release": grep("services/m4_release.py", [r"def pointer_write", r"def gate_write", r"def journal_write", r"def assert_index_readable", r"def pointer_for", r"indexes/", r"corpus_version"]),
    "review_evidence_514": grep("services/review_evidence_514.py", [r"def _pin_release", r"assert_index_readable", r"index_data_version", r"corpus_version", r"def load_verified_corpus_514"]),
    "commerce_knowledge_v2": grep("services/commerce_knowledge_v2.py", [r"^M4_INDEX_POINTER", r"def load_authority", r"^PIN_INDEX_KEYS", r"corpus_version", r"index_reference"]),
    "knowledge_bundle_selector": grep("services/knowledge_bundle_selector.py", [r"verify_pin_strong", r"PIN_INDEX_KEYS", r"corpus_version", r"index_reference"]),
    "commerce_metric_entry": grep("services/commerce_metric_entry.py", [r"def readonly_factory", r"final", r"f92"])})
# ---- 4. existence of cited existing vs new files ----
exist = ["services/commerce_runtime_readonly.py", "services/unified_metric_fact_guard.py", "services/unified_fact_guard.py", "services/sql/m4_stats_cohort.sql", "scripts/knowledge/kb514_finalize_candidate.py",
         "scripts/data_collection/m4_corpus_sample.py", "scripts/data_collection/m4_corpus_load.py", "services/commerce_knowledge_release_v2.py", "scripts/knowledge/kb514_publish.py", "services/unified_commerce_adapter.py", "services/unified_runtime.py",
         "agent/unified/conversation.py", "agent/unified/specialists.py", "api/unified_router.py", "services/commerce_bundle_runtime.py", "tests/test_metric_entry_assembly.py", "tests/test_bundle_entry_isolation.py",
         "tests/test_review_evidence_514.py", "tests/test_commerce_knowledge_v2.py", "tests/test_knowledge_bundle_selector.py"]
new = ["services/analysis_surface.py", "services/sql/analysis_rfm.sql", "services/sql/analysis_customer_cohort.sql", "services/sql/analysis_abc_product.sql", "services/sql/analysis_abc_category.sql", "services/sql/analysis_abc_seller.sql",
       "services/sql/analysis_logistics_compare.sql", "services/sql/analysis_anomaly_scan.sql", "services/sql/analysis_sales_decomp.sql", "tests/test_analysis_surface.py", "tests/test_customer_analysis_tools.py", "tests/test_ops_analysis_tools.py",
       "ops/doris/prepare_analytics_514.py", "services/commerce_runtime_analytics.py", "tests/test_analytics_514_plan.py", "tests/test_commerce_runtime_analytics.py", "tests/test_m4_multi_version_release.py", "docs/implementation/M6-KB"]
sec("file_existence", {"existing_cited_all_exist": {p: (REPO / p).exists() for p in exist}, "proposed_new_all_absent": {p: (REPO / p).exists() for p in new},
    "all_existing_ok": all((REPO / p).exists() for p in exist), "all_new_absent_ok": not any((REPO / p).exists() for p in new)})
# ---- 5. signed counts (observed, not recomputed) ----
cm = jload("knowledge/generated/m4/release/manifests/corpus__9b660bc6.json")
pop = {p: v for p, v in find_keys(cm, {"population", "doris_candidate_rows", "ds02_rows", "pool_eligible", "empty_text", "exclusions"}) if not isinstance(v, (dict,)) or p.endswith("population") or p.endswith("exclusions")}
mc = read("docs/implementation/MC-01/revision3/metric_contracts_v2.json")
m20_ctx = {}
for n in ("42697", "40968", "42687", "99224", "56537"):
    m = re.search(r".{0,160}" + n + r".{0,80}", mc.replace("\n", " ")); m20_ctx[n] = m.group(0)[-220:] if m else None
sec("signed_counts", {"corpus_population": {p: v for p, v in pop.items() if not isinstance(v, dict)}, "corpus_population_nested": {p: v for p, v in pop.items() if isinstance(v, dict)},
    "counts_present_in_corpus_manifest": {n: (n in json.dumps(cm)) for n in ("99224", "56537", "42687", "42697")}, "metric_contracts_v2_context": m20_ctx,
    "M20_section_found": "M20" in mc, "m19_eligibility_words": ("M19" in mc)})
# ---- 6. cohort_v3 is order-group ----
cfg = jload("config/metrics/commerce_metrics_m4_v1.json"); cr = {p: v for p, v in find_keys(cfg, {"eligible_base_m13", "cohort_rules"})}
sql = read("services/sql/m4_stats_cohort.sql")
sec("cohort_v3", {"cohort_rules": {p: (v if not isinstance(v, dict) else "{…}") for p, v in cr.items()}, "m4_stats_cohort_sql_mentions": {"rep_review_score": "rep_review_score" in sql, "customer_unique_id": "customer_unique_id" in sql, "customer": "customer" in sql.lower(), "m13_eligible": "m13_eligible" in sql, "delivered": "delivered" in sql}, "sql_lines": len(sql.splitlines())})
# ---- 7. batch mapping consistency + claims ----
own = inv["N4_attribution_and_contracts"]["all_required_have_owner"]; ids = [b["id"] for b in pb["batches"]]
titles = {b["id"]: b["title"] for b in pb["batches"]}
sec("plan_consistency", {"batch_ids": ids, "batch_titles": titles, "N4_owner_map": own,
    "owner_map_vs_batches": {"six_types_kb_N4": own.get("six_types_kb"), "six_types_kb_actual": "M6-B4", "integration_N4": own.get("integration"), "integration_actual": "M6-B5",
                             "review_corpus_expansion_N4": own.get("review_corpus_expansion"), "review_corpus_expansion_actual": "M6-B3", "N4_stale_for_six_types_and_integration": ("B3" in own.get("six_types_kb", "")) and ("B4" in own.get("integration", ""))},
    "inventory_md_mapping_line": next((l for l in read("docs/implementation/M6-PLAN/revision2/inventory.md").splitlines() if "全部必做有归属" in l), None),
    "forbidden_claims": {"inventory_json_has_105": "105" in json.dumps(inv), "md_has_105": "105" in read("docs/implementation/M6-PLAN/revision2/inventory.md"), "claims_activated_20": bool(re.search(r"(激活|activated)\s*[:=]?\s*20/20|20/20\s*(激活|activated)", json.dumps(inv) + read("docs/implementation/M6-PLAN/revision2/inventory.md") + json.dumps(pb, ensure_ascii=False)))},
    "state": pb["state"], "explicit_not_added": pb["explicitly_not_added"], "prerequisites": pb["prerequisites_all_batches"], "regression_policy": pb["regression_policy"],
    "mc07e_not_signed_explicit": any("不视为已通过" in p for p in pb["prerequisites_all_batches"]), "no_self_activation_explicit": any("不自行激活" in p for p in pb["prerequisites_all_batches"]),
    "gap_declared_in_inventory": inv["gaps_declared_not_implemented"], "b3_gap_declared": next((b.get("gap_declared") for b in pb["batches"] if b["id"] == "M6-B3"), None),
    "review_key_rule_text_02_L9_L10": read("scripts/data_collection/02_reviews.py").splitlines()[8:10]})
cl_src = read("scripts/data_collection/m4_corpus_load.py"); bi_src = read("scripts/indexing/m4_build_index.py"); rel_src = read("services/m4_release.py")
sec("coupling_inventory_completeness", {
    "plan_lists_3_sites": [c["site"] + " :: " + c["lines"][:90] for c in inv["N2_review_corpus_migration"]["global_pointer_coupling_exact"]],
    "actual_full_replace_sites": {"m4_build_index._load_index_map DELETE m4_review_index_map": bool(re.search(r"DELETE FROM `commerce_dw`\.`m4_review_index_map` WHERE review_key IS NOT NULL", bi_src)),
                                  "m4_corpus_load DELETE m4_review_sanitized_text (count)": len(re.findall(r"DELETE FROM `\{APP_DB\}`\.`\{TABLE_TEXT\}` WHERE review_key IS NOT NULL", cl_src)),
                                  "m4_corpus_load INSERT INTO m4_review_index_map (count)": len(re.findall(r"INSERT INTO `\{APP_DB\}`\.`\{TABLE_MAP\}`", cl_src))},
    "fourth_site_missed_by_plan": "m4_corpus_load.py L167/L254 full-replace DELETE of m4_review_sanitized_text: a naive new-version load would wipe the legacy 800 text rows; file IS in B3 sources_to_evolve ('写版本化表') but absent from the plan's 3-site coupling list",
    "pipeline_misattribution": "inventory N2.real_pipeline.metadata_load attributes the m4_review_index_map write to m4_corpus_load.py; the actual writer is m4_build_index._load_index_map (L319+); m4_corpus_load explicitly leaves index_map untouched",
    "review_key_dedup_vacuity": {"review_key_rule": "rk_<16hex source-file hash>_<6-digit logical seq> (02 L9; REVIEW_KEY_RE L41) => unique per source row by construction",
                                "implication": "the plan's 'dedup by review_key' cannot drop anything; true duplicates (same review_id / exact duplicate rows) are only counted+flagged by DS02 (L10) and would enter the index unless B3 defines a review_id/content dedup policy with explicit counts",
                                "plan_text_admits_builder_must_define": "重复 key 的处置须在 builder 明确并计数" in json.dumps(inv, ensure_ascii=False)},
    "existing_version_addressed_primitive": {"m4_release.verify_archived_manifest": bool(re.search(r"def verify_archived_manifest", rel_src)), "archive_filename_rule": "{kind}__{corpus_version[:8]}.json (L101)", "usable_for_per_version_direct_proof": True}})
R["all_pass"] = (R["sections"]["freeze"]["manifest_files"]["matched"] == 5 and R["sections"]["freeze"]["immutable_inputs_manifest"]["matched"] == 23 and R["sections"]["freeze"]["immutable_inputs_scope"]["matched"] == 23
    and R["sections"]["freeze"]["scope_equals_manifest_immutables"] and all(v["matched_sha_and_bytes"] == v["count"] for v in R["sections"]["freeze"]["evidence_manifest_entries"].values())
    and R["sections"]["f92_policy"]["equals_plan_10"] and R["sections"]["f92_policy"]["count_in_source"] == 10 and R["sections"]["f92_policy"]["check_grant_shape_present"]
    and R["sections"]["real_columns"]["all_plan_column_claims_hold"] and R["sections"]["real_columns"]["decoration_not_in_f92"] and R["sections"]["file_existence"]["all_existing_ok"] and R["sections"]["file_existence"]["all_new_absent_ok"])
(OUT / "static_audit.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print("ALL_PASS=", R["all_pass"])
for k in ("f92_policy", "review_pipeline_symbols", "cohort_v3", "plan_consistency", "coupling_inventory_completeness"):
    print(f"=== {k} ==="); print(json.dumps(R["sections"][k], ensure_ascii=False, indent=1, default=str)[:5000])
