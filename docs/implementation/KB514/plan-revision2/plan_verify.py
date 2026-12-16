# -*- coding: utf-8 -*-
"""KB514 revision2 (script 2/2): build wiring_matrix20.json from signed contracts, fill @auto hashes in
implementation_plan.json, verify every quoted SHA / immutable originals / read-only scope, then write evidence_manifest.json.
stdlib only; E repo READ-ONLY; writes only beside this file. Run: python -B -X utf8 plan_verify.py"""
import datetime, hashlib, json, pathlib, sys
R = pathlib.Path(r"E:\python\code\MultiAgent"); W = pathlib.Path(__file__).resolve().parent.parent; O = W / "revision2"; RT = "docs/implementation/runtime/"
rd = lambda p: json.loads((R / p).read_text(encoding="utf-8-sig"))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sha_r = lambda p: sha(R / p) if (R / p).is_file() else "MISSING"
ev = lambda p: {"path": p, "sha256": sha_r(p)}
ld = lambda p: json.loads(p.read_text(encoding="utf-8"))
C = []
def ck(i, ok, detail=None):
    C.append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
PIN = {RT + "KB514_fact_inventory_limited_root_adoption.json": "41ca92d894db7f583f1a6d4fa68ec64d8bacacfc3b64b38dca287fb25ac09fcd",
       RT + "KB514_versioned_plan_repair_decision.json": "37ca79a3e386e3eed846fa4cd81504741cf6ef92534860ee455f8dbd2a9617e3",
       "review/revision2/review.json": "fd3217b3158ae9e6fd9d783ffa7cbc0f136e8046e49a017c628ed36b40217ee6"}
psha = lambda p: sha(W / p) if p.startswith("review/") else sha_r(p)  # review/* lives in the workspace, not in E
ck("V1 pinned root/review inputs match given SHA256", all(psha(p) == s for p, s in PIN.items()), [p for p, s in PIN.items() if psha(p) != s])
adopt = rd(RT + "KB514_fact_inventory_limited_root_adoption.json")
ck("V2 immutable originals (10 author files + 6 review files) byte-identical to root-adopted copies", all(sha(W / k.split("inventory-v1/")[1]) == v for k, v in adopt["copied_byte_identical_files"].items()),
   [k for k, v in adopt["copied_byte_identical_files"].items() if sha(W / k.split("inventory-v1/")[1]) != v])
