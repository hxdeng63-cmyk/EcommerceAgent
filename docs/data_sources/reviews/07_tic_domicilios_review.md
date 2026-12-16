# DS-07 审查记录 — TIC Domicílios 2018（个体）官方微数据指标知识库

> **当前判定：PASS（通过放行）** · 审查轮次：第 4 轮（review-4）· 日期：2026-12-02 (Asia/Shanghai)
> 独立审批者：root 预先指定流程派发的独立 native pro（未参与采集/加工，与采集会话不同会话）。
> 派发收据：`docs/data_sources/runtime/07_pro_review_dispatch.json` — hub job `hub-9-mx6afmv8`，session `session-f4a379c5-ffc8-4b05-8c58-ff095fd86970`，tier=pro，model=glm-5.3-flash，provider=yijing。
> 同名 JSON：`07_tic_domicilios_review.json`（顶层 review_id=DS-07-review-4，verdict=pass，与本文头部同步）。

## 一、最终结论

**PASS。** 四轮累积修复全部独立复核落实：

- **F1（review-1）**：PESO 巴西小数逗号解析修复 + fail-fast（拒绝静默清零），20,544/20,544 行权重有效，合计 180,182,476 ≈ 官方人口量级；
- **F2（review-1）/R2-B1（review-2/3）**：H13_A..E 分母改官方口径（"compraram ou realizaram serviços" 应答基数）；H2 分母标签五处交付件（脚本 L228/L232、validation_report、indicators.json、H2 卡、catalog）全部更正为"互联网用户（C3=1…）"，与实际过滤 `C3=="1"` 一致（review-4 本轮）；
- **F3（review-1）**：item md 未加权 n 以实测为准，与 JSON 产物一致；
- **R2-B2（review-3）**：validation_report 顶层 `official_published_crosscheck`（微数据计算持久化）+ fail-fast 说明 + 官方对账句在案。

**数值三方对账（提交值 = 审查者独立复算值 = 官方公布表）**：
H2 34.47% ↔ 官方 H2 页 TOTAL Sim 34%（Δ0.47pp）；H8_A 68.76%、H8_D 18.49%（网购者基数）；H13_A..E 7.43/13.06/11.03/38.93/18.99% ↔ 官方 H14 页 SITUAÇÕES VIVENCIADAS 列 7/13/11/39/19（Δ≤0.47pp）。

**通过基于本轮实测文件 hash**：脚本 `2600daf0…`、validation_report `a360c259…`、indicators `0d742332…`（均 23:53）；文件再变时原结论不自动沿用。

## 二、通过前历轮核查要点（沿用有效）

- 来源真实性：4 官方文件 + 4 页快照 SHA256/mtime 自 review-1 起未变（微数据 CSV live HEAD Content-Length=12,183,845 精确一致；H14 展开页 live 与快照逐字一致）；问卷/方法报告/字典为真实 2018 官方文件；
- H14 在 2018 真实存在（官方页 H 码枚举 14 码无 H5）；官网发布编号 H14 ↔ 微数据变量 H13_A..E 命名空间错位如实分列（微数据 H14_A..D=卖出渠道），未冒称官方错误、未虚构未覆盖主题数值；
- skip 码 99 未当否；多选可合计>100% 已注明；国家调查口径≠Olist 用户、无实体键、微数据不上传、许可 unknown 如实标注；
- items md §7"C3∪J3=32.62% 已比较并排除"注记为合法口径排除记录（数值经复算精确成立），保留。

## 三、历史区（旧判定完整保留）

| 轮次 | 日期 | 判定 | 阻断项 → 处置 | 审批 job |
|---|---|---|---|---|
| review-1 | 2026-12-02 | fail | F1 PESO 解析缺陷（63/20,544 行权重）→ 7 条加权统计失效；F2 H13 分母错标；F3 md/JSON 矛盾 → 退回 | hub-9-mx6afmv8 |
| review-2 | 2026-12-02 | fail | R2-B1 H2 标签残留 C3∪J3；R2-B2 validation_report 缺 crosscheck/fail-fast 说明 → 退回（核心修复已验证） | hub-9-mx6afmv8 |
| review-3 | 2026-12-02 | fail | R3-B1 C3∪J3 标签仍存 5 处（R2-B1 未修）；R2-B2 本轮确认修复 → 退回 | hub-9-mx6afmv8 |
| review-4 | 2026-12-02 | **pass** | R3-B1 五处标签更正+重建同步；数值稳定；交付件 grep C3∪J3 零命中 → **放行** | hub-9-mx6afmv8 |
