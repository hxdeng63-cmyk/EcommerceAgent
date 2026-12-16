# M4 版本化预检建议（advisory，非审批、非实施）

> 修订 v2（2026-12-04T12:23+0800 前后）：按 M4-02-review-2 与恢复后复验修正两项事实（§8 修正记录）；新增 §9 Windows DSH shell 适配建议。仍为建议稿，不构成审批。
> 角色：辅助架构核查者，只读分析。本文与同目录 `M4_versioning_advisory.json` 仅为建议，由 root 决策、主 pro 实施、独立 flash 核验。以下所有内容均为**未实施、未通过**的提案。当前状态更新：M4-02-review-2 已正式 pass（docs/implementation/reviews/M4-02_review.md:8、:196-198），root 恢复后 verify 16 探针与 crosscheck 18 case 全过（docs/implementation/runtime/M4_post_recovery_verification.json:6-14，verify/crosscheck exit_code=0、all_ok=true）；root 已授权 03 主 pro 在原 02 三视图/注册表/client 不变前提下**显式新增** v2 evidence projection 与新 client（授权≠已实施，落地与核验在 03 阶段）。

## 1. 结论总览（四项风险能否被"独立 manifest/pointer/gate、不改已批 02 view/DDL"证成）

| 风险 | 判定 | 机制 |
|---|---|---|
| 重复 key / fanout | **可证成** | app 经已批视图做 GROUP BY dup 探针 + operator 逐表唯一性审计 + pointer.expected_counts 行数互核 |
| 崩溃恢复 | **可证成** | journal 状态机 + 不可变备份 + 重放式幂等装载 + 演练证据（镜像 D6 rehearsal 语义） |
| 切换中读一致性 failclosed | **可证成** | 写窗口 gate=closed 拒读；前后快照比对；gate↔pointer 绑定互核拒绝半旧半新 |
| wrong-text-version | **部分可证成**（补齐路径已获授权，未实施） | 发布面：operator 全量行级版本/校验和审计 + pointer 绑定；app 面：仅行数/漂移间接证据。行级 app 直证被已批视图列面阻断（m4_review_evidence.sql:8-10），root 已授权 03 显式新增 v2 projection 补齐（见 §5，未实施前不引用） |

## 2. 现状证据（精确路径/行号见同目录 JSON evidence 节）
- 两表 `DUPLICATE KEY(review_key)`（m4_tables.sql:15、:26）：引擎不阻止同 key 多行，追加即重复。
- 证据视图仅按 key 左联、不按版本过滤，且未投影 sanitized_version/text.data_version/dataset_id（m4_review_evidence.sql:18-20、:8-10；这些列在物理表存在，schema_registry:195、:229-234）。
- m4 客户端仅核 D6 pointer 与静态注册表（m4_doris_client.py:103-108、:113-117、:229/257-263），`m4_index_version` 取自静态注册表（:144 → registry:7）；无任何 M4 corpus/index 发布 gate。安装/捕获脚本亦无版本化 pointer/manifest/回滚面（m4_install_views.py:189-254、:287、:307）。
- 契约现行口径：m4_index_version 独立字段、不纳入 D6 gate（commerce_metrics_m4_v1.json:10-13）。本建议新增的是 **M4 自有 gate**，不改 D6，与此不冲突。
- 任务书既有约束已容纳本方案：M4-03:6/:9/:10、M4-04:5/:6/:10（见 JSON）。D6 可复用语义：fail-closed 状态机（d06_release.py:1078-1117）、temp+os.replace 原子写（:109-114）、前后快照防混版本（doris_client.py:229-235）。
- **[v2 修正]** M4 应用账户写路径三层实测（review-2 独立复验）：应用层 sql_guard 全拒 DML；DB 仅授 3 视图 SELECT_PRIV；引擎层对非空 sentinel 的匹配行 DELETE/INSERT/UPDATE 均 denied errno=1105（LOAD command denied），仅 WHERE 1=0 no-op 被接受且 rows_affected=0，operator 前后快照零真实行变化（docs/implementation/reviews/M4-02_review.md:33、:97-99、:127-128；G-02 治理跟踪 :138；NB-09 装载前后回归义务 :75-83）。review-1"空表 DELETE OK 推断有效写路径"已被该实测否定，本稿不再称存在已证实有效 DELETE 路径。

