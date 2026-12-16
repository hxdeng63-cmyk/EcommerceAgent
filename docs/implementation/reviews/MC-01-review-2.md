# MC-01 修订复审（MC-01-review-2）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **18**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **8**
- 报告：`docs/implementation/MC-01/revision2/execution_report.json`
  SHA256 `65abf28e29bfdbdf4975d7970f926862042309397505b2c19d9ee668de349b67`
- 停写清单：`docs/implementation/runtime/MC-01_stopped_manifest_r2.json`
  SHA256 `e339c87ae930592e7da8ea804b306c43d822cf0413771cbeefd70b1d4edc8286`——**25 项逐一实算 0 缺漏**
- **判定：pass（口径/SQL/实施计划工件范围）**——首审 BLOCK-2（M12 归因）与全部非阻断订正闭合；M19 数据建设前置如实单列。`implemented_metric_coverage=8/20` 不变；`activation_approved=false`；DV-04 release hold 不变。首审 fail（`33533638…`）与 root 拒收件（`ad5ad388…`）原样保留。

## 一、首审 BLOCK-2（M12 归因）修复——独立 Decimal 逐位复现

我方自有 SQL 独立复算（[independent_spot_recheck.json](Temp/mc_review/MC-01/review2/independent_spot_recheck.json)）与作者 revision2 值**逐位一致**：

| 口径 | 值 | 总体 |
|---|---|---|
| ts 精确天 | 12.558217098051976 | 96,470（delivered+两日期有效） |
| 自然日（同总体） | **12.496848761272934** | 96,470 |
| 宽总体自然日（仅诊断） | 12.497336125046644 | 96,476 = 96,470+6 非 delivered 有日期行 |
| 截断效应（同总体） | 0.061368336779042 | — |
| 总体效应（宽 vs 同） | **0.000487363773710** | 非"0.0009"近似——已按完整精度更正 |

三口径显式分列，宽总体仅 `diagnostic_only` 不入验收；batch C 验收基线已更正为双口径（ts 12.5582…/自然日 12.4968…）。

## 二、其余订正逐项核验

1. **canonical SQL 逐条标记**（31 条目）：canonical/superseded/invalid/diagnostic_only 齐备；M03_fanout_guard（v1 混总体）/M08_neg（无效字面量）/M12_neg（自陷）显式 superseded/invalid，不再笼统当最终层；M12_three_populations 为 canonical。
2. **护栏总体标注**：voucher 全状态 5,775/3,866 vs delivered **5,493/3,679**；多方式订单全状态 2,246 vs delivered **2,182**——作者侧实测与我方独立复算相符；「每护栏数字必须携带 population」已入合同。
3. **M19 合同完善**：分母 `COUNT(DISTINCT review_key)`（有效已分类文本，非展开行数——root 预检疑点正确闭合）；(review_key,theme) 主键去重复标签；覆盖率=已分类/全部符合 M20 primary 文本资格，与占比分列；**150% 受控 fixture 反例**（R1{a,b}+R2{a}）自洽；d02 label 合成标签辨析援引首审实证；词典盘点如实（无已批词典/规则集）。future_source_relation 表结构+source 分列（rules_v1/human_gold）设计完备——数据建设须 root 另批，不强迫本轮伪造。
4. **M20 双判据**：primary 有正文 40,968/99,224 + reference_any_text **42,697/99,224**（我方独立复算相符）；显式区别 DS02 脱敏语料资格与索引覆盖率（800 不混入）；空白 9 TRIM 防御在案。
5. **12 项合同机器可判**（`metric_contracts.json` `420f950c…`）：defaults 公共块+逐项 override——status_scope/date_field/unit/zero_denominator/dimension_whitelist/nonadditivity/参数/canonical SQL 引用齐备；11 项 canonical + M19 NOT_EXECUTED_FUTURE_SCHEMA；draft 状态保持、未虚增。
6. **实施计划逐文件化**：8 文件行级角色/变更/影响/验收顺序（A→D 每批前置上批验收+root 批）；**「纯追加不改签名」已显式撤回**，改为旧字节见证+registry_version/data_version 递增（同 DV-04 state_pre 模式）；m4_doris_client pinned base SHA 同批更新需求与 fail-closed 影响如实标注。

## 三、边界

- 本审批仅覆盖口径/SQL/实施计划工件；生产激活/DNS hold/完整 V1.0 不在授权内；本轮**不授权任何旧源码/注册表演进**——实施须 root 下一任务精确文件所有权与授权。
- 未重跑 28 探针/53/48/既有 8 指标（SHA/数据版本一致按引用复用）；仅对受影响值独立复算 8 项。
- 只读真实数据库（显式候选库名）；无 setup/DDL/DML 重放；无 PII/凭据输出。
- 写入仅 `docs/implementation/reviews/MC-01-review-2.{json,md}` 与 `Temp/mc_review/MC-01/review2/**`；JSON 程序生成、object_pairs_hook 严格校验无重复键、24 项指纹全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；M19 数据建设（themes_v1/DDL/覆盖率首报）须 root 另批授权后另派。
