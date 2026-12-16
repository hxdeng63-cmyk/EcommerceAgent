# DV-01 修订 2：闭合 review-1 三项阻断的下一阶段方案

- stage：DV-01（revision 2）　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：15（原作者 CLOSED14；会话公开采样「preparing turn 15」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；方案：[design_proposal.json](design_proposal.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)。

## 本修订做了什么、没做什么

- **复用、未重跑**：首版 13 条真实只读 SQL 基线与独立复算（22/22 通过）的结论原样复用。首版工件与负面记录的字节未动。
- **只读补证**（真实 Doris，读前后 active pointer / gate 零漂移）：M13 的 M4 资格与 DWS 分列核对；9 个视图的 live DDL 用 operator root 只做 `SHOW`。
- **仅设计、未执行**：候选库未建、未发布、未切换、未写库；未改任何既有源、SQL、视图、GRANT、pointer；不起停服务；不提交 git。

独立审批的结论是：真实基线实测与独立复算全部通过，fail 只因设计三处阻断。本修订逐项闭合。

## 一、闭合 DV-01-BLOCK-1：候选库命名

订正为 `etl/identity_d06.py` 的实际规则：库名用 **dv 前 12 位**；代次由 `GENERATIONS=('primary','rehearsal_b')` 枚举，`derive_generation_db` 给出 base 或 base`_r01`；release 侧 `CAND_DB_RE` 同形。首版误写 dv16 和任意 `_rNN`，已删。新代次（如 `_r02`）须 root 先扩展枚举，不自行放宽。

短前缀碰撞的可测试处理：候选库已存在且其 manifest 的 data_version 不等于新 dv → 直接拒绝，不覆盖。

## 二、闭合 DV-01-BLOCK-2：identity 固定路径 vs 版本化新增实现

**实际规则**：`data_version = sha256(json{12 项 semantic_inputs})`，其中 11 项按固定路径取哈希（含 `transform = etl/d06_transform_dq.py`、`ddl = warehouse/sql/doris/ddl_commerce_dw.sql`）。

**问题**：现存 `compute_data_version` / `resolve_loaded_target` / `bind_manifest` 只认固定路径。若新实现在新文件，固定路径哈希不变，新 dv 会等于旧 dv——旧函数不能无改造识别新实现。

**显式适配**（不改旧模块、不猴补、不改标签）——新增 `etl/dwd_rep_d04/`：

| 文件 | 职责 |
|---|---|
| `transform_dwd_rep_d04.py` | DWD 修正实现：`rep_review_score` 改为 D04 代表评分；新增 `rep_review_score_max` 保留原 MAX 口径 |
| `ddl_dwd_fact_order_rep_d04.sql` | 仅 dwd_fact_order 两列的候选 DDL 片段与注释；其余 22 对象沿用原 DDL（字节 SHA 作继承输入） |
| `identity_ext.py` | 调 `identity_d06.semantic_inputs` 取 11 个继承键，追加 3 个新键（新 transform / DDL / identity_ext 自身的真实字节 SHA）；键集是旧键集的超集，同源同继承语义下新 dv 必不等于旧 dv |
| `load_manifest_ext.py` | 复用 loader（不改），在 manifest.identity_inputs 写入全部键（含新键） |
| `verify_manifest_ext.py` | **统一校验入口**：继承键按原强度 + 新键逐键 + 九源 sha + `db == derive(dv_ext, gen)` |
| `dq10_ext.py` | 复用原 DQ10（不改），加两项 DWD-REP 对账 |
| `release_ext.py` | 复用 d06_release 状态机与切换（不改），只替换校验入口与 dv 来源 |

装载、transform、DQ10、release 全部以同一份 manifest 为唯一输入，都认 dv_ext。旧 D06 实现与 D04 契约零改动。

## 三、闭合 DV-01-BLOCK-3：候选阶段 M4 隔离读取

**问题**：13 个 M4 查询模板硬编码 `commerce_dw.m4_v_order_scope`；`m4_doris_client` 的 `APP_DB` 固定为 `commerce_dw`，并强校验注册表等于 active 版本。候选视图落候选库后现有客户端读不到；伪装 active 会破坏 fail-closed。

**方案**：
- 候选专用安装器只连候选库、只 `CREATE VIEW`，不复用直接写 `commerce_dw` 的 d06_release M4 路径。
- 新建 `services/m4_doris_client_cand.py`：显式候选 `APP_DB`（须匹配 `CAND_DB_RE` 与派生结果）、allowlist 限定候选库、`--registry-dir` 指向候选注册表副本、对 active pointer 与候选 manifest sha 双快照。
- 13 个查询模板的候选副本放 `services/sql/cand/`，只把 `commerce_dw.` 换成 `{CAND_DB}.`，其余逐字不变。生产模板零改动。
- 运维只读核对：用 `SHOW CREATE VIEW` 确认候选视图引用全落候选库，再用候选客户端跑权威查询与对账。

主库、18 个旧物理库、GRANT、gate / pointer / journal 一律不变。候选不冒充 active。

同版本重跑：label 幂等跳过，run_id 独立，dv_ext 不变。半成品停机：manifest 标 INTERRUPTED，候选库隔离，active 不受影响，重跑按 label 续装。

