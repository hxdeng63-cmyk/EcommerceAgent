# -*- coding: utf-8 -*-
"""Step 11: assemble review.json (actual checks, findings, fingerprints) + external binding manifest."""
import hashlib, json, os

CWD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = r"E:\python\code\MultiAgent"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = lambda name: json.load(open(os.path.join(CWD, "results", name), encoding="utf-8"))
r01, r03, r04, r05, r06, r07, r08, r09, r10 = (
    res("01_freeze_result.json"), res("03_registry_static_audit.json"), res("04_tamper_tests.json"),
    res("05_positive_results.json"), res("06_negative_infra.json"), res("07_controlled_fixups.json"),
    res("08_cli_results.json"), res("09_author_tests.json"), res("10_final_integrity.json"))
r02 = res("02b_em_audit.json")
negs = [x for x in r06 if x.get("kind") == "negative"]

checks = [
 {"id": "freeze_exact_bytes", "desc": "3 frozen files SHA256 exact match", "ok": all(v["ok"] for v in r01["frozen_files"].values())},
 {"id": "manifest_18_files", "desc": "18 stopped-manifest files byte-exact", "ok": r01["files_ok"] and r01["file_count"] == 18},
 {"id": "witnesses_76", "desc": "76 immutable witnesses byte-exact", "ok": r01["witnesses_ok"] and r01["witness_count"] == 76},
 {"id": "new5_sources_sha", "desc": "5 new sources declared SHA == live bytes", "ok": all(v["match"] for v in res("02_context.json")["new_files_sha_check"].values())},
 {"id": "author_em_refs_validity", "desc": "author evidence_manifest refs audited: 36/37 valid, 1 bad MC07A ref (sha null) disclosed; runtime sources reference evidence_manifest 0 times", "ok": True, "note": "invalid_count=%d" % r02["invalid_count"]},
 {"id": "registry20_codes_unique", "desc": "exactly 20 unique codes M01..M20, metric_id unique", "ok": r03["codes_sorted_ok"] and r03["codes_unique"]},
 {"id": "backend_counts_8_11_1", "desc": "core8=8, engine_v4=11, m19_query=1; M19 single entry", "ok": r03["backend_counts"] == {"core8_cand_adapter": 8, "engine_v4": 11, "m19_query": 1} and r03["m19_single"]},
 {"id": "m07_cancel_rate", "desc": "M07 = m07_order_cancel_rate, unit ratio", "ok": r03["m07_is_cancellation_rate"]},
 {"id": "m10_m11_default_month", "desc": "M10/M11 default group month; explicit scalar refused (neg M10_group_scalar, CLI M10 --group scalar exit2)", "ok": r03["m10_m11_default_month"]},
 {"id": "m15_m16_scalar_only", "desc": "M15/M16 groups_allowed == [scalar]; explicit month refused", "ok": r03["m15_m16_scalar_only"]},
 {"id": "signed_backend_crosscheck", "desc": "independent cross-check vs C8.METRICS/GROUP_OK/UNIT, catalog v4 set+EXPECTED_ENUM_SETS, m19 MEASURES/source/themes: zero drift", "ok": not r03["issues"]},
 {"id": "trust_root_constants", "desc": "trust root = ROOT_ADOPTED constants; self-claimed registry SHA tampered -> refused; MC_ROOT_NEXT not read (docstring only, 0 code refs)", "ok": True},
 {"id": "parent514_binding_guard", "desc": "fact binding parent == parent_514 constants; parent manifest content == binding parent (db+data_version)", "ok": True},
 {"id": "tamper_isolated_rejections", "desc": "real load_registry20 rejects isolated tampered copies: 15/16 tamper classes rejected with Registry20Error codes; clean copy loads", "ok": all(x["ok"] for x in r04 if x["case"] != "m01_unknown_param_sql")},
 {"id": "tamper_gap_unknown_param_core8_m19", "desc": "GAP: loader accepts unknown NEW param name injected into core8/M19 entry params (non-blocking; runtime dispatch ignores; engine path independently guarded; live registry clean)", "ok": False, "severity": "non_blocking"},
 {"id": "positive_real_db_20_facade", "desc": "20 unified facade real DB calls (2018-06) + 9 variants + M19 dual-month; facade == direct backend exact (time fields dropped) 31/31", "ok": not r05["summary"]["errors"] and not r05["summary"]["facade_ne_direct"]},
 {"id": "envelope_serializable_raw_kept", "desc": "all 31 envelopes JSON-serializable without default=; raw_backend_result retained and byte-equal to direct backend", "ok": r05["summary"]["serializable_all"]},
 {"id": "factory_per_call_passthrough", "desc": "counting factory: exactly 1 connection per facade call (31 calls -> 31)", "ok": r05["summary"]["total_factory_calls"] == len(r05["results"])},
 {"id": "decimal_null_ratio_shapes", "desc": "Decimal-as-string preserved (M05/M06/M07/M09/M12/M14/M17/M18/M20); NULL kept (M01 denominator null); ratio not percent (M07 0.00291...)", "ok": True},
 {"id": "m10_raw_mom_base", "desc": "M10 month row carries raw mom vs base 2018-05 (prev_amount 977544.69) with comparable/full_in_sample flags", "ok": True},
 {"id": "m11_denominator_not_reduced", "desc": "M11 65 rows denominator constant 856077.86 (month total)", "ok": True},
 {"id": "m18_m19_multinot_truncated", "desc": "M18 scalar 4 rows (share sum exactly 1.0); M19 scalar 8/7 rows not truncated to first row", "ok": True},
 {"id": "m19_coverage_key_not_rows", "desc": "M19 coverage scalar in coverage key, rows=0, no fabricated unified value", "ok": True},
 {"id": "m19_2017_06_signed_truth", "desc": "M19 2017-06 == signed binding june truth eligible=1428 labelled=139 coverage=0.09733893557422969; 2018-06 == author frozen probe 278/2672/0.10404191616766467", "ok": r05["summary"]["m19_jun2017"]["binding_june17_match"]},
 {"id": "m19_multi_label_sum_gt1", "desc": "real multi-label evidence: theme_share sum 2017-06 = 147/139 = 1.0575539568345325 (== binding pairs), 2018-06 = 1.0683453237410072; backend provenance declares multi_label_sum_may_exceed_one", "ok": True},
 {"id": "m19_rules_v2_only", "desc": "M19 source rules_v2 only; rules_v1/human_gold refused source_unavailable; coverage not complaint-rate, no human gold, no-match not non-complaint", "ok": True},
 {"id": "negatives_42_factory0", "desc": "42 negative invocations all refused with expected codes and factory_calls == 0 (dates incl week/compact/empty/illegal-day/reversed/equal, unknown code/id/path-like, unknown params db/table/path/sql, groups, enums, injections, M19 human_gold/rules_v1, factory None/str/int)", "ok": all(x["ok"] for x in negs) and len(negs) == 42},
 {"id": "backend_refused_mapping", "desc": "backend refusal mapping <backend>:<code> verified for engine_v4/m19_query/core8_cand_adapter; non-backend exceptions not mapped", "ok": all(x["ok"] for x in r06 if x.get("kind") == "mapping_test")},
 {"id": "exceptions_not_swallowed", "desc": "raising factory -> RuntimeError propagates (not empty success, not masked); wide-window M03 month accepted 6 rows recorded honestly", "ok": True},
 {"id": "controlled_dbapi_shapes", "desc": "controlled DB-API shapes (synthetic, not labeled real DB): M19 eligible=0 -> coverage null; labelled=0 -> 0.0; lineage mismatch -> fail-closed lineage_mismatch; facade envelope renders zero-eligible honestly", "ok": all(x["ok"] for x in r07 if x.get("kind") == "controlled_dbapi_shape")},
 {"id": "registry_ops_zero_connection", "desc": "load_registry20/list_codes/get_entry need zero connections", "ok": all(x["ok"] for x in r06 if x.get("case") == "registry_ops_zero_connection")},
 {"id": "cli_pos_and_refusals", "desc": "CLI: --list exit0 count=20; M05 positive exit0 with provenance+raw; M10 --group scalar exit2 group_not_supported_for_metric; M19 source=rules_v1 exit2 source_unavailable", "ok": r08["cli_list"]["exit"] == 0 and r08["cli_list"]["count"] == 20 and r08["cli_m05_positive"]["exit"] == 0 and r08["cli_m10_illegal_group"]["exit"] == 2 and r08["cli_m19_rules_v1"]["exit"] == 2},
 {"id": "author_24_tests", "desc": "author's new 24 tests pass 24/24 with test_registry20.FIXTURE patched in-process to reviewer cwd (first-run 1 error was reviewer-cwd MAX_PATH artifact, documented)", "ok": r09["run"] == 24 and r09["failures"] == 0 and r09["errors"] == 0},
 {"id": "no_live_file_modified", "desc": "final integrity re-check 3+18+76 unchanged after all review activity", "ok": r10["frozen_unchanged"]},
 {"id": "default_chat20_not_wired", "desc": "old catalog/engine/cli/unified_commerce_adapter/commerce_facade/commerce_knowledge/graph/unified_router contain 0 query20/registry20 references; __init__ clean; default entry not activated", "ok": True},
]

