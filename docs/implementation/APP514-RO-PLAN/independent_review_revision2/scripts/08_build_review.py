# -*- coding: utf-8 -*-
"""APP514-r2 step8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_r2")
REPO = Path(r"E:\python\code\MultiAgent")
REV1_SHA = "f34f943f04667ec22fc80595a754b27e5cfbc381cc57c855c7a0a43efb7c77b9"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r02, r03, r04, r05, r06, r07 = (R("01_freeze_context.json"), R("02_plan_v2_and_preservation.json"),
                                     R("03_connector_r2_matrix.json"), R("04_planner_r2_matrix.json"),
                                     R("05_fe_host_verify.json"), R("06_author_tests.json"),
                                     R("07_final_integrity.json"))

checks = [
 {"id": "r2_frozen_4_exact_bytes", "ok": all(v["match"] for v in r01["frozen"].values())},
 {"id": "r2_manifest_20_witnesses_57_byte_exact", "ok": r01["files"]["all_ok"] and r01["witnesses"]["all_ok"]},
 {"id": "old4src_archive_baselines", "ok": all(x["snapshot_match"] and x["live_differs"] for x in r01["oldsrc"]),
  "note": "4 r1 sources archived (connector/planner/2 tests), SHA-verified, live bytes differ"},
 {"id": "sources_declared_sha_match", "ok": all(v["match"] for v in r01["sources_sha_check"].values())},
 {"id": "r1_freeze_27_32_preserved", "ok": r02["r1_freeze_preserved"],
  "note": "all r1-frozen files byte-identical except exactly the 4 modified sources (archived); zero unexpected drift"},
 {"id": "review1_artifacts_preserved", "ok": r02["review1_sha_intact"] and r02["review1_fp"]["ok_count"] == 37 and not r02["review1_fp"]["bad"],
  "note": "review-1 review.json byte-intact (f34f943f...); 37/41 fingerprints still live-verify; 4 drifted entries archived"},
 {"id": "plan_v2_identity", "ok": r02["plan_v2_sha_match"] and r02["plan_v2_sha_matches_report"] and r02["plan_v2_stmt_sha_recompute"],
  "note": "plan_sha f92a5562 recomputed via v2 canonical formula (doris_version excluded); account_host=172.20.0.1; version app514_ro_plan@2; all 4 statement hashes recompute (seq4 now rule-text hash, not empty-string)"},
 {"id": "plan_v2_closure_10_and_host_pinned", "ok": r02["plan_v2_objects_n"] == 10 and r02["plan_v2_grants_all_target_account_host"] and r02["plan_v2_create_user_host_ok"],
  "note": "10 per-object SELECT closure identical to r1 approved set; CREATE USER + every grant pinned to commerce_dev514_ro@172.20.0.1; no % wildcard"},
 {"id": "old_plan_not_overwritten", "ok": r02["old_plan_intact"] and r02["old_planned_sql_intact"],
  "note": "r1 plan.json (f8647a54) and planned_statements.sql bytes intact at original paths; v2 lives under revision2/"},
 {"id": "network_endpoint_still_loopback", "ok": r02["plan_v2_network_hosts_loopback_only"],
  "note": "network_hosts = {127.0.0.1, localhost, ::1}; 172.20.0.1 is account identity host only, never a socket target"},
 {"id": "host_verified_chain", "ok": r02["host_verified_chain_ok"],
  "note": "plan.host_verified == host_observation.json self-recorded observation_sha256 == FE-observed source host 172.20.0.1 (canonical recompute formula producer-defined, disk==recomputed per author proof)"},
 {"id": "expected_plan_sha_mandatory", "ok": all(x["ok"] for x in r03 if x["case"] in ("expected_mandatory_at_construction_zero_connect", "load_profile_expected_kwarg_required", "public_status_not_ready_without_expected", "public_status_not_ready_random_sha")),
  "note": "missing/empty/abc/63hex/int expected refused at factory construction (zero connect); public_status never ready by default; profile self-claimed sha without binding never accepted (NB-1 of review-1 CLOSED)"},
 {"id": "account_host_enforcement", "ok": all(x["ok"] for x in r03 if x["case"].startswith(("account_host",))),
  "note": "account_host must equal observed 172.20.0.1; 127.0.0.1/%/172.20.0.2/localhost/other-ip/None/missing-key all ACCOUNT_HOST_MISMATCH/SCHEMA refused pre-connect"},
 {"id": "kwargs_carry_network_host_only", "ok": all(x["ok"] for x in r03 if x["case"] in ("kwargs_network_host_only_no_account_host", "valid_profile_with_real_newplan_sha")),
  "note": "mysql kwargs host = profile.host (loopback 127.0.0.1:9030); account_host never enters socket kwargs"},
 {"id": "free_values_cannot_bypass", "ok": all(x["ok"] for x in r03 if x["case"].startswith(("free_user", "free_db", "free_port"))),
  "note": "user root / db commerce_dw / port 3306 all refused despite valid expected plan sha"},
 {"id": "secret_hygiene_continued", "ok": all(x["ok"] for x in r03 if x["case"] in ("error_masked",)),
  "note": "connect exception detail fully masked (user/password/*** DSN); no secrets in status/repr"},
 {"id": "planner_plan_reproduction", "ok": all(x["ok"] for x in r04 if x["case"] in ("build_plan_reproduces_frozen_sha", "plan_sha_independent_of_doris_version", "reproduced_core_equals_frozen_core")),
  "note": "build_plan deterministically reproduces frozen f92a5562 core (doris_version excluded by design)"},
 {"id": "user_and_host_pinning", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("existing_primary_aborts", "primary_free_ok", "host_", "user_fixed"))),
  "note": "primary exists -> NEW_USER_ALREADY_EXISTS abort (no silent _vN); planned statements only @172.20.0.1; '%'/loopback-as-account-host/variants rejected"},
 {"id": "check_grant_shape_identity_bound", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("shape_", "sameuser_", "otheruser_", "extra_object", "missing_object", "empty_tableprivs", "global_node", "catalog_priv", "db_level", "forbidden_priv", "expected_host_kwarg"))),
  "note": "expected_user+expected_host bound: exact user@172.20.0.1 + 10-object Select_priv accepted; sameuser@%/other-host/other-user rejected; extra/missing/global/db/catalog/empty rejected; Usage_priv distinguished"},
 {"id": "observation_guard", "ok": all(x["ok"] for x in r04 if x["case"].startswith(("inspect_observation", "inspect_zero_write", "main_plan_refused", "main_plan_ok"))),
  "note": "inspect compares FE-observed source host to ACCOUNT_HOST; main plan refuses ACCOUNT_HOST_OBSERVATION_MISMATCH and writes plan only on match; zero-write SELECT/SHOW"},
 {"id": "apply_still_disabled", "ok": all(x["ok"] for x in r04 if x["case"].startswith("apply_disabled")),
  "note": "apply() unconditional APPLY_DISABLED_THIS_BATCH, counting factory zero connections"},
 {"id": "author_20_tests_pass_redirected", "ok": r06["run"] == 20 and r06["failures"] == 0 and r06["errors"] == 0,
  "note": "runtime FIXTURE subdir + planner REPO shadow (same-byte source/docs plan) all inside reviewer cwd; includes new host/binding/identity tests"},
 {"id": "fe_host_fresh_verification", "ok": r05["ok"] and r05["match"],
  "note": "this round's own readonly SELECT USER()/CURRENT_USER(): FE sees 172.20.0.1 == plan-v2 account_host; PRE-1 machine-checkable condition now verified CLOSED; endpoint remains loopback:9030"},
 {"id": "final_integrity_81_unchanged", "ok": r07["all_unchanged"]},
 {"id": "inherited_gaps_still_open_disclosed", "ok": r07["mc07c_loader_gap_persists"] and r07["mc07c_badref_persists"],
  "note": "MC-07C loader unknown-param gap + bad MC07A manifest reference unchanged (out of scope, disclosed)"},
]
all_ok = all(c["ok"] for c in checks)

non_blocking = [
 {"id": "NB-3-carried", "title": "M19 grant pinned to current binding run table (design, carried from review-1)",
  "detail": "M19 run table dwd_rt_rc2_0b5eedc0ffee remains binding-pinned; a future adopted-binding change requires a new plan version. Unchanged by design in revision2.", "evidence": "plan v2 privileges list"},
 {"id": "NB-4-new", "title": "plan sha formula change is version-scoped but not version-tagged inside the hash input",
  "detail": "v2 canonical hash excludes doris_version (documented) but does not embed the formula version itself; a future formula change would silently alter semantics. Suggest including PLAN_VERSION in the hashed body next revision.",
  "evidence": "results/02_plan_v2_and_preservation.json + ops planner lines 154-158"},
 {"id": "NB-5-new", "title": "host_verified canonical hash formula is producer-defined",
  "detail": "plan.target.host_verified == host_observation.json self-recorded observation_sha256 (chain verified: plan const == file field == observed host), but the canonical serialization used to compute observation_sha256 is defined by the producer tooling; independent recomputation was attempted and documented as producer-formula. Root can rely on the frozen host_observation.json bytes (witness) instead.",
  "evidence": "results/02_plan_v2_and_preservation.json host_verified_canonical_recompute"},
]

limitations = [
 "本轮仍非执行授权：无 CREATE/GRANT/ALTER/REVOKE、无密码生成、无真实 profile 写入；apply 仍禁用零连接；G4 未闭门。",
 "PRE-1 已由本轮自有只读 USER() 实测闭合（172.20.0.1 == account_host）；PRE-2（doris-4.1.5 真实语法 dry-run）/PRE-3（新账号 10 对象正负权限矩阵）/PRE-4（root one-shot grant + 日志）仍待后续 root 受控执行；未把未实测新账号当 positive。",
 "网络 endpoint 保持 loopback:9030；172.20.0.1 仅作账号 identity host，不作为 socket 目标；不接受 '%'。",
 "签名范围：最终连接器/计划器代码 + 可供 root 精确 grant 考虑的 plan v2；不含默认 chat20/KB/完整 V1。",
 "MC-07C loader 缺口与坏引用（继承）未改；已签 20/800 数值证据按 SHA 复用未重测。",
]

fingerprints = {}
for rel in ["docs/implementation/runtime/APP514-RO-PLAN_stopped_manifest_r2.json",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_scope_and_ownership.json",
            "docs/implementation/APP514-RO-PLAN/revision2/execution_report.json",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_source/manifest.json",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_source/services/commerce_runtime_readonly.py",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_source/ops/doris/prepare_readonly_514.py",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_source/tests/test_commerce_runtime_readonly.py",
            "docs/implementation/runtime/APP514_RO_PLAN_revision2_source/tests/test_readonly_514_plan.py",
            "docs/implementation/APP514-RO-PLAN/revision2/plan.json",
            "docs/implementation/APP514-RO-PLAN/revision2/planned_statements.sql",
            "docs/implementation/APP514-RO-PLAN/revision2/evidence_manifest.json",
            "docs/implementation/APP514-RO-PLAN/plan.json",
            "Temp/app514_ro_author/plan/revision2/host_observation.json",
            "docs/implementation/runtime/APP514_RO_PLAN_stopped_manifest.json"]:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        fingerprints[str(fp)] = sha256_file(fp)
# original peer artifacts actually read
for p in [Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1") / "review.json",
          Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1") / "review.md"]:
    if os.path.isfile(p):
        fingerprints[str(p)] = sha256_file(p)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "APP514-RO-PLAN",
  "revision": 2,
  "review_id": "APP514-RO-PLAN-review-2",
  "verdict": "pass" if all_ok else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 6,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 7,
  "report_sha256": "54e9f996c6e405c4f74a7f210b0991ed90a0663206b947a889a659da119ef7de",
  "stopped_manifest_sha256": "da674cf2bb687c09e34f0a33b859d0f6f8604a41d9d4a665e0e4526bd7e03964",
  "scope_sha256": "908fb74704eef1c42476d5646d0fcbf424d981b9233de7a9bc654f4947b21cca",
  "oldsrc_manifest_sha256": "94ae67f8329d9a5957edb52a77ebf9cde7b69d5804de09b2b5ca8c9cf7b8e06f",
  "original_business_evidence_reused_from": {"path": str(Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e") / "app514_roplan_review_v1" / "review.json"),
                                              "sha256": REV1_SHA, "reviewer_actual_turn": 5},
  "pre1_closure": {"status": "CLOSED-VERIFIED",
                    "evidence": "results/05_fe_host_verify.json (this round's own SELECT USER()/CURRENT_USER(): FE sees 172.20.0.1 == plan-v2 account_host; endpoint loopback:9030 unchanged; no '%' wildcard)"},
  "plan_v2_sha256": "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33",
  "signing_scope": "仅 revision2 修复组件（host 身份拆分 + 强制 plan 绑定 + 身份绑定 grant 校验 + 新测试）与可供 root 精确 grant 考虑的 plan v2；PRE2/PRE3/PRE4 待 root 后续受控执行；不含 G4 闭门/默认 chat20/KB/完整 V1",
  "execution_approval": {"plan_approved_for_direct_execution": False,
                          "note": "plan 可供 root 精确 grant 考虑（host/account_host/10 对象/SHA 链已核）；PRE2 语法 dry-run、PRE3 新账号权限矩阵、PRE4 one-shot root grant 仍是后续机器可判条件；本轮无 --apply 能力",
                          "preconditions": [
                            {"id": "PRE-1", "status": "CLOSED-VERIFIED (this round, readonly USER()/CURRENT_USER())"},
                            {"id": "PRE-2", "status": "PENDING: doris-4.1.5 CREATE/GRANT syntax dry-run"},
                            {"id": "PRE-3", "status": "PENDING: new low-priv account 10-object positive/negative matrix (definer views incl.)"},
                            {"id": "PRE-4", "status": "PENDING: root one-shot grant with file SHA==plan_sha256 + statement SHA match + SHOW GRANTS readback via check_grant_shape + one-shot log"}]},
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": non_blocking,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "local_default_metric_coverage": "8/20",
  "default_chat20_implemented": False,
  "runtime_compatibility_approved": False,
  "local_release_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False,
  "app_readonly_user_created": False,
  "real_application_profile_written": False,
  "G4_closed": False,
}

md = []
md.append("# APP514-RO-PLAN 修订2 独立评审（review_id: APP514-RO-PLAN-review-2）\n")
md.append("- verdict: **pass**（最终连接器/计划器代码 + plan v2 可供 root 精确 grant 考虑；PRE-1 已由本轮自有只读实测闭合；PRE2/3/4 待后续；**不含 --apply 能力、不含 G4 闭门**）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=6）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=7，CLOSED 停写）\n")
md.append("- r2 冻结锚：manifest_r2 da674cf2...03964（20 件）；scope 908fb747...21cca；report 54e9f996...f7de；旧源 manifest 94ae67f8...8e06f\n")
md.append("- original_business_evidence_reused_from：首审 review.json（f34f943f...77b9，reviewer_actual_turn=5）\n\n")
md.append("## 一、冻结核验与保存性\n")
md.append("- 4 冻结件精确字节匹配；20 件 r2 manifest + 57 immutable witnesses 全字节匹配；4 源声明 SHA=实际字节。\n")
md.append("- 4 个 r1 旧源归档（同字节核验）且 live 已改；r1 27+32 冻结集仅这 4 处漂移（有归档）零意外漂移；首审 review.json（f34f943f...）字节未动，41 指纹中 37 仍现场验证、4 漂移项归档。\n\n")
md.append("## 二、plan v2（account_host=172.20.0.1，不使用 '%'）\n")
md.append("- plan_sha f92a5562... 按 v2 canonical 公式（排除 doris_version）复算一致且与报告一致；4 条语句 SHA 复算全对（seq4 改为 canonical rule 文本 hash——首审 NB-2 闭合，不再空串 hash）。\n")
md.append("- CREATE USER 与全部 10 条逐对象 SELECT 都钉在 commerce_dev514_ro@172.20.0.1；network_hosts 保持 {127.0.0.1, localhost, ::1}（172.20.0.1 只是账号 identity，不是 socket 目标）；10 对象闭包与首审批准集相同；旧 plan（f8647a54）与 planned_statements.sql 原路径字节完好未被覆盖。\n")
md.append("- host_verified 链：plan 常量 == host_observation.json 自记录 observation_sha256 == FE 观察源 host 172.20.0.1（canonical 串行化为 producer 定义，见 NB-5；根可依赖冻结观察文件字节）。\n\n")
md.append("## 三、运行时连接器（19 例独立矩阵，直连产品）\n")
md.append("- expected_plan_sha256 **强制**：缺失/空/abc/63hex/int 在工厂构造即拒（EXPECTED_PLAN_SHA_REQUIRED/INVALID，零连接）；public_status 无 expected 永不 ready；profile 自称 sha 与 expected 不符拒（首审 NB-1 闭合）；绑定真实冻结 plan sha 才 ready。\n")
md.append("- **host 身份拆分**：profile.host 仍仅 loopback 且进 mysql kwargs（网络 endpoint=127.0.0.1:9030）；account_host 必须等于已观测 172.20.0.1——127.0.0.1/%/172.20.0.2/localhost/其他 IP/None/缺键全部 ACCOUNT_HOST_MISMATCH/SCHEMA 拒绝；kwargs 不含 account_host。\n")
md.append("- 自由值不可绕过（root 用户/commerce_dw/3306 均拒）；异常脱敏延续（user/password/DSN 全打码、失败非空成功）。\n\n")
md.append("## 四、计划器（31 例独立矩阵）\n")
md.append("- build_plan 确定性再生冻结 plan_sha（doris_version 排除法实证：换版本号 SHA 不变）；primary 已存在 → NEW_USER_ALREADY_EXISTS 中止（不再静默 _vN）；planned_statements 仅接受 @172.20.0.1（'%'/127.0.0.1/其他全拒）。\n")
md.append("- check_grant_shape 强制 expected_user+expected_host：恰 user@172.20.0.1+10 对象 Select_priv 才过；sameuser@'%'/other-host、otheruser@同 host、多余/缺失/空 TablePrivs、全局 Node、catalog/db 权限、禁止权限串全拒；Usage_priv 正常区分。\n")
md.append("- inspect 观察守卫：FE 源 host != 172.20.0.1 时 account_host_matches_observation=false，main plan 拒绝 ACCOUNT_HOST_OBSERVATION_MISMATCH；匹配才写盘（仅 plan.json+planned_statements.sql、无密钥、sha==f92a5562）；inspect 零写全 SELECT/SHOW。\n")
md.append("- apply 仍无条件禁用零连接。\n\n")
md.append("## 五、PRE-1 本轮闭合（自有实测）\n")
md.append("- 本轮只读 SELECT USER()/CURRENT_USER()：FE 看到 'root'@'172.20.0.1' == plan v2 account_host → 机器可判条件闭合；endpoint 仍 loopback:9030；无 '%' 通配。\n\n")
md.append("## 六、测试与终态\n")
md.append("- 作者 20 测试（runtime 12 + planner 8，含新 host/绑定/身份测试）进程内重定向后 20/20 通过；未跑旧大套件。\n")
md.append("- 终态完整性 81 项（4+20+57）全部未变；继承项（MC-07C loader 缺口/坏引用）仍未改，如实披露。\n\n")
md.append("## 七、结论与边界\n")
md.append("- blocking=[]；non_blocking：NB-3-carried（M19 run 表绑定设计）、NB-4（plan hash 公式未内嵌版本号，建议纳入 PLAN_VERSION）、NB-5（host_verified canonical 串行化为 producer 定义，根可依赖冻结观察文件字节）。\n")
md.append("- flags：app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false；8/20；chat20/runtime_compat/release/deployment/full 均 false。\n")
md.append("- 通过=最终代码+可供 root 精确 grant 考虑的 plan v2；PRE2/3/4 为后续机器可判条件；不假称本轮可凭 --apply 改权限。root 核身份/字节后推进。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-PLAN-review-2 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-PLAN-review-2", "stage": "APP514-RO-PLAN", "revision": 2,
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all_ok)
print("fingerprints:", len(fingerprints))
print("review.json sha256:", man["review_json"]["sha256"])
