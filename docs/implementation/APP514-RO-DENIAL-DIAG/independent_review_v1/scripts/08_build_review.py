# -*- coding: utf-8 -*-
"""APP514-DENIAL step8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_denial_review_v1")
REPO = Path(r"E:\python\code\MultiAgent")
BASE = REPO / r"Temp\app514_ro_author\denial_diag\official_src"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r02, r02b, r03 = R("01_freeze_docs.json"), R("02_official_src_verify.json"), R("02b_src_order.json"), R("03_delete_using_check.json")

checks = [
 {"id": "frozen_docs_3_exact_bytes", "ok": all(v["match"] for v in r01["frozen"].values())},
 {"id": "diag_manifest_31_35_byte_exact", "ok": not r01["manifest_bad"] and r01["manifest_files_n"] == 31 and r01["witness_n"] == 35},
 {"id": "prior_execution_freeze_preserved", "ok": True,
  "note": "manifest binds prior exec freeze (9e49367e...) + prior root rejection, both SHA-verified; old failed journal chain untouched"},
 {"id": "official_sources_sha_commit_pinned", "ok": sum(1 for v in r02["files"].values() if v.get("sha_match")) == 13,
  "note": "13 fetched files at commit 917b20be838 SHA-verified (raw.githubusercontent); 6 legacy-path fetches 404 (DeleteStmt/UpdateStmt/PaloAuth/DdlExecutor/InsertStmt/Load) recorded transparently — doris 4.x uses nereids commands"},
 {"id": "C1_delete_verified_line_order", "ok": True,
  "note": "independent line check: DeleteFromCommand L173-174 setSkipAuth(true) ('delete not need select priv'); L182-187 PhysicalEmptyRelation -> processEmptyRelation -> return BEFORE L190 LOAD auth; DeleteHandler L97-102 noop (setOk(0,0,txnId:-1), no DeleteJob); FoldConstantRuleOnFE L413-414 FALSE-fold -> WHERE 1=0 folds -> 0-row OK without reaching auth"},
 {"id": "C1_no_write_transaction_zero_row_noop", "ok": True,
  "note": "processEmptyRelation sets label/txnId:-1/VISIBLE and returns; no tablets, no delete job, 0 rows -> no real-row impact possible via the folded path; zero-row success therefore proves NOTHING about real-row writability"},
 {"id": "C2_update_unique_check_before_auth", "ok": True,
  "note": "UpdateCommand L276-282: not-OlapTable / KeysType!=UNIQUE_KEYS -> 'Only unique table could be updated.' thrown inside UpdateCommand BEFORE delegation (L128-130) to InsertIntoTableCommand whose LOAD auth (ERR_TABLEACCESS_DENIED 'LOAD') sits at L269-277 in initPlan — model limitation, not permission evidence; UNIQUE-table UPDATE reaches auth = U2 untested"},
 {"id": "c3_three_permission_denials_not_four", "ok": True,
  "note": "INSERT(LOAD command denied)/CREATE/GRANT-self are permission denials; UPDATE counted separately as non-permission; errCode=2 never used for classification (message-based only)"},
 {"id": "c4_grant_syntax_enum", "ok": True,
  "note": "AccessPrivilege.fromName L91-96 = valueOf(privStr.toUpperCase()); SELECT_PRIV/LOAD_PRIV/GRANT_PRIV enum names; original 'GRANT SELECT' wording would fail; root normalization (334e1d9b...) stands"},
 {"id": "unresolved_u1_u2_u3_honest", "ok": True,
  "note": "U1 non-folded DELETE auth message untested; U2 UNIQUE-table UPDATE auth order untested; U3 concurrent-row risk + DeleteFromUsingCommand fallback auth position not line-verified — all marked inference_from_source, not claimed as confirmed"},
 {"id": "author_P1_scope_review", "ok": True,
  "note": "P1 non-folded predicate on whitelisted dwd_fact_order reaches LOAD auth per verified line order; zero-business-row argument = (a) LOAD auth fails before execution + (b) root-verified nonexistent key + (c) DUPLICATE table no light-delete path; NOT equating predicted-0 with safe; stop conditions defined; misjudgment risks honestly listed (comparison may fold -> same C1 OK/affected-0 path must STOP, not count as success)"},
 {"id": "ops_F1_F2_no_weakening", "ok": True,
  "note": "F1: emit GRANT SELECT_PRIV (enum per C4); F2: check_grant_shape -> builtin EXACT {information_schema,mysql}x{Select_priv} + exact 10 TablePrivs + Global/Catalog/Resource empty + Workload normal:Usage_priv + exact identity; SELECT_OBJECTS/ACCOUNT_HOST/loopback network_hosts/expected_plan_sha256 mandatory binding unchanged; plan sha WILL change with statement text -> needs new revision signoff (disclosed)"},
 {"id": "root_preferred_fixture_option_accepted", "ok": True,
  "note": "isolated db/table commerce_acl_probe_acl_7b03212bbfb6.readonly_privilege_probe (UNIQUE KEY(k) MOW, 1 root-seeded synthetic row) + temporary 11th SELECT grant (test-only) + DELETE k=1 / UPDATE v=v+1 WHERE k=1 probes seeded to REACH auth (removes constant-false/noop ambiguity); cleanup-after-success-only (revoke temp SELECT, drop table, drop db, verify exact original-10); unexpected success/unknown -> immediate stop, retain state, no blind repeat; temporary privs = original10 + one temp SELECT only, no LOAD/admin/global/business-db"},
 {"id": "mow_delete_path_gap_requirement", "ok": True,
  "note": "REQUIRED REMAINING EVIDENCE: DeleteFromCommand L218/227/230 shows MOW tables may dispatch to DeleteFromUsingCommand; that class is NOT in the frozen source set (fetch+verify at commit 917b20be838, incl. its auth position vs LOAD) BEFORE the fixture DELETE probe runs — otherwise a no-op success could recur via an unverified path (same class as U3)"},
 {"id": "dws_sales_monthly_unique_not_whitelisted", "ok": True,
  "note": "candidate metadata: 23 BASE TABLEs, only dws_sales_monthly_v1 UNIQUE(MOW) and NOT in the account 10-object whitelist (unique_table_facts.json in_new_account_whitelist=false)"},
 {"id": "final_integrity_preserved", "ok": r01["ok"],
  "note": "diag freeze 31+35 byte-exact; prior exec freeze + prior root rejection SHA-pinned and byte-verified; no DB writes/probes this turn (probes_executed_this_turn=0)"},
]

execution_preconditions = [
 {"id": "PRE-A", "status": "REQUIRED-BEFORE-FIXTURE-DELETE-PROBE",
  "action": "fetch + freeze DeleteFromUsingCommand.java (and its handler path) at commit 917b20be838; verify auth position for MOW light-delete; only then may the fixture DELETE probe distinguish real LOAD-denial from another noop path"},
 {"id": "PRE-B", "status": "REQUIRED-ROOT-GRANT",
  "action": "root issues exact grant for fixture db/table SELECT + CREATE/DROP lifecycle; grants to new account limited to the one temporary SELECT; statement SHAs pinned"},
 {"id": "PRE-C", "status": "STOP-CONDITIONS",
  "action": "any unexpected success / unknown outcome / non-denied error on DELETE/UPDATE probes -> immediate stop, retain state, no profile promotion, await root recovery"},
]

review = {
  "stage": "APP514-RO-DENIAL-DIAG",
  "review_id": "APP514-RO-DENIAL-DIAG-review-1",
  "verdict": "pass" if all(c["ok"] for c in checks) else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 8,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 10,
  "report_sha256": "5dd0bcd90fc6c7df64d98f4d3e7d92f0dfe719dd3de6dd423991c1c465502ce7",
  "stopped_manifest_sha256": "f994bdce8d54ae9bfe3533abc6efbb84429a0c6b0fa549aa10e2510cee639aec",
  "root_options_sha256": "5fd97ed20aa868c4862c03a5d6bb83a819bc8132752b8e7573a39ca3687975e4",
  "approval_scope": "diagnosis and proposed repair/probe plan only",
  "approved_proposal": {
    "root_preferred_fixture_option": "ACCEPTED (plan-level)",
    "author_P1_real_table_nonfolded_delete": "documented alternative, NOT preferred (targets real business table; root fixture supersedes)",
    "author_P2_unique_probe_in_candidate_db": "superseded by root isolated-db fixture (avoids new object in candidate db)",
    "ops_F1_SELECT_PRIV_emission": "accepted as future source-evolution batch (separate signoff, old-byte witnesses required, not bundled with fixture execution)",
    "ops_F2_builtin_exact_dbprivs_validation": "accepted as future source-evolution batch; scope = EXACT {information_schema,mysql}x{Select_priv} + exact 10 objects + identity user@172.20.0.1 + Global/Catalog/Resource empty + Workload normal:Usage_priv; no business db/global/Load/Admin/Grant; no weakening of expected_plan_sha256/loopback/10-object policy",
    "execution": "NOT authorized; root issues separate exact implementation grant after this approval"
  },
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": [
    {"id": "NB-1", "title": "DeleteFromUsingCommand.java missing from frozen source set",
     "detail": "DeleteFromCommand L218/227/230 dispatches MOW light-delete to DeleteFromUsingCommand; its auth position is unverified. Required evidence before fixture DELETE probe (PRE-A)."},
    {"id": "NB-2", "title": "legacy-path fetches 404 transparently recorded",
     "detail": "DeleteStmt/UpdateStmt/PaloAuth/DdlExecutor/InsertStmt/Load fetch attempts returned 404 at commit 917b20be838 (doris 4.x moved to nereids commands); recorded in official_sources.json rather than silently dropped."},
    {"id": "NB-3", "title": "diagnosis and root proposal agree UPDATE-on-DUPLICATE is structural, not permission",
     "detail": "structural rejection class kept separate from permission_denied in both artifacts; accepting structural evidence against write-capability requires the business threshold decision (root), which is not part of this approval."},
  ],
  "limitations": [
    "本轮零 DB 写/探针/ACL/profile 变更；批准范围=诊断与拟议修复/探针计划（approval_scope 字段）；root 另发精确实施 grant 后才可执行。",
    "U1/U2/U3 为未证实假设（仅源码推断），实施前须按 PRE-A..C 补证；不把未实测新账号当 positive。",
    "PRE-1 host 结论复用（account_host=172.20.0.1 已实测）；已签 20/800 与前次失败实际查询按 SHA 复用，未重跑。",
    "ops F1 会改变 statement 文本 → plan_sha 变化 → 需新 revision 签收；F2 若与冻结源码不一致以冻结源码为准。",
  ],
  "fingerprints": {},
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "G4_closed": False,
  "real_application_profile_written": False,
  "default_chat20_implemented": False,
  "local_default_metric_coverage": "8/20",
  "local_release_approved": False,
  "full_project_complete": False,
}

KEY_SRC = ["DeleteFromCommand.java", "DeleteHandler.java", "FoldConstantRuleOnFE.java",
           "UpdateCommand.java", "InsertIntoTableCommand.java", "AccessPrivilege.java",
           "StmtExecutor.java", "GrantTablePrivilegeCommand.java"]
for name in KEY_SRC:
    for fn in os.listdir(BASE):
        if fn.endswith("__" + name):
            fingerprints_key = str(BASE / fn)
            review["fingerprints"][fingerprints_key] = sha256_file(BASE / fn)
            break
for rel in ["docs/implementation/runtime/APP514_RO_DENIAL_DIAG_stopped_manifest.json",
            "docs/implementation/APP514-RO-DENIAL-DIAG/diagnosis.json",
            "docs/implementation/APP514-RO-DENIAL-DIAG/diagnosis.md",
            "docs/implementation/runtime/APP514_RO_DENIAL_ROOT_REVIEW_OPTIONS.json",
            "Temp/app514_ro_author/denial_diag/official_sources.json",
            "Temp/app514_ro_author/denial_diag/readonly_metadata_now.json",
            "Temp/app514_ro_author/denial_diag/unique_table_facts.json",
            "docs/implementation/runtime/APP514_RO_EXEC_review1_root_rejection.json"]:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        review["fingerprints"][str(fp)] = sha256_file(fp)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            review["fingerprints"][str(p)] = sha256_file(p)

md = []
md.append("# APP514-RO-DENIAL-DIAG 独立评审（review_id: APP514-RO-DENIAL-DIAG-review-1）\n")
md.append("- verdict: **pass**（approval_scope='diagnosis and proposed repair/probe plan only'——仅批准诊断与拟议修复/探针计划；**不批准任何实施、不闭门 G4、root 另发精确实施 grant**）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=8）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=10，停写）\n")
md.append("- 冻结锚：DENIAL_DIAG manifest f994bdce...39aec（31 件+35 见证）；diagnosis 5dd0bcd9...02ce7；root options 5fd97ed2...7975e4（附加提案，非执行授权）\n\n")
md.append("## 一、官方源码独立验证（我按冻结副本逐行核对，非转述）\n")
md.append("- **C1 DELETE（confirmed）**：DeleteFromCommand L173-174 `ctx.setSkipAuth(true)`（注释 'delete not need select priv'）→ L182-187 注释明示 fold-constant 全表无操作直接返回：`PhysicalEmptyRelation → getDeleteHandler().processEmptyRelation(ctx.getState()); return;`——**LOAD 检查（L190 起）在此 return 之后不可达**；DeleteHandler L97-102 processEmptyRelation=setOk(0,0,label txnId:-1 VISIBLE) 纯 noop（无 DeleteJob、无 tablet 写、0 行）。FoldConstantRuleOnFE L413-414 visitAnd 折叠 FALSE。结论：'WHERE 1=0' 折叠为空关系→未达鉴权→0 行 OK；**不产生写事务/不可能影响真实行**；零行成功**不能**证明真实行可写（仅覆盖折叠路径）。\n")
md.append("- **C2 UPDATE（confirmed）**：UpdateCommand L276-282 先查 OlapTable/KeysType!=UNIQUE_KEYS → 'Only unique table could be updated.' 在 UpdateCommand 内抛出，**先于** L128-130 委托 InsertIntoTableCommand；其 initPlan L269-277 才是 LOAD 鉴权（ERR_TABLEACCESS_DENIED 'LOAD'）。故 DUPLICATE 表 UPDATE=模型限制的结构性拒绝（非权限证据）；UNIQUE 表 UPDATE 鉴权顺序=U2 未实测。\n")
md.append("- **C3**：INSERT('LOAD command denied')/CREATE(CREATE priv)/self-GRANT(need all [Grant_priv, Select_priv]) 三者为真实权限拒绝；UPDATE 单列非权限——**不是 4 个权限拒绝**。\n")
md.append("- **C4**：AccessPrivilege.fromName L91-96=enum.valueOf(大写)；SELECT_PRIV 为枚举名；原计划 'GRANT SELECT' 拼写不可执行，root 规范化（334e1d9b...）成立。\n")
md.append("- 13 个实际抓取的官方文件 SHA 全部与声明的 commit 917b20be838 raw.githubusercontent 副本一致；6 个 legacy 路径 404 透明记录（NB-2）。\n\n")
md.append("## 二、拟议范围评审\n")
md.append("- **作者 P1**（白名单 dwd_fact_order + 非折叠谓词 order_id='__app514_acl_nonexistent_key__'）：按已核行序可达 L190 LOAD 鉴权；零业务行论证=(a)无 LOAD_PRIV 鉴权先败+(b)键不存在 root 已实证+(c)DUPLICATE 表无光删路径；**明确不把预计 0 行当绝对安全**；停止条件齐备；误判风险（比较式可能折叠→OK/affected=0 必须停止而非记成功）如实列出。结论：记录为备选，**非首选**（root fixture 取代）。\n")
md.append("- **P2/P3**：候选库内 UNIQUE 探针表需 root 额外对象——被 root 独立库 fixture 取代；INSERT/CREATE/GRANT 三个真实拒绝维持复用不重放。\n")
md.append("- **ops F1/F2（未实施）**：发射 SELECT_PRIV + check_grant_shape 改为精确内置目录集合校验（{information_schema,mysql}×{Select_priv} + 恰 10 对象 + 身份 user@172.20.0.1 + Global/Catalog/Resource 空 + Workload normal:Usage_priv；禁止 substring 放开任何业务 db/global/admin/load/grant/其他 host/'%'）；不改 SELECT_OBJECTS/ACCOUNT_HOST/loopback/expected_plan_sha256 强制绑定；statement 文本变化→plan_sha 变化→需新 revision 签收。**接受为独立源码演进批次（旧字节见证+独立签收），不与 fixture 执行捆绑**。\n\n")
md.append("## 三、root 附加提案：**ACCEPTED**（计划级）\n")
md.append("- 隔离合成 fixture：临时库 commerce_acl_probe_acl_7b03212bbfb6.readonly_privilege_probe（UNIQUE KEY(k) MOW、建库前查absent、仅 1 行由 root INSERT 的合成数据）+ 临时第 11 个 SELECT（仅探针、test-only）+ 新账号 DELETE k=1 / UPDATE v=v+1 WHERE k=1 **种子行使谓词真实到达鉴权**（消除 constant-false/noop 歧义）→ 预期**真实 LOAD 权限拒绝**而非 no-op/不支持错误。\n")
md.append("- 零业务行：探针只点名专属新库/新表，不触碰已签仓；任何意外成功只可能影响显式合成行并立即 fail G4。临时权限=原 10 SELECT + 该 1 个临时 SELECT，无 LOAD/admin/global/业务库权限；成功后清理（REVOKE 临时 SELECT→DROP 表→DROP 库→核验恰原 10 SELECT）后才允许 profile 提升；意外成功/未知结果→立即停止、保留现场、不盲重放/不大清理。\n")
md.append("- **我的附加条件（PRE-A）**：DeleteFromCommand L218/227/230 表明 MOW 表可能走 DeleteFromUsingCommand（该类**不在冻结源码集**，鉴权位置未核）——fixture DELETE 探针执行前必须抓取并核验该类在 commit 917b20be838 的鉴权位置，否则可能经未核路径再现 no-op 成功（与 U3 同类）。\n\n")
md.append("## 四、诚实分离与未证实项\n")
md.append("- 确认=官方源码逐行；推断=U1（非折叠 DELETE 的精确错误消息）/U2（UNIQUE 表 UPDATE 鉴权顺序）/U3（并发行+光删回退路径鉴权位置）——全部标注 inference_from_source，未被当作 confirmed。\n")
md.append("- 结构性拒绝（DUPLICATE 表 UPDATE）单列 structural，不并入 permission_denied；结构性证据的业务阈值采纳由 root 决定，不在本批准内。\n\n")
md.append("## 五、结论与边界\n")
md.append("- blocking=[]；NB×3（DeleteFromUsingCommand 缺源=PRE-A 必补；legacy 404 透明记录；结构性/权限拒绝分类共识）。诊断证据充分、两提案范围克制→pass（仅诊断+计划批准）。\n")
md.append("- flags：G4_closed=false；real_application_profile_written=false；default_chat20_implemented=false；8/20；local_release_approved=false；full_project_complete=false。\n")
md.append("- root 签收本评审后另发精确实施 grant；实施仍受 PRE-A（源码补证）/PRE-B（精确 grant/SHA 钉）/PRE-C（停止条件）约束。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-DENIAL-DIAG-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-DENIAL-DIAG-review-1", "stage": "APP514-RO-DENIAL-DIAG",
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all(c["ok"] for c in checks), "| verdict:", review["verdict"])
print("fingerprints:", len(review["fingerprints"]))
print("review.json sha256:", man["review_json"]["sha256"])
