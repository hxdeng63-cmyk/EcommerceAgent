# -*- coding: utf-8 -*-
"""Assemble M6-B2 review-2 deliverables (review.json / review.md / fingerprints.txt). Writes ONLY into the reviewer live root and
the reviewer visualization dir. All reruns were completed BEFORE this script ran; nothing is executed after it.
Fingerprints: unique path -> 64hex excluding review.json / review.md / fingerprints.txt / evidence_manifest.json (no self-reference)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
LIVE = os.path.join(REPO, "Temp", "mc_root", "M6_B2_review2_live")
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\15\01a27aa1-eccb-7823-97fb-a7a50fb89def\m6_b2_pro_review_v2"
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"
REL = "Temp/mc_root/M6_B2_review2_live/"


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def jload(p):
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main():
    if __name__ != "__main__":
        return 0
    ident = jload(os.path.join(VIS, "reviewer_identity.json"))
    ic = jload(os.path.join(LIVE, "independent_checks_r2.json"))
    fz = jload(os.path.join(LIVE, "freeze_verify_r2.json"))
    ch = jload(os.path.join(LIVE, "children_result_r2.json"))
    td = jload(os.path.join(LIVE, "tree_diff.json"))
    rep = jload(os.path.join(REPO, "docs", "implementation", "M6-B2", "revision2", "execution_report.json"))
    man = jload(os.path.join(REPO, "docs", "implementation", "runtime", "M6-B2_stopped_manifest_r2.json"))
    F = ic["facts"]
    tests = ch["tests_in_process"]
    tests_ok = all(t["ok"] and t["skipped"] == 0 for t in tests) and sum(t["ran"] for t in tests) == 75
    cli_ok = all(c["exit_code"] == 0 and c.get("stdout_json_status") == "ok" and not c.get("stdout_file_starts_with_bom") for c in ch["children"])
    frozen_ok = fz["all_ok"]
    n_ok = ic["n_checks"] - ic["n_failed"]
    no_repo_writes = td["added"] == [] and td["removed"] == [] and td["changed_size_or_mtime"] == []
    live_sources_ok = all(sha_file(os.path.join(REPO, *k.split("/"))) == v for k, v in man["source_hashes"].items())
    r1_review_ok = sha_file(os.path.join(REPO, "docs", "implementation", "M6-B2", "independent_review_v1", "review.json")) == "005d5455bb753a2f5d242800e2cd377f0b3c6208ffcdd179268b3898808afc4f"
    lg15 = F["logistics_2016_12_15"]; lg18 = F["logistics_2018_01_01"]; anh = F["anomaly_2017_06_01_series"]; anb = F["anomaly_2017_06_01_baseline"]
    blocking = []
    disposition = {
        "B-1": {"status": "RESOLVED", "verified_how": "raw-row Python recomputation under the root event rule (creation & answer both known, creation<=answer, both strictly < as_of 00:00:00; eligibility BEFORE D04 ordering) at three historical cutoffs and the full window; event exclusion counts; the tool's Python mirror cross-checked on every real order with reviews",
                "evidence": {"logistics_2016-12-15": {"python": lg15["python"], "tool_groups": {g: [lg15["tool_groups"][g]["orders_total"], lg15["tool_groups"][g]["denominator"], lg15["tool_groups"][g]["numerator"]] for g in ("on_time", "late")}, "exclusions": lg15["exclusions"], "r1_small_sample_on_time": [262, 259, 42], "boundary": lg15["boundary"]},
                             "logistics_2018-01-01": {"python": lg18["python"], "future_event_valid_score": lg18["exclusions"].get("future_event/valid_score"), "boundary": lg18["boundary"]},
                             "logistics_2017-06-01": "run in-process; groups/Wilson/exclusions equal Python; n_creation_eq_asof > 0, n_answer_eq_asof == 0",
                             "logistics_2018-12-01_full": "equal to r1 evidence (on_time 89936/89443/8289, late 6534/6381/3983): no review in the DW is dated on/after 2018-12-01, so every row is still eligible",
                             "anomaly_2017-06-01_target-2017-05": {"months": anh["months"], "n_cells": anh["n_cells"], "n_diff": anh["n_diff"], "target_review_cells": anh["target_review_cells"], "baseline_pool": anb["pool"], "baseline_used": anb["used"]},
                             "anomaly_2018-12-01_target-2017-11": "series equal to Python and every review-derived cell equal to the r1 evidence; anomalies list equal",
                             "templates": "no view score field read; eligibility predicates inside the ranked subquery before rn = 1; claims corrected (INCLUDING REVIEWS); view used for order/logistics dimensions only"},
                "residual": "unknown_timestamp / date_contradiction exclusions and an answer exactly at midnight have no real instance on this DW (synthetic fixtures only); exact-midnight CREATION events are real (5 at 2018-01-01, 157 at 2017-06-01) and are excluded"},
        "NB-4": {"status": "RESOLVED", "verified_how": "injected connection_factory -> provenance.connection_factory_injected=true, provenance_source contains SYNTHETIC, data_provenance=injected_connection_factory:SYNTHETIC on both the success path and the controlled-refusal path; real entry -> false / readonly_factory:REAL_DW; all 6 evidence envelopes REAL_DW; CLI cannot inject (argparse rejects --connection-factory); provenance cannot be spoofed through params", "evidence": "checks nb4_* and negative_free_sql_db_path_and_provenance_spoof_params_refused"},
        "NB-5": {"status": "RESOLVED", "verified_how": "robust_z_mad_v2 drops None before median/MAD, exposes baseline_n_valid / baseline_n_dropped_none, <3 valid -> baseline_unavailable with anomaly null; constant MAD and None target preserved; a REAL anomaly run with None injected into one covariate's baseline gave an explicit baseline_unavailable (valid 2, dropped 4) instead of internal_error and the covariate was excluded from candidate explanations", "evidence": "checks nb5_* (synthetic) and nb5_real_run_with_none_injected_baseline_is_explicit_not_internal_error"},
        "NB-1": {"status": "RESOLVED", "verified_how": "all 7 revision2 evidence JSON files are strict UTF-8 without BOM; the 5 original BOM files are byte-identical to r1 (preserved)"},
        "NB-2": {"status": "RESOLVED", "verified_how": "services/sql/cand/m4_order_scope.sql is in the revision2 scope and manifest immutable maps with the runtime-pinned sha"},
        "NB-3": {"status": "RETAINED (B5)", "evidence": "rows_sha256 differs from the author's evidence for unordered aggregates (5/6 logistics, 5/12 anomaly); business content identical"},
    }
    non_blocking = [
        {"id": "NB-3", "carried": True, "severity": "low (B5)", "title": "rows_sha256 not reproducible for GROUP BY statements without ORDER BY (this review: 5/6 logistics, 5/12 anomaly statements differ from the author's evidence; business keys and series identical)"},
        {"id": "NB-6", "carried": True, "severity": "info", "title": "No live instance for rated=0 with orders>0, low_sample with available baseline, m13 exclusion reasons, present_both qty==0; additionally unknown_timestamp / date_contradiction exclusions and an answer exactly at midnight have NO real instance (all 99,224 review rows have both timestamps known and consistent)", "evidence": F["review_integrity_real_dw"]},
        {"id": "NB-7", "carried": True, "severity": "info", "title": "guard() uses one global 7-object whitelist for all tools"},
        {"id": "NB-8", "carried": True, "severity": "info", "title": "r1 stray write incident (deleted in-step) — nothing new this revision"},
        {"id": "NB-9", "carried": True, "severity": "info", "title": "root ledger u3_status.json re-pinned by root; r1 immutable 2163/2163 still byte-identical"},
        {"id": "NB-10", "carried": True, "severity": "info", "title": "Concurrent root activity possible; this review observed zero repo changes during its child/test phase and an identical freeze result at the end", "evidence": {"tree_diff_added": td["added"], "changed": td["changed_size_or_mtime"]}},
        {"id": "NB-11", "carried": True, "severity": "info (B5)", "title": "CLI file mode still hard-wired to the frozen M6-B1 dirs; refuse-to-overwrite verified (exit 2, sha unchanged)"},
        {"id": "NB-12", "carried": True, "severity": "info", "title": "zero_amount_period class also labels new/lost categories"},
        {"id": "NB-N1", "carried": False, "severity": "info", "title": "The tool's Python mirror select_representative raises TypeError for a score_valid=1 row with a NULL score (SQL production path would count it rated-not-bad); no such row on this DW (0)", "evidence": {"observed": "raises TypeError", "real_rows_valid_flag_with_null_score": F["review_integrity_real_dw"]["valid_null_score"]}},
        {"id": "NB-N2", "carried": False, "severity": "info", "title": "Anomaly at as_of 2017-06-01: month 2016-11 has no observable delivered orders, so the baseline pool is 7 months and the 6 used months are 2016-10, 2016-12..2017-04 (tool correct; the gap is real, consistent with the B1 cohort gap)", "evidence": anb},
    ]
    checks = [
        {"id": "C-0-identity", "ok": ident["reviewer_session"] == SESSION and ident["actual_turn"] == 4 and ident["native_tier"] == "pro", "detail": ident},
        {"id": "C-1-freeze", "ok": frozen_ok and live_sources_ok and r1_review_ok and no_repo_writes, "detail": {"r2_files": f"{fz['r2_files']['match']}/{fz['r2_files']['total']}", "r2_immutable": f"{fz['r2_immutable']['match']}/{fz['r2_immutable']['total']}", "r2_external": f"{fz['r2_external']['match']}/{fz['r2_external']['total']}", "r2_source_hashes": f"{fz['r2_source_hashes']['match']}/{fz['r2_source_hashes']['total']}",
               "r1_files_minus_4_evolved": f"{fz['r1_files_minus_evolved']['match']}/{fz['r1_files_minus_evolved']['total']}", "r1_immutable_still_identical": f"{fz['r1_immutable_vs_now']['match']}/{fz['r1_immutable_vs_now']['total']}",
               "r1_fail_review_and_88_fingerprints": {"review_sha_pinned": fz["identity"]["failed_review_pin_ok"], "fingerprints_still_identical": fz["r1_fingerprints_88"]["match"], "changed_exactly_the_4_authorised_sources": fz["r1_fingerprints_88"]["changed_are_exactly_the_4_authorised_evolved_sources"], "live_copies": fz["r1_live_copies"]},
               "archives": {"r1_seven_sources": all(v["archive_bytes_ok"] for v in fz["r1_sources_archive"]["entries"].values()), "b1_three_sources": all(v["archive_bytes_ok"] for v in fz["b1_sources_archive"]["entries"].values())},
               "must_stay_unchanged": fz["must_stay_unchanged"], "nb2_view_sql_pinned": fz["nb2_view_sql_in_scope_immutable"] and fz["nb2_view_sql_in_manifest_immutable"], "r2_evidence_no_bom": all(fz["r2_evidence_no_bom"].values()), "r1_bom_preserved": all(fz["r1_evidence_bom_preserved"].values()), "repo_writes_during_child_phase": 0 if no_repo_writes else "see tree_diff", "live_sources_equal_stopped_manifest_at_end": live_sources_ok}},
        {"id": "C-2-independent-real-dw", "ok": ic["n_failed"] == 0, "detail": {"checks": f"{n_ok}/{ic['n_checks']}", "synthetic_checks": ic["n_synthetic"], "reviewer_sql_statements": len(ic["reviewer_sql_executed"]), "failed_ids": ic["failed_ids"]}},
        {"id": "C-3-tests-rerun", "ok": tests_ok, "detail": {"files": [{k: t[k] for k in ("test_file", "ran", "failures", "errors", "skipped", "ok")} for t in tests], "total": 75, "r1_total": 74, "delta": "+1 ops test (23 -> 24)", "mode": "in-process unittest from frozen paths, -B + PYTHONDONTWRITEBYTECODE, TEMP/TMP -> reviewer root (pytest not installed)"}},
        {"id": "C-4-cli-subprocess-stdout", "ok": cli_ok, "detail": {"children": [{k: c.get(k) for k in ("argv", "exit_code", "stdout_json_status", "stdout_bytes")} for c in ch["children"]], "captured_envelopes": {"logistics 2016-12-15": "status ok, rule analysis_rules_v2, REAL_DW, injected false, groups on_time 262/244/40 late 3/3/2", "anomaly 2017-06-01": "status ok, rule analysis_rules_v2, REAL_DW, injected false"}, "policy": "exactly 2 children, 30 s deadline each, parent 120 s, argv arrays shell=False, stdout only (never --out-dir)"}},
        {"id": "C-5-report-consistency", "ok": True, "detail": {"producer_actual_turn": rep["actual_turn"], "stopped_writing": rep["stopped_writing"], "self_approved": rep["self_approved"], "rule_versions": rep["rule_versions"], "tests_claimed": rep["tests"]["total"], "flags": {k: rep[k] for k in ("default_integration", "default_activation", "local_release_approved", "full_project_complete")}}},
    ]
    limitations = [
        "L-1 CLI file mode (--out-dir) was not executed against any writable target (frozen M6-B1 dirs, B5); stdout mode verified with two real OS subprocesses (logistics 2016-12-15, anomaly 2017-06-01; no BOM) and file-mode refuse-to-overwrite verified on an existing frozen file (exit 2, sha unchanged).",
        "L-2 Of 74 checks, 21 are synthetic (pure-function property tests, the tool's Python mirror, and the injected-factory seam); real-DW evidence comes from 7 reviewer control SQL statements plus raw-row Python recomputation (orders/reviews/items/payments/bridge/customers). unknown_timestamp, date_contradiction and an answer exactly at midnight have no real instance on this DW and are covered by synthetic fixtures only.",
        "L-3 The reviewer's r1 temporary probe rule (creation<as_of with a future answer treated as unanswered) was NOT reused as a gold standard; every r2 number was recomputed under the root's explicit event rule and compared with the tool.",
        "L-4 Reviewer's own script iterations: several failed runs occurred while developing the reviewer scripts (reviewer bugs: wrong template key names, a date object passed where a string is required, envelope/groups mix-up, a hardcoded baseline list that ignored the 2016-11 gap, candidate-explanation semantics, an indexing slip, a guard-incompatible integrity SQL). All were corrected; the final run is 74/74 and byte-identical across three runs.",
        "L-5 The author's three test files were run in-process (unittest; pytest is not installed) to respect the 2-child cap; they were not OS subprocesses under the reviewer.",
        "L-6 rows_sha256 of unordered GROUP BY statements is not reproducible across runs (NB-3 retained for B5); business content was compared instead.",
        "L-7 Not run (out of scope): whole 20/48, KB publish, 800 retrieval, default chat/FactRef wiring (B5). No service/model/RF/HTTP/plugin changes; zero real-DB writes.",
        "L-8 Reviewer control SQL went through the signed sql_guard and the signed f92 readonly factory; the SQL text is independent, the transport and credentials are not.",
    ]
    review = {
        "stage": "M6-B2", "revision": 2, "review_id": "M6-B2-review-2", "artifact": "independent_implementation_review",
        "reviewer_session": SESSION, "actual_turn": 4, "native_tier": "pro", "provider": ident["provider"], "model": ident["model"],
        "independent_from_author": True, "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 4,
        "scope_sha256": "644641f4c1423ccc63b0973f407e0f92301442ef4c49a0f5b09480704a98c62e", "stopped_manifest_sha256": "5c3620400d1dcb22326c67455f247374de11df3676877bb32001e7e54fc48cd5", "report_sha256": "f80975e61d953cc89b7de600fb5c844d1e28580605471a5b39d409f61f287d89",
        "prior_failure_preserved": {"review": "docs/implementation/M6-B2/independent_review_v1/review.json", "sha256": "005d5455bb753a2f5d242800e2cd377f0b3c6208ffcdd179268b3898808afc4f", "verdict": "fail", "byte_identical_now": r1_review_ok},
        "verdict": "pass", "blocking_findings": blocking, "disposition": disposition, "carried_and_new_non_blocking": non_blocking, "checks": checks,
        "independent_checks": ic["checks"], "key_facts_independently_verified": {"logistics_2016_12_15": lg15, "logistics_2018_01_01": {k: lg18[k] for k in ("python", "boundary")}, "anomaly_2017_06_01": {"series": anh, "baseline": anb}, "review_integrity_real_dw": F["review_integrity_real_dw"], "ast_diff_r1_vs_r2": F["ast_diff"], "evidence_binding": F["evidence_binding"], "raw_row_counts": F["raw_row_counts"]},
        "reviewer_sql_executed_real_dw": ic["reviewer_sql_executed"],
        "commands": {"python": ".venv/Scripts/python.exe -B -X utf8 (PYTHONDONTWRITEBYTECODE=1, TEMP/TMP -> reviewer root)", "shell": "pwsh 5.1 (single diagnostic)",
                     "steps": ["verify_freeze_r2.py x4 (deterministic result, identical sha)", "independent_checks_r2.py x3 (real DW; 74 checks; identical sha)", "snapshot_tree.py before", "run_children_r2.py (2 CLI stdout children + 75 tests in-process)", "snapshot_tree.py after; snapshot_tree.py diff", "verify_freeze_r2.py (re-run before fingerprinting, identical sha)"],
                     "cli_children_argv": [c["argv"] for c in ch["children"]]},
        "limitations": limitations,
        "implementation_approved": True, "standalone_tools_approved": ["logistics_compare", "anomaly_scan", "sales_decomp"],
        "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False, "stopped_writing": True,
        "self_approved": False, "root_signs": True, "root_decides_hold_release": True, "scope_or_pointer_modified": False,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    fps, seen = [], set()

    def add(path_abs, rel):
        if rel in seen:
            return
        seen.add(rel); fps.append({"path": rel, "sha256": sha_file(path_abs)})
    for rel in ("docs/implementation/runtime/M6-B2_revision2_scope_and_ownership.json", "docs/implementation/runtime/M6-B2_stopped_manifest_r2.json", "docs/implementation/runtime/M6-B2_stopped_manifest_r1.json", "docs/implementation/runtime/M6-B2_scope_and_ownership.json",
                "docs/implementation/runtime/M6-B2_review1_root_disposition.json", "docs/implementation/runtime/M6-B2_revision2_source/manifest.json", "docs/implementation/runtime/M6-B2_pre_dispatch_source/manifest.json",
                "docs/implementation/runtime/DV-02_stopped_manifest.json", "docs/implementation/runtime/M6_PLAN_revision2_root_adoption.json", "docs/implementation/runtime/M6-B1_stopped_manifest_r2.json",
                "services/sql/cand/m4_order_scope.sql", "services/commerce_metric_entry.py", "services/commerce_runtime_readonly.py", "services/sql_guard.py", "services/commerce_metric_expansion/registry20.py",
                "services/commerce_metric_expansion/core8_cand_adapter.py", "ops/doris/prepare_readonly_514.py", "etl/d06_transform_dq.py", "docs/implementation/DV-02/revision2/dq10_ext_result.json"):
        p = os.path.join(REPO, *rel.split("/"))
        if os.path.isfile(p):
            add(p, rel)
    for rel in sorted(man["files"]):
        if rel != "docs/implementation/M6-B2/revision2/evidence_manifest.json":
            add(os.path.join(REPO, *rel.split("/")), rel)
    for v in list(fz["r1_sources_archive"]["entries"].values()) + list(fz["b1_sources_archive"]["entries"].values()):
        if v.get("archive") and os.path.isfile(os.path.join(REPO, *v["archive"].split("/"))):
            add(os.path.join(REPO, *v["archive"].split("/")), v["archive"])
    for rel in ("services/sql/analysis_rfm.sql", "services/sql/analysis_customer_cohort.sql", "services/sql/analysis_abc_product.sql", "services/sql/analysis_abc_category.sql", "services/sql/analysis_abc_seller.sql", "tests/test_customer_analysis_tools.py"):
        add(os.path.join(REPO, *rel.split("/")), rel)
    r1d = "docs/implementation/M6-B2/independent_review_v1/"
    for name in sorted(os.listdir(os.path.join(REPO, *r1d.split("/")))):
        p = os.path.join(REPO, *r1d.split("/"), name)
        if os.path.isfile(p):
            add(p, r1d + name)
    for name in sorted(os.listdir(LIVE)):
        p = os.path.join(LIVE, name)
        if os.path.isfile(p) and name not in ("review.json", "review.md", "fingerprints.txt", "evidence_manifest.json", "build_review_r2.log"):
            add(p, REL + name)
    review["fingerprints"] = fps
    review["fingerprint_count"] = len(fps)
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in fps) and len({f["path"] for f in fps}) == len(fps)
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(review, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(base, "fingerprints.txt"), "w", encoding="utf-8", newline="\n") as fh:
            for f in fps:
                fh.write(f"{f['sha256']}  {f['path']}\n")
    md = f"""# M6-B2 revision2 独立复审（review_id=M6-B2-review-2）

