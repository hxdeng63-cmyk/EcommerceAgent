# KB514-COMPAT-INVENTORY 独立审阅报告（Reviewer）

- 审阅方: native DSH-flash, session `01a234d9-68b8-72f3-9b26-3458367cb12e`（与作者 `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869` 不同session）
- 裁决: **PASS_PLANNING_ONLY_BLOCKED_FOR_EXECUTION** — 盘点事实全数成立（42/42 独立检查、28/28 逐条核验），但属 planning_only；实施被授权边界阻断。
- planning_only=true；compatibility_approved_for_runtime=false；local_release_approved=false；full_project_complete=false

## 1. 冻结与身份

| 项 | 结果 |
|---|---|
| 停写清单 SHA256 | `80d83bf8f2c023f98da49225fcf054081439cc9f733ade4d007acaa7d2f4b863` 实测一致 |
| 冻结文件 | 10/10 逐字节一致 |
| 作者证据哈希面 | 矩阵 evidence 26 引用全部实测一致（MAN/CUR/GATE/JR/STG/PRE/POST/IDXP/IDXM/BIND/CORP/PM/SIDE/RECON/PROBE/RJ/DVA/DEV/MC07A/SCOPE/IFMAP/REB/REL/RD/RL/BB/BC/D06A/D06G/LED/PROT/U3/G1/G3/V2T/D07T/M5REL/M5REV 等） |
| live 身份 | kb_manifest.json `6fc93719…` == pointer == journal seq4；gate open seq4 |

## 2. 28 条逐条核验（独立重算，非采信）

- entry_id：28 条唯一；manifest == 矩阵 == pointer.bindings 三方集合相等。
- content_sha256：`sha256(body_lines 以\n连接)` 28/28 重算一致（manifest==矩阵==pointer binding）。
- 来源：source_path 存在 + 实测 SHA == 声明（28/28）；矩阵 source_sha256_now == 实测（28/28）。
- ktype：schema 12 / metric 11 / method 5，四处口径一致。
- disposition：REUSE_EXACT 11 / REGENERATE 14 / LEGACY_ONLY 3 / BLOCKED 0；**REUSE_EXACT 中 5 条的全部目标对象在候选 514 库不存在**（ads_v_sales_overview、m01×2、m04、m10）→ 正文字节可复用 ≠ 运行时兼容。

## 3. 关键独立复核点

1. **DV-04 改标签复用（4/24）**：独立解析演练 journal derived_plan 派生 manifest——body_lines 28/28 相同、content_sha 28/28 相同、data_version 改标 514；逐条比对 entry.source_sha256 与 rebound source_bindings：**一致 4 / 不一致 24**（作者声明属实）。24 条不一致 = entry 仍指旧 registry sha `147213af…` 而 bindings 指改标后新 sha `57eb9d29…`，同一 manifest 内部矛盾 → relabel 复用不可替代 REGENERATE。
2. **514 候选库对象面**：probe 实证 26 对象 = 23 表 + 3 个 m4 视图；**无任何 ads_*/dws_*/v_* 视图**；旁库 `_m19v1` 仅 2 张 dwd_rt 表。D07 类条目所引视图在 514 不存在，复用全部条件化于 DV-04 切换。
3. **800 评论索引配对**：index_pointer released seq2，expected_counts 800/800/800，dv=b1bc，index_version `b80e9cc0…`，index manifest `daf24bbc…` 实测一致；KB manifest m4_index_observed 相容。统计 DV 变更（b1bc→514）不自动迁移检索索引，分母分离纪律成立。
4. **113 代表评分修复**：冻结证据定位——DV-01（113 单 rep<MAX；M16 分子差 57：14,494 vs 14,437）、DV-02/rev2（rep<MAX 113；M16 14,494）、DV-03/rev2（方向 57/0；候选 vs D04 差 0）。**检索评论面（800 docs 钉在 b1bc 索引）与 514 评论表的行级对账未见 artifacts**——仅结构证据（同 raw_snapshot_hash `b_8f61fb4d2d721259`；loader 重跑后 ods_diff=[]）→ 列为待验证，不签兼容。
5. **M07 真值冲突**：wiring matrix（MC-07A/revision3，sha `d692b367…`）M07 行=state_customer3/「state 分布」；expansion v2 合同 `m07_order_cancel_rate` = order_status=canceled/全部下单。root 真值=取消率；作者拟增 doc 清单语义正确，但引用面含错误行 → D7 批准前必须修正。
6. **M19**：binding classification_source=rules_v2（`2127d8d5…`）；合同明示「不称人工金标/客观投诉真值」；m19_query 经 MC-07B1 root adoption 正式签收，`services/commerce_metric_expansion/m19_query.py` 在位。
7. **MC07A 边界**：limited adoption verdict=pass 明文 deferred「Exact KB old/new document/metric compatibility map」且「pending root approval is not compatibility evidence」；其 actual_interface_map 将 entry_count=28 记为 core8 6+8+6+m4 6，与实际 12/11/5 不符（作者 flag 属实）。
8. **接口事实抽查**：`services/commerce_knowledge_release.py` 含 KB_VERSION=commerce-m5-kb-v1 常量、classify_chunks good/stray 四重判据（entry_id/ktype/kb_version/body-sha）、publish(rf, allow_create) 无 bundle 参数；`services/commerce_knowledge.py` 只读硬编码 `knowledge/generated/commerce_m5/release`、KTYPES 固定 → B1/B3 事实成立。

