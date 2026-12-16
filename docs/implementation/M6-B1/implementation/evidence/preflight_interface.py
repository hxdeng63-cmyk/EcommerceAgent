# -*- coding: utf-8 -*-
"""M6-B1 interface preflight (read-only; no product code). producer=DSH-pro session-c77b0dfa, turn 2.

Checks the REAL interfaces before any implementation:
  1. services.commerce_metric_entry.readonly_factory()  -> factory.public_status() (no secrets)
  2. services.sql_guard.validate_sql                    -> accepts B1 objects (app_db=parent), rejects placeholders
  3. f92 ten-object list vs scope plan_sha256; B1 subset = 4 parent objects
  4. parent DV / manifest SHA (root-adopted constants vs real bytes) == profile public DV
  5. source SHA256 of every existing module B1 depends on (+ scope witnesses where listed)
  6. one guarded live probe (SELECT COUNT(*) on dwd_fact_order) through the factory only
No private profile read/print/copy/hash; no root/.env fallback; no writes outside scratch.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT = Path(__file__).resolve().parent / "preflight_interface.json"
SCOPE = REPO / "docs/implementation/runtime/M6-B1_revision2_scope_and_ownership.json"
HEX64 = 64


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    rep: dict = {"stage": "M6-B1", "artifact": "interface_preflight", "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6",
                 "actual_turn": 2, "checks": []}

    def chk(cid, ok, **detail):
        rep["checks"].append({"id": cid, "ok": bool(ok), **detail})
        return ok

    scope = json.loads(SCOPE.read_text(encoding="utf-8"))
    rep["scope"] = {"path": "docs/implementation/runtime/M6-B1_revision2_scope_and_ownership.json", "sha256": sha(SCOPE),
                    "plan_sha256_declared": scope["readonly_access"]["plan_sha256"], "allowed_new_files": scope["new_files"],
                    "allowed_output_dirs": scope["allowed_output_dirs"]}

    # 1) factory (public, no secrets)
    import commerce_metric_entry as ME
    from sql_guard import SqlGuardError, validate_sql
    import commerce_runtime_readonly as R
    from services.commerce_metric_expansion import registry20 as R20
    from services.commerce_metric_expansion import core8_cand_adapter as C8

    fac = ME.readonly_factory()
    st = fac.public_status()
    rep["factory"] = {"module": "services.commerce_metric_entry", "symbol": "readonly_factory", "plan_sha256": ME.PLAN_SHA256,
                      "public_status": {k: st.get(k) for k in ("ready", "code", "user", "network_host", "port", "plan_sha256")},
                      "target": st.get("target"), "factory_profile_path_attr": "present" if hasattr(fac, "profile_path") else "absent"}
    chk("F1_factory_public_status_ready", st.get("ready") is True, code=st.get("code"))
    chk("F2_plan_sha_matches_scope", ME.PLAN_SHA256 == scope["readonly_access"]["plan_sha256"], plan_sha256=ME.PLAN_SHA256)

    # 2) f92 ten objects (prepare_readonly_514.SELECT_OBJECTS) vs scope; B1 subset
    sys.path.insert(0, str(REPO / "ops/doris"))
    import prepare_readonly_514 as P
    ten = sorted(f"{db}.{t}" for db, t in P.SELECT_OBJECTS)
    rep["f92_objects"] = {"source": "ops/doris/prepare_readonly_514.py SELECT_OBJECTS", "count": len(ten), "objects": ten,
                          "plan_sha256_module": getattr(P, "PLAN_VERSION", None)}
    chk("F3_ten_objects_exact", len(ten) == 10 and all(len(x.split(".")) == 2 for x in ten))
    par = R20.ROOT_ADOPTED["parent_514"]
    B1_OBJECTS = ("dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category")
    subset_ok = all(f"{par['db']}.{t}" in ten for t in B1_OBJECTS)
    chk("F4_b1_subset_within_f92", subset_ok, b1_objects=list(B1_OBJECTS), parent_db=par["db"])

    # 3) guard: static accept/reject (no execution)
    probe_ok = f"SELECT COUNT(*) AS n FROM `{par['db']}`.`dwd_fact_order`"
    probe_ph = f"SELECT COUNT(*) AS n FROM `{par['db']}`.`dwd_fact_order` WHERE o.order_id = :x"
    probe_out = "SELECT COUNT(*) AS n FROM `commerce_dw_cand_g514423729791`.`dim_product`"
    g = validate_sql(probe_ok, allowed_views=frozenset(B1_OBJECTS), app_db=par["db"])
    rej = {}
    for name, q in (("placeholder", probe_ph), ("object_outside_whitelist", probe_out)):
        try:
            validate_sql(q, allowed_views=frozenset(B1_OBJECTS), app_db=par["db"]); rej[name] = "ACCEPTED(!)"
        except SqlGuardError as e:
            rej[name] = e.code
    rep["sql_guard"] = {"module": "services.sql_guard.validate_sql", "allowed_views": list(B1_OBJECTS), "app_db": par["db"],
                        "accept_probe": {"sql": probe_ok, "result": {"ok": g.ok, "statement_type": g.statement_type, "referenced_views": g.referenced_views}},
                        "reject_probes": rej}
    chk("F5_guard_accepts_b1_objects", g.ok and set(g.referenced_views) == {f"{par['db']}.dwd_fact_order"})
    chk("F6_guard_rejects_placeholder_and_foreign_object", rej.get("placeholder") not in (None, "ACCEPTED(!)") and rej.get("object_outside_whitelist") not in (None, "ACCEPTED(!)"), rejects=rej)

    # 4) parent DV / manifest
    mp = REPO / par["manifest_path"]
    man = json.loads(mp.read_text(encoding="utf-8"))
    par_c8 = C8._verified_parent()
    rep["parent"] = {"root_adopted": par, "manifest_real_sha256": sha(mp) if mp.is_file() else None,
                     "manifest_db": man.get("db"), "manifest_data_version": man.get("data_version"),
                     "profile_public_data_version": (st.get("target") or {}).get("data_version"),
                     "core8_verified_parent": {k: par_c8.get(k) for k in ("db", "data_version", "manifest", "manifest_sha256", "access")},
                     "m19_binding_sha256": C8.BINDING_SHA_EXPECTED}
    chk("F7_parent_manifest_sha_matches_root_adopted", mp.is_file() and sha(mp) == par["manifest_sha256"], manifest=par["manifest_path"])
    chk("F8_parent_manifest_content_matches", man.get("db") == par["db"] and man.get("data_version") == par["data_version"])
    chk("F9_profile_dv_equals_root_adopted_dv", (st.get("target") or {}).get("data_version") == par["data_version"])
    chk("F10_core8_binding_parent_equals_root_adopted", all(par_c8.get(k) == par[k2] for k, k2 in (("db", "db"), ("data_version", "data_version"), ("manifest", "manifest_path"), ("manifest_sha256", "manifest_sha256"))) and par_c8.get("access") == "readonly")

    # 5) source SHAs (modules B1 depends on) + scope witness comparison
    deps = ["services/commerce_metric_entry.py", "services/commerce_runtime_readonly.py", "services/sql_guard.py",
            "services/commerce_metric_expansion/registry20.py", "services/commerce_metric_expansion/core8_cand_adapter.py",
            "ops/doris/prepare_readonly_514.py", "etl/d06_transform_dq.py", "services/sql/cand/m4_order_scope.sql",
            "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json", "Temp/kb514_author/KB514A/schema_514_snapshot.json",
            "docs/implementation/runtime/M6_PLAN_revision2_root_adoption.json", "docs/implementation/runtime/M6_B1_CONTRACT_PREPARATION_COLLECTED.json",
            "docs/implementation/M6-B1/contract-draft/contracts.json", "docs/implementation/M6-B1/contract-draft/sql_templates.sql",
            "docs/implementation/M6-B1/contract-draft/acceptance_cases.json", "docs/implementation/M6-B1/contract-draft/contracts.md",
            "docs/implementation/M6-B1/contract-draft/evidence_manifest.json"]
    wit = scope.get("immutable_source_witnesses", {})
    src = {}
    for rel in deps:
        p = REPO / rel
        h = sha(p) if p.is_file() else None
        src[rel] = {"sha256": h, "scope_witness": wit.get(rel), "witness_match": (None if rel not in wit else wit[rel] == h)}
    rep["source_sha256"] = src
    chk("F11_all_scope_witnessed_deps_match", all(v["witness_match"] in (None, True) for v in src.values()))
    col = json.loads((REPO / "docs/implementation/runtime/M6_B1_CONTRACT_PREPARATION_COLLECTED.json").read_text(encoding="utf-8"))
    chk("F12_contract_draft_5_files_match_collected", all(sha(REPO / k) == v for k, v in col["files"].items()), files=len(col["files"]))
    snap_sha = src["Temp/kb514_author/KB514A/schema_514_snapshot.json"]["sha256"]
    draft = json.loads((REPO / "docs/implementation/M6-B1/contract-draft/contracts.json").read_text(encoding="utf-8"))
    chk("F13_schema_snapshot_sha_matches_draft_claim", draft["source_columns_with_sha"]["schema_snapshot"]["sha256"] == snap_sha)

    # 6) one guarded live probe via factory only
    live = {}
    try:
        conn = fac()
        try:
            cur = conn.cursor()
            cur.execute(probe_ok)
            row = cur.fetchone()
            live = {"ok": True, "sql": probe_ok, "sql_sha256": hashlib.sha256(probe_ok.encode()).hexdigest(), "rows": [list(row)], "guard": g.statement_type}
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001 — ReadonlyRefused is credential-free by contract
        live = {"ok": False, "error_type": type(e).__name__, "code": getattr(e, "code", None), "detail": str(getattr(e, "detail", ""))[:160]}
    rep["live_probe"] = live
    chk("F14_guarded_live_probe_via_factory", live.get("ok") is True, rows=live.get("rows"), error=live.get("code"))

    rep["all_ok"] = all(c["ok"] for c in rep["checks"])
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_ok": rep["all_ok"], "failed": [c["id"] for c in rep["checks"] if not c["ok"]], "out": str(OUT)}, ensure_ascii=False))
    return 0 if rep["all_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