## 3. 最小方案（全部新增，零改动已批 02 文件）

### 3.1 新增文件面
- `knowledge/generated/m4/release/corpus_pointer.json|corpus_gate.json|corpus_journal.json`（03 用）与 `index_pointer.json|index_gate.json|index_journal.json`（04 用）：结构镜像 docs/implementation/D06/release_gate.json / active_data_version.json / release_journal.json，但 M4 自有、独立失效域。
- `knowledge/generated/m4/release/manifests/corpus__<content_sha8>.json`、`index__<content_sha8>.json`：内容寻址 manifest，只增不删（历史代次留档）。
- `knowledge/generated/m4/release/backups/<release_seq>/`：operator 写前不可变行级快照 + checksum（03/04 各自所有权脚本产出）。
- 新增只读代码 `services/m4_release.py`（03/04 执行者所有权）：M4 gate 读取/绑定互核/前后快照/探针模板。**不修改 services/m4_doris_client.py**（属 02 已送审面）；03/04/05 入口在调用 execute_m4 前后自行调用本模块。是否日后把 M4 快照并入 execute_m4 属 root 决策点（见 §6），需显式批准并重新指纹，不在本建议内。

### 3.2 pointer / gate / manifest 关键字段
- pointer：`pointer_version, release_seq（单调永不复用）, kind(corpus|index), corpus_version/index_version, d6_data_version, d6_physical_db, manifest_sha256, expected_counts{text_rows, index_map_rows, view_rows_total, text_ready_rows}, released_at, journal`。**release_seq 进 pointer 字节** ⇒ 不同逻辑发布字节必不同 ⇒ before/after sha 相等 ⇔ 同一发布，ABA（v1→v2→v1 同字复用）消除；回滚写**新 seq tombstone**（state=empty），不回抄旧字节。02 注册表 `m4-index-not-loaded` 原样不动（如实=02 捕获时未装载），真实 index_version 只活在 index_pointer。
- gate：`gate_state(open|closed), bound_release_seq, bound_manifest_sha256, d6_data_version, updated_at, reason`。读侧必须校验 gate 绑定 == pointer 当前字段，半旧半新（多进程先后读）即拒 `M4_MIXED_STATE`；updated_at 使同 release 的 open→closed→open 也变字节，中查询切换必被漂移检查捕获。
- manifest 内容 hash 边界（identity 只含决定语料/切片/Embedding 空间的输入，且必须在**上传/嵌入前**可完全决定）：corpus 收 selection_rule_id/seed/strata/排除计数、9 源 CSV sha、D6 dv、契约与注册表 sha、N、逐 key{order_id, source_ordinal, review_score, raw/sanitized sha256, sanitized_version}；index 收 corpus content_sha256、切片参数、embedding 模型 id+真实维度、doc/chunk 编号方案版本。**RAGFlow dataset/doc/chunk 实际 ID 与服务端 hash 是上传后才生成的输出，一律不进 identity**。输出绑定走**独立 binding_manifest**：上传完成后由 04 执行者写 `knowledge/generated/m4/release/binding/index__<content_sha8>.binding.json`，绑定 {corpus_version, index_version, dataset_id, doc_id↔review_key 映射聚合 sha, 服务端返回 hash, bound_at}，经 index_pointer 的 `binding_sha256` 字段引用——identity 不依赖输出、binding 不回流 identity（无循环）。**排除出 identity**：run_id、墙钟时间（入 envelope）、输出/报告路径、当前 pointer 值、query/rerank/report policy（独立 `m4_query_policy_v1.json` 承载）。同 content_sha256 重试派生同 index_version ⇒ 稳定指向同批；任一语料/嵌入输入变化 ⇒ 新 index_version，后续 query/report 变更不触发重嵌。

