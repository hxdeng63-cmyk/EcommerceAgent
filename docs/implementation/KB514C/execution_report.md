# KB514C 执行报告（真实候选内容定稿 + publisher 两处协议修正）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=6`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- 状态：`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`offline_candidate_ready_for_independent_review=true`；`actual_published=false`；`published_current_or_gate=false`；`runtime_compatibility_approved=false`；`local_release=false`；`full_project_complete=false`；`default_chat20=8/20`。
- 真实 HTTP/发布 = 0；未写 root approval、current、gate；未打开 live DB。写域：2 个 owned 演进 + 2 个新增 + candidate/** + 本批 docs。

## 候选（真实内容，未发布）

`knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/candidate/`，53 条：21 metric（20 注册 + readiness）/ 27 schema（26 对象 + D07 映射说明）/ 5 method（3 复用 + 2 再生）。counts 来自实际覆盖。

- `publish_ready=true`（离线内容可送审）、`released=false`、`dataset_id=null`（真实 ID 由 publish 的 ensure_dataset 产出）。
- chunk 头全部转为已签产品格式 `[commerce_kb] entry_id=… | ktype=… | kb_version=… | content_sha256=…`；正文严格等于 `entry.body`，`content_sha256=sha256("\n".join(body_lines))`。
- 20 metric code 唯一 M01..M20；M07=取消率；M10/M11/M18/M19 语义保持；原 49 条 body 全部可追。
- 确定性：`entries_sha256=124fa7e4…` 三次构建一致；同输入重建与交付 candidate 字节相同；墙钟只在 `generation`。
- 真实 publisher preflight 对该 candidate：`APPROVAL_MISSING`（零 RF）——root 未签 approval，不可发布。49 draft 仍 `publish_ready=false`。

## 旧 28 条逐 ID 去向（pending=0，每条有证据）

| 去向 | 条数 | 说明 |
|---|---|---|
| 逐字节复用 | 3 | 3 条 method，sha 等于旧已签 content_sha256 |
| 新 M-doc 替代 | 10 | 语义重建；不虚称正文复用（含初版误判为 LEGACY 的 m02/m4:m13/m4:m15，已修正） |
| 映射到候选 schema 文档 | 3 | m4_v_category_member / m4_v_order_scope / m4_v_review_evidence |
| 映射到旧端点说明文档 | 5 | 5 个 514 不存在的 D07 视图 → query_core8 与实际表；无新增 view/DDL |
| 退役 | 1 | `ads_v_sales_overview`：514 无该物理 view，旧 endpoint 不可用，不发布失真 |
| 按当前实现再生 | 3 | readiness（pointer/provider 事实）、kb_scope_and_limits、query_catalog_boundary |
| 留旧命名空间 | 3 | 已签 LEGACY_ONLY，不迁入 |

已签分类 `REUSE_EXACT=11` 是分类统计，不倒改旧报告；真实字节复用 = 3。已签 REGENERATE/REUSE_EXACT 若被判 LEGACY 即 `LEGACY_MISCLASSIFIED` 拒，不靠改名或删除凑 pending=0。

再生文档只引用磁盘已签事实：M4 pointer `1dd2efcd…` seq 2、binding `57ab2c07…` 800/800、provider 800 键实测、registry20 `c5828d11…`、DESCRIBE 快照 `4aabc006…`。边界如实：默认聊天 8/20、六类 KB 未齐、800 仅子集、三版本列依赖 legacy v2、G4 按当前应用指针 pending、RFM/Cohort/ABC 未实现不得宣称可执行。

## Publisher 两处协议修正

**A. dataset bootstrap。** preflight 不再要求 `candidate.dataset_id` 非空；要求 `dataset_name` 等于唯一 spec 名；`dataset_id` 必须为 None 或省略，placeholder（如 `pending-until-publish`）直接拒。真实 ID 由 publish 的 `ensure_dataset` 产出（新建或同名回读复用）。若 candidate 明确给出 ID，publish 在任何 doc/chunk 写入前与 `ensure_dataset` 结果核对，不符即拒。

**B. candidate 发布态。** preflight 只要求 `publish_ready=true` 加独立 root approval；candidate 的 `released` 必须为 false 或缺省，自称 true 即拒。`released=true` 只由 promoted manifest、current、gate 最后写入。reader 不变。

远端隔离、0 delete、单次 journal 恢复、CAS、approval、source 守卫均未弱化。

## 验证

- 47/47：finalizer 14、publisher 33。只跑受影响套件加必要 reader 兼容，未复跑旧 65/800/48。
- 回归要点：fresh 未预建 dataset + `id=None`/`released=false` + synthetic approval → mock 发布 → 实际 ID 进 promoted/current，reader 可读；明确错 ID 在任何 doc/chunk POST 前拒；同名既有 dataset 复用不重复；自称 `released=true` 拒；缺 approval 零 RF 拒。
- 真实 candidate 副本（Temp，synthetic approval，mock RF）：preflight 53 → 发布 53 docs、0 delete → promoted reader 读 53 条。
- 完整性：scope witness 25/25、protected645 645/645；49 draft 未改；真实 namespace 无 approvals/current/gate；E 内无新字节码；live 会话库未打开。

忠实 mock 不是真实发布；synthetic approval 仅在 Temp。

## 最终签名

- publisher：`BundleSpec(..., repo=None)`；`preflight()`（`publish_ready ∧ released∈{false,None} ∧ dataset_name==spec ∧ dataset_id∈{None,str} ∧ approval`）；`publish(*, allow_create=True, crash_after=None)`；`rollback(*, to_release_seq, expected_current_seq)`；`smoke(questions)`。
- finalizer：`build(repo=REPO, out=CANDIDATE_PREFIX, check_only=False)`；CLI `kb514_finalize_candidate.py [--check] [--out <candidate 子路径>]`。

## 仍开

root approval 与真实 publish grant；真实 RAGFlow/embedding/检索；G4 应用只读凭据（主线 Pro 续验中）；managed 会话接线；默认聊天 8/20；六类 KB 与评论扩容。

## 交 root

由 root 交同一 Flash7 审内容与两处协议 delta。通过后 root 才签 approval 与真实 publish grant。本产出者不自行审批、不派任务。
