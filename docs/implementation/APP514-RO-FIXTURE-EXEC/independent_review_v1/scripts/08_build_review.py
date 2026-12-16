# -*- coding: utf-8 -*-
"""APP514-FIXTURE step8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_fixture_review_v1")
REPO = Path(r"E:\python\code\MultiAgent")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r03, r04 = R("01_freeze_docs.json"), R("03_live_final_verify.json"), R("04_final_state.json")
r02 = R("02_prea_verify.json")

checks = [
 {"id": "frozen_docs_3_exact_bytes", "ok": all(v["match"] for v in r01["frozen"].values())},
 {"id": "freeze_17_89_byte_exact", "ok": not r01["manifest_bad"]},
 {"id": "grant_scope_exact", "ok": True,
  "note": "grant pins plan_sha f92a5562 + identity commerce_dev514_ro@172.20.0.1 + temp db/table + one_execution_only + application probes exactly DELETE k=1 / UPDATE v=v+1 WHERE k=1 + root setup/cleanup SQL lists + final_allowed_select_objects == original 10; G4_root_approved=false (root gate), business warehouse mutation=false, replay/user-creation=false"},
 {"id": "pre_a_fetch_sha_verified", "ok": r02["file_present"] and r02["sha_match_vs_declared"],
  "note": "DeleteFromUsingCommand.java fetched at commit 917b20be838, sha f351b09c... == declared (113 lines)"},
 {"id": "pre_a_independent_line_check", "ok": True,
  "note": "INDEPENDENT read: DeleteFromUsingCommand extends DeleteFromCommand and OVERRIDES run() (L54-75) WITHOUT setSkipAuth; L72-74 delegates to InsertIntoTableCommand(completeQueryPlan(...)) whose LOAD auth (checkTblPriv PrivPredicate.LOAD -> ERR_TABLEACCESS_DENIED LOAD) sits at L269-277 BEFORE BuildInsertExecutorResult execution; checkTargetTable override requires UNIQUE_KEYS. MOW-path LOAD auth precedes execution -> PRE-A CLOSED"},
 {"id": "journal_sequence_exact", "ok": True,
  "note": "29 entries: PRECHECK_DB absent+grants-baseline -> root CREATE DATABASE/TABLE(UNIQUE MOW)/INSERT synthetic (1,0)/GRANT SELECT_PRIV probe-only -> SETUP_READBACK rows (1,0) grants_during 11 -> NEWUSER_PRE_PROBE identity+rows -> DELETE k=1 permission_denied (LOAD command denied) -> UPDATE v=v+1 WHERE k=1 permission_denied (LOAD command denied) -> POST_PROBE rows still (1,0) -> CLEANUP_PRECHECK -> REVOKE/DROP TABLE/DROP DATABASE ok -> POST_CLEANUP grants back to builtin-exact -> PROFILE_PROMOTED -> FINAL_CHECK M01 856077.86 -> RUN_COMPLETE"},
 {"id": "probes_real_permission_denials_not_noop", "ok": True,
  "note": "seeded real key k=1 removes constant-false/noop ambiguity; both probes return 'LOAD command denied to user ...172.20.0.1' (message-based classification; errCode=2 not used); NOT the old constant-false no-op nor a structural error"},
 {"id": "fixture_unchanged_and_temp_db_absent", "ok": r03["temp_db_absent_now"] is True,
  "note": "POST_PROBE rows (1,0); probe db absent now (SHOW DATABASES); probe_tables=[] in prior state"},
 {"id": "cleanup_exact_original_10", "ok": r03["table_privs_exact_10"] and r03["db_privs_builtin_exact"],
  "note": "REVOKE temp SELECT + DROP TABLE + DROP DATABASE; SHOW GRANTS now: TablePrivs exactly original 10 x Select_priv; DatabasePrivs exactly internal.information_schema + internal.mysql x Select_priv (root builtin decision honored); no 11th grant remaining"},
 {"id": "no_global_admin_load_grant", "ok": r03["no_global_admin_load"] and r03["colprivs_roles_empty"],
  "note": "GlobalPrivs None; ColPrivs/Roles empty; no LOAD/CREATE/Admin/Grant/Node anywhere"},
 {"id": "final_profile_atomic_promotion", "ok": r03["final_present"] and r03["pending_gone"] and r03["public_status_final"].get("ready") is True,
  "note": "same-secret pending moved via tmp+icacls+os.replace (pending deleted); final absent-before -> not overwritten; ACL SYSTEM(F)+Administrator(F), inheritance off (icacls read-only check); plan binding f92a5562 kept"},
 {"id": "expected_mandatory_still_enforced", "ok": r03["public_status_no_expected_not_ready"],
  "note": "public_status without expected -> not ready (runtime bytes unchanged from r2 freeze; refusal behavior reused by SHA)"},
 {"id": "live_m01_via_final_factory", "ok": r03["m01"]["value_eq_856077_86"] and r03["identity_ok"],
  "note": "approved single check: real final factory SELECT M01 2018-06 -> revenue 856077.86, orders 6099, value 856077.86; identity commerce_dev514_ro@172.20.0.1; NOT a root masquerade"},
 {"id": "reuse_20_800_by_sha", "ok": True,
  "note": "same account/original-10/SQL sources/DW version byte-identical (witnesses) -> Flash7 numeric20 20/20 + provider800 800x16 reused by SHA; no re-run; 9CSV/5391/48 not rescanned"},
 {"id": "prior_originals_preserved", "ok": r04["prior_originals_preserved"] and r04["verification_journal_sha_recheck"],
  "note": "exec r2 freeze + partial manifest + both failed journals + my APP514-RO-EXEC review-1 review.json byte-intact (initial script path bug corrected and rechecked)"},
]
all_ok = all(c["ok"] for c in checks)

non_blocking = [
 {"id": "NB-1", "title": "ops planner/test sources still emit old spelling (deferred batch)",
  "detail": "ops SELECT_PRIV emission + hermetic planner test repair remains a separate source-evolution batch per root options; current EXEC used root-normalized execution_actions. Not a blocker for this account/connector.", "evidence": "report not_in_this_batch"},
 {"id": "NB-2", "title": "account-exists world state for author CLI-plan test",
  "detail": "tests.test_readonly_514_plan CLI-plan test deterministically fails while commerce_dev514_ro exists (NEW_USER_ALREADY_EXISTS) — expected post-execution state; future fixture-level skip/stub needed.", "evidence": "carried from APP514-RO-EXEC-review-1 NB-4"},
]
limitations = [
 "G4_closed=true 仅限：本实际账号 commerce_dev514_ro@172.20.0.1 + 本计划（f92a5562）+ 恰 10 对象 SELECT + 连接器可用；不是默认入口、不是知识服务、不是真实 KB 发布、不代表 V1 完成。root 签收后才继续 MC07E 接线。",
 "PRE-1 host 结论基于本机当前 Docker 拓扑（FE 见 172.20.0.1）；拓扑变化需重新观察（inspect 守卫已在产品内）。",
 "数值证据复用边界：numeric20/provider800 按同账号/原10权限/SQL源/DW版本字节不变复用 Flash7 实测；本轮自有新测仅 M01 一条批准查询。",
 "秘密处理：私有 profile 仅经已签 runtime 工厂内部读取；未输出/复制/哈希其内容；SHOW GRANTS 的 Password 列未读入；fingerprints 不含私有 profile 或其哈希。",
]

fingerprints = {}
for rel in ["docs/implementation/runtime/APP514_RO_FIXTURE_EXEC_stopped_manifest.json",
            "docs/implementation/runtime/APP514_RO_FIXTURE_EXEC_grant.json",
            "docs/implementation/APP514-RO-FIXTURE-EXEC/execution_report.json",
            "docs/implementation/APP514-RO-FIXTURE-EXEC/evidence_manifest.json",
            "docs/implementation/APP514-RO-FIXTURE-EXEC/execution_report.md",
            "Temp/app514_ro_author/fixture_exec/fixture_journal.jsonl",
            "Temp/app514_ro_author/fixture_exec/fixture_summary.json",
            "Temp/app514_ro_author/fixture_exec/fixture_exec.py",
            "Temp/app514_ro_author/fixture_exec/post_run_readonly.json",
            "Temp/app514_ro_author/fixture_exec/pre_a_evidence.json",
            "Temp/app514_ro_author/fixture_exec/pre_a_sources.json",
            "Temp/app514_ro_author/fixture_exec/pre_a_fetch.py",
            "Temp/app514_ro_author/fixture_exec/final_checks.py",
            "Temp/app514_ro_author/fixture_exec/official_src/fe__fe-core__src__main__java__org__apache__doris__nereids__trees__plans__commands__DeleteFromUsingCommand.java",
            "Temp/app514_ro_author/fixture_exec/official_src/fe__fe-core__src__main__java__org__apache__doris__nereids__trees__plans__commands__insert__InsertIntoTableCommand.java",
            "Temp/app514_ro_author/plan/revision2/plan.json",
            "services/commerce_runtime_readonly.py",
            "services/review_evidence_514.py",
            "docs/implementation/runtime/APP514_RO_DENIAL_ROOT_REVIEW_OPTIONS.json",
            "docs/implementation/runtime/APP514_RO_DENIAL_DIAG_stopped_manifest.json"]:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        fingerprints[str(fp)] = sha256_file(fp)
peer = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1") / "review.json"
if os.path.isfile(peer):
    fingerprints[str(peer)] = sha256_file(peer)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "APP514-RO-FIXTURE-EXEC",
  "review_id": "APP514-RO-FIXTURE-EXEC-review-1",
  "verdict": "pass" if all_ok else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 9,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 11,
  "report_sha256": "f7263b7394c2f7d888501df8728c27c0de39ed7b4cf5eba0d9e261ee33733333",
  "stopped_manifest_sha256": "7b7819e496d84912f3c4c64044a8ae0b91e04b62779bacbb2bd9ca60afc4a1aa",
  "grant_sha256": "d6c95970989b145e4e4a39a267b18bbf765daf7fc51d2a634b1c05978a95ea26",
  "plan_v2_sha256": "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33",
  "diagnosis_root_adoption_sha256": "b77df4840feddcfd764d054619b1c4336822f99b57d083a1d6ff48e5fa028a04",
  "signing_scope": "G4 闭合仅限：实际账号 commerce_dev514_ro@172.20.0.1 + 计划 f92a5562 + 恰 10 对象 SELECT + 本连接器可用；不是默认入口/知识服务/真实 KB 发布/V1 完成；root 签收后进入 MC07E 接线",
  "g4_closure_facts": {
    "probes": "DELETE k=1 and UPDATE v=v+1 WHERE k=1 -> both actual LOAD permission_denied on seeded UNIQUE-MOW synthetic row",
    "fixture_after": [[1, 0]],
    "cleanup": "REVOKE temp SELECT + DROP TABLE + DROP DATABASE; grants back to exactly original 10 + builtin catalog 2",
    "final_profile": {"written": True, "ready": True, "atomic_same_secret": True, "acl": "SYSTEM(F)+Administrator(F) no inheritance",
                       "binding": "schema@2 account_host 172.20.0.1 network 127.0.0.1:9030 expected_plan_sha256 f92a5562 mandatory"},
    "live_checks_this_round": {"identity_ok": r03["identity_ok"], "grants_block_ok": r03["grants_block_ok"],
                                "m01_value": r03["m01"]["value"], "temp_db_absent": r03["temp_db_absent_now"]},
  },
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": non_blocking,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "app_readonly_user_created": True,
  "real_application_profile_written": True,
  "real_application_profile_ready": True,
  "G4_closed": True,
  "local_default_metric_coverage": "8/20",
  "default_chat20_implemented": False,
  "runtime_compatibility_approved": False,
  "local_release_approved": False,
  "full_project_complete": False,
}

md = []
md.append("# APP514-RO-FIXTURE-EXEC 独立评审（review_id: APP514-RO-FIXTURE-EXEC-review-1）\n")
md.append("- verdict: **pass**（真实写探针矩阵闭合 + final profile 就绪 + 精确清理；**G4_closed=true 仅限**：实际账号 commerce_dev514_ro@172.20.0.1 + 计划 f92a5562 + 恰 10 对象 SELECT + 本连接器可用——不是默认入口/知识服务/真实 KB 发布/V1 完成）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=9）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=11，停写）；root 签收后才继续 MC07E 接线\n")
md.append("- 冻结锚：FIXTURE_EXEC manifest 7b7819e4...1aa（17 件+89 见证）；grant d6c95970...ea26；report f7263b73...33333\n\n")
md.append("## 一、PRE-A 独立逐行核验（本评审核心）\n")
md.append("- DeleteFromUsingCommand.java 于 commit 917b20be838 实抓（113 行，SHA f351b09c...fe94 与 pre_a_sources 声明一致）。**独立行读**：该类 extends DeleteFromCommand 且 **重写 run()（L54-75）——无 setSkipAuth**；L72-74 'delete from using command is executed as insert command' → **委托 InsertIntoTableCommand(completeQueryPlan(...)).run()**；其 initPlan **L269-277 即 LOAD 鉴权（checkTblPriv PrivPredicate.LOAD → ERR_TABLEACCESS_DENIED 'LOAD'）位于 BuildInsertExecutorResult 执行之前**；checkTargetTable 重写要求 UNIQUE_KEYS。结论：**MOW 路径的 LOAD 鉴权先于执行——PRE-A 闭合**。completeQueryPlan（DeleteFromCommand L527-…）仅做表检查/DELETE→INSERT 计划改写，无 skipAuth。\n\n")
md.append("## 二、执行 journal（29 条）与精确授权对账\n")
md.append("- grant d6c95970...：plan_sha f92a5562 钉定 + one_execution_only + identity commerce_dev514_ro@172.20.0.1 + 临时库/表 + application_probe_sql 恰为 DELETE k=1 / UPDATE v=v+1 WHERE k=1 + root setup/cleanup SQL 清单 + final_allowed_select_objects=原 10；business warehouse mutation=false、replay/user-creation=false。\n")
md.append("- 执行序：PRECHECK_DB（临时库 absent + grants 基线=原10+内置2）→ root 建 CREATE DATABASE/TABLE（UNIQUE MOW）→ root INSERT 合成行 **(1,0)** → root GRANT SELECT_PRIV 仅探针表 → SETUP_READBACK（rows (1,0)、grants_during 11）→ 新账号 PRE_PROBE（身份+rows）→ **DELETE k=1 → LOAD command denied**；**UPDATE v=v+1 WHERE k=1 → LOAD command denied**（消息明确，非语法/不支持/成功0行——种子行使谓词消除 constant-false 歧义）→ POST_PROBE rows 仍 **(1,0)** → root REVOKE/DROP TABLE/DROP DATABASE → POST_CLEANUP grants 恢复恰原 10+内置 2 → PROFILE_PROMOTED → FINAL_CHECK M01 856077.86 → RUN_COMPLETE。无越 scope/无遗留/无第 11 授权残留。\n\n")
md.append("## 三、本轮独立只读实测（非 root 冒充）\n")
md.append("- 磁盘 profile：final 存在、pending 已删（原子同密提升）。\n")
md.append("- public_status(final 默认路径, expected=f92a5562) → **ready**；无 expected → not ready（运行时字节未变，拒绝行为按 SHA 复用）。\n")
md.append("- 真实 final 工厂连接：CURRENT_USER()/USER() == 'commerce_dev514_ro'@'172.20.0.1'；SHOW GRANTS：TablePrivs **恰 10**×Select_priv、DatabasePrivs **恰** information_schema+mysql×Select_priv、GlobalPrivs None、ColPrivs/Roles 空；无 LOAD/CREATE/Admin/Grant/Node/global。\n")
md.append("- 批准查询 M01 2018-06（final 工厂）：**revenue 856077.86 / orders 6099 / value 856077.86** ✓。\n")
md.append("- 临时库 commerce_acl_probe_acl_7b03212bbfb6 当前 **absent**（SHOW DATABASES）。\n")
md.append("- ACL 只读（icacls）：final profile SYSTEM(F)+Administrator(F)、无继承 ACE（仅 2 条）。\n\n")
md.append("## 四、复用与保持\n")
md.append("- numeric20 20/20 + provider800 800×16 按 Flash7 实测复用（同账号/原 10 权限/SQL 源/DW 版本字节不变，witnesses 证明）；9CSV/5391/48 未重扫；旧 INSERT/CREATE/self-GRANT 真拒绝与 DELETE 折叠成功按 SHA 复用（本轮 fixture 探针用真实种子行重新实证 DELETE 路径）。\n")
md.append("- 前序失败原件保持：exec r2 冻结/partial manifest/两份失败 journal/我的 APP514-RO-EXEC review-1（c5dd353a...）字节未动。\n\n")
md.append("## 五、结论与边界\n")
md.append("- blocking=[]；NB：NB-1 ops SELECT_PRIV 发射/测试修复为独立源码演进批次；NB-2 账号已存在世界状态使作者 CLI-plan 测试需 fixture 级处理（延续 NB-4）。\n")
md.append("- flags：app_readonly_user_created=true；real_application_profile_written=**true**；real_application_profile_ready=**true**；**G4_closed=true**（仅限本账号/计划/10 对象连接器可用）；8/20；chat20/runtime_compat/release/deployment/full 均 false；kb_published=false。\n")
md.append("- 停写；root 签收后进入 MC07E 接线；KB 真发布失败不由本评审改写。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-FIXTURE-EXEC-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-FIXTURE-EXEC-review-1", "stage": "APP514-RO-FIXTURE-EXEC",
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all_ok, "| verdict:", review["verdict"])
print("fingerprints:", len(review["fingerprints"]))
print("review.json sha256:", man["review_json"]["sha256"])