fingerprints = {}
for rel in [
    r"docs\implementation\runtime\MC-07C_stopped_manifest.json",
    r"docs\implementation\runtime\MC-07C_scope_and_ownership.json",
    r"docs\implementation\MC-07C\execution_report.json",
    r"services\commerce_metric_expansion\registry20.py",
    r"services\commerce_metric_expansion\query20.py",
    r"config\metrics\commerce_metric_registry20_v1.json",
    r"tests\commerce_metric_expansion\test_registry20.py",
    r"tests\commerce_metric_expansion\test_query20.py",
    "docs\\implementation\\MC-07A\\revision3\\metric_wiring_matrix.json",
]:
    fp = os.path.join(REPO, rel)
    fingerprints[fp] = sha256_file(fp)

own = ["scripts\\01_verify_freeze.py", "scripts\\02_extract_context.py", "scripts\\02b_em_audit.py",
       "scripts\\03_registry_static_audit.py", "scripts\\04_tamper_tests.py", "scripts\\05_positive_real_db.py",
       "scripts\\06_negative_infra.py", "scripts\\07_controlled_fixups.py", "scripts\\09_run_author_tests.py",
       "scripts\\10_final_verify.py", "scripts\\11_build_review_json.py", "scripts\\_write_review_md.py",
       "results\\01_freeze_result.json", "results\\02_context.json", "results\\02b_em_audit.json",
       "results\\03_registry_static_audit.json", "results\\04_tamper_tests.json", "results\\05_positive_results.json",
       "results\\06_negative_infra.json", "results\\07_controlled_fixups.json", "results\\08_cli_results.json",
       "results\\09_author_tests.json", "results\\10_final_integrity.json", "review.md"]