## 4. Blocking（整体 verdict 与之一致）

- **BLK-AUTH-645 [BLOCKED]**：推荐拓扑(D4 hybrid=不可变bundle+改旧live-slot指针)与备选(new_path_with_routing=改受管消费者)都触碰protected645/受管面；root未释放任何645权限，按root裁决两路线均不可视为可直接授权。verify D6 独立证明 DV-04 derived_plan 将改写 live-slot kb_manifest/current/gate；A4 证明 live-slot 路径在645清单内。
  - 证据: U1 protected645 manifest contains knowledge/generated/commerce_m5/{kb_manifest.json,release/current.json,release/gate.json,...}; DV-04 rehearsal derived_plan keys (recomputed)
  - 后果: implementation_plan 的 build/publish/rollback 在 root 显式裁决(D3/D4/D5)前不可执行；替代路线=全新版本目录 knowledge/generated/commerce_kb_514/（645外）+ 新 reader/publisher 适配器 + 受管入口，凡触及现有受管消费者处仍需 source_evolution_authorization
- **BLK-RUNTIME-DV04 [BLOCKED]**：11条REUSE_EXACT是正文字节可复用而非运行时兼容：5条全部目标对象在候选514库不存在(ads_v_sales_overview、m01×2、m04、m10)，其余依赖DV-04九视图切换后语义；DV-04未激活(演练rolled_back epoch3；candidate_activated=false；RB-1/RB-2未闭合)。
  - 证据: Temp/mc_author/MC-07A/revision3/cand_views_probe.json; DV-04 rehearsal journal state=rolled_back
  - 后果: compatibility_approved_for_runtime=false；不得在DV-04激活前以28/800 compatible口径宣称514运行时兼容
- **BLK-M07-TRUTH [BLOCKED_FOR_D7_APPROVAL]**：作者引用的wiring_source M07行(state_customer3/state 分布)与expansion v2合同 m07_order_cancel_rate(order_status=canceled/全部下单订单)冲突；root真值=M07取消率。作者拟增doc清单语义正确，但其批准真值引用面含错误行。
  - 证据: metric_wiring_matrix.json sha d692b367... M07 row text; commerce_metric_expansion_v2.json m07_order_cancel_rate.aggregation
  - 后果: D7批准前必须以expansion v2(上游MC-01 metric_contracts_v2 sha eb25ee54...)为准修正wiring matrix M07行；否则拟增doc批准链路含假真值
- **BLK-113-RETRIEVAL-PENDING [OPEN_MUST_NOT_CLAIM]**：113代表评分修复的统计影响有冻结证据(113单rep<MAX；M16分子差57=14,494/14,437；方向57/0；候选vs D04差0)；但检索评论面(800 docs, index b80e9cc0钉在b1bc)与514评论表的行级差异未见于已核artifacts——仅结构证据(两批次同一raw_snapshot_hash b_8f61fb4d2d721259；loader重跑后ods_diff=[])。
  - 证据: DV-01/execution_report.md; DV-02/revision2/execution_report.md + dq10_ext_result.json
  - 后果: 检索评论是否受514切换影响=待验证(需b1bc↔514评论行级对账或等效索引复检)；未实测不得签兼容
- **BLK-V2-VIEW-MIXED [BLOCKED_FOR_SWITCH_SCOPE]**：m4_v_review_evidence_v2 不在DV-04九视图切换集内、候选库亦无该视图；模板含数据版本变化须重装(fail-closed)注记；切换后其FROM仍指旧物理库=混版。
  - 证据: RJ.plan 9 views recomputed (no v2); services/sql/m4_review_evidence_v2.sql sha 14e64465...
  - 后果: D8须由root二选一(扩切换集重指候选库 vs 正式声明legacy-only)；未决前m4评论证据链在514下不闭合

## 5. Non-blocking