anchor = O.stat().st_ctime  # revision2 directory creation = first write of this turn
ck("V3 no original workspace file modified after revision2 was created", all(p.stat().st_mtime < anchor for p in list(W.glob("*.py")) + list(W.glob("*.json")) + list(W.glob("*.md")) + list((W / "review").rglob("*")) if p.is_file()))
led, prot, u3 = rd(RT + "u1_status.json"), rd(RT + "U1_pre_dispatch_snapshot/manifest.json"), rd(RT + "u3_status.json")
P645 = {r["path"]: r["sha256"].lower() for r in prot["files"]}; LEG = {k: v.lower() for k, v in led["current_source_bindings"].items()}
MAN = {s for a in [u3["source_evolution_authorization"]] + u3.get("source_evolution_authorizations", []) for s in a["scope"]}
def guard(p): return (["PROTECTED645" + ("" if P645[p] == sha_r(p) else ":BYTE_DIFFERS")] if p in P645 else []) + (["LEGACY_BINDING"] if p in LEG else []) + (["U3_MANAGED"] if p in MAN else []) or ["UNBOUND_IN_3_LISTS"]
# ---- wiring matrix 20 (derived from signed contracts; M07 truth = MC-01 + expansion v2) ----
MC01 = "docs/implementation/MC-01/revision3/metric_contracts_v2.json"; SQLMAP = "docs/implementation/MC-01/revision2/canonical_sql_map.json"
c01 = rd(MC01)["contracts"]; base = {}
for m in rd("config/metrics/commerce_metrics_v1.json")["metrics"]: base.setdefault(m["spec_code"].split("-")[-1].split("（")[0], m)  # 'ch7-M01…' -> 'M01'
base.update({m["spec_code"]: m for m in rd("config/metrics/commerce_metrics_m4_v1.json")["metrics"] if m["spec_code"] == "M16"})  # M16 lives in the M4 contract
XEXP = {"v1": ("M03", "M05", "M06"), "v2": ("M07", "M08", "M09"), "v3": ("M12", "M14", "M17", "M20"), "v4": ("M18",)}
EXP = {code: ("config/metrics/commerce_metric_expansion_%s.json" % v) for v, cs in XEXP.items() for code in cs}
ADO = {"MC-02": ("M03", "M05", "M06"), "MC-03": ("M07", "M08", "M09"), "MC-04": ("M12", "M14", "M17", "M20"), "MC-05": ("M18",)}
ADOPT = {code: RT + st + "_root_adoption.json" for st, cs in (("MC-02", ADO["MC-02"]), ("MC-03", ADO["MC-03"]), ("MC-04", ADO["MC-04"]), ("MC-05", ADO["MC-05"])) for code in cs}
xids = {code: mid for code, f in EXP.items() for mid in rd(f)["metrics"] if rd(f)["metrics"][mid].get("spec_code") == code}
CORE = {"M01": ("m01_goods_revenue_delivered_brl", ["metric:d07:m01_goods_revenue_delivered_brl", "metric:d07:m01_monthly_goods_revenue_delivered_brl"], "REUSE_EXACT 正文；端点行为旧 ADS，必须重绑"),
        "M02": ("m02_valid_delivered_orders", ["metric:d07:m02_valid_delivered_orders"], "REGENERATE（内嵌 775/0 未核）"), "M04": ("m04_avg_order_value_delivered_brl", ["metric:d07:m04_avg_order_value_delivered_brl"], "REUSE_EXACT 正文；端点行为旧 ADS，必须重绑"),
        "M10": ("m10_sales_mom_pct_goods_revenue", ["metric:d07:m10_sales_mom_pct_goods_revenue"], "REUSE_EXACT 正文；端点行为旧 ADS，必须重绑"), "M11": ("m11_category_sales_contribution", ["metric:d07:m11_category_sales_contribution"], "REUSE_EXACT 正文；端点行为旧 ADS(d07 投影)，必须重绑"),
        "M13": ("m13_delivery_late_rate_naturaldays", ["metric:d07:m13_delivery_late_rate_naturaldays", "metric:m4:m13_delivery_late_rate_naturaldays"], "REUSE_EXACT 正文 + 重复条目 REGENERATE；端点必须重绑"),
        "M15": ("m15_order_avg_representative_score", ["metric:m4:m15_avg_representative_review_score"], "REGENERATE（字面 None）"), "M16": ("m16_order_bad_review_rate", ["metric:m4:m16_order_bad_review_rate"], "REUSE_EXACT 正文；端点 commerce_dw.m4_v_order_scope，须改绑候选视图")}
