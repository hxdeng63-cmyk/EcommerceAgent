# M6-B3 execution_implementation 独立首审（review_id=M6-B3-execution-implementation-review-1，恢复收尾 actual8）

- reviewer_session `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`（independent_checks_actual_turn=7，interrupted_actual_turn=7，本报告 actual_turn=8，native pro，yijing/glm-5.4）；producer `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` actual7 已停写
- scope `52c7810619f10f9fc93ed5954bfc45e3b7ee52192729883eb0e79f9b29cb000f`；source_addendum `53d492a0cfac905baa2ecf4373dfa30eee0018a346e93b75ae4c2c06cec8a543`；stopped_manifest `aae1640741f920b954713d4c5f070f3e040b19f3c0a5452f0649a1afac039824`；report `cf624d2b67a72e5f70c72e2acfd1ba4ba1fe1a24258ef09701c1459d5bc8a59d`；trust anchor `d857252eef3b2140f70718e50c3fae96556c79da5872b0ab4d76f58cb6a45dfb`（registries=null）
- 本报告复用 actual7 中断前已留下的 71 项独立检查、冻结核验与静态判断（root 保存的 8 份部分存档与审阅者 live root 字节一致）；恢复阶段零测试/零探针/零子进程

## 结论：**FAIL**（r3 execution_implementation 作为可执行 operator 未达验收条件；不撤销 r2 准备阶段 PASS）
implementation_approved_for_future_exact_grant=false · execution_plan_reviewed=true · execution_plan_approved=false。actual_execution_authorized / execution_approved / metadata_execution_approved / ragflow_execution_approved / metadata_applied / ragflow_published / full_b3_complete / default_integration / default_activation / local_release_approved / full_project_complete 全部 false。root anchor 为空，本阶段零 DB/RF/admin/profile/env/模型/网络操作。

## 阻断发现
- **B-1 无可执行 operator 链**（root 观察 1，独立复现）：`m6_execute_cli.main` 在 anchored grant 批准且 plan 校验通过后仍无条件返回 `actual_execution_not_authorized`，不构造 writer/reader/RF client、不调用任何 driver（emulated 非空 registry 下到达码即此）。零真实 IO 正确，但无条件 phase refusal 不能代替缺失的 operator。
- **B-2 无 RF 批编排**（root 观察 2，独立复现）：executor services 与 CLI **零 RF SDK 调用**；upload→async_parse→poll→逐 doc chunk 证明→index-map 写入→receipt 的编排不存在；唯一调用 RF 的是保留的 legacy `m4_build_index._build_chunks` 副本（无 MutationGate/plan 绑定/分页规则，候选 main 不调用）。`run_fixture` docstring 声称 RF 与 release 全链，函数体只到 `apply_load`；作者测试无 fake RF store、无端到端索引测试。
- **B-3 profile 写读契约不一致**（root 观察 3，独立复现）：provisioning 写 `target={db,tables}`，metadata factory 要求 `parent_db/parent_data_version/parent_manifest_sha256` → 自家写出的 profile 被 `TARGET_INVALID` 拒绝。
- **B-4 `CREATE USER … IDENTIFIED BY '%s'`**（root 观察 3，静态确认，未对连接器执行）：connector 已为绑定字符串加引号，外层再包引号将发送两个字面量。
- **B-5 `apply_load` 异常逃逸**（审阅者发现）：第二次 `batch_guard`（181–182 行，try 之外）过期与 writer 原始异常均逃逸，无受控状态/receipt（探针中 3 行已写入未发布）；guard#1 处过期则受控停止（对照）。

