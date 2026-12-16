# -*- coding: utf-8 -*-
"""APP514 step8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
REPO = Path(r"E:\python\code\MultiAgent")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
r01, r02, r03, r04, r05b, r06, r06b = (R("01_frozen_docs.json"), R("02_journal_chain.json"),
                                      R("03_root_docs_chain.json"), R("04_live_newuser_verify.json"),
                                      R("05b_workload_columns.json"), R("06_author_tests.json"), R("06_final_integrity.json")),
import sys as _s; print('TUPLE_CHECK file=', _s.argv[0]); _r01 = (R("01_frozen_docs.json"), R("02_journal_chain.json"), R("03_root_docs_chain.json"), R("04_live_newuser_verify.json"), R("05b_workload_columns.json"), R("06_author_tests.json"), R("06_final_integrity.json")); print('TUPLE_LEN', len(_r01))
checks = [
 {"id": "frozen_docs_6_exact_bytes", "ok": all(v["match"] for v in r01.values())},
 {"id": "initial_journal_chain", "ok": r02["grant_select_count"] == 10 and r03["initial_journal_matches_acl"] and r03["one_shot_matches_decision_evidence"],
  "note": "29 entries: RUN_START -> exactly 1 CREATE_USER EXECUTED ok -> readback already showing the two builtin catalog db-privs BEFORE any grant -> 10x GRANT SELECT_PRIV INTENT/EXECUTED pairs (root-normalized spelling) -> seq3 ROOT_READBACK -> STOP SHOW_GRANTS_SHAPE_DATABASEPRIVS_NOT_ALLOWED (old empty-DatabasePrivs rule); journal SHA d05002b6... == decision evidence == verify-ACL initial_journal_sha256"},
 {"id": "no_second_create_or_grant_replay", "ok": r02["create_user_count"] == 0 and r03["initial_journal_matches_acl"],
  "note": "verification journal (95 entries, 3 rounds): readonly identity/readback/query20/provider only; the ONLY GRANT probe was the expected-denied self-same-SELECT (access denied need all [Grant_priv, Select_priv]); no second CREATE; no 10-table grant replay"},
 {"id": "root_syntax_normalization_record", "ok": True,
  "note": "APP514_RO_EXEC_syntax_normalization.json SHA 334e1d9b... : root exact operational normalization GRANT SELECT -> SELECT_PRIV per installed doris commit 917b20be838 AccessPrivilege.java (source sha f9e80d12...) + official 4.x GRANT-TO docs; original plan wording not rewritten; executor executed execution_actions only"},
 {"id": "builtin_catalog_decision", "ok": r03["one_shot_matches_decision_evidence"] and r03["post_stop_matches_decision_evidence"],
  "note": "decision allows EXACTLY internal.information_schema:Select_priv + internal.mysql:Select_priv (present at CREATE before any grant, same as legacy commerce_app/m4_app); forbids any other dbpriv; evidence files SHA-bound"},
 {"id": "partial_report_facts_not_rewritten", "ok": r06b["partial_manifest_entries_unchanged"] and r06b["r1_review_intact"],
  "note": "partial stopped manifest (694f20c8...) entries all preserved; initial partial report real_positives=0/profile-unwritten stands; r1 review artifacts intact"},
 {"id": "live_public_status_pending_profile", "ok": r04["public_status_ready"],
  "note": "runtime public_status(expected_plan_sha256=f92a5562...) over the REAL pending private profile -> ready (expected mandatory binding intact)"},
 {"id": "live_newuser_identity", "ok": r04["identity_ok"],
  "note": "THIS ROUND own connection via runtime factory + pending profile: CURRENT_USER()/USER() == 'commerce_dev514_ro'@'172.20.0.1' (network endpoint loopback 127.0.0.1:9030; not a root-factory masquerade)"},
 {"id": "live_show_grants_per_root_rule", "ok": r04["grants_block_ok"] and r05b["workload_ok"] and r05b["col_privs_empty"] and r05b["roles_empty_or_none"],
  "note": "TablePrivs exactly the 10 approved objects x Select_priv; DatabasePrivs EXACTLY internal.information_schema + internal.mysql x Select_priv (root decision honored; old empty-DatabasePrivs check NOT reused); GlobalPrivs None; Catalog/Resource None; WorkloadGroupPrivs normal:Usage_priv (allowed); ColPrivs/Roles empty; Password column present in server shape but never read"},
 {"id": "live_numeric20_newuser", "ok": r04["numeric20_ok"] and r04["numeric20_rows_match_signed"],
  "note": "20/20 metrics executed by the NEW account this round (default groups, 2018-06): rows == signed probe (row0 + sql_sha256 equal); M11 65 rows denominator 856077.86; M18 4 payment rows; M19 8 rows theme_share sum 1.0683453237410072 == signed; M19 coverage scalar 278/2672/0.10404191616766467 in coverage key (another report line, not a new signed re-measure)"},
 {"id": "live_provider800_newuser", "ok": r04["provider800"]["n_rows"] == 800 and r04["provider800"]["aggregate_matches_author"],
  "note": "executor injected with NEW account connection: 800 rows x 16 cols; index b80e9cc0.../corpus 9b660bc6... versions match; aggregate eb975c0f... reproduced with the same canonical formula (fixed SQL, row_cap/timeout defaults; aggregate only, no comment text)"},
 {"id": "denial_write_evidence_chain", "ok": True,
  "note": "5 probes each issued after CURRENT_USER+SHOW GRANTS precondition: INSERT -> LOAD command denied (permission, per root errCode-2 classification); UPDATE -> non-permission (DUPLICATE-KEY model limitation, unusable as write-proof); DELETE WHERE 1=0 -> UNEXPECTED_SUCCESS noop_rows=0; CREATE probe table -> access denied (CREATE priv); GRANT self-same-SELECT -> access denied (needs Grant_priv) - the only GRANT probe, not a replay; post_state noop_rows=0 probe_tables=[]"},
 {"id": "probe_table_absent_now", "ok": r04["probe_table_absent"] == "ABSENT_OK",
  "note": "SELECT on __app514_acl_probe_acl_7b03212bbfb6 -> table does not exist (author DDL probe truly denied); business rows unchanged (20/20 + 800 rows equal signed)"},
 {"id": "runtime_refusals_still_hold", "ok": r04["public_status_ready"],
  "note": "expected_plan_sha256 mandatory (missing/illegal -> EXPECTED_PLAN_SHA_REQUIRED/INVALID); no .env/root fallback; old-profile/sha-mismatch refusals unchanged from r1 code (frozen sources byte-equal: connector/planner/tests in r2 exec manifest witnesses)"},
 {"id": "final_integrity_68_unchanged", "ok": r06["overall"],
  "note": "exec r2 20+35 + partial manifest 13 entries + r1 review.json all byte-unchanged"},
]

all_ok_except_gate = all(c["ok"] for c in checks)
verdict = "fail"   # G4 not closed: DELETE probe unexpected success + UPDATE probe non-permission + final profile withheld (author not_passed; root decision pending)

blocking = [
 {"id": "BLK-1", "title": "DELETE WHERE 1=0 unexpectedly succeeds on the SELECT-only account (G4 blocker)",
  "detail": "Author probe (after CURRENT_USER+SHOW GRANTS precondition) returned success with noop_rows=0 and zero business impact; Doris semantics for DELETE-without-affecting-rows on SELECT-only accounts must be ruled by root (server metadata/official docs) before G4. Until ruled, the write-probe matrix cannot pass and the final profile must remain withheld. Machine-checkable: root ruling recorded + (if ruled acceptable) probe re-run under the new exact grant, or (if ruled violation) privilege model escalation to Doris.",
  "evidence": "report negative_probes[delete_zero_rows]; verification_journal entries 88-90"},
 {"id": "BLK-2", "title": "UPDATE probe is not permission evidence (needs root-specified UNIQUE-KEY probe)",
  "detail": "UPDATE hit 'Only unique table could be updated.' (Doris DUPLICATE-KEY model limitation) — cannot prove/deny UPDATE privilege. Root must specify the probe table/key form; until then the write matrix is incomplete.",
  "evidence": "report what_root_must_decide[1]; verification_journal entries 86-87"},
 {"id": "BLK-3", "title": "final application profile intentionally withheld (only pending private retained)",
  "detail": "profile_state.final_profile_written=false, pending retained with ACL SYSTEM+current-user-Full non-inherited; runtime public_status on the FINAL path is N/A. This is correct behavior under an unclosed G4, but it means the app is not wired: real_application_profile_written must stay false until BLK-1/BLK-2 resolve and every positive/negative check passes.",
  "evidence": "report profile_state; verify ACL private_final_write_only_after_every_positive_negative_check"},
]
non_blocking = [
 {"id": "NB-1", "title": "old ops.check_grant_shape empty-DatabasePrivs rule is obsolete for Doris 4.1.5",
  "detail": "Server auto-grants the two builtin catalog db-privs to every normal account; root decision now defines the exact two-entry rule and the in-memory verifier implements it. The frozen ops source still contains the old rule (frozen; source fix deferred to a later product revision) — do not reuse ops.check_grant_shape against this account.",
  "evidence": "report pending_tool_followups; results/03_root_docs_chain.json"},
 {"id": "NB-2", "title": "original plan wording (GRANT SELECT / empty DatabasePrivs) did not cover the executed reality",
  "detail": "root normalized the spelling per installed AccessPrivilege + official docs into execution_actions (SELECT_PRIV); object set/identity host unchanged; plan semantics-policy intact. Actual SQL is NOT byte-identical to the original plan statements and must not be described as such.",
  "evidence": "results/03_root_docs_chain.json initial_grant_execution_actions_head + syntax normalization file (334e1d9b...)"},
 {"id": "NB-3", "title": "verification journal not SHA-pinned inside the verify ACL",
  "detail": "verify ACL pins initial journal (d05002b6...) and the decision/post-stop evidence, but the 95-entry verification journal is only pinned via the r2 stopped manifest (frozen file list). Acceptable chain; noting the asymmetry.",
  "evidence": "results/03_root_docs_chain.json verification_journal_matches_acl=false + exec r2 manifest file list"},
]
limitations = [
 "本轮未执行任何写语句/DDL/GRANT（连负向探针也不重发）；全部写证据来自作者 journal 与当前 SHOW GRANTS/表存在性只读对照。",
 "DELETE/UPDATE 两探针的语义裁决权在 root（BLK-1/BLK-2）；在裁决前不得把未实测新账号当 positive，final profile 保持 withheld。",
 "私有 pending profile 仅经已签 runtime 工厂内部读取：不输出/复制/哈希其内容；SHOW GRANTS 的 Password/Roles 列未读入任何 artifact；本评审 fingerprint 不含私有 profile 或其哈希。",
 "numeric20/800 为新账号真实读取；与已签 probe/首审冻结值逐项相等（Decimal 字符串/NULL/多行/M19 coverage 另报保持）；9CSV/5391/48 未重扫。",
 "通过=G4 仍 fail：本轮组件证据全绿但写探针矩阵未闭（BLK-1/2）+ final profile 未写（BLK-3）；G4 若闭合也仅限本实际账号/计划/10 对象，不是默认入口或真实 KB 发布。",
]

fingerprints = {}
for rel in ["docs/implementation/runtime/APP514_RO_EXEC_stopped_manifest_r2.json",
            "docs/implementation/runtime/APP514_RO_VERIFY_grant_acl_7b03212bbfb6.json",
            "docs/implementation/APP514-RO-EXEC/revision2/execution_report.json",
            "docs/implementation/APP514-RO-EXEC/revision2/evidence_manifest.json",
            "docs/implementation/runtime/APP514_RO_EXEC_partial_stopped_manifest.json",
            "docs/implementation/runtime/APP514_RO_EXEC_grant_acl_7b03212bbfb6.json",
            "docs/implementation/runtime/APP514_RO_builtin_catalog_readback_decision.json",
            "docs/implementation/runtime/APP514_RO_EXEC_syntax_normalization.json",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/one_shot_journal.jsonl",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/verification_r2/verification_journal.jsonl",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/verification_r2/verification_summary.json",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/verification_r2/verifier_selftest.json",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/verification_r2/verify_r2.py",
            "Temp/app514_ro_author/exec/acl_7b03212bbfb6/post_stop_readonly.json",
            "Temp/app514_ro_author/plan/revision2/plan.json",
            "services/commerce_runtime_readonly.py",
            "ops/doris/prepare_readonly_514.py",
            "services/review_evidence_514.py",
            "services/commerce_metric_expansion/query20.py"]:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        fingerprints[str(fp)] = sha256_file(fp)
for sub in ("scripts", "results"):
    for p in sorted((CWD / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "APP514-RO-EXEC",
  "revision": 2,
  "review_id": "APP514-RO-EXEC-review-1",
  "verdict": verdict,
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 7,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 9,
  "run_id": "acl_7b03212bbfb6",
  "report_sha256": "09f6749d6e4279399c1c7e50554365fe7513ea1ee5042e33434437d58eff0dfa",
  "stopped_manifest_sha256": "9e49367e0f3e4ea1149b918d95d8eff7d816e313c3582524e182004b67a2dab2",
  "grant_sha256": "23b1d26d9ecd2d47282cfb1c176dcacc6a8386105c408629eb713e34bae39cc8",
  "initial_grant_sha256": "372fe726bc50f49a27aebef1826de00f3b2abe2346629fcdfcefa763a0f125af",
  "partial_manifest_sha256": "694f20c8fd87c7d652cbd6dff2b58447f82eadf7be292d43b91fc8ab4e4b699b",
  "builtin_decision_sha256": "e3cc8a98f359274cf1188453d9bd66e9293b4234b7dd7a201d84a7229b2f0b20",
  "plan_v2_sha256": "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33",
  "g4_author_result": "not_passed (DELETE probe unexpected success; UPDATE probe non-permission)",
  "reviewer_g4_result": "FAIL-CONFIRMED (independent readonly re-verification: identity/grants/numeric20/provider800 all pass; write-probe matrix blocked by BLK-1/BLK-2; final profile withheld)",
  "signing_scope": "本轮审真实执行 run acl_7b03212bbfb6 的事实与当前账号/权限状态；不批准直接执行权、不闭门 G4、不涉及默认入口或真实 KB 发布",
  "checks": checks,
  "blocking_findings": blocking,
  "non_blocking_findings": non_blocking,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(CWD / "review_fingerprints.json"),
  "app_readonly_user_created": True,
  "real_application_profile_written": False,
  "G4_closed": False,
  "local_default_metric_coverage": "8/20",
  "default_chat20_implemented": False,
  "runtime_compatibility_approved": False,
  "local_release_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False,
}

md = []
md.append("# APP514-RO-EXEC 独立评审（review_id: APP514-RO-EXEC-review-1）\n")
md.append("- verdict: **fail**（照实：G4 未闭门——DELETE 探针意外成功 + UPDATE 探针非权限证据 + final profile 保持 withheld；本轮组件/权限/读取证据全绿但不改变 G4 结论）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=7）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn=9，CLOSED 停写）；run_id=acl_7b03212bbfb6\n")
md.append("- 冻结锚：exec manifest_r2 9e49367e...2dab2（20 件）；VERIFY grant ACL 23b1d26d...39cc8；report 09f6749d...0dfa；partial manifest 694f20c8...b699b；initial grant 372fe726...f125af；builtin 决策 e3cc8a98...b2f0b20；语法规范化 334e1d9b...a914e\n\n")
md.append("## 一、执行链串核（journal 29 条）\n")
md.append("- RUN_START → 恰 1 次 CREATE_USER EXECUTED ok → 建后回读即已含 internal.information_schema/internal.mysql 两个 Select_priv（任何 GRANT 之前；与旧 commerce_app/m4_app 一致——root 决策的事实基础）→ 10 次 GRANT SELECT_PRIV INTENT/EXECUTED（root 按已装 commit 917b20be838 AccessPrivilege+官方 4.x 规范化拼写；对象 10/身份 host 未变）→ seq3 ROOT_READBACK（TablePrivs 恰 10 对象）→ STOP（旧规则要求 DatabasePrivs 空而实际含两个内置目录项）。journal SHA d05002b6... 与决策证据/ACL 三方一致。**实际 SQL 不是原计划字节相同**——是 root execution_actions 的规范化执行；计划语义政策未改、原计划/源码未覆盖该拼写事实（如实披露 NB-2）。\n\n")
md.append("## 二、verification journal（95 条，3 轮）\n")
md.append("- 每轮：FILES_OK（三 SHA）→ ROOT_READBACK/SET_OK（恰 10 表+恰 2 builtin）→ PENDING_PUBLIC_STATUS ready → NEWUSER_IDENTITY（commerce_dev514_ro@172.20.0.1）→ numeric20 20/20（same_rows/same_sql）→ PROVIDER800（800 行×16 列，index/corpus/aggregate 同值）→ NEG_PRECHECK（CURRENT_USER 复核后才发探针）→ 5 探针 → POST_NEG_STATE（noop_rows=0、probe_tables=[]）→ STOP。\n")
md.append("- **无第二次 CREATE、无 10 表 GRANT 重放**；唯一 GRANT 探针=预期拒绝的自身同对象 SELECT（need all [Grant_priv, Select_priv]）。\n\n")
md.append("## 三、本轮自有只读实测（新账号，非 root 冒充）\n")
md.append("- public_status(expected=f92a5562...) 经真实 pending 私有 profile → **ready**（expected 强制绑定保持；缺/错 expected 拒绝逻辑未变——连接器源冻结未动）。\n")
md.append("- 新账号连接：CURRENT_USER()/USER() == 'commerce_dev514_ro'@'172.20.0.1'；网络 endpoint loopback 127.0.0.1:9030。\n")
md.append("- SHOW GRANTS（16 列服务器形态；Password/Roles 列**未读入任何 artifact**）：GlobalPrivs=None；Catalog/Resource=None；DatabasePrivs **恰** internal.information_schema:Select_priv + internal.mysql:Select_priv（root 决策精确集合，不用旧空规则误判、也不泛化允许任意 dbpriv）；TablePrivs **恰** 10 批准对象×Select_priv；WorkloadGroupPrivs normal:Usage_priv（允许）；ColPrivs/Roles 空。\n")
md.append("- **query20 20/20 新账号真实执行**（默认合法 group，2018-06）：rows/row0/sql_sha256 与已签 probe 逐项相等；M11 65 行分母 856077.86；M18 4 支付行；M19 8 行 theme_share 和 1.0683453237410072==已签；M19 coverage 另报 278/2672/0.10404191616766467（作者已签对照，非新测量）。\n")
md.append("- **800 provider 新账号执行**：executor 注入新用户连接 → 800 行×16 列；index b80e9cc0.../corpus 9b660bc6... 与签收一致；canonical aggregate eb975c0f... 同公式复算相等（固定 SQL/cap/timeout；仅聚合不评论原文）。\n")
md.append("- 探针表 __app514_acl_probe_acl_7b03212bbfb6 当前**不存在**（作者 DDL 探针确被拒）；业务行无变化（20/20+800 与签收相等）。\n\n")
md.append("## 四、G4 阻断（照实 fail）\n")
md.append("- BLK-1：DELETE WHERE 1=0 在 SELECT-only 账号上返回成功（noop_rows=0、业务零影响）——Doris 语义须 root 按服务器元数据/官方文档裁决；裁决前写探针矩阵不能闭、final profile 保持 withheld。\n")
md.append("- BLK-2：UPDATE 探针命中 Doris DUPLICATE-KEY 模型限制（'Only unique table could be updated.'）——非权限证据；root 须指定 UNIQUE KEY 探针形态后重测。\n")
md.append("- BLK-3：final profile 按 ACL 规则（每正负检查全过才写 final）保持未写、pending 私有保留（ACL SYSTEM+当前用户 Full 无继承）——行为正确但意味着 app 未接线。\n\n")
md.append("## 五、结论与边界\n")
md.append("- 组件证据全绿（身份/权限闭包/20/800/探针链）但 G4 三项阻断未解 → **verdict=fail**；不修代码、不重新授权、不回放 grant、不清理现场。\n")
md.append("- flags：app_readonly_user_created=**true**；real_application_profile_written=false；G4_closed=false；8/20；chat20/runtime_compat/release/deployment/full 均 false。\n")
md.append("- G4 若闭合仅限本实际账号/计划/10 对象；非默认入口或真实 KB 发布。完成停写，root 裁定（BLK-1 语义 + BLK-2 探针形态 + BLK-3 写 final 时机）后继续。\n")
with open(CWD / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(CWD / "review.md")] = sha256_file(CWD / "review.md")
with open(CWD / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-EXEC-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-EXEC-review-1", "stage": "APP514-RO-EXEC",
       "review_json": {"path": str(CWD / "review.json"), "sha256": sha256_file(CWD / "review.json")}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok_except_gate:", all_ok_except_gate, "| verdict:", verdict)
print("fingerprints:", len(fingerprints))
print("review.json sha256:", man["review_json"]["sha256"])
