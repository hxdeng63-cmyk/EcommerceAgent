# MC-01 revision2 执行报告（人读版）——首审 fail 定点修复

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=8。
- 原件保留：MC-01-review-1（33533638…）+ root 拒收（ad5ad388…）复验一致；旧 15 停写文件与全部旧报告/SQL 原字节不动。
- 范围：仅 revision2 新文件；零源码/注册表/数仓/网络变更；未开始 MC-02；本轮仅 3 条新增只读 SQL（revision2/targeted_verify.py）。

## BLOCK-2 修复（M12 总体归因）

| 总体 | n | 值（完整精度） | 状态 |
|---|---|---|---|
| M12 声明总体（delivered+两日期有效） | 96470 | ts=12.558217098051976 天；自然日=**12.496848761272934** | canonical |
| 全状态宽总体（+6 非 delivered 有日期行） | 96476 | 12.497336125046644 | **仅诊断变体** |

Decimal 完整精度分解（不照抄首审近似值）：**截断效应=0.061368336779042**（同总体 ts−自然日）；**总体效应=0.000487363773710**（宽−同总体；≠0.0009）。batch C 验收基线同步改为双口径分列。SQL 谱系：M12_main(ts 有效)→M12_neg(v1 自陷无效)→v2(宽总体诊断层=BLOCK-2 证据)→**M12_three_populations(revision2 canonical)**。

## 护栏总体标注（C5 订正）

[canonical_sql_map.json](canonical_sql_map.json)：30 条目逐条 layer/status/population/window——run→fixups→final→revision2 关系明确，3 条被替代/无效条目显式标记（fixups 不再笼统当最终层）。关键数字：voucher 全状态 5775/3866 vs **delivered 5493/3679**；多方式单全状态 2246 vs **delivered 2182**（作者侧 revision2 实测==首审独立值）。

## M19 合同完善（数据缺口如实、定义完备）

- [metric_contracts.json](metric_contracts.json) M19：分母=COUNT(DISTINCT review_key)（有效已分类文本）；分子按主题去重且 (review_key,theme) 唯一；覆盖率=已分类有效文本/全部符合文本资格评价记录（文本资格=M20 primary），与占比分列；时间/资格/主题含义边界显式；**NOT_EXECUTED_FUTURE_SCHEMA**。
- 受控 fixture 反例（标明非真实数据）：R1{a,b}+R2{a}→3 标签去重；a=100%、b=50%、**和=150%>100%** ✓ 定义自洽。
- d02 probe label=合成验收标签（非评论主题，首审实证援引）；仓库盘点：**无任何已批主题词典/规则集**（如实记录）；设计最小 versioned 受控规则源（themes_v1，与人工金标严格分列）——建设另批，不 AI 伪金标。

## M20 双口径

primary=有正文留言（40968/99224；2017-06 1428/3440，首审已核）；reference=title 或 body 任意文本 **42697/99224**（=40968+1729，作者侧复核）。均为文本存在性判据；≠DS02 语料资格≠索引覆盖率（800 不混入）。空白 9（TRIM 防御）/仅标题 1729 排除规则明确。

## 12 项全合同 + SQL 状态

metric_contracts.json：12 项完整（defaults+显式 override，机器可判）；draft 不计 implemented——**coverage 8/20 不变**；11 项真实 SQL canonical + M19 缺口单列。

## 实施计划逐文件化（C8 补强）

9 个具体接入点（路径+行号）：base 契约（SHA 变更→旧字节见证+版本递增）、**m4_doris_client BASE_CONTRACT 钉死守卫（必须同批更新否则 fail-closed）**、doris_client.capture_metrics_registry→d07 注册表、metrics_registry validate/generate、commerce_contracts ALIAS 白名单（Planner）、m5_build_entries（KB 派生→republish）、dv04_binding 重绑集、回归测试面。批次 A-D 验收全部绑定 canonical SQL 基线值。

## blocking_findings

[] —— BLOCK-2 与全部非阻断项已闭合；M19 为数据建设前置（data_construction_prerequisites 单列）。任何新合同质量问题由 Flash actual18 复核判定。

清单实算核对后停写，交原 Flash actual18（只复核本轮差异/受影响值）。