ENG = {"path": "services/commerce_metric_expansion/engine.py", "symbol": "MetricEngine(catalog_path=None, connection_factory=default_connection_factory, profile='v1').query(metric_id, *, start, end, grouping='scalar', params=None) -> dict"}
M19Q = {"path": "services/commerce_metric_expansion/m19_query.py", "symbol": "query_m19(measure, start, end, group='scalar', theme=None, source=ALLOWED_SOURCE, connect_fn=None) -> dict"}
CORE8 = {"path": "services/commerce_metric_expansion/core8_cand_adapter.py", "symbol": None, "status": "IN_FINAL_ISO_REVIEW_UNFROZEN_NOT_READ"}
def sem(a): return json.dumps({k: a[k] for k in a if k in ("function", "numerator", "denominator", "argument", "calibers", "coverage_def")}, ensure_ascii=False)
rows = []
for n in range(1, 21):
    code = "M%02d" % n
    if code in c01 and code != "M19":
        m = c01[code]; exp = EXP[code]; xc = rd(exp); rc = xc["runtime_capability"]
        rows.append({"code": code, "metric_id": xids[code], "name_zh": m["name_zh"], "semantics": sem(m["aggregation"]) + " | population=" + json.dumps(m["population"]["predicates"], ensure_ascii=False),
            "legal_group": {"supported_groupings": rc["supported_groupings"], "dimensions_in_contract": sorted(m.get("supported_dimensions") or {}), "deferred_dimensions": sorted(rc.get("deferred_dimensions", {})),
                            "params": [p["name"] + "∈" + "/".join(p["enum"]) for p in (m.get("parameters") or []) if p.get("enum")] + [p["name"] for p in (m.get("parameters") or []) if not p.get("enum")]},
            "contract": {"mc01": ev(MC01), "expansion": ev(exp), "sql_lineage": {"map": ev(SQLMAP), "keys": m["canonical_sql"]["keys"]}},
            "query_impl": {"module": ENG["path"], "sha256": sha_r(ENG["path"]), "adoption": ev(ADOPT[code]), "status": "ADOPTED_QUERY_IMPL__NOT_IN_DEFAULT_ENTRY"},
            "numeric_surface": {"db": xc["warehouse_binding"]["physical_db"], "data_version": xc["warehouse_binding"]["data_version"], "parent_manifest_sha256": xc["warehouse_binding"]["manifest_sha256"], "binding_mode": xc["warehouse_binding"]["binding_mode"]},
            "kb_doc": {"existing_entries": [], "proposed_entry": "metric:expansion:" + xids[code], "doc_status": "NEW_DOC_NOT_GENERATED", "generation_gate": "registry20/query facade 签收 + 数值 facade 通过"}})
    elif code == "M19":
        m = c01["M19"]
        rows.append({"code": code, "metric_id": m["metric_id_draft"], "name_zh": m["name_zh"], "semantics": sem(m["aggregation"]), "legal_group": {"runtime_group": ["scalar", "month"], "theme_filter": "仅过滤分子，不缩小已分类分母", "params": ["classification_source=rules_v2"]},
            "contract": {"mc01": ev(MC01), "m19_contract": ev("config/metrics/m19_implementation_contract_v1.json"), "fact_binding": ev(RT + "M19_ADOPTED_FACT_BINDING_V1.json")},
            "query_impl": {"module": M19Q["path"], "sha256": sha_r(M19Q["path"]), "adoption": ev(RT + "MC-07B1_root_adoption.json"), "status": "ADOPTED_QUERY_IMPL__ENGINE_INTEGRATION_NOT_IMPLEMENTED"},
            "numeric_surface": {"derived_db": "commerce_dw_cand_g514423729791_m19v1", "table": "dwd_rt_rc2_0b5eedc0ffee", "parent_manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2", "not_human_gold": True},
            "kb_doc": {"existing_entries": [], "proposed_entry": "metric:m19:theme_share", "doc_status": "NEW_DOC_NOT_GENERATED", "generation_gate": "registry20/query facade 签收 + 数值 facade 通过"}})
    else:
        mid, ents, st = CORE[code]
        rows.append({"code": code, "metric_id": mid, "name_zh": base[code]["name_zh"], "semantics": base[code]["definition"][:160], "legal_group": {"grain_base_contract": base[code].get("grain") or "cohort 标量（all_orders/delivered_valid/m13_eligible；M4 合同 cohort_rules）"},
            "contract": {"base": ev("config/metrics/commerce_metrics_v1.json"), "m4_contract": ev("config/metrics/commerce_metrics_m4_v1.json") if code in ("M13", "M15", "M16") else None},
            "query_impl": {"module": CORE8["path"], "sha256": None, "adoption": None, "status": CORE8["status"], "legacy_default": "commerce_dw 视图链（active DV b1bc）"},
            "numeric_surface": {"target_db": "commerce_dw_cand_g514423729791", "equality_evidence": ev("docs/implementation/DV-02/revision2/reconciliation.json"), "runnable_514_surface": "UNSIGNED：候选库无 ADS/DWS 视图；待 core8 采纳或另批候选只读面"},
            "kb_doc": {"existing_entries": ents, "proposed_entry": None, "doc_status": "BODY_" + st, "generation_gate": "core8 签收 + registry20/query facade 签收；文档端点/绑定必须改写为 514 数值后端"}})