- **NB1**：DV-04改标签复用会产生内部不一致manifest：24/28条entry.source_sha256(旧147213af...)与rebound source_bindings(新57eb9d29...)互相矛盾——独立重算证实作者consistent4/stale24声明；正文/content_sha 28/28未变。relabel不能替代正式REGENERATE，与作者headline一致。
- **NB2**：LEGACY_ONLY两条(m4_review_index_map/m4_review_sanitized_text)正文含[定义 SHA：None]字面缺陷，作者据实标注并给出仅可带index_version钉住标注复用/建议重建条件；n10 m4_v_review_evidence_v2 因不在候选库与切换集而LEGACY_ONLY，判定合理。
- **NB3**：MC07A actual_interface_map 的 entry_count=28 类别拆分(core8 schema6+metric8+method6+m4 schema6)与manifest实际12/11/5不符——作者flag属实已确认；MC07A采纳记录需后续轮修正该map行。
- **NB4**：作者evidence_manifest 34项检查全pass；审阅方独立42项检查全pass，重叠关键项结论一致，未发现虚报。
- **NB5**：计划 proposed_not_implemented 命令(kb514_build_entries.py --bundle/--parent-manifest/--expect-parent-sha；kb514_publish.py precheck/publish --execute --expected-active/--expected-seq/rollback --restore-from)与既有发布器常量不可覆盖、无bundle参数的事实相容；新bundle目录在645外，符合新版本目录+新适配器替代方向，但新脚本尚不存在(计划如实标注未实现)。
- **NB6**：12个新指标doc=拟增非已发布；M19口径(rules_v2规则分类、非人工金标、coverage≠投诉率)与m19_query正式签收(MC-07B1)核实无误；M07语义冲突见BLK-M07-TRUTH。
- **NB7**：会话/bundle版本钉住与失败恢复(verification.session_pin/failure_recovery；_KNOWLEDGE_CACHE列为U3演进项D6)为计划级安排，未实施未验证；实施时须按指针身份(manifest_sha256+release_seq)键控并fail-closed。

## 6. 局限

- 审阅方禁令下未执行任何DB/SQL/HTTP/API/服务网络/git/作者脚本；ROWS_EQUAL、rehearsal metrics_equal等统计等值采信自冻结artifacts(哈希已核)，未重算。
- 作者脚本仅按文本抽查(publisher/reader/release模块grep)核B1/B3事实，未全量读源码。
- file_scope 59路径仅核证据哈希面与保护归类抽样，未逐路径全审；M5REL/M5REV等采纳文件哈希已核但未逐字审内容。
- 真实embedding/retrieval验收(B7)与本机版本恢复演练未执行且本轮不要求；六类知识覆盖/评论扩容/M6/M7/V1不在本盘点完成范围；生产部署不要求。
- 本盘点不等于core8适配器冻结(B8)或DV-04激活(B6)。
- reviewer对provider/model身份(yijing/glm-5.4)仅采信停写清单声明，无法自证。

## 7. 对 root 的下一步建议

- R1: 对D3/D4/D5作显式拓扑裁决(建议: 645不动，新版本目录+新reader/publisher适配器+受管入口; 若选hybrid指针切换须单项受保护放行+旧字节归档)
- R2: D7批准12拟增doc来源清单前，先修正MC-07A/revision3 wiring matrix M07行(以expansion v2 cancel_rate为准)，并补b1bc↔514评论行级对账或等效索引复检以闭合BLK-113-RETRIEVAL-PENDING
- R3: D8就m4_v_review_evidence_v2在514的归属(扩切换集 vs legacy-only)作决定
- R4: 批准后按implementation_plan.build_steps施工; 任何publish/smoke/verify-views前由root确认645/受管放行范围; 本轮不批KB发布

## 8. 指纹（真实绝对路径 + 64hex）

| 文件 | SHA256 | 角色 |
|---|---|---|
| `C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514_compat_inventory_v1\review\verify.py` | `08766374ad556c1d8ae568a2d502828f665ad88623b11cdba8e08b03aa1b2934` | 独立核验脚本（197 行，纯标准库，只读） |
| `C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514_compat_inventory_v1\review\verify_result.json` | `832885d925a8aedae35be37a221ffb539cbef5fb1c16a71c57f1428aa15f8f85` | 核验原始结果（42 检查全过 + 28 行逐条） |
| `C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514_compat_inventory_v1\review\review.json` | `80657c6d926121511e049e7d3cd10245254b207f0645afb52f317179d428d592` | 本审阅 JSON（机器面） |
| `C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514_compat_inventory_v1\review\review.md` | 本文件写入于最后，不自含哈希 | 人读报告 |

---
本审阅仅签：实际盘点成立 + 计划作为计划成立；不签任一兼容映射已激活或可运行；实施权限归 root。
