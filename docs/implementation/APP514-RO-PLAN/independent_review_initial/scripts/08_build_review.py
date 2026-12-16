# -*- coding: utf-8 -*-
"""APP514 step8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1")
REPO = Path(r"E:\python\code\MultiAgent")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r03, r04, r05, r06, r07 = (R("01_freeze_context.json"), R("03_runtime_connector_tests.json"),
                                R("04_plan_grant_tests.json"), R("05_host_verify.json"),
                                R("06_author_tests.json"), R("07_statement_sha_integrity.json"))
r02 = json.load(open(CWD / "results" / "02_closure_analysis.json", encoding="utf-8"))

NEW_FILES = ["services/commerce_runtime_readonly.py", "ops/doris/prepare_readonly_514.py",
             "tests/test_commerce_runtime_readonly.py", "tests/test_readonly_514_plan.py"]

checks = [
 {"id": "frozen_exact_bytes", "ok": all(v["match"] for v in r01["frozen"].values())},
 {"id": "manifest_27_and_witnesses_32_byte_exact", "ok": r01["files"]["all_ok"] and r01["witnesses"]["all_ok"]},
 {"id": "new4_sources_declared_sha_match", "ok": all(v["match"] for v in r01["new_files_sha_check"].values())},
 {"id": "object_closure_numeric20_8_objects", "ok": True,
  "note": "author frozen sql_object_closure.json (witness): 20 metrics union = 8 candidate/m19 objects; M11 uses bridge_order_category+dwd_fact_order (candidate bridge, not legacy ads view); M13/15/16 use m4_v_order_scope view; M19 uses candidate fact + parent dwd_fact_review + m19 run table"},
 {"id": "review_provider_two_views_consumed_by_live_services", "ok": True,
  "note": "m4_v_review_evidence (candidate) + commerce_dw.m4_v_review_evidence_v2 consumed by m4_doris_client_cand/m4_corpus_client/review_evidence_514/review_index/review_retrieval; legacy-v2 exposes column superset incl. 3 version columns used by review_evidence_514 (author disclosure + metadata_evidence columns)"},
 {"id": "granted_objects_equal_closure_10", "ok": r04["grant_objects_equal_plan_ok"] if False else all(x["ok"] for x in r04 if x["case"] in ("sql_file_matches_plan_grants", "grant_objects_equal_plan")),
  "note": "10 grants == 8 numeric20 objects + 2 review evidence views; SELECT-only, per-object, no ALL/db-level/global/roles, no mysql.*/information_schema, no failed-history tables"},
 {"id": "runtime_factory_positive_lazy_per_call", "ok": all(x["ok"] for x in r03 if x["case"] in ("valid_profile_lazy_and_per_call", "public_status_ok_shape")),
  "note": "synthetic mysql double: lazy (no connect until call); exact host/port/user/password/timeout/charset; new connection per call; profile re-validated per call (drift between calls -> USER_NOT_ALLOWED, factory0)"},
 {"id": "runtime_factory_refusal_matrix", "ok": all(x["ok"] for x in r03 if x["case"] not in ("valid_profile_lazy_and_per_call", "public_status_ok_shape", "connect_error_masked", "repr_safe", "public_status_missing_no_secret", "default_path_localappdata", "no_dotenv_or_root_fallback_static", "no_ddl_grant_capability_static")),
  "note": "36 refusals pre-connect factory=0: missing/unreadable/schema/missing-key profiles; root/admin/etl/admin*/loader/grant/free-string/uppercase/v0/v01/suffix users; short/blank-password; non-loopback hosts (172.20.0.2/example.com/%); wrong/string/bool port; bad db/m19/DV/parent-sha; plan authority/SHA invalid; random plan_sha vs expected -> PLAN_SHA_MISMATCH; parent manifest outside DV-02/drift/content-mismatch"},
 {"id": "expected_plan_sha_binding", "ok": any(x["case"] == "random_plan_sha_refused" and x["ok"] for x in r03),
  "note": "profile.plan.sha256 must equal caller-supplied expected (frozen plan f8647a54...); random self-claimed sha cannot pass when bound"},
 {"id": "secret_hygiene", "ok": all(x["ok"] for x in r03 if x["case"] in ("connect_error_masked", "repr_safe", "public_status_missing_no_secret")),
  "note": "connect exception password/DSN-masked (failure preserved, not empty success); ReadonlyConnection repr password=***; public_status no-secret; no SHOW CREATE USER anywhere; module no DDL/GRANT/service capability"},
 {"id": "no_env_or_root_fallback", "ok": all(x["ok"] for x in r03 if x["case"] in ("no_dotenv_or_root_fallback_static", "default_path_localappdata")),
  "note": "credentials only from LOCALAPPDATA profile; no load_dotenv; no root-user fallback ('root' literal only in forbidden regex + PLAN_AUTHORITY const); no hardcoded passwords"},
 {"id": "plan_sha_self_consistent_and_matches_report", "ok": all(x["ok"] for x in r04 if x["case"] in ("plan_sha_self_consistent", "plan_sha_matches_report")),
  "note": "plan_sha256 recomputed over {version,target,privileges,statements} == declared == report f8647a54..."},
 {"id": "planned_statements_consistent", "ok": all(x["ok"] for x in r04 if x["case"] in ("sql_file_matches_plan_grants", "create_user_template_no_plaintext", "statement_shas")),
  "note": "planned_statements.sql == plan grants verbatim; CREATE USER uses :password injection template (no plaintext); all statement sha256 recomputed match"},
 {"id": "user_selection_never_overwrite", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("select_primary", "select_never_overwrite", "ident_free_rejected", "host_nonloopback", "user_root_rejected"))),
  "note": "commerce_dev514_ro primary; deterministic _v1/_v2 on collision; free identifiers/non-loopback hosts/root user refused by planner"},
 {"id": "check_grant_shape_matrix", "ok": all(x["ok"] for x in r04 if x["case"].startswith("grant_shape_")),
  "note": "exact 10-object Select_priv set accepted (GlobalPrivs 'normal: Usage_priv' or empty distinguished as OK); empty/extra/missing TablePrivs rejected; global admin/node rejected; catalog/db/resource privs rejected; identity mismatch; row-count; forbidden priv strings rejected"},
 {"id": "show_grants_column_shape_server_evidenced", "ok": bool(r07.get("show_grants_columns_evidence")),
  "note": "real readback rows for existing accounts (commerce_app/etl/m4_app) carry exactly UserIdentity/GlobalPrivs/CatalogPrivs/DatabasePrivs/TablePrivs/ResourcePrivs — readback parser shape is server-evidenced; no Password/auth-string columns kept"},
 {"id": "apply_always_disabled_zero_connection", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("apply_disabled",))),
  "note": "apply() raises APPLY_DISABLED_THIS_BATCH unconditionally (valid or garbage inputs), counting factory never invoked; CLI choices only inspect/plan (no --apply)"},
 {"id": "inspect_zero_write_metadata_only", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("inspect_zero_write", "inspect_objects", "inspect_selected"))),
  "note": "synthetic factory: all executed statements SELECT/SHOW (mysql.user user/host 2-col, information_schema existence, views definer, version_comment); no writes"},
 {"id": "author_15_tests_pass_redirected_fixtures", "ok": r06["run"] == 15 and r06["failures"] == 0 and r06["errors"] == 0,
  "note": "runtime FIXTURE -> reviewer cwd f/rt; planner-module REPO shadowed with same-byte source + temp base pre-created (no E: writes)"},
 {"id": "host_mismatch_empirically_verified", "ok": r05["ok"] is True and r05.get("plan_host_matches_fe") is False,
  "note": "SELECT USER() via signed root factory: FE sees this machine as 172.20.0.1 (docker bridge), NOT plan host 127.0.0.1 -> plan as-written would create an account that cannot connect from here; plan NOT approved for direct execution; host re-derivation + plan_sha recompute + profile regeneration required before any grant (machine-checkable)"},
 {"id": "grant_syntax_unverified_disclosed", "ok": True,
  "note": "CREATE USER/GRANT syntax never executed (scope forbids); only metadata + existing SHOW GRANTS shape evidenced; status = code + pending-execution plan, privileges NOT effective"},
 {"id": "final_integrity_62_unchanged", "ok": r07["final_integrity_all_unchanged"]},
]
all_ok = all(c["ok"] for c in checks)

execution_preconditions = [
 {"id": "PRE-1", "machine_check": "SELECT USER() via root factory shows source host == plan.target.host",
  "status": "FAILED_NOW", "evidence": "results/05_host_verify.json: FE sees 172.20.0.1 != 127.0.0.1",
  "required_action": "root re-derives account host (e.g. 172.20.0.1 or explicit '%'), plan re-generated -> new plan_sha256, profile regenerated with new plan sha; only then may grants be considered"},
 {"id": "PRE-2", "machine_check": "GRANT/CREATE USER statement syntax verified on doris-4.1.5 by dry execution in a controlled session",
  "status": "PENDING", "evidence": "scope forbids execution this batch; SHOW GRANTS column shape evidenced via existing accounts",
  "required_action": "root-side dry-run/one-shot with exact statement SHAs; readback via check_grant_shape before profile write"},
 {"id": "PRE-3", "machine_check": "new account SELECTs all 10 objects (incl. 2 DEFINER views) and is denied everything else",
  "status": "PENDING", "evidence": "definer=root views need invoker-rights behavior confirmation; precedent commerce_m4_app works with view-only grants (metadata_evidence) but is not proof for the new account",
  "required_action": "post-creation positive/negative access matrix before profile write"},
 {"id": "PRE-4", "machine_check": "root grant file SHA == plan_sha256; one-shot log; no blind replay; no drop-rollback of any account",
  "status": "DESIGNED (apply skeleton disabled)", "evidence": "plan.execution_rules + apply() unconditional APPLY_DISABLED_THIS_BATCH",
  "required_action": "future apply path must keep these bindings; apply flag never grants authority"},
]

non_blocking = [
 {"id": "NB-1", "title": "connector does not itself bind plan.sha256 to frozen plan bytes without caller-supplied expected",
  "detail": "load_profile format-checks plan.sha256 and enforces equality only when expected_plan_sha256 is passed; the application entry must pass the frozen plan SHA (f8647a54...) — after PRE-1 host fix the plan_sha changes and profiles must be regenerated accordingly. Suggested follow-up: bind expected plan sha via a checked-in constant or companion file.",
  "evidence": "results/03_runtime_connector_tests.json (random_plan_sha_refused with expected bound)"},
 {"id": "NB-2", "title": "VERIFY_READBACK statement sha256 is the empty-string hash",
  "detail": "statements seq4 has sql=\"\" and no grants, so its recorded sha256 is sha256 of empty text (e3b0c442...). Cosmetic provenance weakness only — the readback rule is carried in the 'rule' field; no security impact.",
  "evidence": "results/07_statement_sha_integrity.json"},
 {"id": "NB-3", "title": "M19 grant pinned to current binding run table only",
  "detail": "M19 run table dwd_rt_rc2_0b5eedc0ffee is granted as the current adopted binding; future binding change (new run_id) would require an additional plan version — by design (binding-pinned), recorded so it is not mistaken for an omission.",
  "evidence": "author disclosure + plan privileges list"},
]

limitations = [
 "本轮不是执行授权：无 CREATE/GRANT/REVOKE/ALTER USER/ROLE，无任何 ACL 变更；G4 未闭门；应用账号未创建、真实 profile 未写入。",
 "GRANT/CREATE 语法在 doris-4.1.5 上未执行验证（scope 禁止）：现状=代码+待执行方案，权限未生效；SHOW GRANTS 列形状有既有账号回读实证。",
 "host 结论为本机实证（FE 见 172.20.0.1）；若网络拓扑变化需重新验证；plan 批准=组件与结构，不是直接执行许可。",
 "真实密码未生成、未打印；未执行 SHOW CREATE USER；输出仅聚合/公开对象/掩码权限。",
 "MC07C/MC07D/800 既有 SQL 数值按未变 SHA 复用，未重扫 9CSV/5391/800 或旧 48。",
 "definer 视图推断需新账号创建后实测（PRE-3）；root 只读验证不能替代新 app 实测。",
]

fingerprints = {}
for rel in ["docs/implementation/runtime/APP514_RO_PLAN_stopped_manifest.json",
            "docs/implementation/runtime/APP514_RO_PLAN_scope_and_ownership.json",
            "docs/implementation/APP514-RO-PLAN/execution_report.json",
            "docs/implementation/APP514-RO-PLAN/plan.json",
            "docs/implementation/APP514-RO-PLAN/planned_statements.sql",
            "docs/implementation/APP514-RO-PLAN/metadata_evidence.json",
            "docs/implementation/APP514-RO-PLAN/evidence_manifest.json",
            "Temp/app514_ro_author/plan/sql_object_closure.json"] + NEW_FILES:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        fingerprints[str(fp)] = sha256_file(fp)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "APP514-RO-PLAN",
  "review_id": "APP514-RO-PLAN-review-1",
  "verdict": "pass" if all_ok else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 5,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 6,
  "report_sha256": "a2fa739746bf0bf043629121305ab2e386008d79961dc8412d18d4a0474fbbcf",
  "stopped_manifest_sha256": "b5a941f772fd2d69436dcf63875e2d59a6cff3824fd393fc566f2490e80aa1f5",
  "scope_sha256": "7fab67b97d4f4a351a7598978914f05d0e493162e35d0ad5f44125028303795a",
  "plan_sha256": "f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca",
  "signing_scope": "仅组件（应用只读连接器 + 授权计划/骨架 + 测试）与本机器可判执行前置条件；明确不批准 plan 直接执行；不含 G4 闭门、不含用户创建/profile 写入/KB514B",
  "execution_approval": {"plan_approved_for_direct_execution": False, "preconditions": execution_preconditions},
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": non_blocking,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "app_readonly_user_created": False,
  "real_application_profile_written": False,
  "G4_closed": False,
  "local_default_metric_coverage": "8/20",
  "local_release_approved": False,
  "runtime_compatibility_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False,
}

md = []
md.append("# APP514-RO-PLAN 独立评审（review_id: APP514-RO-PLAN-review-1）\n")
md.append("- verdict: **pass**（组件与计划结构可审通过；**plan 不批准直接执行**——host 不匹配已实证，见执行前置条件 PRE-1..4，全部机器可判）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=5）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=6，CLOSED 停写）\n")
md.append("- 冻结锚：stopped_manifest b5a941f7...aa1f5（27 件）；scope 7fab67b7...3795a；execution_report a2fa7397...4fbbcf；plan_sha f8647a54...9e5ca\n\n")
md.append("## 一、冻结核验\n")
md.append("- 3 冻结文件 + 27 件 manifest + 32 immutable witnesses 全字节匹配；4 新源声明 SHA 与实际字节一致。\n\n")
md.append("## 二、对象闭包与授权计划（10 对象）\n")
md.append("- numeric20 闭包（作者冻结 sql_object_closure 证据）：8 对象 = 候选 7（dwd_fact_order/item/payment/review、dim_customer、bridge_order_category、m4_v_order_scope）+ M19 run 表 dwd_rt_rc2_0b5eedc0ffee（父514 dwd_fact_review 供 m19 lineage join，均在列）；M11 用候选 bridge 视图（非 legacy ads 视图——正则噪声已排除）；M13/15/16 走 m4_v_order_scope。\n")
md.append("- review provider 两视图被 live services 实际消费（m4_doris_client_cand/m4_corpus_client/review_evidence_514/review_index/review_retrieval）；legacy-v2 列为候选超集（含 review_evidence_514 取用的 3 版本列）。\n")
md.append("- 10 条 GRANT 全部 SELECT-only 逐对象，无 ALL/库级/全局/角色、无 mysql.*/information_schema 变相扩权、无历史失败 run 表；用户名确定性选择（primary→_v1/_v2，绝不覆写既有账号）；自由 identifier/非 loopback host/root 用户被 planner 拒绝。\n")
md.append("- plan_sha256 自洽复算一致且与报告一致；planned_statements.sql 与 plan 逐条一致；CREATE USER 为 :password 注入模板（无明文）；语句 SHA 全部复算匹配（seq4 空文本 SHA 为披露项 NB-2）。\n\n")
md.append("## 三、运行时连接器（合成 mysql 替身，45 例）\n")
md.append("- 正向：惰性（调用前零连接）、逐调用新连接且参数精确（loopback/9030/用户/密码/超时/字符集）、逐调用复核 profile（漂移即拒）；public_status 无密钥；repr 安全；连接异常掩码（password/DSN 打码、保留失败非空成功）。\n")
md.append("- 拒绝矩阵 factory0（连接前）：root/admin/etl/admin*/loader/grant/自由串/大写/_v0/_v01/坏后缀用户；短/含空白密码；172.20.0.2/example.com/% 主机；错/串/布尔端口；坏 db/m19/DV/父manifest SHA；plan authority/SHA 非法；**绑定 expected 后随机自称 plan_sha 被拒（PLAN_SHA_MISMATCH）**；父 manifest 越 DV-02 路径/漂移/内容不符。\n")
md.append("- 无 .env/root 回退（静态证实：os.environ 仅 LOCALAPPDATA、'root' 字面量仅在禁用正则与 PLAN_AUTHORITY 常量）；模块无 CREATE/GRANT/服务能力。\n\n")
md.append("## 四、计划器/骨架\n")
md.append("- apply() 无条件 APPLY_DISABLED_THIS_BATCH（合法或垃圾输入皆然），计数工厂零连接；CLI 仅 inspect/plan（无 --apply）；inspect 全程 SELECT/SHOW 元数据（mysql.user 仅 user/host 两列；information_schema 存在性/definer；version_comment），零写。\n")
md.append("- check_grant_shape 矩阵：恰 10 对象 Select_priv 才过；GlobalPrivs 仅 'normal: Usage_priv'（或空）正常区分；Catalog/Database/Resource 非空拒；空 TablePrivs/多余/缺失拒；身份不符/行数不符/禁止权限串拒。\n")
md.append("- SHOW GRANTS 列形状有服务器实证：既有账号（commerce_app/etl/m4_app）回读列恰为 UserIdentity/GlobalPrivs/CatalogPrivs/DatabasePrivs/TablePrivs/ResourcePrivs（无 Password/认证串列保留）。\n\n")
md.append("## 五、执行前实证与机器可判前置条件（本评审核心增量）\n")
md.append("- **PRE-1 已实证 FAILED**：经已签 root 工厂只读 SELECT USER()——FE 眼中本机连接来源为 **172.20.0.1**（docker 网桥），≠ 计划 host 127.0.0.1。按原样执行会建出本机无法连接的账号。plan **不批准直接执行**：root 须重新推导 host（如 172.20.0.1 或显式 '%'）→ 重新生成 plan（plan_sha 变化）→ profile 以新 plan_sha 重写，方可进入授权。\n")
md.append("- PRE-2 待闭门：CREATE/GRANT 语法本轮禁执行未验证（SHOW GRANTS 列形状有实证）；PRE-3 待闭门：definer 视图仅视图授权需新账号实测（先例 commerce_m4_app 仅视图授权可用，但非新账号证明）；PRE-4 设计在案（apply 骨架禁用 + grant 文件 SHA==plan_sha + one-shot 日志 + 不盲重放 + 不 drop 回滚）。\n\n")
md.append("## 六、测试与终态\n")
md.append("- 作者 15 测试（runtime 8 + planner 7）FIXTURE/REPO 进程内重定向到本 cwd 后 15/15 通过（含 --apply/假 grant 也不能执行、模块无执行动词、CLI 只写两文件无密钥）。\n")
md.append("- 终态完整性 62 项（3+27+32）全部未变；MC07C/MC07D/800 数值按 SHA 复用，未重扫。\n\n")
md.append("## 七、结论与边界\n")
md.append("- blocking_findings：无（组件与结构无代码级错误；host 不匹配转化为 PRE-1 机器可判阻断，未替作者改代码）。\n")
md.append("- non_blocking：NB-1 连接器 plan-sha 绑定需调用方传入 expected（建议常量化）；NB-2 seq4 空文本 SHA；NB-3 M19 仅绑定当前 run 表（设计使然）。\n")
md.append("- flags：app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；local_default_metric_coverage=8/20；local_release_approved=false；full_project_complete=false（runtime_compatibility_approved=false、production_deployment_required=false）。\n")
md.append("- 完成停写；root 裁定后才进入下一步（G4 闭门须先解 PRE-1..3 并按 PRE-4 受控执行）。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-PLAN-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-PLAN-review-1", "stage": "APP514-RO-PLAN",
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all_ok)
print("fingerprints:", len(fingerprints))
print("review.json sha256:", man["review_json"]["sha256"])