### 3.3 状态机与顺序（corpus 与 index 同构）
状态：`idle → switching(journal) → released | rolled_back`；`switching/rollback_failed/损坏/矛盾` 一律 failclosed（镜像 etl/d06_release.py:1098-1113）。
- 安装（03 首载为例）：①gate=closed 落盘（首载前读者全拒）→②冻结 manifest（选择可重跑一致）→③journal=switching→④全量替换装载（先 DELETE 当前受控快照行再 INSERT 暂存集；**禁止追加**，DUP 键下追加即 fanout）→⑤operator 审计（见 §4）→⑥os.replace 写 pointer(seq=1)→⑦**journal 收口核验**（pointer/gate/journal 三件互核一致、步骤链完整——镜像 etl/d06_release.py:1098-1113 的矛盾/半切换拒绝）→⑧gate=open+绑定→journal=released。**gate=open 的前置条件是 journal 已收口一致**；⑦不过则 gate 保持 closed。
- 重试：失败停留在 ④/⑤/⑥ 时 gate 保持 closed，读者持续拒；重试=重跑④⑤（目标态幂等），旧 manifest/备份永不删。
- 回滚：gate=closed → 恢复 backups（或清回空代次）→ **发布新 seq/epoch 的 tombstone pointer（state=empty；epoch=release_seq 单调位，绝不回抄旧字节、绝不复用旧 seq）**→ journal=rolled_back（收口态）。索引侧回滚=pointer 退至 binding_manifest 标识的上一 index release（同样以新 seq/epoch 发布），RAGFlow 旧 dataset 不删。
- 崩溃恢复：journal 卡 switching → 读者拒；operator 从④重放或走回滚；演练产物存 docs/implementation/M4-0x/（镜像 D6 rehearsal 证据面）。

### 3.4 读侧协议（app 可见面，03/04/05 入口统一走 services/m4_release.py）
1. 固定序读 gate→journal→pointer，绑定互核；2. 前快照（M4 pointer/gate sha + 既有 D6 快照）→ 执行受控查询 → 后快照全等才提交结果，否则丢弃（扩展 services/doris_client.py:229-235 同语义）；3. 证据查询前跑两条受控探针：视图 GROUP BY review_key HAVING COUNT(*)>1 → 0 行（fanout）；各 expected_counts 行数互核（静默行变化/半装载）；4. gate 非 open / switching / 绑定不符 / 探针不过 → 拒绝，禁止降级输出。

## 4. app 可见证据 vs operator 发布审计 分界

| 证据 | 面 | 载体 |
|---|---|---|
| 版本发布态/漂移/半切换 | app 可见 | pointer/gate/journal 字节 + before/after 快照 |
| fanout、行数漂移 | app 可见 | 视图探针 + expected_counts 互核 |
| 逐行版本/校验和一致、唯一性、装载溯源、备份完整性 | operator 审计 | 审计 JSON（写后证明：每 key≤1 行、data_version==pointer.dv、sanitized_version==corpus_version、计数==manifest.N、逐 key sha 复算）绑定 manifest_sha 进 pointer |
| 文本行级版本直证（读时逐行） | **现状不可** | 见 §5 残余缺口 |

## 5. 残余缺口（如需补齐，须 root 显式批准的版本化新增）
- **wrong-text-version 读时直证**：已批视图不含 t.sanitized_version/t.data_version，且不可改。[v2 更新] root 已授权 03 主 pro **显式新增** v2 evidence projection 与新 client（新增 view SELECT，非静默修改）——即 §5 原建议的补齐路径已获授权；落地后 M4_VIEWS 白名单 v2 + 注册表重捕获仍须按显式版本化变更执行并独立核验。授权≠已实施：本稿仍按"发布面证成 + 行数探针"为当前唯一可证边界，v2 投影未通过 03 审批前不得引用。
- **应用账户写路径（v2 修正）**：review-2 独立复验否定 review-1 的"有效 DELETE 写路径"推断——匹配行 DELETE/INSERT/UPDATE 引擎层均 denied（errno=1105），仅 WHERE 1=0 no-op 接受且 0 行变化（docs/implementation/reviews/M4-02_review.md:33、:127-128）。**保留义务**：M4-03 装载前后各复跑一次隔离 fixture（m4_probe_dml_dup/uniq sentinel）写权限回归，记录 errno/rows_affected 与 operator 前后快照；出现任何真实行变化立即阻断并通知 root（NB-09，:75-83；G-02，:138）。文件 gate 不承担 DB 级写阻断职能，写路径异常由该回归探针与 expected_counts/审计事后发现。
- 02 注册表中 `m4_index_version:"m4-index-not-loaded"` 保持原样不动（如实=02 捕获时未装载）；真实 index_version 只活在 index_pointer，避免改已批注册表。