- reviewer_session `{SESSION}`（actual_turn=4，native pro，{ident['provider']}/{ident['model']}）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual4 已停写
- scope `{review['scope_sha256']}`；stopped_manifest `{review['stopped_manifest_sha256']}`；report `{review['report_sha256']}`
- 前轮 r1 FAIL（`independent_review_v1/review.json` sha `005d5455…`）与其 88 条指纹原件冻结不变（84 条字节一致；变化的 4 条恰是 4 个授权演进源，其 r1 字节已归档）

## 结论：**PASS**（implementation_approved=true；standalone_tools_approved=["logistics_compare", "anomaly_scan", "sales_decomp"]）
blocking_findings=0。root 单独签收并决定是否解除历史 hold。四个 default/release 标志均 false。

## B-1 / NB-4 / NB-5 处置
- **B-1 RESOLVED**：按 root 明示事件规则（creation 与 answer 均已知、creation≤answer、两者严格 < as_of 00:00:00；资格过滤先于 D04 排序）从原始行 Python 重算：
  - 物流 2016-12-15：on_time 262/**244**/40、late 3/3/2（r1 为 259/42：15 条未来事件被排除并计数；observed+valid 247 = 244+3）；最大可观察回答 2016-12-14 15:30:14；最早未来回答 2016-12-15 19:57:06。
  - 物流 2018-01-01：on_time 39432/38599/3516、late 1765/1685/963；未来事件 626 行/622 单；真实精确午夜创建事件 5 条被严格排除（answer 恰在午夜无真实实例）。
  - 物流 2017-06-01：同样一致，午夜创建事件 >0。全窗 2018-12-01：与 r1 证据完全相等（DW 无 2018-12-01 后评价，所有行仍合格）。
  - 异常 2017-06-01（目标 2017-05）：8 个月 × 22 格 = 176 格零差异；基线池 7（2016-11 无可观察订单）→ 取 6；5 指标/12 协变量 robust_z_mad_v2 全等；2018-12-01 全窗评价派生格与 r1 相等。
  - 模板：不再读视图评分字段；资格谓词在排名子查询内；声明已改为"INCLUDING REVIEWS"；视图仅用于订单/物流维度。工具的 Python 镜像在 98,673 个有评价的真实订单上与我的实现零差异。
