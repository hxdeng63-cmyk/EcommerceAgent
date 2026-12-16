# -*- coding: utf-8 -*-
"""KB514 inventory generator (script 1/2): stdlib only, E repo READ-ONLY, writes only beside this file.
Joins the hand-authored per-entry decisions (entry_decisions.json; fixed per entry_id, never by ktype) with facts
computed from actual file bytes -> compatibility_matrix.json + current_snapshot.json. No DB/HTTP/git/embedding."""
import hashlib, json, pathlib, re
R = pathlib.Path(r"E:\python\code\MultiAgent"); O = pathlib.Path(__file__).resolve().parent
rd = lambda p: json.loads((R / p).read_text(encoding="utf-8-sig"))
sha = lambda p: hashlib.sha256((R / p).read_bytes()).hexdigest()
sha_t = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
ev = lambda p, loc=None: {"path": p, "sha256": sha(p), **({"locator": loc} if loc else {})}
dump = lambda name, obj: (O / name).write_bytes(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
dif = lambda a, b: sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
KB = "knowledge/generated/commerce_m5/"; M4 = "knowledge/generated/m4/release/"; RT = "docs/implementation/runtime/"
P = dict(MAN=KB + "kb_manifest.json", CUR=KB + "release/current.json", GATE=KB + "release/gate.json", JR=KB + "release/journal.jsonl",
         STG=KB + "staging/entries_staged.json", PRE=KB + "release/pre_publish_datasets.json", POST=KB + "release/post_publish_datasets.json",
         IDXP=M4 + "index_pointer.json", IDXM=M4 + "manifests/index__b80e9cc0.json", BIND=M4 + "binding/index__b80e9cc0.binding.json", CORP=M4 + "corpus_pointer.json",
         PM="docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json", SIDE="docs/implementation/DV-02/revision2/ddl_sidecar/ddl_plan_514423729791.json",
         RECON="docs/implementation/DV-02/revision2/reconciliation.json", PROBE="Temp/mc_author/MC-07A/revision3/cand_views_probe.json",
         RJ="docs/implementation/DV-04/rehearsal/state/release_journal.json", DVA=RT + "DV-04_root_adoption.json", DEV=RT + "DEV_V1_RELEASE_SCOPE_20261214.json",
         MC07A=RT + "MC-07A_limited_root_adoption.json", SCOPE=RT + "MC-07B2_scope_and_ownership.json", IFMAP="docs/implementation/MC-07A/revision3/actual_interface_map.json",
         REB="etl/dwd_rep_d04/dv04_binding.py", REL="etl/dwd_rep_d04/release_ext.py", RD="services/commerce_knowledge.py", RL="services/commerce_knowledge_release.py",
         BB="scripts/knowledge/m5_build_entries.py", BC="scripts/knowledge/m5_publish_kb.py", D06A="docs/implementation/D06/active_data_version.json", D06G="docs/implementation/D06/release_gate.json",
         LED=RT + "u1_status.json", PROT=RT + "U1_pre_dispatch_snapshot/manifest.json", U3=RT + "u3_status.json", G1="ops/dsh/u1_gate.py", G3="ops/dsh/u3_gate.py",
         V2T="services/sql/m4_review_evidence_v2.sql", D07T="services/sql/d07_category_monthly.sql", M5REL=RT + "M5-01_root_gate_release.json", M5REV="docs/implementation/reviews/M5-01_review.json")
man, cur, gate, entries = rd(P["MAN"]), rd(P["CUR"]), rd(P["GATE"]), rd(P["MAN"])["entries"]
probe, recon, rj, decisions = rd(P["PROBE"]), rd(P["RECON"]), rd(P["RJ"]), json.loads((O / "entry_decisions.json").read_text(encoding="utf-8"))
cand = probe["commerce_dw_cand_g514423729791"]; CAND = set(cand["views"]) | set(cand["tables"]); M = recon["metrics"]
B1BC, DV514 = cur["data_version"], "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
led, prot, u3, dva = rd(P["LED"]), rd(P["PROT"]), rd(P["U3"]), rd(P["DVA"])
PROT645 = {r["path"]: r["sha256"].lower() for r in prot["files"]}
MANAGED = {s for a in [u3["source_evolution_authorization"]] + u3.get("source_evolution_authorizations", []) for s in a["scope"]}
def guard(path):  # integrity basis of an existing repo file, from the three lists actually read
    cls = []
    if path in PROT645: cls.append("PROTECTED645" + ("" if PROT645[path] == sha(path) else ":BYTE_DIFFERS"))
    if path in led["current_source_bindings"]: cls.append("LEGACY_BINDING")
    if path in MANAGED: cls.append("U3_MANAGED")
    return cls or ["UNBOUND_IN_3_LISTS"]
WHERE = {"V": ("view", "commerce_dw(main)"), "C": ("view", "commerce_dw_cand_g514423729791"), "T": ("table", "commerce_dw_cand_g514423729791"),
         "M": ("table", "commerce_dw(main)"), "F": ("file", "repo")}
def parse(code):
    kind, name, *rest = code.split(":"); return {"name": name, "kind": WHERE[kind][0], "location": WHERE[kind][1],
        "exists_in_candidate_db": kind in ("C", "T") or name in CAND, "dv04_switch_class": rest[0] if rest else None}
IDXM, BINDD = rd(P["IDXM"]), rd(P["BIND"])
IDX = {"status": "PINNED_RELEASED_INDEX_NOT_DV_BOUND", "index_version": IDXM["index_version"], "identity_d6": IDXM["identity"]["d6"],
       "expected_doc_count": IDXM["identity"]["expected_doc_count"], "ragflow_dataset_id": BINDD["ragflow_dataset_id"], "doc_count": BINDD["doc_count"], "chunk_count": BINDD["chunk_count"]}
# ---- numbers embedded in KB text, recomputed from the signed reconciliation rows (file only; no SQL) ----
dws, dv, m11 = M["M01_M02_M10_dws_sales_monthly"], M["M16_delivered_valid"]["cand_rows"][0], M["M11_d07_monthly_category"]
NUM = {"sum_orders_dws": {"cand": sum(int(r[2]) for r in dws["cand_rows"]), "active": sum(int(r[2]) for r in dws["active_rows"])},
       "sum_base_orders_logistics": sum(int(r[2]) for r in M["M13_dws_logistics_monthly"]["cand_rows"]),
       "delivered_valid_eligible": int(dv[0]), "m13_eligible": int(dv[5]), "late": int(dv[6]), "m11_rows": m11["rows_cand"],
       "untranslated_categories_flag0": sorted({r[1] for r in m11["cand_rows"] if int(r[2]) == 0}), "dwd_counts": recon["dwd_counts"], "all_equal": recon["all_equal"]}
EQC = {"E_DWS23": "M01_M02_M10_dws_sales_monthly", "E_LOG23": "M13_dws_logistics_monthly", "E_M04": "M04_avg_order_value_recomputed", "E_M11M": "M11_d07_monthly_category",
       "E_M11R": "M11_category_ranking", "E_M16G": "M16_global", "E_M16M": "M16_by_month", "E_M16DV": "M16_delivered_valid", "E_M13S": "M13_split", "E_M15G": "M15_global"}
REP = {"none": "无（口径不涉代表评分）",
       "diag": "113=代表评分(D04)<raw MAX 的订单数（active/候选均 113，逐单差异 0）；bad(D04)=14,494 两侧一致，raw MAX 口径 bad_max=14,437 属禁用诊断口径→对本条口径值无影响",
       "v2max": "直接相关：候选暴露 rep_review_score_max（raw MAX 诊断列，逐单 vs 旧 active DWD 差异 0）；113 单 rep<MAX 即该已批口径缺陷的体现，切换后仅经视图别名 rep_review_score_dwd_max 作诊断"}
DEFS = {"REUSE_EXACT": "正文在 514 下仍为真且有已批等价证据，可按原 content_sha256 字节复用（须满足 conditions）",
        "REGENERATE": "正文含失真/缺陷/未核验事实，必须从 514 实际源重建后再发布", "LEGACY_ONLY": "仅对旧 b1bc/已钉索引版成立，只能作显式遗留标注引用，不得作为 514 事实",
        "BLOCKED": "缺对象/接口/批准，现无法处置"}
# ---- DV-04 rehearsal journal: planned view definitions + derived (relabelled) KB bytes. Rehearsal only, rolled back. ----
norm = lambda s: s.replace("\r\n", "\n")
def cols(s):  # output column list = first parenthesised group of "CREATE VIEW [`db`.]`v` (...)"
    m = re.search(r"CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+(?:`[^`]+`\s*\.\s*)?`[^`]+`\s*\(([^)]*)\)", s, re.I | re.S)
    assert m, "no view column list: " + s[:80]
    return re.findall(r"`(\w+)`", m.group(1))
REGDEF = {e["view"]: e["definition_sha256"] for f in ("knowledge/generated/d07/d07_schema_registry.json", "knowledge/generated/m4/v2/m4_schema_registry_v2.json") for e in rd(f)["entries"]}
view_plan = {}
for v, p in rj["plan"].items():
    bk = rj["backup"]["views"][v]; bp = pathlib.Path(bk["path"]); bp = bp if bp.is_absolute() else R / bk["path"]  # old bytes = epoch backup
    assert sha(bp) == bk["sha256"], "backup view bytes drifted: " + v; old = bp.read_bytes().decode("utf-8")
    o, n = sha_t(norm(old)), sha_t(norm(p["definition"]))
    # o = live SHOW CREATE VIEW echo (LF) before switch; registry sha is the same form for 8 views. ads_v_sales_overview is the
    # exception: its registry sha b51c9a51… is the executed-DDL text form (856B, no self-aliases), not the echo (931B) -> not comparable raw.
    view_plan[v] = {"class": p["class"], "live_old_echo_sha256": o, "registry_sha_equals_live_echo_sha": (REGDEF.get(v) == o) if v in REGDEF else None,
                    "new_definition_sha256_plan": n, "plan_sha256_in_journal": p["sha256"], "definition_changes": n != o,
                    "output_columns_unchanged": cols(old) == cols(p["definition"]), "columns": cols(p["definition"]),
                    **{"note": "注册表 SHA 为 D06 执行 DDL 文本形态(856B，无自别名)；SHOW CREATE 回显含 AS 自别名(931B)，须 _def_body 归一后判等" if REGDEF.get(v) != o else {}}}
dp = rj["derived_plan"]; dman, dcur = json.loads(dp[KB + "kb_manifest.json"]["content"]), json.loads(dp[KB + "release/current.json"]["content"])
dreg = json.loads(dp["knowledge/generated/d07/d07_schema_registry.json"]["content"]); reg = rd("knowledge/generated/d07/d07_schema_registry.json")
sbp = {v["path"]: k for k, v in man["source_bindings"].items()}
relabel = {"evidence": ev(P["RJ"], "derived_plan/m4_kb_binding/verify/plan; state=%s epoch=%s mode=%s（演练命名空间，已回退，非生产）" % (rj["state"], rj["epoch"], rj["mode"])),
    "manifest_top_level_fields_changed": dif(man, dman), "per_entry_fields_changed": sorted({k for a, b in zip(entries, dman["entries"]) for k in a if a[k] != b.get(k)}),
    "all_body_lines_identical": all(a["body_lines"] == b["body_lines"] for a, b in zip(entries, dman["entries"])),
    "all_content_sha256_identical": all(a["content_sha256"] == b["content_sha256"] for a, b in zip(entries, dman["entries"])),
    "entry_source_sha256_vs_rebound_source_bindings": {"consistent": sum(1 for e in dman["entries"] if e["source_path"] not in sbp or e["source_sha256"] == dman["source_bindings"][sbp[e["source_path"]]]["sha256"]),
                                                        "stale": sum(1 for e in dman["entries"] if e["source_path"] in sbp and e["source_sha256"] != dman["source_bindings"][sbp[e["source_path"]]]["sha256"])},
    "current_fields_changed": dif(cur, dcur), "derived_current": {"release_seq": dcur["release_seq"], "data_version": dcur["data_version"], "kb_version": dcur["kb_version"]},
    "derived_dataset_id_same_as_live": dcur["dataset_id"] == cur["dataset_id"], "derived_bindings_same_as_live": dcur["bindings"] == cur["bindings"],
    "content_binding_sha256_unchanged": rj["m4_kb_binding"]["kb_content_binding_sha256"] == cur["content_binding_sha256"],
    "registry_fields_changed": dif(reg, dreg), "registry_definition_sha256_unchanged": [e["definition_sha256"] for e in reg["entries"]] == [e["definition_sha256"] for e in dreg["entries"]],
    "rehearsal_verify": {"metrics_all_equal": rj["verify"]["metrics"]["all_equal"], "metrics": {k: v for k, v in rj["verify"]["metrics"].items() if isinstance(v, dict)},
                         "bindings_ok": rj["verify"]["bindings"]["ok"], "bindings_checks": rj["verify"]["bindings"]["checks"]}}
# ---------- per-entry matrix: decisions x computed facts ----------
by_id = {e["entry_id"]: e for e in entries}; rows = []
for n, d in enumerate(decisions, 1):
    e, b = by_id[d["entry_id"]], cur["bindings"][d["entry_id"]]; objs = [parse(c) for c in d["objects"]]
    for o in objs:
        if o["name"] in view_plan: o["dv04_plan"] = view_plan[o["name"]]
    rows.append({"n": n, "entry_id": d["entry_id"], "ktype": e["ktype"], "title": e["title"], "logical_source_id": e["logical_source_id"],
        "evidence_refs": ["PROBE", "PM"] + (["RECON"] if d["equivalence"] else []) + (["REL", "RJ"] if any("dv04_plan" in o for o in objs) else [])
                        + (["IDXM", "BIND", "IDXP"] if d["index_bound"] else []) + (["V2T"] if any(o["name"] == "m4_v_review_evidence_v2" for o in objs) else []),
        "evidence_note": "evidence_refs → 本文件 evidence 注册表（path+sha256）；source_path/source_sha256_now 即条目源文件的证据路径与 SHA",
        "current_doc": {"doc_id": b["doc_id"], "doc_name": b["doc_name"], "chunk_id": b["chunk_id"], "content_sha256": b["content_sha256"]},
        "content_sha256": e["content_sha256"], "content_sha_recomputed_ok": sha_t("\n".join(e["body_lines"])) == e["content_sha256"],
        "binding_content_sha_match": b["content_sha256"] == e["content_sha256"] and b["ktype"] == e["ktype"],
        "source_path": e["source_path"], "source_sha256_declared": e["source_sha256"], "source_sha256_now": sha(e["source_path"]),
        "source_unchanged_since_build": e["source_sha256"] == sha(e["source_path"]),
        "old_binding": {"kb_version": cur["kb_version"], "release_seq": cur["release_seq"], "dataset_id": cur["dataset_id"], "data_version": B1BC, "versions": e["versions"]},
        "dependencies": objs, "target_514": {"objects": objs, "stat_equivalence": [{"block": i, "check": EQC[i], "equal": recon["equal_by_metric"][EQC[i]]} for i in d["equivalence"]],
            "retrieval_index": IDX if d["index_bound"] else {"status": "NOT_INDEX_BOUND"}, "rep113_impact": REP[d["rep113"]]},
        "embedded_time_or_version_bound_facts": d["embedded_facts"], "defects": d["defects"], "disposition": d["disposition"],
        "reason_codes": d["reason_codes"], "reason": d["reason"], "conditions": d["conditions"]})
summ = {k: sum(1 for r in rows if r["disposition"] == k) for k in DEFS}
bykt = {k: {d: sum(1 for r in rows if r["ktype"] == k and r["disposition"] == d) for d in DEFS} for k in ("schema", "metric", "method")}
pm, side, scope = rd(P["PM"]), rd(P["SIDE"]), rd(P["SCOPE"])
witness = {k: {"witness": v.lower(), "actual": sha(k) if (R / k).is_file() else "MISSING"} for k, v in scope["immutable_source_witnesses"].items()}
DV04_FILES = ["knowledge/generated/" + f for f in ("m4/m4_schema_registry.json", "d07/d07_schema_registry.json", "d07/d07_metrics_registry.json", "m4/m4_metrics_registry.json",
    "m4/v2/m4_schema_registry_v2.json", "m4/v2/m4_metrics_registry_v2.json", "m4/release/manifests/corpus__8c3f3c83.json", "m4/release/manifests/index__132d8670.json",
    "m4/release/binding/index__132d8670.binding.json")] + [M4 + f for f in ("corpus_pointer.json", "index_pointer.json", "corpus_gate.json", "index_gate.json", "corpus_journal.json", "index_journal.json")] \
    + [KB + "kb_manifest.json", KB + "release/current.json", KB + "release/gate.json"]
assert sorted(DV04_FILES) == sorted(dp), "DV-04 derived file set differs from journal.derived_plan"
target = {"db": pm["db"], "data_version": pm["data_version"], "parent_manifest": ev(P["PM"]),
    "parent_manifest_sha_matches_root_adoption": sha(P["PM"]) == "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2", "ddl_sidecar": ev(P["SIDE"]),
    "candidate_objects": {"count": cand["count"], "views": cand["views"], "tables": cand["tables"]}, "candidate_view_probe": ev(P["PROBE"]),
    "dv04": {"root_adoption": ev(P["DVA"]), "candidate_activated": dva["candidate_activated"], "activation_approved": dva["activation_approved"], "approval_scope": dva["approval_scope"],
             "release_blockers": [b["id"] for b in dva["release_blockers"]], "switch_classes_evidence": ev(P["REL"], "L47-55 VIEWS_*/MAIN_META_TABLES; L600 verify_bindings; L666 verify_metrics")}}
matrix = {"record_type": "kb514_compatibility_matrix", "produced_by": "kb514_build.py (stdlib file reads; no DB/HTTP/git)", "planning_only": True, "self_approved": False,
    "subject": {"kb_version": cur["kb_version"], "release_seq": cur["release_seq"], "manifest_sha256": sha(P["MAN"]), "data_version": B1BC, "entry_count": len(entries), "counts_by_ktype": man["counts"]},
    "target": target,
    "headline": {"claim_under_test": "MC-07A：KB=b1bc 锚的方法论/schema 参考层可作 514 配对（root 未批）", "dispositions": summ, "by_ktype": bykt,
        "compatible_as_is": summ["REUSE_EXACT"], "incompatible_as_is": summ["REGENERATE"] + summ["LEGACY_ONLY"] + summ["BLOCKED"],
        "conclusion": "28 条中仅 %d 条可按原字节复用；%d 条必须再生成、%d 条只能作旧索引版遗留标注。DV-04 的 KB 派生=改标签复用正文（混版），不能替代正式版本化再生成。" % (summ["REUSE_EXACT"], summ["REGENERATE"], summ["LEGACY_ONLY"]),
        "mc07a_interface_map_count_error": "actual_interface_map 把 entry_count=28 记为 core8 schema 6+metric 8+method 6+m4 schema 6；manifest 实际 counts=schema 12/metric 11/method 5"},
    "disposition_definitions": DEFS, "dv04_kb_relabel_evidence": relabel, "dv04_view_plan": view_plan, "embedded_numbers_vs_514": NUM,
    "frozen_witness_mismatch": sorted(k for k, v in witness.items() if v["witness"] != v["actual"]), "evidence": {k: ev(v) for k, v in P.items()}, "entries": rows}
dump("compatibility_matrix.json", matrix)
# ---------- current snapshot ----------
slot = {k: {"sha256": sha(P[k]), "bytes": (R / P[k]).stat().st_size, "guard": guard(P[k])} for k in ("MAN", "CUR", "GATE", "JR", "STG", "PRE", "POST")}
stg, pre = rd(P["STG"]), {d["name"]: d for d in rd(P["PRE"])["datasets"]}
cb = sha_t(json.dumps([{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in entries], ensure_ascii=False, sort_keys=True))
snap = {"record_type": "kb514_current_snapshot", "produced_by": "kb514_build.py", "repo_readonly": str(R), "disposition_summary": summ,
    "kb_live_slot": {"dir": KB, "files": slot, "dataset_ids": {"kb_knowledge": cur["dataset_id"], "m4_review_corpus": BINDD["ragflow_dataset_id"]},
        "chunk_mapping": {eid: {"doc_id": b["doc_id"], "chunk_id": b["chunk_id"]} for eid, b in cur["bindings"].items()},
        "current": {k: cur[k] for k in cur if k != "bindings"}, "gate": gate,
        "journal": [json.loads(l) for l in (R / P["JR"]).read_text(encoding="utf-8").splitlines() if l.strip()],
        "consistency": {"manifest_sha256_matches_pointer": sha(P["MAN"]) == cur["manifest_sha256"], "gate_seq_matches_current": gate["release_seq"] == cur["release_seq"],
            "gate_open": gate["state"] == "open" and cur["gate"] == "open", "kb_version_match": man["kb_version"] == cur["kb_version"], "state": cur["state"],
            "entries": len(entries), "bindings": len(cur["bindings"]), "all_entry_content_sha_recomputed_ok": all(r["content_sha_recomputed_ok"] for r in rows),
            "all_binding_content_sha_match": all(r["binding_content_sha_match"] for r in rows), "staging_entries_equal_manifest": stg["entries"] == entries,
            "content_binding_recomputed": cb, "content_binding_matches_pointer": cb == cur["content_binding_sha256"], "all_source_sha_unchanged_since_build": all(r["source_unchanged_since_build"] for r in rows)},
        "counts_by_ktype": man["counts"], "builder": {**man["builder"], "actual_sha256": sha(man["builder"]["path"])},
        "source_bindings": {k: {**v, "actual_sha256": sha(v["path"]), "match": v["sha256"] == sha(v["path"])} for k, v in man["source_bindings"].items()},
        "m4_index_observed": man["m4_index_observed"]},
    "datasets_denominators": {"kb_knowledge": {"dataset_id": cur["dataset_id"], "name": cur["dataset_name"], **{k: pre[cur["dataset_name"]][k] for k in ("document_count", "chunk_count")}},
        "m4_review_corpus": {"dataset_id": BINDD["ragflow_dataset_id"], "name": "m4_review_corpus_v1", **{k: pre["m4_review_corpus_v1"][k] for k in ("document_count", "chunk_count")}},
        "note": "28=知识条目 doc/chunk 数；800=评论证据语料 doc/chunk 数。分母不同，且都不是指标统计分母（统计分母=订单级 cohort）。"},
    "m4_index_pin": {"index_pointer": rd(P["IDXP"]), "index_manifest_identity": IDXM["identity"], "binding": BINDD, "corpus_pointer": rd(P["CORP"]), "files": {k: ev(P[k]) for k in ("IDXP", "IDXM", "BIND", "CORP")}},
    "active_dv": {"active_data_version": rd(P["D06A"]), "release_gate": rd(P["D06G"]), "files": [ev(P["D06A"]), ev(P["D06G"])], "production_release_backups_dir_exists": (R / "docs/implementation/D06/release_backups").exists()},
    "target_514": target, "dv04_kb_relabel_evidence": relabel, "dv04_view_plan": view_plan, "embedded_numbers_vs_514": NUM,
    "integrity": {"rule": ev(P["G1"], "baseline L83-97: 每个 protected645 文件必须保持已签字节；保护文件无演进通道"), "protected_manifest": ev(P["PROT"]), "protected_count": len(PROT645),
        "managed12": sorted(MANAGED), "kb_live_slot_files_in_protected645": sorted(p for p in PROT645 if p.startswith(KB)),
        "dv04_publish_would_overwrite_protected645": sorted(p for p in DV04_FILES if p in PROT645), "dv04_derived_files_total": len(DV04_FILES)},
    "frozen_witness_mismatch": matrix["frozen_witness_mismatch"], "evidence": {k: ev(v) for k, v in P.items()}}
dump("current_snapshot.json", snap)
print(json.dumps({"dispositions": summ, "witness_mismatch": matrix["frozen_witness_mismatch"], "relabel": {k: relabel[k] for k in ("manifest_top_level_fields_changed", "per_entry_fields_changed", "all_body_lines_identical", "all_content_sha256_identically" if False else "all_content_sha256_identical", "entry_source_sha256_vs_rebound_source_bindings", "current_fields_changed", "registry_fields_changed", "registry_definition_sha256_unchanged")},
    "view_plan": {v: {k: x[k] for k in ("class", "registry_sha_equals_live_echo_sha", "definition_changes", "output_columns_unchanged")} for v, x in view_plan.items()},
    "dv04_overwrites_protected": snap["integrity"]["dv04_publish_would_overwrite_protected645"], "consistency": snap["kb_live_slot"]["consistency"]}, ensure_ascii=True, indent=1))
