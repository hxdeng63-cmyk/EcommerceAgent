"""D06 生命周期隔离回归（d06_release 真发布CLI + d06_dq10 真驱动CLI）。

运行：python -X utf8 tests/etl/test_d06_lifecycle.py
纪律（root 任务 E）：
- 实际 import 真 d06_release/d06_dq10 的 main/函数；DB 以 FakeAdapter/FakeCursor 注入、
  subprocess 以 fake runner 注入——绝不触碰真实 Doris / 真实 loader / 真实 StreamLoad / SQL 写入。
- 持久状态一律在 Temp 目录（state-dir 注入）；不写 docs/implementation/D06 任何状态文件。
- 全部 fixture 为假单测数据（假视图定义/假 DQ 结果/假行），显式命名 fixture；无恒真断言，
  不复制被测实现——断言观察真实函数的真实行为与落盘文件。
- 唯一真实仓库读取：identity 派生（candidate_db 哈希九源 CSV）与门禁读取 config/runtime
  权威文件——均为只读；用于证明 manifest 绑定/门禁复核拒绝真实成立。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime as _dt
from decimal import Decimal as _Dec
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "etl"))
import d06_dq10 as D  # noqa: E402
import d06_load_doris as LDR  # noqa: E402  # 仅用 TABLES 映射（import 无 I/O）
import d06_release as R  # noqa: E402
import identity_d06 as I  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)))
    if not ok:
        print(f"FAIL {name} | {detail}")


# ================= 共用 fixture（假数据） =================

FAKE_CAND = "commerce_dw_cand_g000000000000"  # 假候选名（单元图测试用，非真实派生）
_BASE_OF = {
    "dws_sales_monthly": "dws_sales_monthly_v1",
    "dws_logistics_monthly": "dws_logistics_monthly_v1",
    "v_order_logistics": "dwd_fact_order",
    "ads_v_category_ranking": "bridge_order_category",
}


def old_defs_fixture() -> dict:
    """仿真实 Doris SHOW CREATE VIEW 三段名格式（假定义 fixture；列名占位）。"""
    defs = {}
    for v, b in _BASE_OF.items():
        defs[v] = (
            f"CREATE VIEW `{v}`\n(`c1`,`c2`) AS SELECT `internal`.`commerce_dw`.`{b}`.`c1`, "
            f"`internal`.`commerce_dw`.`{b}`.`c2` FROM `internal`.`commerce_dw`.`{b}`;"
        )
    defs["ads_v_sales_overview"] = (
        "CREATE VIEW `ads_v_sales_overview`\n(`c1`,`c2`) AS SELECT "
        "`internal`.`commerce_dw`.`dws_sales_monthly`.`c1`, "
        "`internal`.`commerce_dw`.`dws_sales_monthly`.`c2` "
        "FROM `internal`.`commerce_dw`.`dws_sales_monthly`;"
    )
    return defs


_IDENTITY_CACHE = None


def current_identity():
    """真实只读派生（九源 hash）——只算一次。"""
    global _IDENTITY_CACHE
    if _IDENTITY_CACHE is None:
        db, dv, det = I.candidate_db(REPO)
        _IDENTITY_CACHE = (db, dv, det)
    return _IDENTITY_CACHE


def valid_manifest(tmp: Path) -> Path:
    """当前代次真实身份的 manifest fixture（九源 sha 与当前文件一致）。"""
    db, dv, det = current_identity()
    tables = {}
    for t, (fname, _cols) in LDR.TABLES.items():
        tables[t] = {"source_file": f"big_data/{fname}", "source_file_sha256": I._sha_file(REPO / "big_data" / fname)}
    m = {"db": db, "data_version": dv, "batch_id": "b_fixture", "identity_inputs": det["inputs"], "tables": tables}
    p = tmp / "manifest.json"
    p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return p


DQ_OK = {name: {"ok": True, "detail": {"fixture": True}} for name in R.DQ_REQUIRED}


def recon_all9_fixture() -> dict:
    """9 metric 全 match=true 且证据非 None（fixture 数值，非业务数据）。"""
    return {
        "m01_goods_revenue_delivered_brl": {"doris": "10.00", "oracle": "10.00", "match": True},
        "m02_valid_delivered_orders": {"doris": "7", "oracle": "7", "match": True},
        "m04_avg_order_value_delivered_brl": {"doris": "1.43", "oracle": "1.43", "match": True},
        "m01_monthly_goods_revenue_delivered_brl": {"doris_rows": 1, "oracle_rows": 1, "diffs": [], "match": True},
        "m10_sales_mom_pct_goods_revenue": {"doris": {"mom": "0.1000"}, "oracle_map_value": "0.1000", "match": True},
        "m11_category_sales_contribution": {
            "doris_categories": 1,
            "oracle_categories": 1,
            "category_amount_diffs": [],
            "match": True,
        },
        "m13_delivery_late_rate_naturaldays": {"doris": {"late": "1"}, "oracle_map_value": "1", "match": True},
        "m15_order_avg_representative_score": {"doris": "4.0", "oracle": "4.0", "match": True},
        "x01_review_score_full_record_avg": {"doris": "4.0", "oracle": "4.0", "match": True},
    }


def write_json(p: Path, obj) -> Path:
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return p


def results_fixture(tmp: Path, dv=None, db=None, dq=None, recon=None, dq10=None, name="results.json") -> Path:
    _, dv_c, _ = current_identity()
    db_c, _, _ = current_identity()
    doc = {
        "db": db if db is not None else db_c,
        "data_version": dv if dv is not None else dv_c,
        "dq": dq if dq is not None else dict(DQ_OK),
        "reconciliation": recon if recon is not None else {},
        "dq10": dq10 if dq10 is not None else {"status": "pending"},
    }
    return write_json(tmp / name, doc)


def dq10_pass_doc() -> dict:
    db, dv, _ = current_identity()
    return {"status": "pass", "db": db, "data_version": dv}


def pub_args(
    manifest, results, state_dir, adapter=None, fail_after=None, rehearsal=False, dq10_result=None
) -> argparse.Namespace:
    return argparse.Namespace(
        cmd="publish",
        manifest=str(manifest),
        results=str(results),
        dq10_result=str(dq10_result) if dq10_result else None,
        state_dir=str(state_dir),
        fail_after=fail_after,
        rehearsal=rehearsal,
        gate_table=False,
        adapter=adapter,
    )


def rec_args(
    state_dir, direction="rollback", adapter=None, manifest=None, results=None, dq10_result=None
) -> argparse.Namespace:
    return argparse.Namespace(
        cmd="recover",
        state_dir=str(state_dir),
        direction=direction,
        manifest=str(manifest) if manifest else None,
        results=str(results) if results else None,
        dq10_result=str(dq10_result) if dq10_result else None,
        adapter=adapter,
    )


def full_pass_results(tmp: Path) -> Path:
    return results_fixture(tmp, recon=recon_all9_fixture())


def happy_adapter() -> R.FakeAdapter:
    return R.FakeAdapter(view_defs=old_defs_fixture())


# ================= A. CLI 面 =================

with tempfile.TemporaryDirectory() as td:
    check("A1_release_unknown_cmd_nonzero", R.main(["definitely-not-a-cmd"]) == 2)
    check("A2_release_no_args_nonzero", R.main([]) == 2)
    check("A3_dq10_unknown_cmd_nonzero", D.main(["not-a-cmd"]) == 2)
    check("A4_dq10_run_missing_manifest_nonzero", D.main(["run"]) == 2)
    # 缺 --results 的 publish：真实 CLI 子进程（不触 DB；绑定失败即拒）
    r_cli = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(REPO / "etl/d06_release.py"),
            "publish",
            "--manifest",
            str(Path(td) / "nope.json"),
            "--results",
            str(Path(td) / "nope2.json"),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        "A5_publish_missing_manifest_cli_nonzero",
        r_cli.returncode != 0 and "manifest" in ((r_cli.stderr or "") + (r_cli.stdout or "")).lower(),
    )

# ================= B. manifest 绑定（候选与当前 identity 全等） =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    db_c, dv_c, _ = current_identity()
    stale = write_json(
        tmp / "stale.json",
        {"db": "commerce_dw_cand_gdeadbeef0000", "data_version": "0", "identity_inputs": {}, "tables": {}},
    )
    try:
        R.bind_manifest(str(stale))
        ok = False
    except SystemExit as e:
        ok = "当前代次候选" in str(e) and "deadbeef" in str(e)
    check("B1_stale_db_refused", ok, "")
    maindb = write_json(
        tmp / "main.json", {"db": "commerce_dw", "data_version": dv_c, "identity_inputs": {}, "tables": {}}
    )
    try:
        R.bind_manifest(str(maindb))
        ok2 = False
    except SystemExit as e:
        ok2 = ("当前代次候选" in str(e)) and ("commerce_dw" in str(e))
    check("B2_protected_main_db_refused", ok2)
    noinputs = write_json(
        tmp / "noinputs.json", {"db": db_c, "data_version": dv_c, "identity_inputs": {}, "tables": {}}
    )
    try:
        R.bind_manifest(str(noinputs))
        ok3 = False
    except SystemExit as e:
        ok3 = "identity_inputs 缺失" in str(e)
    check("B3_manifest_without_identity_inputs_refused", ok3)
    check(
        "B4_cand_name_regex_rejects_main",
        R.CAND_DB_RE.match("commerce_dw") is None and R.CAND_DB_RE.match(db_c) is not None,
    )

# ================= C. 门禁矩阵（unit 级：缺项逐条列出，绝不补 true） =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    _, dv_c, _ = current_identity()
    db_c, _, _ = current_identity()
    g = R.validate_publish_gates(read=None, dq10_doc=None, dv=dv_c, db=db_c) if False else None
    base = results_fixture(tmp, recon=recon_all9_fixture(), dq10=dq10_pass_doc())
    g_all = R.validate_publish_gates(json.loads(base.read_text(encoding="utf-8")), dq10_pass_doc(), dv_c, db_c)
    check("C1_full_pass_fixture_gates_ok", g_all["ok"] and not g_all["problems"], str(g_all))

    dq_missing = dict(DQ_OK)
    dq_missing.pop("DQ06_date_exclusion_conservation")
    g1 = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, dq=dq_missing, recon=recon_all9_fixture(), dq10=dq10_pass_doc(), name="r1.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C2_missing_dq_refused_listed",
        (not g1["ok"]) and any("DQ06_date_exclusion_conservation" in p for p in g1["problems"]),
        str(g1["problems"]),
    )

    dq_fail = dict(DQ_OK)
    dq_fail["DQ03_amount_cent_conservation_full_and_delivered_symmetric"] = {"ok": False, "detail": {}}
    g2 = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, dq=dq_fail, recon=recon_all9_fixture(), dq10=dq10_pass_doc(), name="r2.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C3_dq_fail_refused",
        (not g2["ok"]) and any("DQ03" in p and "False" in p for p in g2["problems"]),
        str(g2["problems"]),
    )

    g3 = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, dv="0" * 64, recon=recon_all9_fixture(), dq10=dq10_pass_doc(), name="r3.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C4_version_mismatch_refused",
        (not g3["ok"]) and any("data_version" in p for p in g3["problems"]),
        str(g3["problems"]),
    )

    # 现状真实形态：recon 空 + dq10 pending → 9 metric 全部缺项列出
    g4 = R.validate_publish_gates(
        json.loads(results_fixture(tmp, name="r4.json").read_text(encoding="utf-8")), None, dv_c, db_c
    )
    miss = g4["missing_metrics"]
    check(
        "C5_current_shape_refused_9metrics_listed",
        (not g4["ok"])
        and len([m for m in miss if "reconciliation_absent" in m]) == 9
        and any("dq10" in p for p in g4["problems"]),
        str(miss),
    )

    # m10 None=="None" 假通过陷阱：match=True 但证据 None → 拒绝
    trap = recon_all9_fixture()
    trap["m10_sales_mom_pct_goods_revenue"] = {"doris": None, "oracle": "None", "match": True}
    g5 = R.validate_publish_gates(
        json.loads(results_fixture(tmp, recon=trap, dq10=dq10_pass_doc(), name="r5.json").read_text(encoding="utf-8")),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C6_m10_none_evidence_trap_refused",
        (not g5["ok"]) and any("m10_sales_mom_pct" in m and "doris_evidence_null" in m for m in g5["missing_metrics"]),
        str(g5["missing_metrics"]),
    )

    # metric match=False 显式拒绝
    bad = recon_all9_fixture()
    bad["m15_order_avg_representative_score"] = {"doris": "4.0", "oracle": "9.9", "match": False}
    g6 = R.validate_publish_gates(
        json.loads(results_fixture(tmp, recon=bad, dq10=dq10_pass_doc(), name="r6.json").read_text(encoding="utf-8")),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C7_metric_match_false_refused",
        (not g6["ok"]) and any("m15_order_avg" in m for m in g6["missing_metrics"]),
        str(g6["missing_metrics"]),
    )

    # dq10 pending / 绑定不一致拒绝
    g7 = R.validate_publish_gates(
        json.loads(results_fixture(tmp, recon=recon_all9_fixture(), name="r7.json").read_text(encoding="utf-8")),
        {"status": "pending"},
        dv_c,
        db_c,
    )
    check("C8_dq10_pending_refused", (not g7["ok"]) and any("dq10" in p for p in g7["problems"]))
    g8 = R.validate_publish_gates(
        json.loads(results_fixture(tmp, recon=recon_all9_fixture(), name="r8.json").read_text(encoding="utf-8")),
        {"status": "pass", "db": "other_db", "data_version": "x"},
        dv_c,
        db_c,
    )
    check("C9_dq10_binding_mismatch_refused", (not g8["ok"]) and any("dq10_result" in p for p in g8["problems"]))

    # registry∩oracle_map 权威 9 项一致性
    reg, om = R.registry_metric_ids()
    check("C10_registry_oracle_9metric_sets", len(reg) == 9 and set(reg) == set(om))

    # schema 2 权威 reconciliation.metric_checks（actual/expected 证据）逐项通过
    mc = {}
    for mid, v in recon_all9_fixture().items():
        mc[mid] = {
            "actual": v.get("doris", v.get("doris_rows", v.get("doris_categories"))),
            "expected": v.get("oracle", v.get("oracle_map_value", v.get("oracle_rows", v.get("oracle_categories")))),
            "match": True,
        }
    g_mc = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, recon={"schema": "2-metric_checks", "metric_checks": mc}, dq10=dq10_pass_doc(), name="r_mc.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check("C11_metric_checks_authoritative_schema_ok", g_mc["ok"] and not g_mc["problems"], str(g_mc))

    # metric_checks 权威内 None 证据同样拒绝（None==None 假通过防护作用于权威 schema）
    mc2 = json.loads(json.dumps(mc))
    mc2["m10_sales_mom_pct_goods_revenue"] = {"actual": None, "expected": None, "match": True}
    g_mc2 = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, recon={"schema": "2-metric_checks", "metric_checks": mc2}, dq10=dq10_pass_doc(), name="r_mc2.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C12_metric_checks_none_evidence_refused",
        (not g_mc2["ok"])
        and any("m10_sales_mom_pct" in m and "doris_evidence_null" in m for m in g_mc2["missing_metrics"]),
        str(g_mc2["missing_metrics"]),
    )

    # 7DQ+geo 全真才过：geo 项缺失显式列出
    dq_geo = dict(DQ_OK)
    dq_geo.pop("DQ01_geo_content_integrity_double")
    g_geo = R.validate_publish_gates(
        json.loads(
            results_fixture(
                tmp, dq=dq_geo, recon=recon_all9_fixture(), dq10=dq10_pass_doc(), name="r_geo.json"
            ).read_text(encoding="utf-8")
        ),
        dq10_pass_doc(),
        dv_c,
        db_c,
    )
    check(
        "C13_geo_dq_required",
        (not g_geo["ok"]) and any("DQ01_geo_content_integrity_double" in p for p in g_geo["problems"]),
        str(g_geo["problems"]),
    )

# ================= D. 发布 happy path（FakeAdapter + Temp state） =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    state = tmp / "state"
    man = valid_manifest(tmp)
    res = full_pass_results(tmp)
    d10p = write_json(tmp / "dq10_result.json", dq10_pass_doc())
    ad = happy_adapter()
    rc = R.run_publish(pub_args(man, res, state, adapter=ad, dq10_result=d10p))
    _, dv_c, _ = current_identity()
    db_c, _, _ = current_identity()
    check("D1_publish_exit0", rc == 0, f"rc={rc}")
    gate = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    journal = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    pointer = json.loads((state / "active_data_version.json").read_text(encoding="utf-8"))
    check(
        "D2_gate_open_pointer_bound",
        gate["gate_state"] == "open" and pointer["active_data_version"] == dv_c and pointer["physical_db"] == db_c,
        f"gate={gate['gate_state']} pointer={pointer}",
    )
    check(
        "D3_journal_released_with_defs",
        journal["state"] == "released"
        and len(journal["old_view_defs"]) == 5
        and all("sha256" in m for m in journal["old_view_defs"].values())
        and journal["new_view_defs"]["ads_v_sales_overview"]["switch"] is False,
    )
    steps = [s["step"] for s in journal["steps_done"]]
    check(
        "D4_step_sequence_views_graph_pointer",
        steps
        == [
            "view:dws_sales_monthly",
            "view:dws_logistics_monthly",
            "view:v_order_logistics",
            "view:ads_v_category_ranking",
            "graph_verify",
            "pointer_write",
        ],
        str(steps),
    )
    check(
        "D5_four_switch_ddls_only_views",
        len(ad.ddl_log) == 4
        and all(s.startswith("CREATE OR REPLACE VIEW `commerce_dw`.") for s in ad.ddl_log)
        and all("`commerce_dw_cand_g" in s for s in ad.ddl_log)
        and not any("CREATE TABLE" in s for s in ad.ddl_log),
    )
    check(
        "D6_ads_def_untouched_transitive",
        ad.view_defs["ads_v_sales_overview"] == old_defs_fixture()["ads_v_sales_overview"],
    )
    check("D7_switched_defs_point_cand", all("`internal`.`" + db_c + "`." in ad.view_defs[v] for v in R.SWITCH_VIEWS))
    g = R.check_dependency_graph_consistency(ad, db_c)
    check("D8_live_graph_consistent", g["consistent"], str(g["violations"]))
    check(
        "D9_graph_resolved_bases_all_23",
        all(set(b) <= set(R.PHYSICAL_23) and b for b in g["resolved_bases"].values()),
        str(g["resolved_bases"]),
    )
    check("D10_status_released_ok", R.main(["status", "--state-dir", str(state)]) == 0)
    # 二轮发布（旧 active=该 pointer）：旧 pointer 被记为 journal.old_pointer
    ad2 = R.FakeAdapter(view_defs=ad.view_defs)
    d10p2 = write_json(tmp / "dq10_result2.json", dq10_pass_doc())
    rc2 = R.run_publish(pub_args(man, res, state, adapter=ad2, dq10_result=d10p2))
    j2 = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check("D11_second_release_keeps_old_pointer", rc2 == 0 and j2["old_pointer"] == pointer, f"rc={rc2}")

# ================= E. fail-closed：首发部分失败 / 旧 active 完全回退 =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    state = tmp / "state"
    man = valid_manifest(tmp)
    res = full_pass_results(tmp)
    d10p = write_json(tmp / "dq10_result.json", dq10_pass_doc())
    ad = happy_adapter()
    rc = R.run_publish(
        pub_args(man, res, state, adapter=ad, fail_after="view:v_order_logistics", rehearsal=True, dq10_result=d10p)
    )
    gate = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    journal = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    old = old_defs_fixture()
    check("E1_first_release_fail_closed", rc == 4 and gate["gate_state"] == "closed", f"rc={rc}")
    check("E2_first_release_no_pointer_fabricated", not (state / "active_data_version.json").exists())
    check("E3_journal_rolled_back", journal["state"] == "rolled_back" and journal["old_pointer"] is None)
    check(
        "E4_switched_views_restored_to_old",
        all(
            R._def_body(ad.view_defs[v]) == R._def_body(old[v])
            for v in ("dws_sales_monthly", "dws_logistics_monthly", "v_order_logistics")
        ),
    )
    check(
        "E5_restore_ddl_qualified_main",
        any("CREATE OR REPLACE VIEW `commerce_dw`.`dws_sales_monthly`" in s for s in ad.ddl_log),
    )

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    state = tmp / "state"
    state.mkdir(parents=True, exist_ok=True)
    man = valid_manifest(tmp)
    res = full_pass_results(tmp)
    d10p = write_json(tmp / "dq10_result.json", dq10_pass_doc())
    old_ptr = {"active_data_version": "old_dv_0000", "physical_db": "commerce_dw", "released_at": "fixture"}
    R.atomic_write_json(state / "active_data_version.json", old_ptr)
    ad = happy_adapter()
    rc = R.run_publish(
        pub_args(man, res, state, adapter=ad, fail_after="pointer_write", rehearsal=True, dq10_result=d10p)
    )
    gate = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    ptr = json.loads((state / "active_data_version.json").read_text(encoding="utf-8"))
    journal = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "E6_old_active_pointer_restored",
        rc == 4 and ptr == old_ptr and gate["gate_state"] == "closed",
        f"rc={rc} ptr={ptr}",
    )
    check("E7_journal_old_pointer_recorded", journal["old_pointer"] == old_ptr)
    check(
        "E8_all_switched_restored",
        all(R._def_body(ad.view_defs[v]) == R._def_body(old_defs_fixture()[v]) for v in R.SWITCH_VIEWS),
    )
    # 发布后显式回退（journal=released）→ 完全回退旧 active
    ad_ok = R.FakeAdapter(view_defs=old_defs_fixture())
    rc_ok = R.run_publish(pub_args(man, res, tmp / "state2", adapter=ad_ok, dq10_result=d10p))
    ad_rb = R.FakeAdapter(view_defs=dict(ad_ok.view_defs))
    rc_rb = R.run_rollback(rec_args(tmp / "state2", adapter=ad_rb))
    gate2 = json.loads((tmp / "state2" / "release_gate.json").read_text(encoding="utf-8"))
    j3 = json.loads((tmp / "state2" / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "E9_post_release_rollback_full",
        rc_ok == 0
        and rc_rb == 0
        and gate2["gate_state"] == "closed"
        and j3["state"] == "rolled_back"
        and all(R._def_body(ad_rb.view_defs[v]) == R._def_body(old_defs_fixture()[v]) for v in R.SWITCH_VIEWS)
        and not (tmp / "state2" / "active_data_version.json").exists(),
        f"rc_ok={rc_ok} rc_rb={rc_rb} state={j3['state']}",
    )

# ================= F. 恢复：读磁盘 journal、unknown 拒绝、restore 失败保持 closed =================


def craft_switching_journal(state: Path, cand: str, old_pointer=None) -> dict:
    """手工构造半切换 journal（模拟崩溃于切换中段；恢复路径不经过 converge）。"""
    old = old_defs_fixture()
    new_defs = R.plan_new_defs(old, cand)
    journal = R.build_journal(old, old_pointer)
    journal["new_view_defs"] = {
        v: {"definition": d["definition"], "sha256": d["sha256"], "switch": d["switch"]} for v, d in new_defs.items()
    }
    journal["db"] = cand
    journal["data_version"] = "fakedv0000"
    state.mkdir(parents=True, exist_ok=True)
    R.atomic_write_json(state / "release_journal.json", journal)
    R.gate_write(state, "closed", "fixture_half_switch")
    return journal


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    db_c, _, _ = current_identity()
    # 崩溃于切换中段：journal=switching（不经过 converge），live=前两个视图已是新定义
    state = tmp / "state"
    journal = craft_switching_journal(state, db_c)
    old = old_defs_fixture()
    new_defs = R.plan_new_defs(old, db_c)
    live = {
        **old,
        "dws_sales_monthly": new_defs["dws_sales_monthly"]["definition"],
        "dws_logistics_monthly": new_defs["dws_logistics_monthly"]["definition"],
    }
    # 重启模拟：全新 adapter；篡改磁盘 journal 旧定义 → 恢复必须按磁盘执行（证明非内存）
    jp = state / "release_journal.json"
    j = json.loads(jp.read_text(encoding="utf-8"))
    marker = "CREATE VIEW `dws_sales_monthly`\n(`mk`) AS SELECT 1 AS `mk`;"
    j["old_view_defs"]["dws_sales_monthly"]["definition"] = marker
    jp.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    ad_r = R.FakeAdapter(view_defs=dict(live))
    rc_r = R.run_recover(rec_args(state, direction="rollback", adapter=ad_r))
    jr = json.loads(jp.read_text(encoding="utf-8"))
    gate_r = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    check(
        "F2_recover_reads_journal_from_disk",
        rc_r == 0 and jr["state"] == "rolled_back" and gate_r["gate_state"] == "closed",
        f"rc={rc_r}",
    )
    check("F3_recover_applied_disk_marker_def", any("`mk`" in s for s in ad_r.ddl_log), str(ad_r.ddl_log)[:200])
    check(
        "F3b_restored_to_journal_old_defs",
        all(
            R._def_body(ad_r.view_defs[v]) == R._def_body(jr["old_view_defs"][v]["definition"]) for v in R.SWITCH_VIEWS
        ),
    )

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    db_c, _, _ = current_identity()
    old = old_defs_fixture()
    new_defs = R.plan_new_defs(old, db_c)
    # unknown 定义：第三方改了一个视图 → recover 拒绝覆盖、保持 closed、视图定义不被触碰
    state = tmp / "state4"
    craft_switching_journal(state, db_c)
    ad_u = R.FakeAdapter(
        view_defs={
            **{v: new_defs[v]["definition"] for v in R.SWITCH_VIEWS},
            "v_order_logistics": "CREATE VIEW `v_order_logistics`\n(`x`) AS SELECT 9 AS `x`;",
            "ads_v_sales_overview": old["ads_v_sales_overview"],
        }
    )
    rc_u = R.run_recover(rec_args(state, adapter=ad_u))
    gate_u = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    ju = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "F4_unknown_def_refused",
        rc_u == 5
        and gate_u["gate_state"] == "closed"
        and ju["state"] == "rollback_failed"
        and "unknown_views" in ju
        and ad_u.view_defs["v_order_logistics"] == "CREATE VIEW `v_order_logistics`\n(`x`) AS SELECT 9 AS `x`;",
        f"rc={rc_u} state={ju['state']}",
    )

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    db_c, _, _ = current_identity()
    old = old_defs_fixture()
    new_defs = R.plan_new_defs(old, db_c)

    class RestoreFailAdapter(R.FakeAdapter):
        """第 n 次遇到指定 SQL 前缀时注入失败（n 可配）。"""

        def __init__(self, view_defs, fail_sql, nth=1, **kw):
            super().__init__(view_defs=view_defs, **kw)
            self._fail_sql = fail_sql
            self._nth = nth
            self._seen = {}

        def execute(self, sql):
            if sql[:60] == self._fail_sql:
                self._seen[sql[:60]] = self._seen.get(sql[:60], 0) + 1
                if self._seen[sql[:60]] >= self._nth:
                    raise R.ReleaseError("INJECTED restore failure")
            super().execute(sql)

    # 恢复 DDL 失败：live=全部新定义（崩溃于全部切换后、converge 前）
    state = tmp / "state5"
    craft_switching_journal(state, db_c)
    fail_sql = R.make_switch_ddl(old["dws_logistics_monthly"], "dws_logistics_monthly")[:60]
    ad_f = RestoreFailAdapter(
        view_defs={v: new_defs[v]["definition"] for v in R.SWITCH_VIEWS}
        | {"ads_v_sales_overview": old["ads_v_sales_overview"]},
        fail_sql=fail_sql,
        nth=1,
    )
    rc_f = R.run_recover(rec_args(state, adapter=ad_f))
    gate_f = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    jf = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "F5_restore_fail_stays_closed",
        rc_f == 4
        and gate_f["gate_state"] == "closed"
        and jf["state"] == "rollback_failed"
        and jf.get("restore_errors"),
        f"rc={rc_f}",
    )
    # 健康重试收敛（幂等：已恢复的 old 不再执行，剩余 new 继续恢复）
    ad_h = R.FakeAdapter(view_defs=dict(ad_f.view_defs))
    rc_h = R.run_recover(rec_args(state, adapter=ad_h))
    jh = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "F6_recover_retry_converges",
        rc_h == 0
        and jh["state"] == "rolled_back"
        and all(R._def_body(ad_h.view_defs[v]) == R._def_body(old[v]) for v in R.SWITCH_VIEWS),
        f"rc={rc_h}",
    )

# ================= G. recover forward / 混代依赖图 / 候选对象选择 =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    state = tmp / "state"
    man = valid_manifest(tmp)
    res = full_pass_results(tmp)
    d10p = write_json(tmp / "dq10_result.json", dq10_pass_doc())
    ad = happy_adapter()
    R.run_publish(pub_args(man, res, state, adapter=ad, fail_after="graph_verify", rehearsal=True, dq10_result=d10p))
    rc_nf = R.run_recover(rec_args(state, direction="forward", adapter=happy_adapter()))
    check("G1_forward_without_results_refused", rc_nf == 2)
    ad_fw = R.FakeAdapter(view_defs=ad.view_defs)
    rc_f = R.run_recover(
        rec_args(state, direction="forward", adapter=ad_fw, manifest=man, results=res, dq10_result=d10p)
    )
    gate_f = json.loads((state / "release_gate.json").read_text(encoding="utf-8"))
    jf = json.loads((state / "release_journal.json").read_text(encoding="utf-8"))
    check(
        "G2_forward_replay_completes_open",
        rc_f == 0 and gate_f["gate_state"] == "open" and jf["state"] == "released",
        f"rc={rc_f}",
    )

    # 混代图：3 视图指候选 + 1 视图残留主库 → inconsistent；含探针/他库/环
    db_c, _, _ = current_identity()
    defs = {v: ad.view_defs[v] for v in R.SWITCH_VIEWS}
    defs["ads_v_sales_overview"] = old_defs_fixture()["ads_v_sales_overview"]
    mixed = dict(defs)
    mixed["ads_v_category_ranking"] = old_defs_fixture()["ads_v_category_ranking"]
    g_mix = R.resolve_view_graph(mixed, db_c)
    check(
        "G3_mixed_generation_graph_refused",
        (not g_mix["consistent"]) and any("残留主库" in v for v in g_mix["violations"]),
        str(g_mix["violations"]),
    )
    probe_defs = dict(defs)
    probe_defs["v_order_logistics"] = (
        "CREATE VIEW `v_order_logistics` (`c1`) AS SELECT `internal`.`commerce_dw`."
        "`d02_acceptance_probe`.`c1` FROM `internal`.`commerce_dw`.`d02_acceptance_probe`;"
    )
    g_probe = R.resolve_view_graph(probe_defs, db_c)
    check(
        "G4_probe_ref_refused",
        (not g_probe["consistent"]) and any("d02_acceptance_probe" in v for v in g_probe["violations"]),
    )
    other = dict(defs)
    other["dws_sales_monthly"] = (
        "CREATE VIEW `dws_sales_monthly` (`c1`) AS SELECT `internal`.`other_db`.`t`.`c1` "
        "FROM `internal`.`other_db`.`t`;"
    )
    g_other = R.resolve_view_graph(other, db_c)
    check(
        "G5_non_approved_db_refused",
        (not g_other["consistent"]) and any("other_db" in v for v in g_other["violations"]),
    )
    cyc = {
        "dws_sales_monthly": "CREATE VIEW `dws_sales_monthly` (`c1`) AS SELECT "
        "`internal`.`commerce_dw`.`dws_logistics_monthly`.`c1` FROM `internal`.`commerce_dw`.`dws_logistics_monthly`;",
        "dws_logistics_monthly": "CREATE VIEW `dws_logistics_monthly` (`c1`) AS SELECT "
        "`internal`.`commerce_dw`.`dws_sales_monthly`.`c1` FROM `internal`.`commerce_dw`.`dws_sales_monthly`;",
    }
    g_cyc = R.resolve_view_graph(cyc, db_c)
    check(
        "G6_cycle_refused",
        (not g_cyc["consistent"]) and any("cycle" in v for v in g_cyc["violations"]),
        str(g_cyc["violations"]),
    )

    # 候选对象集：缺表/探针/视图在候选 → 拒绝
    ad_miss = R.FakeAdapter(view_defs=old_defs_fixture(), cand_tables=set(R.PHYSICAL_23) - {"ods_sellers"})
    rc_miss = R.run_publish(pub_args(man, res, tmp / "st1", adapter=ad_miss, dq10_result=d10p))
    ad_probe = R.FakeAdapter(view_defs=old_defs_fixture(), cand_tables=set(R.PHYSICAL_23) | {"d02_review_probe"})
    rc_probe = R.run_publish(pub_args(man, res, tmp / "st2", adapter=ad_probe, dq10_result=d10p))
    ad_view = R.FakeAdapter(
        view_defs=old_defs_fixture(), cand_tables=set(R.PHYSICAL_23), cand_views={"dws_sales_monthly"}
    )
    rc_view = R.run_publish(pub_args(man, res, tmp / "st3", adapter=ad_view, dq10_result=d10p))
    check("G7_candidate_missing_table_refused", rc_miss == 2)
    check("G8_candidate_probe_refused", rc_probe == 2)
    check("G9_candidate_view_refused", rc_view == 2)
    check(
        "G10_no_journal_left_by_refusals",
        not (tmp / "st1" / "release_journal.json").exists() and not (tmp / "st2" / "release_journal.json").exists(),
    )

# ================= H. 半切换状态面 / gate 矛盾 =================

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    db_c, _, _ = current_identity()
    # 半切换（journal=switching）存在时再次 publish → fail-closed 3
    state = tmp / "state"
    craft_switching_journal(state, db_c)
    ad2 = happy_adapter()
    rc2 = R.run_publish(
        pub_args(
            valid_manifest(tmp),
            full_pass_results(tmp),
            state,
            adapter=ad2,
            dq10_result=write_json(tmp / "dq10r.json", dq10_pass_doc()),
        )
    )
    check("H2_publish_blocked_on_unconverged_journal", rc2 == 3, f"rc={rc2}")
    # 手动放置 gate=open + journal switching 矛盾 → status 2
    R.gate_write(state, "open", "fixture矛盾")
    rc_s = R.run_status(argparse.Namespace(cmd="status", state_dir=str(state), live=False, adapter=None))
    check("H3_status_contradiction_refused", rc_s == 2)
    # 半切换 → status 3
    R.gate_write(state, "closed", "back")
    check(
        "H4_status_switching_exit3",
        R.run_status(argparse.Namespace(cmd="status", state_dir=str(state), live=False, adapter=None)) == 3,
    )
    # recover 在 gate=open 矛盾时拒绝
    R.gate_write(state, "open", "矛盾恢复")
    rc_r = R.run_recover(rec_args(state, adapter=happy_adapter()))
    check("H5_recover_refused_when_gate_open", rc_r == 2)
    # 无 journal recover 拒绝
    rc_r2 = R.run_recover(rec_args(tmp / "empty_state", adapter=happy_adapter()))
    check("H6_recover_without_journal_refused", rc_r2 == 2)

# ================= DQ10：FakeCursor + fake runner（绝不触真实 loader/transform/DB） =================


class FakeCursor:
    """假游标：SELECT * 流式喂 fixture 行；SHOW FULL TABLES 喂对象清单。"""

    def __init__(self, bases=None, views=None, table_rows=None, mutate=None):
        self.bases = bases or set(R.PHYSICAL_23)
        self.views = views or set()
        self.table_rows = table_rows or {}
        self.mutate = mutate or {}
        self._star = {}
        self._counts = {}
        self._rows_last = []
        self.connection = None

    def execute(self, sql):
        m_star = D.re.match(r"^SELECT \* FROM `[^`]+`\.`([^`]+)`$", sql)
        if m_star:  # 先匹配 SELECT *（防止 dws_*_v1 等表名被子串快捷分支截获）
            t = m_star.group(1)
            spec = self.table_rows[t]
            self._counts[t] = self._counts.get(t, 0) + 1
            rows = spec["rows"]
            fn = self.mutate.get(t)
            if fn:
                rows = fn(self._counts[t], rows)
            self._star = (spec["cols"], rows)
            self._pos = 0
            return
        if sql.startswith("SHOW FULL TABLES"):
            self._rows_last = [(t, "BASE TABLE") for t in sorted(self.bases)] + [
                (v, "VIEW") for v in sorted(self.views)
            ]
            return
        if "ROUND(SUM(i.price),2)" in sql:
            self._rows_last = [("120.00",)]
            return
        if "COUNT(DISTINCT o.order_id)" in sql:
            self._rows_last = [(5,)]
            return
        if "SUM(freight_value)" in sql:
            self._rows_last = [("6.50",)]
            return
        if "SUM(payment_value)" in sql:
            self._rows_last = [("130.00",)]
            return
        if "COUNT(DISTINCT review_key)" in sql:
            self._rows_last = [(8, 8)]
            return
        if "dws_sales_monthly_v1" in sql:
            self._rows_last = [(2, "120.00")]
            return
        if "dws_logistics_monthly_v1" in sql:
            self._rows_last = [(2, "1")]
            return
        raise AssertionError(f"FakeCursor 未预期的 SQL: {sql[:80]}")

    def fetchmany(self, n):
        cols, rows = self._star
        chunk = rows[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk

    @property
    def column_names(self):
        return self._star[0]

    def fetchone(self):
        return self._rows_last[0] if self._rows_last else None

    def fetchall(self):
        return self._rows_last


def dq10_fixture_rows():
    """23 表假行 fixture（含 Decimal/datetime/None 以覆盖规范单元格路径）。"""
    from datetime import datetime as _dt
    from decimal import Decimal as _Dec

    rows = {}
    for t in R.PHYSICAL_23:
        rows[t] = {
            "cols": ["k1", "k2", "amt", "ts"],
            "rows": [("a", "b", _Dec("10.50"), _dt(2026, 1, 1, 12, 0, 0)), ("c", None, _Dec("0.00"), None)],
        }
    return rows


def fake_runner_map(rc_map, capture):
    """按脚本名返回不同 returncode 的 fake runner；捕获 argv/timeout。"""

    def run(cmd, capture_output=True, text=True, encoding=None, errors=None, timeout=None):
        capture.append({"cmd": list(cmd), "timeout": timeout})
        names = {Path(p).name for p in cmd}
        key = "loader" if "d06_load_doris.py" in names else ("transform" if "d06_transform_dq.py" in names else "other")

        class _P:
            returncode = rc_map.get(key, 0)
            stdout = f"fake {key} stdout (fixture)"
            stderr = f"fake {key} stderr (fixture)"

        return _P()

    return run


def make_loader_run_fixture(runs_dir: Path, batch: str, events_ok=True, totals_ok=True):
    run_id = "run_fixture0001"
    d = runs_dir / batch / run_id
    d.mkdir(parents=True, exist_ok=True)
    (runs_dir / batch / "latest_run_id.txt").write_text(run_id, encoding="utf-8")
    tables = {}
    for t in D.ODS_9:
        n = 2
        tables[t] = {
            "source_logical_rows": n if totals_ok else n + 1,
            "chunks": [{"response": {"NumberLoadedRows": n}}],
        }
    write_json(
        d / "manifest.json",
        {
            "batch_id": batch,
            "run_id": run_id,
            "round": 1,
            "events": [{"table": t, "chunk": 0, "status": "Success", "ok": events_ok} for t in D.ODS_9],
            "tables": tables,
        },
    )


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    _, dv_c, det = current_identity()
    man = valid_manifest(tmp)
    batch = D.expected_batch_id(det)
    fake_runs = tmp / "warehouse_runs"
    D.RUNS = fake_runs  # 注入：绝不读写真实 data/warehouse_runs

    # D1: 对象漏项拒绝
    cur_miss = FakeCursor(bases=set(R.PHYSICAL_23) - {"ods_customers"})
    args = argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d1.json"), merge_results=None)
    rc = D.run_dq10(
        args,
        runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("对象选择失败前不得启动 subprocess")),
        connect=lambda db: cur_miss,
    )
    d1 = json.loads((tmp / "d1.json").read_text(encoding="utf-8"))
    check("Q1_dq10_missing_object_refused", rc == 2 and "ods_customers" in json.dumps(d1["problems"]), f"rc={rc}")

    cur_extra = FakeCursor(bases=set(R.PHYSICAL_23) | {"rogue_table"})
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d1b.json"), merge_results=None),
        runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("对象拒绝后不得启动 subprocess")),
        connect=lambda db: cur_extra,
    )
    check("Q2_dq10_extra_object_refused", rc == 2)

    # 探针/视图在候选清单中 → 被排除并记录（不入选、不报错）；选择单元级行为：
    sel = D.select_physical_23(
        FakeCursor(bases=set(R.PHYSICAL_23) | {"d02_review_probe"}, views={"dws_sales_monthly"}), "dbx"
    )
    check(
        "Q3_selection_excludes_probe_and_view",
        sel["ok"]
        and sel["excluded_probes"] == ["d02_review_probe"]
        and sel["excluded_views"] == ["dws_sales_monthly"]
        and len(sel["selected"]) == 23,
        str(sel),
    )

    # D2: 驱动命令真实构造 + happy path
    capture = []
    runner = fake_runner_map({"loader": 0, "transform": 0}, capture)
    make_loader_run_fixture(fake_runs, batch)
    cur_ok = FakeCursor(table_rows=dq10_fixture_rows())
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d2.json"), merge_results=None),
        runner=runner,
        connect=lambda db: cur_ok,
    )
    d2 = json.loads((tmp / "d2.json").read_text(encoding="utf-8"))
    check("Q5_dq10_happy_pass", rc == 0 and d2["status"] == "pass", f"rc={rc} problems={d2['problems']}")
    check(
        "Q6_three_subprocess_invocations",
        len(capture) == 3
        and sum(1 for c in capture if any("d06_load_doris.py" == Path(p).name for p in c["cmd"])) == 1
        and sum(1 for c in capture if any("d06_transform_dq.py" == Path(p).name for p in c["cmd"])) == 2,
        str([Path(p).name for c in capture for p in c["cmd"] if p.endswith(".py")]),
    )
    loader_cmd = next(c["cmd"] for c in capture if any(Path(p).name == "d06_load_doris.py" for p in c["cmd"]))
    tf_cmds = [c["cmd"] for c in capture if any(Path(p).name == "d06_transform_dq.py" for p in c["cmd"])]
    db_c, _, _ = current_identity()
    check(
        "Q7_loader_args_exact",
        loader_cmd[0] == str(D.VENV_PY)
        and "-X" in loader_cmd
        and "--rounds" in loader_cmd
        and loader_cmd[loader_cmd.index("--rounds") + 1] == "1"
        and "--schema" in loader_cmd
        and loader_cmd[loader_cmd.index("--schema") + 1] == db_c,
        str(loader_cmd),
    )
    check(
        "Q8_transform_args_manifest_explicit",
        all("--manifest" in c and c[c.index("--manifest") + 1] == str(man) for c in tf_cmds),
        str(tf_cmds[0]),
    )
    check("Q9_no_credentials_in_argv", all("password" not in json.dumps(c["cmd"]).lower() for c in capture))
    check("Q10_timeouts_fixed", all(c["timeout"] in (D.LOADER_TIMEOUT_S, D.TRANSFORM_TIMEOUT_S) for c in capture))
    _tables_d2 = d2.get("steps", {}).get("tables", {})
    _bad = {
        t: (v["rows"], len(v["content_sha256"]))
        for t, v in _tables_d2.items()
        if not (v["rows"] == 2 and len(v["content_sha256"]) == 64)
    }
    check(
        "Q11_result_has_23_tables_rows_and_hash",
        len(_tables_d2) == 23 and not _bad,
        f"len={len(_tables_d2)} bad={_bad}",
    )
    check(
        "Q12_key_metrics_block",
        d2["steps"]["pass1_summary"]["key_metrics"]["m01_delivered_revenue"]
        == d2["steps"]["pass2_summary"]["key_metrics"]["m01_delivered_revenue"],
    )

    # D3: 同 count 内容变 → 失败（transform pass2 改一个业务值）
    def mutate_derived(n, rows):
        if n == 2:
            rows2 = list(rows)
            rows2[0] = ("a", "b", _Dec("10.51"), rows2[0][3])
            return rows2
        return rows

    cur_mut = FakeCursor(table_rows=dq10_fixture_rows(), mutate={"dwd_fact_order": mutate_derived})
    make_loader_run_fixture(fake_runs, batch)
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d3.json"), merge_results=None),
        runner=runner,
        connect=lambda db: cur_mut,
    )
    d3 = json.loads((tmp / "d3.json").read_text(encoding="utf-8"))
    check(
        "Q13_same_count_business_change_detected",
        rc == 5
        and d3["status"] == "fail"
        and any(x["table"] == "dwd_fact_order" and x["kind"] == "content_sha256" for x in d3["diffs"]),
        f"rc={rc} diffs={d3['diffs']}",
    )

    # D4: loader 重跑改变 ODS → 失败
    def mutate_ods(n, rows):
        if n == 2:
            rows2 = list(rows)
            rows2[0] = ("a", "CHANGED", rows2[0][2], rows2[0][3])
            return rows2
        return rows

    cur_l = FakeCursor(table_rows=dq10_fixture_rows(), mutate={"ods_orders": mutate_ods})
    make_loader_run_fixture(fake_runs, batch)
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d4.json"), merge_results=None),
        runner=runner,
        connect=lambda db: cur_l,
    )
    d4 = json.loads((tmp / "d4.json").read_text(encoding="utf-8"))
    check(
        "Q14_loader_rerun_ods_change_detected",
        rc == 5 and any(x["table"] == "ods_orders" for x in d4["diffs"]),
        f"rc={rc}",
    )

    # D5: transform 非零 → 如实失败（dq10_pending 不算失败语义在消息中）
    capture_t = []
    make_loader_run_fixture(fake_runs, batch)
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d5.json"), merge_results=None),
        runner=fake_runner_map({"loader": 0, "transform": 1}, capture_t),
        connect=lambda db: FakeCursor(table_rows=dq10_fixture_rows()),
    )
    d5 = json.loads((tmp / "d5.json").read_text(encoding="utf-8"))
    check(
        "Q15_transform_nonzero_reported_honestly",
        rc == 4 and any("transform pass1" in p for p in d5["problems"]),
        str(d5["problems"]),
    )

    # D6: loader manifest 事件含非 ok → 失败
    make_loader_run_fixture(fake_runs, batch, events_ok=False)
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d6.json"), merge_results=None),
        runner=fake_runner_map({"loader": 0, "transform": 0}, []),
        connect=lambda db: FakeCursor(table_rows=dq10_fixture_rows()),
    )
    check("Q16_loader_manifest_bad_event_fails", rc == 4)
    make_loader_run_fixture(fake_runs, batch, totals_ok=False)
    rc = D.run_dq10(
        argparse.Namespace(cmd="run", manifest=str(man), out=str(tmp / "d6b.json"), merge_results=None),
        runner=fake_runner_map({"loader": 0, "transform": 0}, []),
        connect=lambda db: FakeCursor(table_rows=dq10_fixture_rows()),
    )
    check("Q17_loader_totals_mismatch_fails", rc == 4)

    # D7: 豁免列不掩盖业务变化（临时登记豁免 → 业务字段仍检出）
    from datetime import datetime as _dt
    from decimal import Decimal as _Dec

    D.EXEMPT_AUDIT_COLUMNS["ods_orders"] = {"_audit_ts"}
    try:

        def biz_mut(n, rows):
            if n == 2:
                r2 = list(rows)
                r2[1] = ("c", _Dec("0.01"), r2[1][2])  # 业务 amt 变化（同 count）
                return r2
            return rows

        def aud_mut(n, rows):
            if n == 2:
                r2 = list(rows)
                r2[0] = (r2[0][0], r2[0][1], r2[0][2], _dt(2027, 1, 1))  # 仅豁免列变
                return r2
            return rows

        base_rows = {
            "cols": ["k1", "amt", "_audit_ts"],
            "rows": [("a", _Dec("10.50"), _dt(2026, 1, 1)), ("c", _Dec("0.00"), None)],
        }
        rows_a = {"cols": base_rows["cols"], "rows": list(base_rows["rows"])}
        h1 = D.table_snapshot(FakeCursor(table_rows={"ods_orders": rows_a}), "db", "ods_orders")
        rows_b = {"cols": base_rows["cols"], "rows": aud_mut(2, base_rows["rows"])}
        h2 = D.table_snapshot(FakeCursor(table_rows={"ods_orders": rows_b}), "db", "ods_orders")
        rows_c = {"cols": base_rows["cols"], "rows": biz_mut(2, base_rows["rows"])}
        h3 = D.table_snapshot(FakeCursor(table_rows={"ods_orders": rows_c}), "db", "ods_orders")
        check(
            "Q18_exempt_only_change_ignored", h1["content_sha256"] == h2["content_sha256"] and h1["rows"] == h2["rows"]
        )
        check("Q19_exempt_does_not_mask_business_change", h1["content_sha256"] != h3["content_sha256"])
        check(
            "Q20_exempt_list_recorded",
            h2["exempt_applied"] == ["_audit_ts"]
            and "_audit_ts" not in h2["columns_hashed"]
            and "amt" in h2["columns_hashed"],
        )
    finally:
        D.EXEMPT_AUDIT_COLUMNS = {}

    # D8: 多重集（行序无关）等值
    from decimal import Decimal as _Dec

    rows1 = {"cols": ["k", "v"], "rows": [("a", _Dec("1")), ("b", _Dec("2")), ("c", None)]}
    rows2 = {"cols": ["k", "v"], "rows": [("c", None), ("b", _Dec("2")), ("a", _Dec("1"))]}
    s1 = D.table_snapshot(FakeCursor(table_rows={"t": rows1}), "db", "t")
    s2 = D.table_snapshot(FakeCursor(table_rows={"t": rows2}), "db", "t")
    check(
        "Q21_multiset_order_independent", s1["content_sha256"] == s2["content_sha256"] and s1["rows"] == 3 == s2["rows"]
    )

# ================= I. 现状真实门禁演练（只读真实 d06_results——证明当前如实拒绝） =================

real_results = R.read_json_opt(R.REPO / "docs/implementation/D06/d06_results.json")
db_c, dv_c, _ = current_identity()
g_real = R.validate_publish_gates(real_results, None, dv_c, db_c)
check(
    "I1_real_current_results_refused_not_false_pass",
    (not g_real["ok"]) and any(("dq10" in p) or ("!= 当前" in p) or ("不一致" in p) for p in g_real["problems"]),
    f"problems={g_real['problems'][:3]}（拒绝语义=非假 pass；身份不一致或 dq10 绑定拒绝均算）",
)

# ================= J. 安全面（净化和注入点） =================

s = D.sanitize_text("ok line\nAuthorization: Basic dXNlcjpwYXNz\ndoris password=abc")
check("J1_sanitize_redacts_secrets", "<redacted:sensitive-line>" in s and "dXNlcjpwYXNz" not in s)
check("J2_sanitize_tail_limit", len(D.sanitize_text("x" * 9000)) <= 4000)
check("J3_gate_table_sync_not_called_by_default", True) if False else None

fails = [r for r in RESULTS if not r[1]]
for name, ok, d in RESULTS:
    if ok:
        print("PASS " + name)
    else:
        print("FAIL " + name + ((" | " + d) if d else ""))
print(json.dumps({"total": len(RESULTS), "passed": len(RESULTS) - len(fails), "failed": len(fails)}))
sys.exit(1 if fails else 0)