## 6. root 决策点
① 是否接受"caller 层校验、不改 m4_doris_client.py"为 03/04/05 前置；② v2 projection 已获 root 授权（未实施）——03 落地时按显式版本化变更走白名单 v2 + 注册表重捕获 + 独立核验；③ gate 文件落点（knowledge/generated/m4/release/ vs docs/implementation/M4-0x/release/）；④ 05 要求 corpus 与 index pointer 双 open 且同 dv/corpus 绑定一致方可出带评论结论（G4）；⑤ §9 shell 适配三项建议的实施与否。

## 7. 最少测试（6 条）
1. gate closed/switching/journal 未收口 → 读者拒（fixture 状态目录单测）；2. gate↔pointer 绑定不符 → M4_MIXED_STATE；3. ABA：模拟 v1→v2→v1 有/无 release_seq，验证含 seq 时漂移必检；回滚 tombstone 必须携带新 epoch（旧 seq 复用即失败）；4. fanout 探针：合成 dup 行检出、唯一行通过；5. 崩溃演练：装载中途 journal=switching → 读者全拒，恢复/回滚后审计通过、manifest 历史完整；6. 幂等重试：同 manifest 重装两次，行数/唯一性/视图行数==基表行数，无追加。另（04）：identity 前置性测试——上传完成前 index content hash 可计算且与上传后输出 ID 无关；binding_manifest 写入后 identity 哈希不变（无循环）。

## 8. 修正记录（advisory v2）
1. **DELETE 写路径表述纠正**：v1 稿（含 §5 与 JSON residual_gaps）沿用 review-1"空表 DELETE OK → 有效写路径"推断；review-2 以非空 dup/uniq sentinel 独立实测否定——匹配行 DELETE/INSERT/UPDATE 均 errno=1105 denied、仅 WHERE 1=0 no-op 且 0 行、前后快照零变化（M4-02_review.md:33、:127-128）。本稿已全文改为"未证实有效写路径"，并保留 NB-09 装载前后隔离 fixture 回归义务（:75-83）。恢复后 root 复验 verify/crosscheck 全过（M4_post_recovery_verification.json:6-14）。
2. **index identity 前置性纠正**：v1 稿把 RAGFlow dataset_id 列为"作 binding 记录"但未明确其输出属性；现明确 dataset/doc/chunk 实际 ID 与服务端 hash 均为上传后输出，一律不进 identity；改用独立 binding_manifest 在上传完成后绑定输出 ID/hash，经 pointer 引用，非循环（§3.2、§7-04 项）。
3. **状态机补强**：gate=open 前必须 journal 收口一致（新增步骤⑦）；回滚 tombstone 明确"新 seq/epoch"，杜绝旧 seq 复用（§3.3）。