WM = {"record_type": "kb514_wiring_matrix20", "stage": "KB514-PLAN-REPAIR", "produced_by": "revision2/plan_verify.py (stdlib file reads)",
      "authority": {"root_decision": ev(RT + "KB514_versioned_plan_repair_decision.json"), "fact_adoption": ev(RT + "KB514_fact_inventory_limited_root_adoption.json")},
      "correction_M07": {"statement": "M07=取消率：numerator order_status='canceled' / denominator COUNT(*) 全部下单（MC-01 metric_contracts_v2 + expansion v2 m07_order_cancel_rate）",
                         "wrong_original_immutable": {**ev("docs/implementation/MC-07A/revision3/metric_wiring_matrix.json"), "wrong_row": "M07 state_customer3/state 分布（保持原件不改，不作为来源）"}},
      "query_impl_signatures": {"engine": ENG["symbol"], "m19_query": M19Q["symbol"], "core8": "未冻结未读：不记签名与 SHA"},
      "status_summary": {"rows": 20, "local_default_metric_coverage": "8/20", "registry20_signed": False, "query_facade_signed": False, "core8": CORE8["status"],
                         "adopted_engine_query_impls": 11, "adopted_m19_query_impl": 1, "new_docs_generated": 0, "new_docs_proposed": 12},
      "rows": rows}