## 原条件逐项处置
- **IC0 (operator/provisioning code, zero IO)**：NOT MET (B-1, B-2, B-3) — zero real IO held (all 11 CLI probes refused, zero connection); but the delivered operator cannot execute under a valid permit and the RF chain is absent
- **IC1 (real plan hashes, expected CV/IV from plan)**：MET (primitives) — top file sha bound by grant; subplan digests recomputed; mutated subplan / removed key / SQL template drift / action drift refused; self-consistent mutated plan refused by grant-bound top sha; expected IV from plan, not grant self-value
- **IC2 (complete load planning + apply + readback + resume)**：PARTIAL (B-5) — exact keys carried; %s only; missing/extra/unsorted keys refused; reader readback per batch (keys/count/version/textSHA/source/parent/batch); failed readback stops unpublished; resume verifies existing rows; BUT second-guard and writer exceptions escape without receipts
- **IC3 (RF list pagination, subset vs cumulative, one chunk, MutationGate incl. parse)**：PARTIAL (B-2) — helpers correct on fixtures: unique IDs, same-name/different-ID collision refused, stalled/cap refused, overlapping pages idempotent, batch subset exact, one chunk + content sha proven, MutationGate allows exactly granted actions and refuses expired parse; but no orchestrator applies them to a real batch sequence
- **IC4 (root trust anchor, repo derivation, registries null)**：MET — anchor sha pinned; repo derived from module location; --repo redirection refused; registries null -> registry_not_anchored for every mutating command; fixture trust disallowed in production; CLI exposes no fixture/clock/trust flags
- **IC5 (pre-index permit vs post-GET release authority; payload/binding/dataset substitution)**：MET (primitives) — release payload excludes auth envelope; dataset substitution, swapped binding docs (with recomputed hash), unanchored root-labelled authority, missing binding, pointer drift and expired authority all refused; positive anchored payload verified
- **IC6 (immutable atomic version dirs)**：MET (primitives) — full64 identity; prefix collision refused; same bytes idempotent; different bytes refused; short version refused; no staging residue
- **IC7 (sys.path / mixed import order)**：MET — zero insertions across all candidate modules in mixed order
- **IC8 (provisioning driver under future permit)**：NOT MET (B-3, B-4) — canonical SELECT_PRIV/LOAD_PRIV grants, no IF NOT EXISTS, SHOW ALL GRANTS parsed exactly incl. backticked/catalog-prefixed shapes, wildcard/role/extra priv refused, permit required, exclusive profile creation; BUT profile/factory mismatch and CREATE USER quoting defect; driver never invoked by CLI (correct for phase)
- **IC9 (staged plans: init + <=3 probe + full + post-GET + publish)**：NOT VERIFIABLE — plan stages and probe keys are documented (3 keys from batch 0); the executor that would run them is not wired; server one-chunk behaviour remains unverified (correctly stated by the author)
- **IC10 (readers IV/CV keyset; old800/KB53/pins untouched)**：MET (reuse) — r2 readers unchanged in substance; r1/r2 corpus artifacts and all live originals byte-identical (freeze re-verified)
- **IC11 (process: <=2 total child launches, argv/deadline receipts)**：DEVIATION RECORDED — author reports 2 launches (budget respected) but the first failed and several in-process fixes followed; icacls nested launches are not counted by the author; not retro-authorised; no real DB/RF writes
- **IC12 (no real IO; production refuses absent activation; fixtures prove positives)**：PARTIAL — no real IO confirmed; production refusal confirmed; positive fixtures prove load primitives and helpers only — not the full chain the condition asks for
- **root_observation_1 (unconditional refusal / operator wiring)**：CONFIRMED (B-1)
- **root_observation_2 (run_fixture load-only; no RF orchestration)**：CONFIRMED (B-2)
- **root_observation_3 (IDENTIFIED BY quoting; profile/target compatibility)**：CONFIRMED (B-3, B-4)
- **root_observation_4 (expiry rechecks before every mutation)**：PARTIAL: MutationGate rechecks per call; load guard#1 controlled, guard#2 escapes (B-5); provision statements carry a single permit check up front and no per-statement expiry recheck (not exercised)
- **root_observation_5 (child launches / icacls)**：RECORDED (NB-2)
- **root_observation_6 (execution + artifact-binding probes)**：binding probes PASS on primitives (IC5); execution probes cannot be replayed end to end because no executor path exists (B-1/B-2)

## 非阻断
- **NB-1** IC8 sys.path: FIXED — no candidate module (incl. review_evidence_514, m4_release) inserts any path at import in mixed order; the author's r2 order-dependent selector assertion can no longer fail for that reason
- **NB-2** Author's 2 failed child launches + final in-process 52 pass are preserved honestly; the fixture-profile ACL path launches a nested icacls OS subprocess per profile (2 per provisioning run, also from tests) — any real run counts them toward the child budget
- **NB-3** Plan binding, load planning, readback, resume, pagination helpers, one-chunk proof, MutationGate, release payload binding, trust anchor and publish_version_dir behave correctly on reviewer fixtures (see dispositions); these are primitives, not an operator
- **NB-4** CLI `plan` without --plan reports plan_required (not plan_missing); cosmetic

## 未测/未知
- NOT_TESTED: end-to-end execution of any command under a non-null registry (no operator path exists; only the refusal was exercised with an emulated non-null anchor view)
- NOT_TESTED: real mysql.connector parameter binding / Doris DDL/GRANT/SHOW GRANTS behaviour (static reading only; no connector or server was contacted)
- NOT_TESTED: real ragflow_sdk upload/parse/list behaviour; one-chunk-per-document server behaviour (author also marks it unverified)
- NOT_TESTED: real provisioning (permit, admin_exec, profiles, icacls) — only fake admin stores and reviewer fixtures; no profile or .env was read, hashed or created
- NOT_TESTED: the author's 52-test suite was not re-run by the reviewer in the interrupted turn (the reviewer's own 71 checks were run instead); the author's child-launch receipts were not re-derived
- UNKNOWN: tool calls whose results were lost when the actual7 process exited early — the partial archive and the live root agree byte-for-byte on the 8 preserved files, but any unpublished intermediate state is unknown

## 限制
- L-1 This report is a RECOVERY of the interrupted actual7 review (same reviewer). It reuses the 71 independent checks, the freeze verification and the static readings produced in that turn; no test, probe, CLI call or OS child was launched in recovery (budget 0).
- L-2 The reviewer's script needed many iterations in the interrupted turn (fixture record identity, guard-call counting, a with-block scope error, here-string quoting, one wrong template-key set); each failure is preserved in the live root logs. One recovery verification call failed at its print step and was re-issued once (single diagnostic); its JSON was then written successfully.
- L-3 Everything is static or fixture-based: no admin/DB/RF/profile/.env/model/network IO. Doris/connector behaviour is asserted from official documentation and source reading, not from a server.
- L-4 The r1/r2 corpus, B1/B2/20/48/KB/index800 evidence was reused by SHA only, not re-run.
- L-5 Verdict scope: FAIL applies to the delivered execution_implementation (r3) as an operator; it does not retract the preparation-phase PASS (r2), which covered the plan text and primitives only.

## 官方参考
- data_model: https://doris.apache.org/docs/4.x/key-features/data-model/
- grant_to: https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/
- auth_internal: https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/
- string: https://doris.apache.org/docs/4.x/sql-manual/basic-element/sql-data-types/string-type/STRING/

## 指纹
唯一 path→sha256 共 107 行（不含自身；不含任何 profile/.env）；全部为复用的 actual7 证据与本次 in-process 恢复核验输出。
