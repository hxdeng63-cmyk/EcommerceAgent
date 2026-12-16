# DS-10 审批记录 — 10 真实业务分析案例库

> **当前判定：PASS（通过）** ｜ 轮次：review-1（首次独立审批）｜ 日期：2026-12-03 (Asia/Shanghai)
> 与同名 `10_analysis_cases_review.json` 的 `verdict=pass` 同步维护（本行即 MD 头部可读状态，后续轮次更新时两文件必须一致，旧判定保留在文末历史区）。

## 审查者与授权

- 独立 native pro 子代理会话（身份以 root 保存的原生收据为准）：hub job `hub-12-mx6ctk0k`，session `session-e33fb52a-6725-4847-988d-b7f08e651911`，tier=pro，provider=yijing，model=glm-5.3-flash，startedAt=2026-12-02T16:42:38.612Z（收据 `docs/data_sources/runtime/10_pro_review_dispatch.json`）。
- 未参与本项采集/加工，非采集会话、非 root 直接审核；仅写本记录与系统临时目录下的核验脚本。

## 实际检查与独立重算（全部通过）

| 检查 | 方法与结果 |
|---|---|
| 身份/授权 | 原生派发收据在案，tier=pro，与『flash 不可用时以独立 pro 会话替代』授权一致 |
| case1 MySQL 复算 | 只读会话（SET SESSION TRANSACTION READ ONLY）复跑 SQL 原文：23 行逐值一致；cross（逐单聚合后求和）一致；审查者自写直加 SQL 独立复得 2017-01..08=2,993,456.13 / 2018-01..08=7,218,125.12 BRL、+141.1%；avg_ticket/逐月增长算术复核一致 |
| case2 MySQL 复算 | 复跑 23 行逐值一致；按月分母合计 95,824=cross 总数；另走独立路径（Python 侧按代表规则取每单代表评分后合并重算）23 行全部一致；窗口 297/6,752（2.232 vs 4.297）、437/6,722（2.757 vs 4.339）、71/6,072（2.310 vs 4.331），迟到率 4.40%/6.50%/1.17%；23 个月迟到评分均低于准时评分 |
| case3 本地引擎复算 | .venv 实测 sqlite3=3.41.2 与声明一致；输入 CSV hash=mql 5537753b… / deals 1433f402…（=DS-01 已批）；8,000/842 行、0 条 deal mql_id 缺席；复跑 11 行逐值一致、合计 8,000/842；pandas 独立按 origin 重算一致；未冒称 MySQL/Doris 执行 |
| MySQL 卖家存在性 | 审查者分块 IN 只读独立复得 380/842=45.1%（olist_sellers 总数 3,095，与 DS-01 已批 matched380/45.1306% 相符） |
| hash 可追溯 | 清单 14/14 文件 bytes+SHA256 一致；3 个结果文件内嵌 sha256 亦独立复现（语义=追加 sha256 与后置键之前的 v1 payload、Windows write_text CRLF 落盘，重建字节逐一命中：354e46d8…/0604680e…/b5fd26e1…），结果文件在声称执行后未被改动 |
| 只读纪律 | 本审查全程 SELECT+只读会话，未写库；producer 脚本审读为只读操作；凭据零打印 |
| 分母/单位/期间 | delivered 商品金额 BRL 不含运费（freight 未计）；下单月粒度；case2 分母=delivered+双日期非空+代表评分（已声明口径）；case3 分母分层 8,000≠842≠380、『只有 matched 卖家可关联订单、不代表全部 842 有历史订单』，无获客后增量/营销归因/因果收益声称 |
| 因果与范围边界 | 罢工窗口仅观察性（DS-04 已证 2018-05-21 起为背景），不推因果、不推定 Olist 损失=行业损失；无利润/ROI/退款率；+141.1% 绑定 delivered 口径与本轮 hash，无企业全量增速/市场份额声称；十项通过≠Doris/Agent 整体上线 |
| 叙述一致性 | items md、3 份报告、2 张 fact 卡、catalog DS-10 的全部关键数字与独立复算值逐一相符，无缺失/失真 |

## 引擎实测

- MySQL `SELECT VERSION()`=8.0.40（server NOW()=2026-12-03 00:52:23）——case1/2 为 live 实测，非 CSV 离线值。
- .venv `sqlite3.sqlite_version`=3.41.2——case3 本地引擎声明逐字相符。
- results executed_at=2026-12-03T00:42:00/00:42:02+08:00，早于派发收据 00:42:38+08:00，时序自洽。

## 关键文件指纹（通过所引用的准确 hash）

- 结果：case1=87cac66f…、case2=9ec4fa66…、case3=62e83803…（完整值见 JSON sources）
- SQL：695136cc… / e3e33168… / f365047c…
- validation_report.json=faa9ec12…；items/10_analysis_cases.md=f189b33b…；10_analysis_cases.py=4c498d3a…
- 4 张卡+cases_registry.json hash 见 JSON；上述文件再变更则本结论不自动沿用。

## 非阻断备注（顺带修，不构成退回条件）

- **N1**（low）：case2 报告第 6-8 行 dict-repr 原始串（Decimal('297') 等），数字正确、可读性差——下次触及改表格化。
- **N2**（low）：case3 报告第 5 行漏斗纪律语句模板拼接重复——下次触及去重。
- **N3**（low）：2018-02/03 迟到率（14.0%/18.7%）高于罢工窗口三月（6.5%/4.4%/1.2%）；报告未过度声称，但建议下次触及 case2 产物时补充上下文防误读。
- **N4**（low）：case1 标题『经营』一词可加样本快照限定词——下次触及顺手改。
- **N5**（info）：工程备注——case1 对账 zip 依赖 ym 排序一致（本轮实测成立）；订单关联深度分析/Reports_KB·Analysis_KB 接入/2017 补采均已如实标注为后续工作。

## 阻断项

- 无。

## 未执行（如实声明）

- 未端到端重跑 producer 脚本（避免覆写 producer 产物；独立复算已覆盖同一验证面）。
- 未重审 DS-01/04/08 已通过项（仅交叉引用 matched380、罢工期、业务表口径）。
- 未核验 Reports_KB/Analysis_KB 实际接入（产物已标『待接入』）；未做 matched 380 卖家订单级关联深度分析（已标注后续只读查询）。

## 结论

**通过。** 本判定仅覆盖 DS-10 本项；十项采集清单整体完成与否以全部 reviews 记录为准，本审查者不宣告 Doris/Agent 整体上线或 V1.0 验收。

---

## 历史区（旧判定完整保留）

- （本轮为首轮审批，此前无历史记录。）
