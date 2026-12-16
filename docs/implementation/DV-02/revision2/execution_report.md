# DV-02 修订 2：闭合 root 预检四项

- stage：DV-02（revision 2）　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：19（DV-02 首轮 CLOSED18；会话公开采样「preparing turn 19」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)（最后生成，逐项字节比对见 `evidence_manifest_post_check.json`）。
- 依据：root 预检 `docs/implementation/runtime/DV-02_pre_review_findings.json`（`1e8effcf…`）与《必做范围与精简执行约定》。原 DV-02 报告与运行证据、旧 manifest/log/source freeze 未改写。

## 结论

**在源冻结前后 SHA 相同的前提下，于同一派生候选库 `commerce_dw_cand_g514423729791`（dv_ext `51442372…`）完成一次真实装载、真实 FE 幂等重跑、两遍转换、DQ10 与十项权威 SQL 对账——全部通过；root 预检四项全部闭合并有真实核验。**

| 对账项 | 候选 | active / 期望 | 结果 |
|---|---|---|---|
| 订单 / 有评分 / 无评分 | 99,441 / 98,673 / 768 | 同 | ✓ |
| 新代表评分 vs D04 逐单差异 | **0** | 0 | ✓ |
| MAX 诊断列 vs 旧 active DWD 逐单差异 | **0** | 0 | ✓ |
| 新代表评分 < MAX | 113（>MAX 为 0） | 113 | ✓ |
| M16 差评分子 / M15 均分 / M13 | 14,494 / 4.0864 / 96,470·6,534 | 同 | ✓ |
| M01 / M02 / M10（dws 23 个月） | 逐行相等 | 同 | ✓ |
| **M11 月×品类（直接）** | **1,273 行：金额 / 月分母 / 份额 / translated_flag 差异 0；分母守恒；UNKNOWN 21、未译 9、flag −1 保留** | 同 | ✓ |
| **M11 品类排名（RANK 并列）** | **74 行差异 0** | 同 | ✓ |
| **M04（由同批月汇总复算）** | **原始精度与 2dp 差异均 0** | 同 | ✓ |

DQ10_ext **PASS**（loader 重跑 rc=0，真实 FE；两遍 transform 23 对象零差异；DWD-REP ok）。受控测试 50 项（含本修订新增 9 项负向/契约）通过；历史完整性门禁 PASS。冻结 etl 旧测试无变化，按精简约定引用首版 86/86。

## 四项修复

**F1 清单 SHA 不符** — 属实：首版在生成清单**之后**剥除了 `u3_gate_final.json` 的 BOM（283→280 字节），是清单后改证据。本修订清单最后生成，生成后逐项实际字节比对并另存 `evidence_manifest_post_check.json`。报告表述与已验证范围一致：M11 现为直接对账 equal=true，首版「八项全部一致」与 M11.equal=null 的矛盾不再出现。

**F2 M11 直接对账** — 用已批准 D07 SQL 的实际语义在候选库直接只读聚合（不安装任何生产视图）：`d07_category_monthly.sql` 的 SELECT 体（月×品类、`MAX(translated_flag)`、月分母窗口、share）与 live `ads_v_category_ranking` 定义（`NULLIF` share、`RANK()`）。与 active 已批准视图逐行比对：全部差异为 0。M04 从同一批候选月汇总复算对照 `ads_v_sales_overview`，相等。SQL 与全部行在 `reconciliation.json`。结论来自真实查询逐行比对，不以「同源」推断。

**F3 rounds 伪造回执** — 删除 `rnd>1` 自行构造 FINISHED 的分支；`rounds != 1` 在连接前明确拒绝（真实日志 `load_ext_rounds2_refused.log`）。所有轮次走真实 FE 返回（LAE Message 中的 status 或 `label_state` 真实查询）并独立记录。label 改为绑定 `batch + dv_ext[:12] + table/chunk + chunk_sha256[:16]`：同源不同转换或不同代次 ⇒ 不同 label，不会错误跳过。真实幂等重跑：11/11 chunk 由 FE 判定 `VISIBLE` → skip_reload；G10 校验现有 23 表。

**F4 DDL 计划强校验** — 写库前把实际将使用的全部 23 个候选 DDL（22 主库 live SHOW CREATE + 1 候选渲染）规范化冻结为计划并落 sidecar；`plan_sha256` 与 sidecar SHA 入 manifest；verify 新增 **G10**（连接后）：重算计划 == manifest、sidecar SHA == manifest、sidecar 内容 == 重算、候选库每表 SHOW CREATE（规范化）== 计划逐表 SHA；建前校验现有结构（多表/少表/漂移拒，不因表存在跳过）、建后逐表复核；transform / dq10_ext / installer / cand client 全部以 live cursor 调 verify。

**G10 真的拦下了问题**：三次真实尝试被建后复核正确拒绝并保留现场——`g8e5b5d87a375`（Doris 以双引号回显 COMMENT）、`ga15c83bb141b` / `g020e8ef8380b`（片段首行缩进）。修正 norm_rule 与渲染后通过。

## 版本与构建

- **唯一新派生候选库**：修订源使 dv 变化时只创建对应的新候选库；最终 `g514423729791`。本阶段共 8 个候选库全部保留（首版 4 + 修订 2 的 4 个被拒/中间版本），旧库不删。
- **输出根**：构建、日志、manifest、sidecar、registry 全部落 `docs/implementation/DV-02/revision2/**`（`--revision-root`），首版日志未覆盖。
- **源冻结**：最终链构建前后 22 个实现文件 SHA 完全相同（`post_state.checks.source_sha_same_before_after_build=true`）。

## 保留证明

D06 pointer / gate / journal SHA 前后一致；active dv 不变；9 个 live 视图无一指向 DV-02 候选库（`ads_v_sales_overview` 经主库视图传递指向 active，为 D06 设计的 FOLLOW 视图，与 DV-01 live_ddl 一致）；active DWD 99,441 行不变。未切换、未激活、未安装生产 M4/KB、未提交 git。

## 作废的尝试（全部保留）

attempt4 / attempt5：构建中途修源（`dq10_ext._connect_main` 游标 GC；loader 重跑 revision root）导致源 SHA 前后不同 → 作废重做，最终链前后 SHA 相同。

## 局限

- skip_reload 路径下 `response.Status` 会被行数检查标为 `ROW_COUNT_MISMATCH`（FE 对已完成 label 回 `NumberTotalRows=0`）——是伪标记，以 `events.ok` 与 `resolution=skip_reload` 为准；本版未改源（避免再次变动 identity）。
- 候选 `m4_v_review_evidence` 的主库元数据表在候选库不存在 → index_ready=0。
- `commerce_etl` 对候选库 GRANT 在 `SHOW GRANTS` 中不可见；装载由 root 完成。
- NULL-answer-last 分支当前数据未触发；由 SQL 契约测试保证。
- DV-02 不含切换 / 激活 / 生产 M4·KB 安装 / corpus·index 重绑定。

## 待 root 定稿

- skip_reload 伪标记是否在后续阶段修源（会变动 identity）。
- `commerce_etl` GRANT 可见性是否需运维核查。

## 收尾

写完即停，交同一 DSH-flash。