(O / "wiring_matrix20.json").write_bytes(json.dumps(WM, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
ck("V4 wiring: 20 rows M01..M20, contracts signed, M07=canceled/all orders", [r["code"] for r in rows] == ["M%02d" % i for i in range(1, 21)] and "canceled" in rows[6]["semantics"] and all(r["contract"][k]["sha256"] != "MISSING" for r in rows for k in r["contract"] if isinstance(r["contract"][k], dict) and "sha256" in r["contract"][k]))
# ---- plan: fill @auto, then verify ----
plan_p = O / "implementation_plan.json"; plan = ld(plan_p); dirty = False
for f in plan["source_scope"]:
    if f.get("sha256") == "@auto":
        f["sha256"] = sha_r(f["path"]); f["guard"] = "+".join(guard(f["path"]))  # single string; managed files read LEGACY_BINDING+U3_MANAGED
        if LEG.get(f["path"]): f["ledger_sha256"] = LEG[f["path"]]
        else: f.pop("ledger_sha256", None)
        dirty = True
if dirty: plan_p.write_bytes(json.dumps(plan, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
rep = ld(O / "execution_report.json"); wm = ld(O / "wiring_matrix20.json"); i8 = ld(O / "index800_check.json")
acc = []
def quoted(o):
    if isinstance(o, dict):
        if isinstance(o.get("path"), str) and isinstance(o.get("sha256"), str) and (R / o["path"]).is_file(): acc.append((o["path"], o["sha256"]))
        for v in o.values(): quoted(v)
    elif isinstance(o, list):
        for v in o: quoted(v)
for x in (plan, rep, wm, i8): quoted(x)
ck("V5 every quoted {path,sha256} in plan/report/wiring/index800 == actual bytes", not [p for p, s in acc if sha_r(p) != s], sorted({p for p, s in acc if sha_r(p) != s}))
ck("V6 no quoted path contains a secret/env file", not [p for p, _ in acc if p.endswith((".env", ".env.local")) or "/.env" in p or "secret" in p.lower()])
fs = plan["source_scope"]
ok7 = lambda f: ((R / f["path"]).is_file() and f["sha256"] == sha_r(f["path"]) and str(f["guard"]).split("+") == guard(f["path"]) and f.get("ledger_sha256") == LEG.get(f["path"])) if f["action"] != "ADD_NEW_PLANNED" else (not (R / f["path"]).exists() and f.get("sha256") is None)
ck("V7 source_scope existing: sha+guard+ledger recomputed; planned new files absent in E and carry no SHA", all(ok7(f) for f in fs), [f["path"] for f in fs if not ok7(f)])
ck("V8 no PROTECTED645 file is in an evolve/modify action", all(f["action"] == "DO_NOT_MODIFY_PROTECTED_ADAPT_VIA_NEW_MODULE" for f in fs if "PROTECTED645" in str(f.get("guard"))))
ck("V9 old commerce_m5 live slot / legacy v2 / old 9 views are declared untouched", all(s in json.dumps(plan, ensure_ascii=False) for s in ("knowledge/generated/commerce_m5/", "m4_v_review_evidence_v2", "LEGACY_ONLY")))
ck("V10 planned interfaces are marked PLANNED (no fake existing bundle params)", all(x.get("status", "PLANNED_NOT_IMPLEMENTED").startswith("PLANNED") for x in plan["planned_interfaces"]) and plan["planned_interfaces"])
ck("V11 plan JSON <= 25KB", plan_p.stat().st_size <= 25 * 1024, plan_p.stat().st_size)
ck("V12 index800_check: all 12 checks pass, read-only statements only, inputs match", i8["verdict"]["all_pass"] and len(i8["checks"]) == 12 and i8["verdict"]["db_error"] is None
    and all(s["sql_template"].upper().startswith(("SELECT", "SHOW", "DESCRIBE")) for s in i8["statements"]) and all(sha_r(v["path"]) == v["sha256"] for v in i8["inputs"].values()))
ck("V13 report flags", all(rep[k] is True for k in ("planning_only", "ready_for_review", "stopped_writing")) and all(rep[k] is False for k in ("self_approved", "product_files_changed", "runtime_compatibility_approved", "local_release", "full_project"))
   and rep["stage"] == "KB514-PLAN-REPAIR" and rep["producer_session"] == "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869" and rep["actual_turn"] == 2 and rep["provider"] is None and rep["model"] is None and rep["tier"] is None)
ck("V14 md deliverables name the session and planning_only", all((O / n).is_file() and rep["producer_session"] in (O / n).read_text(encoding="utf-8") for n in ("implementation_plan.md", "execution_report.md")))
ck("V15 scripts: <=2 in revision2, each <=200 lines", len(list(O.glob("*.py"))) <= 2 and all(len(p.read_text(encoding="utf-8").splitlines()) <= 200 for p in O.glob("*.py")), {p.name: len(p.read_text(encoding="utf-8").splitlines()) for p in O.glob("*.py")})
late = sorted({p for p, _ in acc if (R / p).stat().st_mtime > anchor})
ck("V16 no cited E file modified during this turn", not late, late)
ck("V17 protected645 byte-identical to signed baseline (whole repo, now)", not [p for p, s in P645.items() if not (R / p).is_file() or sha_r(p) != s])
out = {"record_type": "kb514_revision2_evidence_manifest", "stage": "KB514-PLAN-REPAIR", "generated_by": "revision2/plan_verify.py (stdlib; no DB)", "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
       "all_pass": all(c["pass"] for c in C), "check_count": len(C), "failed": [c["check"] for c in C if not c["pass"]], "checks": C,
       "evidence_files": [{"path": p, "root": "workspace" if p.startswith("review/") else "E", "sha256": psha(p), "bytes": (W / p if p.startswith("review/") else R / p).stat().st_size}
                          for p in sorted({q for q, _ in acc} | set(PIN) | {f["path"] for f in fs if f["action"] != "ADD_NEW_PLANNED"} | {RT + "u1_status.json", RT + "U1_pre_dispatch_snapshot/manifest.json", RT + "u3_status.json"})],
       "deliverables": [{"path": "revision2/" + q.name, "sha256": sha(q), "bytes": q.stat().st_size} for q in sorted(O.iterdir()) if q.is_file() and q.name != "evidence_manifest.json"],
       "immutable_originals_verified": len(adopt["copied_byte_identical_files"])}
(O / "evidence_manifest.json").write_bytes(json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
print(json.dumps({"all_pass": out["all_pass"], "failed": out["failed"], "checks": len(C), "evidence_files": len(out["evidence_files"]), "deliverables": len(out["deliverables"]), "plan_bytes": plan_p.stat().st_size}, ensure_ascii=True))
sys.exit(0 if out["all_pass"] else 1)