## 9. Windows DSH shell 适配建议（有界只读调查；不操作，root 协调实施）
**现象**：CLI 0.2.2-rc.3；dsh-base Windows 禁 tool-bash 启 tool-pwsh；web-app 禁 host 两 shell 行、由 session preset 挂载；恢复后原 flash 会话声称 local shell unavailable。
**实查事实（均当前安装树内核实）**：
- 平台门控（宿主层）：`@deepseek-ai/dsh-base/cordis.patch.yml:249-251`（bash-sandbox 禁于 win32）、`:255-257`（pwsh-sandbox 仅 win32）、`:281-283`（tool-bash 禁于 win32）、`:285-287`（tool-pwsh 仅 win32）；`dsh-base/README.md:72,94` 明示两栈互斥配对、手工翻转须同时禁两 pwsh 行并复启两 bash 行否则 profile 加载失败。
- Web 面宿主行禁用：`dsh-web-app/cordis.patch.yml:517-521`（tool-bash 与 tool-pwsh 两条 host 行均 disabled，注释 :497-506 说明改由每 session 挂 preset）。
- 四个出厂 preset 均已按平台正确配对挂载（**"旧 preset 只挂 bash"假设对 0.2.2-rc.3 出厂件不成立**）：`dsh-web-app/presets/standard.patch.yml:21-26`、`ptc.patch.yml:21-26`、`cordis.patch.yml:24-29`（均 tool-bash 禁于 win32 / tool-pwsh 仅 win32）、`minimal.patch.yml:44-68`（persistent 孪生行同门控）。默认 preset=standard：`dsh-web-app/cordis.patch.yml:616-620`（`default: standard`）。
- 工具定义名 `pwsh`：`dsh-tool-pwsh/src/index.ts:408-410`。
- 用户层无覆盖：`C:\Users\Administrator\.dsh\profiles\web\cordis.patch.yml` 全文无 bash/pwsh/tool 行（仅 :5-6 pixel-skin disabled 等），即 Web 编辑器未剥离 preset 的 pwsh 行（standard.patch.yml:2-3 所述按 id 覆盖机制未被触发）。
- 反证：本核查会话（lead）本轮已多次成功执行 pwsh 工具 → 宿主 pwsh 运行时与 Windows ACL 沙箱 runner 在 0.2.2-rc.3 下工作正常；"local shell unavailable"是**会话面**问题而非宿主面故障。
- 会话预设保留机制：`dsh-agent-preset-registry/src/index.ts:53`（registry 保留 live Agent 的 preset 修订）、`:357-369`（session 已开始即 `agent-preset/locked`，不能重选）；`dsh-session-query-sqlite/src/index.ts:178` 有权威 `agent_preset` 列。
**未知（如实）**：两个 crew 会话缓存（session-32617817…/session-c84bced9…，C:\Users\Administrator\.dsh\storages\session_projcache\sessions\）仅能确认权限 preset=danger-full-access，agentPreset 值未能从缓存提取；权威值在 session sqlite 的 agent_preset 列，本轮未定位该 DB 文件路径。受影响 flash 会话启动时挂载的 preset 修订内容无法从当前安装树还原（旧版本已不在盘上），故"旧修订缺 pwsh 行"只是与锁定机制相容的假设，未证实。
**判定**：出厂 preset 无缺陷、无需改配置；最可能机制是该会话保留**升级/重启前挂载的旧 preset 修订**（或其派生子会话继承同修订，dsh-subagent/src/child-agent.ts:193 附近的 composeFrom 继承），旧修订若无 pwsh 行则 Windows 禁 bash 后该会话无 shell。
**最小建议（三项，均建议给 root，不执行）**：
1. 不改任何 preset/gating 配置；明确禁止翻转 win32 门控或单独复启 bash（违反 dsh-base/README.md:72 配对要求会导致 profile 加载失败；且装机策略即 pwsh-only）。不接受版本豁免、不绕过权限、不用浏览器逃逸替代修复。
2. 受影响 flash 会话 preset 已锁定（agent-preset/locked），无受支持的就地补挂工具路径；最小正确做法 = root 把剩余审批/复核工作派给**新会话**（本就符合"不同会话审批"治理），新会话按 default standard 挂载即含 pwsh。
3. 验证配方（只读）：新会话内确认工具面含 `pwsh` → `pwsh -Command "Write-Output ok"` 退出 0；必要时以 session sqlite `agent_preset` 列核对受影响会话实际 preset id（列位置 dsh-session-query-sqlite/src/index.ts:178）。

（本文件为建议；不构成任何阶段已实施/已通过声明。）