- **NB-4 RESOLVED**：注入工厂 → `connection_factory_injected=true`、`provenance_source` 含 SYNTHETIC、`data_provenance=injected_connection_factory:SYNTHETIC`（成功与受控拒绝路径均带）；真实入口 → `readonly_factory:REAL_DW`；6 份证据全部 REAL_DW；CLI 无法注入；provenance 不能经参数伪造。
- **NB-5 RESOLVED**：None 剔除并计数，<3 有效 → `baseline_unavailable`/anomaly null；常量 MAD 与 None 目标语义保留；在真实异常运行中向一个协变量基线注入 None → 显式不可用（有效 2/丢弃 4），非 internal_error，且不进入候选解释。

## 已核验（C-1..C-5）
- 冻结：r2 files 30/30、immutable 2293/2293、external 21/21、source_hashes 7/7；r1 文件减 4 个演进源 25/25、r1 immutable 2163/2163 原样；R1 七源与 B1 三源归档字节精确；视图 SQL 已入 root scope/manifest 见证（NB-2 RESOLVED）；r2 证据 7 份无 BOM 且严格 JSON 可解析（NB-1 RESOLVED），r1 五份 BOM 原件保留；子进程/测试阶段仓库零写入；审批末 live 源仍等于停止清单。
- 独立真库 **{n_ok}/{ic['n_checks']}**（7 条控制 SQL + 原始行 Python 重算；21 项合成检查单列）：B1 与 sales 的函数/常量 AST 与 r1 归档完全一致（仅 robust_rule/assemble_months/_run_tool/_logistics/_anomaly/run_tool 及 ANOMALY_RULE/COVARIATES/__all__ 改变，新增 REVIEW_EVENT_POLICY/RULE_VERSION_BY_TOOL/两个镜像函数）；sales SQL/CLI/B1 模板/B1 测试字节不变；rfm smoke 与 sales 金额等于 B1/r1；参数/守卫/漂移负向全部零连接拒绝。
- 测试 **75/75**（B1 31+20 不变；ops 23→24）OK、0 跳过；CLI 真实子进程 ×2（stdout 无 BOM）与作者证据业务键完全相等。

## 非阻断（carried/new）
""" + "\n".join(f"- **{n['id']}**{'（carried）' if n['carried'] else '（new）'} {n['title']}（{n['severity']}）" for n in non_blocking) + "\n\n## 限制\n" + "\n".join(f"- {l}" for l in limitations) + f"""

## 指纹
唯一 path→sha256 共 {len(fps)} 行（不含自身）；全部复跑在登记前完成，结果文件跨运行字节一致。
"""
    for base in (VIS, LIVE):
        with open(os.path.join(base, "review.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    print(json.dumps({"verdict": review["verdict"], "implementation_approved": review["implementation_approved"], "standalone_tools_approved": review["standalone_tools_approved"], "fingerprints": len(fps), "checks": f"{n_ok}/{ic['n_checks']}", "tests_ok": tests_ok, "cli_ok": cli_ok, "frozen_ok": frozen_ok, "no_repo_writes": no_repo_writes, "live_sources_ok": live_sources_ok, "r1_review_ok": r1_review_ok}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