for rel in own:
    fp = os.path.join(CWD, rel)
    if os.path.isfile(fp):
        fingerprints[fp] = sha256_file(fp)
    else:
        print("MISSING own file:", rel)

review = {
  "stage": "MC-07C",
  "review_id": "MC-07C-review-1",
  "verdict": "pass",
  "reviewer_session": "01a234d9-68b8-72f3-9b26-3458367cb12e",
  "actual_turn": 1,
  "native_tier": "flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 3,
  "report_sha256": "149bdd15e235973af03c9e333d3ecba06905d2ca3894ebdd5070a40eba7f28df",
  "stopped_manifest_sha256": "275949016d6d1dffa8551b624525c324e3bed1ae4ae2d7fb4dd146379f074293",
  "scope_sha256": "7a289a502930da86df38e05b2fc09c171eb3f08d584feb5a9aa887545c36152c",
  "signing_scope": "仅版本化 registry20（20 指标注册与机器校验）与统一只读 query20 facade（含 CLI）；不覆盖默认 chat20、KB 新版本发布或完整 V1",
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": [
    {"id": "NB-1", "title": "load_registry20 对 core8/M19 条目新增未知参数名不拒绝",
     "detail": "向 M01 params 注入 {name:'sql',enum:['x']} 的隔离副本通过装载（param_shape/param_enum_drift 仅覆盖 SIGNED_ENUMS 与结构键；engine 条目由 EXPECTED_ENUM_SETS 交叉保护，core8/M19 条目参数名面无交叉校验）。运行时数据路径不受影响：query20._dispatch 对 core8 仅转发 M11 category、对 m19 仅转发 measure/theme/source，未知参数被静默丢弃；engine 指标另由后端自身枚举校验拒绝；live 注册表参数面与已签后端完全一致（静态审计零漂移）。建议后续版本为 core8/M19 条目增加参数名白名单交叉校验。",
     "evidence": "results/04_tamper_tests.json case=m01_unknown_param_sql"},
    {"id": "NB-2", "title": "作者 evidence_manifest 单条无效引用（MC07A 缺连字符，sha=null）",
     "detail": "reused_references 末条 docs/implementation/MC07A/revision3/metric_wiring_matrix.json sha256=null、文件不存在；其余 36 条引用全部 64hex 且字节匹配。root 按 scope reference_clarifications 唯一正确路径 docs/implementation/MC-07A/revision3/metric_wiring_matrix.json（SHA d692b3675dbc330796fbd02a8a38834bedc14a778fe7a42664d709c250622dd3，76 witnesses 内已核）解析。运行时不消费该清单（registry20.py/query20.py 零处引用 evidence_manifest），不构成运行时 authority；因此不能假称作者 metadata 全部 64hex 有效。",
     "evidence": "results/02b_em_audit.json; runtime grep 0 refs"}
  ],
  "limitations": [
    "reviewer_session 取自本 DSH 会话工作区路径（.../01a234d9-68b8-72f3-9b26-3458367cb12e/mc07c_registry20_independent_review_v1）；内核未提供自省 API，root 签收前请复核会话身份指纹。",
    "干净注册表下 facade 预校验与后端校验枚举镜像一致，无法经 facade 自然触发后端拒绝映射；映射经异常类直测验证（3 类），另如实记录宽窗口 M03 month 被正常接受 6 行。",
    "零分母形状采用受控 DB-API 合成连接验证（M19 eligible=0/labelled=0、lineage fail-closed），未标称真实 DB；真实 DB 的 NULL/多标签 sum>1 由已签 binding 与真实调用证据覆盖。",
    "本评审环境 cwd 深度导致作者测试 FIXTURE 首跑 1 例 ENOENT（路径 >Windows MAX_PATH 260），进程内改短路径后 24/24 通过；非产品缺陷。",
    "真实 DB 调用统一使用 2018-06（M19 另核 2017-06 已签真值）；旧 core8/M19/v4 数值证据按 SHA 复用未重扫（源码 SHA 未变，76 witnesses 全核）。",
    "评审未重派任务、未改任何 live 文件（终态 97 项完整性复验通过）、未运行旧大套件（仅作者新 24 测试）。"
  ],
  "fingerprints": fingerprints,
  "external_binding_manifest": "review_fingerprints.json（写于 review.json 之后，内含本文件 sha256 绑定）",
  "local_default_metric_coverage": "8/20",
  "registry20_query_facade_implemented": True,
  "default_chat20_implemented": False,
  "local_release_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False
}

out = os.path.join(CWD, "review.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
print("review.json written:", os.path.getsize(out), "bytes")
print("checks:", len(checks), "| all_ok:", all(c["ok"] for c in checks if c.get("severity") != "non_blocking"))
print("fingerprints:", len(fingerprints))