## 四、切换（独立一段，未执行）

**live DDL 核对结果**（本回合只读）：5 个稳定视图、3 个 M4 视图、d07 视图都指向 active 候选库；`ads_v_sales_overview` 经主库视图传递；`m4_v_review_evidence` 同时引用主库的 M4 元数据表。所以切换对象是 **9 个视图 + 3 份注册表**，不只是 D06 五视图。

**保持 gate 关闭的步骤**：前置校验与 journal 预备 → gate 关 → journal 写入 9 个旧定义与旧注册表 sha → 切 4 个直接引用视图 → 切 M4 三视图与 d07 视图 → 重生成 active 侧 m4 / d07 / KB 注册表 → **gate 仍关时用运维只读跑八项指标与 DWD-vs-D04 对账** → 全部通过才写 pointer、journal released、gate 开。任何一步失败走回退。

**跨进程读**：gate 关时全部客户端拒绝；gate 开后旧注册表未重生成则客户端 fail-closed 拒绝，不会错读。所以注册表重生成必须在 gate 开之前。

**回退还原整套可读状态**（可测试）：恢复 9 个视图定义 → 恢复 3 份注册表旧字节 → 恢复 pointer → journal rolled_back → gate 开；然后断言 9 个视图 sha、3 份注册表 sha、pointer sha 与 journal 旧值逐一相等，且八项指标查询结果等于切换前基线。全部相等才算还原。

**证据分开存档**：数据内容指纹（identity_inputs + dv_ext）、查询版本（每次查询前后 pointer / gate sha）、历史证据（U3 报告绑定的旧 dv）三者分开；不重写指针把旧产物冒充新版证据。

M4 corpus / index 当前为 not-loaded。切换时若仍 NOT READY，新 dv 的 index 字段保持同值不伪造就绪；若 corpus / index 绑定旧 dv 且无法重生成，则明确阻断切换。

## 五、数字确认与八项指标

- 订单 **99,441**；rated **98,673**（所有有评分订单）/ unrated **768**；和等于总数。
- 多评论订单 **547**（最多 3 条/单）。首版 tie-break 查询的 `multi_orders` 别名实为 98,673，已更名。
- D04 vs DWD MAX：**113** 单不同，全部 rep < MAX。差评 **14,494 vs 14,437**。`bad_d04_good_max=57` 的意思是 MAX 把这 57 笔 D04 差评划成了非差评；反方向 `bad_max_good_d04=0`。
- **M13 补证**：M4 资格 96,470 / late 6,534 / on_time 89,936；DWS 23 个月合计同为 96,470 / 6,534，逐月 0 差异。任务提示的「DWS 分母不同」在本数据上没有观测到，如实记录；权威口径仍是 M4 订单资格，不以 DWS 替代。
- 候选 DDL：`rep_review_score` 改为 D04 口径，新增 `rep_review_score_max` 保留旧最大值作诊断，两列加注释（live DDL 现无注释，是语义陷阱的来源）。

| 指标 | 权威查询 | 粒度 | 分子 / 分母 | 误差边界 |
|---|---|---|---|---|
| M01 | dws_sales_monthly.revenue | ym | 商品金额 | 0 |
| M02 | dws_sales_monthly.orders | ym | 订单计数 | 0 |
| M04 | ads_v_sales_overview | ym | M01 / M02 | 展示 2dp |
| M10 | dws_sales_monthly.mom_pct | ym 对 | 环比 | 2018-08 NULL；2017-01 不可比 |
| M11 | ads_v_category_monthly_d07 | ym×品类 | 类别 / 总额 | share 6dp |
| M13 | m4_v_order_scope WHERE m13_eligible=1 | 订单→late/on_time | 6,534 / 96,470 | 与 DWS 一致（实证） |
| M15 | m4_v_order_scope WHERE score_rated=1 | 订单 | 98,673 / 4.0864 | 4dp |
| M16 | m4_v_order_scope | 订单 | 14,494 / 98,673 = 0.1469 | 误用 MAX 则差 57 |

指标覆盖保持 8/20。

**候选后的对账**：must-equal 为上表全部数值加 99,441 / 98,673 / 768 / 547；must-change 恰好两项——候选 DWD 与 D04 的差异数从 113 变 0，MAX 列原样保留。任一不满足即拒绝。

## 六、未实际覆盖的分支

- NULL-answer-last 分支：当前数据答复时间为空的评论为 0，未被触发。
- `score_valid` 语义：视图无该列，有效分用 1–5 区间表示。
- tie-break 复算在视图列进行；候选 DWD 原表上的复算留 DV-02。
- M4 corpus / index 的 NOT READY 兼容性未实测。
- dv12 碰撞、半成品停机、同版本重跑、切换与回退：均为可测试设计，未演练。

## 七、待 root 定稿

- `GENERATIONS` 是否扩展。
- `services/m4_doris_client_cand.py` 与 `services/sql/cand/*` 是否可接受为新增生产旁路文件。
- d07 / KB 注册表重生成是否属 DV-02。

## 收尾

写完即停。设计修订不执行写 SQL 或候选构建，不切换、不起停服务、不提交 git。独立审批通过后才进入 DV-02。
